import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  ArrowLeft, BarChart3, Check, Download, ExternalLink, Folder, History,
  LayoutDashboard, LogOut, Menu, MessageSquare, MoreHorizontal,
  PanelLeftClose, PanelLeftOpen, Plus, Send, Settings, Square, Trash2, X,
} from "lucide-react";
import api, { projectsApi, type ProjectSummary } from "../lib/api";
import { ProjectsPanel, ProjectSettings } from "../components/ProjectPanels";
import { useAuth } from "../contexts/AuthContext";
import { useTenant } from "../contexts/TenantContext";
import "../chat.css";

interface Conversation {
  id: number;
  title: string;
  project_id: number | null;
  created_at: string | null;
  updated_at: string | null;
}

interface ToolEvent {
  name: string;
  label: string;
  status: "running" | "done";
  ok?: boolean;
}

interface ReportMeta {
  id: number;
  title: string;
  period: string;
  type: string;
  created_at: string | null;
  html_url: string;
  download_url: string;
  pdf_url: string | null;
  can_pdf: boolean;
}

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  author_name?: string | null;
  tools?: ToolEvent[];
  reports?: ReportMeta[];
  streaming?: boolean;
}

type StreamEvent =
  | { type: "status"; stage?: string }
  | { type: "tool"; name: string; label: string; status: "running" | "done"; ok?: boolean }
  | { type: "report"; report: ReportMeta }
  | { type: "delta"; text?: string }
  | { type: "done"; text?: string }
  | { type: "error"; message?: string };

function ReportCard({ report }: { report: ReportMeta }) {
  return (
    <div className="vc-report">
      <div className="vc-report-head">
        <div className="vc-report-icon">
          <BarChart3 size={16} />
        </div>
        <div className="vc-report-copy">
          <p className="vc-report-title">{report.title}</p>
          <p className="vc-report-meta">
            {[report.type !== report.title ? report.type : null, report.period]
              .filter(Boolean)
              .join(" · ")}
          </p>
        </div>
      </div>

      <iframe
        className="vc-report-frame"
        src={report.html_url}
        title={`Vista previa: ${report.title}`}
        sandbox="allow-scripts allow-downloads"
        referrerPolicy="no-referrer"
        loading="lazy"
      />

      <div className="vc-report-actions">
        <a
          className="vc-report-action"
          href={report.html_url}
          target="_blank"
          rel="noopener noreferrer"
        >
          <ExternalLink size={13} /> Abrir
        </a>
        <a className="vc-report-action" href={report.download_url}>
          <Download size={13} /> HTML
        </a>
        {report.can_pdf && report.pdf_url && (
          <a className="vc-report-action" href={report.pdf_url}>
            <Download size={13} /> PDF
          </a>
        )}
      </div>
    </div>
  );
}

type Panel = "config" | "projects" | null;

const SUGGESTIONS = [
  { title: "Resumen de ventas", text: "Dame el resumen de ventas de este mes por canal." },
  { title: "Margen del mes", text: "¿Cómo estuvo el margen este mes comparado con el anterior?" },
  { title: "Productos top", text: "Muéstrame los 10 productos más vendidos del mes." },
  { title: "Indicadores del mes", text: "¿Cómo van los indicadores de este mes?" },
];

function fmtWhen(iso: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  return d.toLocaleDateString("es-CO", { day: "2-digit", month: "short" });
}

