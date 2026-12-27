---
name: mcqq-architecture
description: >
  当用户要求开发、维护、排查或重构 MinecraftQueqiao 插件的模块边界、MCAdapter 软导入桥接、
  on_meta("mc_*") 事件订阅、独立 MC 功能、群服互联业务、数据库或配置时触发。
  通用代码红线、工作流纪律和导入约束遵循根目录 AGENTS.md 与 gscore-plugin-development。
---

# MinecraftQueqiao 核心架构与适配器解耦契约

> 本 Skill 记录 MinecraftQueqiao 与 MCAdapter 分离后的目标架构与边界，按需查阅 `references/`，不要一次性全量加载。

## 快速导航

| 专题 | 文档 |
| --- | --- |
| `recommend_plugins` 声明、`meta_plugins.import_api` 软调用与 `on_meta("mc_*")` 监听 | [references/adapter-integration.md](references/adapter-integration.md) |
| 业务数据库归属、配置分层、独立与互联功能清单 | [references/database-and-config.md](references/database-and-config.md) |
| 指令、参数解析、触发器与双端协作约定 | [references/features-and-commands.md](references/features-and-commands.md) |

## 核心架构红线

- **嵌套加载约定**：外层目录放置 `__nest__.py`、内层 `MinecraftQueqiao/` 放置 `__full__.py`。注意 `gsuid_core` 在 `__nest__.py` 分支按外层目录名拼内层包路径，实际运行/部署时外层目录名须与内层包名一致（`MinecraftQueqiao`）。
- **与 `MCAdapter` 彻底解耦**：
  - 本插件**不**维护鹊桥 WebSocket 服务/客户端、**不**保存 `access_token` 或 `trusted_ips`、**不**直接读取 `MCAdapter` 配置文件。
  - `pyproject.toml` 在 `[tool.gsuid]` 下声明 `recommend_plugins` 指向 `MCAdapter`（**注意**拼写是 `recommend_plugins`，不是 `recommand_plugins`）。
  - 所有对 `MCAdapter` 专有接口（`is_connected` / `list_servers` / `broadcast` / `send_title` / `send_actionbar` / `send_private_msg` / `send_rcon_command` / `get_status` / `get_player` / `get_player_list` / `call`）的调用统一走 Core 原生机制（方案 B）：先 `gsuid_core.meta_plugins.import_api("MCAdapter")` 判空，再 `from MCAdapter.api import QueqiaoApiError, api`（禁止顶层硬导入、禁止 `try/except ImportError`）。未装 `MCAdapter` 时独立功能必须正常运行、互联命令给出简短提示并优雅降级。
- **独立功能零适配器依赖**：`mc_login`（登录/登出/绑定/解绑/查看绑定）、`mc_capes`、`mcmod_search`、`status`（`mcstatus` 直连查服）、渲染层与 `utils/database/` 不得引用 `MCAdapter`。
- **只认 `bot_id` 关联服务器**：业务侧对已接入的鹊桥服务器统一以用户自设的 `bot_id` 作为唯一路由标识；`server_name` 仅作外显或用户提示。
- **遵循 `gscore-plugin-development`**：入口、SV、触发器、配置、SQLModel（纯读用 `@with_read_session`，Schema 增量变更放 `on_core_start_before` `exec_list`）、渲染优先级（PIL → pytakumi → playwright）等均以该 Skill 为准。
- **AI 能力预留**：未获用户明确要求时禁止自行给触发器添加 `to_ai` / `ai_return`；后续若接入 AI，`try/except` 仅限观测性 `_ai_return_xxx()` 辅助函数。
