"""Minecraft 服务器登记与群服绑定命令触发器。"""

from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.models import Event

from .service import (
    remove_server,
    bind_group_server,
    format_group_binds,
    format_server_list,
    unbind_group_server,
    add_or_update_server,
    set_default_group_server,
)
from ..utils.arg_parse import decode_arg, split_cmd_args

sv_mc_server = SV("Minecraft服务器管理", pm=2, priority=4)
sv_mc_server_view = SV("Minecraft服务器列表", priority=4)


@sv_mc_server.on_command("添加服务器", block=True)
async def add_server_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc添加服务器 <bot_id> <外显名> [直连IP] [端口]（空格请用 \\+）"
    tokens = split_cmd_args(ev.text)
    if len(tokens) < 2 or len(tokens) > 4:
        await bot.send(f"参数传递错误\n{usage}")
        return

    bot_id = decode_arg(tokens[0]).strip()
    display_name = decode_arg(tokens[1]).strip()
    host = decode_arg(tokens[2]).strip() if len(tokens) >= 3 else ""
    port = 25565
    if len(tokens) == 4:
        raw_port = decode_arg(tokens[3]).strip()
        if not (raw_port.isascii() and raw_port.isdigit()):
            await bot.send(f"端口必须是整数（1-65535）\n{usage}")
            return
        port = int(raw_port)

    msg, err = await add_or_update_server(bot_id, display_name, host, port)
    await bot.send(err if err is not None else (msg or "操作完成"))


@sv_mc_server.on_command("删除服务器", block=True)
async def remove_server_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc删除服务器 <bot_id|外显名>（空格请用 \\+）"
    tokens = split_cmd_args(ev.text)
    if len(tokens) != 1:
        await bot.send(f"参数传递错误\n{usage}")
        return

    ref = decode_arg(tokens[0]).strip()
    msg, err = await remove_server(ref)
    await bot.send(err if err is not None else (msg or "操作完成"))


@sv_mc_server_view.on_command("服务器列表", block=True)
async def list_servers_command(bot: Bot, ev: Event) -> None:
    if split_cmd_args(ev.text):
        await bot.send("参数传递错误\n用法：mc服务器列表")
        return

    await bot.send(await format_server_list())


@sv_mc_server.on_command("绑定服务器", block=True)
async def bind_group_server_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc绑定服务器 <bot_id|外显名> [default]（空格请用 \\+）"
    if not ev.group_id:
        await bot.send("该指令仅限群聊使用")
        return

    tokens = split_cmd_args(ev.text)
    if len(tokens) == 1:
        set_default = False
    elif len(tokens) == 2:
        if decode_arg(tokens[1]).strip() != "default":
            await bot.send(f"参数传递错误\n{usage}")
            return
        set_default = True
    else:
        await bot.send(f"参数传递错误\n{usage}")
        return

    ref = decode_arg(tokens[0]).strip()
    msg, err = await bind_group_server(ev.group_id, ev.bot_id, ref, set_default=set_default)
    await bot.send(err if err is not None else (msg or "操作完成"))


@sv_mc_server.on_command("解绑服务器", block=True)
async def unbind_group_server_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc解绑服务器 <bot_id|外显名>（空格请用 \\+）"
    if not ev.group_id:
        await bot.send("该指令仅限群聊使用")
        return

    tokens = split_cmd_args(ev.text)
    if len(tokens) != 1:
        await bot.send(f"参数传递错误\n{usage}")
        return

    ref = decode_arg(tokens[0]).strip()
    msg, err = await unbind_group_server(ev.group_id, ev.bot_id, ref)
    await bot.send(err if err is not None else (msg or "操作完成"))


@sv_mc_server.on_command("默认服务器", block=True)
async def set_default_group_server_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc默认服务器 <bot_id|外显名>（空格请用 \\+）"
    if not ev.group_id:
        await bot.send("该指令仅限群聊使用")
        return

    tokens = split_cmd_args(ev.text)
    if len(tokens) != 1:
        await bot.send(f"参数传递错误\n{usage}")
        return

    ref = decode_arg(tokens[0]).strip()
    msg, err = await set_default_group_server(ev.group_id, ev.bot_id, ref)
    await bot.send(err if err is not None else (msg or "操作完成"))


@sv_mc_server_view.on_command("群服列表", block=True)
async def list_group_binds_command(bot: Bot, ev: Event) -> None:
    if not ev.group_id:
        await bot.send("该指令仅限群聊使用")
        return
    if split_cmd_args(ev.text):
        await bot.send("参数传递错误\n用法：mc群服列表")
        return

    await bot.send(await format_group_binds(ev.group_id, ev.bot_id))