export default function Chat() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const { username, role, logout } = useAuth();
  const { tenantId, activeTenant, tenants, adminTenants, setActiveTenant, isSuperAdmin, isPortalUser, isPortalAdmin } = useTenant();

  const [activeId, setActiveId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [stage, setStage] = useState("");
  const [error, setError] = useState("");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [panel, setPanel] = useState<Panel>(null);
  const [activeProject, setActiveProject] = useState<ProjectSummary | null>(null);
  const [projectSettingsId, setProjectSettingsId] = useState<number | null>(null);
  const [manageHistory, setManageHistory] = useState(false);
  const [selectedConversations, setSelectedConversations] = useState<Set<number>>(new Set());
  const [deletingConversations, setDeletingConversations] = useState(false);

  const abortRef = useRef<AbortController | null>(null);
  const scrollerRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLTextAreaElement | null>(null);
  const menuRef = useRef<HTMLDivElement | null>(null);
  const justCreatedRef = useRef(false);

  const { data: conversations = [] } = useQuery({
    queryKey: ["chat-convs", tenantId],
    queryFn: () => api.get<Conversation[]>("/chat/conversations", { params: { tenant_id: tenantId } }).then((r) => r.data),
    enabled: tenantId !== null,
  });

  const { data: projects = [] } = useQuery({
    queryKey: ["projects", tenantId],
    queryFn: () => projectsApi.list(tenantId as number),
    enabled: tenantId !== null && isPortalUser,
  });

  useEffect(() => {
    let cancelled = false;
    if (!tenantId || !activeId) return;
    if (justCreatedRef.current) { justCreatedRef.current = false; return; }
    api
      .get<ChatMessage[]>(`/chat/conversations/${activeId}/messages`, { params: { tenant_id: tenantId } })
      .then((r) => { if (!cancelled) setMessages(r.data); })
      .catch(() => { if (!cancelled) setMessages([]); });
    return () => { cancelled = true; };
  }, [activeId, tenantId]);

  useEffect(() => () => { abortRef.current?.abort(); }, []);

  useEffect(() => {
    const el = scrollerRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, stage]);

  useEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = Math.min(el.scrollHeight, 200) + "px";
  }, [input]);

  useEffect(() => {
    if (!menuOpen) return;
    const onDown = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) setMenuOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [menuOpen]);

  useEffect(() => {
    if (!panel) return;
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.key === "Escape") setPanel(null);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [panel]);

  const updateLastAssistant = (fn: (m: ChatMessage) => ChatMessage) => {
    setMessages((prev) => {
      const copy = [...prev];
      for (let i = copy.length - 1; i >= 0; i--) {
        if (copy[i].role === "assistant") { copy[i] = fn(copy[i]); break; }
      }
      return copy;
    });
  };

  const handleEvent = (evt: StreamEvent) => {
    switch (evt.type) {
      case "status":
        setStage(evt.stage === "thinking" ? "Pensando" : "");
        break;
      case "tool":
        setStage("");
        updateLastAssistant((m) => {
          const tools = [...(m.tools ?? [])];
          if (evt.status === "running") {
            tools.push({ name: evt.name, label: evt.label, status: "running" });
          } else {
            const idx = tools.findIndex((t) => t.name === evt.name && t.status === "running");
            if (idx >= 0) tools[idx] = { ...tools[idx], status: "done", ok: evt.ok };
          }
          return { ...m, tools };
        });
        break;
      case "report":
        updateLastAssistant((m) => ({
          ...m,
          reports: [...(m.reports ?? []), evt.report],
        }));
        break;
      case "delta":
        updateLastAssistant((m) => ({ ...m, content: m.content + (evt.text ?? "") }));
        break;
      case "done":
        updateLastAssistant((m) => ({ ...m, streaming: false }));
        break;
      case "error":
        setError(evt.message ?? "Ocurrió un error.");
        updateLastAssistant((m) => ({ ...m, streaming: false }));
        break;
    }
  };

  const send = async (raw?: string) => {
    const text = (raw ?? input).trim();
    if (!text || streaming || !tenantId) return;
    if (activeProject && !activeProject.can_chat) {
      setError("Tu rol en este proyecto es de solo lectura.");
      return;
    }
    setError("");
    setInput("");
    setSidebarOpen(false);
    setMenuOpen(false);

    let convId = activeId;
    try {
      if (!convId) {
        const r = await api.post<Conversation>(
          "/chat/conversations",
          { project_id: activeProject?.id ?? null },
          { params: { tenant_id: tenantId } },
        );
        convId = r.data.id;
        justCreatedRef.current = true;
        setActiveId(convId);
      }
    } catch {
      setError("No se pudo crear la conversación.");
      return;
    }

    setMessages((prev) => [
      ...prev,
      { role: "user", content: text, author_name: activeProject ? username : null },
      { role: "assistant", content: "", tools: [], streaming: true },
    ]);
    setStreaming(true);
    setStage("Pensando");

    const ctrl = new AbortController();
    abortRef.current = ctrl;

    try {
      const res = await fetch(`/api/admin/chat/stream?tenant_id=${tenantId}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({ conversation_id: convId, message: text, tenant_id: tenantId }),
        signal: ctrl.signal,
      });
      if (!res.ok || !res.body) throw new Error("stream no disponible");

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let reading = true;
      while (reading) {
        const { value, done } = await reader.read();
        if (done) { reading = false; break; }
        buffer += decoder.decode(value, { stream: true });
        const blocks = buffer.split("\n\n");
        buffer = blocks.pop() ?? "";
        for (const block of blocks) {
          const line = block.split("\n").find((l) => l.startsWith("data:"));
          if (!line) continue;
          try { handleEvent(JSON.parse(line.slice(5).trim()) as StreamEvent); } catch { /* ignore */ }
        }
      }
    } catch (e) {
      if ((e as Error)?.name !== "AbortError") {
        setError("Se perdió la conexión con el agente. Intenta de nuevo.");
        updateLastAssistant((m) => ({ ...m, streaming: false }));
      }
    } finally {
      setStreaming(false);
      setStage("");
      abortRef.current = null;
      qc.invalidateQueries({ queryKey: ["chat-convs", tenantId] });
    }
  };

  const stop = () => {
    abortRef.current?.abort();
    setStreaming(false);
    setStage("");
    updateLastAssistant((m) => ({ ...m, streaming: false }));
  };

  const newConversation = () => {
    if (activeProject && !activeProject.can_chat) return;
    stop();
    setManageHistory(false);
    setSelectedConversations(new Set());
    setActiveId(null);
    setMessages([]);
    setError("");
    setSidebarOpen(false);
    setMenuOpen(false);
    inputRef.current?.focus();
  };

  const openProject = (project: ProjectSummary) => {
    stop();
    setManageHistory(false);
    setSelectedConversations(new Set());
    setActiveProject(project);
    setProjectSettingsId(null);
    setActiveId(null);
    setMessages([]);
    setError("");
    setSidebarOpen(false);
    setMenuOpen(false);
    qc.invalidateQueries({ queryKey: ["chat-convs", tenantId] });
  };

  const leaveProject = () => {
    stop();
    setManageHistory(false);
    setSelectedConversations(new Set());
    setActiveProject(null);
    setProjectSettingsId(null);
    setActiveId(null);
    setMessages([]);
    setError("");
  };

  const deleteConversations = async (ids: number[], message: string) => {
    if (ids.length === 0 || deletingConversations) return;
    if (!window.confirm(message)) return;
    setDeletingConversations(true);
    try {
      for (const id of ids) {
        await api.delete(`/chat/conversations/${id}`, { params: { tenant_id: tenantId } });
      }
      if (activeId !== null && ids.includes(activeId)) {
        setActiveId(null);
        setMessages([]);
      }
      setSelectedConversations(new Set());
      qc.invalidateQueries({ queryKey: ["chat-convs", tenantId] });
    } catch {
      setError("No se pudieron eliminar todas las conversaciones. Intenta de nuevo.");
    } finally {
      setDeletingConversations(false);
    }
  };

  const removeConversation = (id: number) =>
    deleteConversations([id], "¿Eliminar esta conversación?");

  const toggleConversation = (id: number) => {
    setSelectedConversations((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleAllConversations = () => {
    if (selectedConversations.size === deletableConversations.length) {
      setSelectedConversations(new Set());
    } else {
      setSelectedConversations(new Set(deletableConversations.map((c) => c.id)));
    }
  };

  const deleteSelectedConversations = () =>
    deleteConversations(
      [...selectedConversations],
      `¿Eliminar ${selectedConversations.size} conversación(es) del historial?`
    );

  const openConversation = (id: number) => {
    const conv = conversations.find((c) => c.id === id);
    if (conv?.project_id) {
      const project = projects.find((p) => p.id === conv.project_id);
      if (!project) return;
      setActiveProject(project);
    } else {
      setActiveProject(null);
    }
    setActiveId(id);
    setSidebarOpen(false);
    setMenuOpen(false);
  };

  const chooseTenant = (id: number) => {
    const tenant = tenants.find((t) => t.id === id);
    if (!tenant) return;
    setActiveTenant(tenant);
    setManageHistory(false);
    setSelectedConversations(new Set());
    setActiveProject(null);
    setProjectSettingsId(null);
    setActiveId(null);
    setMessages([]);
    setError("");
  };

  const openPanel = (next: Panel) => {
    setPanel(next);
    setSidebarOpen(false);
    setMenuOpen(false);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); }
  };

  const activeConversation = conversations.find((c) => c.id === activeId);
  const visibleConversations = activeProject
    ? conversations.filter((c) => c.project_id === activeProject.id)
    : conversations.filter((c) => c.project_id === null);
  const canDeleteConversation = (conv: Conversation) =>
    conv.project_id === null || Boolean(activeProject?.can_manage);
  const deletableConversations = visibleConversations.filter(canDeleteConversation);
  const allConversationsSelected =
    deletableConversations.length > 0 &&
    selectedConversations.size === deletableConversations.length;
  const canWrite = !activeProject || activeProject.can_chat;
  const showEmpty = messages.length === 0;
  const showPanel = !isPortalUser || isPortalAdmin;
  const goToPanel = () => {
    if (isPortalAdmin && activeTenant && !(activeTenant as any).is_admin && adminTenants[0]) {
      setActiveTenant(adminTenants[0]);
    }
    navigate("/");
  };

  if (!tenantId) {
    return (
      <div className="vc-app" style={{ alignItems: "center", justifyContent: "center" }}>
        <div className="vc-empty" style={{ textAlign: "center" }}>
          <div className="vc-empty-mark" style={{ margin: "0 auto var(--space-4)" }}>M</div>
          <h1 className="vc-empty-title">
            {isPortalUser ? "Sin tiendas asignadas" : "Selecciona un cliente"}
          </h1>
          <p className="vc-empty-sub" style={{ margin: "var(--space-3) auto var(--space-6)" }}>
            {isPortalUser
              ? "Pide a tu administrador que te asigne una tienda."
              : "Elige un cliente en el panel para comenzar a conversar."}
          </p>
          {isPortalUser ? (
            <button className="btn-secondary" onClick={async () => { await logout(); navigate("/login"); }}>
              <LogOut size={14} /> Cerrar sesión
            </button>
          ) : (
            <button className="btn-secondary" onClick={() => navigate("/")}>
              <LayoutDashboard size={14} /> Ir al panel
            </button>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="vc-app">
      {sidebarOpen && <div className="vc-overlay show" onClick={() => setSidebarOpen(false)} />}

      <aside className={`vc-sidebar ${collapsed ? "collapsed" : ""} ${sidebarOpen ? "open" : ""}`}>
        <div className="vc-side-top">
          <div className="vc-brand">
            <div className="vc-logo">M</div>
            <div className="vc-brand-text">
              <div className="vc-brand-name">Mind</div>
              <div className="vc-brand-sub">by Versat</div>
            </div>
          </div>
          <button
            className="vc-collapse"
            onClick={() => setCollapsed((v) => !v)}
            title={collapsed ? "Expandir menú" : "Colapsar menú"}
            aria-label={collapsed ? "Expandir menú" : "Colapsar menú"}
          >
            {collapsed ? <PanelLeftOpen size={16} /> : <PanelLeftClose size={16} />}
          </button>
          <button
            className="vc-mobile-close"
            onClick={() => setSidebarOpen(false)}
            aria-label="Cerrar menú"
          >
            <X size={18} />
          </button>
        </div>

        <div className="vc-side-body">
          <button
            className="vc-new"
            onClick={newConversation}
            title={canWrite ? "Nueva conversación" : "Solo lectura en este proyecto"}
            disabled={!canWrite}
          >
            <Plus size={16} />
            <span>Nueva conversación</span>
          </button>

          <nav className="vc-nav" aria-label="Navegación del chat">
            <button className="vc-nav-item" onClick={() => setCollapsed(false)} title="Historial">
              <History className="vc-nav-icon" size={16} />
              <span className="vc-nav-label">Historial</span>
            </button>
            <button
              className={`vc-nav-item ${activeProject ? "active" : ""}`}
              onClick={() => openPanel("projects")}
              title="Proyectos compartidos"
            >
              <Folder className="vc-nav-icon" size={16} />
              <span className="vc-nav-label">Proyectos</span>
              <span className="vc-nav-badge">
                {isPortalUser ? projects.length : "Portal"}
              </span>
            </button>
            <button className="vc-nav-item" onClick={() => openPanel("config")} title="Configuración">
              <Settings className="vc-nav-icon" size={16} />
              <span className="vc-nav-label">Configuración</span>
            </button>
            {showPanel && (
              <>
                <div className="vc-nav-sep" />
                <button className="vc-nav-item" onClick={goToPanel} title="Volver al panel">
                  <LayoutDashboard className="vc-nav-icon" size={16} />
                  <span className="vc-nav-label">Panel de administración</span>
                </button>
              </>
            )}
          </nav>

          {isPortalUser && (
            <>
              <div className="vc-side-section">
                <span>Proyectos</span>
                <button
                  className="vc-side-project-add"
                  onClick={() => openPanel("projects")}
                  title="Nuevo proyecto"
                >
                  <Plus size={13} />
                </button>
              </div>
              <div className="vc-side-project-list">
                {projects.length === 0 ? (
                  <p className="vc-side-empty">Crea un proyecto para compartir chats.</p>
                ) : (
                  projects.map((project) => (
                    <button
                      key={project.id}
                      className={`vc-side-project ${activeProject?.id === project.id ? "active" : ""}`}
                      onClick={() => openProject(project)}
                      title={project.name}
                    >
                      <Folder size={13} />
                      <span className="vc-side-project-name">{project.name}</span>
                    </button>
                  ))
                )}
              </div>
            </>
          )}

          <div className="vc-side-section">
            <span>{activeProject ? "Conversaciones del proyecto" : "Recientes"}</span>
            <div className="vc-side-section-actions">
              {deletableConversations.length > 0 && (
                <button
                  type="button"
                  className={`vc-history-manage ${manageHistory ? "active" : ""}`}
                  onClick={() => {
                    setManageHistory((v) => !v);
                    setSelectedConversations(new Set());
                  }}
                >
                  {manageHistory ? "Listo" : "Gestionar"}
                </button>
              )}
              <span>{visibleConversations.length}</span>
            </div>
          </div>

          {manageHistory && deletableConversations.length > 0 && (
            <div className="vc-history-actions">
              <label className="vc-history-check-all">
                <input
                  type="checkbox"
                  checked={allConversationsSelected}
                  onChange={toggleAllConversations}
                />
                <span>Todos</span>
              </label>
              <button
                type="button"
                className="vc-history-delete"
                disabled={selectedConversations.size === 0 || deletingConversations}
                onClick={deleteSelectedConversations}
              >
                {deletingConversations
                  ? "Eliminando…"
                  : `Eliminar (${selectedConversations.size})`}
              </button>
            </div>
          )}

          <div className="vc-conv-list">
            {visibleConversations.length === 0 ? (
              <p className="vc-side-empty">
                {activeProject
                  ? "Aún no hay conversaciones en este proyecto."
                  : "Tus conversaciones aparecerán aquí."}
              </p>
            ) : (
              visibleConversations.map((c) => {
                const canDelete = canDeleteConversation(c);
                return (
                  <div
                    key={c.id}
                    className={`vc-conv-row ${activeId === c.id ? "active" : ""} ${
                      selectedConversations.has(c.id) ? "selected" : ""
                    }`}
                  >
                    {manageHistory && canDelete && (
                      <input
                        className="vc-conv-check"
                        type="checkbox"
                        checked={selectedConversations.has(c.id)}
                        onChange={() => toggleConversation(c.id)}
                        aria-label={`Seleccionar ${c.title || "conversación"}`}
                      />
                    )}
                    <button
                      className={`vc-conv ${activeId === c.id ? "active" : ""}`}
                      onClick={() =>
                        manageHistory && canDelete
                          ? toggleConversation(c.id)
                          : openConversation(c.id)
                      }
                      title={c.title || "Nueva conversación"}
                    >
                      <MessageSquare className="vc-conv-icon" size={14} />
                      <span className="vc-conv-text">
                        <span className="vc-conv-title">{c.title || "Nueva conversación"}</span>
                        <span className="vc-conv-date">{fmtWhen(c.updated_at)}</span>
                      </span>
                    </button>
                    {!manageHistory && canDelete && (
                      <button
                        type="button"
                        className="vc-conv-delete"
                        onClick={() => removeConversation(c.id)}
                        title="Eliminar conversación"
                        aria-label="Eliminar conversación"
                      >
                        <Trash2 size={13} />
                      </button>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </div>

        <div className="vc-side-foot">
          <button className="vc-tenant" onClick={() => openPanel("config")} title={isPortalUser ? "Cambiar tienda" : "Cambiar cliente"}>
            <span className="vc-tenant-dot" />
            <span className="vc-tenant-text">
              <span className="vc-tenant-label">{isPortalUser ? "Tienda" : "Cliente"}</span>
              <span className="vc-tenant-name">{activeTenant?.name ?? "Tu empresa"}</span>
            </span>
          </button>
        </div>
      </aside>

      <div className="vc-main">
        <header className="vc-header">
          <button className="vc-menu-btn" onClick={() => setSidebarOpen(true)} aria-label="Abrir menú">
            <Menu size={18} />
          </button>

          {showPanel && (
            <button className="vc-back" onClick={goToPanel} title="Volver al panel de administración">
              <ArrowLeft size={16} />
              <span>Panel</span>
            </button>
          )}

          <div className="vc-header-info">
            <div className="vc-header-title">
              {activeConversation?.title
                || (activeProject ? `Nueva conversación en ${activeProject.name}` : "Nueva conversación")}
            </div>
            <div className="vc-header-sub">
              {activeProject
                ? `Proyecto · ${activeTenant?.name ?? "tu empresa"}`
                : `Asistente de ${activeTenant?.name ?? "tu empresa"}`}
            </div>
          </div>

          <div className="vc-header-actions" ref={menuRef}>
            <button
              className="vc-icon-btn"
              onClick={() => setMenuOpen((v) => !v)}
              aria-label="Más opciones"
              aria-expanded={menuOpen}
            >
              <MoreHorizontal size={18} />
            </button>
            {menuOpen && (
              <div className="vc-menu-pop">
                <button className="vc-menu-item" onClick={newConversation}>
                  <Plus size={14} /> Nueva conversación
                </button>
                {activeId !== null && (!activeProject || activeProject.can_manage) && (
                  <button
                    className="vc-menu-item danger"
                    onClick={() => { setMenuOpen(false); removeConversation(activeId); }}
                  >
                    <Trash2 size={14} /> Eliminar conversación
                  </button>
                )}
                <div className="vc-menu-sep" />
                <button className="vc-menu-item" onClick={() => openPanel("config")}>
                  <Settings size={14} /> Configuración
                </button>
              </div>
            )}
          </div>
        </header>

        {activeProject && (
          <div className="vc-project-bar">
            <Folder size={15} className="vc-project-bar-icon" />
            <div className="vc-project-bar-copy">
              <span className="vc-project-bar-name">{activeProject.name}</span>
              <span className="vc-project-bar-meta">
                {activeProject.my_role === "owner"
                  ? "Propietario"
                  : activeProject.my_role === "editor"
                    ? "Editor"
                    : "Solo lectura"}
              </span>
            </div>
            <button
              className="vc-icon-btn"
              onClick={() => setProjectSettingsId(activeProject.id)}
              title="Miembros, fuentes e instrucciones"
              aria-label="Configurar proyecto"
            >
              <Settings size={15} />
            </button>
            <button className="vc-btn-quiet" onClick={leaveProject}>
              Salir
            </button>
          </div>
        )}

        <div className="vc-messages" ref={scrollerRef}>
          {showEmpty ? (
            <div className="vc-empty">
              <div className="vc-empty-mark">M</div>
              <h1 className="vc-empty-title">
                {activeProject ? activeProject.name : "¿En qué puedo ayudarte?"}
              </h1>
              <p className="vc-empty-sub">
                {activeProject
                  ? activeProject.can_chat
                    ? "Este chat es compartido con el equipo del proyecto y sigue sus instrucciones y fuentes."
                    : "Tu rol en este proyecto es de solo lectura. Puedes consultar las conversaciones existentes."
                  : "Pregunta por ventas, márgenes, inventario o cualquier dato de tu negocio. Consulto tus fuentes en tiempo real."}
              </p>
              {canWrite && (
                <div className="vc-suggestions">
                  {SUGGESTIONS.map((s) => (
                    <button key={s.title} className="vc-suggestion" onClick={() => send(s.text)}>
                      <span className="vc-suggestion-title">{s.title}</span>
                      <span className="vc-suggestion-text">{s.text}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <div className="vc-thread">
              {messages.map((m, i) =>
                m.role === "user" ? (
                  <div className="vc-row user" key={i}>
                    {activeProject && (
                      <div className={`vc-project-author ${m.author_name === username ? "self" : ""}`}>
                        {m.author_name || "Miembro del proyecto"}
                      </div>
                    )}
                    <div className="vc-bubble-user">{m.content}</div>
                  </div>
                ) : (
                  <div className="vc-row" key={i}>
                    <div className="vc-avatar">M</div>
                    <div className="vc-assistant">
                      {m.tools && m.tools.length > 0 && (
                        <div className="vc-tools">
                          {m.tools.map((t, ti) => (
                            <span key={ti} className={`vc-tool ${t.status}`}>
                              {t.status === "running" ? <span className="vc-spin" /> : <Check size={12} />}
                              {t.label}
                            </span>
                          ))}
                        </div>
                      )}

                      {m.content ? (
                        <div className="vc-md">
                          <Markdown remarkPlugins={[remarkGfm]}>{m.content}</Markdown>
                          {m.streaming && <span className="vc-cursor" />}
                        </div>
                      ) : (
                        m.streaming && !m.reports?.length && (
                          <p className="vc-thinking-label">{stage || "Pensando…"}</p>
                        )
                      )}

                      {m.reports?.map((report) => (
                        <ReportCard key={report.id} report={report} />
                      ))}
                    </div>
                  </div>
                )
              )}
            </div>
          )}
        </div>

        <div className="vc-composer-wrap">
          <div className="vc-composer-inner">
            {error && <div className="vc-error">{error}</div>}
            <div className="vc-composer">
              <textarea
                ref={inputRef}
                className="vc-input"
                placeholder={canWrite ? "Escribe un mensaje…" : "Solo lectura en este proyecto"}
                value={input}
                rows={1}
                disabled={!canWrite}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={onKeyDown}
              />
              {streaming ? (
                <button className="vc-stop" onClick={stop} title="Detener" aria-label="Detener respuesta">
                  <Square size={14} />
                </button>
              ) : (
                <button
                  className="vc-send"
                  onClick={() => send()}
                  disabled={!input.trim() || !canWrite}
                  title="Enviar"
                  aria-label="Enviar mensaje"
                >
                  <Send size={15} />
                </button>
              )}
            </div>
            <p className="vc-hint">Mind puede cometer errores. Verifica la información importante.</p>
          </div>
        </div>
      </div>

      {panel && (
        <div className="vc-modal-backdrop" onClick={() => setPanel(null)}>
          <div className="vc-modal" onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true">
            <div className="vc-modal-head">
              <div>
                <h2 className="vc-modal-title">{panel === "config" ? "Configuración" : "Proyectos"}</h2>
                <p className="vc-modal-sub">
                  {panel === "config"
                    ? (isPortalUser ? "Cuenta, tienda activa y sesión." : "Cuenta, cliente activo y acceso al panel.")
                    : isPortalUser
                    ? "Un espacio para organizar tus conversaciones."
                    : "Disponible para cuentas de portal."}
                </p>
              </div>
              <button className="vc-icon-btn" onClick={() => setPanel(null)} aria-label="Cerrar">
                <X size={18} />
              </button>
            </div>

            {panel === "config" ? (
              <>
                <div className="vc-modal-body">
                  <div>
                    <div className="vc-settings-row">
                      <span className="vc-settings-label">Cuenta</span>
                      <span className="vc-settings-value">{username}</span>
                    </div>
                    <div className="vc-settings-row">
                      <span className="vc-settings-label">Rol</span>
                      <span className="vc-settings-value">
                        {role === "superadmin"
                          ? "Superadministrador"
                          : role === "portal_user"
                          ? ((activeTenant as any)?.role_name ?? "Usuario")
                          : "Administrador"}
                      </span>
                    </div>
                  </div>

                  {(isSuperAdmin || isPortalUser) && tenants.length > 0 ? (
                    <div className="vc-field">
                      <label className="label" htmlFor="chat-tenant">{isPortalUser ? "Tienda activa" : "Cliente activo"}</label>
                      <select
                        id="chat-tenant"
                        className="vc-select"
                        value={activeTenant?.id ?? ""}
                        onChange={(e) => chooseTenant(Number(e.target.value))}
                      >
                        {tenants.map((t) => (
                          <option key={t.id} value={t.id}>{t.name}</option>
                        ))}
                      </select>
                    </div>
                  ) : (
                    <div className="vc-settings-row">
                      <span className="vc-settings-label">{isPortalUser ? "Tienda" : "Cliente"}</span>
                      <span className="vc-settings-value">{activeTenant?.name ?? "Tu empresa"}</span>
                    </div>
                  )}
                </div>

                <div className="vc-modal-actions">
                  {showPanel && (
                    <button
                      className="btn-primary"
                      onClick={() => { setPanel(null); setSidebarOpen(false); goToPanel(); }}
                    >
                      <LayoutDashboard size={14} /> Ir al panel
                    </button>
                  )}
                  <button
                    className="btn-ghost"
                    onClick={async () => { await logout(); navigate("/login"); }}
                  >
                    <LogOut size={14} /> Cerrar sesión
                  </button>
                </div>
              </>
            ) : isPortalUser ? (
              <ProjectsPanel
                tenantId={tenantId}
                activeProjectId={activeProject?.id ?? null}
                onOpenProject={openProject}
                onClose={() => setPanel(null)}
              />
            ) : (
              <div className="vc-modal-body vc-projects-gate">
                <div className="vc-project-intro">
                  <div className="vc-project-intro-icon"><Folder size={18} /></div>
                  <div>
                    <p className="vc-project-intro-title">Chats compartidos</p>
                    <p className="vc-project-intro-copy">
                      Los proyectos colaborativos se usan desde una cuenta de portal, no desde
                      el acceso de administrador. Así cada persona tiene su propio historial y
                      sus permisos.
                    </p>
                  </div>
                </div>
                <p className="vc-projects-gate-copy">
                  Crea o entra con un usuario de portal para ver los proyectos, compartir
                  conversaciones y trabajar con tu equipo.
                </p>
                <div className="vc-modal-actions">
                  <button
                    className="btn-primary"
                    onClick={() => { setPanel(null); navigate("/usuarios"); }}
                  >
                    Gestionar usuarios del portal
                  </button>
                  <button
                    className="btn-ghost"
                    onClick={async () => { await logout(); navigate("/login"); }}
                  >
                    Entrar con usuario de portal
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {projectSettingsId !== null && (
        <div className="vc-modal-backdrop" onClick={() => setProjectSettingsId(null)}>
          <div
            className="vc-modal wide"
            onClick={(e) => e.stopPropagation()}
            role="dialog"
            aria-modal="true"
          >
            <div className="vc-modal-head">
              <div>
                <h2 className="vc-modal-title">Proyecto</h2>
                <p className="vc-modal-sub">
                  Instrucciones, miembros y fuentes compartidas.
                </p>
              </div>
              <button className="vc-icon-btn" onClick={() => setProjectSettingsId(null)} aria-label="Cerrar">
                <X size={18} />
              </button>
            </div>
            <ProjectSettings
              tenantId={tenantId}
              projectId={projectSettingsId}
              onClose={() => setProjectSettingsId(null)}
              onChanged={(detail) => {
                setActiveProject((current) => current && current.id === detail.id ? { ...current, ...detail } : current);
              }}
              onArchived={() => {
                setActiveProject(null);
                setActiveId(null);
                setMessages([]);
                qc.invalidateQueries({ queryKey: ["projects", tenantId] });
                qc.invalidateQueries({ queryKey: ["chat-convs", tenantId] });
              }}
            />
          </div>
        </div>
      )}
    </div>
  );
}
