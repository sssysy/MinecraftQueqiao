"""MinecraftQueqiao 业务配置实例与类型化读取函数。"""

from gsuid_core.utils.plugins_config.gs_config import StringConfig

from .config_default import CONFIG_DEFAULT
from ..utils.resource.resource_path import CONFIG_PATH

mc_config = StringConfig("MinecraftQueqiao", CONFIG_PATH, CONFIG_DEFAULT)


def get_bool_config(key: str, default: bool = False) -> bool:
    raw = mc_config.get_config(key).data
    return raw if isinstance(raw, bool) else default


def get_int_config(key: str, default: int, *, min_value: int = 1) -> int:
    raw = mc_config.get_config(key).data
    if isinstance(raw, int) and not isinstance(raw, bool) and raw >= min_value:
        return raw
    return default


def get_str_config(key: str, default: str = "") -> str:
    raw = mc_config.get_config(key).data
    return raw if isinstance(raw, str) else default


def get_str_list_config(key: str) -> list[str]:
    raw = mc_config.get_config(key).data
    if not isinstance(raw, list):
        return []
    return [item for item in raw if isinstance(item, str)]


def set_str_list_config(key: str, values: list[str]) -> bool:
    return mc_config.set_config(key, values)
