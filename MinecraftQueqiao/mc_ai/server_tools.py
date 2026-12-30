"""Minecraft 服内互动、传送点、TPA 与 RCON 的 AI 工具封装（依赖 MCAdapter）。"""

from pydantic_ai import RunContext

from gsuid_core.models import Event
from gsuid_core.ai_core.models import ToolContext
from gsuid_core.ai_core.register import ai_tools

from ..mc_tp.service import (
    deny_tpa,
    accept_tpa,
    request_tpa,
    add_waypoint,
    remove_waypoint,
    teleport_to_waypoint,
    resolve_online_player,
    get_player_pos_and_dimension,
)
from ..mc_rcon.service import execute_rcon, is_rcon_admin, _resolve_rcon_target
from ..utils.mc_filter import is_command_allowed
from ..utils.user_select import (
    PlayerIdentity,
    get_sender_uuid,
    normalize_player_uuid,
    get_sender_display_name,
)
from ..mc_server.resolver import ResolvedServer, resolve_server_by_ref, resolve_target_server
from ..mc_config.mc_config import get_bool_config, get_str_list_config
from ..mc_interact.service import send_title, send_actionbar, send_broadcast, send_private_message
from ..utils.adapter_bridge import is_known_mc_bot, is_adapter_available, get_adapter_server_status
from ..utils.database.user_bind import MCQQUserBind


def _adapter_visible(ctx: RunContext[ToolContext]) -> bool:
    _ = ctx
    return is_adapter_available()


def _check_admin_pm(ev: Event | None) -> tuple[bool, str]:
    if ev is None or ev.user_pm > 2:
        return False, "无操作权限（需要群管理员或更高权限）"
    return True, ""


def _rcon_visible(ctx: RunContext[ToolContext]) -> bool:
    if not is_adapter_available():
        return False
    ev = ctx.deps.ev if ctx.deps is not None else None
    if ev is None:
        return False
    return ev.user_pm == 0 or is_rcon_admin(ev.user_id, ev.group_id or "")


async def _check_rcon_access(
    ev: Event | None,
    command: str = "",
    server_ref: str | None = None,
) -> tuple[bool, str]:
    if ev is None or (ev.user_pm != 0 and not is_rcon_admin(ev.user_id, ev.group_id or "")):
        return False, "无 RCON 操作权限"
    cleaned = command.strip()
    if not cleaned:
        return True, ""
    if server_ref is not None and server_ref.strip():
        cmd_to_check = cleaned
    else:
        target, _ = await _resolve_rcon_target(ev.group_id or "", ev.bot_id, cleaned.split())
        cmd_to_check = target[1] if target is not None else cleaned
    whitelist_mode = get_bool_config("rcon_whitelist_mode", default=False)
    filter_list = get_str_list_config("rcon_filter_list")
    if not is_command_allowed(cmd_to_check, filter_list, whitelist_mode=whitelist_mode):
        return False, "该指令不在白名单中" if whitelist_mode else "该指令已被黑名单屏蔽"
    return True, ""


def _effective_server_ref(ev: Event, server_ref: str | None) -> str | None:
    if server_ref is not None:
        return server_ref
    if is_known_mc_bot(ev.bot_id):
        return ev.bot_id
    return None


async def _resolve_ev_server(ev: Event, ref: str | None) -> tuple[ResolvedServer | None, str | None]:
    if ref is not None:
        cleaned = ref.strip()
        if not cleaned:
            return None, "服务器标识不能为空"
        return await resolve_server_by_ref(cleaned)
    if is_known_mc_bot(ev.bot_id):
        status = get_adapter_server_status(ev.bot_id)
        if status is not None:
            return (
                ResolvedServer(
                    bot_id=status.bot_id,
                    display_name=status.server_name.strip() or status.bot_id,
                ),
                None,
            )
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
        return None, "请先使用 mc绑定 <玩家名> 绑定角色"
    return PlayerIdentity(name=bind.player_name.strip(), uuid=normalize_player_uuid(bind.player_uuid)), None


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


