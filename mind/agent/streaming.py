"""
Versión en streaming del agente para la interfaz web de chat.

Reutiliza la misma lógica del orquestador (config por tenant, MCPs, base de
conocimiento, contexto temporal, permisos y herramientas) pero usa
`stream=True` para emitir el texto token a token y notificar cuándo el agente
invoca una herramienta.

Emite eventos (dicts) que el endpoint SSE serializa:
  {"type": "status", "stage": "thinking"}
  {"type": "tool", "name", "label", "status": "running"|"done", "ok"}
  {"type": "delta", "text"}
  {"type": "done", "text", "usage"}
  {"type": "error", "message"}
"""
from __future__ import annotations

import json
import logging
from typing import Any, AsyncGenerator

from openai import AsyncOpenAI, APIError, APITimeoutError
from sqlalchemy.ext.asyncio import AsyncSession

from mind.db.models import Tenant
from mind.agent.orchestrator import (
    DEFAULT_SYSTEM_PROMPT,
    build_ofima_tool_prompt,
    build_report_intent_prompt,
    tool_catalog,
)
from mind.auth.data_policy import SourcePolicy, source_key_for_tool

logger = logging.getLogger(__name__)


TOOL_LABELS: dict[str, str] = {
    "consultar_ventas": "Consultando ventas",
    "consultar_ventas_detalle": "Consultando detalle de ventas",
    "consultar_indicadores": "Consultando indicadores",
    "consultar_finanzas": "Consultando finanzas",
    "consultar_productos": "Consultando productos",
    "consultar_cxp": "Consultando cuentas por pagar",
    "generar_informe": "Generando informe",
    "crear_tarea_programada": "Programando tarea",
    "listar_tareas": "Listando tareas",
    "modificar_tarea": "Modificando tarea",
    "eliminar_tarea": "Eliminando tarea",
    "ejecutar_consulta": "Consultando base de datos",
    "consultar_sheet": "Consultando Google Sheets",
    "consultar_excel": "Consultando Excel",
    "consultar_alegra": "Consultando Alegra",
    "generar_informe_contable": "Generando informe contable",
}


def tool_label(name: str) -> str:
    return TOOL_LABELS.get(name, name)


