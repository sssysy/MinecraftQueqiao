# MinecraftQueqiao

<p align="center">
  <a href="https://github.com/Genshin-bots/gsuid_core"><img src="ICON.png" height="256" alt="MinecraftQueqiao"></a>
</p>
<h1 align="center">MinecraftQueqiao</h1>
<h4 align="center">基于 gsuid_core 和鹊桥的 Minecraft 群服互联插件</h4>
<p align="center">
  <a href="https://www.python.org/" target="_blank"><img src="https://img.shields.io/badge/Python-3.12+-blue" alt="Python 3.12+"></a>
  <a href="https://github.com/Genshin-bots/gsuid_core" target="_blank"><img src="https://img.shields.io/badge/gsuid_core-0.10.7+-orange" alt="gsuid_core 0.10.7+"></a>
    <a href="https://queqiao-docs.pages.dev/" target="_blank"><img src="https://img.shields.io/badge/鹊桥Queqiao-0.4.1+-yellow" alt="鹊桥Queqiao 0.4.1+"></a>
</p>
<div align="center">
  <a href="https://docs.sayu-bot.com/" target="_blank">安装文档 (gscore)</a> &nbsp; · &nbsp;
  <a href="https://queqiao-docs.pages.dev/deploy/" target="_blank">安装文档 (QueQiao)</a> &nbsp; · &nbsp;
  <a href="https://github.com/Genshin-bots/gsuid_core" target="_blank">gsuid_core</a>
</div>

<p align="center">
  <img src="https://count.getloli.com/get/@MinecraftQueqiao?theme=minecraft&padding=6" />
</p>

## 丨安装提醒

