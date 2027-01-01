"""玩家角色绑定与微软登录态数据表（mcqquserbind）。"""

from typing import Literal
from dataclasses import dataclass

from sqlmodel import Field, col, select
from sqlalchemy import or_, func
from sqlalchemy.ext.asyncio import AsyncSession

from gsuid_core.webconsole.mount_app import PageSchema, GsAdminModel, site
from gsuid_core.utils.database.startup import exec_list
from gsuid_core.utils.database.base_models import (
    BaseModel,
    with_session,
    with_read_session,
)

# 兼容旧库：已有 mcqquserbind 补齐正版 UUID 列
exec_list.append("ALTER TABLE mcqquserbind ADD COLUMN player_uuid TEXT DEFAULT ''")


@dataclass(frozen=True)
class BindPlayerResult:
    status: Literal["created", "updated", "conflict"]
    previous_player_name: str | None
    cleared_login: bool


@dataclass(frozen=True)
class OverwrittenBind:
    user_id: str
    player_name: str
    had_login: bool


@dataclass(frozen=True)
class LoginUpsertResult:
    previous_player_name: str | None
    overwritten_users: list[OverwrittenBind]


@dataclass(frozen=True)
class LogoutResult:
    status: Literal["not_bound", "not_logged_in", "logged_out"]
    player_name: str | None


class MCQQUserBind(BaseModel, table=True):
    """玩家绑定表（全局 user_id 唯一，兼容旧表名 mcqquserbind）。"""

    __table_args__ = {"extend_existing": True}

    bot_id: str = Field(default="", title="平台")
    user_id: str = Field(default="", index=True, title="用户ID")
    player_name: str = Field(default="", index=True, title="MC游戏ID")
    player_uuid: str = Field(default="", title="正版UUID")
    token: str = Field(default="", title="微软登录Token")

    @classmethod
    @with_read_session
    async def get_by_user_id(
        cls,
        session: AsyncSession,
        user_id: str,
    ) -> "MCQQUserBind | None":
        stmt = select(cls).where(col(cls.user_id) == user_id).order_by(col(cls.id))
        return (await session.execute(stmt)).scalars().first()

    @classmethod
    @with_read_session
    async def get_by_player_name(
        cls,
        session: AsyncSession,
        player_name: str,
    ) -> "MCQQUserBind | None":
        stmt = select(cls).where(func.lower(col(cls.player_name)) == player_name.lower()).order_by(col(cls.id))
        return (await session.execute(stmt)).scalars().first()

    @classmethod
    @with_session
    async def bind_player(
        cls,
        session: AsyncSession,
        user_id: str,
        player_name: str,
        bot_id: str,
    ) -> BindPlayerResult:
        conflict_stmt = select(cls).where(func.lower(col(cls.player_name)) == player_name.lower())
        for row in (await session.execute(conflict_stmt)).scalars().all():
            if row.user_id != user_id:
                return BindPlayerResult(status="conflict", previous_player_name=None, cleared_login=False)

        stmt = select(cls).where(col(cls.user_id) == user_id).order_by(col(cls.id))
        existing = list((await session.execute(stmt)).scalars().all())
        if existing:
            target = existing[0]
            old_name = target.player_name
            cleared_login = bool(target.token)
            target.player_name = player_name
            target.bot_id = bot_id
            target.player_uuid = ""
            target.token = ""
            session.add(target)
            for duplicate in existing[1:]:
                await session.delete(duplicate)
            return BindPlayerResult(status="updated", previous_player_name=old_name, cleared_login=cleared_login)

        session.add(cls(user_id=user_id, player_name=player_name, bot_id=bot_id, player_uuid="", token=""))
        return BindPlayerResult(status="created", previous_player_name=None, cleared_login=False)

    @classmethod
    @with_session
    async def upsert_login(
        cls,
        session: AsyncSession,
        user_id: str,
        player_name: str,
        player_uuid: str,
        bot_id: str,
        token: str,
    ) -> LoginUpsertResult:
        name_cond = func.lower(col(cls.player_name)) == player_name.lower()
        cond = (
            or_(col(cls.user_id) == user_id, name_cond, col(cls.player_uuid) == player_uuid)
            if player_uuid
            else or_(col(cls.user_id) == user_id, name_cond)
        )
        rows = list((await session.execute(select(cls).where(cond).order_by(col(cls.id)))).scalars().all())

        own_rows: list[MCQQUserBind] = []
        overwritten: list[OverwrittenBind] = []
        for row in rows:
            if row.user_id == user_id:
                own_rows.append(row)
            else:
                overwritten.append(
                    OverwrittenBind(user_id=row.user_id, player_name=row.player_name, had_login=bool(row.token))
                )
                await session.delete(row)

        if own_rows:
            target = own_rows[0]
            old_name = target.player_name
            target.player_name = player_name
            target.player_uuid = player_uuid
            target.bot_id = bot_id
            target.token = token
            session.add(target)
            for duplicate in own_rows[1:]:
                await session.delete(duplicate)
            return LoginUpsertResult(previous_player_name=old_name, overwritten_users=overwritten)

        session.add(cls(user_id=user_id, player_name=player_name, player_uuid=player_uuid, bot_id=bot_id, token=token))
        return LoginUpsertResult(previous_player_name=None, overwritten_users=overwritten)

    @classmethod
    @with_session
    async def clear_token(
        cls,
        session: AsyncSession,
        user_id: str,
    ) -> LogoutResult:
        stmt = select(cls).where(col(cls.user_id) == user_id).order_by(col(cls.id))
        rows = list((await session.execute(stmt)).scalars().all())
        if not rows:
            return LogoutResult(status="not_bound", player_name=None)

        player_name = rows[0].player_name
        if not any(bool(row.token) for row in rows):
            return LogoutResult(status="not_logged_in", player_name=player_name)

        for row in rows:
            row.token = ""
            session.add(row)
        return LogoutResult(status="logged_out", player_name=player_name)

    @classmethod
    @with_session
    async def update_token(
        cls,
        session: AsyncSession,
        user_id: str,
        token: str,
    ) -> bool:
        stmt = select(cls).where(col(cls.user_id) == user_id).order_by(col(cls.id))
        target = (await session.execute(stmt)).scalars().first()
        if target is None:
            return False
        target.token = token
        session.add(target)
        return True

    @classmethod
    @with_session
    async def delete_by_user_id(
        cls,
        session: AsyncSession,
        user_id: str,
    ) -> str | None:
        stmt = select(cls).where(col(cls.user_id) == user_id).order_by(col(cls.id))
        rows = list((await session.execute(stmt)).scalars().all())
        if not rows:
            return None
        old_name = rows[0].player_name
        for row in rows:
            await session.delete(row)
        return old_name

    @classmethod
    @with_read_session
    async def count_bound(cls, session: AsyncSession) -> int:
        stmt = select(func.count(col(cls.id)))
        return int((await session.execute(stmt)).scalar_one())

    @classmethod
    @with_read_session
    async def count_logged_in(cls, session: AsyncSession) -> int:
        stmt = select(func.count(col(cls.id))).where(col(cls.token) != "")
        return int((await session.execute(stmt)).scalar_one())


@site.register_admin
class MCQQUserBindAdmin(GsAdminModel):
    pk_name = "id"
    page_schema = PageSchema(label="玩家绑定表", icon="fa fa-user")
    model = MCQQUserBind
