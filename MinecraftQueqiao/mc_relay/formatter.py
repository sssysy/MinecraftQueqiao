"""群服消息与 MC 元事件纯函数格式化器。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit
from collections.abc import Mapping, Sequence

from ..utils.mc_events import (
    McPlayerJoinEvent,
    McPlayerQuitEvent,
    McPlayerDeathEvent,
    McPlayerCommandEvent,
    McPlayerAchievementEvent,
    render_translate_text,
)


@dataclass(frozen=True)
class RelaySegment:
    kind: str
    text: str = ""
    url: str = ""
    hover: str = ""


def is_http_url(value: str) -> bool:
    parsed = urlsplit(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _clickable_text(
    text: str,
    url: str,
    hover: str,
    *,
    color: str,
) -> dict[str, object]:
    # 仅输出单一 snake_case 键，由 MCAdapter 按目标 MC 版本自动转换 schema
    return {
        "text": text,
        "color": color,
        "underlined": True,
        "click_event": {"action": "open_url", "url": url},
        "hover_event": {"action": "show_text", "value": hover},
    }


def _hover_text(text: str, hover: str, *, color: str) -> dict[str, object]:
    return {
        "text": text,
        "color": color,
        "hover_event": {"action": "show_text", "value": hover},
    }


EVENT_SUBSCRIPTION_LABELS: dict[str, str] = {
    "mc_player_join": "玩家加入",
    "mc_player_quit": "玩家退出",
    "mc_player_death": "玩家死亡",
    "mc_player_achievement": "玩家成就",
    "mc_player_command": "玩家命令",
}


_TEMPLATE_TOKEN_RE = re.compile(r"\{([A-Z_]+)\}")


def _render_template(template: str, values: Mapping[str, str]) -> str:
    # 单次正则替换，防止消息正文中的花括号被二次展开或触发 KeyError
    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        return values[key] if key in values else match.group(0)

    return _TEMPLATE_TOKEN_RE.sub(_replace, template)


def format_mc_to_qq_message(
    template: str,
    *,
    server_name: str,
    server_id: str,
    player_name: str,
    player_uuid: str,
    message: str,
) -> str:
    values: dict[str, str] = {
        "SERVER_NAME": server_name,
        "SERVER_ID": server_id,
        "PLAYER_NAME": player_name,
        "PLAYER_UUID": player_uuid,
        "MSG": message,
    }
    return _render_template(template, values)


def format_chat_message(
    template: str,
    *,
    server_name: str,
    server_id: str,
    player_name: str,
    player_uuid: str,
    text: str,
) -> str:
    return format_mc_to_qq_message(
        template,
        server_name=server_name,
        server_id=server_id,
        player_name=player_name,
        player_uuid=player_uuid,
        message=text,
    )


def format_join_message(
    template: str,
    ev: McPlayerJoinEvent,
    *,
    server_name: str,
    server_id: str,
) -> str:
    return format_mc_to_qq_message(
        template,
        server_name=server_name,
        server_id=server_id,
        player_name=ev.player.nickname,
        player_uuid=ev.player.uuid or "",
        message="加入了服务器",
    )


def format_quit_message(
    template: str,
    ev: McPlayerQuitEvent,
    *,
    server_name: str,
    server_id: str,
) -> str:
    return format_mc_to_qq_message(
        template,
        server_name=server_name,
        server_id=server_id,
        player_name=ev.player.nickname,
        player_uuid=ev.player.uuid or "",
        message="退出了服务器",
    )


def format_death_message(
    template: str,
    ev: McPlayerDeathEvent,
    *,
    server_name: str,
    server_id: str,
) -> str:
    reason = render_translate_text(ev.death)
    body = f"死亡: {reason}" if reason else "死亡"
    return format_mc_to_qq_message(
        template,
        server_name=server_name,
        server_id=server_id,
        player_name=ev.player.nickname,
        player_uuid=ev.player.uuid or "",
        message=body,
    )


def format_achievement_message(
    template: str,
    ev: McPlayerAchievementEvent,
    *,
    server_name: str,
    server_id: str,
) -> str:
    title = ""
    if ev.achievement.translation is not None:
        title = render_translate_text(ev.achievement.translation)
    elif ev.achievement.display is not None and ev.achievement.display.title is not None:
        title = render_translate_text(ev.achievement.display.title)
    if not title:
        title = ev.achievement.key
    return format_mc_to_qq_message(
        template,
        server_name=server_name,
        server_id=server_id,
        player_name=ev.player.nickname,
        player_uuid=ev.player.uuid or "",
        message=f"获得了成就: {title}",
    )


def format_command_message(
    template: str,
    ev: McPlayerCommandEvent,
    *,
    server_name: str,
    server_id: str,
) -> str:
    return format_mc_to_qq_message(
        template,
        server_name=server_name,
        server_id=server_id,
        player_name=ev.player.nickname,
        player_uuid=ev.player.uuid or "",
        message=f"执行了命令: {ev.command}",
    )


def _build_segment_components(
    segments: Sequence[RelaySegment],
    *,
    chat_image_cicode: bool = False,
) -> list[dict[str, object]]:
    components: list[dict[str, object]] = []
    for seg in segments:
        if seg.kind in {"text", "at"}:
            components.append({"text": seg.text, "color": "white"})
        elif seg.kind == "image":
            if seg.url and is_http_url(seg.url):
                if chat_image_cicode:
                    components.append({"text": f"[[CICode,url={seg.url},name=图片]]", "color": "white"})
                else:
                    components.append(_clickable_text("[图片]", seg.url, "点击查看图片", color="green"))
            else:
                components.append({"text": "[图片]", "color": "white"})
        elif seg.kind == "file":
            label = seg.text if seg.text else "[文件]"
            if seg.url and is_http_url(seg.url):
                components.append(_clickable_text(label, seg.url, "点击查看文件", color="aqua"))
            else:
                components.append({"text": label, "color": "white"})
        elif seg.kind == "video":
            if seg.url and is_http_url(seg.url):
                components.append(_clickable_text("[视频]", seg.url, "点击查看视频", color="light_purple"))
            else:
                components.append({"text": "[视频]", "color": "white"})
        elif seg.kind == "record":
            if seg.url and is_http_url(seg.url):
                components.append(_clickable_text("[语音]", seg.url, "点击播放语音", color="gold"))
            else:
                components.append({"text": "[语音]", "color": "white"})
        elif seg.kind == "reply":
            if seg.hover:
                components.append(_hover_text("[回复]", seg.hover, color="gray"))
            else:
                components.append({"text": "[回复]", "color": "gray"})
        elif seg.kind == "node":
            if seg.hover:
                components.append(_hover_text("[合并转发]", seg.hover, color="gray"))
            else:
                components.append({"text": "[合并转发]", "color": "gray"})
        elif seg.kind in {"face", "emoji"}:
            if seg.url and is_http_url(seg.url):
                components.append(_clickable_text("[表情]", seg.url, "点击查看表情", color="gold"))
            elif seg.hover:
                components.append(_hover_text("[表情]", seg.hover, color="gold"))
            else:
                components.append({"text": "[表情]", "color": "gold"})
        else:
            label = seg.text if seg.text else f"[{seg.kind}]"
            if seg.url and is_http_url(seg.url):
                components.append(_clickable_text(label, seg.url, f"点击查看{seg.kind}", color="gray"))
            elif seg.hover:
                components.append(_hover_text(label, seg.hover, color="gray"))
            else:
                components.append({"text": label, "color": "gray"})
    return components


def build_qq_to_mc_components(
    template: str,
    *,
    group_name: str,
    group_id: str,
    user_name: str,
    user_id: str,
    segments: Sequence[RelaySegment],
    chat_image_cicode: bool = False,
) -> list[dict[str, object]]:
    values: dict[str, str] = {
        "GROUP_NAME": group_name,
        "GROUP_ID": group_id,
        "USER_NAME": user_name,
        "USER_ID": user_id,
    }
    segment_components = _build_segment_components(segments, chat_image_cicode=chat_image_cicode)
    parts = template.split("{MSG}")
    if len(parts) == 1:
        rendered = _render_template(template, values)
        components: list[dict[str, object]] = []
        if rendered:
            components.append({"text": rendered, "color": "white"})
        components.extend(segment_components)
        return components

    components = []
    for idx, part in enumerate(parts):
        rendered = _render_template(part, values)
        if rendered:
            components.append({"text": rendered, "color": "white"})
        if idx < len(parts) - 1:
            components.extend(segment_components)
    return components
