from pathlib import Path

from PIL import Image

from gsuid_core.status.plugin_status import register_status

from ..utils.database.user_bind import MCQQUserBind
from ..utils.database.group_bind import MCQQBind


async def get_bound_player_count() -> int:
    return await MCQQUserBind.count_bound()


async def get_logged_in_player_count() -> int:
    return await MCQQUserBind.count_logged_in()


async def get_group_bridge_count() -> int:
    return await MCQQBind.count_all()


def _load_plugin_icon() -> Image.Image:
    icon_path = Path(__file__).resolve().parent.parent.parent / "ICON.png"
    with Image.open(icon_path) as image:
        return image.convert("RGBA")


register_status(
    _load_plugin_icon(),
    "MinecraftQueqiao",
    {
        "总绑定玩家": get_bound_player_count,
        "总登录玩家": get_logged_in_player_count,
        "群服互联数": get_group_bridge_count,
    },
)
