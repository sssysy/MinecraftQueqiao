"""Mojang 公开档案、纹理地址校验与皮肤大头裁切工具。"""

import json
import base64
from io import BytesIO
from dataclasses import dataclass
from urllib.parse import quote, urlparse

import httpx
from PIL import Image, UnidentifiedImageError

from gsuid_core.logger import logger

from .downloader import download_image, validate_http_url
from ..mc_config.mc_config import mc_config

_FACE_BOX = (8, 8, 16, 16)
_HAT_BOX = (40, 8, 48, 16)
_HTTP_TIMEOUT = 10.0
_HTTP_HEADERS = {
    "User-Agent": "MCQueQiao/2.0 (mojang-api)",
    "Accept": "application/json",
}
_DEFAULT_API_BASE = "https://api.mojang.com"
_DEFAULT_SESSION_BASE = "https://sessionserver.mojang.com"
_DEFAULT_TEXTURE_BASE = "https://textures.minecraft.net"
PLAYER_AVATAR_SIZE = 256


@dataclass(frozen=True)
class PlayerTextures:
    uuid: str
    name: str
    skin_url: str | None
    skin_variant: str
    cape_url: str | None


def _get_base_url(key: str, default: str) -> str:
    raw = mc_config.get_config(key).data
    if isinstance(raw, str):
        validated = validate_http_url(raw.rstrip("/"))
        if validated is not None:
            return validated.rstrip("/")
    return default


def get_allowed_texture_hosts() -> frozenset[str]:
    hosts = {"textures.minecraft.net"}
    configured = _get_base_url("mojang_texture_base", _DEFAULT_TEXTURE_BASE)
    hostname = urlparse(configured).hostname
    if hostname:
        hosts.add(hostname.lower())
    return frozenset(hosts)


def rewrite_texture_url(raw_url: str) -> str:
    base = _get_base_url("mojang_texture_base", _DEFAULT_TEXTURE_BASE)
    marker = "/texture/"
    idx = raw_url.find(marker)
    if idx >= 0:
        return f"{base}{raw_url[idx:]}"
    return raw_url


def _parse_json_dict(resp: httpx.Response) -> dict[object, object] | None:
    try:
        raw = resp.json()
    except ValueError:
        return None
    if isinstance(raw, dict):
        return raw
    return None


def _read_str(data: dict[object, object], key: str) -> str | None:
    if key not in data:
        return None
    value = data[key]
    if isinstance(value, str) and value:
        return value
    return None


def _extract_textures_from_profile(
    data: dict[object, object],
    fallback_uuid: str,
) -> PlayerTextures | None:
    if "properties" not in data or not isinstance(data["properties"], list):
        return None

    player_id = _read_str(data, "id") or fallback_uuid
    player_name = _read_str(data, "name") or ""

    for prop in data["properties"]:
        if not isinstance(prop, dict):
            continue
        if _read_str(prop, "name") != "textures":
            continue
        encoded = _read_str(prop, "value")
        if encoded is None:
            continue
        try:
            decoded_raw = json.loads(base64.b64decode(encoded))
        except (ValueError, UnicodeDecodeError):
            logger.debug("[鹊桥] 解析玩家 textures Base64 失败")
            return None
        if not isinstance(decoded_raw, dict):
            return None
        if "textures" not in decoded_raw or not isinstance(decoded_raw["textures"], dict):
            return PlayerTextures(
                uuid=player_id,
                name=player_name,
                skin_url=None,
                skin_variant="classic",
                cape_url=None,
            )

        textures = decoded_raw["textures"]
        skin_url: str | None = None
        skin_variant = "classic"
        if "SKIN" in textures and isinstance(textures["SKIN"], dict):
            skin_obj = textures["SKIN"]
            raw_skin_url = _read_str(skin_obj, "url")
            if raw_skin_url is not None:
                skin_url = rewrite_texture_url(raw_skin_url)
            if "metadata" in skin_obj and isinstance(skin_obj["metadata"], dict):
                model = _read_str(skin_obj["metadata"], "model")
                if model == "slim":
                    skin_variant = "slim"

        cape_url: str | None = None
        if "CAPE" in textures and isinstance(textures["CAPE"], dict):
            raw_cape_url = _read_str(textures["CAPE"], "url")
            if raw_cape_url is not None:
                cape_url = rewrite_texture_url(raw_cape_url)

        return PlayerTextures(
            uuid=player_id,
            name=player_name,
            skin_url=skin_url,
            skin_variant=skin_variant,
            cape_url=cape_url,
        )

    return None


async def _get_json(client: httpx.AsyncClient, url: str) -> dict[object, object] | None:
    try:
        resp = await client.get(url)
    except httpx.HTTPError as exc:
        logger.debug(f"[鹊桥] Mojang 请求异常: {type(exc).__name__}")
        return None
    if resp.status_code != 200:
        logger.debug(f"[鹊桥] Mojang 请求拒绝: HTTP {resp.status_code}")
        return None
    return _parse_json_dict(resp)


async def resolve_player_uuid(player_name: str) -> str | None:
    cleaned = player_name.strip()
    if not cleaned:
        return None
    api_base = _get_base_url("mojang_api_base", _DEFAULT_API_BASE)
    url = f"{api_base}/users/profiles/minecraft/{quote(cleaned, safe='')}"
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT, headers=_HTTP_HEADERS) as client:
        data = await _get_json(client, url)
    if data is None:
        return None
    return _read_str(data, "id")


async def fetch_player_textures(uuid: str) -> PlayerTextures | None:
    cleaned = uuid.strip().replace("-", "")
    if not cleaned or not cleaned.isalnum():
        return None
    session_base = _get_base_url("mojang_session_base", _DEFAULT_SESSION_BASE)
    url = f"{session_base}/session/minecraft/profile/{quote(cleaned, safe='')}"
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT, headers=_HTTP_HEADERS) as client:
        data = await _get_json(client, url)
    if data is None:
        return None
    return _extract_textures_from_profile(data, cleaned)


async def fetch_skin_texture_by_uuid(uuid: str) -> bytes | None:
    textures = await fetch_player_textures(uuid)
    if textures is None or textures.skin_url is None:
        return None
    return await download_image(
        textures.skin_url,
        allowed_hosts=get_allowed_texture_hosts(),
    )


async def fetch_skin_texture(player_name: str) -> bytes | None:
    uuid = await resolve_player_uuid(player_name)
    if uuid is None:
        return None
    return await fetch_skin_texture_by_uuid(uuid)


def render_front_face(skin_bytes: bytes, size: int = PLAYER_AVATAR_SIZE) -> bytes | None:
    try:
        with Image.open(BytesIO(skin_bytes)) as skin:
            face = skin.crop(_FACE_BOX).convert("RGBA")
            # 64x32 旧版皮肤没有外层帽层
            if skin.height >= 64 and skin.width >= 48:
                hat = skin.crop(_HAT_BOX).convert("RGBA")
                face = Image.alpha_composite(face, hat)
            if size != face.width:
                face = face.resize((size, size), Image.Resampling.NEAREST)
            buf = BytesIO()
            face.save(buf, format="PNG")
            return buf.getvalue()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        logger.warning(f"[鹊桥] 玩家头像裁切失败: {type(exc).__name__}")
        return None


async def fetch_player_avatar_by_uuid(uuid: str) -> bytes | None:
    skin = await fetch_skin_texture_by_uuid(uuid)
    if skin is None:
        return None
    return render_front_face(skin)


async def fetch_player_avatar(player_name: str) -> bytes | None:
    skin = await fetch_skin_texture(player_name)
    if skin is None:
        return None
    return render_front_face(skin)
