"""Minecraft 定时公告调度与管理业务服务。"""

import re
import math
from typing import Literal
from datetime import datetime
from zoneinfo import ZoneInfo
from dataclasses import dataclass

from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger
from apscheduler.triggers.interval import IntervalTrigger

from gsuid_core.aps import scheduler
from gsuid_core.logger import logger

from ..mc_server.resolver import ResolvedServer, format_server_label, resolve_target_server
from ..utils.database.poll import MCQQPoll
from ..utils.adapter_bridge import call_broadcast, is_server_connected

_JOB_PREFIX = "mcqq_poll:"
_MIN_INTERVAL_SECONDS = 10
_MAX_INTERVAL_SECONDS = 2592000
_TZ_SHANGHAI = ZoneInfo("Asia/Shanghai")


@dataclass(frozen=True)
class ParsedSchedule:
    kind: Literal["interval", "cron", "timestamp"]
    trigger: IntervalTrigger | CronTrigger | DateTrigger
    stored_rule: str
    interval_seconds: int
    display: str
    expired: bool = False


def _build_job_id(server_bot_id: str, name: str) -> str:
    return f"{_JOB_PREFIX}{server_bot_id}:{name}"


def _remove_poll_job(server_bot_id: str, name: str) -> None:
    job_id = _build_job_id(server_bot_id, name)
    if scheduler.get_job(job_id) is not None:
        scheduler.remove_job(job_id)


def _schedule_poll_job(server_bot_id: str, name: str, parsed: ParsedSchedule) -> None:
    job_id = _build_job_id(server_bot_id, name)
    scheduler.add_job(
        run_poll_job,
        trigger=parsed.trigger,
        id=job_id,
        args=[server_bot_id, name],
        replace_existing=True,
    )


def _validate_interval(interval_seconds: int) -> str | None:
    if interval_seconds < _MIN_INTERVAL_SECONDS or interval_seconds > _MAX_INTERVAL_SECONDS:
        return f"公告间隔必须在 {_MIN_INTERVAL_SECONDS} 到 {_MAX_INTERVAL_SECONDS} 秒之间（最长 30 天）"
    return None


def _parse_numeric_rule(rule: str) -> tuple[ParsedSchedule | None, str | None, bool]:
    if rule.isascii() and rule.isdigit():
        num = int(rule)
        if num < 100_000_000:
            interval_err = _validate_interval(num)
            if interval_err is not None:
                return None, interval_err, True
            return (
                ParsedSchedule(
                    kind="interval",
                    trigger=IntervalTrigger(seconds=num),
                    stored_rule="",
                    interval_seconds=num,
                    display=f"每 {num} 秒",
                ),
                None,
                True,
            )
        ts = float(num)
    else:
        try:
            ts = float(rule)
        except ValueError:
            return None, None, False
        if not math.isfinite(ts) or ts < 100_000_000:
            return None, None, False

    if ts >= 1e11:
        ts /= 1000.0
    try:
        dt = datetime.fromtimestamp(ts, tz=_TZ_SHANGHAI)
    except (OverflowError, OSError, ValueError):
        return None, f"时间戳超出有效范围：{rule}", True

    dt_str = dt.strftime("%Y-%m-%d %H:%M:%S")
    expired = dt <= datetime.now(tz=_TZ_SHANGHAI)
    return (
        ParsedSchedule(
            kind="timestamp",
            trigger=DateTrigger(run_date=dt, timezone=_TZ_SHANGHAI),
            stored_rule=rule,
            interval_seconds=0,
            display=f"定时 {dt_str}",
            expired=expired,
        ),
        None,
        True,
    )


_WEEKDAY_NAME_RE = re.compile(
    r"\A(?:mon|tue|wed|thu|fri|sat|sun)(?:-(?:mon|tue|wed|thu|fri|sat|sun))?\Z", re.IGNORECASE
)


def _normalize_cron_dow(dow: str) -> str:
    # APScheduler 3.x 把 0 当作周一，需先按标准 crontab（0/7=周日）平移。
    text = dow.strip()
    if not text or text == "*":
        return "*"
    if re.search(r"[A-Za-z]", text) is not None:
        for token in text.split(","):
            if _WEEKDAY_NAME_RE.fullmatch(token.strip()) is None:
                raise ValueError(f"Cron 星期字段英文名非法：{token}")
        return text

    aps_days: set[int] = set()
    for token in text.split(","):
        item = token.strip()
        if not item:
            continue
        body, sep, step_text = item.partition("/")
        step = int(step_text) if sep else 1
        if step < 1:
            raise ValueError(f"Cron 星期字段步长必须大于等于 1：{item}")
        if body in ("", "*"):
            first, last = 0, 7
        elif "-" in body:
            head, _, tail = body.partition("-")
            first, last = int(head), int(tail)
        else:
            first = int(body)
            last = 6 if sep else first
        if not (0 <= first <= 7 and 0 <= last <= 7):
            raise ValueError(f"Cron 星期字段超出 0-7 范围：{item}")
        span = list(range(first, last + 1)) if first <= last else [*range(first, 8), *range(0, last + 1)]
        for std in span[::step]:
            aps_days.add((std % 7 - 1) % 7)

    if not aps_days:
        raise ValueError(f"Cron 星期字段为空：{dow}")
    return ",".join(str(d) for d in sorted(aps_days))


