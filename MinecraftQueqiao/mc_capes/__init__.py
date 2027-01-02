"""披风列表查询与切换命令触发器。"""

from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.pool import to_thread
from gsuid_core.logger import logger
from gsuid_core.models import Event
from gsuid_core.ai_core.trigger_bridge import ai_return

from .service import (
    CapeItem,
    match_cape,
    set_active_cape,
    format_cape_list,
    fetch_owned_capes,
    is_none_cape_name,
    get_cape_texture_bytes,
)
from ..utils.ms_auth import get_user_mc_token
from ..utils.arg_parse import parse_cmd_args
from ..utils.mojang_api import (
    fetch_skin_bundle,
    render_front_face,
    fetch_skin_bundle_by_uuid,
)
from ..utils.user_select import extract_at_user_ids
from ..mc_config.mc_config import get_bool_config
from ..utils.database.user_bind import MCQQUserBind
from ..utils.render.draw_my_capes import draw_my_capes_pil, draw_switch_cape_pil

sv_mc_capes = SV("披风管理", priority=4)


def _ai_return_capes(display_name: str, capes: list[CapeItem]) -> None:
    """向 AI 注入玩家披风列表摘要。"""
    try:
        active = next((c for c in capes if c.is_active), None)
        if active is not None:
            active_text = f"{active.display_name} ({active.alias})" if active.alias else active.display_name
        else:
            active_text = "无"
        lines = [
            f"【MC披风列表】玩家：{display_name}",
            f"共 {len(capes)} 个披风 | 当前应用：{active_text}",
        ]
        for cape in capes:
            name_part = f"{cape.display_name} ({cape.alias})" if cape.alias else cape.display_name
            status = " [应用中]" if cape.is_active else ""
            lines.append(f" - {name_part}{status}")
        if not capes:
            lines.append(" - 暂无披风")
        ai_return("\n".join(lines))
    except Exception as exc:
        logger.warning(f"[鹊桥] ai_return 披风列表提取失败: {type(exc).__name__}")


@to_thread
def _render_my_capes(
    display_name: str,
    capes: list[CapeItem],
    *,
    avatar_bytes: bytes | None,
    skin_bytes: bytes | None,
    skin_variant: str,
) -> bytes:
    return draw_my_capes_pil(
        display_name,
        capes,
        avatar_bytes=avatar_bytes,
        skin_bytes=skin_bytes,
        skin_variant=skin_variant,
    )


@sv_mc_capes.on_command(
    ("我的披风", "披风列表", "披风"),
    block=True,
    to_ai="""查询MC账号披风列表

    当用户想查看自己已拥有哪些 Minecraft 披风以及当前佩戴的披风时调用。
    需要用户已通过 mc登录 完成微软授权（命令前缀为 mc）。

    Args:
        text: 无需参数，留空即可
    """,
    covers=["MC披风", "我的披风", "披风列表", "拥有披风", "当前披风"],
    aliases=["MC·查我的披风", "MC·披风列表", "MC·查看披风"],
)
async def my_capes_command(bot: Bot, ev: Event) -> None:
    tokens, parse_err = parse_cmd_args(ev.text)
    if parse_err is not None or tokens is None:
        await bot.send(f"{parse_err or '参数解析失败'}\n用法：mc我的披风 / mc披风列表 / mc披风")
        return
    if tokens:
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

    skin_bytes: bytes | None = None
    skin_variant = "classic"
    avatar_bytes: bytes | None = None
    bundle: tuple[bytes, str] | None = None
    if player_uuid:
        bundle = await fetch_skin_bundle_by_uuid(player_uuid)
    elif player_name:
        bundle = await fetch_skin_bundle(player_name)
    if bundle is not None:
        skin_bytes, skin_variant = bundle
        avatar_bytes = render_front_face(skin_bytes)

    display_name = player_name or target_uid
    _ai_return_capes(display_name, capes)
    try:
        img_bytes = await _render_my_capes(
            display_name,
            capes,
            avatar_bytes=avatar_bytes,
            skin_bytes=skin_bytes,
            skin_variant=skin_variant,
        )
        await bot.send(img_bytes)
    except (OSError, ValueError) as exc:
        logger.warning(f"[鹊桥] 渲染披风卡片失败，降级输出文本: {type(exc).__name__}")
        await bot.send(format_cape_list(display_name, capes))


