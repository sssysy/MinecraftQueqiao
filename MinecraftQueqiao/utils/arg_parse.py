"""统一指令参数解析：空格切分，参数内空格用 \\+ 转义还原。"""


def decode_arg(token: str) -> str:
    return token.replace("\\+", " ")


def split_cmd_args(text: str) -> list[str]:
    cleaned = text.strip()
    if not cleaned:
        return []
    return cleaned.split()
