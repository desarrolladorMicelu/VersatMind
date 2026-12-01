"""
GestiÃ³n del contexto de conversaciÃ³n para Mind by Versat.
Historial persistido en PostgreSQL por chat_id.
Requisitos: 4.1 - 4.7
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from mind.db.models import ConversationMessage

MAX_CONTENT_CHARS = 32_000
DEFAULT_WINDOW = 20
MIN_RECENT_MESSAGES = 5  # siempre conservar los Ãºltimos 5


@dataclass
class Message:
    """Representa un mensaje en el historial de conversaciÃ³n."""
    role: str  # 'user' | 'assistant' | 'tool'
    content: str
    tool_name: str | None = None
    tool_call_id: str | None = None
    author_portal_user_id: int | None = None
    author_name: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def to_openai_dict(self) -> dict[str, Any]:
        """Convierte a formato de mensaje de OpenAI."""
        d: dict[str, Any] = {"role": self.role, "content": self.content}
        if self.role == "tool" and self.tool_call_id:
            d["tool_call_id"] = self.tool_call_id
        return d


@dataclass
class PromptContext:
    """Resultado de build_prompt."""
    messages: list[Message]


def _count_tokens(text: str, model: str = "gpt-4o") -> int:
    """AproximaciÃ³n de tokens: ~4 caracteres por token para espaÃ±ol/inglÃ©s."""
    return len(text) // 4


def _total_tokens(messages: list[Message]) -> int:
    return sum(_count_tokens(m.content) for m in messages)


def truncate_to_token_limit(
    messages: list[Message],
    max_tokens: int,
) -> list[Message]:
    """
    Elimina mensajes mÃ¡s antiguos hasta estar dentro del lÃ­mite de tokens.
    Siempre conserva los MIN_RECENT_MESSAGES (5) mensajes mÃ¡s recientes.
    Propiedad 12 â€” Valida: Requisito 4.3
    """
    if _total_tokens(messages) <= max_tokens:
        return messages

    recent = messages[-MIN_RECENT_MESSAGES:]
    older = messages[:-MIN_RECENT_MESSAGES]

    # Eliminar uno a uno desde el mÃ¡s antiguo hasta caber en el lÃ­mite
    while older and _total_tokens(older + recent) > max_tokens:
        older.pop(0)

    return older + recent


def build_prompt(history: list[Message], n: int) -> PromptContext:
    """
    Construye el contexto del prompt con los Ãºltimos n mensajes.
    FunciÃ³n pura â€” sin I/O â€” para facilitar testing.
    Propiedad 9 â€” Valida: Requisitos 3.1, 4.2
    """
    n = max(1, min(n, 100))  # clamp al rango vÃ¡lido
    selected = history[-n:] if len(history) > n else history
    return PromptContext(messages=list(selected))


async def load_history(
    chat_id: int,
    tenant_id: int,
    n: int,
    session: AsyncSession,
) -> list[Message]:
    """
    Carga los Ãºltimos n mensajes del chat_id+tenant_id desde PostgreSQL.
    """
    stmt = (
        select(ConversationMessage)
        .where(
            ConversationMessage.chat_id == chat_id,
            ConversationMessage.tenant_id == tenant_id,
        )
        .order_by(ConversationMessage.created_at.desc())
        .limit(n)
    )
    result = await session.execute(stmt)
    rows = result.scalars().all()
    # Invertir para orden cronolÃ³gico (mÃ¡s antiguo primero)
    return [
        Message(
            role=row.role,
            content=row.content,
            tool_name=row.tool_name,
            tool_call_id=row.tool_call_id,
            author_portal_user_id=row.author_portal_user_id,
            author_name=row.author_name,
            created_at=row.created_at,
        )
        for row in reversed(rows)
        if row.role in ("user", "assistant")
    ]


async def append_messages(
    chat_id: int,
    tenant_id: int,
    messages: list[Message],
    session: AsyncSession,
) -> None:
    """Persiste nuevos mensajes. Trunca content a MAX_CONTENT_CHARS."""
    for msg in messages:
        content = msg.content[:MAX_CONTENT_CHARS]
        row = ConversationMessage(
            chat_id=chat_id,
            tenant_id=tenant_id,
            role=msg.role,
            content=content,
            tool_name=msg.tool_name,
            tool_call_id=msg.tool_call_id,
            author_portal_user_id=msg.author_portal_user_id,
            author_name=msg.author_name,
        )
        session.add(row)
    await session.flush()


async def clear_history(
    chat_id: int,
    session: AsyncSession,
) -> None:
    """
    Elimina todo el historial del chat_id.
    Requisito: 4.6
    """
    stmt = delete(ConversationMessage).where(
        ConversationMessage.chat_id == chat_id
    )
    await session.execute(stmt)
    await session.flush()
