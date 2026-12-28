"""MinecraftQueqiao 业务数据模型定义。"""

from typing import Literal
from dataclasses import dataclass

from sqlmodel import Field, col, select
from sqlalchemy import or_, func
from sqlalchemy.ext.asyncio import AsyncSession

from gsuid_core.webconsole.mount_app import PageSchema, GsAdminModel, site
from gsuid_core.utils.database.startup import exec_list
from gsuid_core.utils.database.base_models import (
    BaseIDModel,
    with_session,
    with_read_session,
)

# 兼容旧库：SQLite 下无 __tablename__ 的 mcqquserbind 与旧 MCQQUserBind 同表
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


class MCQQUserBind(BaseIDModel, table=True):
    """玩家绑定表（全局 user_id 唯一，兼容旧版字段）。"""

    __table_args__ = {"extend_existing": True}

    user_id: str = Field(default="", index=True, title="用户ID")
    player_name: str = Field(default="", index=True, title="MC游戏ID")
    bot_id: str = Field(default="", title="平台")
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
        result = await session.execute(stmt)
        return result.scalars().first()

    @classmethod
    @with_read_session
    async def get_by_player_name(
        cls,
        session: AsyncSession,
        player_name: str,
    ) -> "MCQQUserBind | None":
        stmt = select(cls).where(func.lower(col(cls.player_name)) == player_name.lower()).order_by(col(cls.id))
        result = await session.execute(stmt)
        return result.scalars().first()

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
        conflict_result = await session.execute(conflict_stmt)
        for row in conflict_result.scalars().all():
            if row.user_id != user_id:
                return BindPlayerResult(
                    status="conflict",
                    previous_player_name=None,
                    cleared_login=False,
                )

        existing_stmt = select(cls).where(col(cls.user_id) == user_id).order_by(col(cls.id))
        existing_result = await session.execute(existing_stmt)
        existing_rows = list(existing_result.scalars().all())

        if existing_rows:
            target = existing_rows[0]
            old_name = target.player_name
            cleared_login = bool(target.token)
            target.player_name = player_name
            target.bot_id = bot_id
            target.player_uuid = ""
            target.token = ""
            session.add(target)
            for duplicate in existing_rows[1:]:
                await session.delete(duplicate)
            return BindPlayerResult(
                status="updated",
                previous_player_name=old_name,
                cleared_login=cleared_login,
            )

        session.add(
            cls(
                user_id=user_id,
                player_name=player_name,
                bot_id=bot_id,
                player_uuid="",
                token="",
            )
        )
        return BindPlayerResult(
            status="created",
            previous_player_name=None,
            cleared_login=False,
        )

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
        if player_uuid:
            stmt = (
                select(cls)
                .where(
                    or_(
                        col(cls.user_id) == user_id,
                        name_cond,
                        col(cls.player_uuid) == player_uuid,
                    )
                )
                .order_by(col(cls.id))
            )
        else:
            stmt = select(cls).where(or_(col(cls.user_id) == user_id, name_cond)).order_by(col(cls.id))

        result = await session.execute(stmt)
        matched_rows = list(result.scalars().all())

        own_rows: list[MCQQUserBind] = []
        overwritten: list[OverwrittenBind] = []
        for row in matched_rows:
            if row.user_id == user_id:
                own_rows.append(row)
            else:
                overwritten.append(
                    OverwrittenBind(
                        user_id=row.user_id,
                        player_name=row.player_name,
                        had_login=bool(row.token),
                    )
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
            return LoginUpsertResult(
                previous_player_name=old_name,
                overwritten_users=overwritten,
            )

        session.add(
            cls(
                user_id=user_id,
                player_name=player_name,
                player_uuid=player_uuid,
                bot_id=bot_id,
                token=token,
            )
        )
        return LoginUpsertResult(
            previous_player_name=None,
            overwritten_users=overwritten,
        )

    @classmethod
    @with_session
    async def clear_token(
        cls,
        session: AsyncSession,
        user_id: str,
    ) -> LogoutResult:
        stmt = select(cls).where(col(cls.user_id) == user_id).order_by(col(cls.id))
        result = await session.execute(stmt)
        rows = list(result.scalars().all())
        if not rows:
            return LogoutResult(status="not_bound", player_name=None)

        player_name = rows[0].player_name
        has_token = any(bool(row.token) for row in rows)
        if not has_token:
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
        result = await session.execute(stmt)
        rows = list(result.scalars().all())
        if not rows:
            return False

        target = rows[0]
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
        result = await session.execute(stmt)
        rows = list(result.scalars().all())
        if not rows:
            return None

        old_name = rows[0].player_name
        for row in rows:
            await session.delete(row)
        return old_name


@site.register_admin
class MCQQUserBindAdmin(GsAdminModel):
    pk_name = "id"
    page_schema = PageSchema(
        label="玩家绑定表",
        icon="fa fa-user",
    )
    model = MCQQUserBind
