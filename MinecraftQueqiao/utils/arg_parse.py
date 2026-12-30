"""统一指令参数解析：支持引号包裹含空格参数，兼容中文弯引号。"""

import shlex

_SMART_QUOTE_TRANS = str.maketrans(
    {
        "\u201c": '"',
        "\u201d": '"',
        "\u2018": "'",
        "\u2019": "'",
    }
)


def parse_cmd_args(text: str) -> tuple[list[str] | None, str | None]:
    cleaned = text.strip()
    if not cleaned:
        return [], None
    normalized = cleaned.translate(_SMART_QUOTE_TRANS)
    try:
        tokens = shlex.split(normalized, posix=True)
    except ValueError:
        return None, "参数引号未闭合，请检查成对的引号"
    return tokens, None
