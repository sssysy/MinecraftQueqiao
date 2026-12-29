"""服务器登记、删除级联清理与群服绑定业务服务。"""

from gsuid_core.logger import logger

from .resolver import format_server_label, resolve_server_by_ref
from ..utils.adapter_bridge import (
    AdapterServerStatus,
    is_server_connected,
    is_adapter_available,
    list_adapter_servers,
)
from ..utils.database.models import (
    MCQQBind,
    MCQQPoll,
    MCQQServer,
    MCQQWaypoint,
    MCQQRconWhitelist,
)


def _format_endpoint(host: str, port: int) -> str:
    if not host:
        return ""
    return f" | 直连 {host}:{port}"


def _format_adapter_state(status: AdapterServerStatus) -> str:
    if not status.enabled:
        return "离线（已禁用）"
    if status.connected:
        return "在线"
    return "离线"


async def add_or_update_server(
    bot_id: str,
    display_name: str,
    host: str = "",
    port: int = 25565,
) -> tuple[str | None, str | None]:
    clean_bot_id = bot_id.strip()
    clean_name = display_name.strip()
    clean_host = host.strip()

    if not clean_bot_id:
        return None, "bot_id 不能为空"
    if ":" in clean_bot_id:
        return None, "bot_id 不能包含冒号 ':'"
    if not clean_name:
        return None, "外显名不能为空"
    if isinstance(port, bool) or port < 1 or port > 65535:
        return None, "端口必须在 1 到 65535 之间"

    result = await MCQQServer.upsert_server(
        bot_id=clean_bot_id,
        display_name=clean_name,
        host=clean_host,
        port=port,
    )
    if result.status == "conflict":
        return None, result.reason or f"外显名已被其他服务器占用：{clean_name}"

    action = "添加" if result.status == "created" else "更新"
    logger.info(f"[鹊桥] {action}服务器：bot_id={clean_bot_id} display_name={clean_name}")
    return f"已{action}服务器：{clean_name}（{clean_bot_id}）{_format_endpoint(clean_host, port)}", None


async def remove_server(ref: str) -> tuple[str | None, str | None]:
    server, err = await resolve_server_by_ref(ref)
    if err is not None or server is None:
        return None, err or "未找到指定服务器"

    deleted = await MCQQServer.delete_by_bot_id(server.bot_id)
    if deleted is None:
        return None, f"服务器不存在或已被删除：{server.bot_id}"

    bind_count = await MCQQBind.delete_by_server(server.bot_id)
    rcon_count = await MCQQRconWhitelist.delete_by_server(server.bot_id)
    poll_count = await MCQQPoll.delete_by_server(server.bot_id)
    waypoint_count = await MCQQWaypoint.delete_by_server(server.bot_id)

    label = format_server_label(server)
    logger.info(
        f"[鹊桥] 删除服务器：bot_id={server.bot_id} binds={bind_count} "
        f"rcon={rcon_count} polls={poll_count} waypoints={waypoint_count}"
    )
    return (
        f"已删除服务器：{label}\n"
        f"级联清理：群绑定 {bind_count} 条，RCON 白名单 {rcon_count} 条，"
        f"定时公告 {poll_count} 条，传送点 {waypoint_count} 条"
    ), None


async def format_server_list() -> str:
    servers = await MCQQServer.list_all()
    adapter_available = is_adapter_available()
    adapter_list: list[AdapterServerStatus] = []
    adapter_map: dict[str, AdapterServerStatus] = {}
    adapter_err: str | None = None

    if adapter_available:
        raw_list, adapter_err = list_adapter_servers()
        if raw_list is not None:
            adapter_list = raw_list
            adapter_map = {item.bot_id: item for item in raw_list}

    lines: list[str] = []
    if servers:
        lines.append("已登记服务器：")
        for row in servers:
            if not adapter_available:
                state_label = "无适配器"
            elif row.bot_id in adapter_map:
                state_label = _format_adapter_state(adapter_map[row.bot_id])
            elif is_server_connected(row.bot_id):
                state_label = "在线"
            else:
                state_label = "离线"
            lines.append(f"- {row.display_name}（{row.bot_id}）[{state_label}]{_format_endpoint(row.host, row.port)}")
    else:
        lines.append("暂无已登记服务器，可使用 mc添加服务器 <bot_id> <外显名> [直连IP] [端口] 添加。")

    if adapter_available:
        registered_ids = {row.bot_id for row in servers}
        unregistered = [item for item in adapter_list if item.bot_id not in registered_ids]
        if unregistered:
            lines.append("适配器中尚未登记的服务器：")
            for item in unregistered:
                name_hint = f" | {item.server_name}" if item.server_name else ""
                lines.append(f"- {item.bot_id}{name_hint} [{item.mode}/{_format_adapter_state(item)}]")
        if adapter_err is not None:
            lines.append(f"适配器状态获取失败：{adapter_err}")
    else:
        lines.append("提示：未安装 MCAdapter，仅显示已登记元数据。")

    return "\n".join(lines)


