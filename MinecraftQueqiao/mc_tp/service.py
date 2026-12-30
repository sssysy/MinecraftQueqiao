"""传送点管理与 TPA 请求业务服务。"""

from __future__ import annotations

import re
import math

from gsuid_core.sv import get_plugin_available_prefix
from gsuid_core.logger import logger

from .tpa import TpaManager
from ..utils.mc_events import parse_player_info
from ..utils.user_select import PlayerIdentity, normalize_player_uuid
from ..mc_config.mc_config import get_int_config, get_bool_config
from ..utils.adapter_bridge import (
    call_get_player,
    call_send_private_msg,
    call_send_rcon_command,
)
from ..utils.database.waypoint import MCQQWaypoint

_PREFIX = get_plugin_available_prefix("MinecraftQueqiao")
# 使用 \A/\Z 而非 ^/$，防止尾部换行绕过正则校验。
_PLAYER_NAME_RE = re.compile(r"\A[A-Za-z0-9_]{1,32}\Z")
_DIMENSION_RE = re.compile(r"\A[a-z0-9_]+:[a-z0-9_./-]+\Z")
_SHORT_DIMENSIONS = frozenset({"overworld", "the_nether", "the_end"})
_POS_PATTERN = re.compile(
    r"\[\s*(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)[dfDF]?\s*,\s*"
    r"(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)[dfDF]?\s*,\s*"
    r"(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)[dfDF]?\s*\]"
)
_NBT_DIM_PATTERN = re.compile(r'"([a-z0-9_]+:[a-z0-9_./-]+)"')

tpa_manager = TpaManager()


def _is_tp_enabled() -> bool:
    return get_bool_config("tp_enabled", default=True)


def _get_tpa_timeout() -> int:
    return get_int_config("tpa_timeout", 60, min_value=1)


def _has_control_or_whitespace(text: str) -> bool:
    return any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in text)


def _validate_server_bot_id(server_bot_id: str) -> tuple[str | None, str | None]:
    if not server_bot_id or not server_bot_id.strip():
        return None, "服务器标识不能为空"
    return server_bot_id.strip(), None


def _validate_player_name(name: str, label: str = "玩家名") -> tuple[str | None, str | None]:
    if not name or _PLAYER_NAME_RE.fullmatch(name) is None:
        return None, f"{label}格式不合法（仅限 1-32 位字母、数字和下划线）"
    return name, None


def _validate_owner_key(owner: str, label: str = "归属玩家") -> tuple[str | None, str | None]:
    norm_uuid = normalize_player_uuid(owner)
    if norm_uuid is not None:
        return norm_uuid, None
    return _validate_player_name(owner, label)


def _validate_player_target(
    player_name: str,
    player_uuid: str | None,
    label: str = "玩家",
) -> tuple[str | None, str | None, str | None]:
    norm_uuid = normalize_player_uuid(player_uuid)
    clean_name = player_name.strip()
    if norm_uuid is not None:
        if clean_name and _PLAYER_NAME_RE.fullmatch(clean_name) is not None:
            return clean_name, norm_uuid, None
        return norm_uuid, norm_uuid, None
    valid_name, err = _validate_player_name(clean_name, f"{label}名")
    if err is not None or valid_name is None:
        return None, None, err or f"{label}名不合法"
    return valid_name, None, None


async def resolve_online_player(
    server_bot_id: str,
    raw_target: str,
    *,
    label: str = "玩家",
) -> tuple[PlayerIdentity | None, str | None]:
    srv, err = _validate_server_bot_id(server_bot_id)
    if err is not None or srv is None:
        return None, err or "服务器标识不能为空"

    cleaned = raw_target.strip()
    if not cleaned:
        return None, f"{label}不能为空"

    norm_uuid = normalize_player_uuid(cleaned)
    if norm_uuid is None and _PLAYER_NAME_RE.fullmatch(cleaned) is None:
        return None, f"{label}格式不合法（仅限 1-32 位字母、数字和下划线，或有效 UUID）"

    resp, call_err = await call_get_player(
        srv,
        uuid=norm_uuid,
        nickname=None if norm_uuid is not None else cleaned,
    )
    if call_err is not None or resp is None:
        return None, call_err or f"未找到在线{label} {cleaned}"

    info = parse_player_info(resp.data)
    if info is None:
        return None, "服务器返回的玩家信息格式无效"
    return PlayerIdentity(name=info.nickname, uuid=normalize_player_uuid(info.uuid)), None


