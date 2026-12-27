# `MCAdapter` 集成与软调用契约（方案 B：`meta` 插件）

## 1. `pyproject.toml` 依赖声明

```toml
[tool.gsuid]
recommend_plugins = [
    { id = "MCAdapter", reason = "提供鹊桥 V2 正/反向 WebSocket 连接、群服互联、RCON、公告、私聊及游戏内传送能力" },
]
```

`MCAdapter` 声明了 `[tool.gsuid] kind = "meta"`、`provides = "MCAdapter"`，因此 GsCore 会保证它在所有常规插件之前加载，并自动把 `MCAdapter.api` 挂载到 `sys.modules`。

## 2. 软依赖调用方式（零 `try/except`、零 `Protocol` 桥接）

禁止在模块顶层直接 `from MCAdapter.api import ...`（否则未装 `MCAdapter` 时整包加载失败）。按 `gscore-plugin-development §1.6.2` 规范，在需要调用的互联函数/模块内先判空再导入：

```python
from gsuid_core.meta_plugins import import_api

if import_api("MCAdapter") is None:
    return  # 未安装 MCAdapter，给出简短提示并优雅降级
from MCAdapter.api import QueqiaoApiError, api
```

- `import_api("MCAdapter")` 仅查询内存登记表，不触发磁盘导入，也无需 `try/except ModuleNotFoundError`。
- `MCAdapter` 调用失败抛出 `QueqiaoApiError` 时，在业务入口捕获并转换为简短用户提示，不暴露堆栈或内部路径。
- `MCAdapter` 自身命令前缀为 `force_prefix=["mcqq"]`，与本插件 `force_prefix=["mc"]` 相互独立。

### 2.1 `MCAdapter.api` 可用方法速查

| 方法 | 返回 / 说明 |
| --- | --- |
| `is_connected(bot_id)` | `bool`，查询指定 `bot_id` 是否在线 |
| `list_servers()` | `list[ServerStatus]`，列出全部已配置服务器状态 |
| `await call(bot_id, action, data=None, *, timeout=None)` | `QueqiaoResponse`，通用 V2 动作调用 |
| `await broadcast(bot_id, message, *, timeout=None)` | `QueqiaoResponse`，全服广播 |
| `await send_title(bot_id, title=None, subtitle=None, *, fade_in=20, stay=70, fade_out=20, timeout=None)` | `QueqiaoResponse`，标题/副标题（ticks 范围 `0..72000`） |
| `await send_actionbar(bot_id, message, *, timeout=None)` | `QueqiaoResponse`，动作栏消息 |
| `await send_private_msg(bot_id, message, *, uuid=None, nickname=None, timeout=None)` | `QueqiaoResponse`，私聊（`uuid` / `nickname` 至少传一个） |
| `await send_rcon_command(bot_id, command, *, timeout=None)` | `str`，执行 RCON 并解析输出（上限 `1446` UTF-8 字节） |
| `await get_status(bot_id, *, timeout=None)` | `QueqiaoResponse`，获取服务器状态 |
| `await get_player(bot_id, *, uuid=None, nickname=None, timeout=None)` | `QueqiaoResponse`，获取指定玩家信息 |
| `await get_player_list(bot_id, *, timeout=None)` | `QueqiaoResponse`，获取在线玩家列表 |

## 3. 事件监听（标准消息 + `on_meta`）

- **玩家聊天（`player_chat`）**：`MCAdapter` 固定上报 `user_type="group"`、`group_id=bot_id`、`user_id=玩家昵称`、`user_pm=6`、`bot_self_id=server_name`。经 GsCore 标准 `@sv.on_message` 接收（按 `ev.bot_id` 判定是否来自已绑定的 MC 服务器），依次执行：假人过滤 → 游戏内指令分发（按 `ingame_prefix`）→ 订阅与黑白名单过滤 → 群聊转发。
- **非聊天事件**：`MCAdapter` 封装为 `Message(f"meta-mc_{sub_type}", dict(event))`，统一通过 `@sv.on_meta(...)` 订阅：
  - `mc_player_join`
  - `mc_player_quit`
  - `mc_player_death`（`TranslateModel` 结构）
  - `mc_player_achievement`（使用 V2 `achievement.translation` 字段）
  - `mc_player_command`
- **禁止**订阅 `user_join_group` / `user_exit_group` 来接收 MC 玩家进退服事件，防止与 QQ 群事件混用。
- **QQ → MC 转发**：同样基于 `ev.bot_id` 区分来源群聊，发往绑定目标服务器时先 `import_api("MCAdapter")` 判空再调 `api.broadcast`（或标准 `target_send`）。

## 4. `mcqq_status` 上报

- 「连接服务器」统计改为在 `import_api("MCAdapter") is not None` 时查询 `api.list_servers()` 中 `connected == True` 的数量；未安装 `MCAdapter` 时返回 `0`（不报错、不阻断插件启动）。
