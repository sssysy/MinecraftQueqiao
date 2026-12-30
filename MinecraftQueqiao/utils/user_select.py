"""从 Event 安全提取被 @ 用户 ID、发送者昵称与玩家 UUID 标识。"""

from uuid import UUID
from dataclasses import dataclass

from gsuid_core.models import Event


@dataclass(frozen=True)
class PlayerIdentity:
    name: str
    uuid: str | None = None

    @property
    def key(self) -> str:
        return self.uuid if self.uuid is not None else self.name

    @property
    def selector(self) -> str:
        return self.uuid if self.uuid is not None else self.name


def normalize_player_uuid(raw: str | None) -> str | None:
    if raw is None:
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    try:
        parsed = UUID(cleaned)
    except ValueError:
        return None
    if parsed.int == 0:
        return None
    return str(parsed)


def get_sender_uuid(ev: Event) -> str | None:
    if isinstance(ev.sender, dict) and "uuid" in ev.sender:
        raw_uuid = ev.sender["uuid"]
        if isinstance(raw_uuid, str):
            return normalize_player_uuid(raw_uuid)
    return None


def extract_at_user_ids(ev: Event) -> list[str]:
    users: list[str] = []
    if ev.at_list:
        for item in ev.at_list:
            if isinstance(item, (str, int)) and not isinstance(item, bool):
                uid = str(item).strip()
                if uid and uid not in users:
                    users.append(uid)
    elif ev.at:
        uid = ev.at.strip()
        if uid:
            users.append(uid)
    return users


def get_sender_display_name(ev: Event) -> str:
    if isinstance(ev.sender, dict) and "nickname" in ev.sender:
        nickname = ev.sender["nickname"]
        if isinstance(nickname, str) and nickname.strip():
            return nickname.strip()
    return ev.user_id
