"""统一管理 data/MinecraftQueqiao/ 下的运行期路径。"""

from gsuid_core.data_store import get_res_path

MAIN_PATH = get_res_path() / "MinecraftQueqiao"
CONFIG_PATH = MAIN_PATH / "config.json"
CACHE_PATH = MAIN_PATH / "cache"

for path in (MAIN_PATH, CACHE_PATH):
    path.mkdir(parents=True, exist_ok=True)