@ai_tools(
    category="default",
    capability_domain="MC服内互动",
    covers=["向 Minecraft 服务器全服聊天栏发送广播消息（需安装 MCAdapter 与群管理员权限）"],
    aliases=["MC·服内广播", "MC·全服播报", "MC·发广播"],
    visible_when=_adapter_visible,
    check_func=_check_admin_pm,
    code_callable=False,
)
async def broadcast_mc_message(
    ev: Event,
    message: str,
    server_ref: str | None = None,
) -> str:
    """向 Minecraft 服务器发送全服聊天栏广播消息（需安装 MCAdapter 与群管理员权限）。

    Args:
        ev: 触发事件上下文，用于解析目标服务器。
        message: 要广播的文本消息。
        server_ref: 可选服务器 bot_id；不填时使用当前群默认服务器或当前 MC 服务器。

    Returns:
        发送结果或错误原因。
    """
    msg, err = await send_broadcast(
        ev.group_id or "",
        ev.bot_id,
        message,
        server_ref=_effective_server_ref(ev, server_ref),
    )
    return err if err is not None else (msg or "操作完成")


@ai_tools(
    category="default",
    capability_domain="MC服内互动",
    covers=["向 Minecraft 服务器在线玩家发送物品栏上方动作栏提示（需安装 MCAdapter 与群管理员权限）"],
    aliases=["MC·动作栏消息", "MC·Actionbar提醒", "MC·发动作栏"],
    visible_when=_adapter_visible,
    check_func=_check_admin_pm,
    code_callable=False,
)
async def send_mc_actionbar(
    ev: Event,
    message: str,
    server_ref: str | None = None,
) -> str:
    """向 Minecraft 服务器发送动作栏消息（需安装 MCAdapter 与群管理员权限）。

    Args:
        ev: 触发事件上下文，用于解析目标服务器。
        message: 显示在玩家物品栏上方的动作栏文本。
        server_ref: 可选服务器 bot_id；不填时使用当前群默认服务器或当前 MC 服务器。

    Returns:
        发送结果或错误原因。
    """
    msg, err = await send_actionbar(
        ev.group_id or "",
        ev.bot_id,
        message,
        server_ref=_effective_server_ref(ev, server_ref),
    )
    return err if err is not None else (msg or "操作完成")


@ai_tools(
    category="default",
    capability_domain="MC服内互动",
    covers=["向 Minecraft 服务器在线玩家屏幕中央发送主副标题提示（需安装 MCAdapter 与群管理员权限）"],
    aliases=["MC·发送标题", "MC·全服标题", "MC·屏幕弹窗标题"],
    visible_when=_adapter_visible,
    check_func=_check_admin_pm,
    code_callable=False,
)
async def send_mc_title(
    ev: Event,
    title: str,
    subtitle: str | None = None,
    server_ref: str | None = None,
) -> str:
    """向 Minecraft 服务器发送全服屏幕标题（需安装 MCAdapter 与群管理员权限）。

    Args:
        ev: 触发事件上下文，用于解析目标服务器。
        title: 主标题文本。
        subtitle: 可选副标题文本。
        server_ref: 可选服务器 bot_id；不填时使用当前群默认服务器或当前 MC 服务器。

    Returns:
        发送结果或错误原因。
    """
    msg, err = await send_title(
        ev.group_id or "",
        ev.bot_id,
        title,
        subtitle,
        server_ref=_effective_server_ref(ev, server_ref),
    )
    return err if err is not None else (msg or "操作完成")


