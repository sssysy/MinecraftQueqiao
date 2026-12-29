"""玩家角色绑定、解绑与查询业务服务。"""

from dataclasses import dataclass

from gsuid_core.logger import logger

from .login_service import cancel_pending_login
from ..utils.database.user_bind import MCQQUserBind


@dataclass(frozen=True)
class BindInfo:
    user_id: str
    player_name: str
    logged_in: bool


async def bind_player(
    target_uid: str,
    player_name: str,
    bot_id: str,
    *,
    is_for_other: bool,
) -> str:
    result = await MCQQUserBind.bind_player(
        user_id=target_uid,
        player_name=player_name,
        bot_id=bot_id,
    )
    if result.status == "conflict":
        return "该玩家已被绑定！"

    cancel_pending_login(target_uid)
    if result.status == "updated":
        logger.info(
            f"[鹊桥] 换绑：user={target_uid} {result.previous_player_name} -> {player_name} "
            f"(cleared_login={result.cleared_login})"
        )
        msg = f"更新绑定成功：{target_uid} <-> {player_name}" if is_for_other else "更新绑定成功！"
        if result.cleared_login:
            msg += "\n原微软登录信息已清除，如需使用登录态功能请重新发送 mc登录"
        return msg

    logger.info(f"[鹊桥] 角色绑定：user={target_uid} <-> {player_name}")
    if is_for_other:
        return f"绑定成功：{target_uid} <-> {player_name}"
    return "绑定成功！"


async def unbind_player(target_uid: str, *, is_for_other: bool) -> str:
    cancel_pending_login(target_uid)
    old_name = await MCQQUserBind.delete_by_user_id(target_uid)
    if old_name is None:
        return "未查找到相关绑定！"

    logger.info(f"[鹊桥] 角色解绑：user={target_uid} <-/-> {old_name}")
    if is_for_other:
        return f"解绑成功：{target_uid} <-/-> {old_name}"
    return "解绑成功！"


async def get_bind_info(target_uid: str) -> BindInfo | None:
    record = await MCQQUserBind.get_by_user_id(target_uid)
    if record is None:
        return None
    return BindInfo(
        user_id=record.user_id,
        player_name=record.player_name,
        logged_in=bool(record.token),
    )
