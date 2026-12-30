"""MC 服务器传送点数据表（mcqqwaypoint）。"""

from typing import Literal

from sqlmodel import Field, col, or_, and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from gsuid_core.webconsole.mount_app import PageSchema, GsAdminModel, site
from gsuid_core.utils.database.startup import exec_list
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
    is_global: bool = Field(default=True, index=True, title="是否全局传送点")
    owner_player: str = Field(default="", index=True, title="归属玩家")

    @classmethod
    @with_read_session
    async def get_by_name(
        cls,
        session: AsyncSession,
        server_bot_id: str,
        name: str,
        *,
        is_global: bool = True,
        owner_player: str = "",
    ) -> "MCQQWaypoint | None":
        if is_global:
            stmt = (
                select(cls)
                .where(
                    col(cls.server_bot_id) == server_bot_id,
                    col(cls.name) == name,
                    col(cls.is_global).is_(True),
                )
                .order_by(col(cls.id))
            )
        else:
            stmt = (
                select(cls)
                .where(
                    col(cls.server_bot_id) == server_bot_id,
                    col(cls.name) == name,
                    col(cls.is_global).is_(False),
                    col(cls.owner_player) == owner_player,
                )
                .order_by(col(cls.id))
            )
        return (await session.execute(stmt)).scalars().first()

    @classmethod
    @with_read_session
    async def get_accessible(
        cls,
        session: AsyncSession,
        server_bot_id: str,
        name: str,
        owner_player: str = "",
    ) -> "MCQQWaypoint | None":
        # 同名传送点优先命中玩家私有传送点，未命中再回退全局传送点。
        if owner_player:
            private_stmt = (
                select(cls)
                .where(
                    col(cls.server_bot_id) == server_bot_id,
                    col(cls.name) == name,
                    col(cls.is_global).is_(False),
                    col(cls.owner_player) == owner_player,
                )
                .order_by(col(cls.id))
            )
            private_row = (await session.execute(private_stmt)).scalars().first()
            if private_row is not None:
                return private_row

        global_stmt = (
            select(cls)
            .where(
                col(cls.server_bot_id) == server_bot_id,
                col(cls.name) == name,
                col(cls.is_global).is_(True),
            )
            .order_by(col(cls.id))
        )
        return (await session.execute(global_stmt)).scalars().first()

    @classmethod
    @with_read_session
    async def list_accessible(
        cls,
        session: AsyncSession,
        server_bot_id: str,
        owner_player: str = "",
    ) -> "list[MCQQWaypoint]":
        if owner_player:
            scope = or_(
                col(cls.is_global).is_(True),
                and_(col(cls.is_global).is_(False), col(cls.owner_player) == owner_player),
            )
        else:
            scope = col(cls.is_global).is_(True)
        stmt = (
            select(cls)
            .where(col(cls.server_bot_id) == server_bot_id, scope)
            .order_by(col(cls.is_global).desc(), col(cls.id))
        )
        return list((await session.execute(stmt)).scalars().all())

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
        *,
        is_global: bool = True,
        owner_player: str = "",
    ) -> Literal["created", "updated"]:
        scoped_owner = "" if is_global else owner_player
        if is_global:
            stmt = (
                select(cls)
                .where(
                    col(cls.server_bot_id) == server_bot_id,
                    col(cls.name) == name,
                    col(cls.is_global).is_(True),
                )
                .order_by(col(cls.id))
            )
        else:
            stmt = (
                select(cls)
                .where(
                    col(cls.server_bot_id) == server_bot_id,
                    col(cls.name) == name,
                    col(cls.is_global).is_(False),
                    col(cls.owner_player) == scoped_owner,
                )
                .order_by(col(cls.id))
            )
        rows = list((await session.execute(stmt)).scalars().all())
        if rows:
            target = rows[0]
            target.dimension = dimension
            target.x = x
            target.y = y
            target.z = z
            target.creator = creator
            target.is_global = is_global
            target.owner_player = scoped_owner
            session.add(target)
            for duplicate in rows[1:]:
                await session.delete(duplicate)
            return "updated"

        session.add(
            cls(
                server_bot_id=server_bot_id,
                name=name,
                dimension=dimension,
                x=x,
                y=y,
                z=z,
                creator=creator,
                is_global=is_global,
                owner_player=scoped_owner,
            )
        )
        return "created"

    @classmethod
    @with_session
    async def delete_waypoint(
        cls,
        session: AsyncSession,
        server_bot_id: str,
        name: str,
        *,
        is_global: bool = True,
        owner_player: str = "",
    ) -> bool:
        if is_global:
            stmt = (
                select(cls)
                .where(
                    col(cls.server_bot_id) == server_bot_id,
                    col(cls.name) == name,
                    col(cls.is_global).is_(True),
                )
                .order_by(col(cls.id))
            )
        else:
            stmt = (
                select(cls)
                .where(
                    col(cls.server_bot_id) == server_bot_id,
                    col(cls.name) == name,
                    col(cls.is_global).is_(False),
                    col(cls.owner_player) == owner_player,
                )
                .order_by(col(cls.id))
            )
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


exec_list.extend(
    [
        "ALTER TABLE mcqqwaypoint ADD COLUMN is_global INTEGER DEFAULT 1",
        "ALTER TABLE mcqqwaypoint ADD COLUMN owner_player TEXT DEFAULT ''",
    ]
)
