"""群服消息与 MC 元事件纯函数格式化器。"""

from __future__ import annotations

from ..utils.mc_events import (
    McPlayerJoinEvent,
    McPlayerQuitEvent,
    McPlayerDeathEvent,
    McPlayerCommandEvent,
    McPlayerAchievementEvent,
    render_translate_text,
)

EVENT_SUBSCRIPTION_LABELS: dict[str, str] = {
    "mc_player_join": "玩家加入",
    "mc_player_quit": "玩家退出",
    "mc_player_death": "玩家死亡",
    "mc_player_achievement": "玩家成就",
    "mc_player_command": "玩家命令",
}


def _with_server_label(message: str, server_label: str | None) -> str:
    clean_label = server_label.strip() if server_label is not None else ""
    if clean_label:
        return f"[{clean_label}] {message}"
    return message


def format_chat_message(
    player_name: str,
    text: str,
    *,
    server_label: str | None,
) -> str:
    return _with_server_label(f"<{player_name}> {text}", server_label)


def format_join_message(
    ev: McPlayerJoinEvent,
    *,
    server_label: str | None,
) -> str:
    return _with_server_label(f"{ev.player.nickname} 加入了服务器", server_label)


def format_quit_message(
    ev: McPlayerQuitEvent,
    *,
    server_label: str | None,
) -> str:
    return _with_server_label(f"{ev.player.nickname} 退出了服务器", server_label)


def format_death_message(
    ev: McPlayerDeathEvent,
    *,
    server_label: str | None,
) -> str:
    reason = render_translate_text(ev.death)
    body = f"{ev.player.nickname} 死亡: {reason}" if reason else f"{ev.player.nickname} 死亡"
    return _with_server_label(body, server_label)


def format_achievement_message(
    ev: McPlayerAchievementEvent,
    *,
    server_label: str | None,
) -> str:
    title = ""
    if ev.achievement.translation is not None:
        title = render_translate_text(ev.achievement.translation)
    elif ev.achievement.display is not None and ev.achievement.display.title is not None:
        title = render_translate_text(ev.achievement.display.title)
    if not title:
        title = ev.achievement.key
    return _with_server_label(f"{ev.player.nickname} 获得了成就: {title}", server_label)


def format_command_message(
    ev: McPlayerCommandEvent,
    *,
    server_label: str | None,
) -> str:
    return _with_server_label(f"{ev.player.nickname} 执行了命令: {ev.command}", server_label)


def format_qq_to_mc_message(sender_name: str, text: str) -> str:
    return f"[QQ] <{sender_name}> {text}"
