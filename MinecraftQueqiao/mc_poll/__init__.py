"""Minecraft 定时公告管理命令触发器与生命周期挂载。"""

from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.models import Event
from gsuid_core.server import on_core_start, on_core_shutdown

from .service import (
    clear_poll_jobs,
    delete_poll_item,
    format_poll_list,
    set_poll_enabled,
    upsert_poll_item,
    sync_all_poll_jobs,
)
from ..utils.arg_parse import parse_cmd_args

sv_mc_poll = SV("Minecraft定时公告", pm=2, priority=4)


@on_core_start
async def _on_poll_core_start() -> None:
    await sync_all_poll_jobs()


@on_core_shutdown
async def _on_poll_core_shutdown() -> None:
    clear_poll_jobs()


@sv_mc_poll.on_command("添加公告", block=True)
async def add_poll_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc添加公告 <名称> <间隔秒数> <内容> 或 mc添加公告 <服务器> <名称> <间隔秒数> <内容>（含空格请用引号包裹）"
    tokens, parse_err = parse_cmd_args(ev.text)
    if tokens is None:
        await bot.send(parse_err if parse_err is not None else "参数解析失败")
        return
    if len(tokens) == 3:
        server_ref: str | None = None
        name = tokens[0]
        raw_interval = tokens[1].strip()
        message = tokens[2]
    elif len(tokens) == 4:
        server_ref = tokens[0]
        name = tokens[1]
        raw_interval = tokens[2].strip()
        message = tokens[3]
    else:
        await bot.send(f"参数传递错误\n{usage}")
        return

    if not (raw_interval.isascii() and raw_interval.isdigit()):
        await bot.send(f"间隔秒数必须是 10 到 2592000 之间的整数\n{usage}")
        return

    msg, err = await upsert_poll_item(
        ev.group_id or "",
        ev.bot_id,
        name,
        int(raw_interval),
        message,
        server_ref=server_ref,
    )
    await bot.send(err if err is not None else (msg or "操作完成"))


@sv_mc_poll.on_command("删除公告", block=True)
async def delete_poll_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc删除公告 <名称> 或 mc删除公告 <服务器> <名称>（含空格请用引号包裹）"
    tokens, parse_err = parse_cmd_args(ev.text)
    if tokens is None:
        await bot.send(parse_err if parse_err is not None else "参数解析失败")
        return
    if len(tokens) == 1:
        server_ref: str | None = None
        name = tokens[0]
    elif len(tokens) == 2:
        server_ref = tokens[0]
        name = tokens[1]
    else:
        await bot.send(f"参数传递错误\n{usage}")
        return

    msg, err = await delete_poll_item(ev.group_id or "", ev.bot_id, name, server_ref=server_ref)
    await bot.send(err if err is not None else (msg or "操作完成"))


@sv_mc_poll.on_command("开启公告", block=True)
async def enable_poll_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc开启公告 <名称> 或 mc开启公告 <服务器> <名称>（含空格请用引号包裹）"
    tokens, parse_err = parse_cmd_args(ev.text)
    if tokens is None:
        await bot.send(parse_err if parse_err is not None else "参数解析失败")
        return
    if len(tokens) == 1:
        server_ref: str | None = None
        name = tokens[0]
    elif len(tokens) == 2:
        server_ref = tokens[0]
        name = tokens[1]
    else:
        await bot.send(f"参数传递错误\n{usage}")
        return

    msg, err = await set_poll_enabled(ev.group_id or "", ev.bot_id, name, True, server_ref=server_ref)
    await bot.send(err if err is not None else (msg or "操作完成"))


@sv_mc_poll.on_command("关闭公告", block=True)
async def disable_poll_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc关闭公告 <名称> 或 mc关闭公告 <服务器> <名称>（含空格请用引号包裹）"
    tokens, parse_err = parse_cmd_args(ev.text)
    if tokens is None:
        await bot.send(parse_err if parse_err is not None else "参数解析失败")
        return
    if len(tokens) == 1:
        server_ref: str | None = None
        name = tokens[0]
    elif len(tokens) == 2:
        server_ref = tokens[0]
        name = tokens[1]
    else:
        await bot.send(f"参数传递错误\n{usage}")
        return

    msg, err = await set_poll_enabled(ev.group_id or "", ev.bot_id, name, False, server_ref=server_ref)
    await bot.send(err if err is not None else (msg or "操作完成"))


@sv_mc_poll.on_command("公告列表", block=True)
async def list_poll_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc公告列表 [服务器]（含空格请用引号包裹）"
    tokens, parse_err = parse_cmd_args(ev.text)
    if tokens is None:
        await bot.send(parse_err if parse_err is not None else "参数解析失败")
        return
    if len(tokens) == 0:
        server_ref: str | None = None
    elif len(tokens) == 1:
        server_ref = tokens[0]
    else:
        await bot.send(f"参数传递错误\n{usage}")
        return

    msg, err = await format_poll_list(ev.group_id or "", ev.bot_id, server_ref=server_ref)
    await bot.send(err if err is not None else (msg or "操作完成"))