def _validate_waypoint_name(name: str) -> tuple[str | None, str | None]:
    if not name or _has_control_or_whitespace(name):
        return None, "传送点名称不能为空，且不能包含空格或控制字符"
    return name, None


def _validate_dimension(dimension: str) -> tuple[str | None, str | None]:
    if not dimension or _has_control_or_whitespace(dimension):
        return None, "维度不能为空，且不能包含空格或控制字符"
    if dimension in _SHORT_DIMENSIONS:
        return f"minecraft:{dimension}", None
    if _DIMENSION_RE.fullmatch(dimension) is None:
        return None, "维度格式不合法，请使用 overworld/the_nether/the_end 或 namespace:path"
    return dimension, None


def _validate_coord(value: float, label: str) -> tuple[float | None, str | None]:
    if isinstance(value, bool) or not math.isfinite(value):
        return None, f"{label}必须是有限数字"
    return float(value), None


def parse_coord(raw: str, label: str) -> tuple[float | None, str | None]:
    if not raw or _has_control_or_whitespace(raw):
        return None, f"{label}必须是有限数字"
    try:
        value = float(raw)
    except ValueError:
        return None, f"{label}必须是有限数字"
    return _validate_coord(value, label)


def _format_coord(value: float) -> str:
    if value == 0.0:
        return "0"
    if value.is_integer():
        return str(int(value))
    rendered = str(value)
    if "e" not in rendered.lower():
        return rendered
    return f"{value:.6f}".rstrip("0").rstrip(".") or "0"


def _scope_label(is_global: bool) -> str:
    return "全局" if is_global else "私有"


async def _notify_player(
    server_bot_id: str,
    player_name: str,
    message: str,
    *,
    player_uuid: str | None = None,
) -> tuple[bool, str | None]:
    norm_uuid = normalize_player_uuid(player_uuid)
    result, err = await call_send_private_msg(
        server_bot_id,
        message,
        uuid=norm_uuid,
        nickname=None if norm_uuid is not None else player_name,
    )
    if err is not None or result is None:
        return False, err or "私聊消息发送失败"
    return True, None


async def get_player_pos_and_dimension(
    server_bot_id: str,
    player_name: str,
    *,
    player_uuid: str | None = None,
) -> tuple[tuple[float, float, float, str] | None, str | None]:
    srv, err = _validate_server_bot_id(server_bot_id)
    if err is not None or srv is None:
        return None, err or "服务器标识不能为空"

    display_name, norm_uuid, err = _validate_player_target(player_name, player_uuid)
    if err is not None or display_name is None:
        return None, err or "玩家标识不合法"
    selector = norm_uuid if norm_uuid is not None else display_name

    pos_out, rcon_err = await call_send_rcon_command(srv, f"data get entity {selector} Pos")
    if rcon_err is not None:
        return None, f"读取玩家坐标失败：{rcon_err}"
    if not pos_out or "No entity was found" in pos_out or "未找到实体" in pos_out:
        return None, f"未检测到玩家 {display_name} 在线"

    match = _POS_PATTERN.search(pos_out)
    if match is None:
        logger.warning(f"[鹊桥] [{srv}] 无法解析玩家 {display_name} 坐标输出: {pos_out}")
        return None, "无法解析玩家当前坐标"

    vx, x_err = parse_coord(match.group(1), "X坐标")
    vy, y_err = parse_coord(match.group(2), "Y坐标")
    vz, z_err = parse_coord(match.group(3), "Z坐标")
    if x_err is not None or vx is None or y_err is not None or vy is None or z_err is not None or vz is None:
        return None, x_err or y_err or z_err or "玩家坐标数据异常"

    dim_out, dim_err = await call_send_rcon_command(srv, f"data get entity {selector} Dimension")
    if dim_err is not None:
        return None, f"读取玩家维度失败：{dim_err}"
    if not dim_out:
        return None, "无法读取玩家当前维度"

    dim_match = _NBT_DIM_PATTERN.search(dim_out)
    if dim_match is None:
        logger.warning(f"[鹊桥] [{srv}] 无法解析玩家 {display_name} 维度输出: {dim_out}")
        return None, "无法解析玩家当前维度"

    dim, valid_dim_err = _validate_dimension(dim_match.group(1))
    if valid_dim_err is not None or dim is None:
        return None, valid_dim_err or "玩家维度数据异常"

    return (round(vx, 1), round(vy, 1), round(vz, 1), dim), None