def parse_schedule_rule(rule: str, *, allow_expired: bool = False) -> tuple[ParsedSchedule | None, str | None]:
    clean = " ".join(rule.strip().split())
    if not clean:
        return None, "调度规则不能为空"

    parsed, err, handled = _parse_numeric_rule(clean)
    if handled:
        if err is not None or parsed is None:
            return None, err or "调度规则无效"
        if parsed.expired and not allow_expired:
            return None, f"定时时间已过期（{parsed.display}）"
        return parsed, None

    fields = clean.split()
    if len(fields) == 5:
        try:
            dow = _normalize_cron_dow(fields[4])
            trigger = CronTrigger(
                minute=fields[0],
                hour=fields[1],
                day=fields[2],
                month=fields[3],
                day_of_week=dow,
                timezone=_TZ_SHANGHAI,
            )
        except (KeyError, TypeError, ValueError) as exc:
            return None, f"Cron 表达式无效：{exc}"
        return (
            ParsedSchedule(
                kind="cron",
                trigger=trigger,
                stored_rule=clean,
                interval_seconds=0,
                display=f"Cron {clean}",
            ),
            None,
        )

    return None, "调度规则格式无效，支持间隔秒数（10-2592000）、5 位 Cron 表达式或 Unix 时间戳"


def _effective_rule(row: MCQQPoll) -> str:
    return row.schedule_rule.strip() or str(row.interval_seconds)


def _describe_poll(row: MCQQPoll) -> str:
    parsed, err = parse_schedule_rule(_effective_rule(row), allow_expired=True)
    if err is not None or parsed is None:
        return f"规则异常({err or _effective_rule(row)})"
    if parsed.expired:
        return f"{parsed.display}（已过期）"
    return parsed.display


async def _resolve_server(
    group_id: str,
    qq_bot_id: str,
    server_ref: str | None,
) -> tuple[ResolvedServer | None, str | None]:
    if server_ref is not None and not server_ref.strip():
        return None, "服务器标识不能为空"
    return await resolve_target_server(group_id, qq_bot_id, server_ref)


async def run_poll_job(server_bot_id: str, name: str) -> bool:
    row = await MCQQPoll.get_by_server_and_name(server_bot_id, name)
    if row is None or not row.enabled:
        return False

    parsed, _ = parse_schedule_rule(_effective_rule(row), allow_expired=True)
    is_once = parsed is not None and parsed.kind == "timestamp"
    if is_once:
        await MCQQPoll.set_enabled(server_bot_id, name, False)

    if not is_server_connected(server_bot_id):
        if is_once:
            logger.warning(f"[鹊桥] 一次性定时公告触发时服务器未连接，已自动关闭 [{server_bot_id}/{name}]")
        return False

    try:
        _, err = await call_broadcast(server_bot_id, row.message)
    except (OSError, RuntimeError, TimeoutError) as exc:
        # APScheduler 会吞掉任务内未捕获的异常，仅在广播边界拦截并记录。
        logger.warning(f"[鹊桥] 定时公告广播异常 [{server_bot_id}/{name}]: {exc}")
        return False

    if err is not None:
        logger.warning(f"[鹊桥] 定时公告广播失败 [{server_bot_id}/{name}]: {err}")
        return False
    return True


async def sync_all_poll_jobs() -> int:
    rows = await MCQQPoll.list_enabled()
    count = 0
    for row in rows:
        rule = _effective_rule(row)
        parsed, err = parse_schedule_rule(rule, allow_expired=True)
        if err is not None or parsed is None:
            logger.warning(f"[鹊桥] 跳过规则非法的定时公告 [{row.server_bot_id}/{row.name}]: {rule} ({err})")
            continue
        if parsed.expired:
            await MCQQPoll.set_enabled(row.server_bot_id, row.name, False)
            logger.info(f"[鹊桥] 定时公告已过期，已自动关闭 [{row.server_bot_id}/{row.name}]: {parsed.display}")
            continue
        _schedule_poll_job(row.server_bot_id, row.name, parsed)
        count += 1
    logger.info(f"[鹊桥] 已同步 {count} 个启用的定时公告任务")
    return count


