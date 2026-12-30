"""Minecraft RCON 远程命令执行与管理员管理触发器。"""

from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.models import Event

from .service import execute_rcon, add_rcon_admin, remove_rcon_admin
from ..utils.arg_parse import parse_cmd_args
from ..utils.user_select import extract_at_user_ids

sv_mc_rcon_admin = SV("MinecraftRCON管理", pm=0, priority=4)
sv_mc_rcon = SV("MinecraftRCON", priority=4)


def _parse_admin_target(ev: Event, usage: str) -> tuple[str | None, str | None]:
    at_users = extract_at_user_ids(ev)
    tokens, parse_err = parse_cmd_args(ev.text)
    if tokens is None:
        return None, parse_err if parse_err is not None else "参数解析失败"
    if at_users:
        if len(at_users) > 1 or tokens:
            return None, f"参数传递错误\n{usage}"
        user_id = at_users[0]
    else:
        if len(tokens) != 1:
            return None, f"参数传递错误\n{usage}"
        user_id = tokens[0].strip()

    if not user_id:
        return None, f"参数传递错误\n{usage}"
    return user_id, None


@sv_mc_rcon_admin.on_command("添加rcon管理员", block=True)
async def add_rcon_admin_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc添加rcon管理员 <@用户|用户ID>"
    user_id, err = _parse_admin_target(ev, usage)
    if user_id is None:
        await bot.send(err or f"参数传递错误\n{usage}")
        return

    msg, svc_err = add_rcon_admin(user_id, ev.group_id or "", is_global=False)
    await bot.send(svc_err if svc_err is not None else (msg or "操作完成"))


@sv_mc_rcon_admin.on_command("添加全局rcon管理员", block=True)
async def add_global_rcon_admin_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc添加全局rcon管理员 <@用户|用户ID>"
    user_id, err = _parse_admin_target(ev, usage)
    if user_id is None:
        await bot.send(err or f"参数传递错误\n{usage}")
        return

    msg, svc_err = add_rcon_admin(user_id, ev.group_id or "", is_global=True)
    await bot.send(svc_err if svc_err is not None else (msg or "操作完成"))


@sv_mc_rcon_admin.on_command("删除rcon管理员", block=True)
async def remove_rcon_admin_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc删除rcon管理员 <@用户|用户ID>"
    user_id, err = _parse_admin_target(ev, usage)
    if user_id is None:
        await bot.send(err or f"参数传递错误\n{usage}")
        return

    msg, svc_err = remove_rcon_admin(user_id, ev.group_id or "", is_global=False)
    await bot.send(svc_err if svc_err is not None else (msg or "操作完成"))


@sv_mc_rcon_admin.on_command("删除全局rcon管理员", block=True)
async def remove_global_rcon_admin_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc删除全局rcon管理员 <@用户|用户ID>"
    user_id, err = _parse_admin_target(ev, usage)
    if user_id is None:
        await bot.send(err or f"参数传递错误\n{usage}")
        return

    msg, svc_err = remove_rcon_admin(user_id, ev.group_id or "", is_global=True)
    await bot.send(svc_err if svc_err is not None else (msg or "操作完成"))


@sv_mc_rcon.on_command("rcon", block=True)
async def rcon_command(bot: Bot, ev: Event) -> None:
    msg, err = await execute_rcon(ev.user_id, ev.user_pm, ev.group_id or "", ev.bot_id, ev.text)
    await bot.send(err if err is not None else (msg or "操作完成"))
