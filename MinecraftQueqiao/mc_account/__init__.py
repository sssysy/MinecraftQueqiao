"""玩家头像、皮肤读取、换肤与重置皮肤命令触发器。"""

from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.logger import logger
from gsuid_core.models import Event
from gsuid_core.segment import MessageSegment
from gsuid_core.ai_core.trigger_bridge import ai_return

from .service import (
    SkinVariant,
    fetch_skin_png,
    fetch_avatar_png,
    reset_active_skin,
    upload_skin_by_url,
    fetch_official_uuid,
    upload_skin_by_bytes,
    lookup_core_user_uuids,
    resolve_target_player_name,
    extract_attached_skin_bytes,
)
from ..utils.ms_auth import get_user_mc_token
from ..utils.arg_parse import parse_cmd_args
from ..utils.user_select import get_sender_uuid
from ..utils.adapter_bridge import is_known_mc_bot

sv_mc_account = SV("Minecraft账号", priority=4)


def _parse_variant(token: str) -> SkinVariant | None:
    if token == "classic":
        return "classic"
    if token == "slim":
        return "slim"
    return None


def _ai_return_player_media(player_name: str, kind: str) -> None:
    """向 AI 注入已生成的玩家头像/皮肤图片摘要。"""
    try:
        ai_return(f"【MC玩家{kind}】玩家名：{player_name}，已生成正版{kind}图片。")
    except Exception as exc:
        logger.warning(f"[鹊桥] ai_return 玩家{kind}摘要失败: {type(exc).__name__}")


@sv_mc_account.on_command(
    "头像",
    block=True,
    to_ai="""查询MC正版玩家头像

    当用户想看自己或某个 Minecraft 正版玩家的头像图片时调用。
    留空默认查询当前用户已绑定的游戏名（命令前缀为 mc，如 mc头像 Notch）。

    Args:
        text: 可选正版玩家名，留空查询本人已绑定游戏名；含空格请用引号包裹。
              例如 ""、"Notch"、'"Player One"'
    """,
    covers=["MC头像", "Minecraft头像", "玩家头像", "正版头像", "查头像"],
    aliases=["MC·查玩家头像", "MC·获取正版头像", "MC·Minecraft头像"],
)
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

    _ai_return_player_media(player_name, "头像")
    await bot.send(MessageSegment.image(img_bytes))


@sv_mc_account.on_command(
    "皮肤",
    block=True,
    to_ai="""查询MC正版玩家皮肤贴图

    当用户想获取自己或某个 Minecraft 正版玩家的皮肤原图时调用。
    留空默认查询当前用户已绑定的游戏名（命令前缀为 mc，如 mc皮肤 Notch）。

    Args:
        text: 可选正版玩家名，留空查询本人已绑定游戏名；含空格请用引号包裹。
              例如 ""、"Notch"、'"Player One"'
    """,
    covers=["MC皮肤", "Minecraft皮肤", "玩家皮肤", "正版皮肤", "皮肤贴图", "查皮肤"],
    aliases=["MC·查玩家皮肤", "MC·获取皮肤贴图", "MC·Minecraft皮肤"],
)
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

    _ai_return_player_media(player_name, "皮肤")
    await bot.send(MessageSegment.image(img_bytes))


@sv_mc_account.on_command("换肤", block=True)
async def upload_skin_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc换肤 [classic|slim] [皮肤图片URL|附带图片或PNG文件]（含空格请用引号包裹）"
    tokens, parse_err = parse_cmd_args(ev.text)
    if parse_err is not None or tokens is None:
        await bot.send(f"{parse_err or '参数解析失败'}\n{usage}")
        return
    variant: SkinVariant = "classic"
    skin_url: str | None = None

    if len(tokens) == 1:
        parsed_variant = _parse_variant(tokens[0])
        if parsed_variant is not None:
            variant = parsed_variant
        else:
            skin_url = tokens[0]
    elif len(tokens) == 2:
        parsed_variant = _parse_variant(tokens[0])
        if parsed_variant is None:
            await bot.send(f"参数传递错误\n{usage}")
            return
        variant = parsed_variant
        skin_url = tokens[1]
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


@sv_mc_account.on_command(
    "重置皮肤",
    block=True,
    to_ai="""重置MC正版账号皮肤外观

    当用户希望将自己已登录的微软 Minecraft 账号皮肤恢复为默认外观时调用。
    需要用户已通过 mc登录 完成微软授权（命令前缀为 mc）。

    Args:
        text: 无需参数，留空即可
    """,
    covers=["重置MC皮肤", "恢复默认皮肤", "还原皮肤", "清空皮肤"],
    aliases=["MC·重置皮肤", "MC·恢复默认皮肤"],
)
async def reset_skin_command(bot: Bot, ev: Event) -> None:
    tokens, parse_err = parse_cmd_args(ev.text)
    if parse_err is not None or tokens is None:
        await bot.send(f"{parse_err or '参数解析失败'}\n用法：mc重置皮肤")
        return
    if tokens:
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


@sv_mc_account.on_command("uuid", block=True)
async def player_uuid_command(bot: Bot, ev: Event) -> None:
    if is_known_mc_bot(ev.bot_id):
        uid = get_sender_uuid(ev)
        if uid is None:
            await bot.send("没有获取到该玩家相关id")
            return
        await bot.send(uid)
        return

    usage = "用法：mcuuid [玩家名|@用户]\n空参则查询自己已绑定的游戏名"
    player_name, err = await resolve_target_player_name(ev, cmd_usage=usage)
    if err is not None or player_name is None:
        await bot.send(err or usage)
        return

    matches = await lookup_core_user_uuids(
        player_name,
        group_id=ev.group_id,
        qq_bot_id=ev.bot_id,
    )
    if not matches:
        await bot.send("没有获取到该玩家相关id")
        return
    if len(matches) == 1:
        await bot.send(f"{player_name} 的 UUID：{matches[0][1]}")
        return
    lines = [f"{player_name} 的 UUID（共 {len(matches)} 条）："]
    for srv_id, uid in matches:
        lines.append(f"- [{srv_id}] {uid}")
    await bot.send("\n".join(lines))


@sv_mc_account.on_command("正版uuid", block=True)
async def official_uuid_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc正版uuid [正版玩家名|@用户]\n空参则查询自己已绑定的游戏名"
    player_name, err = await resolve_target_player_name(ev, cmd_usage=usage)
    if err is not None or player_name is None:
        await bot.send(err or usage)
        return

    std_uuid, lookup_err = await fetch_official_uuid(player_name)
    if lookup_err is not None or std_uuid is None:
        await bot.send(lookup_err or "没有获取到该玩家相关id")
        return
    await bot.send(f"{player_name} 的正版 UUID：{std_uuid}")
