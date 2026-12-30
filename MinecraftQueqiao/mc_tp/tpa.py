"""纯内存 TPA 传送请求状态机（零 I/O、零 GsCore 依赖）。"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class TpaRequest:
    server_bot_id: str
    requester: str
    target: str
    created_at: float
    expires_at: float
    requester_uuid: str | None = None
    target_uuid: str | None = None


def _player_key(name: str, uuid: str | None) -> str:
    if uuid is not None and uuid.strip():
        return uuid.strip().lower()
    return name.strip().lower()


class TpaManager:
    """按 (server_bot_id, target_key) 索引的待处理 TPA 请求表（UUID 优先）。"""

    def __init__(self) -> None:
        self._pending: dict[tuple[str, str], TpaRequest] = {}

    def create_request(
        self,
        server_bot_id: str,
        requester: str,
        target: str,
        ttl_seconds: float,
        *,
        requester_uuid: str | None = None,
        target_uuid: str | None = None,
        now: float | None = None,
    ) -> tuple[TpaRequest | None, str | None]:
        clean_server = server_bot_id.strip()
        clean_requester = requester.strip()
        clean_target = target.strip()
        clean_req_uuid = (
            requester_uuid.strip().lower() if requester_uuid is not None and requester_uuid.strip() else None
        )
        clean_tgt_uuid = target_uuid.strip().lower() if target_uuid is not None and target_uuid.strip() else None

        if not clean_server:
            return None, "服务器标识不能为空"
        if not clean_requester and clean_req_uuid is None:
            return None, "请求者玩家不能为空"
        if not clean_target and clean_tgt_uuid is None:
            return None, "目标玩家不能为空"
        req_key = _player_key(clean_requester, clean_req_uuid)
        tgt_key = _player_key(clean_target, clean_tgt_uuid)
        if req_key == tgt_key:
            return None, "不能向自己发送传送请求"
        if isinstance(ttl_seconds, bool) or not math.isfinite(ttl_seconds) or ttl_seconds <= 0:
            return None, "传送请求超时时间必须大于 0"

        current = time.monotonic() if now is None else now
        self.cleanup_expired(now=current)

        request = TpaRequest(
            server_bot_id=clean_server,
            requester=clean_requester,
            target=clean_target,
            created_at=current,
            expires_at=current + ttl_seconds,
            requester_uuid=clean_req_uuid,
            target_uuid=clean_tgt_uuid,
        )
        self._pending[(clean_server, tgt_key)] = request
        return request, None

    def pop_pending(
        self,
        server_bot_id: str,
        target: str,
        *,
        target_uuid: str | None = None,
        requester: str | None = None,
        requester_uuid: str | None = None,
        now: float | None = None,
    ) -> TpaRequest | None:
        current = time.monotonic() if now is None else now
        key = (server_bot_id.strip(), _player_key(target, target_uuid))
        if key not in self._pending:
            return None
        entry = self._pending[key]
        if entry.expires_at <= current:
            del self._pending[key]
            return None
        clean_req_uuid = (
            requester_uuid.strip().lower() if requester_uuid is not None and requester_uuid.strip() else None
        )
        if clean_req_uuid is not None:
            if entry.requester_uuid != clean_req_uuid:
                return None
        elif requester is not None and entry.requester.lower() != requester.strip().lower():
            return None
        return self._pending.pop(key)

    def cleanup_expired(self, *, now: float | None = None) -> int:
        current = time.monotonic() if now is None else now
        expired_keys = [key for key, entry in self._pending.items() if entry.expires_at <= current]
        for key in expired_keys:
            del self._pending[key]
        return len(expired_keys)

    def clear(self) -> None:
        self._pending.clear()