async def bind_group_server(
    group_id: str,
    qq_bot_id: str,
    ref: str,
    *,
    set_default: bool = False,
) -> tuple[str | None, str | None]:
    if not group_id:
        return None, "该指令仅限群聊使用"

    server, err = await resolve_server_by_ref(ref)
    if err is not None or server is None:
        return None, err or "未找到指定服务器"

    result = await MCQQBind.bind_group(group_id, server.bot_id, qq_bot_id, set_default=set_default)
    label = format_server_label(server)

    if result.status == "created":
        default_bind = await MCQQBind.get_default_for_group(group_id, qq_bot_id)
        is_def = default_bind is not None and default_bind.server_bot_id == server.bot_id
        suffix = "（已设为默认）" if is_def else ""
        return f"本群已绑定服务器：{label}{suffix}", None
    if result.status == "updated":
        return f"本群已将 {label} 设为默认服务器", None
    return f"本群已绑定服务器：{label}", None


async def unbind_group_server(group_id: str, qq_bot_id: str, ref: str) -> tuple[str | None, str | None]:
    if not group_id:
        return None, "该指令仅限群聊使用"

    server, err = await resolve_server_by_ref(ref)
    if err is not None or server is None:
        return None, err or "未找到指定服务器"

    prev_default = await MCQQBind.get_default_for_group(group_id, qq_bot_id)
    was_default = prev_default is not None and prev_default.server_bot_id == server.bot_id

    removed = await MCQQBind.unbind_group(group_id, server.bot_id, qq_bot_id)
    label = format_server_label(server)
    if not removed:
        return None, f"本群未绑定服务器：{label}"

    msg = f"本群已解绑服务器：{label}"
    if was_default:
        next_default = await MCQQBind.get_default_for_group(group_id, qq_bot_id)
        if next_default is not None:
            next_row = await MCQQServer.get_by_bot_id(next_default.server_bot_id)
            next_label = f"{next_row.display_name}（{next_row.bot_id}）" if next_row else next_default.server_bot_id
            msg = f"{msg}\n当前默认服务器：{next_label}"
    return msg, None


async def set_default_group_server(group_id: str, qq_bot_id: str, ref: str) -> tuple[str | None, str | None]:
    if not group_id:
        return None, "该指令仅限群聊使用"

    server, err = await resolve_server_by_ref(ref)
    if err is not None or server is None:
        return None, err or "未找到指定服务器"

    updated = await MCQQBind.set_default(group_id, server.bot_id, qq_bot_id)
    label = format_server_label(server)
    if not updated:
        return None, f"本群尚未绑定服务器：{label}，请先使用 mc绑定服务器"
    return f"已将本群默认服务器设为：{label}", None


async def format_group_binds(group_id: str, qq_bot_id: str) -> str:
    if not group_id:
        return "该指令仅限群聊使用"

    binds = await MCQQBind.get_by_group(group_id, qq_bot_id)
    if not binds:
        return "本群尚未绑定服务器，可使用 mc绑定服务器 <bot_id|外显名> 绑定。"

    servers = await MCQQServer.list_all()
    server_map = {row.bot_id: row for row in servers}
    adapter_available = is_adapter_available()

    lines = ["本群已绑定服务器："]
    for bind in binds:
        if bind.server_bot_id in server_map:
            row = server_map[bind.server_bot_id]
            label = f"{row.display_name}（{row.bot_id}）"
        else:
            label = f"{bind.server_bot_id}（未登记）"
        if adapter_available:
            conn_label = "在线" if is_server_connected(bind.server_bot_id) else "离线"
        else:
            conn_label = "无适配器"
        default_mark = " [默认]" if bind.is_default else ""
        lines.append(f"- {label} [{conn_label}]{default_mark}")
    return "\n".join(lines)
