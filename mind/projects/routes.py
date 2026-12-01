"""API de proyectos compartidos."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from mind.admin.auth import require_chat_user
from mind.audit.logger import AuditRecord, log_interaction
from mind.db.base import get_session
from mind.db.models import (
    DataSource,
    Membership,
    PortalUser,
    Project,
    ProjectMember,
    ProjectSource,
    Role,
)
from mind.projects.service import (
    PROJECT_ROLES,
    active_tenant_membership,
    available_members,
    available_sources,
    get_member,
    get_project_access,
    portal_user_id,
    project_source_rows,
)

router = APIRouter(prefix="/api/admin/projects", tags=["projects"])

ProjectRole = Literal["owner", "editor", "viewer"]


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1_000)
    instructions: str | None = Field(default=None, max_length=8_000)


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1_000)
    instructions: str | None = Field(default=None, max_length=8_000)


class MemberCreate(BaseModel):
    portal_user_id: int
    role: ProjectRole = "viewer"


class MemberUpdate(BaseModel):
    role: ProjectRole


class SourceCreate(BaseModel):
    data_source_id: int


def _require_tenant(tenant_id: int | None) -> int:
    if tenant_id is None:
        raise HTTPException(status_code=422, detail="tenant_id requerido")
    return int(tenant_id)


def _require_manage(access) -> None:
    if not access.can_manage:
        raise HTTPException(
            status_code=403, detail="Solo el propietario puede administrar el proyecto"
        )


async def _audit(access, event_type: str, **details) -> None:
    payload = {
        "project_id": access.project.id,
        "actor_portal_user_id": access.portal_user.id,
        **details,
    }
    await log_interaction(AuditRecord(
        event_type=event_type,
        tenant_id=access.project.tenant_id,
        project_id=access.project.id,
        request_content=json.dumps(payload, ensure_ascii=False, default=str),
        status="success",
    ))


async def _project_detail(
    session: AsyncSession,
    access,
) -> dict:
    member_rows = (await session.execute(
        select(ProjectMember, PortalUser, Role)
        .join(PortalUser, PortalUser.id == ProjectMember.portal_user_id)
        .outerjoin(
            Membership,
            (Membership.portal_user_id == PortalUser.id)
            & (Membership.tenant_id == access.project.tenant_id)
            & (Membership.is_active.is_(True)),
        )
        .outerjoin(Role, Role.id == Membership.role_id)
        .where(ProjectMember.project_id == access.project.id)
        .order_by(ProjectMember.role.asc(), PortalUser.username.asc())
    )).all()
    sources = await project_source_rows(session, access.project.id)
    return {
        "id": access.project.id,
        "tenant_id": access.project.tenant_id,
        "name": access.project.name,
        "description": access.project.description,
        "instructions": access.project.instructions,
        "status": access.project.status,
        "created_by": access.project.created_by,
        "created_at": access.project.created_at.isoformat() if access.project.created_at else None,
        "updated_at": access.project.updated_at.isoformat() if access.project.updated_at else None,
        "my_role": access.role,
        "can_manage": access.can_manage,
        "can_chat": access.can_chat,
        "members": [
            {
                "portal_user_id": portal.id,
                "username": portal.username,
                "full_name": portal.full_name,
                "role": member.role,
                "tenant_role": role.name if role else None,
            }
            for member, portal, role in member_rows
        ],
        "sources": [
            {
                "id": source.id,
                "kind": source.kind,
                "source_key": source.source_key,
                "display_name": source.display_name,
            }
            for _link, source in sources
        ],
    }


def _summary(project: Project, role: str) -> dict:
    return {
        "id": project.id,
        "tenant_id": project.tenant_id,
        "name": project.name,
        "description": project.description,
        "status": project.status,
        "my_role": role,
        "can_manage": role == "owner",
        "can_chat": role in ("owner", "editor"),
        "created_at": project.created_at.isoformat() if project.created_at else None,
        "updated_at": project.updated_at.isoformat() if project.updated_at else None,
    }


async def _owner_count(session: AsyncSession, project_id: int) -> int:
    return int((await session.execute(
        select(func.count(ProjectMember.id)).where(
            ProjectMember.project_id == project_id,
            ProjectMember.role == "owner",
        )
    )).scalar_one())


@router.get("")
async def list_projects(
    auth=Depends(require_chat_user),
    session: AsyncSession = Depends(get_session),
    tenant_id: int | None = Query(default=None),
):
    tid = _require_tenant(tenant_id)
    pid = portal_user_id(auth)
    await active_tenant_membership(session, pid, tid)
    rows = (await session.execute(
        select(Project, ProjectMember.role)
        .join(ProjectMember, ProjectMember.project_id == Project.id)
        .where(
            Project.tenant_id == tid,
            Project.status == "active",
            ProjectMember.portal_user_id == pid,
        )
        .order_by(Project.updated_at.desc())
    )).all()
    return [_summary(project, role) for project, role in rows]


@router.post("")
async def create_project(
    body: ProjectCreate,
    auth=Depends(require_chat_user),
    session: AsyncSession = Depends(get_session),
    tenant_id: int | None = Query(default=None),
):
    tid = _require_tenant(tenant_id)
    pid = portal_user_id(auth)
    await active_tenant_membership(session, pid, tid)
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="El nombre no puede estar vacío")
    project = Project(
        tenant_id=tid,
        name=name,
        description=(body.description or "").strip() or None,
        instructions=(body.instructions or "").strip() or None,
        created_by=pid,
    )
    session.add(project)
    await session.flush()
    session.add(ProjectMember(
        project_id=project.id,
        portal_user_id=pid,
        role="owner",
        added_by=pid,
    ))
    await session.commit()
    await session.refresh(project)
    access = await get_project_access(session, auth, project.id, tid)
    await _audit(access, "project_created")
    return await _project_detail(session, access)


@router.get("/{project_id}")
async def get_project(
    project_id: int,
    auth=Depends(require_chat_user),
    session: AsyncSession = Depends(get_session),
    tenant_id: int | None = Query(default=None),
):
    tid = _require_tenant(tenant_id)
    access = await get_project_access(session, auth, project_id, tid)
    return await _project_detail(session, access)


@router.patch("/{project_id}")
async def update_project(
    project_id: int,
    body: ProjectUpdate,
    auth=Depends(require_chat_user),
    session: AsyncSession = Depends(get_session),
    tenant_id: int | None = Query(default=None),
):
    tid = _require_tenant(tenant_id)
    access = await get_project_access(session, auth, project_id, tid)
    _require_manage(access)
    changed: list[str] = []
    if body.name is not None:
        name = body.name.strip()
        if not name:
            raise HTTPException(status_code=422, detail="El nombre no puede estar vacÃ­o")
        access.project.name = name
        changed.append("name")
    if body.description is not None:
        access.project.description = body.description.strip() or None
        changed.append("description")
    if body.instructions is not None:
        access.project.instructions = body.instructions.strip() or None
        changed.append("instructions")
    if changed:
        await session.commit()
        await session.refresh(access.project)
        await _audit(access, "project_updated", fields=changed)
    return await _project_detail(session, access)


@router.post("/{project_id}/archive")
async def archive_project(
    project_id: int,
    auth=Depends(require_chat_user),
    session: AsyncSession = Depends(get_session),
    tenant_id: int | None = Query(default=None),
):
    tid = _require_tenant(tenant_id)
    access = await get_project_access(session, auth, project_id, tid)
    _require_manage(access)
    access.project.status = "archived"
    await session.commit()
    await _audit(access, "project_archived")
    return {"ok": True, "id": project_id, "status": "archived"}


@router.get("/{project_id}/available-members")
async def get_available_members(
    project_id: int,
    auth=Depends(require_chat_user),
    session: AsyncSession = Depends(get_session),
    tenant_id: int | None = Query(default=None),
):
    tid = _require_tenant(tenant_id)
    access = await get_project_access(session, auth, project_id, tid)
    _require_manage(access)
    return await available_members(session, tid, project_id)


@router.post("/{project_id}/members")
async def add_member(
    project_id: int,
    body: MemberCreate,
    auth=Depends(require_chat_user),
    session: AsyncSession = Depends(get_session),
    tenant_id: int | None = Query(default=None),
):
    tid = _require_tenant(tenant_id)
    access = await get_project_access(session, auth, project_id, tid)
    _require_manage(access)
    if body.role not in PROJECT_ROLES:
        raise HTTPException(status_code=422, detail="Rol de proyecto invÃ¡lido")
    target = await session.get(PortalUser, body.portal_user_id)
    if target is None or not target.is_active:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    membership = (await session.execute(
        select(Membership).where(
            Membership.portal_user_id == target.id,
            Membership.tenant_id == tid,
            Membership.is_active.is_(True),
        )
    )).scalar_one_or_none()
    if membership is None:
        raise HTTPException(
            status_code=422,
            detail="El usuario no pertenece a esta tienda",
        )
    if await get_member(session, project_id, target.id) is not None:
        raise HTTPException(status_code=409, detail="El usuario ya es miembro")
    session.add(ProjectMember(
        project_id=project_id,
        portal_user_id=target.id,
        role=body.role,
        added_by=access.portal_user.id,
    ))
    access.project.updated_at = datetime.now(timezone.utc)
    await session.commit()
    await _audit(
        access,
        "project_member_added",
        portal_user_id=target.id,
        role=body.role,
    )
    return await _project_detail(session, access)


@router.patch("/{project_id}/members/{portal_id}")
async def update_member(
    project_id: int,
    portal_id: int,
    body: MemberUpdate,
    auth=Depends(require_chat_user),
    session: AsyncSession = Depends(get_session),
    tenant_id: int | None = Query(default=None),
):
    tid = _require_tenant(tenant_id)
    access = await get_project_access(session, auth, project_id, tid)
    _require_manage(access)
    member = await get_member(session, project_id, portal_id)
    if member is None:
        raise HTTPException(status_code=404, detail="Miembro no encontrado")
    if member.role == "owner" and body.role != "owner":
        if await _owner_count(session, project_id) <= 1:
            raise HTTPException(
                status_code=400, detail="El proyecto debe conservar un propietario"
            )
    member.role = body.role
    access.project.updated_at = datetime.now(timezone.utc)
    await session.commit()
    await _audit(
        access,
        "project_member_updated",
        portal_user_id=portal_id,
        role=body.role,
    )
    return await _project_detail(session, access)


@router.delete("/{project_id}/members/{portal_id}")
async def remove_member(
    project_id: int,
    portal_id: int,
    auth=Depends(require_chat_user),
    session: AsyncSession = Depends(get_session),
    tenant_id: int | None = Query(default=None),
):
    tid = _require_tenant(tenant_id)
    access = await get_project_access(session, auth, project_id, tid)
    _require_manage(access)
    member = await get_member(session, project_id, portal_id)
    if member is None:
        raise HTTPException(status_code=404, detail="Miembro no encontrado")
    if member.role == "owner" and await _owner_count(session, project_id) <= 1:
        raise HTTPException(
            status_code=400, detail="El proyecto debe conservar un propietario"
        )
    removed_role = member.role
    access.project.updated_at = datetime.now(timezone.utc)
    await session.delete(member)
    await session.commit()
    await _audit(
        access, "project_member_removed",
        portal_user_id=portal_id, role=removed_role,
    )
    return await _project_detail(session, access)


@router.get("/{project_id}/available-sources")
async def get_available_sources(
    project_id: int,
    auth=Depends(require_chat_user),
    session: AsyncSession = Depends(get_session),
    tenant_id: int | None = Query(default=None),
):
    tid = _require_tenant(tenant_id)
    access = await get_project_access(session, auth, project_id, tid)
    _require_manage(access)
    return await available_sources(session, tid, project_id)


@router.post("/{project_id}/sources")
async def add_source(
    project_id: int,
    body: SourceCreate,
    auth=Depends(require_chat_user),
    session: AsyncSession = Depends(get_session),
    tenant_id: int | None = Query(default=None),
):
    tid = _require_tenant(tenant_id)
    access = await get_project_access(session, auth, project_id, tid)
    _require_manage(access)
    source = (await session.execute(
        select(DataSource).where(
            DataSource.id == body.data_source_id,
            DataSource.tenant_id == tid,
            DataSource.is_active.is_(True),
        )
    )).scalar_one_or_none()
    if source is None:
        raise HTTPException(status_code=404, detail="Fuente no encontrada")
    exists = (await session.execute(
        select(ProjectSource.id).where(
            ProjectSource.project_id == project_id,
            ProjectSource.data_source_id == source.id,
        ).limit(1)
    )).first()
    if exists is not None:
        raise HTTPException(status_code=409, detail="La fuente ya estÃ¡ en el proyecto")
    session.add(ProjectSource(
        project_id=project_id,
        data_source_id=source.id,
        added_by=access.portal_user.id,
    ))
    access.project.updated_at = datetime.now(timezone.utc)
    await session.commit()
    await _audit(access, "project_source_added", source_key=source.source_key)
    return await _project_detail(session, access)


@router.delete("/{project_id}/sources/{source_id}")
async def remove_source(
    project_id: int,
    source_id: int,
    auth=Depends(require_chat_user),
    session: AsyncSession = Depends(get_session),
    tenant_id: int | None = Query(default=None),
):
    tid = _require_tenant(tenant_id)
    access = await get_project_access(session, auth, project_id, tid)
    _require_manage(access)
    source = (await session.execute(
        select(DataSource).where(
            DataSource.id == source_id,
            DataSource.tenant_id == tid,
        )
    )).scalar_one_or_none()
    if source is None:
        raise HTTPException(status_code=404, detail="Fuente no encontrada")
    result = await session.execute(
        delete(ProjectSource).where(
            ProjectSource.project_id == project_id,
            ProjectSource.data_source_id == source_id,
        )
    )
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="La fuente no está en el proyecto")
    access.project.updated_at = datetime.now(timezone.utc)
    await session.commit()
    await _audit(access, "project_source_removed", source_key=source.source_key)
    return await _project_detail(session, access)
