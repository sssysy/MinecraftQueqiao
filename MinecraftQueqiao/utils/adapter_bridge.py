from typing import Literal
from dataclasses import dataclass
from collections.abc import Mapping

from gsuid_core.logger import logger
from gsuid_core.meta_plugins import import_api

ADAPTER_MISSING_MSG = "未安装 MCAdapter，无法使用群服互联功能"


@dataclass(frozen=True)
class AdapterServerStatus:
    bot_id: str
    server_name: str
    mode: Literal["forward", "reverse"]
    enabled: bool
    connected: bool
    chat_image_cicode: bool = False


@dataclass(frozen=True)
class AdapterCallResult:
    api: str | None
    code: int
    status: str
    message: str
    data: object


def _format_api_error(bot_id: str, action: str, reason: str, code: int | None) -> str:
    code_suffix = f" (code={code})" if code is not None else ""
    logger.warning(f"[鹊桥] 调用 MCAdapter {action} 失败 [{bot_id}]{code_suffix}: {reason}")
    return reason if reason else "适配器调用失败"


def is_adapter_available() -> bool:
    return import_api("MCAdapter") is not None


def is_server_connected(bot_id: str) -> bool:
    if import_api("MCAdapter") is None:
        return False
    from MCAdapter.api import api

    return api.is_connected(bot_id)


def list_adapter_servers() -> tuple[list[AdapterServerStatus] | None, str | None]:
    if import_api("MCAdapter") is None:
        return None, ADAPTER_MISSING_MSG
    from MCAdapter.api import api

    statuses = [
        AdapterServerStatus(
            bot_id=srv.bot_id,
            server_name=srv.server_name,
            mode=srv.mode,
            enabled=srv.enabled,
            connected=srv.connected,
            chat_image_cicode=srv.chat_image_cicode,
        )
        for srv in api.list_servers()
    ]
    return statuses, None


def count_connected_servers() -> int:
    if import_api("MCAdapter") is None:
        return 0
    from MCAdapter.api import api

    return sum(1 for srv in api.list_servers() if srv.connected)


def is_known_mc_bot(bot_id: str) -> bool:
    if not bot_id or import_api("MCAdapter") is None:
        return False
    from MCAdapter.api import api

    if api.is_connected(bot_id):
        return True
    return any(srv.bot_id == bot_id for srv in api.list_servers())


def get_adapter_server_status(bot_id: str) -> AdapterServerStatus | None:
    if not bot_id or import_api("MCAdapter") is None:
        return None
    from MCAdapter.api import api

    for srv in api.list_servers():
        if srv.bot_id == bot_id:
            return AdapterServerStatus(
                bot_id=srv.bot_id,
                server_name=srv.server_name,
                mode=srv.mode,
                enabled=srv.enabled,
                connected=srv.connected,
                chat_image_cicode=srv.chat_image_cicode,
            )
    return None


async def call_action(
    bot_id: str,
    action: str,
    data: Mapping[str, object] | None = None,
    *,
    timeout: float | None = None,
) -> tuple[AdapterCallResult | None, str | None]:
    if import_api("MCAdapter") is None:
        return None, ADAPTER_MISSING_MSG
    from MCAdapter.api import QueqiaoApiError, api

    try:
        resp = await api.call(bot_id, action, data, timeout=timeout)
    except QueqiaoApiError as exc:
        return None, _format_api_error(exc.bot_id, exc.action, exc.reason, exc.code)
    return (
        AdapterCallResult(
            api=resp.api,
            code=resp.code,
            status=resp.status,
            message=resp.message,
            data=resp.data,
        ),
        None,
    )


async def call_broadcast(
    bot_id: str,
    message: str | dict[str, object] | list[object],
    *,
    timeout: float | None = None,
) -> tuple[AdapterCallResult | None, str | None]:
    if import_api("MCAdapter") is None:
        return None, ADAPTER_MISSING_MSG
    from MCAdapter.api import QueqiaoApiError, api

    try:
        resp = await api.broadcast(bot_id, message, timeout=timeout)
    except QueqiaoApiError as exc:
        return None, _format_api_error(exc.bot_id, exc.action, exc.reason, exc.code)
    return (
        AdapterCallResult(
            api=resp.api,
            code=resp.code,
            status=resp.status,
            message=resp.message,
            data=resp.data,
        ),
        None,
    )


