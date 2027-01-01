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
from ..utils.arg_parse import parse_cmd_args

sv_mc_announce = SV("Minecraft服内公告", pm=2, priority=4)
sv_mc_query = SV("Minecraft服内查询", priority=4)


@sv_mc_announce.on_command("发广播", block=True)
async def broadcast_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc发广播 <消息> 或 mc发广播 <服务器> <消息>（含空格请用引号包裹）"
    tokens, parse_err = parse_cmd_args(ev.text)
    if tokens is None:
        await bot.send(parse_err if parse_err is not None else "参数解析失败")
        return
    if len(tokens) == 1:
        server_ref: str | None = None
        message = tokens[0]
    elif len(tokens) == 2:
        server_ref = tokens[0]
        message = tokens[1]
    else:
        await bot.send(f"参数传递错误\n{usage}")
        return

    msg, err = await send_broadcast(ev.group_id or "", ev.bot_id, message, server_ref=server_ref)
    await bot.send(err if err is not None else (msg or "操作完成"))


@sv_mc_announce.on_command("发动作栏", block=True)
async def actionbar_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc发动作栏 <消息> 或 mc发动作栏 <服务器> <消息>（含空格请用引号包裹）"
    tokens, parse_err = parse_cmd_args(ev.text)
    if tokens is None:
        await bot.send(parse_err if parse_err is not None else "参数解析失败")
        return
    if len(tokens) == 1:
        server_ref: str | None = None
        message = tokens[0]
    elif len(tokens) == 2:
        server_ref = tokens[0]
        message = tokens[1]
    else:
        await bot.send(f"参数传递错误\n{usage}")
        return

    msg, err = await send_actionbar(ev.group_id or "", ev.bot_id, message, server_ref=server_ref)
    await bot.send(err if err is not None else (msg or "操作完成"))


@sv_mc_announce.on_command("发标题", block=True)
async def title_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc发标题 <主标题> [副标题] 或 mc发标题 <服务器> <主标题> <副标题>（含空格请用引号包裹）"
    tokens, parse_err = parse_cmd_args(ev.text)
    if tokens is None:
        await bot.send(parse_err if parse_err is not None else "参数解析失败")
        return
    if len(tokens) == 1:
        server_ref: str | None = None
        title = tokens[0]
        subtitle: str | None = None
    elif len(tokens) == 2:
        server_ref = None
        title = tokens[0]
        subtitle = tokens[1]
    elif len(tokens) == 3:
        server_ref = tokens[0]
        title = tokens[1]
        subtitle = tokens[2]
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


@sv_mc_query.on_command("发私聊", block=True)
async def private_message_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc发私聊 <玩家名> <消息> 或 mc发私聊 <服务器> <玩家名> <消息>（含空格请用引号包裹）"
    tokens, parse_err = parse_cmd_args(ev.text)
    if tokens is None:
        await bot.send(parse_err if parse_err is not None else "参数解析失败")
        return
    if len(tokens) == 2:
        server_ref: str | None = None
        nickname = tokens[0]
        message = tokens[1]
    elif len(tokens) == 3:
        server_ref = tokens[0]
        nickname = tokens[1]
        message = tokens[2]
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


@sv_mc_query.on_command(
    ("服务器状态", "服状态"),
    block=True,
    to_ai="""查询MC服务器实时运行状态

当用户询问 Minecraft 服务器是否在线、TPS、延迟、版本或在线人数等实时状态时调用（对应命令前缀 mc，需安装 MCAdapter）。

Args:
    text: 可选服务器标识（bot_id 或服名），留空查询当前群主服务器；含空格请用引号包裹。
          例如 ""、"survival"、'"我的 生存服"'
""",
    covers=["MC服务器状态", "服状态", "查询MC服状态", "TPS", "服务器在线人数", "MC查服"],
    aliases=["MC·服务器状态", "MC·查服状态"],
)
async def server_status_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc服务器状态 [服务器]（含空格请用引号包裹）"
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

    msg, err = await query_server_status(ev.group_id or "", ev.bot_id, server_ref=server_ref)
    await bot.send(err if err is not None else (msg or "操作完成"))


@sv_mc_query.on_command(
    "在线玩家",
    block=True,
    to_ai="""查询MC服务器当前在线玩家列表

当用户询问现在谁在玩 Minecraft、服里有哪些人或查看在线玩家名单时调用（对应命令前缀 mc，需安装 MCAdapter）。

Args:
    text: 可选服务器标识（bot_id 或服名），留空查询当前群主服务器；含空格请用引号包裹。
          例如 ""、"survival"、'"我的 生存服"'
""",
    covers=["在线玩家", "MC在线玩家", "谁在玩MC", "服务器有哪些人", "在线名单"],
    aliases=["MC·在线玩家", "MC·查看在线名单"],
)
async def player_list_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc在线玩家 [服务器]（含空格请用引号包裹）"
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

    msg, err = await query_player_list(ev.group_id or "", ev.bot_id, server_ref=server_ref)
    await bot.send(err if err is not None else (msg or "操作完成"))


@sv_mc_query.on_command(
    "玩家信息",
    block=True,
    to_ai="""查询MC服务器内指定玩家信息

当用户询问某个 Minecraft 玩家在服内的坐标、维度、血量、饥饿度或等级等状态时调用（对应命令前缀 mc，需安装 MCAdapter）。

Args:
    text: "<玩家名>" 或 "<服务器> <玩家名>"，留空服务器时查询当前群主服务器；含空格请用引号包裹。
          例如 "Steve"、"survival Steve"、'"我的 生存服" Steve'
""",
    covers=["玩家信息", "MC玩家信息", "查玩家状态", "玩家坐标", "玩家血量", "玩家等级"],
    aliases=["MC·玩家信息", "MC·查询玩家详情"],
)
async def player_info_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc玩家信息 <玩家名> 或 mc玩家信息 <服务器> <玩家名>（含空格请用引号包裹）"
    tokens, parse_err = parse_cmd_args(ev.text)
    if tokens is None:
        await bot.send(parse_err if parse_err is not None else "参数解析失败")
        return
    if len(tokens) == 1:
        server_ref: str | None = None
        nickname = tokens[0]
    elif len(tokens) == 2:
        server_ref = tokens[0]
        nickname = tokens[1]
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
