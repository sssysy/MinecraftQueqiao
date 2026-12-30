"""披风列表查询与切换命令触发器。"""

from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.logger import logger
from gsuid_core.models import Event

from .service import (
    match_cape,
    set_active_cape,
    format_cape_list,
    fetch_owned_capes,
    is_none_cape_name,
)
from ..utils.ms_auth import get_user_mc_token
from ..utils.arg_parse import decode_arg, split_cmd_args
from ..utils.mojang_api import fetch_player_avatar, fetch_player_avatar_by_uuid
from ..utils.user_select import extract_at_user_ids
from ..mc_config.mc_config import get_bool_config
from ..utils.database.user_bind import MCQQUserBind
from ..utils.render.draw_my_capes import draw_my_capes_pil

sv_mc_capes = SV("披风管理", priority=4)


@sv_mc_capes.on_command(("我的披风", "披风列表", "披风"), block=True)
async def my_capes_command(bot: Bot, ev: Event) -> None:
    if split_cmd_args(ev.text):
        await bot.send("参数传递错误\n用法：mc我的披风 / mc披风列表 / mc披风")
        return

    allow_at = get_bool_config("at_query_account_enabled")
    at_users = extract_at_user_ids(ev) if allow_at else []
    target_uid = at_users[0] if at_users else ev.user_id

    bind = await MCQQUserBind.get_by_user_id(target_uid)
    player_name = bind.player_name if bind is not None and bind.player_name else ""
    player_uuid = bind.player_uuid if bind is not None and bind.player_uuid else ""

    mc_token, err = await get_user_mc_token(target_uid)
    if err is not None or mc_token is None:
        if target_uid != ev.user_id and err is not None and "尚未登录" in err:
            err = "该用户尚未登录微软账号"
        await bot.send(err or "获取披风失败")
        return

    capes, err = await fetch_owned_capes(mc_token, with_images=True)
    if err is not None or capes is None:
        await bot.send(err or "获取披风失败")
        return

    avatar_bytes: bytes | None = None
    if player_uuid:
        avatar_bytes = await fetch_player_avatar_by_uuid(player_uuid)
    elif player_name:
        avatar_bytes = await fetch_player_avatar(player_name)

    display_name = player_name or target_uid
    try:
        img_bytes = draw_my_capes_pil(display_name, capes, avatar_bytes=avatar_bytes)
        await bot.send(img_bytes)
    except (OSError, ValueError) as exc:
        logger.warning(f"[鹊桥] 渲染披风卡片失败，降级输出文本: {type(exc).__name__}")
        await bot.send(format_cape_list(display_name, capes))


@sv_mc_capes.on_command("切换披风", block=True)
async def switch_cape_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc切换披风 <披风名|无>\n可用 mc披风列表 查看可选名称"
    tokens = split_cmd_args(ev.text)
    if not tokens:
        await bot.send(f"参数传递错误\n{usage}")
        return

    cape_name = " ".join(decode_arg(token) for token in tokens).strip()
    if not cape_name:
        await bot.send(f"参数传递错误\n{usage}")
        return

    mc_token, err = await get_user_mc_token(ev.user_id)
    if err is not None or mc_token is None:
        await bot.send(err or "切换披风失败")
        return

    unequip = is_none_cape_name(cape_name)
    cape_id: str | None = None

    if not unequip:
        capes, err = await fetch_owned_capes(mc_token, with_images=False)
        if err is not None or capes is None:
            await bot.send(err or "切换披风失败")
            return
        matched = match_cape(capes, cape_name)
        if matched is None:
            options = [" - 无", *(f" - {cape.display_name}" for cape in capes)]
            await bot.send(f"未找到披风：{cape_name}\n当前可选：\n" + "\n".join(options))
            return
        cape_id = matched.cape_id
        display = matched.display_name
    else:
        display = "无"

    err = await set_active_cape(mc_token, cape_id)
    if err is not None:
        await bot.send(err)
        return

    logger.info(f"[鹊桥] 切换披风：user={ev.user_id} -> {display}")
    await bot.send(f"已切换披风：{display}")
