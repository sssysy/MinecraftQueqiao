"""定时公告管理 AI 工具函数（待挂载 @ai_tools）。"""

from gsuid_core.models import Event

from ..mc_poll.service import (
    delete_poll_item,
    format_poll_list,
    set_poll_enabled,
    upsert_poll_by_rule,
)


async def upsert_scheduled_poll_tool(
    ev: Event,
    name: str,
    schedule_rule: str,
    message: str,
    server_ref: str | None = None,
) -> str:
    """新增或更新 Minecraft 服务器定时公告。

    Args:
        ev: 触发事件上下文，用于解析当前群聊绑定的默认服务器。
        name: 公告名称，同一服务器内唯一，重复名称会覆盖更新。
        schedule_rule: 调度规则，支持三种格式：
            1. 间隔秒数（10 到 2592000 的整数字符串，如 "3600" 表示每小时）；
            2. 标准 5 位 Cron 表达式（Asia/Shanghai 时区，如 "0 20 * * *" 表示每晚 20:00）；
            3. Unix 时间戳（10 位秒级或 13 位毫秒级，一次性推送）。
        message: 要向服务器广播的公告正文。
        server_ref: 可选服务器标识或名称；不填时使用当前群绑定的服务器。

    Returns:
        操作结果说明文本或错误原因。
    """
    msg, err = await upsert_poll_by_rule(
        ev.group_id or "",
        ev.bot_id,
        name,
        schedule_rule,
        message,
        server_ref=server_ref,
    )
    return err if err is not None else (msg or "操作完成")


async def delete_scheduled_poll_tool(
    ev: Event,
    name: str,
    server_ref: str | None = None,
) -> str:
    """删除 Minecraft 服务器定时公告。

    Args:
        ev: 触发事件上下文，用于解析当前群聊绑定的默认服务器。
        name: 要删除的公告名称。
        server_ref: 可选服务器标识或名称；不填时使用当前群绑定的服务器。

    Returns:
        操作结果说明文本或错误原因。
    """
    msg, err = await delete_poll_item(
        ev.group_id or "",
        ev.bot_id,
        name,
        server_ref=server_ref,
    )
    return err if err is not None else (msg or "操作完成")


async def toggle_scheduled_poll_tool(
    ev: Event,
    name: str,
    enabled: bool,
    server_ref: str | None = None,
) -> str:
    """开启或关闭指定的 Minecraft 服务器定时公告。

    Args:
        ev: 触发事件上下文，用于解析当前群聊绑定的默认服务器。
        name: 目标公告名称。
        enabled: True 为开启，False 为关闭。
        server_ref: 可选服务器标识或名称；不填时使用当前群绑定的服务器。

    Returns:
        操作结果说明文本或错误原因。
    """
    msg, err = await set_poll_enabled(
        ev.group_id or "",
        ev.bot_id,
        name,
        enabled,
        server_ref=server_ref,
    )
    return err if err is not None else (msg or "操作完成")


async def list_scheduled_polls_tool(
    ev: Event,
    server_ref: str | None = None,
) -> str:
    """查询 Minecraft 服务器当前已配置的全部定时公告列表。

    Args:
        ev: 触发事件上下文，用于解析当前群聊绑定的默认服务器。
        server_ref: 可选服务器标识或名称；不填时使用当前群绑定的服务器。

    Returns:
        公告列表文本（含开关状态、调度规则与内容）或错误原因。
    """
    msg, err = await format_poll_list(
        ev.group_id or "",
        ev.bot_id,
        server_ref=server_ref,
    )
    return err if err is not None else (msg or "暂无定时公告")