@ai_tools(
    category="default",
    capability_domain="MC服内互动",
    covers=["向 Minecraft 服务器内指定在线玩家发送私聊消息（需安装 MCAdapter）"],
    aliases=["MC·玩家私聊", "MC·发私信", "MC·服内私聊"],
    visible_when=_adapter_visible,
    code_callable=False,
)
async def send_mc_private_msg(
    ev: Event,
    nickname: str,
    message: str,
    server_ref: str | None = None,
) -> str:
    """向 Minecraft 服务器内指定玩家发送私聊消息（需安装 MCAdapter）。

    Args:
        ev: 触发事件上下文，用于解析目标服务器。
        nickname: 目标在线玩家昵称。
        message: 私聊消息正文。
        server_ref: 可选服务器 bot_id；不填时使用当前群默认服务器或当前 MC 服务器。

    Returns:
        发送结果或错误原因。
    """
    msg, err = await send_private_message(
        ev.group_id or "",
        ev.bot_id,
        nickname,
        message,
        server_ref=_effective_server_ref(ev, server_ref),
    )
    return err if err is not None else (msg or "操作完成")


@ai_tools(
    category="default",
    capability_domain="MC传送",
    covers=["新增或更新 Minecraft 私有或全局传送点，缺省坐标或维度时自动读取玩家位置（需安装 MCAdapter）"],
    aliases=["MC·添加传送点", "MC·保存坐标点", "MC·新增路标"],
    visible_when=_adapter_visible,
    code_callable=False,
)
async def add_mc_waypoint(
    ev: Event,
    name: str,
    dimension: str | None = None,
    x: float | None = None,
    y: float | None = None,
    z: float | None = None,
    is_global: bool = False,
    server_ref: str | None = None,
) -> str:
    """新增或更新 Minecraft 传送点（私有或全局，需安装 MCAdapter）。

    Args:
        ev: 触发事件上下文，用于解析目标服务器与当前玩家。
        name: 传送点名称（不能含空格或控制字符）。
        dimension: 可选维度（overworld/the_nether/the_end 或 namespace:path）；留空时自动读取当前维度。
        x: 可选 X 坐标；x/y/z 需同时填写或同时留空（留空时自动读取当前位置）。
        y: 可选 Y 坐标。
        z: 可选 Z 坐标。
        is_global: 是否为全局传送点，默认 False（私有）；True 需群管理员或更高权限。
        server_ref: 可选服务器 bot_id；不填时使用当前群默认服务器或当前 MC 服务器。

    Returns:
        操作结果或错误原因。
    """
    if is_global and ev.user_pm > 2:
        return "无操作权限（添加全局传送点需要群管理员或更高权限）"

    coords_provided = (x is not None, y is not None, z is not None)
    if any(coords_provided) and not all(coords_provided):
        return "请同时提供 x、y、z 三个坐标，或全部留空以自动读取当前位置"

    owner_player = ""
    actor: PlayerIdentity | None = None
    need_actor = (not is_global) or dimension is None or x is None
    if need_actor:
        actor, actor_err = await _resolve_actor_player(ev)
        if actor_err is not None or actor is None:
            return actor_err or "未能识别当前玩家"
        if not is_global:
            owner_player = actor.key

    server, srv_err = await _resolve_ev_server(ev, server_ref)
    if srv_err is not None or server is None:
        return srv_err or "未找到目标服务器"

    if dimension is None or x is None or y is None or z is None:
        if actor is None:
            return "未能识别当前玩家"
        live_actor, live_err = await _resolve_live_actor(ev, server.bot_id, actor)
        if live_err is not None or live_actor is None:
            return live_err or "未能识别当前在线玩家"
        if not is_global:
            owner_player = live_actor.key
        pos_info, pos_err = await get_player_pos_and_dimension(
            server.bot_id,
            live_actor.name,
            player_uuid=live_actor.uuid,
        )
        if pos_err is not None or pos_info is None:
            return pos_err or "无法读取玩家当前位置"
        px, py, pz, pdim = pos_info
        final_dim = dimension if dimension is not None else pdim
        final_x, final_y, final_z = (x, y, z) if (x is not None and y is not None and z is not None) else (px, py, pz)
    else:
        final_dim = dimension
        final_x, final_y, final_z = x, y, z
        if not is_global and actor is not None:
            owner_player = await _resolve_waypoint_owner_key(ev, server.bot_id, actor)

    creator = get_sender_display_name(ev) if is_known_mc_bot(ev.bot_id) else ev.user_id
    msg, add_err = await add_waypoint(
        server.bot_id,
        name,
        final_dim,
        final_x,
        final_y,
        final_z,
        creator=creator,
        is_global=is_global,
        owner_player=owner_player,
    )
    return add_err if add_err is not None else (msg or "操作完成")


