"""玩家头像、皮肤读取、换肤与重置皮肤命令触发器。"""

from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.logger import logger
from gsuid_core.models import Event
from gsuid_core.segment import MessageSegment

from .service import (
    SkinVariant,
    fetch_skin_png,
    fetch_avatar_png,
    reset_active_skin,
    upload_skin_by_url,
    upload_skin_by_bytes,
    resolve_target_player_name,
    extract_attached_skin_bytes,
)
from ..utils.ms_auth import get_user_mc_token
from ..utils.arg_parse import decode_arg, split_cmd_args

sv_mc_account = SV("Minecraft账号", priority=4)


def _parse_variant(token: str) -> SkinVariant | None:
    if token == "classic":
        return "classic"
    if token == "slim":
        return "slim"
    return None


@sv_mc_account.on_command("头像", block=True)
async def player_avatar_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc头像 [正版玩家名|@用户]\n空参则查询自己已绑定的游戏名"
    player_name, err = await resolve_target_player_name(ev, cmd_usage=usage)
    if err is not None or player_name is None:
        await bot.send(err or usage)
        return

    img_bytes, err = await fetch_avatar_png(player_name)
    if err is not None or img_bytes is None:
        await bot.send(err or "获取头像失败")
        return

    await bot.send(MessageSegment.image(img_bytes))


@sv_mc_account.on_command("皮肤", block=True)
async def player_skin_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc皮肤 [正版玩家名|@用户]\n空参则查询自己已绑定的游戏名"
    player_name, err = await resolve_target_player_name(ev, cmd_usage=usage)
    if err is not None or player_name is None:
        await bot.send(err or usage)
        return

    img_bytes, err = await fetch_skin_png(player_name)
    if err is not None or img_bytes is None:
        await bot.send(err or "获取皮肤失败")
        return

    await bot.send(MessageSegment.image(img_bytes))


@sv_mc_account.on_command("换肤", block=True)
async def upload_skin_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc换肤 [classic|slim] [皮肤图片URL|附带图片或PNG文件]"
    tokens = split_cmd_args(ev.text)
    variant: SkinVariant = "classic"
    skin_url: str | None = None

    if len(tokens) == 1:
        parsed_variant = _parse_variant(decode_arg(tokens[0]))
        if parsed_variant is not None:
            variant = parsed_variant
        else:
            skin_url = decode_arg(tokens[0])
    elif len(tokens) == 2:
        parsed_variant = _parse_variant(decode_arg(tokens[0]))
        if parsed_variant is None:
            await bot.send(f"参数传递错误\n{usage}")
            return
        variant = parsed_variant
        skin_url = decode_arg(tokens[1])
    elif len(tokens) > 2:
        await bot.send(f"参数传递错误\n{usage}")
        return

    attached_bytes, err = await extract_attached_skin_bytes(ev)
    if err is not None:
        await bot.send(err)
        return
    if attached_bytes is not None and skin_url is not None:
        await bot.send(f"请勿同时提供皮肤 URL 与附件\n{usage}")
        return
    if attached_bytes is None and skin_url is None:
        await bot.send(f"请提供皮肤图片 URL 或附带 PNG 图片/文件\n{usage}")
        return

    mc_token, err = await get_user_mc_token(ev.user_id)
    if err is not None or mc_token is None:
        await bot.send(err or "更换皮肤失败")
        return

    if attached_bytes is not None:
        err = await upload_skin_by_bytes(mc_token, attached_bytes, variant)
    elif skin_url is not None:
        err = await upload_skin_by_url(mc_token, skin_url, variant)
    else:
        err = f"参数传递错误\n{usage}"

    if err is not None:
        await bot.send(err)
        return

    logger.info(f"[鹊桥] 更换皮肤成功：user={ev.user_id} variant={variant}")
    await bot.send(f"皮肤更换成功（模型：{variant}）")


@sv_mc_account.on_command("重置皮肤", block=True)
async def reset_skin_command(bot: Bot, ev: Event) -> None:
    if split_cmd_args(ev.text):
        await bot.send("参数传递错误\n用法：mc重置皮肤")
        return

    mc_token, err = await get_user_mc_token(ev.user_id)
    if err is not None or mc_token is None:
        await bot.send(err or "重置皮肤失败")
        return

    err = await reset_active_skin(mc_token)
    if err is not None:
        await bot.send(err)
        return

    logger.info(f"[鹊桥] 重置皮肤成功：user={ev.user_id}")
    await bot.send("已重置皮肤为默认外观")