async def _build_system_prompt(
    session: AsyncSession,
    tenant: Tenant,
    message: str,
    base_prompt: str,
    policy: SourcePolicy | None = None,
    project_instructions: str | None = None,
) -> str:
    """Inyecta MCPs/base de conocimiento/contexto temporal, igual que el orquestador."""
    from mind.auth.data_policy import empty_policy

    policy = policy or empty_policy()
    prompt = base_prompt

    schema_description = (getattr(tenant, "external_db", None) or {}).get("schema_description")
    if schema_description and policy.allows("external_db"):
        prompt += (
            "\n\n## Base de datos externa PostgreSQL del cliente\n\n"
            "Tienes disponible una base de datos externa PostgreSQL con este esquema:\n\n"
            f"{schema_description}\n\n"
            "REGLAS PARA USAR 'ejecutar_consulta' (SOLO PostgreSQL):\n"
            "1. USA SIEMPRE 'ejecutar_consulta' para responder preguntas sobre ESTA base "
            "PostgreSQL. NUNCA lo uses para OFIMA (SQL Server) ni para otras fuentes. "
            "NUNCA uses 'crear_tarea_programada' para consultas inmediatas.\n"
            "2. Siempre haz JOIN entre tablas relacionadas (FK) para mostrar nombres "
            "legibles, NUNCA IDs numéricos.\n"
            "3. Usa SOLO los nombres de columna exactos del esquema.\n"
            "4. Si un nombre de tabla o columna tiene MAYÚSCULAS o caracteres "
            "especiales (ej: Usuarios, Tickets, Puntos_Clientes), escríbelo "
            "SIEMPRE entre comillas dobles en el SQL: \"Usuarios\". Sin comillas "
            "PostgreSQL lo convierte a minúsculas y falla con 'relation ... does not exist'.\n"
            "5. Si una columna es de tipo texto (character varying) pero su nombre y "
            "valores sugieren que contiene números (ej: un campo llamado total, "
            "cantidad, precio, monto, impuesto), conviértela ANTES de usarla con "
            "SUM/AVG/COUNT, en el primer intento: CAST(columna AS numeric) o "
            "columna::numeric.\n"
            "6. Refiérete ÚNICAMENTE a las tablas listadas en el esquema provisto. "
            "No inventes ni asumas tablas que no estén en la lista.\n"
            "7. Si una consulta falla, intenta una versión más simple antes de rendirte.\n"
            "8. Los valores como status están en INGLÉS y MAYÚSCULAS; usa los exactos.\n"
            "Limita resultados con LIMIT.\n"
            "Esta base es PostgreSQL, no OFIMA. Si la pregunta es sobre OFIMA, usa las "
            "herramientas OFIMA y no 'ejecutar_consulta'."
        )
    elif schema_description and policy.restricted:
        allowed_tables = sorted(policy.allowed_tables())
        if allowed_tables:
            prompt += (
                "\n\n## Base de datos externa del cliente\n\n"
                "El usuario solo tiene acceso a estas tablas: "
                f"{', '.join(allowed_tables)}.\n"
                "Usa 'ejecutar_consulta' únicamente con esas tablas."
            )

    try:
        from mind.data.external.prompt import build_extra_databases_prompt
        prompt += await build_extra_databases_prompt(session, tenant.id, policy)
    except Exception:
        pass

    sheets_description = (getattr(tenant, "external_sheets", None) or {}).get("schema_description")
    if sheets_description and policy.allows("sheets"):
        prompt += (
            "\n\n## Google Sheets del cliente\n\n"
            "Tienes disponible una hoja de cálculo con este contenido:\n\n"
            f"{sheets_description}\n\n"
            "Para consultarla usa 'consultar_sheet' con el nombre exacto de la hoja."
        )

    excel_description = (getattr(tenant, "external_excel", None) or {}).get("schema_description")
    if (
        excel_description
        and (getattr(tenant, "external_excel", None) or {}).get("access_token")
        and policy.allows("excel")
    ):
        prompt += (
            "\n\n## Archivo Excel del cliente (OneDrive/SharePoint)\n\n"
            "Tienes disponible un archivo Excel con este contenido:\n\n"
            f"{excel_description}\n\n"
            "Para consultarlo usa 'consultar_excel' con el nombre exacto de la hoja.\n"
            "IMPORTANTE: el Excel NO es parte de la base de datos. Sus hojas NO son "
            "tablas SQL: nunca hagas FROM a una hoja (ej: ASESOR) en una consulta "
            "'ejecutar_consulta'. Los datos del Excel se usan SOLO como referencia "
            "para cruzar con los datos reales de la DB."
        )

    alegra_description = (getattr(tenant, "external_alegra", None) or {}).get("schema_description")
    if alegra_description and policy.allows("alegra"):
        prompt += (
            "\n\n" + alegra_description + "\n\n"
            "Para consultarla usa 'consultar_alegra' con una descripción en lenguaje "
            "natural. Sé específico con fechas y nombres."
        )

    report_cfg = getattr(tenant, "report_config", None)
    can_use_reports = (
        not policy.restricted
        or policy.allows("external_db")
        or policy.allows("alegra")
        or bool(policy.allowed_tables())
    )
    if report_cfg and report_cfg.get("company_name") and can_use_reports:
        sections_list = ", ".join(report_cfg.get("sections", ["balance", "income", "expenses"]))
        instructions = report_cfg.get("additional_instructions", "")
        prompt += (
            "\n\n## Informes contables personalizados\n\n"
            f"Puedes generar informes contables PDF para {report_cfg['company_name']}. "
            f"Secciones habilitadas: {sections_list}.\n"
            "Genera un informe solo cuando la intención del usuario sea clara; si no, "
            "pregunta si lo quiere como informe/tablero visual o como respuesta normal.\n"
        )
        if instructions:
            prompt += f"Instrucciones: {instructions}\n"
        prompt += (
            "Para tableros o informes visuales, organiza la información en "
            "secciones con título, encabezados, filas y un resumen ejecutivo, "
            "y llama 'generar_informe_contable' con el período. En la web se "
            "mostrará como tarjeta HTML con vista previa y descarga; en "
            "Telegram se envía como PDF.\n"
        )

    try:
        from mind.scheduler.prompts import build_context
        ctx = build_context(tenant)
        prompt += (
            "\n\n## Contexto temporal\n"
            f"Hoy es {ctx['fecha_larga']} ({ctx['fecha']}). "
            f"Ayer fue {ctx['ayer']}. Inicio de la semana: {ctx['inicio_semana']}. "
            f"Inicio del mes: {ctx['inicio_mes']}. "
            "Interpreta expresiones relativas ('hoy', 'ayer', 'esta semana', "
            "'este mes') usando estas fechas."
        )
    except Exception:
        pass

    json_cfg = getattr(tenant, "json_sources", None) or {}
    json_notes = []
    if (json_cfg.get("precios") or {}).get("url") and policy.allows("json:precios"):
        json_notes.append("precios de competencia (consultar_precios_exito / resumen_precios_exito)")
    if (json_cfg.get("historial") or {}).get("url") and policy.allows("json:historial"):
        json_notes.append("historial de cambios (consultar_historial_exito / resumen_historial_exito)")
    if json_notes:
        prompt += (
            "\n\n## Fuentes JSON disponibles\n"
            "Consulta solo con filtros; no intentes leer el archivo completo. "
            "Usa estas fuentes cuando la pregunta sea de precios, competencia o cambios: "
            + "; ".join(json_notes) + "."
        )

    try:
        from mind.knowledge.retriever import build_knowledge_context
        knowledge = await build_knowledge_context(
            session, tenant.id, message,
            allowed_sources=policy.allowed if policy.restricted else None,
        )
        if knowledge:
            prompt += (
                "\n\n## Base de conocimiento del cliente\n\n"
                f"{knowledge}\n\n"
                "Usa esta información cuando sea relevante. No la contradigas."
            )
    except Exception:
        pass

    if project_instructions:
        prompt += (
            "\n\n## Instrucciones del proyecto\n\n"
            f"{project_instructions}\n\n"
            "Estas instrucciones son específicas del proyecto activo y tienes que "
            "cumplirlas en todas las respuestas de esta conversación."
        )

    return prompt


