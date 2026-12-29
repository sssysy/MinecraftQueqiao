"""鹊桥 V2 入站事件与查询响应的数据模型和纯函数解析器。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class McPlayerInfo:
    nickname: str
    uuid: str | None = None
    address: str | None = None
    health: float | None = None
    max_health: float | None = None
    experience_level: int | None = None
    experience_progress: float | None = None
    total_experience: int | None = None
    is_op: bool | None = None
    walk_speed: float | None = None
    x: float | None = None
    y: float | None = None
    z: float | None = None


@dataclass(frozen=True)
class McTranslate:
    key: str | None = None
    args: tuple[McTranslate, ...] = ()
    text: str = ""


@dataclass(frozen=True)
class McAchievementDisplay:
    title: McTranslate | None = None
    description: McTranslate | None = None
    frame: str | None = None


@dataclass(frozen=True)
class McAchievement:
    key: str
    display: McAchievementDisplay | None = None
    translation: McTranslate | None = None


@dataclass(frozen=True)
class McPlayerJoinEvent:
    player: McPlayerInfo
    server_type: str = ""
    server_version: str = ""


@dataclass(frozen=True)
class McPlayerQuitEvent:
    player: McPlayerInfo
    server_type: str = ""
    server_version: str = ""


@dataclass(frozen=True)
class McPlayerDeathEvent:
    player: McPlayerInfo
    death: McTranslate
    server_type: str = ""
    server_version: str = ""


@dataclass(frozen=True)
class McPlayerAchievementEvent:
    player: McPlayerInfo
    achievement: McAchievement
    server_type: str = ""
    server_version: str = ""


@dataclass(frozen=True)
class McPlayerCommandEvent:
    player: McPlayerInfo
    command: str
    server_type: str = ""
    server_version: str = ""


@dataclass(frozen=True)
class McServerStatusData:
    server_type: str | None = None
    server_version: str | None = None
    online_players: int | None = None
    max_players: int | None = None
    motd: str | None = None
    version_name: str | None = None


@dataclass(frozen=True)
class McPlayerSummary:
    nickname: str
    uuid: str | None = None


def _as_str_dict(raw: object) -> dict[str, object] | None:
    if not isinstance(raw, dict):
        return None
    result: dict[str, object] = {}
    for key, val in raw.items():
        if not isinstance(key, str):
            return None
        result[key] = val
    return result


def _opt_str(data: dict[str, object], key: str) -> str | None:
    if key not in data:
        return None
    val = data[key]
    return val if isinstance(val, str) else None


def _opt_int(data: dict[str, object], key: str) -> int | None:
    if key not in data:
        return None
    val = data[key]
    if isinstance(val, int) and not isinstance(val, bool):
        return val
    return None


def _opt_count(data: dict[str, object], key: str) -> int | None:
    # 鹊桥 V2 get_status 的 server_list_ping.players 可能返回整数型 float
    if key not in data:
        return None
    val = data[key]
    if isinstance(val, bool):
        return None
    if isinstance(val, int):
        return val
    if isinstance(val, float) and val.is_integer():
        return int(val)
    return None


def _opt_float(data: dict[str, object], key: str) -> float | None:
    if key not in data:
        return None
    val = data[key]
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return float(val)
    return None


def _opt_bool(data: dict[str, object], key: str) -> bool | None:
    if key not in data:
        return None
    val = data[key]
    return val if isinstance(val, bool) else None


def _extract_server_meta(data: dict[str, object]) -> tuple[str, str]:
    server_type = _opt_str(data, "server_type")
    server_version = _opt_str(data, "server_version")
    return (
        server_type if server_type is not None else "",
        server_version if server_version is not None else "",
    )


def _extract_component_text(raw: object) -> str | None:
    if isinstance(raw, str):
        return raw
    if isinstance(raw, list):
        parts: list[str] = []
        for item in raw:
            part = _extract_component_text(item)
            if part is not None:
                parts.append(part)
        return "".join(parts) if parts else None
    data = _as_str_dict(raw)
    if data is None:
        return None
    parts = []
    text = _opt_str(data, "text")
    if text is not None:
        parts.append(text)
    if "extra" in data:
        extra = _extract_component_text(data["extra"])
        if extra is not None:
            parts.append(extra)
    return "".join(parts) if parts else None


def parse_player_info(raw: object) -> McPlayerInfo | None:
    data = _as_str_dict(raw)
    if data is None:
        return None
    nickname = _opt_str(data, "nickname")
    if nickname is None or not nickname:
        return None
    return McPlayerInfo(
        nickname=nickname,
        uuid=_opt_str(data, "uuid"),
        address=_opt_str(data, "address"),
        health=_opt_float(data, "health"),
        max_health=_opt_float(data, "max_health"),
        experience_level=_opt_int(data, "experience_level"),
        experience_progress=_opt_float(data, "experience_progress"),
        total_experience=_opt_int(data, "total_experience"),
        is_op=_opt_bool(data, "is_op"),
        walk_speed=_opt_float(data, "walk_speed"),
        x=_opt_float(data, "x"),
        y=_opt_float(data, "y"),
        z=_opt_float(data, "z"),
    )


def parse_translate(raw: object) -> McTranslate | None:
    data = _as_str_dict(raw)
    if data is None:
        return None
    if "key" not in data and "text" not in data and "args" not in data:
        return None

    key: str | None = None
    if "key" in data and data["key"] is not None:
        if not isinstance(data["key"], str):
            return None
        key = data["key"]

    has_text = False
    text = ""
    if "text" in data and data["text"] is not None:
        if not isinstance(data["text"], str):
            return None
        has_text = True
        text = data["text"]

    args_items: list[McTranslate] = []
    if "args" in data and data["args"] is not None:
        raw_args = data["args"]
        if not isinstance(raw_args, list):
            return None
        for item in raw_args:
            parsed_arg = parse_translate(item)
            if parsed_arg is None:
                return None
            args_items.append(parsed_arg)

    if not has_text and key is None and not args_items:
        return None
    return McTranslate(key=key, args=tuple(args_items), text=text)


def parse_player_join(raw: object) -> McPlayerJoinEvent | None:
    data = _as_str_dict(raw)
    if data is None or "player" not in data:
        return None
    player = parse_player_info(data["player"])
    if player is None:
        return None
    server_type, server_version = _extract_server_meta(data)
    return McPlayerJoinEvent(
        player=player,
        server_type=server_type,
        server_version=server_version,
    )


def parse_player_quit(raw: object) -> McPlayerQuitEvent | None:
    data = _as_str_dict(raw)
    if data is None or "player" not in data:
        return None
    player = parse_player_info(data["player"])
    if player is None:
        return None
    server_type, server_version = _extract_server_meta(data)
    return McPlayerQuitEvent(
        player=player,
        server_type=server_type,
        server_version=server_version,
    )


def parse_player_death(raw: object) -> McPlayerDeathEvent | None:
    data = _as_str_dict(raw)
    if data is None or "player" not in data or "death" not in data:
        return None
    player = parse_player_info(data["player"])
    if player is None:
        return None
    death = parse_translate(data["death"])
    if death is None:
        return None
    server_type, server_version = _extract_server_meta(data)
    return McPlayerDeathEvent(
        player=player,
        death=death,
        server_type=server_type,
        server_version=server_version,
    )


def parse_player_achievement(raw: object) -> McPlayerAchievementEvent | None:
    data = _as_str_dict(raw)
    if data is None or "player" not in data or "achievement" not in data:
        return None
    player = parse_player_info(data["player"])
    if player is None:
        return None
    ach_data = _as_str_dict(data["achievement"])
    if ach_data is None:
        return None
    # 严格遵循 V2/core 0.7.1：拒绝旧版 achievement.text 与误写字段名 translate
    if "text" in ach_data or "translate" in ach_data:
        return None
    key = _opt_str(ach_data, "key")
    if key is None or not key:
        return None

    translation: McTranslate | None = None
    if "translation" in ach_data and ach_data["translation"] is not None:
        translation = parse_translate(ach_data["translation"])
        if translation is None:
            return None

    display: McAchievementDisplay | None = None
    if "display" in ach_data and ach_data["display"] is not None:
        disp_data = _as_str_dict(ach_data["display"])
        if disp_data is None:
            return None
        title: McTranslate | None = None
        if "title" in disp_data and disp_data["title"] is not None:
            title = parse_translate(disp_data["title"])
            if title is None:
                return None
        description: McTranslate | None = None
        if "description" in disp_data and disp_data["description"] is not None:
            description = parse_translate(disp_data["description"])
            if description is None:
                return None
        display = McAchievementDisplay(
            title=title,
            description=description,
            frame=_opt_str(disp_data, "frame"),
        )

    server_type, server_version = _extract_server_meta(data)
    return McPlayerAchievementEvent(
        player=player,
        achievement=McAchievement(key=key, display=display, translation=translation),
        server_type=server_type,
        server_version=server_version,
    )


def parse_player_command(raw: object) -> McPlayerCommandEvent | None:
    data = _as_str_dict(raw)
    if data is None or "player" not in data or "command" not in data:
        return None
    player = parse_player_info(data["player"])
    if player is None:
        return None
    command = _opt_str(data, "command")
    if command is None or not command:
        return None
    server_type, server_version = _extract_server_meta(data)
    return McPlayerCommandEvent(
        player=player,
        command=command,
        server_type=server_type,
        server_version=server_version,
    )


def parse_server_status(raw: object) -> McServerStatusData | None:
    data = _as_str_dict(raw)
    if data is None:
        return None

    server_type = _opt_str(data, "server_type")
    server_version = _opt_str(data, "server_version")

    online_players = _opt_count(data, "online_players")
    if online_players is None:
        online_players = _opt_count(data, "online")

    max_players = _opt_count(data, "max_players")
    if max_players is None:
        max_players = _opt_count(data, "max")

    motd = _extract_component_text(data["motd"]) if "motd" in data else None
    if motd is None and "description" in data:
        motd = _extract_component_text(data["description"])

    version_name = _opt_str(data, "version_name")

    if "server_list_ping" in data:
        ping = _as_str_dict(data["server_list_ping"])
        if ping is not None:
            if "players" in ping:
                players = _as_str_dict(ping["players"])
                if players is not None:
                    if online_players is None:
                        online_players = _opt_count(players, "online")
                    if max_players is None:
                        max_players = _opt_count(players, "max")
            if motd is None:
                if "description" in ping:
                    motd = _extract_component_text(ping["description"])
                if motd is None and "motd" in ping:
                    motd = _extract_component_text(ping["motd"])
            if version_name is None and "version" in ping:
                version = _as_str_dict(ping["version"])
                if version is not None:
                    version_name = _opt_str(version, "name")

    return McServerStatusData(
        server_type=server_type,
        server_version=server_version,
        online_players=online_players,
        max_players=max_players,
        motd=motd,
        version_name=version_name,
    )


def parse_player_list(raw: object) -> list[McPlayerSummary] | None:
    items: list[object]
    if isinstance(raw, list):
        items = raw
    else:
        data = _as_str_dict(raw)
        if data is None or "players" not in data or not isinstance(data["players"], list):
            return None
        items = data["players"]

    summaries: list[McPlayerSummary] = []
    for item in items:
        entry = _as_str_dict(item)
        if entry is None:
            continue
        nickname = _opt_str(entry, "nickname")
        if nickname is None or not nickname:
            continue
        summaries.append(McPlayerSummary(nickname=nickname, uuid=_opt_str(entry, "uuid")))
    return summaries


def render_translate_text(model: McTranslate) -> str:
    if model.text:
        return model.text
    rendered_args = [part for arg in model.args if (part := render_translate_text(arg))]
    if model.key:
        if rendered_args:
            return f"{model.key} ({', '.join(rendered_args)})"
        return model.key
    return "".join(rendered_args)