async def add_waypoint(
    server_bot_id: str,
    name: str,
    dimension: str,
    x: float,
    y: float,
    z: float,
    creator: str = "",
    *,
    is_global: bool = True,
    owner_player: str = "",
) -> tuple[str | None, str | None]:
    srv, err = _validate_server_bot_id(server_bot_id)
    if err is not None or srv is None:
        return None, err or "服务器标识不能为空"

    wp_name, err = _validate_waypoint_name(name)
    if err is not None or wp_name is None:
        return None, err or "传送点名称不合法"

    dim, err = _validate_dimension(dimension)
    if err is not None or dim is None:
        return None, err or "维度格式不合法"

    vx, err = _validate_coord(x, "X坐标")
    if err is not None or vx is None:
        return None, err or "X坐标不合法"
    vy, err = _validate_coord(y, "Y坐标")
    if err is not None or vy is None:
        return None, err or "Y坐标不合法"
    vz, err = _validate_coord(z, "Z坐标")
    if err is not None or vz is None:
        return None, err or "Z坐标不合法"

    scoped_owner = ""
    if not is_global:
        clean_owner, owner_err = _validate_owner_key(owner_player, "归属玩家")
        if owner_err is not None or clean_owner is None:
            return None, owner_err or "归属玩家标识不合法"
        scoped_owner = clean_owner

    status = await MCQQWaypoint.upsert_waypoint(
        srv,
        wp_name,
        dim,
        vx,
        vy,
        vz,
        creator=creator,
        is_global=is_global,
        owner_player=scoped_owner,
    )
    action_label = "已添加" if status == "created" else "已更新"
    coords = f"{_format_coord(vx)} {_format_coord(vy)} {_format_coord(vz)}"
    return f"{action_label}{_scope_label(is_global)}传送点 {wp_name}：{dim} ({coords})", None


async def remove_waypoint(
    server_bot_id: str,
    name: str,
    *,
    is_global: bool = True,
    owner_player: str = "",
) -> tuple[str | None, str | None]:
    srv, err = _validate_server_bot_id(server_bot_id)
    if err is not None or srv is None:
        return None, err or "服务器标识不能为空"

    wp_name, err = _validate_waypoint_name(name)
    if err is not None or wp_name is None:
        return None, err or "传送点名称不合法"

    scoped_owner = ""
    if not is_global:
        clean_owner, owner_err = _validate_owner_key(owner_player, "归属玩家")
        if owner_err is not None or clean_owner is None:
            return None, owner_err or "归属玩家标识不合法"
        scoped_owner = clean_owner

    deleted = await MCQQWaypoint.delete_waypoint(
        srv,
        wp_name,
        is_global=is_global,
        owner_player=scoped_owner,
    )
    label = _scope_label(is_global)
    if not deleted:
        return None, f"未找到{label}传送点：{wp_name}"
    return f"已删除{label}传送点：{wp_name}", None


async def format_waypoint_list(
    server_bot_id: str,
    *,
    owner_player: str = "",
) -> tuple[str | None, str | None]:
    srv, err = _validate_server_bot_id(server_bot_id)
    if err is not None or srv is None:
        return None, err or "服务器标识不能为空"

    clean_owner = ""
    if owner_player.strip():
        validated, _ = _validate_owner_key(owner_player.strip(), "归属玩家")
        if validated is not None:
            clean_owner = validated

    rows = await MCQQWaypoint.list_accessible(srv, owner_player=clean_owner)
    if not rows:
        return "当前服务器暂无可用传送点", None

    lines = ["传送点列表："]
    for wp in rows:
        coords = f"{_format_coord(wp.x)} {_format_coord(wp.y)} {_format_coord(wp.z)}"
        tag = _scope_label(wp.is_global)
        creator_suffix = f" (创建者: {wp.creator})" if wp.is_global and wp.creator else ""
        lines.append(f"- [{tag}] {wp.name} | {wp.dimension} | {coords}{creator_suffix}")
    return "\n".join(lines), None


