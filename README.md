# MinecraftQueqiao

<p align="center">
  <a href="https://github.com/Genshin-bots/gsuid_core"><img src="ICON.png" height="256" alt="MinecraftQueqiao"></a>
</p>
<h1 align="center">MinecraftQueqiao</h1>
<h4 align="center">基于 gsuid_core 的多功能我的世界 Minecraft 插件</h4>
<p align="center">
  <a href="https://www.python.org/" target="_blank"><img src="https://img.shields.io/badge/Python-3.12+-blue" alt="Python 3.12+"></a>
  <a href="https://github.com/Genshin-bots/gsuid_core" target="_blank"><img src="https://img.shields.io/badge/gsuid_core-0.13.0+-orange" alt="gsuid_core 0.13.0+"></a>
</p>
<div align="center">
  <a href="https://docs.sayu-bot.com/" target="_blank">安装文档</a> &nbsp; · &nbsp;
  <a href="https://github.com/Genshin-bots/gsuid_core" target="_blank">gsuid_core</a>
</div>

## 丨安装提醒

> **注意：该插件为 [早柚核心(gsuid_core)](https://github.com/Genshin-bots/gsuid_core) 的扩展，具体安装方式可参考上方安装文档**
>
> 插件已上架官方商店，可以直接对 Bot 发送 `core安装插件MinecraftQueqiao` 安装插件
>
> 🎉 2.0版本属测试版本，稳定版本见 Release。如遇 BUG 可加群或通过 Issue 反馈 🎉

> [!IMPORTANT]
> 新版插件已将我的世界服务器解耦为独立的适配器插件
> 如需使用相关功能，请安装 [MCAdapter](https://github.com/sssysy/MCAdapter) 插件并在对应插件中配置服务器！
> 非群服互联功能不受影响

> [!CAUTION]
> 插件2.0版本不兼容1.x版本配置表，如升级插件请重新配置服务器！
> 服务器绑定教程详见 [MCAdapter](https://github.com/sssysy/MCAdapter) 

#### 1. 在 GsCore 中安装本插件
- **方法一（推荐）**：直接对 bot 发送 `core安装插件MinecraftQueqiao`
- **方法二**：手动安装，在插件目录下执行命令：

  ```bash
  git clone https://github.com/sssysy/MinecraftQueqiao.git
  ```

---

## 丨指令列表

<details>
<summary>点击展开</summary>

### 账号相关（绑定、登录与外观披风）

| 指令 | 简介 |
| :--- | :--- |
| `mc绑定 <游戏名>` / `mc绑定 <@用户\|QQ号> <游戏名>` | 绑定或修改 MC 游戏名 |
| `mc解绑 [@用户\|QQ号]` | 解除 MC 游戏名绑定（别名：`解除绑定`） |
| `mc登录` | 使用设备码登录微软账号 |
| `mc登出` | 退出微软账号登录（别名：`退出登录`） |
| `mc查看 [@用户\|QQ号]` | 查询绑定的 MC 游戏名与微软登录状态（别名：`查看绑定`、`查询绑定`） |
| `mc头像 [正版玩家名\|@用户]` | 查询正版玩家头像，留空查询本人已绑定游戏名 |
| `mc皮肤 [正版玩家名\|@用户]` | 查询正版玩家皮肤贴图，留空查询本人已绑定游戏名 |
| `mc换肤 [classic\|slim] [皮肤图片URL\|附带图片或PNG文件]` | 更换已登录微软账号的皮肤 |
| `mc重置皮肤` | 将已登录微软账号的皮肤重置为默认外观 |
| `mc我的披风` | 查询已拥有及当前佩戴的披风（别名：`披风列表`、`披风`） |
| `mc切换披风 <披风名\|无>` | 更换或卸下当前佩戴的披风 |
| `mcuuid [玩家名\|@用户]` | 查询玩家 UUID（游戏内直接返回发送者自身 UUID） |
| `mc正版uuid [正版玩家名\|@用户]` | 查询正版玩家 UUID，留空查询本人已绑定游戏名 |

### 服务器信息（需安装 MCAdapter）

| 指令 | 简介 |
| :--- | :--- |
| `mc连接 <bot_id> [default]` | 将当前群或 MC 服务器绑定到指定服务器，加 `default` 可设为默认服 |
| `mc断开 <bot_id>` | 解除当前群或 MC 服务器与指定服务器的绑定 |
| `mc默认服务器 <bot_id>` | 设置当前群的默认服务器（仅限群聊） |
| `mc服务器列表` | 查看已接入的 MC 服务器列表 |
| `mc服务器状态 [服务器]` | 查看服务器实时运行状态（别名：`服状态`） |
| `mc群服列表` | 查看当前群或 MC 服务器绑定的服务器列表 |
| `mc在线玩家 [服务器]` | 查看服务器当前在线玩家列表 |

### 服务器功能（需安装 MCAdapter）

| 指令 | 简介 |
| :--- | :--- |
| `mc玩家信息 [服务器] <玩家名>` | 查询服内指定玩家信息 |
| `mc私聊 [服务器] <玩家名> <消息>` | 向服内指定玩家发送私聊 |
| `mc广播 [服务器] <消息>` | 向服务器发送广播 |
| `mc动作栏 [服务器] <消息>` | 向服务器发送动作栏文字 |
| `mc标题 <主标题> [副标题]` / `mc标题 <服务器> <主标题> <副标题>` | 向服务器发送主标题与副标题 |

### 服务器公告（需安装 MCAdapter）

| 指令 | 简介 |
| :--- | :--- |
| `mc添加公告 [服务器] <名称> <间隔秒数> <内容>` | 添加或更新定时公告 |
| `mc删除公告 [服务器] <名称>` | 删除指定定时公告 |
| `mc开启公告 [服务器] <名称>` | 开启指定定时公告 |
| `mc关闭公告 [服务器] <名称>` | 关闭指定定时公告 |
| `mc公告列表 [服务器]` | 查看定时公告列表 |

### 游戏内传送功能（需安装 MCAdapter）

| 指令 | 简介 |
| :--- | :--- |
| `mc传送 <传送点>` / `mc传送 [服务器] <玩家名> <传送点>` | 传送到指定传送点 |
| `mc添加传送点 [服务器] <名称>` / `<名称> <x> <y> <z>` / `[服务器] <名称> <维度> <x> <y> <z>` | 添加个人传送点（省略坐标/维度时自动读取当前位置） |
| `mc删除传送点 [服务器] <名称>` | 删除个人传送点 |
| `mc传送点列表 [服务器]` | 查看当前服务器可用传送点 |
| `mctpa <目标玩家>` | 向指定在线玩家发起传送请求 |
| `mctpaccept [请求者]` | 同意玩家传送请求 |
| `mctpdeny [请求者]` | 拒绝玩家传送请求 |
| `mc添加全局传送点 [服务器] <名称>` / `<名称> <x> <y> <z>` / `[服务器] <名称> <维度> <x> <y> <z>` | 添加全局传送点（省略坐标/维度时自动读取当前位置） |
| `mc删除全局传送点 [服务器] <名称>` | 删除全局传送点 |

### 服务器指令（需安装 MCAdapter）

| 指令 | 简介 |
| :--- | :--- |
| `mcrcon [服务器] <指令>` | 执行控制台 RCON 指令 |
| `mc添加rcon管理员 <@用户\|用户ID>` | 添加当前群 RCON 管理员 |
| `mc添加全局rcon管理员 <@用户\|用户ID>` | 添加全局 RCON 管理员 |
| `mc删除rcon管理员 <@用户\|用户ID>` | 移除当前群 RCON 管理员 |
| `mc删除全局rcon管理员 <@用户\|用户ID>` | 移除全局 RCON 管理员 |

### 其他

| 指令 | 简介 |
| :--- | :--- |
| `mc帮助` | 查看插件帮助图 |

</details>

---

## 丨其他

- 群服互联功能请参照 [MCAdapter](https://github.com/sssysy/MCAdapter) 的项目帮助
- 本项目仅供学习使用，请勿用于商业用途
- [GPL-3.0 License](LICENSE)

## 致谢

- [Wuyi 无疑](https://github.com/KimigaiiWuyi)
- [gsuid_core](https://github.com/Genshin-bots/gsuid_core)
