"""Minecraft 传送点管理与 TPA 命令入口。"""

from gsuid_core.sv import SV, get_plugin_available_prefix
from gsuid_core.bot import Bot
from gsuid_core.models import Event
from gsuid_core.ai_core.trigger_bridge import MockBot

from .service import (
    deny_tpa,
    accept_tpa,
    parse_coord,
    request_tpa,
    add_waypoint,
    remove_waypoint,
    format_waypoint_list,
    teleport_to_waypoint,
    resolve_online_player,
    get_player_pos_and_dimension,
)
from ..utils.arg_parse import parse_cmd_args
from ..utils.user_select import (
    PlayerIdentity,
    get_sender_uuid,
    normalize_player_uuid,
    get_sender_display_name,
)
from ..mc_server.resolver import ResolvedServer, resolve_server_by_ref, resolve_target_server
from ..utils.adapter_bridge import is_known_mc_bot, get_adapter_server_status
from ..utils.database.user_bind import MCQQUserBind

_PREFIX = get_plugin_available_prefix("MinecraftQueqiao")

sv_mc_tp_admin = SV("Minecraft传送点管理", pm=2, priority=4)
sv_mc_tp = SV("Minecraft传送管理", priority=4)


async def _reply(bot: Bot, ev: Event, text: str) -> None:
    if is_known_mc_bot(ev.bot_id) and not isinstance(bot, MockBot):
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


async def _resolve_actor_player(ev: Event) -> tuple[PlayerIdentity | None, str | None]:
    if is_known_mc_bot(ev.bot_id):
        name = get_sender_display_name(ev).strip()
        uid = get_sender_uuid(ev)
        if not name and uid is None:
            return None, "未能识别当前玩家"
        return PlayerIdentity(name=name, uuid=uid), None
    bind = await MCQQUserBind.get_by_user_id(ev.user_id)
    if bind is None or not bind.player_name.strip():
        return None, f"请先使用 {_PREFIX}绑定 <玩家名> 绑定角色"
    return PlayerIdentity(name=bind.player_name.strip(), uuid=normalize_player_uuid(bind.player_uuid)), None


async def _try_resolve_actor_player(ev: Event) -> PlayerIdentity | None:
    player, _ = await _resolve_actor_player(ev)
    return player


async def _resolve_live_actor(
    ev: Event,
    server_bot_id: str,
    actor: PlayerIdentity,
) -> tuple[PlayerIdentity | None, str | None]:
    if is_known_mc_bot(ev.bot_id) and actor.uuid is not None:
        return actor, None
    return await resolve_online_player(server_bot_id, actor.name, label="玩家")


async def _resolve_waypoint_owner_key(
    ev: Event,
    server_bot_id: str,
    actor: PlayerIdentity,
) -> str:
    if actor.uuid is not None:
        return actor.key
    live_actor, _ = await _resolve_live_actor(ev, server_bot_id, actor)
    return live_actor.key if live_actor is not None else actor.key


