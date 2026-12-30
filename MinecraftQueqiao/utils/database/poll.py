"""MC 服务器定时公告数据表（mcqqpoll）。"""

from typing import Literal

from sqlmodel import Field, col, select
from sqlalchemy.ext.asyncio import AsyncSession

from gsuid_core.webconsole.mount_app import PageSchema, GsAdminModel, site
from gsuid_core.utils.database.startup import exec_list
from gsuid_core.utils.database.base_models import (
    BaseIDModel,
    with_session,
    with_read_session,
)


class MCQQPoll(BaseIDModel, table=True):
    """MC 服务器定时公告表。"""

    __table_args__ = {"extend_existing": True}

    server_bot_id: str = Field(default="", index=True, title="服务器BotID")
    name: str = Field(default="", index=True, title="公告名称")
    message: str = Field(default="", title="公告内容")
    interval_seconds: int = Field(default=3600, title="间隔秒数")
    schedule_rule: str = Field(default="", title="调度规则")
    enabled: bool = Field(default=True, title="启用状态")

    @classmethod
    @with_read_session
    async def get_by_server_and_name(
        cls,
        session: AsyncSession,
        server_bot_id: str,
        name: str,
    ) -> "MCQQPoll | None":
        stmt = select(cls).where(col(cls.server_bot_id) == server_bot_id, col(cls.name) == name).order_by(col(cls.id))
        return (await session.execute(stmt)).scalars().first()

    @classmethod
    @with_read_session
    async def list_by_server(
        cls,
        session: AsyncSession,
        server_bot_id: str,
    ) -> "list[MCQQPoll]":
        stmt = select(cls).where(col(cls.server_bot_id) == server_bot_id).order_by(col(cls.id))
        return list((await session.execute(stmt)).scalars().all())

    @classmethod
    @with_read_session
    async def list_enabled(
        cls,
        session: AsyncSession,
    ) -> "list[MCQQPoll]":
        stmt = select(cls).where(col(cls.enabled).is_(True)).order_by(col(cls.id))
        return list((await session.execute(stmt)).scalars().all())

    @classmethod
    @with_session
    async def upsert_poll(
        cls,
        session: AsyncSession,
        server_bot_id: str,
        name: str,
        message: str,
        interval_seconds: int = 3600,
        enabled: bool = True,
        schedule_rule: str = "",
    ) -> Literal["created", "updated"]:
        stmt = select(cls).where(col(cls.server_bot_id) == server_bot_id, col(cls.name) == name).order_by(col(cls.id))
        rows = list((await session.execute(stmt)).scalars().all())
        if rows:
            target = rows[0]
            target.message = message
            target.interval_seconds = interval_seconds
            target.schedule_rule = schedule_rule
            target.enabled = enabled
            session.add(target)
            for duplicate in rows[1:]:
                await session.delete(duplicate)
            return "updated"

        session.add(
            cls(
                server_bot_id=server_bot_id,
                name=name,
                message=message,
                interval_seconds=interval_seconds,
                schedule_rule=schedule_rule,
                enabled=enabled,
            )
        )
        return "created"

    @classmethod
    @with_session
    async def set_enabled(
        cls,
        session: AsyncSession,
        server_bot_id: str,
        name: str,
        enabled: bool,
    ) -> bool:
        stmt = select(cls).where(col(cls.server_bot_id) == server_bot_id, col(cls.name) == name).order_by(col(cls.id))
        rows = list((await session.execute(stmt)).scalars().all())
        if not rows:
            return False
        target = rows[0]
        target.enabled = enabled
        session.add(target)
        for duplicate in rows[1:]:
            await session.delete(duplicate)
        return True

    @classmethod
    @with_session
    async def delete_poll(
        cls,
        session: AsyncSession,
        server_bot_id: str,
        name: str,
    ) -> bool:
        stmt = select(cls).where(col(cls.server_bot_id) == server_bot_id, col(cls.name) == name).order_by(col(cls.id))
        rows = list((await session.execute(stmt)).scalars().all())
        if not rows:
            return False
        for row in rows:
            await session.delete(row)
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
        for row in rows:
            await session.delete(row)
        return len(rows)


@site.register_admin
class MCQQPollAdmin(GsAdminModel):
    pk_name = "id"
    page_schema = PageSchema(label="定时公告表", icon="fa fa-clock-o")
    model = MCQQPoll


exec_list.append("ALTER TABLE mcqqpoll ADD COLUMN schedule_rule TEXT DEFAULT ''")
