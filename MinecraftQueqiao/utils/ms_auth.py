"""微软账号认证链：Device Code -> MS Token -> XBL -> XSTS -> MC Token -> Profile。"""

import json
import time
import asyncio
from dataclasses import dataclass

import httpx

from gsuid_core.logger import logger

from .database.models import MCQQUserBind
from ..mc_config.mc_config import mc_config

_MS_DEVICE_CODE_URL = "https://login.microsoftonline.com/consumers/oauth2/v2.0/devicecode"
_MS_TOKEN_URL = "https://login.microsoftonline.com/consumers/oauth2/v2.0/token"
_XBL_AUTH_URL = "https://user.auth.xboxlive.com/user/authenticate"
_XSTS_AUTH_URL = "https://xsts.auth.xboxlive.com/xsts/authorize"
_MC_LOGIN_URL = "https://api.minecraftservices.com/authentication/login_with_xbox"
_MC_PROFILE_URL = "https://api.minecraftservices.com/minecraft/profile"
_SCOPE = "XboxLive.signin offline_access"
_TOKEN_EXPIRE_BUFFER = 300
_HTTP_TIMEOUT = 15.0
_HTTP_HEADERS = {
    "User-Agent": "MCQueQiao/2.0 (ms-login)",
    "Accept": "application/json",
}


@dataclass(frozen=True)
class DeviceCodeSession:
    device_code: str
    user_code: str
    verification_uri: str
    expires_in: int
    interval: int


@dataclass(frozen=True)
class MsTokenPayload:
    access_token: str
    refresh_token: str
    expires_in: int


@dataclass(frozen=True)
class TokenPayload:
    mc_access_token: str
    ms_refresh_token: str
    expires_at: float


@dataclass(frozen=True)
class McProfile:
    player_id: str
    player_name: str
    mc_access_token: str
    expires_in: int
    ms_refresh_token: str


def _create_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=_HTTP_TIMEOUT, headers=_HTTP_HEADERS)


def _read_str(data: dict[object, object], key: str) -> str | None:
    if key not in data:
        return None
    value = data[key]
    if isinstance(value, str) and value:
        return value
    return None


def _read_int(data: dict[object, object], key: str, default: int) -> int:
    if key not in data:
        return default
    value = data[key]
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return default


def _parse_json_dict(resp: httpx.Response) -> dict[object, object] | None:
    try:
        raw = resp.json()
    except ValueError:
        return None
    if isinstance(raw, dict):
        return raw
    return None


def dump_token_payload(profile: McProfile) -> str:
    payload = {
        "mc_access_token": profile.mc_access_token,
        "ms_refresh_token": profile.ms_refresh_token,
        "expires_at": int(time.time()) + profile.expires_in,
    }
    return json.dumps(payload, ensure_ascii=False)


def parse_token_payload(raw_token: str) -> TokenPayload | None:
    try:
        raw = json.loads(raw_token)
    except ValueError:
        return None
    if not isinstance(raw, dict):
        return None

    mc_token = _read_str(raw, "mc_access_token")
    ms_refresh = _read_str(raw, "ms_refresh_token") or ""
    if "expires_at" not in raw:
        return None
    expires_raw = raw["expires_at"]
    if isinstance(expires_raw, bool) or not isinstance(expires_raw, (int, float)):
        return None
    if mc_token is None and not ms_refresh:
        return None

    return TokenPayload(
        mc_access_token=mc_token or "",
        ms_refresh_token=ms_refresh,
        expires_at=float(expires_raw),
    )


def is_token_valid(payload: TokenPayload) -> bool:
    return bool(payload.mc_access_token) and (payload.expires_at - time.time()) > _TOKEN_EXPIRE_BUFFER


