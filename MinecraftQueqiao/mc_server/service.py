"""群服绑定与 MCAdapter 服务器状态展示服务。"""

from .resolver import format_server_label, resolve_server_by_ref
from ..utils.adapter_bridge import (
    ADAPTER_MISSING_MSG,
    AdapterServerStatus,
    is_known_mc_bot,
    is_server_connected,
    is_adapter_available,
    list_adapter_servers,
)
from ..utils.database.group_bind import MCQQBind


def _format_bot_label(bot_id: str, adapter_map: dict[str, AdapterServerStatus]) -> str:
    if bot_id in adapter_map and adapter_map[bot_id].server_name:
        return f"{adapter_map[bot_id].server_name}（{bot_id}）"
    return bot_id


def _load_adapter_map() -> dict[str, AdapterServerStatus]:
    if not is_adapter_available():
        return {}
    raw_list, _ = list_adapter_servers()
    if raw_list is None:
        return {}
    return {item.bot_id: item for item in raw_list}


def _format_adapter_state(status: AdapterServerStatus) -> str:
    if not status.enabled:
        return "离线（已禁用）"
    if status.connected:
        return "在线"
    return "离线"


async def format_server_list() -> str:
    if not is_adapter_available():
        return ADAPTER_MISSING_MSG

    servers, err = list_adapter_servers()
    if err is not None or servers is None:
        return err or "获取服务器列表失败"
    if not servers:
        return "MCAdapter 暂无已配置服务器，请在 WebConsole「MCAdapter」插件配置页添加并应用。"

    lines = ["已配置服务器（来源：MCAdapter）："]
    for item in servers:
        name_hint = f" | {item.server_name}" if item.server_name else ""
        lines.append(f"- {item.bot_id}{name_hint} [{item.mode}/{_format_adapter_state(item)}]")
    return "\n".join(lines)


async def bind_group_server(
    group_id: str,
    qq_bot_id: str,
    ref: str,
    *,
    set_default: bool = False,
) -> tuple[str | None, str | None]:
    if not group_id:
        return None, "该指令仅限群聊或 MC 服务器内使用"

    server, err = await resolve_server_by_ref(ref)
    if err is not None or server is None:
        return None, err or "未找到指定服务器"

    if is_known_mc_bot(qq_bot_id):
        if set_default:
            return None, "MC 服务器内连接不支持 default 参数"
        source_bot_id = qq_bot_id
        if server.bot_id == source_bot_id:
            return None, "不能连接服务器自身"
        res_ab = await MCQQBind.bind_group(source_bot_id, server.bot_id, source_bot_id, set_default=False)
        res_ba = await MCQQBind.bind_group(server.bot_id, source_bot_id, server.bot_id, set_default=False)
        adapter_map = _load_adapter_map()
        src_label = _format_bot_label(source_bot_id, adapter_map)
        dst_label = format_server_label(server)
        if res_ab.status == "exists" and res_ba.status == "exists":
            return f"当前已与服务器建立双向连接：{src_label} <-> {dst_label}", None
        return f"已建立双向连接：{src_label} <-> {dst_label}", None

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
        return None, "该指令仅限群聊或 MC 服务器内使用"

    clean_bot_id = ref.strip()
    if not clean_bot_id:
        return None, "服务器标识不能为空"

    adapter_map = _load_adapter_map()
    if is_known_mc_bot(qq_bot_id):
        source_bot_id = qq_bot_id
        removed_ab = await MCQQBind.unbind_group(source_bot_id, clean_bot_id, source_bot_id)
        removed_ba = await MCQQBind.unbind_group(clean_bot_id, source_bot_id, clean_bot_id)
        src_label = _format_bot_label(source_bot_id, adapter_map)
        dst_label = _format_bot_label(clean_bot_id, adapter_map)
        if not removed_ab and not removed_ba:
            return None, f"当前未连接服务器：{dst_label}"
        return f"已断开双向连接：{src_label} <-/-> {dst_label}", None

    prev_default = await MCQQBind.get_default_for_group(group_id, qq_bot_id)
    was_default = prev_default is not None and prev_default.server_bot_id == clean_bot_id

    removed = await MCQQBind.unbind_group(group_id, clean_bot_id, qq_bot_id)
    label = _format_bot_label(clean_bot_id, adapter_map)
    if not removed:
        return None, f"本群未绑定服务器：{label}"

    msg = f"本群已解绑服务器：{label}"
    if was_default:
        next_default = await MCQQBind.get_default_for_group(group_id, qq_bot_id)
        if next_default is not None:
            next_label = _format_bot_label(next_default.server_bot_id, adapter_map)
            msg = f"{msg}\n当前默认服务器：{next_label}"
    return msg, None


