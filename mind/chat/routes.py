"""
Interfaz web de chat (tipo Claude) para el panel de administraciÃ³n.

- Conversaciones personales por (tenant, owner) y conversaciones compartidas
  por proyecto; la pertenencia al proyecto se valida en cada operación.
- Cada conversaciÃ³n usa un chat_id sintÃ©tico para reutilizar el historial
  persistido como memoria del agente.
- El endpoint de streaming (SSE) emite: status, tool, delta, done, error.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from mind.admin.auth import require_chat_user
from mind.chat.identity import resolve_chat_identity
from mind.db.base import get_session
from mind.db.models import ChatConversation, ConversationMessage, Project, ProjectMember, Report

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/admin/chat", tags=["chat"])

# Base sintÃ©tica para chat_ids de la web (fuera del rango de Telegram).
WEB_CHAT_BASE = -9_000_000_000_000_000


class ConversationCreate(BaseModel):
    title: str | None = None
    project_id: int | None = None


class ConversationRename(BaseModel):
    title: str


class ChatStreamRequest(BaseModel):
    conversation_id: int
    message: str
    tenant_id: int | None = None


def _owner(admin: dict) -> str:
    return str(admin.get("sub") or "admin")


def _conv_dict(c: ChatConversation) -> dict:
    return {
        "id": c.id,
        "title": c.title,
        "chat_id": c.chat_id,
        "project_id": c.project_id,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"


async def _project_conversation_access(
    session: AsyncSession,
    auth: dict,
    conv: ChatConversation,
    tid: int,
):
    if conv.project_id is None:
        return None
    from mind.projects.service import get_project_access
    return await get_project_access(session, auth, conv.project_id, tid)


async def _load_conversation(
    session: AsyncSession,
    auth: dict,
    identity,
    conversation_id: int,
) -> ChatConversation:
    conv = (await session.execute(
        select(ChatConversation).where(
            ChatConversation.id == conversation_id,
            ChatConversation.tenant_id == identity.tenant_id,
        )
    )).scalar_one_or_none()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversación no encontrada")
    if conv.project_id is not None:
        await _project_conversation_access(session, auth, conv, identity.tenant_id)
    elif conv.owner != identity.owner:
        raise HTTPException(status_code=404, detail="Conversación no encontrada")
    return conv


@router.get("/conversations")
async def list_conversations(
    auth=Depends(require_chat_user),
    session: AsyncSession = Depends(get_session),
    tenant_id: int | None = Query(default=None),
    project_id: int | None = Query(default=None),
):
    identity = await resolve_chat_identity(session, auth, tenant_id)
    tid = identity.tenant_id
    stmt = select(ChatConversation).where(ChatConversation.tenant_id == tid)
    if identity.portal_user_id is not None:
        project_ids = (await session.execute(
            select(ProjectMember.project_id)
            .join(Project, Project.id == ProjectMember.project_id)
            .where(
                ProjectMember.portal_user_id == identity.portal_user_id,
                Project.tenant_id == tid,
                Project.status == "active",
            )
        )).scalars().all()
        own_personal = (
            (ChatConversation.owner == identity.owner)
            & ChatConversation.project_id.is_(None)
        )
        if project_ids:
            stmt = stmt.where(or_(
                own_personal,
                ChatConversation.project_id.in_([int(x) for x in project_ids]),
            ))
        else:
            stmt = stmt.where(own_personal)
    else:
        stmt = stmt.where(ChatConversation.owner == identity.owner)
    if project_id is not None:
        if identity.portal_user_id is None:
            return []
        from mind.projects.service import get_project_access
        await get_project_access(session, auth, project_id, tid)
        stmt = stmt.where(ChatConversation.project_id == project_id)
    rows = (await session.execute(
        stmt.order_by(ChatConversation.updated_at.desc())
    )).scalars().all()
    return [_conv_dict(c) for c in rows]


@router.post("/conversations")
async def create_conversation(
    body: ConversationCreate | None = Body(default=None),
    auth=Depends(require_chat_user),
    session: AsyncSession = Depends(get_session),
    tenant_id: int | None = Query(default=None),
):
    identity = await resolve_chat_identity(session, auth, tenant_id)
    tid = identity.tenant_id
    project_id = body.project_id if body else None
    if project_id is not None:
        from mind.projects.service import get_project_access
        access = await get_project_access(session, auth, project_id, tid)
        if not access.can_chat:
            raise HTTPException(
                status_code=403,
                detail="Tu rol en el proyecto es de solo lectura",
            )
    title = (body.title if body and body.title else "Nueva conversación").strip() or "Nueva conversación"
    conv = ChatConversation(
        tenant_id=tid,
        project_id=project_id,
        owner=identity.owner,
        title=title[:80],
        chat_id=0,
    )
    session.add(conv)
    await session.flush()
    conv.chat_id = WEB_CHAT_BASE - conv.id
    await session.commit()
    await session.refresh(conv)
    return _conv_dict(conv)


@router.patch("/conversations/{conversation_id}")
async def rename_conversation(
    conversation_id: int,
    body: ConversationRename,
    auth=Depends(require_chat_user),
    session: AsyncSession = Depends(get_session),
    tenant_id: int | None = Query(default=None),
):
    identity = await resolve_chat_identity(session, auth, tenant_id)
    tid = identity.tenant_id
    conv = await _load_conversation(session, auth, identity, conversation_id)
    if conv.project_id is not None:
        access = await _project_conversation_access(session, auth, conv, tid)
        if access is None or not access.can_manage:
            raise HTTPException(
                status_code=403,
                detail="Solo el propietario puede renombrar conversaciones del proyecto",
            )
    conv.title = (body.title or "").strip()[:80] or conv.title
    await session.commit()
    return _conv_dict(conv)


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: int,
    auth=Depends(require_chat_user),
    session: AsyncSession = Depends(get_session),
    tenant_id: int | None = Query(default=None),
):
    identity = await resolve_chat_identity(session, auth, tenant_id)
    tid = identity.tenant_id
    conv = await _load_conversation(session, auth, identity, conversation_id)
    if conv.project_id is not None:
        access = await _project_conversation_access(session, auth, conv, tid)
        if access is None or not access.can_manage:
            raise HTTPException(
                status_code=403,
                detail="Solo el propietario puede eliminar conversaciones del proyecto",
            )
    await session.execute(
        delete(ConversationMessage).where(
            ConversationMessage.tenant_id == tid,
            ConversationMessage.chat_id == conv.chat_id,
        )
    )
    await session.delete(conv)
    await session.commit()
    return {"ok": True}


@router.get("/conversations/{conversation_id}/messages")
async def list_messages(
    conversation_id: int,
    auth=Depends(require_chat_user),
    session: AsyncSession = Depends(get_session),
    tenant_id: int | None = Query(default=None),
):
    identity = await resolve_chat_identity(session, auth, tenant_id)
    tid = identity.tenant_id
    conv = await _load_conversation(session, auth, identity, conversation_id)

    rows = (await session.execute(
        select(ConversationMessage)
        .where(
            ConversationMessage.tenant_id == tid,
            ConversationMessage.chat_id == conv.chat_id,
        )
        .order_by(ConversationMessage.created_at.asc())
    )).scalars().all()

    from mind.reports.service import report_meta

    report_stmt = select(Report).where(
        Report.tenant_id == tid,
        Report.conversation_id == conv.id,
    )
    if conv.project_id is None:
        report_stmt = report_stmt.where(Report.owner == identity.owner)
    reports = (await session.execute(
        report_stmt.order_by(Report.created_at.asc())
    )).scalars().all()
    by_message: dict[int, list[dict]] = {}
    orphans: list[dict] = []
    for report in reports:
        meta = report_meta(report)
        if report.message_id is None:
            orphans.append(meta)
        else:
            by_message.setdefault(report.message_id, []).append(meta)

    visible = [r for r in rows if r.role in ("user", "assistant")]
    last_assistant_id = next(
        (r.id for r in reversed(visible) if r.role == "assistant"), None
    )
    if orphans and last_assistant_id is not None:
        by_message.setdefault(last_assistant_id, []).extend(orphans)

    return [
        {
            "id": r.id,
            "role": r.role,
            "content": r.content,
            "author_portal_user_id": r.author_portal_user_id,
            "author_name": r.author_name,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "reports": by_message.get(r.id, []),
        }
        for r in visible
    ]


@router.post("/stream")
async def chat_stream(
    body: ChatStreamRequest,
    auth=Depends(require_chat_user),
    tenant_id: int | None = Query(default=None),
):
    message = (body.message or "").strip()

    async def event_gen():
        from mind.db.base import _session_factory
        from mind.tenants.resolver import resolve_by_id
        from mind.agent.streaming import stream_chat

        if not message:
            yield _sse({"type": "error", "message": "El mensaje estÃ¡ vacÃ­o."})
            return
        if _session_factory is None:
            yield _sse({"type": "error", "message": "Base de datos no disponible."})
            return

        async with _session_factory() as session:
            requested_tenant = tenant_id if tenant_id is not None else body.tenant_id
            identity = await resolve_chat_identity(session, auth, requested_tenant)
            tid = identity.tenant_id
            owner = identity.owner
            tenant = resolve_by_id(tid)
            if tenant is None:
                yield _sse({"type": "error", "message": "Cliente no encontrado."})
                return

            try:
                conv = await _load_conversation(session, auth, identity, body.conversation_id)
            except HTTPException:
                yield _sse({"type": "error", "message": "Conversación no encontrada."})
                return

            project_instructions = None
            effective_policy = identity.policy
            if conv.project_id is not None:
                from mind.projects.service import (
                    effective_project_policy,
                    get_project_access,
                )
                access = await get_project_access(session, auth, conv.project_id, tid)
                if not access.can_chat:
                    yield _sse({
                        "type": "error",
                        "message": "Tu rol en el proyecto es de solo lectura.",
                    })
                    return
                project_instructions = access.project.instructions
                effective_policy = await effective_project_policy(
                    session, conv.project_id, identity.policy
                )

            if (conv.title or "").startswith("Nueva conversación"):
                conv.title = message[:60]
            conv.updated_at = datetime.now(timezone.utc)
            await session.commit()

            try:
                async for event in stream_chat(
                    message=message,
                    chat_id=conv.chat_id,
                    tenant=tenant,
                    session=session,
                    owner=owner,
                    conversation_id=conv.id,
                    source="web_chat",
                    forced_permissions=identity.permissions,
                    source_policy=effective_policy,
                    role_ids=identity.role_ids,
                    project_instructions=project_instructions,
                    project_id=conv.project_id,
                    author_portal_user_id=identity.portal_user_id,
                    author_name=identity.display_name,
                ):
                    yield _sse(event)
            except Exception as exc:
                logger.error("Error en stream de chat tenant=%s: %s", tid, exc)
                yield _sse({"type": "error", "message": "OcurriÃ³ un error procesando la solicitud."})

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
