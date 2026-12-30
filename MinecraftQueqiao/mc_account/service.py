"""玩家头像、皮肤读取、换肤与重置皮肤业务服务。"""

import base64
from io import BytesIO
from typing import Literal

import httpx
from PIL import Image, UnidentifiedImageError

from gsuid_core.logger import logger
from gsuid_core.models import Event
from gsuid_core.utils.database.models import CoreUser

from ..utils.arg_parse import parse_cmd_args
from ..utils.downloader import download_image, validate_http_url
from ..utils.mojang_api import (
    fetch_skin_texture,
    fetch_player_avatar,
    resolve_player_uuid,
)
from ..utils.user_select import extract_at_user_ids, normalize_player_uuid
from ..mc_config.mc_config import get_bool_config
from ..utils.adapter_bridge import list_adapter_servers
from ..utils.database.user_bind import MCQQUserBind
from ..utils.database.group_bind import MCQQBind

SkinVariant = Literal["classic", "slim"]

_AVATAR_SIZE = 256
_SKINS_URL = "https://api.minecraftservices.com/minecraft/profile/skins"
_ACTIVE_SKIN_URL = "https://api.minecraftservices.com/minecraft/profile/skins/active"
_HTTP_TIMEOUT = 15.0
_MAX_SKIN_BYTES = 256 * 1024
_HTTP_HEADERS = {
    "User-Agent": "MCQueQiao/2.0 (account)",
    "Accept": "application/json",
}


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


async def resolve_target_player_name(
    ev: Event,
    *,
    cmd_usage: str,
) -> tuple[str | None, str | None]:
    """解析查询目标：空参查本人绑定，@用户查对方绑定（受配置控制），单参直查正版名。"""
    allow_at = get_bool_config("at_query_account_enabled")
    at_users = extract_at_user_ids(ev) if allow_at else []
    tokens, parse_err = parse_cmd_args(ev.text)
    if parse_err is not None or tokens is None:
        return None, f"{parse_err or '参数解析失败'}\n{cmd_usage}"

    if at_users:
        if tokens:
            return None, f"参数传递错误\n{cmd_usage}"
        bind = await MCQQUserBind.get_by_user_id(at_users[0])
        if bind is None or not bind.player_name:
            return None, "未找到绑定，请先 mc绑定 <游戏名>"
        return bind.player_name, None

    if not tokens:
        bind = await MCQQUserBind.get_by_user_id(ev.user_id)
        if bind is None or not bind.player_name:
            return None, "你尚未绑定游戏名，请先 mc绑定 <游戏名>"
        return bind.player_name, None

    if len(tokens) == 1:
        player_name = tokens[0].strip()
        if not player_name:
            return None, f"参数传递错误\n{cmd_usage}"
        return player_name, None

    return None, f"参数传递错误\n{cmd_usage}"


async def fetch_avatar_png(player_name: str) -> tuple[bytes | None, str | None]:
    content = await fetch_player_avatar(player_name)
    if content is None:
        return None, f"获取头像失败：{player_name}\n请确认玩家名是否为正版名，或稍后重试"

    try:
        with Image.open(BytesIO(content)) as opened:
            img = opened.convert("RGBA")
        if img.size != (_AVATAR_SIZE, _AVATAR_SIZE):
            img = img.resize((_AVATAR_SIZE, _AVATAR_SIZE), Image.Resampling.NEAREST)
        buf = BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue(), None
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        logger.warning(f"[鹊桥] 头像处理失败({player_name}): {type(exc).__name__}")
        return None, f"头像图片处理失败：{player_name}"


async def fetch_skin_png(player_name: str) -> tuple[bytes | None, str | None]:
    content = await fetch_skin_texture(player_name)
    if content is None:
        return None, f"获取皮肤失败：{player_name}\n请确认玩家名是否为正版名，或稍后重试"

    # 仅校验 PNG 合法性，保留原字节以便直接导入游戏
    try:
        with Image.open(BytesIO(content)) as opened:
            opened.verify()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        logger.warning(f"[鹊桥] 皮肤图片无效({player_name}): {type(exc).__name__}")
        return None, f"皮肤图片无效：{player_name}"
    return content, None


def validate_skin_png(skin_bytes: bytes) -> str | None:
    if not skin_bytes:
        return "皮肤图片为空"
    if len(skin_bytes) > _MAX_SKIN_BYTES:
        return "皮肤文件过大，请上传 64x64 或 64x32 的 PNG 皮肤"
    try:
        with Image.open(BytesIO(skin_bytes)) as opened:
            fmt = opened.format
            size = opened.size
    except (UnidentifiedImageError, OSError, ValueError):
        return "皮肤文件不是有效的图片（仅支持 PNG）"

    if fmt != "PNG":
        return "皮肤图片必须为 PNG 格式（若群聊压缩了图片，请改用文件发送或提供直链 URL）"
    if size not in {(64, 64), (64, 32)}:
        return f"皮肤尺寸必须为 64x64 或 64x32（当前为 {size[0]}x{size[1]}）"
    return None


def _decode_base64_payload(raw: str) -> bytes | None:
    cleaned = raw.strip()
    if cleaned.startswith("base64://"):
        cleaned = cleaned[len("base64://") :]
    elif cleaned.startswith("data:") and ";base64," in cleaned:
        cleaned = cleaned.split(";base64,", 1)[1]
    if not cleaned:
        return None
    try:
        return base64.b64decode(cleaned, validate=False)
    except ValueError:
        return None


