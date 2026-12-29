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


@dataclass(frozen=True)
class ServerUpsertResult:
    status: Literal["created", "updated", "conflict"]
    reason: str | None = None


@dataclass(frozen=True)
class GroupBindResult:
    status: Literal["created", "exists", "updated"]


class MCQQServer(BaseIDModel, table=True):
    """MC 服务器业务元数据表（不包含 WS 连接、Token 或模式配置）。"""

    __table_args__ = {"extend_existing": True}

    bot_id: str = Field(default="", index=True, unique=True, title="适配器BotID")
    display_name: str = Field(default="", index=True, title="服务器名称")
    host: str = Field(default="", title="服务器地址")
    port: int = Field(default=25565, title="服务器端口")

    @classmethod
    @with_read_session
    async def get_by_bot_id(
        cls,
        session: AsyncSession,
        bot_id: str,
    ) -> "MCQQServer | None":
        stmt = select(cls).where(col(cls.bot_id) == bot_id).order_by(col(cls.id))
        result = await session.execute(stmt)
        return result.scalars().first()

    @classmethod
    @with_read_session
    async def get_by_display_name(
        cls,
        session: AsyncSession,
        display_name: str,
    ) -> "MCQQServer | None":
        stmt = select(cls).where(func.lower(col(cls.display_name)) == display_name.lower()).order_by(col(cls.id))
        result = await session.execute(stmt)
        return result.scalars().first()

    @classmethod
    @with_read_session
    async def list_all(
        cls,
        session: AsyncSession,
    ) -> "list[MCQQServer]":
        stmt = select(cls).order_by(col(cls.id))
        result = await session.execute(stmt)
        return list(result.scalars().all())

    @classmethod
    @with_session
    async def upsert_server(
        cls,
        session: AsyncSession,
        bot_id: str,
        display_name: str,
        host: str = "",
        port: int = 25565,
    ) -> ServerUpsertResult:
        clean_bot_id = bot_id.strip()
        clean_name = display_name.strip()
        if not clean_bot_id:
            return ServerUpsertResult(status="conflict", reason="bot_id 不能为空")
        if ":" in clean_bot_id:
            return ServerUpsertResult(status="conflict", reason="bot_id 不能包含冒号")
        if not clean_name:
            return ServerUpsertResult(status="conflict", reason="服务器名称不能为空")

        conflict_stmt = (
            select(cls)
            .where(
                func.lower(col(cls.display_name)) == clean_name.lower(),
                col(cls.bot_id) != clean_bot_id,
            )
            .order_by(col(cls.id))
        )
        conflict_result = await session.execute(conflict_stmt)
        if conflict_result.scalars().first() is not None:
            return ServerUpsertResult(status="conflict", reason="服务器名称已被其他服务器使用")

        existing_stmt = select(cls).where(col(cls.bot_id) == clean_bot_id).order_by(col(cls.id))
        existing_rows = list((await session.execute(existing_stmt)).scalars().all())
        if existing_rows:
            target = existing_rows[0]
            target.display_name = clean_name
            target.host = host
            target.port = port
            session.add(target)
            for duplicate in existing_rows[1:]:
                await session.delete(duplicate)
            return ServerUpsertResult(status="updated")

        session.add(
            cls(
                bot_id=clean_bot_id,
                display_name=clean_name,
                host=host,
                port=port,
            )
        )
        return ServerUpsertResult(status="created")

    @classmethod
    @with_session
    async def delete_by_bot_id(
        cls,
        session: AsyncSession,
        bot_id: str,
    ) -> "MCQQServer | None":
        stmt = select(cls).where(col(cls.bot_id) == bot_id).order_by(col(cls.id))
        rows = list((await session.execute(stmt)).scalars().all())
        if not rows:
            return None

        target = rows[0]
        # 构造脱离会话的快照，避免提交后访问已删除 ORM 对象属性触发过期异常
        snapshot = cls(
            id=target.id,
            bot_id=target.bot_id,
            display_name=target.display_name,
            host=target.host,
            port=target.port,
        )
        for row in rows:
            await session.delete(row)
        return snapshot


