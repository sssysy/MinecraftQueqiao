"""Minecraft 传送点管理与 TPA 命令入口。"""

from gsuid_core.sv import SV, get_plugin_available_prefix
from gsuid_core.bot import Bot
from gsuid_core.models import Event

from .service import (
    deny_tpa,
    accept_tpa,
    parse_coord,
    request_tpa,
    add_waypoint,
    remove_waypoint,
    format_waypoint_list,
    teleport_to_waypoint,
)
from ..utils.arg_parse import decode_arg, split_cmd_args
from ..mc_server.resolver import ResolvedServer, resolve_server_by_ref, resolve_target_server
from ..utils.adapter_bridge import is_known_mc_bot, get_adapter_server_status
from ..utils.database.user_bind import MCQQUserBind

_PREFIX = get_plugin_available_prefix("MinecraftQueqiao")

sv_mc_tp_admin = SV("Minecraft传送点管理", pm=2, priority=4)
sv_mc_tp = SV("Minecraft传送管理", priority=4)


async def _reply(bot: Bot, ev: Event, text: str) -> None:
    if is_known_mc_bot(ev.bot_id):
        await bot.target_send(text, "direct", ev.user_id)
    else:
        await bot.send(text)


async def _resolve_ev_server(ev: Event, ref: str | None) -> tuple[ResolvedServer | None, str | None]:
    if ref is not None:
        cleaned = ref.strip()
        if not cleaned:
            return None, "服务器标识不能为空"
        return await resolve_server_by_ref(cleaned)
    if is_known_mc_bot(ev.bot_id):
        status = get_adapter_server_status(ev.bot_id)
        if status is not None:
            return ResolvedServer(
                bot_id=status.bot_id,
                display_name=status.server_name.strip() or status.bot_id,
            ), None
        return ResolvedServer(bot_id=ev.bot_id, display_name=ev.bot_id), None
    return await resolve_target_server(ev.group_id or "", ev.bot_id, ref=None)


async def _resolve_actor_player(ev: Event) -> tuple[str | None, str | None]:
    if is_known_mc_bot(ev.bot_id):
        name = ev.user_id.strip()
        return (name, None) if name else (None, "未能识别当前玩家名")
    bind = await MCQQUserBind.get_by_user_id(ev.user_id)
    if bind is None or not bind.player_name.strip():
        return None, f"请先使用 {_PREFIX}绑定 <玩家名> 绑定角色"
    return bind.player_name.strip(), None


@sv_mc_tp_admin.on_command("添加传送点", block=True)
async def add_waypoint_command(bot: Bot, ev: Event) -> None:
    usage = f"用法：{_PREFIX}添加传送点 [服务器] <名称> <维度> <x> <y> <z>（空格请用 \\+）"
    tokens = split_cmd_args(ev.text)
    if len(tokens) == 5:
        ref: str | None = None
        offset = 0
    elif len(tokens) == 6:
        ref = decode_arg(tokens[0]).strip()
        offset = 1
    else:
        await _reply(bot, ev, f"参数传递错误\n{usage}")
        return

    name = decode_arg(tokens[offset])
    dimension = decode_arg(tokens[offset + 1])
    vx, err = parse_coord(decode_arg(tokens[offset + 2]), "X坐标")
    if err is not None or vx is None:
        await _reply(bot, ev, f"{err or 'X坐标不合法'}\n{usage}")
        return
    vy, err = parse_coord(decode_arg(tokens[offset + 3]), "Y坐标")
    if err is not None or vy is None:
        await _reply(bot, ev, f"{err or 'Y坐标不合法'}\n{usage}")
        return
    vz, err = parse_coord(decode_arg(tokens[offset + 4]), "Z坐标")
    if err is not None or vz is None:
        await _reply(bot, ev, f"{err or 'Z坐标不合法'}\n{usage}")
        return

    server, srv_err = await _resolve_ev_server(ev, ref)
    if srv_err is not None or server is None:
        await _reply(bot, ev, srv_err or "未找到目标服务器")
        return

    msg, add_err = await add_waypoint(server.bot_id, name, dimension, vx, vy, vz, creator=ev.user_id)
    await _reply(bot, ev, add_err if add_err is not None else (msg or "操作完成"))


@sv_mc_tp_admin.on_command("删除传送点", block=True)
async def remove_waypoint_command(bot: Bot, ev: Event) -> None:
    usage = f"用法：{_PREFIX}删除传送点 [服务器] <名称>（空格请用 \\+）"
    tokens = split_cmd_args(ev.text)
    if len(tokens) == 1:
        ref: str | None = None
        name = decode_arg(tokens[0])
    elif len(tokens) == 2:
        ref = decode_arg(tokens[0]).strip()
        name = decode_arg(tokens[1])
    else:
        await _reply(bot, ev, f"参数传递错误\n{usage}")
        return

    server, srv_err = await _resolve_ev_server(ev, ref)
    if srv_err is not None or server is None:
        await _reply(bot, ev, srv_err or "未找到目标服务器")
        return

    msg, del_err = await remove_waypoint(server.bot_id, name)
    await _reply(bot, ev, del_err if del_err is not None else (msg or "操作完成"))


