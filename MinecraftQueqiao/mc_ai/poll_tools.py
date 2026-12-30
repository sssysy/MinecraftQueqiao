"""定时公告管理 AI 工具（依赖 MCAdapter）。"""

from pydantic_ai import RunContext

from gsuid_core.models import Event
from gsuid_core.ai_core.models import ToolContext
from gsuid_core.ai_core.register import ai_tools

from ..mc_poll.service import (
    delete_poll_item,
    format_poll_list,
    set_poll_enabled,
    upsert_poll_by_rule,
)
from ..utils.adapter_bridge import is_adapter_available


def _adapter_visible(ctx: RunContext[ToolContext]) -> bool:
    _ = ctx
    return is_adapter_available()


def _check_admin_pm(ev: Event | None) -> tuple[bool, str]:
    if ev is None or ev.user_pm > 2:
        return False, "无操作权限（需要群管理员或更高权限）"
    return True, ""


@ai_tools(
    category="default",
    capability_domain="MC定时公告",
    covers=["新增或更新 Minecraft 服务器定时广播公告（支持间隔秒数、5位Cron与Unix时间戳，需安装 MCAdapter）"],
    aliases=["MC·添加定时公告", "MC·更新定时公告", "MC·设置服内定时广播"],
    visible_when=_adapter_visible,
    check_func=_check_admin_pm,
    code_callable=False,
)
async def upsert_scheduled_poll_tool(
    ev: Event,
    name: str,
    schedule_rule: str,
    message: str,
    server_ref: str | None = None,
) -> str:
    """新增或更新 Minecraft 服务器定时公告（需安装 MCAdapter 与群管理员权限）。

    Args:
        ev: 触发事件上下文，用于解析当前群聊绑定的默认服务器。
        name: 公告名称，同一服务器内唯一，重复名称会覆盖更新。
        schedule_rule: 调度规则，支持三种格式：
            1. 间隔秒数（10 到 2592000 的整数字符串，如 "3600" 表示每小时）；
            2. 标准 5 位 Cron 表达式（Asia/Shanghai 时区，0/7=周日，如 "0 20 * * *"）；
            3. Unix 时间戳（10 位秒级或 13 位毫秒级，一次性推送）。
        message: 要向服务器广播的公告正文。
        server_ref: 可选服务器 bot_id；不填时使用当前群绑定的默认服务器。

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


@ai_tools(
    category="default",
    capability_domain="MC定时公告",
    covers=["删除 Minecraft 服务器中已配置的指定定时公告（需安装 MCAdapter）"],
    aliases=["MC·删除定时公告", "MC·移除服内定时广播"],
    visible_when=_adapter_visible,
    check_func=_check_admin_pm,
    code_callable=False,
)
async def delete_scheduled_poll_tool(
    ev: Event,
    name: str,
    server_ref: str | None = None,
) -> str:
    """删除 Minecraft 服务器定时公告（需安装 MCAdapter 与群管理员权限）。

    Args:
        ev: 触发事件上下文，用于解析当前群聊绑定的默认服务器。
        name: 要删除的公告名称。
        server_ref: 可选服务器 bot_id；不填时使用当前群绑定的默认服务器。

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


@ai_tools(
    category="default",
    capability_domain="MC定时公告",
    covers=["开启或关闭指定的 Minecraft 服务器定时公告（需安装 MCAdapter）"],
    aliases=["MC·开关定时公告", "MC·启用定时公告", "MC·停用定时公告"],
    visible_when=_adapter_visible,
    check_func=_check_admin_pm,
    code_callable=False,
)
async def toggle_scheduled_poll_tool(
    ev: Event,
    name: str,
    enabled: bool,
    server_ref: str | None = None,
) -> str:
    """开启或关闭指定的 Minecraft 服务器定时公告（需安装 MCAdapter 与群管理员权限）。

    Args:
        ev: 触发事件上下文，用于解析当前群聊绑定的默认服务器。
        name: 目标公告名称。
        enabled: True 为开启，False 为关闭。
        server_ref: 可选服务器 bot_id；不填时使用当前群绑定的默认服务器。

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


@ai_tools(
    category="default",
    capability_domain="MC定时公告",
    covers=["查询 Minecraft 服务器已配置的全部定时公告、开关状态与调度规则（需安装 MCAdapter）"],
    aliases=["MC·定时公告列表", "MC·查询定时公告", "MC·查看服内定时广播"],
    visible_when=_adapter_visible,
    check_func=_check_admin_pm,
    code_callable=True,
)
async def list_scheduled_polls_tool(
    ev: Event,
    server_ref: str | None = None,
) -> str:
    """查询 Minecraft 服务器当前已配置的全部定时公告列表（需安装 MCAdapter 与群管理员权限）。

    Args:
        ev: 触发事件上下文，用于解析当前群聊绑定的默认服务器。
        server_ref: 可选服务器 bot_id；不填时使用当前群绑定的默认服务器。

    Returns:
        公告列表文本（含开关状态、调度规则与内容）或错误原因。
    """
    msg, err = await format_poll_list(
        ev.group_id or "",
        ev.bot_id,
        server_ref=server_ref,
    )
    return err if err is not None else (msg or "暂无定时公告")