async def extract_attached_skin_bytes(ev: Event) -> tuple[bytes | None, str | None]:
    if ev.file:
        if ev.file_type == "base64":
            data = _decode_base64_payload(ev.file)
            if data is None:
                return None, "解析皮肤文件失败"
            return data, None
        if ev.file_type == "url":
            data = await download_image(ev.file, use_cache=False, max_bytes=_MAX_SKIN_BYTES)
            if data is None:
                return None, "下载皮肤文件失败，请确认文件链接有效"
            return data, None

    if ev.image:
        if ev.image.startswith("base64://") or ev.image.startswith("data:"):
            data = _decode_base64_payload(ev.image)
            if data is None:
                return None, "解析皮肤图片失败"
            return data, None
        if ev.image.startswith("http://") or ev.image.startswith("https://"):
            data = await download_image(ev.image, use_cache=False, max_bytes=_MAX_SKIN_BYTES)
            if data is None:
                return None, "下载皮肤图片失败，请稍后重试"
            return data, None

    return None, None


def _format_skin_error(resp: httpx.Response, action: str) -> str:
    if resp.status_code == 401:
        return "登录已失效，请重新发送 mc登录"
    data = _parse_json_dict(resp)
    err_msg = None
    if data is not None:
        err_msg = _read_str(data, "errorMessage") or _read_str(data, "error")
    logger.warning(f"[鹊桥] {action}拒绝: HTTP {resp.status_code}")
    return f"{action}失败：{err_msg or f'HTTP {resp.status_code}'}"


async def upload_skin_by_url(mc_token: str, url: str, variant: SkinVariant) -> str | None:
    safe_url = validate_http_url(url)
    if safe_url is None:
        return "皮肤图片 URL 无效（仅支持 http/https）"
    try:
        async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT, headers=_HTTP_HEADERS) as client:
            resp = await client.post(
                _SKINS_URL,
                headers={
                    "Authorization": f"Bearer {mc_token}",
                    "Content-Type": "application/json",
                },
                json={"variant": variant, "url": safe_url},
            )
    except httpx.HTTPError as exc:
        logger.warning(f"[鹊桥] URL 换肤异常: {type(exc).__name__}")
        return "更换皮肤失败，请稍后重试"

    if resp.status_code >= 400:
        return _format_skin_error(resp, "更换皮肤")
    return None


async def upload_skin_by_bytes(mc_token: str, skin_bytes: bytes, variant: SkinVariant) -> str | None:
    err = validate_skin_png(skin_bytes)
    if err is not None:
        return err
    try:
        async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT, headers=_HTTP_HEADERS) as client:
            resp = await client.post(
                _SKINS_URL,
                headers={"Authorization": f"Bearer {mc_token}"},
                data={"variant": variant},
                files={"file": ("skin.png", skin_bytes, "image/png")},
            )
    except httpx.HTTPError as exc:
        logger.warning(f"[鹊桥] 上传换肤异常: {type(exc).__name__}")
        return "更换皮肤失败，请稍后重试"

    if resp.status_code >= 400:
        return _format_skin_error(resp, "更换皮肤")
    return None


async def reset_active_skin(mc_token: str) -> str | None:
    try:
        async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT, headers=_HTTP_HEADERS) as client:
            resp = await client.delete(
                _ACTIVE_SKIN_URL,
                headers={"Authorization": f"Bearer {mc_token}"},
            )
    except httpx.HTTPError as exc:
        logger.warning(f"[鹊桥] 重置皮肤异常: {type(exc).__name__}")
        return "重置皮肤失败，请稍后重试"

    if resp.status_code >= 400:
        return _format_skin_error(resp, "重置皮肤")
    return None


async def lookup_core_user_uuids(
    player_name: str,
    *,
    group_id: str | None,
    qq_bot_id: str,
) -> list[tuple[str, str]]:
    """仅从框架 CoreUser 表查询玩家名对应的有效 UUID（按最新记录倒序去重）。"""
    clean_name = player_name.strip()
    if not clean_name:
        return []
    target_lower = clean_name.lower()

    server_ids: list[str] = []
    if group_id:
        binds = await MCQQBind.get_by_group(group_id, qq_bot_id)
        for bind in binds:
            if bind.server_bot_id and bind.server_bot_id not in server_ids:
                server_ids.append(bind.server_bot_id)
    if not server_ids:
        servers, _ = list_adapter_servers()
        if servers is not None:
            for srv in servers:
                if srv.bot_id and srv.bot_id not in server_ids:
                    server_ids.append(srv.bot_id)
    if not server_ids:
        return []

    matched_rows: list[tuple[int, str, str]] = []
    for srv_id in server_ids:
        rows = await CoreUser.select_rows(bot_id=srv_id)
        if not rows:
            continue
        for row in rows:
            if not isinstance(row.user_name, str) or row.user_name.lower() != target_lower:
                continue
            uid = normalize_player_uuid(row.user_id)
            if uid is None:
                continue
            row_id = row.id if isinstance(row.id, int) else 0
            matched_rows.append((row_id, srv_id, uid))

    matched_rows.sort(key=lambda item: item[0], reverse=True)
    seen: set[tuple[str, str]] = set()
    results: list[tuple[str, str]] = []
    for _, srv_id, uid in matched_rows:
        pair = (srv_id, uid)
        if pair in seen:
            continue
        seen.add(pair)
        results.append(pair)
    return results


async def fetch_official_uuid(player_name: str) -> tuple[str | None, str | None]:
    clean_name = player_name.strip()
    if not clean_name:
        return None, "玩家名不能为空"
    raw_uuid = await resolve_player_uuid(clean_name)
    std_uuid = normalize_player_uuid(raw_uuid)
    if std_uuid is None:
        return None, f"未查询到正版玩家 {clean_name} 的 UUID\n请确认玩家名是否为正版名，或稍后重试"
    return std_uuid, None