def _filter_tools(
    tools: list[dict], tenant: Tenant, email_providers: frozenset[str] | set[str] = frozenset(),
    has_extra_db: bool = False,
) -> list[dict]:
    tenant_ofima = bool(getattr(tenant, "sqlserver_host", None))
    tenant_ext_db = bool(getattr(tenant, "external_db", None))
    tenant_ext_sheets = bool(getattr(tenant, "external_sheets", None))
    ext_excel = getattr(tenant, "external_excel", None)
    tenant_ext_excel = bool(ext_excel and ext_excel.get("access_token"))
    ext_alegra = getattr(tenant, "external_alegra", None)
    tenant_alegra = bool(ext_alegra and ext_alegra.get("token"))
    json_cfg = getattr(tenant, "json_sources", None) or {}
    json_precios = bool((json_cfg.get("precios") or {}).get("url")) and bool((json_cfg.get("precios") or {}).get("is_active", True))
    json_historial = bool((json_cfg.get("historial") or {}).get("url")) and bool((json_cfg.get("historial") or {}).get("is_active", True))
    ofima_tools = {
        "consultar_ventas", "consultar_ventas_detalle", "consultar_indicadores",
        "consultar_finanzas", "consultar_productos", "consultar_cxp", "generar_informe",
        "catalogo_precios", "stock_celulares", "gangazos", "ventas_recientes",
        "inventario_bodega", "validar_imei", "historial_cliente", "buscar_cliente",
        "direccion_proveedor", "estado_sincronizacion_clientes",
        "inventario_activos", "cliente_completo", "factura_reciente_cliente",
        "medios_pago", "movimientos_contables",
    }
    task_tools = {"crear_tarea_programada", "listar_tareas", "eliminar_tarea", "modificar_tarea"}
    mail_tools = {"correos_recientes", "buscar_correos", "leer_correo", "guardar_borrador_respuesta"}
    calendar_tools = {"eventos_calendario", "proximos_eventos"}
    result = []
    for t in tools:
        name = t["function"]["name"]
        if name in ofima_tools and not tenant_ofima:
            continue
        if name in task_tools and not tenant_ofima:
            continue
        if (name in mail_tools or name in calendar_tools) and not email_providers:
            continue
        if name == "ejecutar_consulta" and not (tenant_ext_db or has_extra_db):
            continue
        if name == "consultar_sheet" and not tenant_ext_sheets:
            continue
        if name == "consultar_excel" and not tenant_ext_excel:
            continue
        if name == "consultar_alegra" and not tenant_alegra:
            continue
        if name in ("consultar_precios_exito", "resumen_precios_exito") and not json_precios:
            continue
        if name in ("consultar_historial_exito", "resumen_historial_exito") and not json_historial:
            continue
        result.append(t)
    return result