async def teleport_to_waypoint(
    server_bot_id: str,
    player_name: str,
    waypoint_name: str,
    *,
    player_uuid: str | None = None,
    actor_player: str | None = None,
    actor_uuid: str | None = None,
    is_admin: bool = False,
) -> tuple[str | None, str | None]:
    if not _is_tp_enabled():
        return None, "传送功能已关闭"

    srv, err = _validate_server_bot_id(server_bot_id)
    if err is not None or srv is None:
        return None, err or "服务器标识不能为空"

    display_name, norm_player_uuid, err = _validate_player_target(player_name, player_uuid)
    if err is not None or display_name is None:
        return None, err or "玩家标识不合法"

    wp_name, err = _validate_waypoint_name(waypoint_name)
    if err is not None or wp_name is None:
        return None, err or "传送点名称不合法"

    norm_actor_uuid = normalize_player_uuid(actor_uuid)
    target_key = norm_player_uuid if norm_player_uuid is not None else display_name
    actor_key = norm_actor_uuid if norm_actor_uuid is not None else (actor_player or "").strip()
    # 非管理员指定他人时仅允许使用全局点，防止读取他人私有传送点。
    owner_lookup = target_key if (is_admin or (actor_key and actor_key.lower() == target_key.lower())) else ""
    wp = await MCQQWaypoint.get_accessible(srv, wp_name, owner_player=owner_lookup)
    if wp is None:
        return None, f"未找到传送点：{wp_name}"

    dim, err = _validate_dimension(wp.dimension)
    if err is not None or dim is None:
        return None, f"传送点维度数据异常：{err or wp.dimension}"

    vx, err = _validate_coord(wp.x, "X坐标")
    if err is not None or vx is None:
        return None, f"传送点坐标异常：{err or 'X坐标'}"
    vy, err = _validate_coord(wp.y, "Y坐标")
    if err is not None or vy is None:
        return None, f"传送点坐标异常：{err or 'Y坐标'}"
    vz, err = _validate_coord(wp.z, "Z坐标")
    if err is not None or vz is None:
        return None, f"传送点坐标异常：{err or 'Z坐标'}"

    fx = _format_coord(vx)
    fy = _format_coord(vy)
    fz = _format_coord(vz)
    selector = norm_player_uuid if norm_player_uuid is not None else display_name
    command = f"execute in {dim} run tp {selector} {fx} {fy} {fz}"
    _, rcon_err = await call_send_rcon_command(srv, command)
    if rcon_err is not None:
        return None, f"传送失败：{rcon_err}"
    return f"已将 {display_name} 传送至 [{_scope_label(wp.is_global)}]{wp.name}（{dim} {fx} {fy} {fz}）", None


async def request_tpa(
    server_bot_id: str,
    requester: str,
    target: str,
    *,
    requester_uuid: str | None = None,
    target_uuid: str | None = None,
) -> tuple[str | None, str | None]:
    if not _is_tp_enabled():
        return None, "传送功能已关闭"

    srv, err = _validate_server_bot_id(server_bot_id)
    if err is not None or srv is None:
        return None, err or "服务器标识不能为空"

    clean_req, norm_req_uuid, err = _validate_player_target(requester, requester_uuid, "请求者玩家")
    if err is not None or clean_req is None:
        return None, err or "请求者玩家标识不合法"

    clean_target, norm_tgt_uuid, err = _validate_player_target(target, target_uuid, "目标玩家")
    if err is not None or clean_target is None:
        return None, err or "目标玩家标识不合法"

    timeout = _get_tpa_timeout()
    req, create_err = tpa_manager.create_request(
        srv,
        clean_req,
        clean_target,
        timeout,
        requester_uuid=norm_req_uuid,
        target_uuid=norm_tgt_uuid,
    )
    if create_err is not None or req is None:
        return None, create_err or "创建传送请求失败"

    notify_msg = (
        f"{clean_req} 请求传送到你的位置，请在 {timeout} 秒内使用 {_PREFIX}tpaccept 接受或 {_PREFIX}tpdeny 拒绝"
    )
    ok, notify_err = await _notify_player(srv, clean_target, notify_msg, player_uuid=norm_tgt_uuid)
    if not ok:
        tpa_manager.pop_pending(
            srv,
            clean_target,
            target_uuid=norm_tgt_uuid,
            requester=clean_req,
            requester_uuid=norm_req_uuid,
        )
        return None, f"发送传送请求失败：{notify_err or '私聊通知失败'}"

    return f"已向 {clean_target} 发送传送请求（{timeout} 秒内有效）", None