def clear_poll_jobs() -> int:
    count = 0
    for job in list(scheduler.get_jobs()):
        if job.id.startswith(_JOB_PREFIX) and scheduler.get_job(job.id) is not None:
            scheduler.remove_job(job.id)
            count += 1
    return count


async def upsert_poll_by_rule(
    group_id: str,
    qq_bot_id: str,
    name: str,
    schedule_rule: str,
    message: str,
    *,
    server_ref: str | None = None,
) -> tuple[str | None, str | None]:
    clean_name = name.strip()
    if not clean_name:
        return None, "公告名称不能为空"

    clean_message = message.strip()
    if not clean_message:
        return None, "公告内容不能为空"

    parsed, rule_err = parse_schedule_rule(schedule_rule)
    if rule_err is not None or parsed is None:
        return None, rule_err or "调度规则无效"

    server, err = await _resolve_server(group_id, qq_bot_id, server_ref)
    if server is None:
        return None, err

    action = await MCQQPoll.upsert_poll(
        server.bot_id,
        clean_name,
        clean_message,
        interval_seconds=parsed.interval_seconds,
        schedule_rule=parsed.stored_rule,
        enabled=True,
    )
    _schedule_poll_job(server.bot_id, clean_name, parsed)
    action_text = "新增" if action == "created" else "更新"
    label = format_server_label(server)
    return f"已{action_text}定时公告 [{clean_name}]（{label}，{parsed.display}）", None


async def upsert_poll_item(
    group_id: str,
    qq_bot_id: str,
    name: str,
    interval_seconds: int,
    message: str,
    *,
    server_ref: str | None = None,
) -> tuple[str | None, str | None]:
    interval_err = _validate_interval(interval_seconds)
    if interval_err is not None:
        return None, interval_err
    return await upsert_poll_by_rule(
        group_id,
        qq_bot_id,
        name,
        str(interval_seconds),
        message,
        server_ref=server_ref,
    )


async def delete_poll_item(
    group_id: str,
    qq_bot_id: str,
    name: str,
    *,
    server_ref: str | None = None,
) -> tuple[str | None, str | None]:
    clean_name = name.strip()
    if not clean_name:
        return None, "公告名称不能为空"

    server, err = await _resolve_server(group_id, qq_bot_id, server_ref)
    if server is None:
        return None, err

    deleted = await MCQQPoll.delete_poll(server.bot_id, clean_name)
    _remove_poll_job(server.bot_id, clean_name)
    label = format_server_label(server)
    if not deleted:
        return None, f"未在 {label} 找到定时公告：{clean_name}"
    return f"已删除定时公告 [{clean_name}]（{label}）", None


async def set_poll_enabled(
    group_id: str,
    qq_bot_id: str,
    name: str,
    enabled: bool,
    *,
    server_ref: str | None = None,
) -> tuple[str | None, str | None]:
    clean_name = name.strip()
    if not clean_name:
        return None, "公告名称不能为空"

    server, err = await _resolve_server(group_id, qq_bot_id, server_ref)
    if server is None:
        return None, err

    label = format_server_label(server)
    if enabled:
        row = await MCQQPoll.get_by_server_and_name(server.bot_id, clean_name)
        if row is None:
            _remove_poll_job(server.bot_id, clean_name)
            return None, f"未在 {label} 找到定时公告：{clean_name}"
        parsed, rule_err = parse_schedule_rule(_effective_rule(row))
        if rule_err is not None or parsed is None:
            return None, rule_err or "调度规则无效"
        await MCQQPoll.set_enabled(server.bot_id, clean_name, True)
        _schedule_poll_job(server.bot_id, clean_name, parsed)
        return f"已开启定时公告 [{clean_name}]（{label}，{parsed.display}）", None

    updated = await MCQQPoll.set_enabled(server.bot_id, clean_name, False)
    _remove_poll_job(server.bot_id, clean_name)
    if not updated:
        return None, f"未在 {label} 找到定时公告：{clean_name}"
    return f"已关闭定时公告 [{clean_name}]（{label}）", None


async def format_poll_list(
    group_id: str,
    qq_bot_id: str,
    *,
    server_ref: str | None = None,
) -> tuple[str | None, str | None]:
    server, err = await _resolve_server(group_id, qq_bot_id, server_ref)
    if server is None:
        return None, err

    rows = await MCQQPoll.list_by_server(server.bot_id)
    label = format_server_label(server)
    if not rows:
        return f"服务器 {label} 暂无定时公告", None

    lines = [f"服务器 {label} 的定时公告（{len(rows)} 条）："]
    for row in rows:
        state = "开启" if row.enabled else "关闭"
        lines.append(f"- [{state}] {row.name} | {_describe_poll(row)} | {row.message}")
    return "\n".join(lines), None
