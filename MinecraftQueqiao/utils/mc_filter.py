"""MC 消息、假人与命令规则过滤工具。"""

from __future__ import annotations

import re
from collections.abc import Sequence

from gsuid_core.logger import logger


def _compile_rule(rule: str) -> re.Pattern[str] | None:
    try:
        return re.compile(rule)
    except re.error:
        logger.warning(f"[鹊桥] 无效的正则表达式规则: {rule!r}")
        return None


def match_rule(text: str, rule: str) -> bool:
    if not rule.strip():
        return False
    if text.startswith(rule):
        return True
    pattern = _compile_rule(rule)
    if pattern is None:
        return False
    return pattern.search(text) is not None


def matches_any_rule(text: str, rules: Sequence[str]) -> bool:
    return any(match_rule(text, rule) for rule in rules)


def should_forward_message(
    text: str,
    whitelist: Sequence[str],
    blacklist: Sequence[str],
) -> bool:
    if any(rule.strip() for rule in whitelist):
        return matches_any_rule(text, whitelist)
    return not matches_any_rule(text, blacklist)


def is_fake_player(player_name: str, rules: Sequence[str]) -> bool:
    for rule in rules:
        if not rule.strip():
            continue
        if player_name == rule:
            return True
        pattern = _compile_rule(rule)
        if pattern is not None and pattern.fullmatch(player_name) is not None:
            return True
    return False


def is_command_blocked(command: str, blacklist: Sequence[str]) -> bool:
    stripped_cmd = command.lstrip().lstrip("/")
    if not stripped_cmd:
        return False
    first_token = stripped_cmd.split(maxsplit=1)[0].lower()
    for rule in blacklist:
        if not rule.strip():
            continue
        normalized_rule = rule.strip().lstrip("/").lower()
        if normalized_rule and first_token == normalized_rule:
            return True
        if match_rule(stripped_cmd, rule):
            return True
    return False