@ai_tools(
    category="default",
    capability_domain="MC传送",
    covers=["删除 Minecraft 服务器中的私有或全局传送点（需安装 MCAdapter）"],
    aliases=["MC·删除传送点", "MC·移除坐标点", "MC·清除路标"],
    visible_when=_adapter_visible,
    code_callable=False,
)
async def remove_mc_waypoint(
    ev: Event,
    name: str,
    is_global: bool = False,
    server_ref: str | None = None,
) -> str:
    """删除 Minecraft 传送点（需安装 MCAdapter）。

    Args:
        ev: 触发事件上下文，用于解析目标服务器与归属玩家。
        name: 要删除的传送点名称。
        is_global: 是否为全局传送点，默认 False（私有）；True 需群管理员或更高权限。
        server_ref: 可选服务器 bot_id；不填时使用当前群默认服务器或当前 MC 服务器。

    Returns:
        操作结果或错误原因。
    """
    if is_global and ev.user_pm > 2:
        return "无操作权限（删除全局传送点需要群管理员或更高权限）"

    owner_player = ""
    actor: PlayerIdentity | None = None
    if not is_global:
        actor, actor_err = await _resolve_actor_player(ev)
        if actor_err is not None or actor is None:
            return actor_err or "未能识别当前玩家"

    server, srv_err = await _resolve_ev_server(ev, server_ref)
    if srv_err is not None or server is None:
        return srv_err or "未找到目标服务器"

    if not is_global and actor is not None:
        owner_player = await _resolve_waypoint_owner_key(ev, server.bot_id, actor)

    msg, del_err = await remove_waypoint(
        server.bot_id,
        name,
        is_global=is_global,
        owner_player=owner_player,
    )
    return del_err if del_err is not None else (msg or "操作完成")


@ai_tools(
    category="default",
    capability_domain="MC传送",
    covers=["将自己或指定 Minecraft 玩家传送到已保存的传送点（需安装 MCAdapter）"],
    aliases=["MC·传送至传送点", "MC·前往路标", "MC·执行传送"],
    visible_when=_adapter_visible,
    code_callable=False,
)
async def teleport_mc_waypoint(
    ev: Event,
    waypoint_name: str,
    player_name: str | None = None,
    server_ref: str | None = None,
) -> str:
    """将玩家传送到指定 Minecraft 传送点（需安装 MCAdapter）。

    Args:
        ev: 触发事件上下文，用于解析目标服务器与操作者身份。
        waypoint_name: 目标传送点名称。
        player_name: 可选目标玩家名；留空时传送当前触发者已绑定的角色。
        server_ref: 可选服务器 bot_id；不填时使用当前群默认服务器或当前 MC 服务器。

    Returns:
        传送结果或错误原因。
    """
    actor, actor_err = await _resolve_actor_player(ev)
    if player_name is None:
        if actor_err is not None or actor is None:
            return actor_err or "未能识别当前玩家"
        raw_target: str | None = None
    else:
        raw_target = player_name.strip()
        if not raw_target:
            return "玩家标识不能为空"

    server, srv_err = await _resolve_ev_server(ev, server_ref)
    if srv_err is not None or server is None:
        return srv_err or "未找到目标服务器"

    if raw_target is None:
        if actor is None:
            return "未能识别当前玩家"
        target_player, target_err = await _resolve_live_actor(ev, server.bot_id, actor)
    else:
        target_player, target_err = await resolve_online_player(server.bot_id, raw_target, label="目标玩家")
    if target_err is not None or target_player is None:
        return target_err or "未找到目标在线玩家"

    actor_uuid: str | None = actor.uuid if actor is not None else None
    if actor is not None and actor_uuid is None:
        if raw_target is None or actor.name.lower() == target_player.name.lower():
            actor_uuid = target_player.uuid

    msg, tp_err = await teleport_to_waypoint(
        server.bot_id,
        target_player.name,
        waypoint_name,
        player_uuid=target_player.uuid,
        actor_player=actor.name if actor is not None else None,
        actor_uuid=actor_uuid,
        is_admin=ev.user_pm <= 2,
    )
    return tp_err if tp_err is not None else (msg or "操作完成")


