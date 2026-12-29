"""业务服务器目标解析：直接从 MCAdapter 读取已配置 bot_id。"""

from dataclasses import dataclass

from ..utils.adapter_bridge import AdapterServerStatus, list_adapter_servers
from ..utils.database.group_bind import MCQQBind


@dataclass(frozen=True)
class ResolvedServer:
    bot_id: str
    display_name: str


def format_server_label(server: ResolvedServer) -> str:
    if server.display_name and server.display_name != server.bot_id:
        return f"{server.display_name}（{server.bot_id}）"
    return server.bot_id


def _to_resolved(status: AdapterServerStatus) -> ResolvedServer:
    return ResolvedServer(
        bot_id=status.bot_id,
        display_name=status.server_name.strip() or status.bot_id,
    )


async def resolve_server_by_ref(ref: str) -> tuple[ResolvedServer | None, str | None]:
    cleaned = ref.strip()
    if not cleaned:
        return None, "服务器标识不能为空"

    servers, err = list_adapter_servers()
    if err is not None or servers is None:
        return None, err or "无法获取 MCAdapter 服务器列表"

    for srv in servers:
        if srv.bot_id == cleaned:
            return _to_resolved(srv), None

    return None, f"未在 MCAdapter 中找到服务器：{cleaned}，请先在插件配置页添加"


async def resolve_target_server(
    group_id: str,
    qq_bot_id: str = "",
    ref: str | None = None,
) -> tuple[ResolvedServer | None, str | None]:
    if ref is not None:
        cleaned = ref.strip()
        if cleaned:
            return await resolve_server_by_ref(cleaned)

    if not group_id:
        return None, "当前不是群聊会话，请指定服务器 bot_id"

    default_bind = await MCQQBind.get_default_for_group(group_id, qq_bot_id)
    if default_bind is None:
        binds = await MCQQBind.get_by_group(group_id, qq_bot_id)
        if not binds:
            return None, "本群尚未绑定服务器，请先使用 mc绑定服务器 <bot_id>"
        return None, "本群未设置默认服务器，请先使用 mc默认服务器 <bot_id>"

    servers, err = list_adapter_servers()
    if err is not None or servers is None:
        return None, err or "无法获取 MCAdapter 服务器列表"

    for srv in servers:
        if srv.bot_id == default_bind.server_bot_id:
            return _to_resolved(srv), None

    return None, f"本群默认服务器未在 MCAdapter 配置：{default_bind.server_bot_id}，请检查配置或重新绑定"
