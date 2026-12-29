"""RCON 远程命令执行与管理员名单配置服务。"""

from gsuid_core.logger import logger

from ..utils.mc_filter import is_command_allowed
from ..mc_server.resolver import (
    ResolvedServer,
    format_server_label,
    resolve_server_by_ref,
    resolve_target_server,
)
from ..mc_config.mc_config import (
    get_bool_config,
    get_str_list_config,
    set_str_list_config,
)
from ..utils.adapter_bridge import call_send_rcon_command


def _is_rcon_whitelist_mode() -> bool:
    return get_bool_config("rcon_whitelist_mode", default=False)


def _get_rcon_filter_list() -> list[str]:
    return get_str_list_config("rcon_filter_list")


def _extract_cmd_head(command: str) -> str:
    stripped = command.lstrip().lstrip("/")
    if not stripped:
        return "(空)"
    return stripped.split(maxsplit=1)[0][:32]


def _get_rcon_admin_list() -> list[str]:
    return get_str_list_config("rcon_admin_list")


def is_rcon_admin(user_id: str, group_id: str) -> bool:
    cleaned_user = user_id.strip()
    if not cleaned_user:
        return False
    cleaned_group = group_id.strip()
    for raw_entry in _get_rcon_admin_list():
        entry = raw_entry.strip()
        if not entry:
            continue
        if ":" in entry:
            entry_group, entry_user = entry.split(":", 1)
            entry_group = entry_group.strip()
            entry_user = entry_user.strip()
            if (
                cleaned_group
                and entry_group
                and entry_user
                and entry_group == cleaned_group
                and entry_user == cleaned_user
            ):
                return True
        elif entry == cleaned_user:
            return True
    return False


def _build_admin_entry(
    user_id: str,
    group_id: str,
    *,
    is_global: bool,
) -> tuple[tuple[str, str, str] | None, str | None]:
    cleaned_user = user_id.strip()
    if not cleaned_user:
        return None, "用户 ID 不能为空"
    if ":" in cleaned_user:
        return None, "用户 ID 不能包含冒号"

    if is_global:
        return (cleaned_user, cleaned_user, "全局"), None

    cleaned_group = group_id.strip()
    if not cleaned_group:
        return None, "当前不在群聊中，请使用全局命令操作"
    return (cleaned_user, f"{cleaned_group}:{cleaned_user}", f"群 {cleaned_group}"), None


async def _resolve_rcon_target(
    group_id: str,
    qq_bot_id: str,
    tokens: list[str],
) -> tuple[tuple[ResolvedServer, str] | None, str | None]:
    # 首 token 能匹配已登记服务器且后续仍有指令时，才将其消费为目标服务器
    if len(tokens) >= 2:
        candidate, _ = await resolve_server_by_ref(tokens[0])
        if candidate is not None:
            return (candidate, " ".join(tokens[1:])), None

    server, err = await resolve_target_server(group_id, qq_bot_id, ref=None)
    if server is None:
        return None, err or "未找到目标服务器"
    return (server, " ".join(tokens)), None


async def execute_rcon(
    user_id: str,
    user_pm: int,
    group_id: str,
    qq_bot_id: str,
    raw_text: str,
) -> tuple[str | None, str | None]:
    tokens = raw_text.strip().split()
    if not tokens:
        return None, "指令不能为空\n用法：mcrcon [服务器] <指令>"

    target, err = await _resolve_rcon_target(group_id, qq_bot_id, tokens)
    if target is None:
        return None, err or "未找到目标服务器"
    server, command = target

    if user_pm != 0 and not is_rcon_admin(user_id, group_id):
        return None, "无 RCON 操作权限"

    whitelist_mode = _is_rcon_whitelist_mode()
    filter_list = _get_rcon_filter_list()
    if not is_command_allowed(command, filter_list, whitelist_mode=whitelist_mode):
        return None, "该指令不在白名单中" if whitelist_mode else "该指令已被黑名单屏蔽"

    if len(command.encode("utf-8")) > 1446:
        return None, "RCON 指令过长（超过 1446 UTF-8 字节）"

    output, call_err = await call_send_rcon_command(server.bot_id, command)
    cmd_head = _extract_cmd_head(command)
    logger.info(f"[鹊桥] RCON 执行 user={user_id} server={server.bot_id} cmd={cmd_head} ok={call_err is None}")
    if call_err is not None:
        return None, call_err

    label = format_server_label(server)
    if output:
        return f"[{label}] RCON 执行完成\n{output}", None
    return f"[{label}] RCON 执行完成（无输出）", None


def add_rcon_admin(
    user_id: str,
    group_id: str,
    *,
    is_global: bool,
) -> tuple[str | None, str | None]:
    built, err = _build_admin_entry(user_id, group_id, is_global=is_global)
    if built is None:
        return None, err or "参数错误"
    cleaned_user, entry, scope_label = built

    current = _get_rcon_admin_list()
    if any(item.strip() == entry for item in current):
        return None, f"用户 {cleaned_user} 已在{scope_label} RCON 管理员名单中"

    updated = [*current, entry]
    if not set_str_list_config("rcon_admin_list", updated):
        return None, "写入 RCON 管理员名单配置失败"

    logger.info(f"[鹊桥] 添加 RCON 管理员 entry={entry}")
    return f"已将用户 {cleaned_user} 添加到{scope_label} RCON 管理员名单", None


def remove_rcon_admin(
    user_id: str,
    group_id: str,
    *,
    is_global: bool,
) -> tuple[str | None, str | None]:
    built, err = _build_admin_entry(user_id, group_id, is_global=is_global)
    if built is None:
        return None, err or "参数错误"
    cleaned_user, entry, scope_label = built

    current = _get_rcon_admin_list()
    updated = [item for item in current if item.strip() != entry]
    if len(updated) == len(current):
        return None, f"用户 {cleaned_user} 不在{scope_label} RCON 管理员名单中"

    if not set_str_list_config("rcon_admin_list", updated):
        return None, "写入 RCON 管理员名单配置失败"

    logger.info(f"[鹊桥] 移除 RCON 管理员 entry={entry}")
    return f"已将用户 {cleaned_user} 移出{scope_label} RCON 管理员名单", None
