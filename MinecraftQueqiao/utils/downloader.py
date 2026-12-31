"""异步图片下载与本地缓存工具，统一校验协议与 host。"""

import os
import time
import hashlib
from uuid import uuid4
from pathlib import Path
from urllib.parse import urlparse

import httpx
import aiofiles

from gsuid_core.aps import scheduler
from gsuid_core.pool import to_thread
from gsuid_core.logger import logger

from .resource.resource_path import CACHE_PATH

_IMAGE_CACHE_DIR = CACHE_PATH / "images"
_HTTP_TIMEOUT = 10.0
_MAX_IMAGE_BYTES = 5 * 1024 * 1024
_CACHE_MAX_AGE_SECONDS = 7 * 24 * 3600
_CACHE_MAX_TOTAL_BYTES = 200 * 1024 * 1024
_ALLOWED_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif"})
_HTTP_HEADERS = {
    "User-Agent": "MCQueQiao/2.0 (downloader)",
}


def validate_http_url(
    url: str,
    *,
    allowed_hosts: frozenset[str] | None = None,
) -> str | None:
    cleaned = url.strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"}:
        return None
    host = parsed.hostname
    if not host:
        return None
    if allowed_hosts is not None and host.lower() not in allowed_hosts:
        return None
    return cleaned


def _cache_path(url: str) -> Path:
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
    suffix = Path(urlparse(url).path).suffix.lower()
    if suffix not in _ALLOWED_SUFFIXES:
        suffix = ".png"
    return _IMAGE_CACHE_DIR / f"{digest}{suffix}"


async def download_image(
    url: str,
    *,
    allowed_hosts: frozenset[str] | None = None,
    use_cache: bool = True,
    max_bytes: int = _MAX_IMAGE_BYTES,
) -> bytes | None:
    safe_url = validate_http_url(url, allowed_hosts=allowed_hosts)
    if safe_url is None:
        logger.warning("[鹊桥] 拒绝下载未通过校验的图片 URL")
        return None

    cache_file = _cache_path(safe_url)
    if use_cache and cache_file.is_file() and cache_file.stat().st_size > 0:
        try:
            async with aiofiles.open(cache_file, "rb") as fp:
                return await fp.read()
        except OSError as exc:
            logger.warning(f"[鹊桥] 读取图片缓存失败: {type(exc).__name__}")

    try:
        async with httpx.AsyncClient(
            timeout=_HTTP_TIMEOUT,
            headers=_HTTP_HEADERS,
            follow_redirects=False,
        ) as client:
            resp = await client.get(safe_url)
    except httpx.HTTPError as exc:
        logger.warning(f"[鹊桥] 图片下载异常: {type(exc).__name__}")
        return None

    if resp.status_code != 200 or not resp.content:
        logger.debug(f"[鹊桥] 图片下载失败: HTTP {resp.status_code}")
        return None
    if len(resp.content) > max_bytes:
        logger.warning(f"[鹊桥] 图片超出大小上限: {len(resp.content)} bytes")
        return None

    if use_cache:
        _IMAGE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        tmp_file = _IMAGE_CACHE_DIR / f"{cache_file.name}.{uuid4().hex}.tmp"
        try:
            async with aiofiles.open(tmp_file, "wb") as fp:
                await fp.write(resp.content)
            os.replace(tmp_file, cache_file)
        except OSError as exc:
            tmp_file.unlink(missing_ok=True)
            logger.warning(f"[鹊桥] 写入图片缓存失败: {type(exc).__name__}")

    return resp.content


@to_thread
def cleanup_image_cache(
    *,
    max_age_seconds: int = _CACHE_MAX_AGE_SECONDS,
    max_total_bytes: int = _CACHE_MAX_TOTAL_BYTES,
) -> tuple[int, int]:
    """清理过期或超出总容量上限的图片缓存，返回 (删除文件数, 释放字节数)。"""
    if not _IMAGE_CACHE_DIR.is_dir():
        return 0, 0

    now = time.time()
    removed = 0
    freed = 0
    remaining: list[tuple[float, int, Path]] = []

    for entry in list(_IMAGE_CACHE_DIR.iterdir()):
        if not entry.is_file():
            continue
        try:
            stat = entry.stat()
        except OSError:
            continue
        if entry.suffix == ".tmp" or (now - stat.st_mtime) > max_age_seconds:
            try:
                entry.unlink(missing_ok=True)
                removed += 1
                freed += stat.st_size
            except OSError as exc:
                logger.warning(f"[鹊桥] 清理过期图片缓存失败: {type(exc).__name__}")
            continue
        remaining.append((stat.st_mtime, stat.st_size, entry))

    total_bytes = sum(size for _, size, _ in remaining)
    if total_bytes > max_total_bytes:
        remaining.sort(key=lambda item: item[0])
        for _mtime, size, path in remaining:
            if total_bytes <= max_total_bytes:
                break
            try:
                path.unlink(missing_ok=True)
                total_bytes -= size
                removed += 1
                freed += size
            except OSError as exc:
                logger.warning(f"[鹊桥] 淘汰超限图片缓存失败: {type(exc).__name__}")

    return removed, freed


@scheduler.scheduled_job(
    "cron",
    hour=4,
    minute=0,
    timezone="Asia/Shanghai",
    id="mcqq_image_cache_cleanup",
    replace_existing=True,
)
async def _scheduled_cleanup_image_cache() -> None:
    try:
        removed, freed = await cleanup_image_cache()
        if removed:
            logger.info(f"[鹊桥] 定时清理图片缓存完成：移除 {removed} 个文件，释放 {freed / (1024 * 1024):.2f} MB")
    except OSError as exc:
        logger.warning(f"[鹊桥] 定时清理图片缓存异常: {type(exc).__name__}")