> **注意：该插件为 [早柚核心(gsuid_core)](https://github.com/Genshin-bots/gsuid_core) 的扩展，具体安装方式可参考上方安装文档**
>
> **如果已经是最新版本的 `gsuid_core`，可以直接对 bot 发送 `core安装插件MinecraftQueqiao`，然后重启 Core 以应用安装**
>
> 🎉 基础功能已开发完毕，如有 BUG 欢迎 PR 🎉

> [!CAUTION]
> 插件 `群服互联功能` 不能开箱即用，请确保按照下方教程正确配置鹊桥模组
> 若不使用 `群服互联功能` 可忽略。

## 丨绑定 / 使用教程

#### 1. 安装鹊桥服务端
<details>
<summary>点击展开</summary>

前往 [Modrinth](https://modrinth.com/plugin/queqiao) 或 [CurseForge](https://www.curseforge.com/minecraft/mc-mods/queqiao) 下载并安装服务端对应的 `插件/Mod`。
- 插件端配置文件位于 `./plugins/QueQiao/config.yml`。
- 模组端配置文件位于 `./config/QueQiao/config.yml`。

</details>

#### 2. 配置鹊桥 `config.yml`（反向 WebSocket 连接）
<details>
<summary>点击展开</summary>

```yaml
server_name: "MyServer"        # 服务器名称（需与 Gscore 中配置的 ServerName 一致）
access_token: "your_token"

websocket_server:
  enable: false                # 关闭

websocket_client:
  enable: true                 # 开启
  reconnect_interval: 5
  reconnect_max_times: 0
  url_list:
    - "ws://127.0.0.1:8765/minecraft/ws/MyServer"
    # MyServer可选填
    # 127.0.0.1:8765 应为 GsCore 可达地址
```

</details>

#### 3. 启动 Minecraft 服务器

#### 4. 在 Gscore 中安装本插件
- **方法一（推荐）**：直接对 bot 发送 `core安装插件MinecraftQueqiao`
- **方法二**：手动安装：在插件目录下执行命令：

  ```
  git clone https://github.com/sssysy/MinecraftQueqiao.git
  ```

#### 5. 添加服务器
<details>
<summary>点击展开</summary>

##### （1）通过指令绑定服务器（推荐）
- 输入指令 `mc添加服务器` ，之后根据提示进行操作即可。
##### （2）通过网页控制台添加服务器
1. 访问 Gscore `网页控制台 -> 数据库管理 -> MinecraftQueqiao -> 绑定服务器 -> 新增`
2. 填入服务器相关信息：

| 配置项 | 说明 |
| :--- | :--- |
| **是否启用** | 是否启用该服务器连接 |
| **ServerName** | 鹊桥配置中的 `server_name` |
| **服务器外显名** | 聊天转发与状态查询时展示的服务器名 (可空) |
| **服务器地址** | Minecraft 服务器直连地址 |
| **access_token** | 鹊桥 access_token |
| **启用 ChatImage** | 若安装了 [ChatImage](https://www.mcmod.cn/class/9111.html) MOD 可开启聊天框图片预览 |

</details>

#### 6. 刷新服务器端鹊桥插件
- 在服务器控制台输入`queqiao reload`以重载服务端鹊桥

#### 7. 插件配置说明
<details>
<summary>点击展开</summary>

访问 Gscore `网页控制台 -> 插件配置 -> MinecraftQueqiao`：
| 配置项 | 说明 |
| :--- | :--- |
| **群聊显示服务器外显名** | 如：`[外显名] <sssysy> 你好` |
| **订阅事件** | 对应事件需要鹊桥服务端开启事件上报插件才能接收到，单独开启插件端订阅事件无效 |
| **RCON 超时时间(秒)** | 默认8秒 |
| **群聊消息转发** | 群聊消息转发到 MC 服务器的总开关 |
| **群聊 -> MC 消息白名单** | 触发转发到 MC 需要的前缀或正则表达式列表<br>• **普通前缀**：直接填写文本（如 `mcqq`），触发后**自动去除该前缀**<br>• **正则表达式**：以 `r:` 开头（如 `r:^#.*`），匹配后**保留原消息完整内容** |
| **群聊 -> MC 消息黑名单** | 屏蔽转发到 MC 的前缀或正则表达式列表<br>• **仅在白名单为空时生效**，命中任一规则的消息将不会被转发到 MC<br>• 支持普通前缀与以 `r:` 开头的正则表达式 |
| **MC -> 群聊 消息白名单** | 触发转发到群聊需要的前缀或正则表达式列表<br>• **普通前缀**：直接填写文本（如 `mcqq`），触发后**自动去除该前缀**<br>• **正则表达式**：以 `r:` 开头（如 `r:^#.*`），匹配后**保留原消息完整内容** |
| **MC -> 群聊 消息黑名单** | 屏蔽转发到群聊的前缀或正则表达式列表<br>• **仅在白名单为空时生效**，命中任一规则的消息将不会被转发到群聊<br>• 支持普通前缀与以 `r:` 开头的正则表达式 |
| **假人过滤列表** | 过滤假人/Bot的玩家名或正则表达式列表<br>• **普通名称**：直接填写游戏角色名（如 `bot_miner`）<br>• **正则表达式**：以 `r:` 开头（如 `r:^bot_.*` 或 `r:.*_fake$`） |
| **转发指令过滤黑名单** | 屏蔽通过 RCON 转发到 MC 服务器执行的指令列表<br>• **普通前缀**：直接填写指令名（如 `stop`、`op`）<br>• **正则表达式**：以 `r:` 开头（如 `r:^stop(\s.*)?$`）<br>• 命中黑名单时提示：`黑名单指令，跳过传递` |
| **是否开启传送指令** | 是否启用传送点及传送相关指令（默认开启） |

</details>

## 功能使用教程

<details>
<summary id="设置定时公告">设置定时公告</summary>

1. 访问 Gscore `网页控制台 -> 数据库管理 -> MinecraftQueqiao -> 定时公告 -> 新增`
2. 填入公告相关信息：
   - `是否启用`: 是否开启该定时公告
   - `ServerName`: 目标服务器名称（需与绑定的服务器 ServerName 一致；留空则全服广播）
   - `公告内容`: 推送到 Minecraft 聊天栏的公告文本（支持文本和Minecraft Raw JSON）
   - `推送时间/间隔(cron或时间戳)`:
     - **Cron 循环推送**：可通过网站换算
     - **Unix 时间戳定时推送**：可通过网站换算
     - **留空 / 0**：默认不推送
3. **刷新生效**：在网页后台添加或修改数据后，在群聊中发送 `mc刷新定时公告` 指令即可立即重新加载并注册定时任务。

</details>

---

## 丨指令列表

<details>
<summary>点击展开</summary>

### 绑定相关

| 指令 | 简介 |
| :--- | :--- |
| `绑定` | 绑定 MC 游戏 ID |
| `解绑` | 解除绑定 MC 游戏 ID |
| `我的绑定` | 查询绑定的MC游戏角色名 |

### 服务器管理

| 指令 | 简介 |
| :--- | :--- |
| `添加服务器` | 添加 MC 服务器 |
| `删除服务器` | 删除指定的 MC 服务器配置及关联群绑定 |
| `群服绑定` | 将当前群绑定到MC服务器 |
| `群服解绑` | 解除群与 MC 服务器的绑定 |
| `切换主服务器` | 设置当前群对应的主服务器 |
| `广播` | 向 MC 服务器发送大标题 |
| `公告` | 向 MC 服务器聊天栏发布文字 |
| `动作栏` | 向 MC 服务器发送物品栏上方文字 |
| `刷新定时公告` | 重新加载并注册定时公告任务 |
| `rcon 指令` | 执行控制台指令 |

### 玩家功能

| 指令 | 简介 |
| :--- | :--- |
| `服务器` | 查看服务器状态 |
| `私信` | 向指定绑定的玩家或游戏ID发送私聊 |
| `头像` | 查询玩家正版头像 |
| `皮肤` | 查询玩家正版皮肤 |
| `mod搜索` | 在 MC 百科搜索模组资料与链接 |

### 传送功能 (游戏内可使用)

| 指令 | 简介 |
| :--- | :--- |
| `tp <路径点名称>` | 传送到指定路径点 |
| `增加tp <路径点名称> [x] [y] [z]` | 增加个人路径点（坐标可空） |
| `增加全局tp <路径点名称> [x] [y] [z]` | 增加全局路径点（管理员指令） |
| `删除tp <路径点名称>` | 删除个人路径点 |
| `删除全局tp <路径点名称>` | 删除全局路径点（管理员指令） |
| `tp列表` | 查看当前服务器可用传送点 |
| `tpa <玩家名>` | 游戏内发起玩家传送请求 |
| `tpa 同意/拒绝 [申请人]` | 游戏内同意/拒绝玩家传送请求 |

### 其他功能

| 指令 | 简介 |
| :--- | :--- |
| `增加rcon管理员` | 添加服务器 RCON 白名单管理员 |
| `删除rcon管理员` | 移除服务器 RCON 白名单管理员 |
| `查看rcon管理员` | 查看服务器 RCON 白名单管理员列表 |
| `连接状态` | 查看所有MC服务器的反向WS连接状态 |

</details>

---

## 常见问题

#### 1. 死亡 / 部分玩家事件是英文显示
> 请在鹊桥服务端配置文件 `config.yml` 中开启 `enable_translation` 并按照官方教程放入翻译文件。

#### 2. 群聊消息转发到游戏中有 `[鹊桥]` 等前缀
> 请在鹊桥服务端配置文件 `config.yml` 中修改 `message_prefix` 配置。

#### 3. 插件是否适配正向 Websocket 连接？
> 反向 ws 连接适配大部分场景，暂时没有适配正向 Websocket 的计划

## 丨其他

- 本项目仅供学习使用，请勿用于商业用途
- [GPL-3.0 License](LICENSE)
- [QueQiao Wiki](https://queqiao-docs.pages.dev/)

## 致谢

- [Wuyi 无疑](https://github.com/KimigaiiWuyi)
- [gsuid_core](https://github.com/Genshin-bots/gsuid_core)
- [鹊桥 QueQiao](https://www.mcmod.cn/class/18274.html)
