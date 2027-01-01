"""MinecraftQueqiao 静态知识与披风别名注册。"""

from gsuid_core.server import on_core_start
from gsuid_core.ai_core.models import KnowledgePoint
from gsuid_core.ai_core.register import ai_alias, ai_entity

from ..mc_capes.map import CAPE_NAME_MAP


def _register_cape_aliases() -> None:
    seen: set[tuple[str, str]] = set()
    for alias, display_name in CAPE_NAME_MAP.items():
        clean_alias = alias.strip()
        clean_display = display_name.strip()
        if not clean_alias or not clean_display or clean_alias == clean_display:
            continue
        pair = (clean_display, clean_alias)
        if pair in seen:
            continue
        seen.add(pair)
        ai_alias(clean_display, [clean_alias], scope="MinecraftQueqiao", plugin="MinecraftQueqiao")


_register_cape_aliases()


@on_core_start
async def _register_mcqq_knowledge() -> None:
    ai_entity(
        KnowledgePoint(
            id="mcqq_usage_guide",
            plugin="MinecraftQueqiao",
            title="MinecraftQueqiao 插件使用指南",
            content=(
                "# MinecraftQueqiao 使用指南\n\n"
                "## 命令前缀\n"
                "- 真实命令前缀为 `mc`（不可省略），例如 `mc帮助`、`mc绑定 Notch`。\n\n"
                "## 独立功能（无需安装 MCAdapter）\n"
                "- 角色绑定：`mc绑定`、`mc解绑`、`mc查看`。\n"
                "- 微软账号登录：`mc登录`、`mc登出`。\n"
                "- 外观查询与管理：`mc头像`、`mc皮肤`、`mc换肤`、`mc重置皮肤`、`mcuuid`（`mc正版uuid`）。\n"
                "- 披风管理：`mc我的披风`（`mc披风列表`/`mc披风`）、`mc切换披风`。\n"
                "- 帮助菜单：`mc帮助`。\n\n"
                "## 群服互联功能（需安装并配置 MCAdapter）\n"
                "- 服务器与连接：`mc服务器列表`、`mc群服列表`、`mc连接`、`mc断开`、`mc切换主服务器`。\n"
                "- 状态与互动：`mc服务器状态`（`mc服状态`）、`mc在线玩家`、`mc玩家信息`、`mc发广播`、`mc发动作栏`、`mc发标题`、`mc发私聊`。\n"
                "- 定时公告：`mc添加公告`、`mc删除公告`、`mc开启公告`、`mc关闭公告`、`mc公告列表`。\n"
                "- 传送与 TPA：`mc添加传送点`、`mc删除传送点`、`mc传送点列表`、`mc传送`、`mctpa`、`mctpaccept`、`mctpdeny`。\n"
                "- 远程命令：`mcrcon` 以及 RCON 管理员名单管理命令。\n\n"
                "## 含空格参数语法\n"
                "- 参数包含空格时请使用成对引号包裹（支持英文 `\"\"`/`''` 与中文弯引号 `“”`/`‘’`）。\n"
                "- 不再使用 `\\+` 作为空格转义。\n\n"
                "## 角色绑定与微软登录规则\n"
                "- `mc绑定 <游戏名>` 仅建立用户与玩家名的关联，用于默认查头像/皮肤、私有传送点和 TPA 归属。\n"
                "- `mc登录` 通过微软 OAuth 设备码授权取得正版登录态；换肤、重置皮肤、查披风、切换披风依赖登录态。\n"
                "- 更换绑定的玩家名会清除原有微软登录态，如需继续使用登录态功能请重新执行 `mc登录`。\n\n"
                "## 定时公告调度规则\n"
                "- 间隔秒数：10 到 2592000 之间的整数（最长 30 天）；文本指令 `mc添加公告` 仅支持此格式。\n"
                "- 5 位 Cron 表达式（仅 AI 工具 `upsert_scheduled_poll_tool` 支持）：使用 `Asia/Shanghai` 时区，星期字段遵循标准 crontab（0 和 7 均表示周日）。\n"
                "- Unix 时间戳（仅 AI 工具 `upsert_scheduled_poll_tool` 支持）：支持 10 位秒级或 13 位毫秒级，仅执行一次，过期后自动关闭。\n"
            ),
            tags=["MinecraftQueqiao", "Minecraft", "mc", "命令指南", "群服互联", "定时公告"],
        )
    )