async def _handle_add_waypoint(bot: Bot, ev: Event, *, is_global: bool) -> None:
    cmd_name = "添加全局传送点" if is_global else "添加传送点"
    usage = (
        f"用法：{_PREFIX}{cmd_name} [服务器] <名称>（自动读取当前位置）"
        f" | {_PREFIX}{cmd_name} <名称> <x> <y> <z>（自动读取当前维度）"
        f" | {_PREFIX}{cmd_name} [服务器] <名称> <维度> <x> <y> <z>（含空格请用引号包裹）"
    )
    tokens, parse_err = parse_cmd_args(ev.text)
    if tokens is None:
        await _reply(bot, ev, parse_err if parse_err is not None else "参数解析失败")
        return
    ref: str | None = None
    explicit_dim: str | None = None
    explicit_coords: tuple[float, float, float] | None = None

    if len(tokens) == 1:
        name = tokens[0]
    elif len(tokens) == 2:
        ref = tokens[0].strip()
        name = tokens[1]
    elif len(tokens) == 4:
        name = tokens[0]
        vx, err = parse_coord(tokens[1], "X坐标")
        if err is not None or vx is None:
            await _reply(bot, ev, f"{err or 'X坐标不合法'}\n{usage}")
            return
        vy, err = parse_coord(tokens[2], "Y坐标")
        if err is not None or vy is None:
            await _reply(bot, ev, f"{err or 'Y坐标不合法'}\n{usage}")
            return
        vz, err = parse_coord(tokens[3], "Z坐标")
        if err is not None or vz is None:
            await _reply(bot, ev, f"{err or 'Z坐标不合法'}\n{usage}")
            return
        explicit_coords = (vx, vy, vz)
    elif len(tokens) in (5, 6):
        offset = 1 if len(tokens) == 6 else 0
        if offset == 1:
            ref = tokens[0].strip()
        name = tokens[offset]
        explicit_dim = tokens[offset + 1]
        vx, err = parse_coord(tokens[offset + 2], "X坐标")
        if err is not None or vx is None:
            await _reply(bot, ev, f"{err or 'X坐标不合法'}\n{usage}")
            return
        vy, err = parse_coord(tokens[offset + 3], "Y坐标")
        if err is not None or vy is None:
            await _reply(bot, ev, f"{err or 'Y坐标不合法'}\n{usage}")
            return
        vz, err = parse_coord(tokens[offset + 4], "Z坐标")
        if err is not None or vz is None:
            await _reply(bot, ev, f"{err or 'Z坐标不合法'}\n{usage}")
            return
        explicit_coords = (vx, vy, vz)
    else:
        await _reply(bot, ev, f"参数传递错误\n{usage}")
        return

    owner_player = ""
    actor: PlayerIdentity | None = None
    if not is_global or explicit_dim is None or explicit_coords is None:
        actor, actor_err = await _resolve_actor_player(ev)
        if actor_err is not None or actor is None:
            await _reply(bot, ev, actor_err or "未能识别当前玩家")
            return
        if not is_global:
            owner_player = actor.key

    server, srv_err = await _resolve_ev_server(ev, ref)
    if srv_err is not None or server is None:
        await _reply(bot, ev, srv_err or "未找到目标服务器")
        return

    if explicit_dim is None or explicit_coords is None:
        if actor is None:
            await _reply(bot, ev, "未能识别当前玩家")
            return
        live_actor, live_err = await _resolve_live_actor(ev, server.bot_id, actor)
        if live_err is not None or live_actor is None:
            await _reply(bot, ev, live_err or "未能识别当前在线玩家")
            return
        if not is_global:
            owner_player = live_actor.key
        pos_info, pos_err = await get_player_pos_and_dimension(
            server.bot_id,
            live_actor.name,
            player_uuid=live_actor.uuid,
        )
        if pos_err is not None or pos_info is None:
            await _reply(bot, ev, pos_err or "无法读取玩家当前位置")
            return
        px, py, pz, pdim = pos_info
        dimension = explicit_dim if explicit_dim is not None else pdim
        vx, vy, vz = explicit_coords if explicit_coords is not None else (px, py, pz)
    else:
        dimension = explicit_dim
        vx, vy, vz = explicit_coords
        if not is_global and actor is not None:
            owner_player = await _resolve_waypoint_owner_key(ev, server.bot_id, actor)

    creator = get_sender_display_name(ev) if is_known_mc_bot(ev.bot_id) else ev.user_id
    msg, add_err = await add_waypoint(
        server.bot_id,
        name,
        dimension,
        vx,
        vy,
        vz,
        creator=creator,
        is_global=is_global,
        owner_player=owner_player,
    )
    await _reply(bot, ev, add_err if add_err is not None else (msg or "操作完成"))


async def _handle_remove_waypoint(bot: Bot, ev: Event, *, is_global: bool) -> None:
    cmd_name = "删除全局传送点" if is_global else "删除传送点"
    usage = f"用法：{_PREFIX}{cmd_name} [服务器] <名称>（含空格请用引号包裹）"
    tokens, parse_err = parse_cmd_args(ev.text)
    if tokens is None:
        await _reply(bot, ev, parse_err if parse_err is not None else "参数解析失败")
        return
    if len(tokens) == 1:
        ref: str | None = None
        name = tokens[0]
    elif len(tokens) == 2:
        ref = tokens[0].strip()
        name = tokens[1]
    else:
        await _reply(bot, ev, f"参数传递错误\n{usage}")
        return

    owner_player = ""
    actor: PlayerIdentity | None = None
    if not is_global:
        actor, actor_err = await _resolve_actor_player(ev)
        if actor_err is not None or actor is None:
            await _reply(bot, ev, actor_err or "未能识别当前玩家")
            return

    server, srv_err = await _resolve_ev_server(ev, ref)
    if srv_err is not None or server is None:
        await _reply(bot, ev, srv_err or "未找到目标服务器")
        return

    if not is_global and actor is not None:
        owner_player = await _resolve_waypoint_owner_key(ev, server.bot_id, actor)

    msg, del_err = await remove_waypoint(
        server.bot_id,
        name,
        is_global=is_global,
        owner_player=owner_player,
    )
    await _reply(bot, ev, del_err if del_err is not None else (msg or "操作完成"))


@sv_mc_tp_admin.on_command("添加全局传送点", block=True)
async def add_global_waypoint_command(bot: Bot, ev: Event) -> None:
    await _handle_add_waypoint(bot, ev, is_global=True)