@ai_tools(
    category="default",
    capability_domain="MC传送",
    covers=["向指定 Minecraft 在线玩家发起 TPA 传送请求（需安装 MCAdapter）"],
    aliases=["MC·发起TPA", "MC·请求传送到玩家", "MC·申请传送"],
    visible_when=_adapter_visible,
    code_callable=False,
)
async def request_mc_tpa(
    ev: Event,
    target_player: str,
    server_ref: str | None = None,
) -> str:
    """向指定 Minecraft 玩家发起 TPA 传送请求（需安装 MCAdapter）。

    Args:
        ev: 触发事件上下文，用于解析请求者玩家名与目标服务器。
        target_player: 目标玩家昵称。
        server_ref: 可选服务器 bot_id；不填时使用当前群默认服务器或当前 MC 服务器。

    Returns:
        请求结果或错误原因。
    """
    actor, actor_err = await _resolve_actor_player(ev)
    if actor_err is not None or actor is None:
        return actor_err or "未能识别当前玩家"

    server, srv_err = await _resolve_ev_server(ev, server_ref)
    if srv_err is not None or server is None:
        return srv_err or "未找到目标服务器"

    requester, req_err = await _resolve_live_actor(ev, server.bot_id, actor)
    if req_err is not None or requester is None:
        return req_err or "未能识别请求者在线玩家"

    target, tgt_err = await resolve_online_player(server.bot_id, target_player, label="目标玩家")
    if tgt_err is not None or target is None:
        return tgt_err or "未找到目标在线玩家"

    msg, tpa_err = await request_tpa(
        server.bot_id,
        requester.name,
        target.name,
        requester_uuid=requester.uuid,
        target_uuid=target.uuid,
    )
    return tpa_err if tpa_err is not None else (msg or "操作完成")


@ai_tools(
    category="default",
    capability_domain="MC传送",
    covers=["接受待处理的 Minecraft TPA 传送请求并将对方传送到自己位置（需安装 MCAdapter）"],
    aliases=["MC·接受TPA", "MC·同意传送请求", "MC·接收传送"],
    visible_when=_adapter_visible,
    code_callable=False,
)
async def accept_mc_tpa(
    ev: Event,
    requester: str | None = None,
    server_ref: str | None = None,
) -> str:
    """接受待处理的 Minecraft TPA 传送请求（需安装 MCAdapter）。

    Args:
        ev: 触发事件上下文，用于解析当前玩家与目标服务器。
        requester: 可选请求者玩家名；留空时接受最近一条待处理请求。
        server_ref: 可选服务器 bot_id；不填时使用当前群默认服务器或当前 MC 服务器。

    Returns:
        处理结果或错误原因。
    """
    actor, actor_err = await _resolve_actor_player(ev)
    if actor_err is not None or actor is None:
        return actor_err or "未能识别当前玩家"

    server, srv_err = await _resolve_ev_server(ev, server_ref)
    if srv_err is not None or server is None:
        return srv_err or "未找到目标服务器"

    target, tgt_err = await _resolve_live_actor(ev, server.bot_id, actor)
    if tgt_err is not None or target is None:
        return tgt_err or "未能识别当前在线玩家"

    req_uuid = normalize_player_uuid(requester)
    msg, tpa_err = await accept_tpa(
        server.bot_id,
        target.name,
        requester=None if req_uuid is not None else requester,
        target_uuid=target.uuid,
        requester_uuid=req_uuid,
    )
    return tpa_err if tpa_err is not None else (msg or "操作完成")


