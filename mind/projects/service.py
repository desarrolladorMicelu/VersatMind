"""Acceso, roles y política de fuentes de los proyectos."""
from __future__ import annotations

from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from mind.auth.data_policy import SourcePolicy
from mind.db.models import (
    DataSource,
    Membership,
    PortalUser,
    Project,
    ProjectMember,
    ProjectSource,
    Role,
)

PROJECT_ROLES = frozenset({"owner", "editor", "viewer"})


@dataclass(frozen=True)
class ProjectAccess:
    project: Project
    member: ProjectMember
    portal_user: PortalUser

    @property
    def role(self) -> str:
        return self.member.role

    @property
    def can_manage(self) -> bool:
        return self.role == "owner"

    @property
    def can_chat(self) -> bool:
        return self.role in ("owner", "editor")


def portal_user_id(auth: dict) -> int:
    if auth.get("role") != "portal_user":
        raise HTTPException(
            status_code=403,
            detail="Los proyectos están disponibles para usuarios de portal.",
        )
    portal_id = int(auth.get("portal_user_id") or 0)
    if not portal_id:
        raise HTTPException(status_code=401, detail="Token sin usuario de portal")
    return portal_id


async def active_tenant_membership(
    session: AsyncSession, portal_id: int, tenant_id: int
) -> Membership:
    row = (await session.execute(
        select(Membership)
        .join(PortalUser, PortalUser.id == Membership.portal_user_id)
        .where(
            Membership.portal_user_id == portal_id,
            Membership.tenant_id == tenant_id,
            Membership.is_active.is_(True),
            PortalUser.is_active.is_(True),
        )
    )).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=403, detail="No tienes acceso a esa tienda")
    return row


async def get_project_access(
    session: AsyncSession,
    auth: dict,
    project_id: int,
    tenant_id: int,
) -> ProjectAccess:
    portal_id = portal_user_id(auth)
    await active_tenant_membership(session, portal_id, tenant_id)
    project = (await session.execute(
        select(Project).where(
            Project.id == project_id,
            Project.tenant_id == tenant_id,
            Project.status == "active",
        )
    )).scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    member = (await session.execute(
        select(ProjectMember).where(
            ProjectMember.project_id == project.id,
            ProjectMember.portal_user_id == portal_id,
        )
    )).scalar_one_or_none()
    if member is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    portal = await session.get(PortalUser, portal_id)
    if portal is None or not portal.is_active:
        raise HTTPException(status_code=401, detail="Cuenta desactivada")
    return ProjectAccess(project=project, member=member, portal_user=portal)


async def get_member(
    session: AsyncSession, project_id: int, portal_id: int
) -> ProjectMember | None:
    return (await session.execute(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.portal_user_id == portal_id,
        )
    )).scalar_one_or_none()


async def project_source_rows(
    session: AsyncSession, project_id: int
) -> list[tuple[ProjectSource, DataSource]]:
    return list((await session.execute(
        select(ProjectSource, DataSource)
        .join(DataSource, DataSource.id == ProjectSource.data_source_id)
        .where(ProjectSource.project_id == project_id)
        .order_by(DataSource.display_name.asc())
    )).all())


def _specific_group_keys(policy: SourcePolicy, group: str) -> frozenset[str]:
    return frozenset(k for k in policy.allowed if k.startswith(f"{group}:"))


def _intersect_key(key: str, policy: SourcePolicy) -> set[str]:
    """Devuelve las claves efectivas de una fuente de proyecto."""
    if not key:
        return set()
    if not policy.restricted:
        return {key}

    parts = key.split(":")
    # Fuente genérica de base de datos: db:<alias>.
    if len(parts) == 2 and parts[0] == "db":
        if policy.allows(key):
            return {key}
        return set(_specific_group_keys(policy, key))

    # Fuente genérica principal (external_db / ofima / sheets / excel / ...).
    if len(parts) == 1:
        if policy.allows(key):
            return {key}
        return set(_specific_group_keys(policy, key))

    # Tabla de una base adicional: el rol puede permitir toda la base
    # (db:<alias>) o solo esa tabla.
    if len(parts) == 3 and parts[0] == "db":
        if policy.allows(key) or policy.allows(f"db:{parts[1]}"):
            return {key}
        return set()

    # Fuente concreta: basta con que el rol permita la clave o su grupo.
    if policy.allows(key):
        return {key}
    return set()


def intersect_policy(project_keys: list[str], user_policy: SourcePolicy) -> SourcePolicy:
    """
    Techo del proyecto ∩ permisos del rol.

    Un proyecto sin fuentes produce una política vacía: el agente no recibe
    herramientas de datos externos.
    """
    allowed: set[str] = set()
    for key in dict.fromkeys(project_keys):
        allowed.update(_intersect_key(key, user_policy))
    return SourcePolicy(restricted=True, allowed=frozenset(allowed))


async def effective_project_policy(
    session: AsyncSession,
    project_id: int,
    user_policy: SourcePolicy,
) -> SourcePolicy:
    rows = await project_source_rows(session, project_id)
    keys = [source.source_key for _link, source in rows if source.is_active]
    return intersect_policy(keys, user_policy)


async def available_members(
    session: AsyncSession, tenant_id: int, project_id: int
) -> list[dict]:
    members = (await session.execute(
        select(ProjectMember.portal_user_id).where(
            ProjectMember.project_id == project_id
        )
    )).scalars().all()
    excluded = {int(x) for x in members}
    rows = (await session.execute(
        select(PortalUser, Membership, Role)
        .join(Membership, Membership.portal_user_id == PortalUser.id)
        .join(Role, Role.id == Membership.role_id)
        .where(
            Membership.tenant_id == tenant_id,
            Membership.is_active.is_(True),
            PortalUser.is_active.is_(True),
        )
        .order_by(PortalUser.full_name.asc().nulls_last(), PortalUser.username.asc())
    )).all()
    return [
        {
            "id": portal.id,
            "username": portal.username,
            "full_name": portal.full_name,
            "role_name": role.name,
        }
        for portal, _membership, role in rows
        if portal.id not in excluded
    ]


async def available_sources(
    session: AsyncSession, tenant_id: int, project_id: int
) -> list[dict]:
    linked = (await session.execute(
        select(ProjectSource.data_source_id).where(
            ProjectSource.project_id == project_id
        )
    )).scalars().all()
    excluded = {int(x) for x in linked}
    rows = (await session.execute(
        select(DataSource)
        .where(
            DataSource.tenant_id == tenant_id,
            DataSource.is_active.is_(True),
        )
        .order_by(DataSource.display_name.asc())
    )).scalars().all()
    return [
        {
            "id": source.id,
            "kind": source.kind,
            "source_key": source.source_key,
            "display_name": source.display_name,
        }
        for source in rows
        if source.id not in excluded
    ]
