from gsuid_core.sv import Plugins

try:
    from gsuid_core.utils.backup.hints import register_backup_path
except ImportError:
    register_backup_path = None

Plugins(
    name="MinecraftQueqiao",
    force_prefix=["mc"],
    allow_empty_prefix=False,
)

from .mcqq_config import CONFIG_PATH  # noqa: E402
from .utils.helpers.downloader import IMAGE_TMP_DIR  # noqa: E402


def _register_backup_hints() -> None:
    """向 gsuid_core 注册插件备份建议路径；旧版本核心缺少该接口时跳过。"""
    if register_backup_path is None:
        return
    register_backup_path(
        "MinecraftQueqiao",
        CONFIG_PATH,
        "config",
        "鹊桥插件配置",
        default_selected=True,
    )
    register_backup_path(
        "MinecraftQueqiao",
        IMAGE_TMP_DIR,
        "regenerable",
        "远程图片下载缓存，可丢弃",
    )


_register_backup_hints()

# 确保指令包被加载注册（与 player_info 等子包同级）
from . import mc_login  # noqa: E402,F401

