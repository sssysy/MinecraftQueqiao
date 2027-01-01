from ..utils.resource.resource_path import CONFIG_PATH


def _register_backup_hints() -> None:
    try:
        from gsuid_core.utils.backup.hints import register_backup_path
    except ImportError:
        return
    register_backup_path(
        "MinecraftQueqiao",
        CONFIG_PATH,
        "config",
        "MinecraftQueqiao 插件配置文件",
        default_selected=True,
    )


_register_backup_hints()
