"""传送点管理、TPA 请求与游戏内命令分发服务。"""

from __future__ import annotations

import re
import math

from gsuid_core.logger import logger

from .tpa import TpaManager
from ..utils.arg_parse import decode_arg, split_cmd_args
from ..mc_config.mc_config import mc_config
from ..utils.adapter_bridge import call_send_private_msg, call_send_rcon_command
from ..utils.database.models import MCQQWaypoint

# 使用 \A/\Z 而非 ^/$，防止尾部换行绕过正则校验。
_PLAYER_NAME_RE = re.compile(r"\A[A-Za-z0-9_]{1,32}\Z")
_DIMENSION_RE = re.compile(r"\A[a-z0-9_]+:[a-z0-9_./-]+\Z")
_SHORT_DIMENSIONS = frozenset({"overworld", "the_nether", "the_end"})
_INGAME_COMMANDS = (
    "tpaccept",
    "tpdeny",
    "wplist",
    "wpadd",
    "wpdel",
    "tpa",
    "tp",
)

tpa_manager = TpaManager()


def _is_tp_enabled() -> bool:
    raw = mc_config.get_config("tp_enabled").data
    return raw if isinstance(raw, bool) else True


def _get_tpa_timeout() -> int:
    raw = mc_config.get_config("tpa_timeout").data
    if isinstance(raw, int) and not isinstance(raw, bool) and raw > 0:
        return raw
    return 60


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


def _match_ingame_command(command_body: str) -> tuple[str, str] | None:
    for cmd in _INGAME_COMMANDS:
        if command_body == cmd:
            return cmd, ""
        if command_body.startswith(cmd) and command_body[len(cmd)].isspace():
            return cmd, command_body[len(cmd) :].strip()
    return None


async def _notify_player(server_bot_id: str, player_name: str, message: str) -> tuple[bool, str | None]:
    result, err = await call_send_private_msg(server_bot_id, message, nickname=player_name)
    if err is not None or result is None:
        return False, err or "私聊消息发送失败"
    return True, None


