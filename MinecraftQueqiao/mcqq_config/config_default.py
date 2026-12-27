"""业务配置默认项定义。"""

from gsuid_core.utils.plugins_config.models import (
    GSC,
    GsIntConfig,
    GsStrConfig,
    GsBoolConfig,
    GsListStrConfig,
)

CONFIG_DEFAULT: dict[str, GSC] = {
    "show_server_name": GsBoolConfig(
        "群聊显示服务器外显名",
        "把 MC 服务器消息转发到群聊时，是否在消息前显示服务器名",
        True,
    ),
    "subscribe_events": GsListStrConfig(
        "订阅事件",
        "需要订阅的玩家事件，可多选",
        [
            "玩家聊天",
            "玩家加入",
            "玩家退出",
        ],
        options=[
            "玩家聊天",
            "玩家加入",
            "玩家退出",
            "玩家死亡",
            "玩家命令",
            "玩家成就",
        ],
    ),
    "qq_to_mc_enabled": GsBoolConfig(
        "群聊消息转发",
        "群聊消息转发到 MC 开关",
        False,
    ),
    "qq_to_mc_whitelist": GsListStrConfig(
        "群聊 -> MC 消息白名单",
        "触发转发到 MC 服务器需要的前缀或正则表达式列表",
        ["mcqq"],
    ),
    "qq_to_mc_blacklist": GsListStrConfig(
        "群聊 -> MC 消息黑名单",
        "屏蔽转发到 MC 服务器的前缀或正则表达式列表，白名单为空时生效",
        ["mc", "ww"],
    ),
    "mc_to_qq_whitelist": GsListStrConfig(
        "MC -> 群聊 消息白名单",
        "触发转发到群聊需要的前缀或正则表达式列表",
        [],
    ),
    "mc_to_qq_blacklist": GsListStrConfig(
        "MC -> 群聊 消息黑名单",
        "屏蔽转发到群聊的前缀或正则表达式列表，白名单为空时生效",
        [],
    ),
    "fake_player_filter": GsListStrConfig(
        "假人过滤列表",
        "过滤假人/Bot 的玩家名或正则表达式列表",
        [],
    ),
    "command_blacklist": GsListStrConfig(
        "转发指令过滤黑名单",
        "屏蔽转发到 MC 服务器执行的指令列表",
        ["stop"],
    ),
    "tp_enabled": GsBoolConfig(
        "是否开启传送指令",
        "是否启用传送点、TPA 及传送相关指令",
        True,
    ),
    "tpa_timeout": GsIntConfig(
        "TPA 申请超时时间(秒)",
        "游戏内 mctpa 传送申请的有效期，超时后同意/拒绝无效",
        60,
    ),
    "ingame_prefix": GsStrConfig(
        "游戏内指令前缀",
        "游戏内触发传送等指令的前缀，与群聊 mc 前缀相互独立",
        "mc",
    ),
    "at_query_account_enabled": GsBoolConfig(
        "允许AT他人查询游戏账户信息",
        "开启后 mc头像/mc皮肤/mc我的披风 可用 @用户 查询他人；关闭时仅查询自己",
        False,
    ),
    "avatar_style": GsListStrConfig(
        "头像图片风格",
        "发送的图片风格，多选则从已选中随机抽取",
        ["正面大脸"],
        options=["正面大脸"],
    ),
    "html_render_enabled": GsBoolConfig(
        "使用 HTML 渲染图片",
        "关闭后将使用 PIL 渲染图片。PIL 渲染性能极佳，但不能保证渲染效果",
        True,
    ),
    "mojang_api_base": GsStrConfig(
        "正版名查询API地址",
        "Mojang 用户名转 UUID 接口的 base URL",
        "https://api.mojang.com",
    ),
    "mojang_session_base": GsStrConfig(
        "正版档案API地址",
        "Mojang UUID 转皮肤档案接口的 base URL",
        "https://sessionserver.mojang.com",
    ),
    "mojang_texture_base": GsStrConfig(
        "皮肤纹理CDN地址",
        "Mojang 皮肤纹理 CDN 的 base URL",
        "https://textures.minecraft.net",
    ),
    "ms_client_id": GsStrConfig(
        "Azure 客户端(应用程序) ID",
        "用于微软设备代码登录验证，普通用户保持默认即可",
        "2591d784-2759-4ace-8858-24620f9e460b",
    ),
    "ms_login_timeout": GsIntConfig(
        "微软登录超时时间(秒)",
        "设备代码登录的最长等待时间",
        900,
    ),
}