class MCQQBind(BaseIDModel, table=True):
    """群聊与 MC 服务器绑定表。"""

    __table_args__ = {"extend_existing": True}

    group_id: str = Field(default="", index=True, title="群ID")
    qq_bot_id: str = Field(default="", index=True, title="QQ机器人ID")
    server_bot_id: str = Field(default="", index=True, title="服务器BotID")
    is_default: bool = Field(default=False, title="默认服务器")

    @classmethod
    @with_read_session
    async def get_by_group(
        cls,
        session: AsyncSession,
        group_id: str,
        qq_bot_id: str = "",
    ) -> "list[MCQQBind]":
        stmt = select(cls).where(col(cls.group_id) == group_id, col(cls.qq_bot_id) == qq_bot_id).order_by(col(cls.id))
        result = await session.execute(stmt)
        return list(result.scalars().all())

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
        result = await session.execute(stmt)
        return result.scalars().first()

    @classmethod
    @with_read_session
    async def get_groups_by_server(
        cls,
        session: AsyncSession,
        server_bot_id: str,
    ) -> "list[MCQQBind]":
        stmt = select(cls).where(col(cls.server_bot_id) == server_bot_id).order_by(col(cls.id))
        result = await session.execute(stmt)
        return list(result.scalars().all())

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

        matched: list[MCQQBind] = []
        others: list[MCQQBind] = []
        for row in rows:
            if row.server_bot_id == server_bot_id:
                matched.append(row)
            else:
                others.append(row)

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

        session.add(
            cls(
                group_id=group_id,
                qq_bot_id=qq_bot_id,
                server_bot_id=server_bot_id,
                is_default=make_default,
            )
        )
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

        matched: list[MCQQBind] = []
        remaining: list[MCQQBind] = []
        for row in rows:
            if row.server_bot_id == server_bot_id:
                matched.append(row)
            else:
                remaining.append(row)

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

        matched: list[MCQQBind] = []
        others: list[MCQQBind] = []
        for row in rows:
            if row.server_bot_id == server_bot_id:
                matched.append(row)
            else:
                others.append(row)

        if not matched:
            return False

        target = matched[0]
        target.is_default = True
        session.add(target)
        for duplicate in matched[1:]:
            await session.delete(duplicate)
        for other in others:
            if other.is_default:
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

        affected_default_groups: set[tuple[str, str]] = set()
        for row in rows:
            if row.is_default:
                affected_default_groups.add((row.group_id, row.qq_bot_id))
            await session.delete(row)

        # 若被删服务器曾为某群默认服，自动顺延最早的剩余绑定
        for group_id, qq_bot_id in affected_default_groups:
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
        stmt = select(cls).order_by(col(cls.id))
        result = await session.execute(stmt)
        return list(result.scalars().all())


class MCQQRconWhitelist(BaseIDModel, table=True):
    """RCON 权限白名单表（server_bot_id 为空表示全局白名单）。"""

    __table_args__ = {"extend_existing": True}

    user_id: str = Field(default="", index=True, title="用户ID")
    server_bot_id: str = Field(default="", index=True, title="服务器BotID")

    @classmethod
    @with_session
    async def add_user(
        cls,
        session: AsyncSession,
        user_id: str,
        server_bot_id: str = "",
    ) -> bool:
        stmt = (
            select(cls)
            .where(col(cls.user_id) == user_id, col(cls.server_bot_id) == server_bot_id)
            .order_by(col(cls.id))
        )
        if (await session.execute(stmt)).scalars().first() is not None:
            return False

        session.add(cls(user_id=user_id, server_bot_id=server_bot_id))
        return True

    @classmethod
    @with_session
    async def remove_user(
        cls,
        session: AsyncSession,
        user_id: str,
        server_bot_id: str = "",
    ) -> bool:
        stmt = (
            select(cls)
            .where(col(cls.user_id) == user_id, col(cls.server_bot_id) == server_bot_id)
            .order_by(col(cls.id))
        )
        rows = list((await session.execute(stmt)).scalars().all())
        if not rows:
            return False

        for row in rows:
            await session.delete(row)
        return True

    @classmethod
    @with_read_session
    async def is_whitelisted(
        cls,
        session: AsyncSession,
        user_id: str,
        server_bot_id: str = "",
    ) -> bool:
        if server_bot_id:
            server_cond = or_(col(cls.server_bot_id) == "", col(cls.server_bot_id) == server_bot_id)
        else:
            server_cond = col(cls.server_bot_id) == ""
        stmt = select(cls).where(col(cls.user_id) == user_id, server_cond).order_by(col(cls.id))
        return (await session.execute(stmt)).scalars().first() is not None

    @classmethod
    @with_read_session
    async def list_by_server(
        cls,
        session: AsyncSession,
        server_bot_id: str = "",
    ) -> "list[MCQQRconWhitelist]":
        stmt = select(cls).where(col(cls.server_bot_id) == server_bot_id).order_by(col(cls.id))
        result = await session.execute(stmt)
        return list(result.scalars().all())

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

    @classmethod
    @with_read_session
    async def list_all(
        cls,
        session: AsyncSession,
    ) -> "list[MCQQRconWhitelist]":
        stmt = select(cls).order_by(col(cls.id))
        result = await session.execute(stmt)
        return list(result.scalars().all())


