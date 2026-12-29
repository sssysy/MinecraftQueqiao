"""Minecraft RCON 远程命令执行与白名单管理触发器。"""

from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.models import Event

from .service import (
    execute_rcon,
    add_rcon_whitelist,
    format_rcon_whitelist,
    remove_rcon_whitelist,
)
from ..utils.arg_parse import decode_arg, split_cmd_args
from ..utils.user_select import extract_at_user_ids

sv_mc_rcon_admin = SV("MinecraftRCON管理", pm=0, priority=4)
sv_mc_rcon = SV("MinecraftRCON", priority=4)


def _parse_whitelist_target(ev: Event, usage: str) -> tuple[tuple[str, str | None] | None, str | None]:
    at_users = extract_at_user_ids(ev)
    tokens = split_cmd_args(ev.text)
    if at_users:
        if len(at_users) > 1 or len(tokens) > 1:
            return None, f"参数传递错误\n{usage}"
        user_id = at_users[0]
        server_ref = decode_arg(tokens[0]).strip() if len(tokens) == 1 else None
    else:
        if len(tokens) < 1 or len(tokens) > 2:
            return None, f"参数传递错误\n{usage}"
        user_id = decode_arg(tokens[0]).strip()
        server_ref = decode_arg(tokens[1]).strip() if len(tokens) == 2 else None

    if not user_id:
        return None, f"参数传递错误\n{usage}"
    if server_ref is not None and not server_ref:
        return None, f"服务器标识不能为空\n{usage}"
    return (user_id, server_ref), None


@sv_mc_rcon_admin.on_command("RCON添加白名单", block=True)
async def add_rcon_whitelist_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mcRCON添加白名单 <@用户|用户ID> [服务器]（空格请用 \\+）"
    parsed, err = _parse_whitelist_target(ev, usage)
    if parsed is None:
        await bot.send(err or f"参数传递错误\n{usage}")
        return

    user_id, server_ref = parsed
    msg, svc_err = await add_rcon_whitelist(user_id, server_ref=server_ref)
    await bot.send(svc_err if svc_err is not None else (msg or "操作完成"))


@sv_mc_rcon_admin.on_command("RCON移除白名单", block=True)
async def remove_rcon_whitelist_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mcRCON移除白名单 <@用户|用户ID> [服务器]（空格请用 \\+）"
    parsed, err = _parse_whitelist_target(ev, usage)
    if parsed is None:
        await bot.send(err or f"参数传递错误\n{usage}")
        return

    user_id, server_ref = parsed
    msg, svc_err = await remove_rcon_whitelist(user_id, server_ref=server_ref)
    await bot.send(svc_err if svc_err is not None else (msg or "操作完成"))


@sv_mc_rcon_admin.on_command("RCON白名单", block=True)
async def list_rcon_whitelist_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mcRCON白名单 [服务器]（空格请用 \\+）"
    tokens = split_cmd_args(ev.text)
    if len(tokens) > 1:
        await bot.send(f"参数传递错误\n{usage}")
        return

    server_ref = decode_arg(tokens[0]).strip() if len(tokens) == 1 else None
    msg, svc_err = await format_rcon_whitelist(server_ref=server_ref)
    await bot.send(svc_err if svc_err is not None else (msg or "操作完成"))


@sv_mc_rcon.on_command("rcon", block=True)
async def rcon_command(bot: Bot, ev: Event) -> None:
    msg, err = await execute_rcon(ev.user_id, ev.user_pm, ev.group_id or "", ev.bot_id, ev.text)
    await bot.send(err if err is not None else (msg or "操作完成"))
