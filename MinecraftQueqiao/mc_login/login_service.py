"""微软设备代码登录与登出业务服务。"""

import asyncio

from gsuid_core.bot import Bot
from gsuid_core.logger import logger
from gsuid_core.models import Event

from ..utils.ms_auth import (
    poll_for_ms_token,
    dump_token_payload,
    request_device_code,
    authenticate_minecraft,
)
from ..mc_config.mc_config import mc_config
from ..utils.database.models import MCQQUserBind

_pending_tasks: dict[str, asyncio.Task[None]] = {}


def cancel_pending_login(user_id: str) -> bool:
    """取消指定用户正在进行的微软登录轮询。"""
    if user_id not in _pending_tasks:
        return False
    task = _pending_tasks.pop(user_id)
    if not task.done():
        task.cancel()
        return True
    return False


def _get_ms_client_id() -> str:
    raw = mc_config.get_config("ms_client_id").data
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return ""


def _get_ms_login_timeout() -> int:
    raw = mc_config.get_config("ms_login_timeout").data
    if isinstance(raw, int) and not isinstance(raw, bool) and raw > 0:
        return raw
    return 900


async def _poll_and_bind(
    bot: Bot,
    user_id: str,
    bot_id: str,
    client_id: str,
    device_code: str,
    interval: int,
    timeout: int,
) -> None:
    current_task = asyncio.current_task()
    try:
        ms_token, err = await poll_for_ms_token(
            client_id=client_id,
            device_code=device_code,
            interval=interval,
            timeout=timeout,
        )
        if err is not None or ms_token is None:
            await bot.send(err or "微软登录失败，请稍后重试")
            return

        profile, err = await authenticate_minecraft(ms_token)
        if err is not None or profile is None:
            await bot.send(err or "Minecraft 登录失败，请稍后重试")
            return

        token_payload = dump_token_payload(profile)
        result = await MCQQUserBind.upsert_login(
            user_id=user_id,
            player_name=profile.player_name,
            player_uuid=profile.player_id,
            bot_id=bot_id,
            token=token_payload,
        )

        if result.overwritten_users:
            replaced_summary = ", ".join(f"{item.user_id}(login={item.had_login})" for item in result.overwritten_users)
            logger.info(
                f"[鹊桥] 微软登录覆盖旧绑定：user={user_id} player={profile.player_name} replaced=[{replaced_summary}]"
            )
        else:
            logger.info(f"[鹊桥] 微软登录成功：user={user_id} player={profile.player_name}")

        lines = [
            "微软账号登录成功！",
            f"已绑定正版角色：{profile.player_name}",
        ]
        if result.overwritten_users:
            lines.append("已按登录优先级覆盖该角色原有绑定。")
        await bot.send("\n".join(lines))
    except asyncio.CancelledError:
        logger.debug(f"[鹊桥] 已取消旧的微软登录任务：user={user_id}")
        raise
    finally:
        if user_id in _pending_tasks and _pending_tasks[user_id] is current_task:
            _pending_tasks.pop(user_id, None)


async def start_device_login(bot: Bot, ev: Event) -> None:
    """发起微软设备代码登录；重复发起时取消旧任务并覆盖。"""
    client_id = _get_ms_client_id()
    if not client_id:
        await bot.send("未配置微软客户端 ID（ms_client_id），请联系管理员")
        return

    restarted = cancel_pending_login(ev.user_id)
    configured_timeout = _get_ms_login_timeout()

    session, err = await request_device_code(client_id)
    if err is not None or session is None:
        await bot.send(err or "请求微软设备代码失败，请稍后重试")
        return

    timeout = min(configured_timeout, session.expires_in)
    header = "已取消旧任务，重新发起微软登录：" if restarted else "请在浏览器打开链接并输入验证码完成登录："
    await bot.send(
        f"{header}\n"
        f"验证地址：{session.verification_uri}\n"
        f"一次性代码：{session.user_code}\n"
        f"有效期约 {timeout} 秒，完成后将自动绑定正版角色。"
    )

    # 再次清理防止并发请求设备代码期间出现旧任务残留
    cancel_pending_login(ev.user_id)
    task = asyncio.create_task(
        _poll_and_bind(
            bot=bot,
            user_id=ev.user_id,
            bot_id=ev.bot_id,
            client_id=client_id,
            device_code=session.device_code,
            interval=session.interval,
            timeout=timeout,
        )
    )
    _pending_tasks[ev.user_id] = task


async def logout_account(user_id: str) -> str:
    """退出微软登录：仅清除 Token 并取消进行中的登录任务，保留角色绑定。"""
    cancelled = cancel_pending_login(user_id)
    result = await MCQQUserBind.clear_token(user_id)

    if result.status == "logged_out":
        logger.info(f"[鹊桥] 退出微软登录（保留绑定）：user={user_id} player={result.player_name}")
        return f"已退出微软登录（保留绑定：{result.player_name}）"
    if cancelled:
        return "已取消正在进行的微软登录"
    if result.status == "not_bound":
        return "你尚未绑定或登录微软账号"
    return "你当前尚未登录微软账号"
