from typing import TypedDict, NamedTuple, NotRequired
from pathlib import Path

import msgspec
import aiofiles
from PIL import Image

from gsuid_core.sv import SV, get_plugin_available_prefix
from gsuid_core.bot import Bot
from gsuid_core.pool import to_thread
from gsuid_core.models import Event
from gsuid_core.segment import MessageSegment
from gsuid_core.help.model import PluginSV, PluginHelp
from gsuid_core.help.utils import register_help
from gsuid_core.help.draw_new_plugin_help import get_new_help

from ..version import MCQQVersion
from ..utils.adapter_bridge import is_adapter_available
from ..utils.resource.resource_path import CONFIG_PATH, RESOURCE_PATH

_HELP_DIR = Path(__file__).resolve().parent
_HELP_DATA = _HELP_DIR / "help.json"
_TEXTURE_PATH = _HELP_DIR / "texture2d"
_ICON_PATH = _HELP_DIR / "icon_path"
_ICON = _HELP_DIR.parent.parent / "ICON.png"
_PREFIX = get_plugin_available_prefix("MinecraftQueqiao")

_CATEGORY_TAB_FILES: dict[str, str] = {
    "账号相关": "cag_grass.png",
    "服务器信息": "cag_diamond.png",
    "服务器功能": "cag_redstone.png",
    "服务器公告": "cag_gold.png",
    "游戏内传送功能": "cag_ender.png",
    "服务器指令": "cag_command.png",
    "其他": "cag_stone.png",
}

sv_mc_help = SV("Minecraft帮助", priority=4)


class _HelpItem(PluginSV):
    pm: NotRequired[int]


class _Category(TypedDict):
    desc: str
    data: list[_HelpItem]
    pm: NotRequired[int]
    need_adapter: NotRequired[bool]


class _Textures(NamedTuple):
    icon: Image.Image
    banner: Image.Image
    bg: Image.Image
    cag_default: Image.Image
    cag_by_name: dict[str, Image.Image]
    item: Image.Image
    footer: Image.Image


def _open_rgba(path: Path) -> Image.Image:
    with Image.open(path) as img:
        return img.convert("RGBA")


def _to_plugin_sv(item: _HelpItem) -> PluginSV:
    sv_item: PluginSV = {
        "name": item["name"],
        "desc": item["desc"],
        "eg": item["eg"],
        "need_ck": item["need_ck"],
        "need_sk": item["need_sk"],
        "need_admin": item["need_admin"],
    }
    if "highlight" in item:
        sv_item["highlight"] = item["highlight"]
    return sv_item


async def _load_help_data(pm: int) -> dict[str, PluginHelp]:
    async with aiofiles.open(_HELP_DATA, "rb") as file:
        raw = await file.read()
    categories = msgspec.json.decode(raw, type=dict[str, _Category])
    adapter_ready = is_adapter_available()
    visible: dict[str, PluginHelp] = {}
    for name, category in categories.items():
        if "need_adapter" in category and category["need_adapter"] and not adapter_ready:
            continue
        if "pm" in category and pm > category["pm"]:
            continue
        data = [_to_plugin_sv(item) for item in category["data"] if "pm" not in item or pm <= item["pm"]]
        if not data:
            continue
        visible[name] = {"desc": category["desc"], "data": data}
    return visible


@to_thread
def _load_textures() -> _Textures:
    cag_by_name = {name: _open_rgba(_TEXTURE_PATH / filename) for name, filename in _CATEGORY_TAB_FILES.items()}
    return _Textures(
        icon=_open_rgba(_ICON),
        banner=_open_rgba(_TEXTURE_PATH / "banner_bg.jpg"),
        bg=_open_rgba(_TEXTURE_PATH / "bg.png"),
        cag_default=_open_rgba(_TEXTURE_PATH / "cag_bg.png"),
        cag_by_name=cag_by_name,
        item=_open_rgba(_TEXTURE_PATH / "item.png"),
        footer=_open_rgba(_TEXTURE_PATH / "footer.png"),
    )


async def get_help(pm: int) -> str | bytes:
    textures = await _load_textures()
    plugin_help = await _load_help_data(pm)
    cag_bgs = [
        textures.cag_by_name[name] if name in textures.cag_by_name else textures.cag_default for name in plugin_help
    ]
    return await get_new_help(
        plugin_name="MinecraftQueqiao",
        plugin_info={f"v{MCQQVersion}": ""},
        plugin_icon=textures.icon,
        plugin_help=plugin_help,
        plugin_prefix=_PREFIX,
        icon_path=_ICON_PATH,
        banner_bg=textures.banner,
        banner_sub_text="多功能 Minecraft 插件",
        banner_title_color=(18, 30, 48),
        banner_sub_color=(42, 62, 86),
        help_bg=textures.bg,
        cag_bg=cag_bgs if cag_bgs else textures.cag_default,
        item_bg=textures.item,
        footer=textures.footer,
        enable_cache=False,
        column=4,
        pm=pm,
    )


@sv_mc_help.on_fullmatch("帮助", block=True)
async def send_mc_help(bot: Bot, ev: Event) -> None:
    await bot.send(MessageSegment.image(await get_help(ev.user_pm)))


register_help("MinecraftQueqiao", f"{_PREFIX}帮助", _open_rgba(_ICON))

try:
    from gsuid_core.utils.backup.hints import register_backup_path
except ImportError:
    pass
else:
    register_backup_path(
        "MinecraftQueqiao",
        CONFIG_PATH,
        "config",
        "MinecraftQueqiao 插件配置文件",
        default_selected=True,
    )
    register_backup_path(
        "MinecraftQueqiao",
        RESOURCE_PATH,
        "user_data",
        "MinecraftQueqiao 插件资源数据",
        default_selected=True,
    )
