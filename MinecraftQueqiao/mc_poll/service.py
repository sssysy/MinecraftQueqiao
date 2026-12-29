"""Minecraft 定时公告调度与管理业务服务。"""

from gsuid_core.aps import scheduler
from gsuid_core.logger import logger

from ..mc_server.resolver import ResolvedServer, format_server_label, resolve_target_server
from ..utils.adapter_bridge import call_broadcast, is_server_connected
from ..utils.database.models import MCQQPoll

_JOB_PREFIX = "mcqq_poll:"
_MIN_INTERVAL_SECONDS = 10
_MAX_INTERVAL_SECONDS = 2592000


def _build_job_id(server_bot_id: str, name: str) -> str:
    return f"{_JOB_PREFIX}{server_bot_id}:{name}"


def _remove_poll_job(server_bot_id: str, name: str) -> None:
    job_id = _build_job_id(server_bot_id, name)
    if scheduler.get_job(job_id) is not None:
        scheduler.remove_job(job_id)


def _schedule_poll_job(server_bot_id: str, name: str, interval_seconds: int) -> None:
    job_id = _build_job_id(server_bot_id, name)
    scheduler.add_job(
        run_poll_job,
        trigger="interval",
        seconds=interval_seconds,
        id=job_id,
        args=[server_bot_id, name],
        replace_existing=True,
    )


def _validate_interval(interval_seconds: int) -> str | None:
    if interval_seconds < _MIN_INTERVAL_SECONDS or interval_seconds > _MAX_INTERVAL_SECONDS:
        return f"公告间隔必须在 {_MIN_INTERVAL_SECONDS} 到 {_MAX_INTERVAL_SECONDS} 秒之间（最长 30 天）"
    return None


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
    if not is_server_connected(server_bot_id):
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
        if _validate_interval(row.interval_seconds) is not None:
            logger.warning(f"[鹊桥] 跳过间隔非法的定时公告 [{row.server_bot_id}/{row.name}]: {row.interval_seconds}s")
            continue
        _schedule_poll_job(row.server_bot_id, row.name, row.interval_seconds)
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


async def upsert_poll_item(
    group_id: str,
    qq_bot_id: str,
    name: str,
    interval_seconds: int,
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

    interval_err = _validate_interval(interval_seconds)
    if interval_err is not None:
        return None, interval_err

    server, err = await _resolve_server(group_id, qq_bot_id, server_ref)
    if server is None:
        return None, err

    action = await MCQQPoll.upsert_poll(
        server.bot_id,
        clean_name,
        clean_message,
        interval_seconds=interval_seconds,
        enabled=True,
    )
    _schedule_poll_job(server.bot_id, clean_name, interval_seconds)
    action_text = "新增" if action == "created" else "更新"
    label = format_server_label(server)
    return f"已{action_text}定时公告 [{clean_name}]（{label}，每 {interval_seconds} 秒）", None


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

    updated = await MCQQPoll.set_enabled(server.bot_id, clean_name, enabled)
    label = format_server_label(server)
    if not updated:
        _remove_poll_job(server.bot_id, clean_name)
        return None, f"未在 {label} 找到定时公告：{clean_name}"

    if enabled:
        row = await MCQQPoll.get_by_server_and_name(server.bot_id, clean_name)
        if row is None:
            return None, f"未在 {label} 找到定时公告：{clean_name}"
        interval_err = _validate_interval(row.interval_seconds)
        if interval_err is not None:
            return None, interval_err
        _schedule_poll_job(server.bot_id, clean_name, row.interval_seconds)
        return f"已开启定时公告 [{clean_name}]（{label}，每 {row.interval_seconds} 秒）", None

    _remove_poll_job(server.bot_id, clean_name)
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
        lines.append(f"- [{state}] {row.name} | 每 {row.interval_seconds} 秒 | {row.message}")
    return "\n".join(lines), None
