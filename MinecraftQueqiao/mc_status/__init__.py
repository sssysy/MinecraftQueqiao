from pathlib import Path

from PIL import Image

from gsuid_core.status.plugin_status import register_status

from ..utils.adapter_bridge import count_connected_servers


async def get_connected_server_count() -> int:
    return count_connected_servers()


def _load_plugin_icon() -> Image.Image:
    icon_path = Path(__file__).resolve().parent.parent.parent / "ICON.png"
    with Image.open(icon_path) as image:
        return image.convert("RGBA")


register_status(
    _load_plugin_icon(),
    "MinecraftQueqiao",
    {
        "连接服务器": get_connected_server_count,
    },
)
