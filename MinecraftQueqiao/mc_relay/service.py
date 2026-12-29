"""群服双向转发与 MC 元事件分发服务。"""

from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Callable, Awaitable

from gsuid_core.gss import gss
from gsuid_core.logger import logger
from gsuid_core.models import Event

from .formatter import (
    EVENT_SUBSCRIPTION_LABELS,
    format_chat_message,
    format_join_message,
    format_quit_message,
    format_death_message,
    format_command_message,
    format_qq_to_mc_message,
    format_achievement_message,
)
from ..utils.mc_events import (
    parse_player_join,
    parse_player_quit,
    parse_player_death,
    parse_player_command,
    parse_player_achievement,
)
from ..utils.mc_filter import is_fake_player, should_forward_message
from ..utils.user_select import get_sender_display_name
from ..mc_config.mc_config import mc_config
from ..utils.adapter_bridge import call_broadcast, is_server_connected
from ..utils.database.models import MCQQBind, MCQQServer

IngameCommandHandler = Callable[[str, str, str], Awaitable[bool]]


@dataclass(frozen=True)
class GroupRoute:
    ws_bot_id: str
    real_bot_id: str
    bot_self_id: str


_group_routes: dict[tuple[str, str], GroupRoute] = {}
_ingame_handlers: list[IngameCommandHandler] = []


def record_group_route(
    group_id: str,
    qq_bot_id: str,
    ws_bot_id: str,
    real_bot_id: str,
    bot_self_id: str,
) -> None:
    if not group_id or not ws_bot_id:
        return
    _group_routes[(group_id, qq_bot_id)] = GroupRoute(
        ws_bot_id=ws_bot_id,
        real_bot_id=real_bot_id,
        bot_self_id=bot_self_id,
    )


def clear_relay_state() -> None:
    _group_routes.clear()


def register_ingame_handler(handler: IngameCommandHandler) -> None:
    if handler not in _ingame_handlers:
        _ingame_handlers.append(handler)


def clear_ingame_handlers() -> None:
    _ingame_handlers.clear()


def _get_bool_config(key: str, default: bool = False) -> bool:
    raw = mc_config.get_config(key).data
    return raw if isinstance(raw, bool) else default


def _get_str_config(key: str, default: str = "") -> str:
    raw = mc_config.get_config(key).data
    return raw if isinstance(raw, str) else default


def _get_str_list_config(key: str) -> list[str]:
    raw = mc_config.get_config(key).data
    if not isinstance(raw, list):
        return []
    return [item for item in raw if isinstance(item, str)]


def _resolve_server_label(server: MCQQServer) -> str | None:
    if not _get_bool_config("show_server_name", default=True):
        return None
    clean_name = server.display_name.strip()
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

    for ws_id in gss.active_bot:
        if not _is_mc_bot(ws_id, mc_bot_ids):
            return ws_id, bind.qq_bot_id or ws_id, ""
    return None


async def deliver_to_bound_groups(server_bot_id: str, message: str) -> int:
    binds = await MCQQBind.get_groups_by_server(server_bot_id)
    if not binds:
        return 0

    mc_bot_ids = {srv.bot_id for srv in await MCQQServer.list_all() if srv.bot_id}
    delivered = 0
    for bind in binds:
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


async def handle_mc_chat(ev: Event) -> int:
    if not ev.bot_id:
        return 0
    server = await MCQQServer.get_by_bot_id(ev.bot_id)
    if server is None:
        return 0

    fake_rules = _get_str_list_config("fake_player_filter")
    if is_fake_player(ev.user_id, fake_rules):
        return 0

    prefix = _get_str_config("ingame_prefix")
    if prefix and ev.raw_text.startswith(prefix):
        command_body = ev.raw_text[len(prefix) :]
        for handler in tuple(_ingame_handlers):
            if await handler(ev.bot_id, ev.user_id, command_body):
                return 0

    subscribed = _get_str_list_config("subscribe_events")
    if "玩家聊天" not in subscribed:
        return 0

    text = ev.raw_text.strip()
    if not text:
        return 0

    whitelist = _get_str_list_config("mc_to_qq_whitelist")
    blacklist = _get_str_list_config("mc_to_qq_blacklist")
    if not should_forward_message(text, whitelist, blacklist):
        return 0

    message = format_chat_message(
        ev.user_id,
        text,
        server_label=_resolve_server_label(server),
    )
    return await deliver_to_bound_groups(ev.bot_id, message)


