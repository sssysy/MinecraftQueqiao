"""群聊与 MC 服务器绑定数据表（mcqqbind）。"""

from typing import Literal
from dataclasses import dataclass

from sqlmodel import Field, col, select
from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession

from gsuid_core.webconsole.mount_app import PageSchema, GsAdminModel, site
from gsuid_core.utils.database.base_models import (
    BaseIDModel,
    with_session,
    with_read_session,
)


@dataclass(frozen=True)
class GroupBindResult:
    status: Literal["created", "exists", "updated"]


class MCQQBind(BaseIDModel, table=True):
    """群聊与 MC 服务器绑定表。"""

    __table_args__ = {"extend_existing": True}

    group_id: str = Field(default="", index=True, title="群ID")
    qq_bot_id: str = Field(default="", index=True, title="QQ机器人ID")
    server_bot_id: str = Field(default="", index=True, title="服务器BotID")
    is_default: bool = Field(default=False, title="主服务器")

    @classmethod
    @with_read_session
    async def get_by_group(
        cls,
        session: AsyncSession,
        group_id: str,
        qq_bot_id: str = "",
    ) -> "list[MCQQBind]":
        stmt = select(cls).where(col(cls.group_id) == group_id, col(cls.qq_bot_id) == qq_bot_id).order_by(col(cls.id))
        return list((await session.execute(stmt)).scalars().all())

    @classmethod
    @with_read_session
    async def get_default_for_group(
        cls,
        session: AsyncSession,
        group_id: str,
        qq_bot_id: str = "",
    ) -> "MCQQBind | None":
        stmt = (
            select(cls)
            .where(
                col(cls.group_id) == group_id,
                col(cls.qq_bot_id) == qq_bot_id,
                col(cls.is_default).is_(True),
            )
            .order_by(col(cls.id))
        )
        return (await session.execute(stmt)).scalars().first()

    @classmethod
    @with_read_session
    async def get_groups_by_server(
        cls,
        session: AsyncSession,
        server_bot_id: str,
    ) -> "list[MCQQBind]":
        stmt = select(cls).where(col(cls.server_bot_id) == server_bot_id).order_by(col(cls.id))
        return list((await session.execute(stmt)).scalars().all())

    @classmethod
    @with_session
    async def bind_group(
        cls,
        session: AsyncSession,
        group_id: str,
        server_bot_id: str,
        qq_bot_id: str = "",
        *,
        set_default: bool = False,
    ) -> GroupBindResult:
        stmt = select(cls).where(col(cls.group_id) == group_id, col(cls.qq_bot_id) == qq_bot_id).order_by(col(cls.id))
        rows = list((await session.execute(stmt)).scalars().all())
        matched = [row for row in rows if row.server_bot_id == server_bot_id]
        others = [row for row in rows if row.server_bot_id != server_bot_id]

        if matched:
            target = matched[0]
            for duplicate in matched[1:]:
                await session.delete(duplicate)
            if not set_default:
                return GroupBindResult(status="exists")
            changed = not target.is_default
            target.is_default = True
            session.add(target)
            for other in others:
                if other.is_default:
                    other.is_default = False
                    session.add(other)
                    changed = True
            return GroupBindResult(status="updated" if changed else "exists")

        make_default = set_default or not rows
        if make_default:
            for other in others:
                if other.is_default:
                    other.is_default = False
                    session.add(other)

        session.add(cls(group_id=group_id, qq_bot_id=qq_bot_id, server_bot_id=server_bot_id, is_default=make_default))
        return GroupBindResult(status="created")

    @classmethod
    @with_session
    async def unbind_group(
        cls,
        session: AsyncSession,
        group_id: str,
        server_bot_id: str,
        qq_bot_id: str = "",
    ) -> bool:
        stmt = select(cls).where(col(cls.group_id) == group_id, col(cls.qq_bot_id) == qq_bot_id).order_by(col(cls.id))
        rows = list((await session.execute(stmt)).scalars().all())
        matched = [row for row in rows if row.server_bot_id == server_bot_id]
        remaining = [row for row in rows if row.server_bot_id != server_bot_id]
        if not matched:
            return False

        removed_default = any(row.is_default for row in matched)
        for row in matched:
            await session.delete(row)

        if removed_default and remaining and not any(row.is_default for row in remaining):
            remaining[0].is_default = True
            session.add(remaining[0])
        return True

    @classmethod
    @with_session
    async def set_default(
        cls,
        session: AsyncSession,
        group_id: str,
        server_bot_id: str,
        qq_bot_id: str = "",
    ) -> bool:
        stmt = select(cls).where(col(cls.group_id) == group_id, col(cls.qq_bot_id) == qq_bot_id).order_by(col(cls.id))
        rows = list((await session.execute(stmt)).scalars().all())
        matched = [row for row in rows if row.server_bot_id == server_bot_id]
        if not matched:
            return False

        target = matched[0]
        target.is_default = True
        session.add(target)
        for duplicate in matched[1:]:
            await session.delete(duplicate)
        for other in rows:
            if other.server_bot_id != server_bot_id and other.is_default:
                other.is_default = False
                session.add(other)
        return True

    @classmethod
    @with_session
    async def delete_by_server(
        cls,
        session: AsyncSession,
        server_bot_id: str,
    ) -> int:
        stmt = select(cls).where(col(cls.server_bot_id) == server_bot_id).order_by(col(cls.id))
        rows = list((await session.execute(stmt)).scalars().all())
        if not rows:
            return 0

        affected: set[tuple[str, str]] = {(row.group_id, row.qq_bot_id) for row in rows if row.is_default}
        for row in rows:
            await session.delete(row)

        # 若被删服务器曾为某群默认服，自动顺延最早的剩余绑定
        for group_id, qq_bot_id in affected:
            rem_stmt = (
                select(cls)
                .where(
                    col(cls.group_id) == group_id,
                    col(cls.qq_bot_id) == qq_bot_id,
                    col(cls.server_bot_id) != server_bot_id,
                )
                .order_by(col(cls.id))
            )
            remaining = list((await session.execute(rem_stmt)).scalars().all())
            if remaining and not any(item.is_default for item in remaining):
                remaining[0].is_default = True
                session.add(remaining[0])
        return len(rows)

    @classmethod
    @with_read_session
    async def list_all(
        cls,
        session: AsyncSession,
    ) -> "list[MCQQBind]":
        return list((await session.execute(select(cls).order_by(col(cls.id)))).scalars().all())

    @classmethod
    @with_read_session
    async def count_all(cls, session: AsyncSession) -> int:
        stmt = select(func.count(col(cls.id)))
        return int((await session.execute(stmt)).scalar_one())


@site.register_admin
class MCQQBindAdmin(GsAdminModel):
    pk_name = "id"
    page_schema = PageSchema(label="群服绑定表", icon="fa fa-link")
    model = MCQQBind