async def request_device_code(
    client_id: str,
) -> tuple[DeviceCodeSession | None, str | None]:
    try:
        async with _create_client() as client:
            resp = await client.post(
                _MS_DEVICE_CODE_URL,
                data={"client_id": client_id, "scope": _SCOPE},
            )
    except httpx.HTTPError as exc:
        logger.warning(f"[鹊桥] 请求微软设备代码失败: {type(exc).__name__}")
        return None, "请求微软设备代码失败，请稍后重试"

    data = _parse_json_dict(resp)
    if data is None:
        logger.warning(f"[鹊桥] 微软设备代码响应非 JSON: HTTP {resp.status_code}")
        return None, "微软设备代码响应异常，请稍后重试"

    if resp.status_code != 200:
        err_code = _read_str(data, "error") or f"HTTP {resp.status_code}"
        logger.warning(f"[鹊桥] 微软设备代码接口拒绝: {err_code}")
        return None, f"请求微软设备代码失败：{err_code}"

    device_code = _read_str(data, "device_code")
    user_code = _read_str(data, "user_code")
    verification_uri = (
        _read_str(data, "verification_uri")
        or _read_str(data, "verification_uri_complete")
        or "https://www.microsoft.com/link"
    )
    if device_code is None or user_code is None:
        logger.warning("[鹊桥] 微软设备代码响应缺少必要字段")
        return None, "微软设备代码响应异常，请稍后重试"

    return (
        DeviceCodeSession(
            device_code=device_code,
            user_code=user_code,
            verification_uri=verification_uri,
            expires_in=max(_read_int(data, "expires_in", 900), 1),
            interval=max(_read_int(data, "interval", 5), 1),
        ),
        None,
    )


async def poll_for_ms_token(
    client_id: str,
    device_code: str,
    interval: int,
    timeout: int,
) -> tuple[MsTokenPayload | None, str | None]:
    deadline = time.monotonic() + timeout
    wait = max(interval, 1)

    async with _create_client() as client:
        while time.monotonic() < deadline:
            await asyncio.sleep(wait)
            try:
                resp = await client.post(
                    _MS_TOKEN_URL,
                    data={
                        "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                        "device_code": device_code,
                        "client_id": client_id,
                    },
                )
            except httpx.HTTPError as exc:
                logger.warning(f"[鹊桥] 微软登录轮询网络异常: {type(exc).__name__}")
                wait = min(wait + 2, 15)
                continue

            data = _parse_json_dict(resp)
            if data is None:
                logger.warning(f"[鹊桥] 微软登录轮询响应非 JSON: HTTP {resp.status_code}")
                wait = min(wait + 2, 15)
                continue

            if resp.status_code == 200:
                access_token = _read_str(data, "access_token")
                if access_token is not None:
                    return (
                        MsTokenPayload(
                            access_token=access_token,
                            refresh_token=_read_str(data, "refresh_token") or "",
                            expires_in=max(_read_int(data, "expires_in", 3600), 1),
                        ),
                        None,
                    )

            err_code = _read_str(data, "error") or ""
            if err_code == "authorization_pending":
                continue
            if err_code == "slow_down":
                wait = min(wait + 5, 20)
                continue
            if err_code == "expired_token":
                return None, "验证代码已过期，请重新发送 mc登录"
            if err_code == "authorization_declined":
                return None, "你已拒绝本次微软登录授权"
            if err_code == "bad_verification_code":
                return None, "验证代码无效，请重新发送 mc登录"

            logger.warning(f"[鹊桥] 微软登录轮询拒绝: HTTP {resp.status_code} error={err_code or 'unknown'}")
            return None, "微软登录失败，请稍后重试"

    return None, "微软登录已超时，请重新发送 mc登录"


async def _xbox_live_auth(
    client: httpx.AsyncClient,
    ms_access_token: str,
) -> tuple[str | None, str | None, str | None]:
    try:
        resp = await client.post(
            _XBL_AUTH_URL,
            json={
                "Properties": {
                    "AuthMethod": "RPS",
                    "SiteName": "user.auth.xboxlive.com",
                    "RpsTicket": f"d={ms_access_token}",
                },
                "RelyingParty": "http://auth.xboxlive.com",
                "TokenType": "JWT",
            },
        )
    except httpx.HTTPError as exc:
        logger.warning(f"[鹊桥] Xbox Live 认证异常: {type(exc).__name__}")
        return None, None, "Xbox Live 认证失败，请稍后重试"

    data = _parse_json_dict(resp)
    if resp.status_code != 200 or data is None:
        logger.warning(f"[鹊桥] Xbox Live 认证拒绝: HTTP {resp.status_code}")
        return None, None, "Xbox Live 认证失败，请稍后重试"

    token = _read_str(data, "Token")
    uhs: str | None = None
    if "DisplayClaims" in data and isinstance(data["DisplayClaims"], dict):
        claims = data["DisplayClaims"]
        if "xui" in claims and isinstance(claims["xui"], list) and claims["xui"]:
            first = claims["xui"][0]
            if isinstance(first, dict):
                uhs = _read_str(first, "uhs")

    if token is None or uhs is None:
        logger.warning("[鹊桥] Xbox Live 认证响应缺少必要字段")
        return None, None, "Xbox Live 认证响应异常"
    return token, uhs, None


