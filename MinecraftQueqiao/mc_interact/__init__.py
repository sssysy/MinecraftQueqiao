"""Minecraft 服内公告与状态查询命令触发器。"""

from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.models import Event

from .service import (
    send_title,
    send_actionbar,
    send_broadcast,
    query_player_info,
    query_player_list,
    query_server_status,
    send_private_message,
)
from ..utils.arg_parse import decode_arg, split_cmd_args

sv_mc_announce = SV("Minecraft服内公告", pm=2, priority=4)
sv_mc_query = SV("Minecraft服内查询", priority=4)


@sv_mc_announce.on_command("广播", block=True)
async def broadcast_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc广播 <消息> 或 mc广播 <服务器> <消息>（空格请用 \\+）"
    tokens = split_cmd_args(ev.text)
    if len(tokens) == 1:
        server_ref: str | None = None
        message = decode_arg(tokens[0])
    elif len(tokens) == 2:
        server_ref = decode_arg(tokens[0])
        message = decode_arg(tokens[1])
    else:
        await bot.send(f"参数传递错误\n{usage}")
        return

    msg, err = await send_broadcast(ev.group_id or "", ev.bot_id, message, server_ref=server_ref)
    await bot.send(err if err is not None else (msg or "操作完成"))


@sv_mc_announce.on_command("动作栏", block=True)
async def actionbar_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc动作栏 <消息> 或 mc动作栏 <服务器> <消息>（空格请用 \\+）"
    tokens = split_cmd_args(ev.text)
    if len(tokens) == 1:
        server_ref: str | None = None
        message = decode_arg(tokens[0])
    elif len(tokens) == 2:
        server_ref = decode_arg(tokens[0])
        message = decode_arg(tokens[1])
    else:
        await bot.send(f"参数传递错误\n{usage}")
        return

    msg, err = await send_actionbar(ev.group_id or "", ev.bot_id, message, server_ref=server_ref)
    await bot.send(err if err is not None else (msg or "操作完成"))


@sv_mc_announce.on_command("标题", block=True)
async def title_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc标题 <主标题> [副标题] 或 mc标题 <服务器> <主标题> <副标题>（空格请用 \\+）"
    tokens = split_cmd_args(ev.text)
    if len(tokens) == 1:
        server_ref: str | None = None
        title = decode_arg(tokens[0])
        subtitle: str | None = None
    elif len(tokens) == 2:
        server_ref = None
        title = decode_arg(tokens[0])
        subtitle = decode_arg(tokens[1])
    elif len(tokens) == 3:
        server_ref = decode_arg(tokens[0])
        title = decode_arg(tokens[1])
        subtitle = decode_arg(tokens[2])
    else:
        await bot.send(f"参数传递错误\n{usage}")
        return

    msg, err = await send_title(
        ev.group_id or "",
        ev.bot_id,
        title,
        subtitle,
        server_ref=server_ref,
    )
    await bot.send(err if err is not None else (msg or "操作完成"))


@sv_mc_query.on_command("私聊", block=True)
async def private_message_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc私聊 <玩家名> <消息> 或 mc私聊 <服务器> <玩家名> <消息>（空格请用 \\+）"
    tokens = split_cmd_args(ev.text)
    if len(tokens) == 2:
        server_ref: str | None = None
        nickname = decode_arg(tokens[0])
        message = decode_arg(tokens[1])
    elif len(tokens) == 3:
        server_ref = decode_arg(tokens[0])
        nickname = decode_arg(tokens[1])
        message = decode_arg(tokens[2])
    else:
        await bot.send(f"参数传递错误\n{usage}")
        return

    msg, err = await send_private_message(
        ev.group_id or "",
        ev.bot_id,
        nickname,
        message,
        server_ref=server_ref,
    )
    await bot.send(err if err is not None else (msg or "操作完成"))


@sv_mc_query.on_command(("服务器状态", "服状态"), block=True)
async def server_status_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc服务器状态 [服务器]（空格请用 \\+）"
    tokens = split_cmd_args(ev.text)
    if len(tokens) == 0:
        server_ref: str | None = None
    elif len(tokens) == 1:
        server_ref = decode_arg(tokens[0])
    else:
        await bot.send(f"参数传递错误\n{usage}")
        return

    msg, err = await query_server_status(ev.group_id or "", ev.bot_id, server_ref=server_ref)
    await bot.send(err if err is not None else (msg or "操作完成"))


@sv_mc_query.on_command("在线玩家", block=True)
async def player_list_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc在线玩家 [服务器]（空格请用 \\+）"
    tokens = split_cmd_args(ev.text)
    if len(tokens) == 0:
        server_ref: str | None = None
    elif len(tokens) == 1:
        server_ref = decode_arg(tokens[0])
    else:
        await bot.send(f"参数传递错误\n{usage}")
        return

    msg, err = await query_player_list(ev.group_id or "", ev.bot_id, server_ref=server_ref)
    await bot.send(err if err is not None else (msg or "操作完成"))


@sv_mc_query.on_command("玩家信息", block=True)
async def player_info_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc玩家信息 <玩家名> 或 mc玩家信息 <服务器> <玩家名>（空格请用 \\+）"
    tokens = split_cmd_args(ev.text)
    if len(tokens) == 1:
        server_ref: str | None = None
        nickname = decode_arg(tokens[0])
    elif len(tokens) == 2:
        server_ref = decode_arg(tokens[0])
        nickname = decode_arg(tokens[1])
    else:
        await bot.send(f"参数传递错误\n{usage}")
        return

    msg, err = await query_player_info(
        ev.group_id or "",
        ev.bot_id,
        nickname,
        server_ref=server_ref,
    )
    await bot.send(err if err is not None else (msg or "操作完成"))
