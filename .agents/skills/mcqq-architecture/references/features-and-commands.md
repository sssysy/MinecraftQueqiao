# 指令、参数解析与双端触发约定

## 1. 插件级前缀与触发器

- `Plugins(name="MinecraftQueqiao", force_prefix=["mc"], allow_empty_prefix=False)`。
- 业务触发器与底层实现分离：命令模块只注册触发器、校验参数/权限并调用对应 `service.py`；不要把业务逻辑堆进单一上帝文件。
- 优先使用 `on_command` / `on_fullmatch`；监听转发消息使用 `on_message(block=False)` 且不得无条件阻断普通聊天。
- 游戏内触发器与 QQ 端触发器**分开注册**，共用同一套业务 `service.py`，禁止用单一装饰器或声明表强行双端分发。

## 2. 统一参数约定

- 默认按空白切分（`str.strip()` 后 `str.split()`），参数内空格支持 `\+` 转义还原；超出规定 token 数直接返回简短参数错误。
- `rcon` 例外：指令允许空格；首 token 能解析为目标服务器时消费之，剩余 token 用空格拼回指令。
- 游戏内指令前缀读取配置 `ingame_prefix`（默认 `mc`），与群聊 `force_prefix` 相互独立，匹配最长指令名优先。
- 面向用户的错误与降级提示简短明确（例如未安装 `MCAdapter`、目标服务器未连接），不暴露堆栈、文件路径或敏感字段。

## 3. 渲染与资源

- 图片渲染遵循 `gscore-plugin-development` 优先级：**PIL → pytakumi → playwright 兜底**。
- 缓存与下载临时文件统一写入 `data/MinecraftQueqiao/`，调试预览只写 `docs/output/`。
- 涉及 `MCQQUserBind` 与皮肤/披风拉取时，HTTP 请求必须使用 `httpx.AsyncClient` 并校验目标 URL 协议与 host。