async def set_default_group_server(group_id: str, qq_bot_id: str, ref: str) -> tuple[str | None, str | None]:
    if not group_id or is_known_mc_bot(qq_bot_id):
        return None, "该指令仅限群聊使用"

    server, err = await resolve_server_by_ref(ref)
    if err is not None or server is None:
        return None, err or "未找到指定服务器"

    updated = await MCQQBind.set_default(group_id, server.bot_id, qq_bot_id)
    label = format_server_label(server)
    if not updated:
        return None, f"本群尚未绑定服务器：{label}，请先使用 mc连接"
    return f"已将本群默认服务器设为：{label}", None


async def format_group_binds(group_id: str, qq_bot_id: str) -> str:
    if not group_id:
        return "该指令仅限群聊或 MC 服务器内使用"

    adapter_available = is_adapter_available()
    adapter_map = _load_adapter_map()

    if is_known_mc_bot(qq_bot_id):
        source_bot_id = qq_bot_id
        outgoing = await MCQQBind.get_by_group(source_bot_id, source_bot_id)
        incoming = await MCQQBind.get_groups_by_server(source_bot_id)
        peer_ids: list[str] = []
        seen: set[str] = {source_bot_id}
        for bind in outgoing:
            if bind.server_bot_id and bind.server_bot_id not in seen and is_known_mc_bot(bind.server_bot_id):
                seen.add(bind.server_bot_id)
                peer_ids.append(bind.server_bot_id)
        for bind in incoming:
            if (
                bind.group_id
                and bind.qq_bot_id == bind.group_id
                and bind.group_id not in seen
                and is_known_mc_bot(bind.group_id)
            ):
                seen.add(bind.group_id)
                peer_ids.append(bind.group_id)

        if not peer_ids:
            return "当前服务器尚未连接其他 MC 服务器，可使用 mc连接 <bot_id> 建立连接。"

        lines = ["当前服务器已连接的 MC 服务器："]
        for peer_id in peer_ids:
            if peer_id in adapter_map:
                srv = adapter_map[peer_id]
                label = _format_bot_label(peer_id, adapter_map)
                conn_label = _format_adapter_state(srv)
            elif not adapter_available:
                label = peer_id
                conn_label = "无适配器"
            else:
                label = f"{peer_id}（未在 MCAdapter 配置）"
                conn_label = "在线" if is_server_connected(peer_id) else "离线"
            lines.append(f"- {label} [{conn_label}]")
        return "\n".join(lines)

    binds = await MCQQBind.get_by_group(group_id, qq_bot_id)
    if not binds:
        return "本群尚未绑定服务器，可使用 mc连接 <bot_id> 绑定。"

    lines = ["本群已绑定服务器："]
    for bind in binds:
        if bind.server_bot_id in adapter_map:
            srv = adapter_map[bind.server_bot_id]
            label = f"{srv.server_name}（{srv.bot_id}）" if srv.server_name else srv.bot_id
            conn_label = _format_adapter_state(srv)
        elif not adapter_available:
            label = bind.server_bot_id
            conn_label = "无适配器"
        else:
            label = f"{bind.server_bot_id}（未在 MCAdapter 配置）"
            conn_label = "在线" if is_server_connected(bind.server_bot_id) else "离线"
        default_mark = " [默认]" if bind.is_default else ""
        lines.append(f"- {label} [{conn_label}]{default_mark}")
    return "\n".join(lines)