async def handle_mc_meta(server_bot_id: str, meta_type: str, data: object) -> int:
    if meta_type not in EVENT_SUBSCRIPTION_LABELS:
        return 0
    label = EVENT_SUBSCRIPTION_LABELS[meta_type]

    subscribed = _get_str_list_config("subscribe_events")
    if label not in subscribed:
        return 0

    if not server_bot_id:
        return 0
    server = await MCQQServer.get_by_bot_id(server_bot_id)
    if server is None:
        return 0

    server_label = _resolve_server_label(server)
    fake_rules = _get_str_list_config("fake_player_filter")

    if meta_type == "mc_player_join":
        parsed_join = parse_player_join(data)
        if parsed_join is None:
            logger.debug(f"[鹊桥] 忽略无效的 MC 元事件: type={meta_type}, server={server_bot_id}")
            return 0
        if is_fake_player(parsed_join.player.nickname, fake_rules):
            return 0
        message = format_join_message(parsed_join, server_label=server_label)
    elif meta_type == "mc_player_quit":
        parsed_quit = parse_player_quit(data)
        if parsed_quit is None:
            logger.debug(f"[鹊桥] 忽略无效的 MC 元事件: type={meta_type}, server={server_bot_id}")
            return 0
        if is_fake_player(parsed_quit.player.nickname, fake_rules):
            return 0
        message = format_quit_message(parsed_quit, server_label=server_label)
    elif meta_type == "mc_player_death":
        parsed_death = parse_player_death(data)
        if parsed_death is None:
            logger.debug(f"[鹊桥] 忽略无效的 MC 元事件: type={meta_type}, server={server_bot_id}")
            return 0
        if is_fake_player(parsed_death.player.nickname, fake_rules):
            return 0
        message = format_death_message(parsed_death, server_label=server_label)
    elif meta_type == "mc_player_achievement":
        parsed_ach = parse_player_achievement(data)
        if parsed_ach is None:
            logger.debug(f"[鹊桥] 忽略无效的 MC 元事件: type={meta_type}, server={server_bot_id}")
            return 0
        if is_fake_player(parsed_ach.player.nickname, fake_rules):
            return 0
        message = format_achievement_message(parsed_ach, server_label=server_label)
    elif meta_type == "mc_player_command":
        parsed_cmd = parse_player_command(data)
        if parsed_cmd is None:
            logger.debug(f"[鹊桥] 忽略无效的 MC 元事件: type={meta_type}, server={server_bot_id}")
            return 0
        if is_fake_player(parsed_cmd.player.nickname, fake_rules):
            return 0
        # MC->QQ 命令事件只应用 mc_to_qq_whitelist/blacklist，不混用 command_blacklist
        whitelist = _get_str_list_config("mc_to_qq_whitelist")
        blacklist = _get_str_list_config("mc_to_qq_blacklist")
        if not should_forward_message(parsed_cmd.command, whitelist, blacklist):
            return 0
        message = format_command_message(parsed_cmd, server_label=server_label)
    else:
        return 0

    return await deliver_to_bound_groups(server_bot_id, message)


async def handle_qq_message(ev: Event) -> int:
    if not ev.group_id:
        return 0
    if ev.bot_id and await MCQQServer.get_by_bot_id(ev.bot_id) is not None:
        return 0

    record_group_route(
        group_id=ev.group_id,
        qq_bot_id=ev.bot_id,
        ws_bot_id=ev.WS_BOT_ID or ev.bot_id,
        real_bot_id=ev.real_bot_id or ev.bot_id,
        bot_self_id=ev.bot_self_id,
    )

    if not _get_bool_config("qq_to_mc_enabled", default=False):
        return 0

    text = ev.raw_text.strip()
    if not text:
        return 0

    whitelist = _get_str_list_config("qq_to_mc_whitelist")
    blacklist = _get_str_list_config("qq_to_mc_blacklist")
    if not should_forward_message(text, whitelist, blacklist):
        return 0

    binds = await MCQQBind.get_by_group(ev.group_id, ev.bot_id)
    if not binds:
        return 0

    formatted = format_qq_to_mc_message(get_sender_display_name(ev), text)
    sent = 0
    for bind in binds:
        result, err = await call_broadcast(bind.server_bot_id, formatted)
        if err is not None or result is None:
            logger.warning(f"[鹊桥] 群聊消息转发到 MC 失败 [{bind.server_bot_id}]: {err or '未知错误'}")
            continue
        sent += 1
    return sent