class MCQQPoll(BaseIDModel, table=True):
    """MC 服务器定时公告表。"""

    __table_args__ = {"extend_existing": True}

    server_bot_id: str = Field(default="", index=True, title="服务器BotID")
    name: str = Field(default="", index=True, title="公告名称")
    message: str = Field(default="", title="公告内容")
    interval_seconds: int = Field(default=3600, title="间隔秒数")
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
        result = await session.execute(stmt)
        return result.scalars().first()

    @classmethod
    @with_read_session
    async def list_by_server(
        cls,
        session: AsyncSession,
        server_bot_id: str,
    ) -> "list[MCQQPoll]":
        stmt = select(cls).where(col(cls.server_bot_id) == server_bot_id).order_by(col(cls.id))
        result = await session.execute(stmt)
        return list(result.scalars().all())

    @classmethod
    @with_read_session
    async def list_enabled(
        cls,
        session: AsyncSession,
    ) -> "list[MCQQPoll]":
        stmt = select(cls).where(col(cls.enabled).is_(True)).order_by(col(cls.id))
        result = await session.execute(stmt)
        return list(result.scalars().all())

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
    ) -> Literal["created", "updated"]:
        stmt = select(cls).where(col(cls.server_bot_id) == server_bot_id, col(cls.name) == name).order_by(col(cls.id))
        rows = list((await session.execute(stmt)).scalars().all())
        if rows:
            target = rows[0]
            target.message = message
            target.interval_seconds = interval_seconds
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
        result = await session.execute(stmt)
        return result.scalars().first()

    @classmethod
    @with_read_session
    async def list_by_server(
        cls,
        session: AsyncSession,
        server_bot_id: str,
    ) -> "list[MCQQWaypoint]":
        stmt = select(cls).where(col(cls.server_bot_id) == server_bot_id).order_by(col(cls.id))
        result = await session.execute(stmt)
        return list(result.scalars().all())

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

        session.add(
            cls(
                server_bot_id=server_bot_id,
                name=name,
                dimension=dimension,
                x=x,
                y=y,
                z=z,
                creator=creator,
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
class MCQQServerAdmin(GsAdminModel):
    pk_name = "id"
    page_schema = PageSchema(
        label="服务器表",
        icon="fa fa-server",
    )
    model = MCQQServer


@site.register_admin
class MCQQBindAdmin(GsAdminModel):
    pk_name = "id"
    page_schema = PageSchema(
        label="群服绑定表",
        icon="fa fa-link",
    )
    model = MCQQBind


@site.register_admin
class MCQQRconWhitelistAdmin(GsAdminModel):
    pk_name = "id"
    page_schema = PageSchema(
        label="RCON白名单表",
        icon="fa fa-shield",
    )
    model = MCQQRconWhitelist


@site.register_admin
class MCQQPollAdmin(GsAdminModel):
    pk_name = "id"
    page_schema = PageSchema(
        label="定时公告表",
        icon="fa fa-clock-o",
    )
    model = MCQQPoll


@site.register_admin
class MCQQWaypointAdmin(GsAdminModel):
    pk_name = "id"
    page_schema = PageSchema(
        label="传送点表",
        icon="fa fa-map-marker",
    )
    model = MCQQWaypoint
