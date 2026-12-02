"""
Herramienta `ejecutar_consulta`: consultas SQL SELECT a la base de datos
externa del cliente vía el conector de solo lectura.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


async def ejecutar_consulta(sql: str, base: str = "principal") -> dict:
    """
    Ejecuta una consulta SELECT genérica en la base de datos externa
    del tenant activo y retorna los resultados (máx. 200 filas).
    """
    from mind.tenants.context import get_tenant
    from mind.data.external.postgresql import execute_query

    tenant = get_tenant()
    logger.info("SQL ejecutada tenant=%s base=%s: %.400s", tenant.slug, base, sql)
    alias = (base or "principal").strip().lower()
    creds = getattr(tenant, "external_db", None) if alias in ("", "principal") else None
    if alias not in ("", "principal"):
        from sqlalchemy import select
        import mind.db.base as db
        from mind.db.models import TenantDatabase
        if db._session_factory is None:
            return {"error": True, "mensaje": "Base de datos no disponible."}
        async with db._session_factory() as session:
            row = (await session.execute(
                select(TenantDatabase).where(
                    TenantDatabase.tenant_id == tenant.id,
                    TenantDatabase.alias == alias,
                    TenantDatabase.is_active.is_(True),
                )
            )).scalar_one_or_none()
            creds = row.config if row is not None else None
    if not creds:
        return {
            "error": True,
            "mensaje": f"No hay base de datos externa configurada con alias {alias!r}.",
        }
    try:
        results = await execute_query(tenant, sql, creds)
        return {
            "error": False,
            "data": results,
            "row_count": len(results),
        }
    except Exception as exc:
        logger.warning("Error en ejecutar_consulta tenant=%s: %s", tenant.slug, exc)
        message = str(exc)
        relation_missing = (
            "does not exist" in message.lower() or "no existe" in message.lower()
        )
        if alias in ("", "principal") and relation_missing:
            if getattr(tenant, "sqlserver_host", None):
                message += (
                    " Si intentabas consultar OFIMA (SQL Server), 'ejecutar_consulta' no es "
                    "la herramienta correcta: usa las herramientas OFIMA como "
                    "consultar_ventas, consultar_finanzas, catalogo_precios o movimientos_contables."
                )
            else:
                message += (
                    " Si la tabla pertenece a OFIMA (SQL Server), este cliente no tiene OFIMA "
                    "configurado en el tenant activo; revisa la configuración o el cliente seleccionado."
                )
        return {"error": True, "mensaje": message}
