"""Minecraft 服内公告、私聊与状态查询业务服务。"""

from gsuid_core.logger import logger

from ..utils.mc_events import (
    parse_player_info,
    parse_player_list,
    parse_server_status,
)
from ..utils.user_select import normalize_player_uuid
from ..mc_server.resolver import (
    ResolvedServer,
    format_server_label,
    resolve_target_server,
)
from ..utils.adapter_bridge import (
    call_broadcast,
    call_get_player,
    call_get_status,
    call_send_title,
    call_send_actionbar,
    call_get_player_list,
    call_send_private_msg,
)


async def _resolve_server(
    group_id: str,
    qq_bot_id: str,
    server_ref: str | None,
) -> tuple[ResolvedServer | None, str | None]:
    if server_ref is not None and not server_ref.strip():
        return None, "服务器标识不能为空"
    server, err = await resolve_target_server(group_id, qq_bot_id, ref=server_ref)
    if err is not None or server is None:
        return None, err or "未找到目标服务器"
    return server, None


def _format_health(health: float | None, max_health: float | None) -> str | None:
    if health is not None and max_health is not None:
        return f"生命值：{health:.1f}/{max_health:.1f}"
    if health is not None:
        return f"生命值：{health:.1f}"
    if max_health is not None:
        return f"最大生命值：{max_health:.1f}"
    return None


def _format_coords(x: float | None, y: float | None, z: float | None) -> str | None:
    if x is not None and y is not None and z is not None:
        return f"坐标：{x:.1f}, {y:.1f}, {z:.1f}"
    parts: list[str] = []
    if x is not None:
        parts.append(f"X={x:.1f}")
    if y is not None:
        parts.append(f"Y={y:.1f}")
    if z is not None:
        parts.append(f"Z={z:.1f}")
    if not parts:
        return None
    return f"坐标：{', '.join(parts)}"


async def send_broadcast(
    group_id: str,
    qq_bot_id: str,
    message: str,
    *,
    server_ref: str | None = None,
) -> tuple[str | None, str | None]:
    clean_message = message.strip()
    if not clean_message:
        return None, "广播消息不能为空"

    server, err = await _resolve_server(group_id, qq_bot_id, server_ref)
    if err is not None or server is None:
        return None, err or "未找到目标服务器"

    resp, call_err = await call_broadcast(server.bot_id, clean_message)
    if call_err is not None or resp is None:
        return None, call_err or "适配器未返回有效结果"

    logger.info(f"[鹊桥] 已发送广播：bot_id={server.bot_id}")
    return f"已向 {format_server_label(server)} 发送广播", None


async def send_actionbar(
    group_id: str,
    qq_bot_id: str,
    message: str,
    *,
    server_ref: str | None = None,
) -> tuple[str | None, str | None]:
    clean_message = message.strip()
    if not clean_message:
        return None, "动作栏消息不能为空"

    server, err = await _resolve_server(group_id, qq_bot_id, server_ref)
    if err is not None or server is None:
        return None, err or "未找到目标服务器"

    resp, call_err = await call_send_actionbar(server.bot_id, clean_message)
    if call_err is not None or resp is None:
        return None, call_err or "适配器未返回有效结果"

    logger.info(f"[鹊桥] 已发送动作栏消息：bot_id={server.bot_id}")
    return f"已向 {format_server_label(server)} 发送动作栏消息", None


async def send_title(
    group_id: str,
    qq_bot_id: str,
    title: str,
    subtitle: str | None = None,
    *,
    server_ref: str | None = None,
) -> tuple[str | None, str | None]:
    clean_title = title.strip()
    if not clean_title:
        return None, "主标题不能为空"
    clean_subtitle = subtitle.strip() if subtitle is not None else ""

    server, err = await _resolve_server(group_id, qq_bot_id, server_ref)
    if err is not None or server is None:
        return None, err or "未找到目标服务器"

    resp, call_err = await call_send_title(
        server.bot_id,
        clean_title,
        clean_subtitle or None,
    )
    if call_err is not None or resp is None:
        return None, call_err or "适配器未返回有效结果"

    logger.info(f"[鹊桥] 已发送标题：bot_id={server.bot_id}")
    return f"已向 {format_server_label(server)} 发送标题", None


