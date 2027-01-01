"""微软账号登录、登出与角色绑定命令触发器。"""

from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.models import Event
from gsuid_core.segment import MessageSegment

from .bind_service import bind_player, get_bind_info, unbind_player
from .login_service import logout_account, start_device_login
from ..utils.arg_parse import parse_cmd_args
from ..utils.user_select import extract_at_user_ids, get_sender_display_name

sv_mc_login = SV("微软账号登录", priority=4)
sv_mc_bind = SV("Minecraft账号绑定", priority=4)


def _resolve_optional_target(ev: Event, usage: str) -> tuple[str, bool, str | None]:
    at_users = extract_at_user_ids(ev)
    tokens, parse_err = parse_cmd_args(ev.text)
    if parse_err is not None or tokens is None:
        return ev.user_id, False, f"{parse_err or '参数解析失败'}\n{usage}"
    if at_users:
        if tokens:
            return ev.user_id, False, f"参数传递错误\n{usage}"
        return at_users[0], True, None
    if not tokens:
        return ev.user_id, False, None
    if len(tokens) == 1:
        raw = tokens[0].lstrip("@")
        if raw.isdigit():
            return raw, True, None
    return ev.user_id, False, f"参数传递错误\n{usage}"


@sv_mc_login.on_command("登录", block=True)
async def ms_login_command(bot: Bot, ev: Event) -> None:
    tokens, parse_err = parse_cmd_args(ev.text)
    if parse_err is not None or tokens is None:
        await bot.send(f"{parse_err or '参数解析失败'}\n用法：mc登录")
        return
    if tokens:
        await bot.send("参数传递错误\n用法：mc登录")
        return
    if ev.user_type == "group" and ev.group_id:
        resp = await bot.receive_resp(
            reply=[
                MessageSegment.at(ev.user_id),
                MessageSegment.text(
                    "【安全提醒】\n"
                    "登录后将获取访问 Xbox Live 个人资料信息和关联数据，并登录它的各项服务的权限。"
                    "可操作功能包括但不限于读取玩家代号、好友列表、活动、统计信息和排名、设置以及共享的内容。\n\n"
                    "当前在群聊中进行登录操作，更建议在私聊中进行。\n"
                    "如需继续在群聊中登录请发送【确认登录】"
                ),
            ],
            timeout=60,
        )
        if resp is None:
            await bot.send([MessageSegment.at(ev.user_id), MessageSegment.text(" 登录确认已超时，已取消登录。")])
            return
        if resp.text.strip() != "确认登录":
            await bot.send([MessageSegment.at(ev.user_id), MessageSegment.text(" 已取消登录！")])
            return
    await start_device_login(bot, ev)


@sv_mc_login.on_command(("登出", "退出登录"), block=True)
async def ms_logout_command(bot: Bot, ev: Event) -> None:
    tokens, parse_err = parse_cmd_args(ev.text)
    if parse_err is not None or tokens is None:
        await bot.send(f"{parse_err or '参数解析失败'}\n用法：mc登出")
        return
    if tokens:
        await bot.send("参数传递错误\n用法：mc登出")
        return
    msg = await logout_account(ev.user_id)
    await bot.send(msg)