async def _xsts_authorize(
    client: httpx.AsyncClient,
    xbox_token: str,
) -> tuple[str | None, str | None]:
    try:
        resp = await client.post(
            _XSTS_AUTH_URL,
            json={
                "Properties": {
                    "SandboxId": "RETAIL",
                    "UserTokens": [xbox_token],
                },
                "RelyingParty": "rp://api.minecraftservices.com/",
                "TokenType": "JWT",
            },
        )
    except httpx.HTTPError as exc:
        logger.warning(f"[鹊桥] XSTS 授权异常: {type(exc).__name__}")
        return None, "Xbox 授权失败，请稍后重试"

    data = _parse_json_dict(resp)
    if data is None:
        logger.warning(f"[鹊桥] XSTS 授权响应非 JSON: HTTP {resp.status_code}")
        return None, "Xbox 授权失败，请稍后重试"

    if resp.status_code != 200:
        xerr = _read_int(data, "XErr", 0)
        logger.warning(f"[鹊桥] XSTS 授权拒绝: HTTP {resp.status_code} XErr={xerr}")
        if xerr == 2148916233:
            return None, "该微软账号未加入 Xbox，请先注册 Xbox 档案"
        if xerr == 2148916238:
            return None, "该账号为儿童账号，无法完成登录"
        return None, "Xbox 授权失败，请稍后重试"

    token = _read_str(data, "Token")
    if token is None:
        logger.warning("[鹊桥] XSTS 授权响应缺少必要字段")
        return None, "Xbox 授权响应异常"
    return token, None


async def _mc_login_with_xbox(
    client: httpx.AsyncClient,
    user_hash: str,
    xsts_token: str,
) -> tuple[str | None, int, str | None]:
    try:
        resp = await client.post(
            _MC_LOGIN_URL,
            json={"identityToken": f"XBL3.0 x={user_hash};{xsts_token}"},
        )
    except httpx.HTTPError as exc:
        logger.warning(f"[鹊桥] MC 登录异常: {type(exc).__name__}")
        return None, 0, "Minecraft 登录失败，请稍后重试"

    if resp.status_code != 200:
        logger.warning(f"[鹊桥] MC 登录拒绝: HTTP {resp.status_code}")
        if resp.status_code == 403:
            return (
                None,
                0,
                (
                    "Minecraft 登录被拒绝（无正版资格）\n"
                    "请确认账号拥有国际版 Java 正版，且已打开过 minecraft.net 创建角色"
                ),
            )
        return None, 0, "Minecraft 登录失败，请稍后重试"

    data = _parse_json_dict(resp)
    if data is None:
        logger.warning("[鹊桥] MC 登录响应非 JSON")
        return None, 0, "Minecraft 登录响应异常"

    token = _read_str(data, "access_token")
    if token is None:
        logger.warning("[鹊桥] MC 登录响应缺少必要字段")
        return None, 0, "Minecraft 登录响应异常"
    expires_in = max(_read_int(data, "expires_in", 86400), 1)
    return token, expires_in, None


async def _fetch_profile(
    client: httpx.AsyncClient,
    mc_access_token: str,
) -> tuple[str | None, str | None, str | None]:
    try:
        resp = await client.get(
            _MC_PROFILE_URL,
            headers={"Authorization": f"Bearer {mc_access_token}"},
        )
    except httpx.HTTPError as exc:
        logger.warning(f"[鹊桥] 拉取 MC 档案异常: {type(exc).__name__}")
        return None, None, "获取 Minecraft 档案失败，请稍后重试"

    if resp.status_code != 200:
        logger.warning(f"[鹊桥] 拉取 MC 档案拒绝: HTTP {resp.status_code}")
        return None, None, "获取 Minecraft 档案失败，请确认该账号已拥有正版 Minecraft"

    data = _parse_json_dict(resp)
    if data is None:
        logger.warning("[鹊桥] MC 档案响应非 JSON")
        return None, None, "Minecraft 档案响应异常"

    player_id = _read_str(data, "id")
    player_name = _read_str(data, "name")
    if player_id is None or player_name is None:
        logger.warning("[鹊桥] MC 档案响应缺少 id/name")
        return None, None, "Minecraft 档案响应异常"
    return player_id, player_name, None


