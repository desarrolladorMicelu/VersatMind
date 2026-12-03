"""
Tests de la interfaz web de chat: helpers de streaming y formato SSE.
"""
from __future__ import annotations

import pytest
from types import SimpleNamespace

from mind.agent.orchestrator import build_ofima_tool_prompt, build_report_intent_prompt
from mind.agent.streaming import _filter_tools, tool_label
from mind.chat.routes import WEB_CHAT_BASE, _sse


def _tool(name: str) -> dict:
    return {"type": "function", "function": {"name": name, "parameters": {}}}


def _tenant(*, ofima=False, ext_db=False, sheets=False, alegra=False):
    return SimpleNamespace(
        sqlserver_host="host" if ofima else None,
        external_db={"x": 1} if ext_db else None,
        external_sheets={"x": 1} if sheets else None,
        external_alegra={"token": "t"} if alegra else None,
    )


class TestToolFilter:

    def test_excludes_unconfigured_integrations(self):
        tools = [_tool("consultar_ventas"), _tool("ejecutar_consulta"), _tool("consultar_alegra")]
        assert _filter_tools(tools, _tenant()) == []

    def test_keeps_external_db_when_configured(self):
        tools = [_tool("consultar_ventas"), _tool("ejecutar_consulta")]
        names = [t["function"]["name"] for t in _filter_tools(tools, _tenant(ext_db=True))]
        assert names == ["ejecutar_consulta"]

    def test_keeps_alegra_when_token_present(self):
        tools = [_tool("consultar_alegra")]
        names = [t["function"]["name"] for t in _filter_tools(tools, _tenant(alegra=True))]
        assert names == ["consultar_alegra"]

    def test_keeps_ofima_tools_when_configured(self):
        tools = [_tool("consultar_ventas"), _tool("crear_tarea_programada")]
        names = [t["function"]["name"] for t in _filter_tools(tools, _tenant(ofima=True))]
        assert names == ["consultar_ventas", "crear_tarea_programada"]


class TestOfimaToolPrompt:

    def test_distinguishes_ofima_sqlserver_from_postgres(self):
        prompt = build_ofima_tool_prompt([
            _tool("consultar_ventas"),
            _tool("ejecutar_consulta"),
        ])
        assert "OFIMA" in prompt
        assert "SQL Server" in prompt
        assert "consultar_ventas" in prompt
        assert "ejecutar_consulta" in prompt

    def test_empty_without_ofima_tools(self):
        assert build_ofima_tool_prompt([_tool("ejecutar_consulta")]) == ""


class TestReportIntentPrompt:

    def test_guides_intent_and_asks_when_unsure(self):
        prompt = build_report_intent_prompt([
            _tool("generar_informe_contable"),
            _tool("ejecutar_consulta"),
        ])
        assert "INTENCIÓN" in prompt
        assert "No actives un informe solo" in prompt
        assert "¿Querés que lo prepare como informe/tablero visual" in prompt
        assert "generar_informe_contable" in prompt

    def test_empty_without_report_tools(self):
        assert build_report_intent_prompt([_tool("ejecutar_consulta")]) == ""


class TestToolLabel:

    def test_known_tool(self):
        assert tool_label("consultar_alegra") == "Consultando Alegra"

    def test_unknown_tool_falls_back_to_name(self):
        assert tool_label("desconocida") == "desconocida"


class TestSseFormat:

    def test_sse_line(self):
        out = _sse({"type": "delta", "text": "hola"})
        assert out.startswith("data: ")
        assert out.endswith("\n\n")
        assert '"type": "delta"' in out


class TestWebChatId:

    def test_ids_are_negative_and_unique(self):
        ids = {WEB_CHAT_BASE - i for i in range(1, 4)}
        assert len(ids) == 3
        assert all(i < 0 for i in ids)

class TestProjectInstructions:
    @pytest.mark.asyncio
    async def test_project_instructions_are_appended_to_system_prompt(self):
        from mind.agent.streaming import _build_system_prompt
        from mind.auth.data_policy import SourcePolicy

        tenant = SimpleNamespace(
            id=1,
            slug="test",
            external_db=None,
            external_sheets=None,
            external_excel=None,
            external_alegra=None,
            json_sources={},
            report_config=None,
        )
        prompt = await _build_system_prompt(
            None,
            tenant,
            "hola",
            "BASE",
            SourcePolicy(restricted=True, allowed=frozenset()),
            project_instructions="Responde con tablas y cita el período.",
        )
        assert "## Instrucciones del proyecto" in prompt
        assert "Responde con tablas" in prompt