@sv_mc_bind.on_command(
    "绑定",
    block=True,
    to_ai="""绑定MC游戏名到当前账号

    当用户想绑定或修改自己的 Minecraft 游戏名时调用，也支持管理员代他人绑定。
    命令前缀为 mc，如 mc绑定 Notch。

    Args:
        text: 游戏名，或 "QQ号 游戏名"（代绑需权限）；含空格请用引号包裹。
              例如 "Notch"、'"Player One"'、"123456789 Notch"
    """,
    covers=["绑定MC", "绑定游戏名", "MC账号绑定", "关联游戏名"],
    aliases=["MC·绑定游戏名", "MC·绑定账号", "MC·关联Minecraft角色"],
)
async def bind_player_command(bot: Bot, ev: Event) -> None:
    at_users = extract_at_user_ids(ev)
    usage = "用法：mc绑定 <游戏名> 或 mc绑定 <@用户|QQ号> <游戏名>（含空格请用引号包裹）"
    tokens, parse_err = parse_cmd_args(ev.text)
    if parse_err is not None or tokens is None:
        await bot.send(f"{parse_err or '参数解析失败'}\n{usage}")
        return

    target_uid = ev.user_id
    is_for_other = False
    if at_users:
        if len(tokens) != 1:
            await bot.send(f"参数传递错误\n{usage}")
            return
        target_uid = at_users[0]
        player_name = tokens[0]
        is_for_other = True
    elif len(tokens) == 1:
        player_name = tokens[0]
    elif len(tokens) == 2:
        raw_target = tokens[0].lstrip("@")
        if not raw_target.isdigit():
            await bot.send(f"参数传递错误\n{usage}")
            return
        target_uid = raw_target
        player_name = tokens[1]
        is_for_other = True
    else:
        await bot.send(f"参数传递错误\n{usage}")
        return

    if is_for_other and ev.user_pm > 3:
        await bot.send("无操作权限！", at_sender=bool(ev.group_id))
        return

    player_name = player_name.strip()
    if not player_name:
        await bot.send("用法：mc绑定 <游戏名>\n如：mc绑定 Notch")
        return

    msg = await bind_player(target_uid, player_name, ev.bot_id, is_for_other=is_for_other)
    await bot.send(msg)


@sv_mc_bind.on_command(
    ("解绑", "解除绑定"),
    block=True,
    to_ai="""解绑MC游戏名绑定记录

    当用户想解除自己已绑定的 Minecraft 游戏名时调用，也支持管理员代他人解绑。
    命令前缀为 mc，如 mc解绑。

    Args:
        text: 可选目标 QQ 号（代解绑需权限），留空解绑当前用户。
              例如 ""、"123456789"
    """,
    covers=["解绑MC", "解除绑定", "取消绑定游戏名", "MC解绑"],
    aliases=["MC·解绑游戏名", "MC·解除账号绑定"],
)
async def unbind_player_command(bot: Bot, ev: Event) -> None:
    target_uid, is_for_other, err = _resolve_optional_target(ev, "用法：mc解绑 [@用户|QQ号]")
    if err is not None:
        await bot.send(err)
        return

    if is_for_other and ev.user_pm > 3:
        await bot.send("无操作权限！", at_sender=bool(ev.group_id))
        return

    msg = await unbind_player(target_uid, is_for_other=is_for_other)
    await bot.send(msg)


@sv_mc_bind.on_command(
    ("查看", "查看绑定", "查询绑定"),
    block=True,
    to_ai="""查看MC游戏名绑定信息

    当用户想查询自己或指定 QQ 号绑定的 Minecraft 游戏名及微软登录状态时调用。
    命令前缀为 mc，如 mc查看。

    Args:
        text: 可选目标 QQ 号，留空查询当前用户。
              例如 ""、"123456789"
    """,
    covers=["查看MC绑定", "查询绑定", "绑定信息", "我的MC游戏名", "登录状态"],
    aliases=["MC·查看绑定", "MC·查询绑定状态", "MC·查我的游戏名"],
)
async def check_player_bind_command(bot: Bot, ev: Event) -> None:
    target_uid, is_for_other, err = _resolve_optional_target(ev, "用法：mc查看 [@用户|QQ号]")
    if err is not None:
        await bot.send(err)
        return

    info = await get_bind_info(target_uid)
    if info is None:
        await bot.send("未查找到相关绑定！")
        return

    display_name = target_uid if is_for_other and target_uid != ev.user_id else get_sender_display_name(ev)
    login_state = "已登录微软账号" if info.logged_in else "未登录"
    await bot.send(
        f"绑定信息：\n - 用户名 | {display_name}\n - 游戏名 | {info.player_name}\n - 登录状态 | {login_state}"
    )