@sv_mc_tp_admin.on_command("删除全局传送点", block=True)
async def remove_global_waypoint_command(bot: Bot, ev: Event) -> None:
    await _handle_remove_waypoint(bot, ev, is_global=True)


@sv_mc_tp.on_command("添加传送点", block=True)
async def add_waypoint_command(bot: Bot, ev: Event) -> None:
    await _handle_add_waypoint(bot, ev, is_global=False)


@sv_mc_tp.on_command("删除传送点", block=True)
async def remove_waypoint_command(bot: Bot, ev: Event) -> None:
    await _handle_remove_waypoint(bot, ev, is_global=False)


@sv_mc_tp.on_command(
    "传送点列表",
    block=True,
    to_ai="""查看MC服务器可用传送点列表

当用户询问 Minecraft 服务器有哪些传送点、全局传送点或个人传送点时调用（对应命令前缀 mc，需安装 MCAdapter）。

Args:
    text: 可选服务器标识（bot_id 或服名），留空查询当前默认服务器；含空格请用引号包裹。
          例如 ""、"survival"、'"我的 生存服"'
""",
    covers=["传送点列表", "MC传送点", "有哪些传送点", "查看坐标点", "waypoint列表"],
    aliases=["MC·传送点列表", "MC·查看可用传送点"],
)
async def list_waypoints_command(bot: Bot, ev: Event) -> None:
    usage = f"用法：{_PREFIX}传送点列表 [服务器]（含空格请用引号包裹）"
    tokens, parse_err = parse_cmd_args(ev.text)
    if tokens is None:
        await _reply(bot, ev, parse_err if parse_err is not None else "参数解析失败")
        return
    if len(tokens) == 0:
        ref: str | None = None
    elif len(tokens) == 1:
        ref = tokens[0].strip()
    else:
        await _reply(bot, ev, f"参数传递错误\n{usage}")
        return

    server, srv_err = await _resolve_ev_server(ev, ref)
    if srv_err is not None or server is None:
        await _reply(bot, ev, srv_err or "未找到目标服务器")
        return

    actor = await _try_resolve_actor_player(ev)
    owner_player = await _resolve_waypoint_owner_key(ev, server.bot_id, actor) if actor is not None else ""
    msg, list_err = await format_waypoint_list(server.bot_id, owner_player=owner_player)
    await _reply(bot, ev, list_err if list_err is not None else (msg or "当前服务器暂无可用传送点"))


@sv_mc_tp.on_command("传送", block=True)
async def teleport_command(bot: Bot, ev: Event) -> None:
    usage = f"用法：{_PREFIX}传送 <传送点> 或 {_PREFIX}传送 [服务器] <玩家名> <传送点>（含空格请用引号包裹）"
    tokens, parse_err = parse_cmd_args(ev.text)
    if tokens is None:
        await _reply(bot, ev, parse_err if parse_err is not None else "参数解析失败")
        return
    actor = await _try_resolve_actor_player(ev)
    raw_target: str | None = None
    if len(tokens) == 1:
        if actor is None:
            _, actor_err = await _resolve_actor_player(ev)
            await _reply(bot, ev, actor_err or "未能识别当前玩家")
            return
        ref: str | None = None
        waypoint_name = tokens[0]
    elif len(tokens) == 2:
        ref = None
        raw_target = tokens[0]
        waypoint_name = tokens[1]
    elif len(tokens) == 3:
        ref = tokens[0].strip()
        raw_target = tokens[1]
        waypoint_name = tokens[2]
    else:
        await _reply(bot, ev, f"参数传递错误\n{usage}")
        return

    server, srv_err = await _resolve_ev_server(ev, ref)
    if srv_err is not None or server is None:
        await _reply(bot, ev, srv_err or "未找到目标服务器")
        return

    if raw_target is None:
        if actor is None:
            await _reply(bot, ev, "未能识别当前玩家")
            return
        target, target_err = await _resolve_live_actor(ev, server.bot_id, actor)
    else:
        target, target_err = await resolve_online_player(server.bot_id, raw_target, label="目标玩家")
    if target_err is not None or target is None:
        await _reply(bot, ev, target_err or "未找到目标在线玩家")
        return

    actor_uuid: str | None = actor.uuid if actor is not None else None
    if actor is not None and actor_uuid is None:
        if raw_target is None or actor.name.lower() == target.name.lower():
            actor_uuid = target.uuid

    msg, tp_err = await teleport_to_waypoint(
        server.bot_id,
        target.name,
        waypoint_name,
        player_uuid=target.uuid,
        actor_player=actor.name if actor is not None else None,
        actor_uuid=actor_uuid,
        is_admin=ev.user_pm <= 2,
    )
    await _reply(bot, ev, tp_err if tp_err is not None else (msg or "操作完成"))