async def send_private_message(
    group_id: str,
    qq_bot_id: str,
    nickname: str,
    message: str,
    *,
    server_ref: str | None = None,
) -> tuple[str | None, str | None]:
    clean_target = nickname.strip()
    if not clean_target:
        return None, "玩家标识不能为空"
    clean_message = message.strip()
    if not clean_message:
        return None, "私聊消息不能为空"

    server, err = await _resolve_server(group_id, qq_bot_id, server_ref)
    if err is not None or server is None:
        return None, err or "未找到目标服务器"

    target_uuid = normalize_player_uuid(clean_target)
    target_nickname: str | None = None
    display_name = clean_target
    if target_uuid is None:
        info_resp, info_err = await call_get_player(server.bot_id, nickname=clean_target)
        if info_err is not None or info_resp is None:
            return None, info_err or "适配器未返回有效结果"
        info = parse_player_info(info_resp.data)
        if info is not None:
            target_uuid = normalize_player_uuid(info.uuid)
            display_name = info.nickname or clean_target
        if target_uuid is None:
            target_nickname = clean_target

    resp, call_err = await call_send_private_msg(
        server.bot_id,
        clean_message,
        uuid=target_uuid,
        nickname=target_nickname,
    )
    if call_err is not None or resp is None:
        return None, call_err or "适配器未返回有效结果"

    logger.info(f"[鹊桥] 已发送私聊消息：bot_id={server.bot_id}")
    return f"已向 {format_server_label(server)} 的玩家 {display_name} 发送私聊", None


async def query_server_status(
    group_id: str,
    qq_bot_id: str,
    *,
    server_ref: str | None = None,
) -> tuple[str | None, str | None]:
    server, err = await _resolve_server(group_id, qq_bot_id, server_ref)
    if err is not None or server is None:
        return None, err or "未找到目标服务器"

    resp, call_err = await call_get_status(server.bot_id)
    if call_err is not None or resp is None:
        return None, call_err or "适配器未返回有效结果"

    status = parse_server_status(resp.data)
    if status is None:
        logger.warning(f"[鹊桥] 解析服务器状态失败：bot_id={server.bot_id}")
        return None, "服务器返回的状态数据格式无效"

    lines: list[str] = [f"{format_server_label(server)} 状态："]
    if status.server_type is not None and status.server_version is not None:
        lines.append(f"服务端：{status.server_type} {status.server_version}")
    elif status.server_type is not None:
        lines.append(f"服务端：{status.server_type}")
    elif status.server_version is not None:
        lines.append(f"服务端版本：{status.server_version}")

    if status.version_name is not None and status.version_name != status.server_version:
        lines.append(f"版本名：{status.version_name}")

    if status.online_players is not None and status.max_players is not None:
        lines.append(f"在线人数：{status.online_players}/{status.max_players}")
    elif status.online_players is not None:
        lines.append(f"在线人数：{status.online_players}")
    elif status.max_players is not None:
        lines.append(f"最大人数：{status.max_players}")

    if status.motd:
        lines.append(f"简介：{status.motd}")

    if len(lines) == 1:
        lines.append("暂未获取到状态字段")
    return "\n".join(lines), None


async def query_player_list(
    group_id: str,
    qq_bot_id: str,
    *,
    server_ref: str | None = None,
) -> tuple[str | None, str | None]:
    server, err = await _resolve_server(group_id, qq_bot_id, server_ref)
    if err is not None or server is None:
        return None, err or "未找到目标服务器"

    resp, call_err = await call_get_player_list(server.bot_id)
    if call_err is not None or resp is None:
        return None, call_err or "适配器未返回有效结果"

    players = parse_player_list(resp.data)
    if players is None:
        logger.warning(f"[鹊桥] 解析在线玩家列表失败：bot_id={server.bot_id}")
        return None, "服务器返回的在线玩家列表格式无效"

    label = format_server_label(server)
    if not players:
        return f"{label}\n当前没有在线玩家", None

    lines = [f"{label}\n在线玩家（{len(players)} 人）："]
    for player in players:
        lines.append(f"- {player.nickname}")
    return "\n".join(lines), None


async def query_player_info(
    group_id: str,
    qq_bot_id: str,
    nickname: str,
    *,
    server_ref: str | None = None,
) -> tuple[str | None, str | None]:
    clean_target = nickname.strip()
    if not clean_target:
        return None, "玩家标识不能为空"

    server, err = await _resolve_server(group_id, qq_bot_id, server_ref)
    if err is not None or server is None:
        return None, err or "未找到目标服务器"

    target_uuid = normalize_player_uuid(clean_target)
    resp, call_err = await call_get_player(
        server.bot_id,
        uuid=target_uuid,
        nickname=None if target_uuid is not None else clean_target,
    )
    if call_err is not None or resp is None:
        return None, call_err or "适配器未返回有效结果"

    info = parse_player_info(resp.data)
    if info is None:
        logger.warning(f"[鹊桥] 解析玩家信息失败：bot_id={server.bot_id}")
        return None, "服务器返回的玩家信息格式无效"

    lines = [
        f"{format_server_label(server)} 玩家信息：",
        f"昵称：{info.nickname}",
    ]
    if info.uuid is not None:
        lines.append(f"UUID：{info.uuid}")
    if info.is_op is not None:
        lines.append(f"OP：{'是' if info.is_op else '否'}")
    health_line = _format_health(info.health, info.max_health)
    if health_line is not None:
        lines.append(health_line)
    if info.experience_level is not None:
        lines.append(f"等级：{info.experience_level}")
    coords_line = _format_coords(info.x, info.y, info.z)
    if coords_line is not None:
        lines.append(coords_line)

    return "\n".join(lines), None
