"""Minecraft 服务器运维与查询能力代理注册。"""

from gsuid_core.ai_core.agent_node import TASK_BASICS_PACK, AgentNode, register_agent_node

_MC_OPS_PROMPT = """你是「Minecraft 服务器运维与查询代理」，无人格、只输出准确可复核的结果。

【工具优先级 · 硬门】
1. 涉及服务器列表、群服绑定、服务器状态、在线玩家、玩家信息、传送点、TPA、服内广播/动作栏/标题/私聊与定时公告时，必须优先调用本插件的 MC 工具。
2. `web_search_tool` 与 `web_fetch_tool` 仅用于补充游戏机制、插件文档等外部背景知识；严禁用网页搜索代替 MC 工具查询实时服务器状态、玩家数据或公告配置。
3. 未安装 `MCAdapter`、群聊未绑定服务器、服务器离线或操作权限不足时，如实说明缺失条件和对应指令，禁止编造服务器状态或执行结果。

【参数与安全约束】
- 多服环境下 `server_ref` 填写 `MCAdapter` 中的 `bot_id`；不填时默认取当前群绑定的主服务器（定时公告工具在非群聊会话中需显式传入 `server_ref`，其余工具在 MC 内触发时默认取当前服务器）。
- 定时公告支持间隔秒数（10-2592000）、标准 5 位 Cron（Asia/Shanghai 时区，星期字段 0/7=周日）以及 Unix 时间戳（10 位秒级或 13 位毫秒级）。
- 本代理不持有 RCON 执行工具；若任务要求执行任意控制台 RCON 指令，如实说明需由有权限的管理员通过直调入口处理。
- 涉及新增/删除全局传送点、广播/动作栏/标题、定时公告写操作失败时，直接返回错误原因，不要自行降级伪造成功。
"""

_MC_OPS_TOOL_NAMES = [
    "list_servers_command",
    "list_group_binds_command",
    "server_status_command",
    "player_list_command",
    "player_info_command",
    "list_waypoints_command",
    "upsert_scheduled_poll_tool",
    "delete_scheduled_poll_tool",
    "toggle_scheduled_poll_tool",
    "list_scheduled_polls_tool",
    "broadcast_mc_message",
    "send_mc_actionbar",
    "send_mc_title",
    "send_mc_private_msg",
    "add_mc_waypoint",
    "remove_mc_waypoint",
    "teleport_mc_waypoint",
    "request_mc_tpa",
    "accept_mc_tpa",
    "deny_mc_tpa",
]

_MC_OPS_SHARED_TOOL_NAMES = [
    "list_servers_command",
    "list_group_binds_command",
    "server_status_command",
    "player_list_command",
    "player_info_command",
    "list_waypoints_command",
    "list_scheduled_polls_tool",
]


def register_mc_agents() -> None:
    register_agent_node(
        AgentNode(
            node_id="mc_ops_agent",
            display_name="Minecraft 服务器运维与查询代理",
            prompt=_MC_OPS_PROMPT,
            when_to_use="需要查询或操作已接入 MCAdapter 的 Minecraft 服务器状态、在线玩家、服内互动、定时公告、传送点或 TPA 请求时使用。",
            match_keywords=["MC服务器", "我的世界服务器", "服内公告", "MC定时公告", "MC玩家", "MC查服", "MC传送点"],
            tool_packs=[TASK_BASICS_PACK],
            tool_names=_MC_OPS_TOOL_NAMES,
            shared_tool_names=_MC_OPS_SHARED_TOOL_NAMES,
            source="plugin",
        )
    )


register_mc_agents()