@sv_mc_tp.on_command("tpa", block=True)
async def tpa_command(bot: Bot, ev: Event) -> None:
    usage = f"用法：{_PREFIX}tpa <目标玩家>"
    tokens, parse_err = parse_cmd_args(ev.text)
    if tokens is None:
        await _reply(bot, ev, parse_err if parse_err is not None else "参数解析失败")
        return
    if len(tokens) != 1:
        await _reply(bot, ev, f"参数传递错误\n{usage}")
        return

    actor, actor_err = await _resolve_actor_player(ev)
    if actor_err is not None or actor is None:
        await _reply(bot, ev, actor_err or "未能识别当前玩家")
        return

    server, srv_err = await _resolve_ev_server(ev, None)
    if srv_err is not None or server is None:
        await _reply(bot, ev, srv_err or "未找到目标服务器")
        return

    requester, req_err = await _resolve_live_actor(ev, server.bot_id, actor)
    if req_err is not None or requester is None:
        await _reply(bot, ev, req_err or "未能识别请求者在线玩家")
        return

    target, tgt_err = await resolve_online_player(server.bot_id, tokens[0], label="目标玩家")
    if tgt_err is not None or target is None:
        await _reply(bot, ev, tgt_err or "未找到目标在线玩家")
        return

    msg, tpa_err = await request_tpa(
        server.bot_id,
        requester.name,
        target.name,
        requester_uuid=requester.uuid,
        target_uuid=target.uuid,
    )
    await _reply(bot, ev, tpa_err if tpa_err is not None else (msg or "操作完成"))


@sv_mc_tp.on_command("tpaccept", block=True)
async def tpaccept_command(bot: Bot, ev: Event) -> None:
    usage = f"用法：{_PREFIX}tpaccept [请求者]"
    tokens, parse_err = parse_cmd_args(ev.text)
    if tokens is None:
        await _reply(bot, ev, parse_err if parse_err is not None else "参数解析失败")
        return
    if len(tokens) > 1:
        await _reply(bot, ev, f"参数传递错误\n{usage}")
        return

    actor, actor_err = await _resolve_actor_player(ev)
    if actor_err is not None or actor is None:
        await _reply(bot, ev, actor_err or "未能识别当前玩家")
        return

    server, srv_err = await _resolve_ev_server(ev, None)
    if srv_err is not None or server is None:
        await _reply(bot, ev, srv_err or "未找到目标服务器")
        return

    target, tgt_err = await _resolve_live_actor(ev, server.bot_id, actor)
    if tgt_err is not None or target is None:
        await _reply(bot, ev, tgt_err or "未能识别当前在线玩家")
        return

    raw_req = tokens[0] if len(tokens) == 1 else None
    req_uuid = normalize_player_uuid(raw_req)
    msg, tpa_err = await accept_tpa(
        server.bot_id,
        target.name,
        requester=None if req_uuid is not None else raw_req,
        target_uuid=target.uuid,
        requester_uuid=req_uuid,
    )
    await _reply(bot, ev, tpa_err if tpa_err is not None else (msg or "操作完成"))


@sv_mc_tp.on_command("tpdeny", block=True)
async def tpdeny_command(bot: Bot, ev: Event) -> None:
    usage = f"用法：{_PREFIX}tpdeny [请求者]"
    tokens, parse_err = parse_cmd_args(ev.text)
    if tokens is None:
        await _reply(bot, ev, parse_err if parse_err is not None else "参数解析失败")
        return
    if len(tokens) > 1:
        await _reply(bot, ev, f"参数传递错误\n{usage}")
        return

    actor, actor_err = await _resolve_actor_player(ev)
    if actor_err is not None or actor is None:
        await _reply(bot, ev, actor_err or "未能识别当前玩家")
        return

    server, srv_err = await _resolve_ev_server(ev, None)
    if srv_err is not None or server is None:
        await _reply(bot, ev, srv_err or "未找到目标服务器")
        return

    live_target, _ = await _resolve_live_actor(ev, server.bot_id, actor)
    resolved_target = live_target if live_target is not None else actor
    raw_req = tokens[0] if len(tokens) == 1 else None
    req_uuid = normalize_player_uuid(raw_req)
    msg, tpa_err = await deny_tpa(
        server.bot_id,
        resolved_target.name,
        requester=None if req_uuid is not None else raw_req,
        target_uuid=resolved_target.uuid,
        requester_uuid=req_uuid,
    )
    await _reply(bot, ev, tpa_err if tpa_err is not None else (msg or "操作完成"))
