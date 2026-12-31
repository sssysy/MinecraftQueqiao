"""群服双向转发与 MC 元事件分发服务。"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import replace, dataclass

from sqlalchemy.exc import SQLAlchemyError

from gsuid_core.sv import is_sv_authorized
from gsuid_core.gss import gss
from gsuid_core.logger import logger
from gsuid_core.models import Event, format_node_preview, normalize_node_items
from gsuid_core.trigger_index import get_trigger_index
from gsuid_core.utils.database.models import CoreUser, CoreGroup

from .formatter import (
    EVENT_SUBSCRIPTION_LABELS,
    RelaySegment,
    is_http_url,
    format_chat_message,
    format_join_message,
    format_quit_message,
    format_death_message,
    format_command_message,
    build_qq_to_mc_components,
    format_achievement_message,
)
from ..utils.mc_events import (
    McPlayerJoinEvent,
    McPlayerQuitEvent,
    McPlayerDeathEvent,
    McPlayerCommandEvent,
    McPlayerAchievementEvent,
    parse_player_join,
    parse_player_quit,
    parse_player_death,
    parse_player_command,
    parse_player_achievement,
)
from ..utils.mc_filter import (
    has_rules,
    is_blacklisted,
    is_fake_player,
    match_and_trim_prefix,
    should_forward_message,
)
from ..utils.user_select import get_sender_uuid, get_sender_display_name
from ..mc_config.mc_config import get_str_config, get_bool_config, get_str_list_config
from ..utils.adapter_bridge import (
    AdapterServerStatus,
    call_broadcast,
    is_known_mc_bot,
    is_server_connected,
    list_adapter_servers,
    get_adapter_server_status,
)
from ..utils.database.group_bind import MCQQBind


@dataclass(frozen=True)
class GroupRoute:
    ws_bot_id: str
    real_bot_id: str
    bot_self_id: str


_MAX_GROUP_ROUTES = 1024
_group_routes: OrderedDict[tuple[str, str], GroupRoute] = OrderedDict()


def record_group_route(
    group_id: str,
    qq_bot_id: str,
    ws_bot_id: str,
    real_bot_id: str,
    bot_self_id: str,
) -> None:
    if not group_id or not ws_bot_id:
        return
    key = (group_id, qq_bot_id)
    _group_routes[key] = GroupRoute(
        ws_bot_id=ws_bot_id,
        real_bot_id=real_bot_id,
        bot_self_id=bot_self_id,
    )
    _group_routes.move_to_end(key)
    while len(_group_routes) > _MAX_GROUP_ROUTES:
        _group_routes.popitem(last=False)


def clear_relay_state() -> None:
    _group_routes.clear()


def _resolve_server_name(server: AdapterServerStatus) -> str:
    clean_name = server.server_name.strip()
    return clean_name if clean_name else server.bot_id


def _is_mc_bot(ws_id: str, mc_bot_ids: set[str]) -> bool:
    return ws_id in mc_bot_ids or is_server_connected(ws_id)


def _select_group_target(
    bind: MCQQBind,
    mc_bot_ids: set[str],
) -> tuple[str, str, str] | None:
    route_key = (bind.group_id, bind.qq_bot_id)
    if route_key in _group_routes:
        route = _group_routes[route_key]
        if route.ws_bot_id in gss.active_bot and not _is_mc_bot(route.ws_bot_id, mc_bot_ids):
            return route.ws_bot_id, route.real_bot_id or bind.qq_bot_id, route.bot_self_id

    if bind.qq_bot_id and bind.qq_bot_id in gss.active_bot and not _is_mc_bot(bind.qq_bot_id, mc_bot_ids):
        return bind.qq_bot_id, bind.qq_bot_id, ""

    if bind.qq_bot_id:
        platform = bind.qq_bot_id.split(":", 1)[0]
        for ws_id in gss.active_bot:
            if not _is_mc_bot(ws_id, mc_bot_ids) and ws_id.split(":", 1)[0] == platform:
                return ws_id, bind.qq_bot_id, ""
    return None


async def deliver_to_bound_groups(server_bot_id: str, message: str) -> int:
    binds = await MCQQBind.get_groups_by_server(server_bot_id)
    if not binds:
        return 0

    raw_servers, _ = list_adapter_servers()
    mc_bot_ids = {srv.bot_id for srv in raw_servers} if raw_servers is not None else set()
    delivered = 0
    for bind in binds:
        if bind.group_id and bind.qq_bot_id == bind.group_id and _is_mc_bot(bind.group_id, mc_bot_ids):
            continue
        target = _select_group_target(bind, mc_bot_ids)
        if target is None:
            logger.warning(f"[鹊桥] 未找到可用群聊连接，跳过转发: group={bind.group_id}")
            continue

        ws_id, bot_id, bot_self_id = target
        try:
            await gss.active_bot[ws_id].target_send(
                message,
                "group",
                bind.group_id,
                bot_id,
                bot_self_id,
            )
        except (OSError, RuntimeError, TimeoutError) as exc:
            logger.warning(f"[鹊桥] 转发消息到群聊失败 [{bind.group_id}]: {exc}")
            continue
        delivered += 1
    return delivered


async def deliver_to_connected_servers(source_bot_id: str, message: str) -> int:
    if not get_bool_config("mc_to_mc_enabled", default=False):
        return 0

    raw_servers, _ = list_adapter_servers()
    if raw_servers is None:
        return 0
    mc_bot_ids = {srv.bot_id for srv in raw_servers}

    outgoing_binds = await MCQQBind.get_by_group(source_bot_id, source_bot_id)
    incoming_binds = await MCQQBind.get_groups_by_server(source_bot_id)

    targets: list[str] = []
    seen: set[str] = {source_bot_id}
    for bind in outgoing_binds:
        tid = bind.server_bot_id
        if tid and tid not in seen and _is_mc_bot(tid, mc_bot_ids):
            seen.add(tid)
            targets.append(tid)
    for bind in incoming_binds:
        tid = bind.group_id
        if tid and bind.qq_bot_id == tid and tid not in seen and _is_mc_bot(tid, mc_bot_ids):
            seen.add(tid)
            targets.append(tid)

    delivered = 0
    for target_bot_id in targets:
        result, err = await call_broadcast(target_bot_id, message)
        if err is not None or result is None:
            logger.warning(f"[鹊桥] 转发消息到 MC 服务器失败 [{target_bot_id}]: {err or '未知错误'}")
            continue
        delivered += 1
    return delivered


def _is_command_invocation(ev: Event) -> bool:
    if not ev.raw_text:
        return False
    index = get_trigger_index()
    stripped = ev.raw_text.strip()
    for trigger in index.candidates(ev):
        if trigger.type in {"message", "meta", "file"}:
            continue
        sv = index.owner_of(trigger)
        if sv is None or not is_sv_authorized(sv, ev, ev.user_pm):
            continue
        if trigger.type not in {"command", "fullmatch", "prefix"} and stripped not in {
            trigger.head,
            trigger.keyword,
        }:
            continue
        if trigger.check_command(ev):
            return True
    return False


def _extract_mc_chat_text(ev: Event) -> str:
    if not ev.content:
        return ""
    parts: list[str] = []
    for seg in ev.content:
        if seg.type == "text" and isinstance(seg.data, str):
            parts.append(seg.data)
        elif seg.type == "at" and isinstance(seg.data, str) and seg.data:
            parts.append(f"@{seg.data}")
    return "".join(parts).strip()


async def handle_mc_chat(ev: Event) -> int:
    if not ev.bot_id:
        return 0
    server = get_adapter_server_status(ev.bot_id)
    if server is None:
        return 0

    player_name = get_sender_display_name(ev)
    fake_rules = get_str_list_config("fake_player_filter")
    if is_fake_player(player_name, fake_rules):
        return 0

    if _is_command_invocation(ev):
        return 0

    subscribed = get_str_list_config("subscribe_events")
    if "玩家聊天" not in subscribed:
        return 0

    text = _extract_mc_chat_text(ev)
    if not text:
        return 0

    whitelist_mode = get_bool_config("mc_to_qq_whitelist_mode", default=False)
    filter_list = get_str_list_config("mc_to_qq_filter_list")
    if not should_forward_message(text, filter_list, whitelist_mode=whitelist_mode):
        return 0

    player_uuid = get_sender_uuid(ev) or ""

    template = get_str_config("mc_to_qq_format", "[{SERVER_NAME}] <{PLAYER_NAME}> {MSG}")
    server_name = _resolve_server_name(server)
    qq_message = format_chat_message(
        template,
        server_name=server_name,
        server_id=server.bot_id,
        player_name=player_name,
        player_uuid=player_uuid,
        text=text,
    )
    delivered = await deliver_to_bound_groups(ev.bot_id, qq_message)
    if get_bool_config("mc_to_mc_enabled", default=False):
        mc_template = get_str_config("mc_to_mc_format", "[{SERVER_NAME}] <{PLAYER_NAME}> {MSG}")
        mc_message = format_chat_message(
            mc_template,
            server_name=server_name,
            server_id=server.bot_id,
            player_name=player_name,
            player_uuid=player_uuid,
            text=text,
        )
        delivered += await deliver_to_connected_servers(ev.bot_id, mc_message)
    return delivered


ParsedMetaEvent = (
    McPlayerJoinEvent | McPlayerQuitEvent | McPlayerDeathEvent | McPlayerAchievementEvent | McPlayerCommandEvent
)


def _format_meta_event(
    parsed: ParsedMetaEvent,
    template: str,
    *,
    server_name: str,
    server_id: str,
) -> str:
    if isinstance(parsed, McPlayerJoinEvent):
        return format_join_message(template, parsed, server_name=server_name, server_id=server_id)
    if isinstance(parsed, McPlayerQuitEvent):
        return format_quit_message(template, parsed, server_name=server_name, server_id=server_id)
    if isinstance(parsed, McPlayerDeathEvent):
        return format_death_message(template, parsed, server_name=server_name, server_id=server_id)
    if isinstance(parsed, McPlayerAchievementEvent):
        return format_achievement_message(template, parsed, server_name=server_name, server_id=server_id)
    return format_command_message(template, parsed, server_name=server_name, server_id=server_id)


async def handle_mc_meta(server_bot_id: str, meta_type: str, data: object) -> int:
    if meta_type not in EVENT_SUBSCRIPTION_LABELS:
        return 0
    label = EVENT_SUBSCRIPTION_LABELS[meta_type]

    subscribed = get_str_list_config("subscribe_events")
    if label not in subscribed:
        return 0

    if not server_bot_id:
        return 0
    server = get_adapter_server_status(server_bot_id)
    if server is None:
        return 0

    server_name = _resolve_server_name(server)
    server_id = server.bot_id
    template = get_str_config("mc_to_qq_format", "[{SERVER_NAME}] <{PLAYER_NAME}> {MSG}")
    fake_rules = get_str_list_config("fake_player_filter")

    if meta_type == "mc_player_join":
        parsed_join = parse_player_join(data)
        if parsed_join is None:
            logger.debug(f"[鹊桥] 忽略无效的 MC 元事件: type={meta_type}, server={server_bot_id}")
            return 0
        if is_fake_player(parsed_join.player.nickname, fake_rules):
            return 0
        parsed_event: ParsedMetaEvent = parsed_join
    elif meta_type == "mc_player_quit":
        parsed_quit = parse_player_quit(data)
        if parsed_quit is None:
            logger.debug(f"[鹊桥] 忽略无效的 MC 元事件: type={meta_type}, server={server_bot_id}")
            return 0
        if is_fake_player(parsed_quit.player.nickname, fake_rules):
            return 0
        parsed_event = parsed_quit
    elif meta_type == "mc_player_death":
        parsed_death = parse_player_death(data)
        if parsed_death is None:
            logger.debug(f"[鹊桥] 忽略无效的 MC 元事件: type={meta_type}, server={server_bot_id}")
            return 0
        if is_fake_player(parsed_death.player.nickname, fake_rules):
            return 0
        parsed_event = parsed_death
    elif meta_type == "mc_player_achievement":
        parsed_ach = parse_player_achievement(data)
        if parsed_ach is None:
            logger.debug(f"[鹊桥] 忽略无效的 MC 元事件: type={meta_type}, server={server_bot_id}")
            return 0
        if is_fake_player(parsed_ach.player.nickname, fake_rules):
            return 0
        parsed_event = parsed_ach
    elif meta_type == "mc_player_command":
        parsed_cmd = parse_player_command(data)
        if parsed_cmd is None:
            logger.debug(f"[鹊桥] 忽略无效的 MC 元事件: type={meta_type}, server={server_bot_id}")
            return 0
        if is_fake_player(parsed_cmd.player.nickname, fake_rules):
            return 0
        # MC->QQ 命令事件只应用 MC->QQ 过滤名单，不混用 RCON 名单
        whitelist_mode = get_bool_config("mc_to_qq_whitelist_mode", default=False)
        filter_list = get_str_list_config("mc_to_qq_filter_list")
        if not should_forward_message(parsed_cmd.command, filter_list, whitelist_mode=whitelist_mode):
            return 0
        parsed_event = parsed_cmd
    else:
        return 0

    qq_message = _format_meta_event(
        parsed_event,
        template,
        server_name=server_name,
        server_id=server_id,
    )
    delivered = await deliver_to_bound_groups(server_bot_id, qq_message)
    if get_bool_config("mc_to_mc_enabled", default=False):
        mc_template = get_str_config("mc_to_mc_format", "[{SERVER_NAME}] <{PLAYER_NAME}> {MSG}")
        mc_message = _format_meta_event(
            parsed_event,
            mc_template,
            server_name=server_name,
            server_id=server_id,
        )
        delivered += await deliver_to_connected_servers(server_bot_id, mc_message)
    return delivered


def _extract_http_url(data: object) -> str:
    if isinstance(data, str):
        candidate = data.strip()
        return candidate if candidate and is_http_url(candidate) else ""
    if isinstance(data, dict) and "url" in data and isinstance(data["url"], str):
        candidate = data["url"].strip()
        return candidate if candidate and is_http_url(candidate) else ""
    return ""


def _collect_qq_segments(ev: Event) -> tuple[list[RelaySegment], bool]:
    segments: list[RelaySegment] = []
    has_at = False
    if not ev.content:
        return segments, has_at

    for seg in ev.content:
        mtype = seg.type
        data = seg.data
        if not mtype or mtype == "reply_id" or data is None:
            continue

        if mtype == "text":
            text_val = str(data)
            if text_val:
                segments.append(RelaySegment(kind="text", text=text_val))
        elif mtype == "at":
            uid = str(data).strip()
            if uid:
                has_at = True
                segments.append(RelaySegment(kind="at", text=uid))
        elif mtype == "image":
            segments.append(RelaySegment(kind="image", text="[图片]", url=_extract_http_url(data)))
        elif mtype == "file":
            raw_file = str(data)
            name, _, file_url = raw_file.partition("|")
            clean_name = name.strip()
            label = f"[文件 | {clean_name}]" if clean_name else "[文件]"
            clean_url = file_url.strip()
            segments.append(
                RelaySegment(
                    kind="file",
                    text=label,
                    url=clean_url if clean_url and is_http_url(clean_url) else "",
                )
            )
        elif mtype == "video":
            segments.append(RelaySegment(kind="video", text="[视频]", url=_extract_http_url(data)))
        elif mtype == "record":
            segments.append(RelaySegment(kind="record", text="[语音]", url=_extract_http_url(data)))
        elif mtype == "reply":
            reply_text = str(data).strip()
            segments.append(RelaySegment(kind="reply", text="[回复]", hover=reply_text))
        elif mtype == "node":
            node_items = normalize_node_items(data)
            preview = format_node_preview(node_items) if node_items else ""
            segments.append(RelaySegment(kind="node", text="[合并转发]", hover=preview))
        elif mtype in {"face", "emoji"}:
            url = _extract_http_url(data)
            hover = ""
            if not url and isinstance(data, (str, int)) and not isinstance(data, bool):
                raw_id = str(data).strip()
                if raw_id:
                    hover = f"表情ID: {raw_id}"
            segments.append(RelaySegment(kind=mtype, text="[表情]", url=url, hover=hover))
        else:
            url = _extract_http_url(data)
            segments.append(RelaySegment(kind=mtype, text=f"[{mtype}]", url=url))

    return segments, has_at


async def _resolve_group_name(ev: Event) -> str:
    if isinstance(ev.sender, dict) and "group_name" in ev.sender:
        raw_name = ev.sender["group_name"]
        if isinstance(raw_name, str):
            clean_name = raw_name.strip()
            if clean_name and clean_name != "1":
                return clean_name
    group_id = ev.group_id
    if not group_id:
        return ""
    try:
        group = await CoreGroup.base_select_data(group_id=group_id)
    except (SQLAlchemyError, OSError, RuntimeError) as exc:
        logger.debug(f"[鹊桥] 获取群名称失败 [{group_id}]: {exc}")
        return ""
    if group is not None and group.group_name and group.group_name != "1":
        return str(group.group_name)
    return ""


async def _resolve_user_name(bot_id: str, user_id: str, group_id: str) -> str:
    try:
        user = await CoreUser.base_select_data(bot_id=bot_id, user_id=user_id, group_id=group_id)
    except (SQLAlchemyError, OSError, RuntimeError) as exc:
        logger.debug(f"[鹊桥] 查询用户昵称失败 [{user_id}]: {exc}")
        return ""
    if user is not None and user.user_name and user.user_name != "1":
        return str(user.user_name)
    return ""


async def handle_qq_message(ev: Event) -> int:
    if ev.user_type != "group" or not ev.group_id:
        return 0
    if ev.bot_id and is_known_mc_bot(ev.bot_id):
        return 0

    record_group_route(
        group_id=ev.group_id,
        qq_bot_id=ev.bot_id,
        ws_bot_id=ev.WS_BOT_ID or ev.bot_id,
        real_bot_id=ev.real_bot_id or ev.bot_id,
        bot_self_id=ev.bot_self_id,
    )

    if not get_bool_config("qq_to_mc_enabled", default=False):
        return 0

    segments, has_at = _collect_qq_segments(ev)
    if not segments:
        return 0

    is_pure_at = has_at and all(seg.kind == "at" for seg in segments)
    whitelist_mode = get_bool_config("qq_to_mc_whitelist_mode", default=True)
    filter_list = get_str_list_config("qq_to_mc_filter_list")

    if whitelist_mode:
        if not has_rules(filter_list):
            return 0
        if not is_pure_at:
            new_segments: list[RelaySegment] = []
            trimmed = False
            for seg in segments:
                if seg.kind == "text" and not trimmed:
                    matched, new_text = match_and_trim_prefix(seg.text, filter_list)
                    if not matched:
                        return 0
                    trimmed = True
                    if new_text:
                        new_segments.append(replace(seg, text=new_text))
                    continue
                new_segments.append(seg)
            if not trimmed or not new_segments:
                return 0
            segments = new_segments
    elif not is_pure_at and has_rules(filter_list):
        for seg in segments:
            if seg.kind == "text" and is_blacklisted(seg.text, filter_list):
                logger.debug(f"[鹊桥] 群 {ev.group_id} 消息命中黑名单，跳过转发")
                return 0

    binds = await MCQQBind.get_by_group(ev.group_id, ev.bot_id)
    if not binds:
        return 0

    sender_name = get_sender_display_name(ev)
    group_name = await _resolve_group_name(ev)

    resolved_segments: list[RelaySegment] = []
    for seg in segments:
        if seg.kind == "at":
            uid = seg.text
            name = await _resolve_user_name(ev.bot_id, uid, ev.group_id)
            at_text = f"@{name}({uid})" if name else f"(@{uid})"
            resolved_segments.append(replace(seg, text=at_text))
        else:
            resolved_segments.append(seg)

    template = get_str_config("qq_to_mc_format", "<{USER_NAME} ({GROUP_NAME})> {MSG}")
    sent = 0
    for bind in binds:
        server = get_adapter_server_status(bind.server_bot_id)
        use_cicode = server.chat_image_cicode if server is not None else False
        formatted = build_qq_to_mc_components(
            template,
            group_name=group_name,
            group_id=ev.group_id,
            user_name=sender_name,
            user_id=ev.user_id,
            segments=resolved_segments,
            chat_image_cicode=use_cicode,
        )
        payload: list[object] = list(formatted)
        result, err = await call_broadcast(bind.server_bot_id, payload)
        if err is not None or result is None:
            logger.warning(f"[鹊桥] 群聊消息转发到 MC 失败 [{bind.server_bot_id}]: {err or '未知错误'}")
            continue
        sent += 1
    return sent
