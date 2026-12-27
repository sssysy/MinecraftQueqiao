# 数据库、配置与功能归属

## 1. 功能分组

| 分组 | 功能模块 | 是否依赖 `MCAdapter` |
| --- | --- | --- |
| **独立功能** | `mc_login`（微软设备代码登录、登出、角色绑定/解绑/查看绑定）、`mc_capes`（披风查询与渲染）、正版头像/皮肤、`mcmod_search`（MC 百科搜索）、`status`（`mcstatus` 直连查服） | **否**（未装适配器时完整可用） |
| **互联功能** | 群服绑定与消息双向转发、广播/公告/动作栏、RCON 与管理员白名单、私聊、定时公告（`mc_poll`）、传送点/TPA（`waypoint` / `tpa`）、连接状态统计 | **是**（经 `meta_plugins.import_api("MCAdapter")` 判空调用；未装时优雅降级） |

## 2. 数据库边界（`utils/database/`）

- 全部业务表保留在本插件中，对齐 `NTEUID` / `XutheringWavesUID` 统一收口至 `utils/database/models.py`；纯 SELECT 使用 `@with_read_session`，写入 / 读后写使用 `@with_session`；Schema 增量列通过 `on_core_start_before` `exec_list` 迁移。
- **业务表职责**：
  - `MCQQUserBind`：QQ ↔ 游戏账号 + 正版 UUID + 微软 OAuth Token（独立核心表，兼容旧版表结构，`mc_login` 等共用）。
  - `MCQQServer`：仅存业务侧元数据（外显名、`mcstatus` 直连 IP/端口、关联 `bot_id`）；**WS 建连、`access_token`、`mode` 归 `MCAdapter` JSON 配置管理**，不跨插件同步或复制。
  - `MCQQBind`、`MCQQRconWhitelist`、`MCQQPoll`、`MCQQWaypoint`：群服绑定、RCON 白名单、定时公告、传送点业务表。

## 3. 配置归属（`mc_config/`）

- 统一使用 `StringConfig` 持久化至 `data/MinecraftQueqiao/config.json`，结构拆分为 `mc_config/config_default.py`、`mc_config/mc_config.py`、`mc_config/__init__.py`；运行期路径集中由 `utils/resource/resource_path.py` 定义。
- 保留业务配置：订阅事件、群聊↔MC 转发开关与黑白名单、假人过滤、指令黑名单、传送与 TPA 超时、`ingame_prefix`、`at_query_account_enabled`、渲染开关、Mojang API/CDN 地址、Azure `ms_client_id` 与登录超时。
- **移除/不再维护**：`trusted_ips`（`MCAdapter` 空 Token 直接放行）、`rcon_timeout`（连接层默认超时 `default_timeout` 归 `MCAdapter/config.py` 管理，业务调 `send_rcon_command` 时可按需传单次 `timeout`）。
- 敏感字段（如微软 Token）严禁写入源码或日志，也不得在命令回复中回显原值。
