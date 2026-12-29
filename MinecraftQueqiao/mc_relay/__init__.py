"""Minecraft 群服消息转发与 MC 元事件监听入口。"""

from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.models import Event

from .service import handle_mc_chat, handle_mc_meta, handle_qq_message
from ..utils.database.models import MCQQServer

sv_mc_relay = SV("Minecraft群服转发", priority=10)


@sv_mc_relay.on_message(block=False, prefix=False)
async def relay_message_listener(_bot: Bot, ev: Event) -> None:
    if ev.bot_id and await MCQQServer.get_by_bot_id(ev.bot_id) is not None:
        await handle_mc_chat(ev)
    else:
        await handle_qq_message(ev)


@sv_mc_relay.on_meta(
    (
        "mc_player_join",
        "mc_player_quit",
        "mc_player_death",
        "mc_player_achievement",
        "mc_player_command",
    ),
    block=False,
)
async def relay_meta_listener(_bot: Bot, ev: Event) -> None:
    if not isinstance(ev.meta_event_type, str) or not ev.bot_id:
        return
    await handle_mc_meta(ev.bot_id, ev.meta_event_type, ev.meta_event_data)
