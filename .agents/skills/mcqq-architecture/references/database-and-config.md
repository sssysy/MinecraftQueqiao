# 数据库、配置与功能归属

## 1. 功能分组

| 分组 | 功能模块 | 是否依赖 `MCAdapter` |
| --- | --- | --- |
| **独立功能** | `mc_login`（微软设备代码登录、登出、角色绑定/解绑/查看绑定）、`mc_capes`（披风查询与渲染）、正版头像/皮肤、`mcmod_search`（MC 百科搜索）、`status`（`mcstatus` 直连查服） | **否**（未装适配器时完整可用） |
| **互联功能** | 群服绑定与消息双向转发、广播/公告/动作栏、RCON 与管理员白名单、私聊、定时公告（`mc_poll`）、传送点/TPA（`waypoint` / `tpa`）、连接状态统计 | **是**（经 `meta_plugins.import_api("MCAdapter")` 判空调用；未装时优雅降级） |

## 2. 数据库边界（`utils/database/`）

- 全部业务表保留在本插件中，按职责拆分独立模块，遵循 GsCore ORM 规范（`BaseModel` / `BaseIDModel`、`__table_args__ = {"extend_existing": True}`、纯 SELECT 使用 `@with_read_session`、写入 / 读后写使用 `@with_session`、无手动 `session.commit()`、`@site.register_admin` 注册管理页）：
  - `user_bind.py`：`MCQQUserBind`（继承 `BaseModel`，保留旧表名 `mcqquserbind` 与 `exec_list` 增量加列 `player_uuid` 迁移）。
  - `group_bind.py`：`MCQQBind`（群服绑定表 `mcqqbind`）。
  - `poll.py`：`MCQQPoll`（定时公告表 `mcqqpoll`）。
  - `waypoint.py`：`MCQQWaypoint`（传送点表 `mcqqwaypoint`）。
- **不再维护 `MCQQServer`**：服务器正/反向 WS 连接、`server_name`、`access_token`、`mode` 统一在 `MCAdapter` 的 WebConsole 原生配置页管理；业务侧直接通过 `adapter_bridge.list_adapter_servers()` 读取 `bot_id` 与外显名。

## 3. 配置归属（`mc_config/`）

- 统一使用 `StringConfig` 持久化至 `data/MinecraftQueqiao/config.json`，`mc_config/config_default.py` 定义精简后的 13 个核心业务项，`mc_config/mc_config.py` 提供 `get_bool_config` / `get_int_config` / `get_str_config` / `get_str_list_config` 类型化读取函数。
- 保留业务配置：群聊→MC 转发开关、外显名显示开关、订阅事件、双向消息黑白名单、假人过滤、RCON 管理员名单（`rcon_admin_list`，支持 `{群号}:{用户id}` 与 `{用户id}`）与指令黑白名单、传送开关与 TPA 超时、`ingame_prefix`、`at_query_account_enabled`。
- **已移除/内联**：`html_render_enabled`（死配置）、`avatar_style`（单选项）、`mojang_*_base` 与 `ms_client_id` / `ms_login_timeout`（改为模块内默认常量），以及历史残留 `trusted_ips`、`rcon_timeout`。
- 敏感字段（如微软 Token）严禁写入源码或日志，也不得在命令回复中回显原值。