async def stream_chat(
    *,
    message: str,
    chat_id: int,
    tenant: Tenant,
    session: AsyncSession,
    owner: str | None = None,
    conversation_id: int | None = None,
    source: str = "web_chat",
    forced_permissions: frozenset[str] | None = None,
    source_policy: SourcePolicy | None = None,
    role_ids: frozenset[int] | None = None,
    project_instructions: str | None = None,
    project_id: int | None = None,
    author_portal_user_id: int | None = None,
    author_name: str | None = None,
) -> AsyncGenerator[dict[str, Any], None]:
    """Genera eventos del agente en streaming para una conversación."""
    from mind.config import settings
    from mind.agent.context import (
        load_history, append_messages, build_prompt, truncate_to_token_limit, Message,
    )
    from mind.agent.tools.registry import (
        dispatch, get_allowed_tool_schemas,
        PermissionDeniedError, ToolNotFoundError, ToolValidationError,
    )
    from mind.audit.logger import (
        AuditRecord, log_interaction, log_permission_denied, log_tool_failure,
    )
    from mind.auth.context import set_current_permissions
    from mind.auth.data_policy import empty_policy
    from mind.reports.context import set_report_context
    from mind.tenants.context import set_tenant
    from mind.usage.tracker import record_usage

    set_tenant(tenant)

    # Configuración dinámica del agente por tenant
    active_system_prompt = DEFAULT_SYSTEM_PROMPT
    active_model = settings.OPENAI_MODEL
    active_window = settings.CONVERSATION_WINDOW
    active_max_cycles = settings.AGENT_MAX_TOOL_CYCLES
    try:
        from sqlalchemy import select
        from mind.db.models import AgentConfig
        cfg = (await session.execute(
            select(AgentConfig).where(AgentConfig.tenant_id == tenant.id).limit(1)
        )).scalar_one_or_none()
        if cfg:
            active_system_prompt = cfg.system_prompt or DEFAULT_SYSTEM_PROMPT
            active_model = cfg.model or settings.OPENAI_MODEL
            active_window = cfg.conversation_window
            active_max_cycles = cfg.max_tool_cycles
    except Exception:
        pass

    policy = source_policy or empty_policy()
    active_system_prompt = await _build_system_prompt(
        session, tenant, message, active_system_prompt, policy,
        project_instructions=project_instructions,
    )

    client = AsyncOpenAI(
        api_key=settings.OPENAI_API_KEY,
        base_url=settings.OPENAI_BASE_URL,
        timeout=settings.OPENAI_TIMEOUT_SECONDS,
    )

    history = await load_history(chat_id, tenant.id, active_window, session)
    permissions = forced_permissions if forced_permissions is not None else frozenset()
    set_current_permissions(permissions)
    set_report_context(
        tenant_id=tenant.id,
        owner=owner,
        conversation_id=conversation_id,
        chat_id=chat_id,
        channel="web" if source == "web_chat" else "telegram",
    )

    prompt_ctx = build_prompt(history, active_window)
    truncated = truncate_to_token_limit(prompt_ctx.messages, max_tokens=100_000)
    openai_messages: list[dict[str, Any]] = [
        {"role": "system", "content": active_system_prompt}
    ]
    openai_messages.extend(m.to_openai_dict() for m in truncated)
    openai_messages.append({"role": "user", "content": message})

    report_ids: list[int] = []
    try:
        from mind.integrations.store import get_active_providers
        email_providers = await get_active_providers(session, tenant.id)
    except Exception:
        email_providers = set()
    has_extra_db = False
    try:
        from sqlalchemy import select
        from mind.db.models import TenantDatabase
        has_extra_db = (await session.execute(
            select(TenantDatabase.id).where(
                TenantDatabase.tenant_id == tenant.id,
                TenantDatabase.is_active.is_(True),
            ).limit(1)
        )).first() is not None
    except Exception:
        pass
    tools = _filter_tools(
        get_allowed_tool_schemas(permissions, policy), tenant, email_providers,
        has_extra_db=has_extra_db,
    )
    active_system_prompt += build_ofima_tool_prompt(tools)
    active_system_prompt += build_report_intent_prompt(tools)
    active_system_prompt += "\n\n" + tool_catalog(tools)
    openai_messages[0] = {"role": "system", "content": active_system_prompt}

    new_messages: list[Message] = [Message(
        role="user",
        content=message,
        author_portal_user_id=author_portal_user_id,
        author_name=author_name,
    )]
    final_text = ""
    usage_prompt = 0
    usage_completion = 0

    yield {"type": "status", "stage": "thinking"}

    try:
        for cycle in range(active_max_cycles):
            first_tool_choice = (
                {"type": "function", "function": {"name": tools[0]["function"]["name"]}}
                if cycle == 0 and tools and len(tools) == 1
                else "auto"
            )

            content_parts: list[str] = []
            tool_calls_acc: dict[int, dict[str, str]] = {}

            try:
                stream = await client.chat.completions.create(
                    model=active_model,
                    messages=openai_messages,
                    tools=tools if tools else None,
                    tool_choice=first_tool_choice,
                    stream=True,
                    stream_options={"include_usage": True},
                )
            except (APIError, TypeError):
                # Algunos proveedores no soportan stream_options: reintentar sin él.
                stream = await client.chat.completions.create(
                    model=active_model,
                    messages=openai_messages,
                    tools=tools if tools else None,
                    tool_choice=first_tool_choice,
                    stream=True,
                )

            async for chunk in stream:
                chunk_usage = getattr(chunk, "usage", None)
                if chunk_usage is not None:
                    usage_prompt += int(getattr(chunk_usage, "prompt_tokens", 0) or 0)
                    usage_completion += int(getattr(chunk_usage, "completion_tokens", 0) or 0)

                choices = getattr(chunk, "choices", None)
                if not choices:
                    continue
                delta = choices[0].delta
                if delta is None:
                    continue

                content = getattr(delta, "content", None)
                if content:
                    content_parts.append(content)
                    yield {"type": "delta", "text": content}

                delta_tool_calls = getattr(delta, "tool_calls", None)
                if delta_tool_calls:
                    for tc in delta_tool_calls:
                        idx = getattr(tc, "index", 0) or 0
                        acc = tool_calls_acc.setdefault(
                            idx, {"id": "", "name": "", "arguments": ""}
                        )
                        if getattr(tc, "id", None):
                            acc["id"] = tc.id
                        fn = getattr(tc, "function", None)
                        if fn is not None:
                            if getattr(fn, "name", None):
                                acc["name"] = fn.name
                            if getattr(fn, "arguments", None):
                                acc["arguments"] += fn.arguments

            assistant_content = "".join(content_parts)

            if not tool_calls_acc:
                final_text = assistant_content
                new_messages.append(Message(role="assistant", content=final_text))
                break

            openai_messages.append({
                "role": "assistant",
                "content": assistant_content or None,
                "tool_calls": [
                    {
                        "id": a["id"],
                        "type": "function",
                        "function": {"name": a["name"], "arguments": a["arguments"]},
                    }
                    for a in tool_calls_acc.values()
                ],
            })

            for a in tool_calls_acc.values():
                tool_name = a["name"]
                try:
                    raw_args = json.loads(a["arguments"] or "{}")
                except json.JSONDecodeError:
                    raw_args = {}

                yield {
                    "type": "tool",
                    "name": tool_name,
                    "label": tool_label(tool_name),
                    "status": "running",
                    "args": raw_args,
                }

                ok = True
                try:
                    tool_result_str = await dispatch(tool_name, raw_args, permissions, policy)
                except PermissionDeniedError as exc:
                    ok = False
                    tool_result_str = json.dumps({
                        "error": True,
                        "mensaje": (
                            "No tienes acceso a esa información. "
                            "Si la necesitas, pide acceso a tu administrador."
                        ),
                    })
                    await log_permission_denied(
                        tool_name=tool_name, params=raw_args, reason=str(exc),
                        chat_id=chat_id, tenant_id=tenant.id, project_id=project_id,
                        role_id=next(iter(role_ids or ()), None),
                        source_key=source_key_for_tool(tool_name),
                    )
                except (ToolNotFoundError, ToolValidationError) as exc:
                    ok = False
                    tool_result_str = json.dumps({
                        "error": True, "mensaje": f"Error ejecutando {tool_name}: {exc}",
                    })
                    await log_tool_failure(
                        tool_name=tool_name, params=raw_args, error=str(exc),
                        chat_id=chat_id, tenant_id=tenant.id, project_id=project_id,
                    )
                except Exception as exc:
                    ok = False
                    logger.error("Error en herramienta %s tenant=%s: %s", tool_name, tenant.slug, exc)
                    tool_result_str = json.dumps({
                        "error": True, "mensaje": "Ocurrió un error al ejecutar la herramienta.",
                    })
                    await log_tool_failure(
                        tool_name=tool_name, params=raw_args, error=str(exc),
                        chat_id=chat_id, tenant_id=tenant.id, project_id=project_id,
                    )

                yield {
                    "type": "tool",
                    "name": tool_name,
                    "label": tool_label(tool_name),
                    "status": "done",
                    "ok": ok,
                }
                try:
                    result_data = json.loads(tool_result_str)
                except (TypeError, json.JSONDecodeError):
                    result_data = {}
                report = result_data.get("report") if isinstance(result_data, dict) else None
                if isinstance(report, dict) and report.get("id"):
                    report_ids.append(int(report["id"]))
                    yield {"type": "report", "report": report}
                openai_messages.append({
                    "role": "tool",
                    "tool_call_id": a["id"],
                    "content": tool_result_str,
                })
        else:
            final_text = (
                "Lo siento, no pude completar tu solicitud en este momento. "
                "Por favor intenta de nuevo con una solicitud más específica."
            )
            new_messages.append(Message(role="assistant", content=final_text))
            yield {"type": "delta", "text": final_text}

    except APITimeoutError:
        final_text = "La solicitud tardó demasiado. Por favor intenta de nuevo en unos momentos."
        new_messages.append(Message(role="assistant", content=final_text))
        yield {"type": "error", "message": final_text}
    except APIError as exc:
        logger.error("OpenAI API error tenant=%s chat_id=%s: %s", tenant.slug, chat_id, type(exc).__name__)
        final_text = "Ocurrió un error procesando tu solicitud. Por favor intenta de nuevo."
        new_messages.append(Message(role="assistant", content=final_text))
        yield {"type": "error", "message": final_text}
    except Exception as exc:
        logger.error("Error inesperado tenant=%s chat_id=%s: %s", tenant.slug, chat_id, type(exc).__name__)
        final_text = "Ocurrió un error inesperado. Por favor contacta al administrador."
        new_messages.append(Message(role="assistant", content=final_text))
        yield {"type": "error", "message": final_text}

    # Persistir historial
    try:
        await append_messages(chat_id, tenant.id, new_messages, session)
        await session.commit()
        if report_ids:
            from sqlalchemy import select
            from mind.db.models import ConversationMessage
            from mind.reports.service import link_reports_to_message
            last_id = (await session.execute(
                select(ConversationMessage.id)
                .where(
                    ConversationMessage.tenant_id == tenant.id,
                    ConversationMessage.chat_id == chat_id,
                    ConversationMessage.role == "assistant",
                )
                .order_by(ConversationMessage.id.desc())
                .limit(1)
            )).scalar()
            if last_id is not None:
                await link_reports_to_message(
                    report_ids, tenant_id=tenant.id, message_id=last_id,
                )
    except Exception as exc:
        logger.warning(
            "No se pudo persistir historial tenant=%s chat_id=%s: %s",
            tenant.slug, chat_id, type(exc).__name__,
        )

    # Auditoría
    try:
        await log_interaction(AuditRecord(
            event_type="interaction",
            chat_id=chat_id,
            user_id=None,
            request_content=message,
            response_content=final_text,
            status="success",
            tenant_id=tenant.id,
            project_id=project_id,
        ))
    except Exception:
        pass

    # Consumo de tokens
    await record_usage(
        tenant_id=tenant.id,
        chat_id=chat_id,
        user_id=None,
        username=owner,
        model=active_model,
        prompt_tokens=usage_prompt,
        completion_tokens=usage_completion,
        source=source,
    )

    yield {
        "type": "done",
        "text": final_text,
        "usage": {"prompt_tokens": usage_prompt, "completion_tokens": usage_completion},
    }