async def authenticate_minecraft(
    ms_token: MsTokenPayload,
) -> tuple[McProfile | None, str | None]:
    async with _create_client() as client:
        xbl_token, uhs, err = await _xbox_live_auth(client, ms_token.access_token)
        if err is not None or xbl_token is None or uhs is None:
            return None, err or "Xbox Live 认证失败"

        xsts_token, err = await _xsts_authorize(client, xbl_token)
        if err is not None or xsts_token is None:
            return None, err or "Xbox 授权失败"

        mc_token, expires_in, err = await _mc_login_with_xbox(client, uhs, xsts_token)
        if err is not None or mc_token is None:
            return None, err or "Minecraft 登录失败"

        player_id, player_name, err = await _fetch_profile(client, mc_token)
        if err is not None or player_id is None or player_name is None:
            return None, err or "获取 Minecraft 档案失败"

    return (
        McProfile(
            player_id=player_id,
            player_name=player_name,
            mc_access_token=mc_token,
            expires_in=expires_in,
            ms_refresh_token=ms_token.refresh_token,
        ),
        None,
    )


def _get_ms_client_id() -> str:
    raw = mc_config.get_config("ms_client_id").data
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return ""


async def refresh_ms_token(
    client_id: str,
    refresh_token: str,
) -> tuple[MsTokenPayload | None, str | None]:
    try:
        async with _create_client() as client:
            resp = await client.post(
                _MS_TOKEN_URL,
                data={
                    "grant_type": "refresh_token",
                    "refresh_token": refresh_token,
                    "client_id": client_id,
                },
            )
    except httpx.HTTPError as exc:
        logger.warning(f"[鹊桥] 刷新微软 Token 异常: {type(exc).__name__}")
        return None, "刷新登录态失败，请稍后重试"

    data = _parse_json_dict(resp)
    if data is None:
        logger.warning(f"[鹊桥] 刷新微软 Token 响应非 JSON: HTTP {resp.status_code}")
        return None, "刷新登录态失败，请稍后重试"

    if resp.status_code != 200:
        err_code = _read_str(data, "error") or f"HTTP {resp.status_code}"
        logger.warning(f"[鹊桥] 刷新微软 Token 被拒绝: {err_code}")
        return None, "登录已失效，请重新发送 mc登录"

    access_token = _read_str(data, "access_token")
    if access_token is None:
        logger.warning("[鹊桥] 刷新微软 Token 响应缺少 access_token")
        return None, "登录已失效，请重新发送 mc登录"

    # 微软可能轮换 refresh_token，缺失时沿用旧值
    next_refresh = _read_str(data, "refresh_token") or refresh_token
    return (
        MsTokenPayload(
            access_token=access_token,
            refresh_token=next_refresh,
            expires_in=max(_read_int(data, "expires_in", 3600), 1),
        ),
        None,
    )


async def ensure_mc_token(
    client_id: str,
    payload: TokenPayload,
) -> tuple[str | None, TokenPayload | None, str | None]:
    if is_token_valid(payload):
        return payload.mc_access_token, None, None

    if not payload.ms_refresh_token:
        return None, None, "登录已失效，请重新发送 mc登录"

    ms_token, err = await refresh_ms_token(client_id, payload.ms_refresh_token)
    if err is not None or ms_token is None:
        return None, None, err or "登录已失效，请重新发送 mc登录"

    profile, err = await authenticate_minecraft(ms_token)
    if err is not None or profile is None:
        return None, None, err or "刷新 Minecraft 登录态失败"

    updated = TokenPayload(
        mc_access_token=profile.mc_access_token,
        ms_refresh_token=profile.ms_refresh_token,
        expires_at=float(int(time.time()) + profile.expires_in),
    )
    return profile.mc_access_token, updated, None


async def get_user_mc_token(user_id: str) -> tuple[str | None, str | None]:
    bind = await MCQQUserBind.get_by_user_id(user_id)
    if bind is None or not bind.token:
        return None, "你尚未登录微软账号，请先发送 mc登录"

    payload = parse_token_payload(bind.token)
    if payload is None:
        return None, "登录态异常，请重新发送 mc登录"

    client_id = _get_ms_client_id()
    if not client_id:
        return None, "未配置微软客户端 ID（ms_client_id），请联系管理员"

    token, updated, err = await ensure_mc_token(client_id, payload)
    if err is not None or token is None:
        return None, err or "登录已失效，请重新发送 mc登录"

    if updated is not None:
        serialized = json.dumps(
            {
                "mc_access_token": updated.mc_access_token,
                "ms_refresh_token": updated.ms_refresh_token,
                "expires_at": int(updated.expires_at),
            },
            ensure_ascii=False,
        )
        saved = await MCQQUserBind.update_token(user_id, serialized)
        if not saved:
            logger.warning(f"[鹊桥] 续期 Token 回写失败：user={user_id}")

    return token, None
