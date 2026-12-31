"""MC 消息、假人与命令规则过滤工具。"""

from __future__ import annotations

import re
from collections.abc import Sequence

from gsuid_core.logger import logger


def _compile_rule(rule: str, *, flags: int = 0) -> re.Pattern[str] | None:
    try:
        return re.compile(rule, flags)
    except re.error:
        logger.warning(f"[鹊桥] 无效的正则表达式规则: {rule!r}")
        return None


def _iter_rules(rules: Sequence[str]) -> list[str]:
    return [rule.strip() for rule in rules if rule and rule.strip()]


def has_rules(rules: Sequence[str]) -> bool:
    return bool(_iter_rules(rules))


def match_rule(text: str, rule: str) -> bool:
    cleaned = rule.strip()
    if not cleaned:
        return False
    if cleaned.startswith("r:"):
        pattern = _compile_rule(cleaned[2:])
        if pattern is None:
            return False
        return pattern.search(text) is not None
    return text.startswith(cleaned)


def matches_any_rule(text: str, rules: Sequence[str]) -> bool:
    return any(match_rule(text, rule) for rule in rules)


def match_and_trim_prefix(text: str, prefixes: Sequence[str]) -> tuple[bool, str]:
    patterns = _iter_rules(prefixes)
    if not patterns:
        return False, text

    stripped = text.lstrip()
    for p in patterns:
        if p.startswith("r:"):
            pattern = _compile_rule(p[2:])
            if pattern is not None and pattern.search(text) is not None:
                return True, text
        elif stripped.startswith(p):
            return True, stripped[len(p) :].lstrip()
        elif text.startswith(p):
            return True, text[len(p) :].lstrip()
    return False, text


def is_blacklisted(text: str, blacklist: Sequence[str]) -> bool:
    patterns = _iter_rules(blacklist)
    if not patterns:
        return False

    stripped = text.lstrip()
    for p in patterns:
        if p.startswith("r:"):
            pattern = _compile_rule(p[2:])
            if pattern is not None and pattern.search(text) is not None:
                return True
        elif stripped.startswith(p) or text.startswith(p):
            return True
    return False


def should_forward_message(
    text: str,
    rules: Sequence[str],
    *,
    whitelist_mode: bool,
) -> bool:
    if whitelist_mode:
        return matches_any_rule(text, rules)
    return not matches_any_rule(text, rules)


def is_fake_player(player_name: str, rules: Sequence[str]) -> bool:
    if not player_name or player_name == "Unknown":
        return False
    target = player_name.strip()
    for rule in _iter_rules(rules):
        if rule.startswith("r:"):
            pattern = _compile_rule(rule[2:])
            if pattern is not None and pattern.fullmatch(target) is not None:
                return True
        elif target == rule:
            return True
    return False


def _strip_mc_namespace(cmd: str) -> str:
    stripped = cmd.lstrip("/")
    if stripped.lower().startswith("minecraft:"):
        return stripped[len("minecraft:") :]
    return stripped


def matches_command_rule(command: str, rules: Sequence[str]) -> bool:
    if not command:
        return False
    cmd_raw = command.strip()
    cmd_no_slash = cmd_raw.lstrip("/")
    cmd_norm = _strip_mc_namespace(cmd_raw)
    cmd_raw_lower = cmd_raw.lower()
    cmd_lower = cmd_no_slash.lower()
    cmd_norm_lower = cmd_norm.lower()

    for rule in _iter_rules(rules):
        if rule.startswith("r:"):
            pattern = _compile_rule(rule[2:], flags=re.IGNORECASE)
            if pattern is not None and (
                pattern.search(cmd_raw) is not None
                or pattern.search(cmd_no_slash) is not None
                or pattern.search(cmd_norm) is not None
            ):
                return True
        else:
            p_clean = _strip_mc_namespace(rule).lower()
            p_raw = rule.lower()
            if (
                cmd_norm_lower.startswith(p_clean)
                or cmd_lower.startswith(p_clean)
                or cmd_raw_lower.startswith(p_raw)
                or cmd_raw_lower.startswith("/" + p_clean)
            ):
                return True
    return False


def is_command_allowed(
    command: str,
    rules: Sequence[str],
    *,
    whitelist_mode: bool,
) -> bool:
    if not command:
        return not whitelist_mode
    matched = matches_command_rule(command, rules)
    return matched if whitelist_mode else not matched
