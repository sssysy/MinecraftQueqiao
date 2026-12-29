"""MC 服务器传送点数据表（mcqqwaypoint）。"""

from typing import Literal

from sqlmodel import Field, col, select
from sqlalchemy.ext.asyncio import AsyncSession

from gsuid_core.webconsole.mount_app import PageSchema, GsAdminModel, site
from gsuid_core.utils.database.base_models import (
    BaseIDModel,
    with_session,
    with_read_session,
)


class MCQQWaypoint(BaseIDModel, table=True):
    """MC 服务器传送点表。"""

    __table_args__ = {"extend_existing": True}

    server_bot_id: str = Field(default="", index=True, title="服务器BotID")
    name: str = Field(default="", index=True, title="传送点名称")
    dimension: str = Field(default="", title="维度")
    x: float = Field(default=0.0, title="X坐标")
    y: float = Field(default=0.0, title="Y坐标")
    z: float = Field(default=0.0, title="Z坐标")
    creator: str = Field(default="", title="创建者")

    @classmethod
    @with_read_session
    async def get_by_name(
        cls,
        session: AsyncSession,
        server_bot_id: str,
        name: str,
    ) -> "MCQQWaypoint | None":
        stmt = select(cls).where(col(cls.server_bot_id) == server_bot_id, col(cls.name) == name).order_by(col(cls.id))
        return (await session.execute(stmt)).scalars().first()

    @classmethod
    @with_read_session
    async def list_by_server(
        cls,
        session: AsyncSession,
        server_bot_id: str,
    ) -> "list[MCQQWaypoint]":
        stmt = select(cls).where(col(cls.server_bot_id) == server_bot_id).order_by(col(cls.id))
        return list((await session.execute(stmt)).scalars().all())

    @classmethod
    @with_session
    async def upsert_waypoint(
        cls,
        session: AsyncSession,
        server_bot_id: str,
        name: str,
        dimension: str,
        x: float,
        y: float,
        z: float,
        creator: str = "",
    ) -> Literal["created", "updated"]:
        stmt = select(cls).where(col(cls.server_bot_id) == server_bot_id, col(cls.name) == name).order_by(col(cls.id))
        rows = list((await session.execute(stmt)).scalars().all())
        if rows:
            target = rows[0]
            target.dimension = dimension
            target.x = x
            target.y = y
            target.z = z
            target.creator = creator
            session.add(target)
            for duplicate in rows[1:]:
                await session.delete(duplicate)
            return "updated"

        session.add(cls(server_bot_id=server_bot_id, name=name, dimension=dimension, x=x, y=y, z=z, creator=creator))
        return "created"

    @classmethod
    @with_session
    async def delete_waypoint(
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
class MCQQWaypointAdmin(GsAdminModel):
    pk_name = "id"
    page_schema = PageSchema(label="传送点表", icon="fa fa-map-marker")
    model = MCQQWaypoint