@ai_tools(
    category="default",
    capability_domain="MC传送",
    covers=["拒绝待处理的 Minecraft TPA 传送请求（需安装 MCAdapter）"],
    aliases=["MC·拒绝TPA", "MC·驳回传送请求"],
    visible_when=_adapter_visible,
    code_callable=False,
)
async def deny_mc_tpa(
    ev: Event,
    requester: str | None = None,
    server_ref: str | None = None,
) -> str:
    """拒绝待处理的 Minecraft TPA 传送请求（需安装 MCAdapter）。

    Args:
        ev: 触发事件上下文，用于解析当前玩家与目标服务器。
        requester: 可选请求者玩家名；留空时拒绝最近一条待处理请求。
        server_ref: 可选服务器 bot_id；不填时使用当前群默认服务器或当前 MC 服务器。

    Returns:
        处理结果或错误原因。
    """
    actor, actor_err = await _resolve_actor_player(ev)
    if actor_err is not None or actor is None:
        return actor_err or "未能识别当前玩家"

    server, srv_err = await _resolve_ev_server(ev, server_ref)
    if srv_err is not None or server is None:
        return srv_err or "未找到目标服务器"

    live_target, _ = await _resolve_live_actor(ev, server.bot_id, actor)
    resolved_target = live_target if live_target is not None else actor
    req_uuid = normalize_player_uuid(requester)
    msg, tpa_err = await deny_tpa(
        server.bot_id,
        resolved_target.name,
        requester=None if req_uuid is not None else requester,
        target_uuid=resolved_target.uuid,
        requester_uuid=req_uuid,
    )
    return tpa_err if tpa_err is not None else (msg or "操作完成")


@ai_tools(
    category="default",
    capability_domain="MC RCON",
    covers=[
        "向 Minecraft 服务器直接执行受黑白名单过滤的 RCON 远程控制台指令（仅主人或 RCON 管理员可见可用，需安装 MCAdapter）"
    ],
    aliases=["MC·RCON执行", "MC·远程命令", "MC·控制台指令"],
    visible_when=_rcon_visible,
    check_func=_check_rcon_access,
    code_callable=False,
)
async def exec_mc_rcon(
    ev: Event,
    command: str,
    server_ref: str | None = None,
) -> str:
    """在 Minecraft 服务器执行 RCON 远程指令（需安装 MCAdapter 与 RCON 管理员权限）。

    受插件配置的 rcon_whitelist_mode / rcon_filter_list 过滤，且单条指令不超过 1446 UTF-8 字节。

    Args:
        ev: 触发事件上下文，用于鉴权与解析目标服务器。
        command: 要执行的 Minecraft 服务端指令（不带服务器前缀）。
        server_ref: 可选服务器 bot_id；不填时使用当前群默认服务器或当前 MC 服务器。

    Returns:
        指令执行输出或错误原因。
    """
    cleaned_cmd = command.strip()
    if not cleaned_cmd:
        return "指令不能为空"

    if server_ref is not None:
        cleaned_ref = server_ref.strip()
        if not cleaned_ref:
            return "服务器标识不能为空"
        server, srv_err = await resolve_server_by_ref(cleaned_ref)
        if srv_err is not None or server is None:
            return srv_err or "未找到目标服务器"
        raw_text = f"{server.bot_id} {cleaned_cmd}"
    elif is_known_mc_bot(ev.bot_id) and not ev.group_id:
        raw_text = f"{ev.bot_id} {cleaned_cmd}"
    else:
        raw_text = cleaned_cmd

    msg, err = await execute_rcon(
        ev.user_id,
        ev.user_pm,
        ev.group_id or "",
        ev.bot_id,
        raw_text,
    )
    return err if err is not None else (msg or "操作完成")
