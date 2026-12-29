"""微软账号登录、登出与角色绑定命令触发器。"""

from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.models import Event

from .bind_service import bind_player, get_bind_info, unbind_player
from .login_service import logout_account, start_device_login
from ..utils.arg_parse import decode_arg, split_cmd_args
from ..utils.user_select import extract_at_user_ids, get_sender_display_name

sv_mc_login = SV("微软账号登录", priority=4)
sv_mc_bind = SV("Minecraft账号绑定", priority=4)


def _resolve_optional_target(ev: Event, usage: str) -> tuple[str, bool, str | None]:
    at_users = extract_at_user_ids(ev)
    tokens = split_cmd_args(ev.text)
    if at_users:
        if tokens:
            return ev.user_id, False, f"参数传递错误\n{usage}"
        return at_users[0], True, None
    if not tokens:
        return ev.user_id, False, None
    if len(tokens) == 1:
        raw = decode_arg(tokens[0]).lstrip("@")
        if raw.isdigit():
            return raw, True, None
    return ev.user_id, False, f"参数传递错误\n{usage}"


@sv_mc_login.on_command("登录", block=True)
async def ms_login_command(bot: Bot, ev: Event) -> None:
    if split_cmd_args(ev.text):
        await bot.send("参数传递错误\n用法：mc登录")
        return
    await start_device_login(bot, ev)


@sv_mc_login.on_command(("登出", "退出登录"), block=True)
async def ms_logout_command(bot: Bot, ev: Event) -> None:
    if split_cmd_args(ev.text):
        await bot.send("参数传递错误\n用法：mc登出")
        return
    msg = await logout_account(ev.user_id)
    await bot.send(msg)


@sv_mc_bind.on_command("绑定", block=True)
async def bind_player_command(bot: Bot, ev: Event) -> None:
    at_users = extract_at_user_ids(ev)
    tokens = split_cmd_args(ev.text)
    usage = "用法：mc绑定 <游戏名> 或 mc绑定 <@用户|QQ号> <游戏名>（空格请用 \\+）"

    target_uid = ev.user_id
    is_for_other = False
    if at_users:
        if len(tokens) != 1:
            await bot.send(f"参数传递错误\n{usage}")
            return
        target_uid = at_users[0]
        player_name = decode_arg(tokens[0])
        is_for_other = True
    elif len(tokens) == 1:
        player_name = decode_arg(tokens[0])
    elif len(tokens) == 2:
        raw_target = decode_arg(tokens[0]).lstrip("@")
        if not raw_target.isdigit():
            await bot.send(f"参数传递错误\n{usage}")
            return
        target_uid = raw_target
        player_name = decode_arg(tokens[1])
        is_for_other = True
    else:
        await bot.send(f"参数传递错误\n{usage}")
        return

    if is_for_other and ev.user_pm > 3:
        await bot.send("无操作权限！", at=True)
        return

    player_name = player_name.strip()
    if not player_name:
        await bot.send("用法：mc绑定 <游戏名>\n如：mc绑定 Notch")
        return

    msg = await bind_player(target_uid, player_name, ev.bot_id, is_for_other=is_for_other)
    await bot.send(msg)


@sv_mc_bind.on_command(("解绑", "解除绑定"), block=True)
async def unbind_player_command(bot: Bot, ev: Event) -> None:
    target_uid, is_for_other, err = _resolve_optional_target(ev, "用法：mc解绑 [@用户|QQ号]")
    if err is not None:
        await bot.send(err)
        return

    if is_for_other and ev.user_pm > 3:
        await bot.send("无操作权限！", at=True)
        return

    msg = await unbind_player(target_uid, is_for_other=is_for_other)
    await bot.send(msg)


@sv_mc_bind.on_command(("查看", "查看绑定", "查询绑定"), block=True)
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
