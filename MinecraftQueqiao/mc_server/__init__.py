"""Minecraft 群服绑定与服务器列表命令触发器。"""

from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.models import Event

from .service import (
    bind_group_server,
    format_group_binds,
    format_server_list,
    unbind_group_server,
    set_default_group_server,
)
from ..utils.arg_parse import parse_cmd_args
from ..utils.adapter_bridge import is_known_mc_bot

sv_mc_server = SV("Minecraft服务器管理", pm=2, priority=3)
sv_mc_server_view = SV("Minecraft服务器列表", priority=4)


@sv_mc_server_view.on_command(
    "服务器列表",
    block=True,
    to_ai="""查看已接入的MC服务器列表

当用户询问目前接入了哪些 Minecraft 服务器、有哪些 MC 服可用或连接状态时调用（对应命令前缀 mc，需安装 MCAdapter）。

Args:
    text: 无需参数，留空即可。例如 ""
""",
    covers=["MC服务器列表", "已接入MC服务器", "查看MC服务器", "服务器列表", "Minecraft服务器连接状态"],
    aliases=["MC·服务器列表", "MC·查看已接入服务器"],
)
async def list_servers_command(bot: Bot, ev: Event) -> None:
    tokens, parse_err = parse_cmd_args(ev.text)
    if tokens is None:
        await bot.send(parse_err if parse_err is not None else "参数解析失败")
        return
    if tokens:
        await bot.send("参数传递错误\n用法：mc服务器列表")
        return

    await bot.send(await format_server_list())


@sv_mc_server.on_command("连接", block=True)
async def bind_group_server_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc连接 <bot_id> [default]"
    if not ev.group_id:
        await bot.send("该指令仅限群聊或 MC 服务器内使用")
        return

    tokens, parse_err = parse_cmd_args(ev.text)
    if tokens is None:
        await bot.send(parse_err if parse_err is not None else "参数解析失败")
        return
    if len(tokens) == 1:
        set_default = False
    elif len(tokens) == 2:
        if tokens[1].strip() != "default":
            await bot.send(f"参数传递错误\n{usage}")
            return
        set_default = True
    else:
        await bot.send(f"参数传递错误\n{usage}")
        return

    ref = tokens[0].strip()
    msg, err = await bind_group_server(ev.group_id, ev.bot_id, ref, set_default=set_default)
    await bot.send(err if err is not None else (msg or "操作完成"))


@sv_mc_server.on_command("断开", block=True)
async def unbind_group_server_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc断开 <bot_id>"
    if not ev.group_id:
        await bot.send("该指令仅限群聊或 MC 服务器内使用")
        return

    tokens, parse_err = parse_cmd_args(ev.text)
    if tokens is None:
        await bot.send(parse_err if parse_err is not None else "参数解析失败")
        return
    if len(tokens) != 1:
        await bot.send(f"参数传递错误\n{usage}")
        return

    ref = tokens[0].strip()
    msg, err = await unbind_group_server(ev.group_id, ev.bot_id, ref)
    await bot.send(err if err is not None else (msg or "操作完成"))


@sv_mc_server.on_command("切换主服务器", block=True)
async def set_default_group_server_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc切换主服务器 <bot_id>"
    if not ev.group_id or is_known_mc_bot(ev.bot_id):
        await bot.send("该指令仅限群聊使用")
        return

    tokens, parse_err = parse_cmd_args(ev.text)
    if tokens is None:
        await bot.send(parse_err if parse_err is not None else "参数解析失败")
        return
    if len(tokens) != 1:
        await bot.send(f"参数传递错误\n{usage}")
        return

    ref = tokens[0].strip()
    msg, err = await set_default_group_server(ev.group_id, ev.bot_id, ref)
    await bot.send(err if err is not None else (msg or "操作完成"))


@sv_mc_server_view.on_command(
    "群服列表",
    block=True,
    to_ai="""查看当前群聊或 MC 服务器连接的服务器列表

当用户询问本群绑定了哪些 Minecraft 服务器、默认服是哪个，或当前 MC 服务器直连了哪些其他 MC 服务器时调用（对应命令前缀 mc，需安装 MCAdapter）。

Args:
    text: 无需参数，留空即可。例如 ""
""",
    covers=["群服列表", "当前群绑定MC服务器", "本群MC服务器", "群服绑定列表", "MC连接列表"],
    aliases=["MC·群服列表", "MC·查看群绑定服务器"],
)
async def list_group_binds_command(bot: Bot, ev: Event) -> None:
    if not ev.group_id:
        await bot.send("该指令仅限群聊或 MC 服务器内使用")
        return
    tokens, parse_err = parse_cmd_args(ev.text)
    if tokens is None:
        await bot.send(parse_err if parse_err is not None else "参数解析失败")
        return
    if tokens:
        await bot.send("参数传递错误\n用法：mc群服列表")
        return

    await bot.send(await format_group_binds(ev.group_id, ev.bot_id))
