"""披风列表读取、贴图缓存与切换业务服务。"""

import re
from pathlib import Path
from dataclasses import dataclass

import httpx
import aiofiles

from gsuid_core.logger import logger

from .map import get_display_name
from ..utils.downloader import download_image
from ..utils.mojang_api import rewrite_texture_url, get_allowed_texture_hosts

_HTTP_TIMEOUT = 12.0
_HTTP_HEADERS = {
    "User-Agent": "MCQueQiao/2.0 (capes)",
    "Accept": "application/json",
}
_PROFILE_URL = "https://api.minecraftservices.com/minecraft/profile"
_ACTIVE_CAPE_URL = "https://api.minecraftservices.com/minecraft/profile/capes/active"
_TEXTURE2D_CAPES_DIR = Path(__file__).parent.parent / "utils" / "render" / "texture2d" / "capes"
_NONE_ALIASES = frozenset({"无", "无披风", "none", "no", "null", "nonecape"})


@dataclass
class CapeItem:
    cape_id: str
    alias: str
    display_name: str
    is_active: bool
    texture_url: str
    image: bytes | None = None


def _read_str(data: dict[object, object], key: str) -> str | None:
    if key not in data:
        return None
    value = data[key]
    if isinstance(value, str) and value:
        return value
    return None


def _parse_json_dict(resp: httpx.Response) -> dict[object, object] | None:
    if not resp.content:
        return None
    try:
        raw = resp.json()
    except ValueError:
        return None
    if isinstance(raw, dict):
        return raw
    return None


def _safe_cape_filename(alias: str) -> str:
    safe_name = re.sub(r'[\\/*?:"<>|]', "_", alias.strip())
    if not safe_name:
        safe_name = "unknown_cape"
    return f"{safe_name}.png"


async def get_cape_texture_bytes(alias: str, texture_url: str = "") -> bytes | None:
    if alias:
        local_path = _TEXTURE2D_CAPES_DIR / _safe_cape_filename(alias)
        if local_path.is_file() and local_path.stat().st_size > 0:
            try:
                async with aiofiles.open(local_path, "rb") as fp:
                    return await fp.read()
            except OSError as exc:
                logger.warning(f"[鹊桥] 读取内置披风贴图失败: {type(exc).__name__}")

    if not texture_url:
        return None
    return await download_image(
        rewrite_texture_url(texture_url),
        allowed_hosts=get_allowed_texture_hosts(),
    )


async def fetch_owned_capes(
    mc_token: str,
    *,
    with_images: bool = True,
) -> tuple[list[CapeItem] | None, str | None]:
    try:
        async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT, headers=_HTTP_HEADERS) as client:
            resp = await client.get(
                _PROFILE_URL,
                headers={"Authorization": f"Bearer {mc_token}"},
            )
    except httpx.HTTPError as exc:
        logger.warning(f"[鹊桥] 拉取披风列表异常: {type(exc).__name__}")
        return None, "获取披风列表失败，请稍后重试"

    if resp.status_code == 401:
        return None, "登录已失效，请重新发送 mc登录"

    data = _parse_json_dict(resp)
    if resp.status_code != 200 or data is None:
        err_msg = _read_str(data, "errorMessage") if data is not None else None
        logger.warning(f"[鹊桥] 拉取披风列表拒绝: HTTP {resp.status_code}")
        return None, f"获取披风列表失败：{err_msg or f'HTTP {resp.status_code}'}"

    items: list[CapeItem] = []
    if "capes" in data and isinstance(data["capes"], list):
        for cape in data["capes"]:
            if not isinstance(cape, dict):
                continue
            cape_id = _read_str(cape, "id") or ""
            alias = _read_str(cape, "alias") or ""
            state = _read_str(cape, "state") or ""
            texture_url = _read_str(cape, "url") or ""
            items.append(
                CapeItem(
                    cape_id=cape_id,
                    alias=alias,
                    display_name=get_display_name(alias),
                    is_active=state.upper() == "ACTIVE",
                    texture_url=texture_url,
                )
            )

    if with_images:
        for item in items:
            item.image = await get_cape_texture_bytes(item.alias, item.texture_url)

    return items, None


def is_none_cape_name(name: str) -> bool:
    return name.strip().lower() in _NONE_ALIASES


def match_cape(capes: list[CapeItem], query: str) -> CapeItem | None:
    cleaned = query.strip()
    if not cleaned or is_none_cape_name(cleaned):
        return None
    ql = cleaned.lower()
    ql_ns = ql.replace(" ", "")

    for cape in capes:
        if cape.display_name == cleaned or cape.display_name.lower() == ql:
            return cape
    for cape in capes:
        if cape.alias.lower() == ql:
            return cape
    for cape in capes:
        if cape.alias.lower().replace(" ", "") == ql_ns or cape.display_name.lower().replace(" ", "") == ql_ns:
            return cape
    return None


async def set_active_cape(mc_token: str, cape_id: str | None) -> str | None:
    try:
        async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT, headers=_HTTP_HEADERS) as client:
            if cape_id is None:
                resp = await client.delete(
                    _ACTIVE_CAPE_URL,
                    headers={"Authorization": f"Bearer {mc_token}"},
                )
            else:
                resp = await client.put(
                    _ACTIVE_CAPE_URL,
                    headers={
                        "Authorization": f"Bearer {mc_token}",
                        "Content-Type": "application/json",
                    },
                    json={"capeId": cape_id},
                )
    except httpx.HTTPError as exc:
        logger.warning(f"[鹊桥] 切换披风异常: {type(exc).__name__}")
        return "切换披风失败，请稍后重试"

    if resp.status_code == 401:
        return "登录已失效，请重新发送 mc登录"

    if resp.status_code >= 400:
        data = _parse_json_dict(resp)
        err_msg = None
        if data is not None:
            err_msg = _read_str(data, "errorMessage") or _read_str(data, "error")
        logger.warning(f"[鹊桥] 切换披风拒绝: HTTP {resp.status_code}")
        return f"切换披风失败：{err_msg or f'HTTP {resp.status_code}'}"
    return None


def format_cape_list(player_name: str, capes: list[CapeItem]) -> str:
    lines = [f"{player_name} 的可选披风列表：", " - 无"]
    for cape in capes:
        suffix = " (应用中)" if cape.is_active else ""
        lines.append(f" - {cape.display_name}{suffix}")
    return "\n".join(lines)