@sv_mc_tp.on_command("传送点列表", block=True)
async def list_waypoints_command(bot: Bot, ev: Event) -> None:
    usage = f"用法：{_PREFIX}传送点列表 [服务器]（空格请用 \\+）"
    tokens = split_cmd_args(ev.text)
    if len(tokens) == 0:
        ref: str | None = None
    elif len(tokens) == 1:
        ref = decode_arg(tokens[0]).strip()
    else:
        await _reply(bot, ev, f"参数传递错误\n{usage}")
        return

    server, srv_err = await _resolve_ev_server(ev, ref)
    if srv_err is not None or server is None:
        await _reply(bot, ev, srv_err or "未找到目标服务器")
        return

    msg, list_err = await format_waypoint_list(server.bot_id)
    await _reply(bot, ev, list_err if list_err is not None else (msg or "当前服务器暂无传送点"))


@sv_mc_tp.on_command("传送", block=True)
async def teleport_command(bot: Bot, ev: Event) -> None:
    is_mc = is_known_mc_bot(ev.bot_id)
    usage = (
        f"用法：{_PREFIX}传送 <传送点> 或 {_PREFIX}传送 [服务器] <玩家名> <传送点>（空格请用 \\+）"
        if is_mc
        else f"用法：{_PREFIX}传送 [服务器] <玩家名> <传送点>（空格请用 \\+）"
    )
    tokens = split_cmd_args(ev.text)
    if len(tokens) == 1 and is_mc:
        ref: str | None = None
        player_name = ev.user_id.strip()
        waypoint_name = decode_arg(tokens[0])
    elif len(tokens) == 2:
        ref = None
        player_name = decode_arg(tokens[0])
        waypoint_name = decode_arg(tokens[1])
    elif len(tokens) == 3:
        ref = decode_arg(tokens[0]).strip()
        player_name = decode_arg(tokens[1])
        waypoint_name = decode_arg(tokens[2])
    else:
        await _reply(bot, ev, f"参数传递错误\n{usage}")
        return

    server, srv_err = await _resolve_ev_server(ev, ref)
    if srv_err is not None or server is None:
        await _reply(bot, ev, srv_err or "未找到目标服务器")
        return

    msg, tp_err = await teleport_to_waypoint(server.bot_id, player_name, waypoint_name)
    await _reply(bot, ev, tp_err if tp_err is not None else (msg or "操作完成"))


@sv_mc_tp.on_command("tpa", block=True)
async def tpa_command(bot: Bot, ev: Event) -> None:
    usage = f"用法：{_PREFIX}tpa <目标玩家>"
    tokens = split_cmd_args(ev.text)
    if len(tokens) != 1:
        await _reply(bot, ev, f"参数传递错误\n{usage}")
        return

    requester, actor_err = await _resolve_actor_player(ev)
    if actor_err is not None or requester is None:
        await _reply(bot, ev, actor_err or "未能识别当前玩家名")
        return

    server, srv_err = await _resolve_ev_server(ev, None)
    if srv_err is not None or server is None:
        await _reply(bot, ev, srv_err or "未找到目标服务器")
        return

    msg, tpa_err = await request_tpa(server.bot_id, requester, decode_arg(tokens[0]))
    await _reply(bot, ev, tpa_err if tpa_err is not None else (msg or "操作完成"))


@sv_mc_tp.on_command("tpaccept", block=True)
async def tpaccept_command(bot: Bot, ev: Event) -> None:
    usage = f"用法：{_PREFIX}tpaccept [请求者]"
    tokens = split_cmd_args(ev.text)
    if len(tokens) > 1:
        await _reply(bot, ev, f"参数传递错误\n{usage}")
        return

    target, actor_err = await _resolve_actor_player(ev)
    if actor_err is not None or target is None:
        await _reply(bot, ev, actor_err or "未能识别当前玩家名")
        return

    server, srv_err = await _resolve_ev_server(ev, None)
    if srv_err is not None or server is None:
        await _reply(bot, ev, srv_err or "未找到目标服务器")
        return

    requester = decode_arg(tokens[0]) if len(tokens) == 1 else None
    msg, tpa_err = await accept_tpa(server.bot_id, target, requester=requester)
    await _reply(bot, ev, tpa_err if tpa_err is not None else (msg or "操作完成"))


@sv_mc_tp.on_command("tpdeny", block=True)
async def tpdeny_command(bot: Bot, ev: Event) -> None:
    usage = f"用法：{_PREFIX}tpdeny [请求者]"
    tokens = split_cmd_args(ev.text)
    if len(tokens) > 1:
        await _reply(bot, ev, f"参数传递错误\n{usage}")
        return

    target, actor_err = await _resolve_actor_player(ev)
    if actor_err is not None or target is None:
        await _reply(bot, ev, actor_err or "未能识别当前玩家名")
        return

    server, srv_err = await _resolve_ev_server(ev, None)
    if srv_err is not None or server is None:
        await _reply(bot, ev, srv_err or "未找到目标服务器")
        return

    requester = decode_arg(tokens[0]) if len(tokens) == 1 else None
    msg, tpa_err = await deny_tpa(server.bot_id, target, requester=requester)
    await _reply(bot, ev, tpa_err if tpa_err is not None else (msg or "操作完成"))
