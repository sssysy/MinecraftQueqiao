from pathlib import Path

from gsuid_core.sv import Plugins
from gsuid_core.ai_core.register import ai_skill

Plugins(
    name="MinecraftQueqiao",
    force_prefix=["mc"],
    allow_empty_prefix=False,
)

ai_skill(Path(__file__).parent / "skills")