async def add_waypoint(
    server_bot_id: str,
    name: str,
    dimension: str,
    x: float,
    y: float,
    z: float,
    creator: str = "",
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

    status = await MCQQWaypoint.upsert_waypoint(srv, wp_name, dim, vx, vy, vz, creator=creator)
    action_label = "已添加" if status == "created" else "已更新"
    coords = f"{_format_coord(vx)} {_format_coord(vy)} {_format_coord(vz)}"
    return f"{action_label}传送点 {wp_name}：{dim} ({coords})", None


async def remove_waypoint(server_bot_id: str, name: str) -> tuple[str | None, str | None]:
    srv, err = _validate_server_bot_id(server_bot_id)
    if err is not None or srv is None:
        return None, err or "服务器标识不能为空"

    wp_name, err = _validate_waypoint_name(name)
    if err is not None or wp_name is None:
        return None, err or "传送点名称不合法"

    deleted = await MCQQWaypoint.delete_waypoint(srv, wp_name)
    if not deleted:
        return None, f"未找到传送点：{wp_name}"
    return f"已删除传送点：{wp_name}", None


async def format_waypoint_list(server_bot_id: str) -> tuple[str | None, str | None]:
    srv, err = _validate_server_bot_id(server_bot_id)
    if err is not None or srv is None:
        return None, err or "服务器标识不能为空"

    rows = await MCQQWaypoint.list_by_server(srv)
    if not rows:
        return "当前服务器暂无传送点", None

    lines = ["传送点列表："]
    for wp in rows:
        coords = f"{_format_coord(wp.x)} {_format_coord(wp.y)} {_format_coord(wp.z)}"
        creator_suffix = f" (创建者: {wp.creator})" if wp.creator else ""
        lines.append(f"- {wp.name} | {wp.dimension} | {coords}{creator_suffix}")
    return "\n".join(lines), None


async def teleport_to_waypoint(
    server_bot_id: str,
    player_name: str,
    waypoint_name: str,
) -> tuple[str | None, str | None]:
    if not _is_tp_enabled():
        return None, "传送功能已关闭"

    srv, err = _validate_server_bot_id(server_bot_id)
    if err is not None or srv is None:
        return None, err or "服务器标识不能为空"

    player, err = _validate_player_name(player_name)
    if err is not None or player is None:
        return None, err or "玩家名不合法"

    wp_name, err = _validate_waypoint_name(waypoint_name)
    if err is not None or wp_name is None:
        return None, err or "传送点名称不合法"

    wp = await MCQQWaypoint.get_by_name(srv, wp_name)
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
    command = f"execute in {dim} run tp {player} {fx} {fy} {fz}"
    _, rcon_err = await call_send_rcon_command(srv, command)
    if rcon_err is not None:
        return None, f"传送失败：{rcon_err}"
    return f"已将 {player} 传送至 {wp.name}（{dim} {fx} {fy} {fz}）", None


async def request_tpa(
    server_bot_id: str,
    requester: str,
    target: str,
) -> tuple[str | None, str | None]:
    if not _is_tp_enabled():
        return None, "传送功能已关闭"

    srv, err = _validate_server_bot_id(server_bot_id)
    if err is not None or srv is None:
        return None, err or "服务器标识不能为空"

    clean_req, err = _validate_player_name(requester, "请求者玩家名")
    if err is not None or clean_req is None:
        return None, err or "请求者玩家名不合法"

    clean_target, err = _validate_player_name(target, "目标玩家名")
    if err is not None or clean_target is None:
        return None, err or "目标玩家名不合法"

    timeout = _get_tpa_timeout()
    req, create_err = tpa_manager.create_request(srv, clean_req, clean_target, timeout)
    if create_err is not None or req is None:
        return None, create_err or "创建传送请求失败"

    notify_msg = f"{clean_req} 请求传送到你的位置，请在 {timeout} 秒内使用 tpaccept 接受或 tpdeny 拒绝"
    ok, notify_err = await _notify_player(srv, clean_target, notify_msg)
    if not ok:
        tpa_manager.pop_pending(srv, clean_target, requester=clean_req)
        return None, f"发送传送请求失败：{notify_err or '私聊通知失败'}"

    return f"已向 {clean_target} 发送传送请求（{timeout} 秒内有效）", None


async def accept_tpa(
    server_bot_id: str,
    target: str,
    *,
    requester: str | None = None,
) -> tuple[str | None, str | None]:
    if not _is_tp_enabled():
        return None, "传送功能已关闭"

    srv, err = _validate_server_bot_id(server_bot_id)
    if err is not None or srv is None:
        return None, err or "服务器标识不能为空"

    clean_target, err = _validate_player_name(target, "目标玩家名")
    if err is not None or clean_target is None:
        return None, err or "目标玩家名不合法"

    clean_req: str | None = None
    if requester is not None:
        clean_req, err = _validate_player_name(requester, "请求者玩家名")
        if err is not None or clean_req is None:
            return None, err or "请求者玩家名不合法"

    pending = tpa_manager.pop_pending(srv, clean_target, requester=clean_req)
    if pending is None:
        if clean_req is not None:
            return None, f"未找到来自 {clean_req} 的有效传送请求"
        return None, "当前没有待处理的传送请求"

    req_player, err = _validate_player_name(pending.requester, "请求者玩家名")
    if err is not None or req_player is None:
        return None, err or "请求者玩家名不合法"
    tgt_player, err = _validate_player_name(pending.target, "目标玩家名")
    if err is not None or tgt_player is None:
        return None, err or "目标玩家名不合法"

    _, rcon_err = await call_send_rcon_command(srv, f"tp {req_player} {tgt_player}")
    if rcon_err is not None:
        return None, f"传送失败：{rcon_err}"

    ok, notify_err = await _notify_player(srv, req_player, f"{tgt_player} 已接受你的传送请求")
    if not ok:
        logger.warning(f"[鹊桥] 通知玩家 TPA 接受结果失败 [{srv}] {req_player}: {notify_err}")
    return f"已接受 {req_player} 的传送请求", None


async def deny_tpa(
    server_bot_id: str,
    target: str,
    *,
    requester: str | None = None,
) -> tuple[str | None, str | None]:
    if not _is_tp_enabled():
        return None, "传送功能已关闭"

    srv, err = _validate_server_bot_id(server_bot_id)
    if err is not None or srv is None:
        return None, err or "服务器标识不能为空"

    clean_target, err = _validate_player_name(target, "目标玩家名")
    if err is not None or clean_target is None:
        return None, err or "目标玩家名不合法"

    clean_req: str | None = None
    if requester is not None:
        clean_req, err = _validate_player_name(requester, "请求者玩家名")
        if err is not None or clean_req is None:
            return None, err or "请求者玩家名不合法"

    pending = tpa_manager.pop_pending(srv, clean_target, requester=clean_req)
    if pending is None:
        if clean_req is not None:
            return None, f"未找到来自 {clean_req} 的有效传送请求"
        return None, "当前没有待处理的传送请求"

    ok, notify_err = await _notify_player(srv, pending.requester, f"{pending.target} 已拒绝你的传送请求")
    if not ok:
        logger.warning(f"[鹊桥] 通知玩家 TPA 拒绝结果失败 [{srv}] {pending.requester}: {notify_err}")
    return f"已拒绝 {pending.requester} 的传送请求", None


async def _handle_ingame_wpadd(server_bot_id: str, player_name: str, tokens: list[str]) -> str:
    if len(tokens) != 5:
        return "用法：wpadd <名称> <维度> <x> <y> <z>"

    name = decode_arg(tokens[0])
    dimension = decode_arg(tokens[1])
    vx, err = parse_coord(decode_arg(tokens[2]), "X坐标")
    if err is not None or vx is None:
        return err or "X坐标不合法"
    vy, err = parse_coord(decode_arg(tokens[3]), "Y坐标")
    if err is not None or vy is None:
        return err or "Y坐标不合法"
    vz, err = parse_coord(decode_arg(tokens[4]), "Z坐标")
    if err is not None or vz is None:
        return err or "Z坐标不合法"

    msg, add_err = await add_waypoint(server_bot_id, name, dimension, vx, vy, vz, creator=player_name)
    return add_err if add_err is not None else (msg or "操作完成")


async def _handle_ingame_command(server_bot_id: str, player_name: str, cmd: str, arg_text: str) -> str:
    tokens = split_cmd_args(arg_text)

    if cmd == "wpadd":
        return await _handle_ingame_wpadd(server_bot_id, player_name, tokens)

    if cmd == "wpdel":
        if len(tokens) != 1:
            return "用法：wpdel <名称>"
        msg, err = await remove_waypoint(server_bot_id, decode_arg(tokens[0]))
        return err if err is not None else (msg or "操作完成")

    if cmd == "wplist":
        if tokens:
            return "用法：wplist"
        msg, err = await format_waypoint_list(server_bot_id)
        return err if err is not None else (msg or "当前服务器暂无传送点")

    if cmd == "tpaccept":
        if len(tokens) > 1:
            return "用法：tpaccept [请求者]"
        requester = decode_arg(tokens[0]) if len(tokens) == 1 else None
        msg, err = await accept_tpa(server_bot_id, player_name, requester=requester)
        return err if err is not None else (msg or "操作完成")

    if cmd == "tpdeny":
        if len(tokens) > 1:
            return "用法：tpdeny [请求者]"
        requester = decode_arg(tokens[0]) if len(tokens) == 1 else None
        msg, err = await deny_tpa(server_bot_id, player_name, requester=requester)
        return err if err is not None else (msg or "操作完成")

    if cmd == "tpa":
        if len(tokens) != 1:
            return "用法：tpa <目标玩家>"
        msg, err = await request_tpa(server_bot_id, player_name, decode_arg(tokens[0]))
        return err if err is not None else (msg or "操作完成")

    if cmd == "tp":
        if len(tokens) != 1:
            return "用法：tp <传送点名称>"
        msg, err = await teleport_to_waypoint(server_bot_id, player_name, decode_arg(tokens[0]))
        return err if err is not None else (msg or "操作完成")

    return "未知指令"


async def dispatch_ingame_command(
    server_bot_id: str,
    player_name: str,
    command_body: str,
) -> bool:
    matched = _match_ingame_command(command_body)
    if matched is None:
        return False

    cmd, arg_text = matched
    reply = await _handle_ingame_command(server_bot_id, player_name, cmd, arg_text)
    ok, notify_err = await _notify_player(server_bot_id, player_name, reply)
    if not ok:
        logger.warning(f"[鹊桥] 回传游戏内传送指令结果失败 [{server_bot_id}] {player_name}: {notify_err}")
    return True
