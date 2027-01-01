"""业务配置默认项定义。"""

from gsuid_core.utils.plugins_config.models import (
    GSC,
    GsDivider,
    GsIntConfig,
    GsStrConfig,
    GsBoolConfig,
    GsListStrConfig,
)

CONFIG_DEFAULT: dict[str, GSC] = {
    "divider_relay_qq_to_mc": GsDivider(
        "群聊到 MC 转发",
        "群聊消息转发到 Minecraft 服务器的开关、格式与过滤规则",
        "群聊 → MC 转发",
    ),
    "qq_to_mc_enabled": GsBoolConfig(
        "群聊消息转发",
        "群聊消息转发到 MC 开关",
        False,
    ),
    "qq_to_mc_format": GsStrConfig(
        "消息转发格式 (群聊到MC)",
        "可用参数：{GROUP_NAME} 群名、{GROUP_ID} 群号、{USER_NAME} 用户名、{USER_ID} 用户ID、{MSG} 消息内容（不含 {MSG} 时默认追加到末尾）",
        "<{USER_NAME} ({GROUP_NAME})> {MSG}",
    ),
    "qq_to_mc_whitelist_mode": GsBoolConfig(
        "启用白名单 (群聊到MC)",
        "开启为白名单模式（仅转发匹配项并剥离匹配前缀，空名单不转发）；关闭为黑名单模式（屏蔽匹配项）",
        True,
    ),
    "qq_to_mc_filter_list": GsListStrConfig(
        "名单列表 (群聊到MC)",
        "前缀列表（r: 开头表示正则）；按上方开关作为白名单或黑名单使用",
        ["mcqq"],
    ),
    "divider_relay_mc_to_qq": GsDivider(
        "MC 到群聊转发",
        "Minecraft 事件与聊天转发到群聊的订阅、格式与过滤规则",
        "MC → 群聊 转发",
    ),
    "subscribe_events": GsListStrConfig(
        "订阅事件",
        "需要订阅并转发到群聊的玩家事件，可多选",
        ["玩家聊天", "玩家加入", "玩家退出"],
        options=[
            "玩家聊天",
            "玩家加入",
            "玩家退出",
            "玩家死亡",
            "玩家命令",
            "玩家成就",
        ],
    ),
    "mc_to_qq_format": GsStrConfig(
        "消息转发格式 (MC到群聊)",
        "可用参数：{SERVER_NAME} 服务器名、{SERVER_ID} 服务器ID、{PLAYER_NAME} 玩家名、{PLAYER_UUID} 玩家UUID、{MSG} 消息/事件内容",
        "[{SERVER_NAME}] <{PLAYER_NAME}> {MSG}",
    ),
    "mc_to_qq_whitelist_mode": GsBoolConfig(
        "启用白名单 (MC到群聊)",
        "开启为白名单模式（仅转发匹配项，空名单不转发）；关闭为黑名单模式（屏蔽匹配项）",
        False,
    ),
    "mc_to_qq_filter_list": GsListStrConfig(
        "名单列表 (MC到群聊)",
        "前缀列表（r: 开头表示正则）；按上方开关作为白名单或黑名单使用",
        [],
    ),
    "fake_player_filter": GsListStrConfig(
        "假人过滤列表",
        "过滤假人/Bot 的精确玩家名列表（r: 开头表示正则）",
        [],
    ),
    "divider_relay_mc_to_mc": GsDivider(
        "MC 到 MC 转发",
        "MC 服务器间直连互通的消息与事件转发开关及格式",
        "MC → MC 转发",
    ),
    "mc_to_mc_enabled": GsBoolConfig(
        "MC 互通转发",
        "开启后将已订阅事件与聊天转发到直连的其他 MC 服务器（沿用上方订阅事件与过滤规则）",
        False,
    ),
    "mc_to_mc_format": GsStrConfig(
        "消息转发格式 (MC到MC)",
        "可用参数：{SERVER_NAME} 服务器名、{SERVER_ID} 服务器ID、{PLAYER_NAME} 玩家名、{PLAYER_UUID} 玩家UUID、{MSG} 消息/事件内容",
        "[{SERVER_NAME}] <{PLAYER_NAME}> {MSG}",
    ),
    "divider_rcon": GsDivider(
        "RCON 设置",
        "通过 RCON 执行指令的管理员名单与黑白名单过滤规则",
        "RCON 设置",
    ),
    "rcon_admin_list": GsListStrConfig(
        "RCON 管理员名单",
        '支持填写 "{群号}:{用户id}"（单群聊生效）或 "{用户id}"（全局生效）',
        [],
    ),
    "rcon_whitelist_mode": GsBoolConfig(
        "启用白名单 (RCON)",
        "开启为白名单模式（仅允许匹配指令，空名单拒绝所有）；关闭为黑名单模式（屏蔽匹配指令）",
        False,
    ),
    "rcon_filter_list": GsListStrConfig(
        "名单列表 (RCON)",
        "指令前缀列表（r: 开头表示正则）；按上方开关作为白名单或黑名单使用",
        [
            "stop",
            "restart",
            "reload",
            "op",
            "deop",
            "ban",
            "ban-ip",
            "pardon",
            "pardon-ip",
            "whitelist",
            "save-off",
            "gamerule",
            "difficulty",
            "execute",
            "summon",
            "fill",
            "clone",
            "setblock",
            "kill",
            "kick",
            "give",
            "clear",
        ],
    ),
    "divider_tp": GsDivider(
        "传送设置",
        "传送点与 TPA 申请相关开关和超时配置",
        "传送设置",
    ),
    "tp_enabled": GsBoolConfig(
        "是否开启传送指令",
        "是否启用传送点、TPA 及传送相关指令",
        True,
    ),
    "tpa_timeout": GsIntConfig(
        "TPA 申请超时时间(秒)",
        "mctpa 传送申请的有效期",
        60,
    ),
    "divider_misc": GsDivider(
        "其他设置",
        "其他通用业务开关",
        "其他设置",
    ),
    "at_query_account_enabled": GsBoolConfig(
        "允许 @ 他人查询账户",
        "开启后 mc头像/mc皮肤/mc我的披风/mcuuid/mc正版uuid 支持 @用户 查询他人",
        False,
    ),
}
