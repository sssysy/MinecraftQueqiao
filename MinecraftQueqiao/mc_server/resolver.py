"""业务服务器目标解析：仅按 bot_id 与外显名路由。"""

from dataclasses import dataclass

from ..utils.database.models import MCQQBind, MCQQServer


@dataclass(frozen=True)
class ResolvedServer:
    bot_id: str
    display_name: str
    host: str
    port: int


def format_server_label(server: ResolvedServer) -> str:
    return f"{server.display_name}（{server.bot_id}）"


def _to_resolved(row: MCQQServer) -> ResolvedServer:
    return ResolvedServer(
        bot_id=row.bot_id,
        display_name=row.display_name,
        host=row.host,
        port=row.port,
    )


async def resolve_server_by_ref(ref: str) -> tuple[ResolvedServer | None, str | None]:
    cleaned = ref.strip()
    if not cleaned:
        return None, "服务器标识不能为空"

    by_id = await MCQQServer.get_by_bot_id(cleaned)
    if by_id is not None:
        return _to_resolved(by_id), None

    by_name = await MCQQServer.get_by_display_name(cleaned)
    if by_name is not None:
        return _to_resolved(by_name), None

    return None, f"未找到服务器：{cleaned}，请先使用 mc服务器列表 查看"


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
        return None, "当前不是群聊会话，请指定服务器 bot_id 或外显名"

    default_bind = await MCQQBind.get_default_for_group(group_id, qq_bot_id)
    if default_bind is None:
        binds = await MCQQBind.get_by_group(group_id, qq_bot_id)
        if not binds:
            return None, "本群尚未绑定服务器，请先使用 mc绑定服务器 <bot_id|外显名>"
        return None, "本群未设置默认服务器，请先使用 mc默认服务器 <bot_id|外显名>"

    row = await MCQQServer.get_by_bot_id(default_bind.server_bot_id)
    if row is None:
        return None, f"本群默认服务器不存在：{default_bind.server_bot_id}，请重新绑定"
    return _to_resolved(row), None