async def accept_tpa(
    server_bot_id: str,
    target: str,
    *,
    requester: str | None = None,
    target_uuid: str | None = None,
    requester_uuid: str | None = None,
) -> tuple[str | None, str | None]:
    if not _is_tp_enabled():
        return None, "传送功能已关闭"

    srv, err = _validate_server_bot_id(server_bot_id)
    if err is not None or srv is None:
        return None, err or "服务器标识不能为空"

    clean_target, norm_tgt_uuid, err = _validate_player_target(target, target_uuid, "目标玩家")
    if err is not None or clean_target is None:
        return None, err or "目标玩家标识不合法"

    clean_req: str | None = None
    norm_req_uuid = normalize_player_uuid(requester_uuid)
    if norm_req_uuid is None and requester is not None:
        clean_req, norm_req_uuid, err = _validate_player_target(requester, None, "请求者玩家")
        if err is not None or clean_req is None:
            return None, err or "请求者玩家标识不合法"
    elif norm_req_uuid is not None:
        clean_req = norm_req_uuid

    pending = tpa_manager.pop_pending(
        srv,
        clean_target,
        target_uuid=norm_tgt_uuid,
        requester=clean_req,
        requester_uuid=norm_req_uuid,
    )
    if pending is None:
        if clean_req is not None:
            return None, f"未找到来自 {clean_req} 的有效传送请求"
        return None, "当前没有待处理的传送请求"

    req_display, req_uuid, err = _validate_player_target(pending.requester, pending.requester_uuid, "请求者玩家")
    if err is not None or req_display is None:
        return None, err or "请求者玩家标识不合法"
    tgt_display, tgt_uuid, err = _validate_player_target(pending.target, pending.target_uuid, "目标玩家")
    if err is not None or tgt_display is None:
        return None, err or "目标玩家标识不合法"

    req_selector = req_uuid if req_uuid is not None else req_display
    tgt_selector = tgt_uuid if tgt_uuid is not None else tgt_display
    _, rcon_err = await call_send_rcon_command(srv, f"tp {req_selector} {tgt_selector}")
    if rcon_err is not None:
        return None, f"传送失败：{rcon_err}"

    ok, notify_err = await _notify_player(
        srv,
        req_display,
        f"{tgt_display} 已接受你的传送请求",
        player_uuid=req_uuid,
    )
    if not ok:
        logger.warning(f"[鹊桥] 通知玩家 TPA 接受结果失败 [{srv}] {req_display}: {notify_err}")
    return f"已接受 {req_display} 的传送请求", None


async def deny_tpa(
    server_bot_id: str,
    target: str,
    *,
    requester: str | None = None,
    target_uuid: str | None = None,
    requester_uuid: str | None = None,
) -> tuple[str | None, str | None]:
    if not _is_tp_enabled():
        return None, "传送功能已关闭"

    srv, err = _validate_server_bot_id(server_bot_id)
    if err is not None or srv is None:
        return None, err or "服务器标识不能为空"

    clean_target, norm_tgt_uuid, err = _validate_player_target(target, target_uuid, "目标玩家")
    if err is not None or clean_target is None:
        return None, err or "目标玩家标识不合法"

    clean_req: str | None = None
    norm_req_uuid = normalize_player_uuid(requester_uuid)
    if norm_req_uuid is None and requester is not None:
        clean_req, norm_req_uuid, err = _validate_player_target(requester, None, "请求者玩家")
        if err is not None or clean_req is None:
            return None, err or "请求者玩家标识不合法"
    elif norm_req_uuid is not None:
        clean_req = norm_req_uuid

    pending = tpa_manager.pop_pending(
        srv,
        clean_target,
        target_uuid=norm_tgt_uuid,
        requester=clean_req,
        requester_uuid=norm_req_uuid,
    )
    if pending is None:
        if clean_req is not None:
            return None, f"未找到来自 {clean_req} 的有效传送请求"
        return None, "当前没有待处理的传送请求"

    ok, notify_err = await _notify_player(
        srv,
        pending.requester,
        f"{pending.target} 已拒绝你的传送请求",
        player_uuid=pending.requester_uuid,
    )
    if not ok:
        logger.warning(f"[鹊桥] 通知玩家 TPA 拒绝结果失败 [{srv}] {pending.requester}: {notify_err}")
    return f"已拒绝 {pending.requester} 的传送请求", None