async def call_send_title(
    bot_id: str,
    title: str | dict[str, object] | list[object] | None = None,
    subtitle: str | dict[str, object] | list[object] | None = None,
    *,
    fade_in: int = 20,
    stay: int = 70,
    fade_out: int = 20,
    timeout: float | None = None,
) -> tuple[AdapterCallResult | None, str | None]:
    if import_api("MCAdapter") is None:
        return None, ADAPTER_MISSING_MSG
    from MCAdapter.api import QueqiaoApiError, api

    try:
        resp = await api.send_title(
            bot_id,
            title,
            subtitle,
            fade_in=fade_in,
            stay=stay,
            fade_out=fade_out,
            timeout=timeout,
        )
    except QueqiaoApiError as exc:
        return None, _format_api_error(exc.bot_id, exc.action, exc.reason, exc.code)
    return (
        AdapterCallResult(
            api=resp.api,
            code=resp.code,
            status=resp.status,
            message=resp.message,
            data=resp.data,
        ),
        None,
    )


async def call_send_actionbar(
    bot_id: str,
    message: str | dict[str, object] | list[object],
    *,
    timeout: float | None = None,
) -> tuple[AdapterCallResult | None, str | None]:
    if import_api("MCAdapter") is None:
        return None, ADAPTER_MISSING_MSG
    from MCAdapter.api import QueqiaoApiError, api

    try:
        resp = await api.send_actionbar(bot_id, message, timeout=timeout)
    except QueqiaoApiError as exc:
        return None, _format_api_error(exc.bot_id, exc.action, exc.reason, exc.code)
    return (
        AdapterCallResult(
            api=resp.api,
            code=resp.code,
            status=resp.status,
            message=resp.message,
            data=resp.data,
        ),
        None,
    )


async def call_send_private_msg(
    bot_id: str,
    message: str | dict[str, object] | list[object],
    *,
    uuid: str | None = None,
    nickname: str | None = None,
    timeout: float | None = None,
) -> tuple[AdapterCallResult | None, str | None]:
    if import_api("MCAdapter") is None:
        return None, ADAPTER_MISSING_MSG
    from MCAdapter.api import QueqiaoApiError, api

    try:
        resp = await api.send_private_msg(
            bot_id,
            message,
            uuid=uuid,
            nickname=nickname,
            timeout=timeout,
        )
    except QueqiaoApiError as exc:
        return None, _format_api_error(exc.bot_id, exc.action, exc.reason, exc.code)
    return (
        AdapterCallResult(
            api=resp.api,
            code=resp.code,
            status=resp.status,
            message=resp.message,
            data=resp.data,
        ),
        None,
    )


async def call_send_rcon_command(
    bot_id: str,
    command: str,
    *,
    timeout: float | None = None,
) -> tuple[str | None, str | None]:
    if import_api("MCAdapter") is None:
        return None, ADAPTER_MISSING_MSG
    from MCAdapter.api import QueqiaoApiError, api

    try:
        output = await api.send_rcon_command(bot_id, command, timeout=timeout)
    except QueqiaoApiError as exc:
        return None, _format_api_error(exc.bot_id, exc.action, exc.reason, exc.code)
    return output, None


async def call_get_status(
    bot_id: str,
    *,
    timeout: float | None = None,
) -> tuple[AdapterCallResult | None, str | None]:
    if import_api("MCAdapter") is None:
        return None, ADAPTER_MISSING_MSG
    from MCAdapter.api import QueqiaoApiError, api

    try:
        resp = await api.get_status(bot_id, timeout=timeout)
    except QueqiaoApiError as exc:
        return None, _format_api_error(exc.bot_id, exc.action, exc.reason, exc.code)
    return (
        AdapterCallResult(
            api=resp.api,
            code=resp.code,
            status=resp.status,
            message=resp.message,
            data=resp.data,
        ),
        None,
    )


async def call_get_player(
    bot_id: str,
    *,
    uuid: str | None = None,
    nickname: str | None = None,
    timeout: float | None = None,
) -> tuple[AdapterCallResult | None, str | None]:
    if import_api("MCAdapter") is None:
        return None, ADAPTER_MISSING_MSG
    from MCAdapter.api import QueqiaoApiError, api

    try:
        resp = await api.get_player(bot_id, uuid=uuid, nickname=nickname, timeout=timeout)
    except QueqiaoApiError as exc:
        return None, _format_api_error(exc.bot_id, exc.action, exc.reason, exc.code)
    return (
        AdapterCallResult(
            api=resp.api,
            code=resp.code,
            status=resp.status,
            message=resp.message,
            data=resp.data,
        ),
        None,
    )


async def call_get_player_list(
    bot_id: str,
    *,
    timeout: float | None = None,
) -> tuple[AdapterCallResult | None, str | None]:
    if import_api("MCAdapter") is None:
        return None, ADAPTER_MISSING_MSG
    from MCAdapter.api import QueqiaoApiError, api

    try:
        resp = await api.get_player_list(bot_id, timeout=timeout)
    except QueqiaoApiError as exc:
        return None, _format_api_error(exc.bot_id, exc.action, exc.reason, exc.code)
    return (
        AdapterCallResult(
            api=resp.api,
            code=resp.code,
            status=resp.status,
            message=resp.message,
            data=resp.data,
        ),
        None,
    )