@to_thread
def _render_switch_cape(
    display_name: str,
    before_name: str,
    after_name: str,
    *,
    before_cape_bytes: bytes | None,
    after_cape_bytes: bytes | None,
    avatar_bytes: bytes | None,
    skin_bytes: bytes | None,
    skin_variant: str,
) -> bytes:
    return draw_switch_cape_pil(
        display_name,
        before_name,
        after_name,
        before_cape_bytes=before_cape_bytes,
        after_cape_bytes=after_cape_bytes,
        avatar_bytes=avatar_bytes,
        skin_bytes=skin_bytes,
        skin_variant=skin_variant,
    )


async def _fetch_player_skin(player_uuid: str, player_name: str) -> tuple[bytes | None, str, bytes | None]:
    bundle: tuple[bytes, str] | None = None
    if player_uuid:
        bundle = await fetch_skin_bundle_by_uuid(player_uuid)
    elif player_name:
        bundle = await fetch_skin_bundle(player_name)
    if bundle is None:
        return None, "classic", None
    skin_bytes, skin_variant = bundle
    return skin_bytes, skin_variant, render_front_face(skin_bytes)


@sv_mc_capes.on_command(
    "切换披风",
    block=True,
    to_ai="""切换MC账号当前披风

    当用户想更换、装备或卸下 Minecraft 账号当前佩戴的披风时调用。
    需要用户已通过 mc登录 完成微软授权（命令前缀为 mc）。

    Args:
        text: 披风中文名或英文别名，传 "无" 表示卸下披风；含空格请用引号包裹。
              例如 "迁移者"、'"Cherry Blossom"'、"无"
    """,
    covers=["切换披风", "更换披风", "装备披风", "卸下披风", "MC披风切换"],
    aliases=["MC·切换披风", "MC·更换披风", "MC·卸下披风"],
)
async def switch_cape_command(bot: Bot, ev: Event) -> None:
    usage = "用法：mc切换披风 <披风名|无>（含空格请用引号包裹）\n可用 mc披风列表 查看可选名称"
    tokens, parse_err = parse_cmd_args(ev.text)
    if parse_err is not None or tokens is None:
        await bot.send(f"{parse_err or '参数解析失败'}\n{usage}")
        return
    if not tokens:
        await bot.send(f"参数传递错误\n{usage}")
        return

    cape_name = " ".join(tokens).strip()
    if not cape_name:
        await bot.send(f"参数传递错误\n{usage}")
        return

    mc_token, err = await get_user_mc_token(ev.user_id)
    if err is not None or mc_token is None:
        await bot.send(err or "切换披风失败")
        return

    unequip = is_none_cape_name(cape_name)
    cape_id: str | None = None
    matched: CapeItem | None = None
    prev_cape: CapeItem | None = None
    prev_known = False

    capes, fetch_err = await fetch_owned_capes(mc_token, with_images=False)
    if capes is not None:
        prev_known = True
        prev_cape = next((c for c in capes if c.is_active), None)
    elif not unequip:
        await bot.send(fetch_err or "切换披风失败")
        return
    else:
        logger.warning(f"[鹊桥] 卸下披风前读取当前披风失败，完成后将降级文本回复: {fetch_err or 'unknown'}")

    if not unequip:
        if capes is None:
            await bot.send("切换披风失败")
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
    if not prev_known:
        await bot.send(f"已切换披风：{display}")
        return

    bind = await MCQQUserBind.get_by_user_id(ev.user_id)
    player_name = bind.player_name if bind is not None and bind.player_name else ""
    player_uuid = bind.player_uuid if bind is not None and bind.player_uuid else ""
    skin_bytes, skin_variant, avatar_bytes = await _fetch_player_skin(player_uuid, player_name)

    before_name = prev_cape.display_name if prev_cape is not None else "无"
    before_cape_bytes: bytes | None = None
    if prev_cape is not None:
        before_cape_bytes = await get_cape_texture_bytes(prev_cape.alias, prev_cape.texture_url)

    after_cape_bytes: bytes | None = None
    if matched is not None:
        if prev_cape is not None and prev_cape.cape_id == matched.cape_id:
            after_cape_bytes = before_cape_bytes
        else:
            after_cape_bytes = await get_cape_texture_bytes(matched.alias, matched.texture_url)

    try:
        img_bytes = await _render_switch_cape(
            player_name or ev.user_id,
            before_name,
            display,
            before_cape_bytes=before_cape_bytes,
            after_cape_bytes=after_cape_bytes,
            avatar_bytes=avatar_bytes,
            skin_bytes=skin_bytes,
            skin_variant=skin_variant,
        )
        await bot.send(img_bytes)
    except (OSError, ValueError) as exc:
        logger.warning(f"[鹊桥] 渲染披风切换卡片失败，降级输出文本: {type(exc).__name__}")
        await bot.send(f"已切换披风：{display}")
