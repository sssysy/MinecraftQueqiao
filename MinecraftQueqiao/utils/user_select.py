"""从 Event 安全提取被 @ 用户 ID 与发送者昵称。"""

from gsuid_core.models import Event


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
