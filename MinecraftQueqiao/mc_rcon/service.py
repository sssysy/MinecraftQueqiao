"""RCON 远程命令执行与权限白名单业务服务。"""

from gsuid_core.logger import logger

from ..utils.mc_filter import is_command_blocked
from ..mc_server.resolver import (
    ResolvedServer,
    format_server_label,
    resolve_server_by_ref,
    resolve_target_server,
)
from ..mc_config.mc_config import mc_config
from ..utils.adapter_bridge import call_send_rcon_command
from ..utils.database.models import MCQQServer, MCQQRconWhitelist


def _get_command_blacklist() -> list[str]:
    raw = mc_config.get_config("command_blacklist").data
    if not isinstance(raw, list):
        return []
    return [item for item in raw if isinstance(item, str)]


def _extract_cmd_head(command: str) -> str:
    stripped = command.lstrip().lstrip("/")
    if not stripped:
        return "(空)"
    return stripped.split(maxsplit=1)[0][:32]


async def _resolve_scope(server_ref: str | None) -> tuple[tuple[str, str] | None, str | None]:
    if server_ref is None:
        return ("", "全局"), None
    server, err = await resolve_server_by_ref(server_ref)
    if server is None:
        return None, err or "未找到目标服务器"
    return (server.bot_id, f"服务器 {format_server_label(server)}"), None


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

    if user_pm != 0 and not await MCQQRconWhitelist.is_whitelisted(user_id, server.bot_id):
        return None, "无 RCON 操作权限"

    blacklist = _get_command_blacklist()
    if is_command_blocked(command, blacklist):
        return None, "该指令已被黑名单屏蔽"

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


async def add_rcon_whitelist(
    user_id: str,
    *,
    server_ref: str | None = None,
) -> tuple[str | None, str | None]:
    cleaned_user = user_id.strip()
    if not cleaned_user:
        return None, "用户 ID 不能为空"

    scope, err = await _resolve_scope(server_ref)
    if scope is None:
        return None, err or "未找到目标服务器"
    server_bot_id, scope_label = scope

    added = await MCQQRconWhitelist.add_user(cleaned_user, server_bot_id)
    if not added:
        return None, f"用户 {cleaned_user} 已在{scope_label} RCON 白名单中"

    logger.info(f"[鹊桥] 添加 RCON 白名单 user={cleaned_user} server={server_bot_id or '*'}")
    return f"已将用户 {cleaned_user} 添加到{scope_label} RCON 白名单", None


async def remove_rcon_whitelist(
    user_id: str,
    *,
    server_ref: str | None = None,
) -> tuple[str | None, str | None]:
    cleaned_user = user_id.strip()
    if not cleaned_user:
        return None, "用户 ID 不能为空"

    scope, err = await _resolve_scope(server_ref)
    if scope is None:
        return None, err or "未找到目标服务器"
    server_bot_id, scope_label = scope

    removed = await MCQQRconWhitelist.remove_user(cleaned_user, server_bot_id)
    if not removed:
        return None, f"用户 {cleaned_user} 不在{scope_label} RCON 白名单中"

    logger.info(f"[鹊桥] 移除 RCON 白名单 user={cleaned_user} server={server_bot_id or '*'}")
    return f"已将用户 {cleaned_user} 移出{scope_label} RCON 白名单", None


async def format_rcon_whitelist(
    *,
    server_ref: str | None = None,
) -> tuple[str | None, str | None]:
    if server_ref is not None:
        server, err = await resolve_server_by_ref(server_ref)
        if server is None:
            return None, err or "未找到目标服务器"

        server_rows = await MCQQRconWhitelist.list_by_server(server.bot_id)
        global_rows = await MCQQRconWhitelist.list_by_server("")
        lines = [f"[{format_server_label(server)}] RCON 白名单："]
        if server_rows:
            lines.append("专属白名单：" + "、".join(row.user_id for row in server_rows))
        else:
            lines.append("专属白名单：（无）")
        if global_rows:
            lines.append("全局白名单（对该服同样生效）：" + "、".join(row.user_id for row in global_rows))
        else:
            lines.append("全局白名单：（无）")
        return "\n".join(lines), None

    rows = await MCQQRconWhitelist.list_all()
    if not rows:
        return "当前 RCON 白名单为空", None

    global_users: list[str] = []
    server_users: dict[str, list[str]] = {}
    for row in rows:
        if not row.server_bot_id:
            global_users.append(row.user_id)
        else:
            if row.server_bot_id not in server_users:
                server_users[row.server_bot_id] = []
            server_users[row.server_bot_id].append(row.user_id)

    server_labels: dict[str, str] = {}
    if server_users:
        for srv in await MCQQServer.list_all():
            server_labels[srv.bot_id] = f"{srv.display_name}（{srv.bot_id}）"

    lines = ["RCON 白名单列表："]
    if global_users:
        lines.append("全局：" + "、".join(global_users))
    for bot_id, users in server_users.items():
        label = server_labels[bot_id] if bot_id in server_labels else bot_id
        lines.append(f"{label}：" + "、".join(users))
    return "\n".join(lines), None
