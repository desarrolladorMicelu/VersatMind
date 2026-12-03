import axios from "axios";

const api = axios.create({
  baseURL: "/api/admin",
  withCredentials: true,
  headers: { "Content-Type": "application/json" },
});

api.interceptors.response.use(
  (r) => r,
  (err) => Promise.reject(err)
);

export default api;

// ── Tipos ─────────────────────────────────────────────────────────────────────

export interface ExternalDbPayload {
  engine: string;
  host: string;
  port: number;
  database: string;
  user: string;
  password: string;
  schema?: string;
  tables?: string[];
  schema_description?: string;
}

export interface ExternalDbInfo {
  engine: string;
  host: string;
  port: number;
  database: string;
  user: string;
  schema: string;
  tables: string[];
  schema_description?: string;
}

export interface ExternalSheetsPayload {
  spreadsheet_url: string;
  credentials?: Record<string, unknown>;
  schema_description?: string;
}

export interface ExternalSheetsInfo {
  spreadsheet_url: string;
  spreadsheet_id: string;
  schema_description?: string;
}

export interface JsonSourceConfig {
  url?: string;
  is_active?: boolean;
}

export interface JsonSourcesPayload {
  precios?: JsonSourceConfig;
  historial?: JsonSourceConfig;
}
export interface Tenant {
  id: number;
  name: string;
  slug: string;
  is_active: boolean;
  bot_token_hint: string;
  webhook_url: string;
  admin_chat_id: number;
  sqlserver_host: string;
  sqlserver_db: string;
  sqlserver_user: string;
  sqlserver_driver: string;
  external_db_configured: boolean;
  external_db_engine: string | null;
  external_db: ExternalDbInfo | null;
  external_sheets_configured: boolean;
  external_sheets_spreadsheet: string;
  external_sheets: ExternalSheetsInfo | null;
  external_alegra_configured: boolean;
  external_alegra: AlegraInfo | null;
  external_excel_configured: boolean;
  external_excel: ExternalExcelInfo | null;
  json_sources_configured: boolean;
  json_sources: JsonSourcesPayload;
  report_config_configured: boolean;
  report_config: ReportConfigInfo | null;
  created_at: string | null;
}

export interface TenantPayload {
  name: string;
  slug: string;
  bot_token: string;
  webhook_url: string;
  admin_chat_id: number;
  sqlserver_host: string;
  sqlserver_db: string;
  sqlserver_user: string;
  sqlserver_password: string;
  sqlserver_driver: string;
  external_db?: ExternalDbPayload;
  external_sheets?: ExternalSheetsPayload;
  external_alegra?: AlegraPayload;
  external_excel?: ExternalExcelPayload;
  json_sources?: JsonSourcesPayload;
  report_config?: ReportConfig;
}

// ── Tenants API ───────────────────────────────────────────────────────────────


export interface TenantDatabaseInfo {
  id: number;
  alias: string;
  label: string;
  engine: string;
  is_active: boolean;
  host: string;
  port: number;
  database: string;
  user: string;
  schema_name: string;
  tables: string[];
  schema_description: string | null;
}

export interface TenantDatabasePayload {
  alias: string;
  label: string;
  engine: string;
  host: string;
  port: number;
  database: string;
  user: string;
  password: string;
  schema_name: string;
  tables: string[];
  schema_description?: string | null;
  is_active: boolean;
}

export const tenantsApi = {
  list: () => api.get<Tenant[]>("/tenants").then((r) => r.data),
  create: (payload: TenantPayload) => api.post("/tenants", payload).then((r) => r.data),
  update: (id: number, payload: Partial<TenantPayload> & { is_active?: boolean }) =>
    api.put(`/tenants/${id}`, payload).then((r) => r.data),
  remove: (id: number) => api.delete(`/tenants/${id}`).then((r) => r.data),
  testJsonSource: (kind: "precios" | "historial", url: string) =>
    api.post("/tenants/json-sources/test", { kind, url }).then((r) => r.data),
};


export const tenantDatabasesApi = {
  list: (tenantId: number) => api.get<TenantDatabaseInfo[]>(`/tenants/${tenantId}/databases`).then((r) => r.data),
  create: (tenantId: number, payload: TenantDatabasePayload) =>
    api.post(`/tenants/${tenantId}/databases`, payload).then((r) => r.data),
  update: (tenantId: number, id: number, payload: TenantDatabasePayload) =>
    api.put(`/tenants/${tenantId}/databases/${id}`, payload).then((r) => r.data),
  remove: (tenantId: number, id: number) =>
    api.delete(`/tenants/${tenantId}/databases/${id}`).then((r) => r.data),
  test: (tenantId: number, payload: TenantDatabasePayload) =>
    api.post(`/tenants/${tenantId}/databases/test`, payload).then((r) => r.data),
  discover: (tenantId: number, payload: TenantDatabasePayload) =>
    api.post(`/tenants/${tenantId}/databases/discover`, payload).then((r) => r.data),
};

// ── Super admins (acceso total al sistema) ────────────────────────────────────

export interface SuperAdminAccount {
  id: number | null;
  username: string;
  source: "env" | "panel";
  is_active: boolean;
  created_by: string;
  created_at: string | null;
  is_self: boolean;
  immutable: boolean;
}

export const superAdminsApi = {
  list: () => api.get<SuperAdminAccount[]>("/superadmins").then((r) => r.data),
  create: (username: string, password: string) =>
    api.post("/superadmins", { username, password }).then((r) => r.data),
  update: (id: number, payload: { password?: string; is_active?: boolean }) =>
    api.patch(`/superadmins/${id}`, payload).then((r) => r.data),
  remove: (id: number) => api.delete(`/superadmins/${id}`).then((r) => r.data),
};

// ── Base de datos externa ─────────────────────────────────────────────────────

export const externalDbApi = {
  testConnection: (tenantId: number, payload: ExternalDbPayload) =>
    api.post(`/tenants/${tenantId}/test-external-db`, payload).then((r) => r.data),
  discoverSchema: (tenantId: number, payload: ExternalDbPayload) =>
    api.post(`/tenants/${tenantId}/discover-schema`, payload).then((r) => r.data),
  listTables: (tenantId: number, payload: ExternalDbPayload) =>
    api.post(`/tenants/${tenantId}/list-external-tables`, payload).then((r) => r.data),
};

// ── SQL Server OFIMA ──────────────────────────────────────────────────────────

export interface OfimaTestPayload {
  host: string;
  database: string;
  user: string;
  password: string;
  driver: string;
}

export interface OfimaTableInfo {
  schema: string;
  name: string;
  type: "table" | "view";
  estimated_rows?: number;
}

export interface OfimaTestResult {
  ok: boolean;
  error?: string;
  database?: string;
  login?: string;
  version?: string;
  tables?: OfimaTableInfo[];
  table_count?: number;
  tables_error?: string;
}

export const ofimaApi = {
  testConnection: (payload: OfimaTestPayload, tenantId?: number) =>
    api
      .post<OfimaTestResult>(
        tenantId ? `/tenants/${tenantId}/test-ofima` : "/tenants/test-ofima",
        payload
      )
      .then((r) => r.data),
};

// ── Google Sheets externa ──────────────────────────────────────────────────

export const externalSheetsApi = {
  testConnection: (tenantId: number, payload: ExternalSheetsPayload) =>
    api.post(`/tenants/${tenantId}/test-sheets`, payload).then((r) => r.data),
  discoverSheets: (tenantId: number, payload: ExternalSheetsPayload) =>
    api.post(`/tenants/${tenantId}/discover-sheets`, payload).then((r) => r.data),
};

// ── Alegra (MCP) ─────────────────────────────────────────────────────────

export interface AlegraPayload {
  email: string;
  token: string;
  groups?: string[];
  schema_description?: string;
}

export interface AlegraInfo {
  email: string;
  schema_description?: string;
}

// ── Reportes contables ─────────────────────────────────────────────────────

export interface ReportConfig {
  company_name: string;
  company_logo?: string;
  sections: string[];
  additional_instructions?: string;
  template_style?: string;
}

export interface ReportConfigInfo {
  company_name: string;
  sections: string[];
  additional_instructions?: string;
}

export const alegraApi = {
  testConnection: (tenantId: number, payload: AlegraPayload) =>
    api.post(`/tenants/${tenantId}/alegra/test`, payload).then((r) => r.data),
  discoverTools: (tenantId: number, payload: AlegraPayload) =>
    api.post(`/tenants/${tenantId}/alegra/discover`, payload).then((r) => r.data),
};

// ── Excel externo (OneDrive/SharePoint) ─────────────────────────────────────

export interface ExternalExcelPayload {
  file_id?: string;
  file_name?: string;
  file_url?: string;
  schema_description?: string;
}

export interface ExternalExcelInfo {
  file_id: string;
  file_name: string;
  file_url: string;
  schema_description?: string;
}

export const externalExcelApi = {
  getAuthUrl: (tenantId: number) =>
    api.get(`/tenants/${tenantId}/excel-auth-url`).then((r) => r.data),
  listFiles: (tenantId: number) =>
    api.post(`/tenants/${tenantId}/list-excel-files`).then((r) => r.data),
  resolveFile: (tenantId: number, payload: ExternalExcelPayload) =>
    api.post(`/tenants/${tenantId}/resolve-excel`, payload).then((r) => r.data),
  testConnection: (tenantId: number, payload: ExternalExcelPayload) =>
    api.post(`/tenants/${tenantId}/test-excel`, payload).then((r) => r.data),
  discoverSheets: (tenantId: number, payload: ExternalExcelPayload) =>
    api.post(`/tenants/${tenantId}/discover-excel`, payload).then((r) => r.data),
};

// ── Integraciones (Outlook / Google) ──────────────────────────────────────────

export interface IntegrationProviderStatus {
  provider: "outlook" | "google";
  label: string;
  configured: boolean;
  connected: boolean;
  account_email: string | null;
  status: string | null;
  connection_id: number | null;
  last_error: string | null;
}

export const integrationsApi = {
  providers: (tenantId: number) =>
    api
      .get<IntegrationProviderStatus[]>("/integrations/providers", { params: { tenant_id: tenantId } })
      .then((r) => r.data),
  start: (tenantId: number, provider: string) =>
    api
      .get<{ authorize_url: string; provider: string }>(`/integrations/${provider}/start`, {
        params: { tenant_id: tenantId },
      })
      .then((r) => r.data),
  test: (tenantId: number, connectionId: number) =>
    api
      .post(`/integrations/connections/${connectionId}/test`, null, { params: { tenant_id: tenantId } })
      .then((r) => r.data),
  remove: (tenantId: number, connectionId: number) =>
    api
      .delete(`/integrations/connections/${connectionId}`, { params: { tenant_id: tenantId } })
      .then((r) => r.data),
};

// ── Consumo de tokens ─────────────────────────────────────────────────────────

export interface UsageSettings {
  tenant_id?: number;
  threshold_usd: number;
  period: "month" | "total";
  auto_pause: boolean;
  notify_telegram: boolean;
  notify_email: boolean;
  admin_email: string | null;
}

export interface UsageUserRow {
  chat_id: number;
  user_id: number | null;
  username: string | null;
  role_name: string;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  cost_usd: number;
  is_active: boolean;
  is_paused: boolean;
  paused_reason: string | null;
  has_alert: boolean;
  over_threshold: boolean;
  last_activity: string | null;
}

export interface UsageUsersResponse extends UsageSettings {
  currency: string;
  totals: {
    total_tokens: number;
    prompt_tokens: number;
    completion_tokens: number;
    total_cost_usd: number;
    users_count: number;
    over_threshold_count: number;
    paused_count: number;
  };
  usuarios: UsageUserRow[];
}

export interface UsageGlobalRow {
  tenant_id: number;
  name: string;
  slug: string;
  is_active: boolean;
  total_tokens: number;
  total_cost_usd: number;
  users_count: number;
  over_threshold_count: number;
  paused_count: number;
  threshold_usd: number;
}

export interface UsageGlobalResponse {
  currency: string;
  totals: {
    total_cost_usd: number;
    total_tokens: number;
    tenants_count: number;
    over_threshold_count: number;
  };
  tenants: UsageGlobalRow[];
}

export interface UsageHistoryRow {
  id: number;
  tenant_id: number;
  tenant_name: string;
  chat_id: number | null;
  user_id: number | null;
  username: string | null;
  model: string;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  cost_usd: number;
  source: string;
  created_at: string | null;
}

export interface UsageHistoryResponse {
  total: number;
  limit: number;
  offset: number;
  rows: UsageHistoryRow[];
}

export interface UsageAlertRow {
  id: number;
  tenant_id: number;
  tenant_name: string;
  chat_id: number;
  user_id: number | null;
  username: string | null;
  threshold_usd: number;
  total_cost_usd: number;
  total_tokens: number;
  period_key: string;
  status: string;
  notified: boolean;
  created_at: string | null;
  acknowledged_at: string | null;
}

// ── Prompts programados ───────────────────────────────────────────────────────

export type Frequency = "daily" | "weekly" | "custom";

export interface ScheduledPrompt {
  id: number;
  tenant_id: number;
  name: string;
  description: string;
  prompt: string;
  chat_id: number;
  chat_label: string;
  send_to_all: boolean;
  frequency: Frequency;
  cron_expression: string;
  timezone: string;
  is_active: boolean;
  last_run_at: string | null;
  last_status: string | null;
  last_error: string | null;
  created_at: string | null;
  next_run_at?: string | null;
}

export interface ScheduledPromptPayload {
  name: string;
  description?: string;
  prompt: string;
  chat_id: number;
  chat_label?: string;
  send_to_all: boolean;
  frequency: Frequency;
  hour: number;
  minute: number;
  weekday: number;
  cron_expression?: string | null;
  timezone?: string;
  is_active: boolean;
}

export interface PromptVariable {
  key: string;
  desc: string;
}

export interface Destino {
  chat_id: number;
  label: string;
  type: "user" | "group";
  username: string | null;
}

export const promptsApi = {
  list: (tenantId: number) =>
    api.get<ScheduledPrompt[]>("/prompts", { params: { tenant_id: tenantId } }).then((r) => r.data),
  create: (tenantId: number, payload: ScheduledPromptPayload) =>
    api.post<ScheduledPrompt>("/prompts", payload, { params: { tenant_id: tenantId } }).then((r) => r.data),
  update: (tenantId: number, id: number, payload: Partial<ScheduledPromptPayload>) =>
    api.put<ScheduledPrompt>(`/prompts/${id}`, payload, { params: { tenant_id: tenantId } }).then((r) => r.data),
  toggle: (tenantId: number, id: number) =>
    api.patch(`/prompts/${id}/toggle`, null, { params: { tenant_id: tenantId } }).then((r) => r.data),
  remove: (tenantId: number, id: number) =>
    api.delete(`/prompts/${id}`, { params: { tenant_id: tenantId } }).then((r) => r.data),
  runNow: (tenantId: number, id: number) =>
    api
      .post<{ ok: boolean; text?: string; error?: string; rendered_prompt?: string; destinos?: number }>(
        `/prompts/${id}/run`,
        null,
        { params: { tenant_id: tenantId } }
      )
      .then((r) => r.data),
  preview: (tenantId: number, prompt: string) =>
    api.post<{ rendered: string }>("/prompts/preview", { prompt }, { params: { tenant_id: tenantId } }).then((r) => r.data),
  variables: () => api.get<PromptVariable[]>("/prompts/variables").then((r) => r.data),
  destinos: (tenantId: number) =>
    api.get<Destino[]>("/destinos", { params: { tenant_id: tenantId } }).then((r) => r.data),
};

// ── Base de conocimiento ──────────────────────────────────────────────────────

export interface KnowledgeEntry {
  id: number;
  tenant_id: number;
  title: string;
  content: string;
  source: string;
  tags: string;
  is_active: boolean;
  created_at: string | null;
  updated_at: string | null;
}

export interface KnowledgePayload {
  title: string;
  content: string;
  source?: string;
  tags?: string;
}

export const knowledgeApi = {
  list: (tenantId: number) =>
    api.get<KnowledgeEntry[]>("/conocimiento", { params: { tenant_id: tenantId } }).then((r) => r.data),
  create: (tenantId: number, payload: KnowledgePayload) =>
    api.post<KnowledgeEntry>("/conocimiento", payload, { params: { tenant_id: tenantId } }).then((r) => r.data),
  update: (tenantId: number, id: number, payload: Partial<KnowledgePayload> & { is_active?: boolean }) =>
    api.put<KnowledgeEntry>(`/conocimiento/${id}`, payload, { params: { tenant_id: tenantId } }).then((r) => r.data),
  toggle: (tenantId: number, id: number) =>
    api.patch(`/conocimiento/${id}/toggle`, null, { params: { tenant_id: tenantId } }).then((r) => r.data),
  remove: (tenantId: number, id: number) =>
    api.delete(`/conocimiento/${id}`, { params: { tenant_id: tenantId } }).then((r) => r.data),
};

export const consumoApi = {
  global: (params?: { date_from?: string; date_to?: string }) =>
    api.get<UsageGlobalResponse>("/consumo/global", { params }).then((r) => r.data),
  usuarios: (tenantId: number, params?: { date_from?: string; date_to?: string }) =>
    api
      .get<UsageUsersResponse>("/consumo/usuarios", { params: { tenant_id: tenantId, ...params } })
      .then((r) => r.data),
  config: (tenantId: number) =>
    api.get<UsageSettings>("/consumo/config", { params: { tenant_id: tenantId } }).then((r) => r.data),
  updateConfig: (tenantId: number, payload: UsageSettings) =>
    api.put("/consumo/config", payload, { params: { tenant_id: tenantId } }).then((r) => r.data),
  historial: (params: {
    tenant_id?: number;
    chat_id?: number;
    date_from?: string;
    date_to?: string;
    source?: string;
    limit?: number;
    offset?: number;
  }) => api.get<UsageHistoryResponse>("/consumo/historial", { params }).then((r) => r.data),
  alertas: (params?: { tenant_id?: number; status_filter?: string }) =>
    api.get<UsageAlertRow[]>("/consumo/alertas", { params }).then((r) => r.data),
  reconocerAlerta: (alertId: number) =>
    api.patch(`/consumo/alertas/${alertId}/reconocer`).then((r) => r.data),
  pausar: (tenantId: number, chatId: number, reason?: string) =>
    api
      .post(`/consumo/usuarios/${chatId}/pausar`, { reason }, { params: { tenant_id: tenantId } })
      .then((r) => r.data),
  reanudar: (tenantId: number, chatId: number) =>
    api.post(`/consumo/usuarios/${chatId}/reanudar`, null, { params: { tenant_id: tenantId } }).then((r) => r.data),
};

// ── Reuniones (grabación + transcripción + resumen) ───────────────────────────

export type MeetingStatus = "recording" | "processing" | "ready" | "error";

export interface MeetingSummary {
  resumen_general?: string;
  puntos_clave?: string[];
  decisiones?: string[];
  tareas?: { tarea: string; responsable: string }[];
}

export interface Meeting {
  id: number;
  tenant_id: number;
  created_by: string;
  title: string;
  language: string;
  status: MeetingStatus;
  audio_format: string;
  duration_seconds: number | null;
  started_at: string | null;
  finished_at: string | null;
  transcript: string | null;
  summary: MeetingSummary | null;
  error_message: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export type MeetingLanguage = "es" | "en";

export const meetingsApi = {
  list: (tenantId: number) =>
    api.get<Meeting[]>("/meetings", { params: { tenant_id: tenantId } }).then((r) => r.data),
  create: (tenantId: number, title: string, language: MeetingLanguage) =>
    api
      .post<Meeting>("/meetings", { title, language }, { params: { tenant_id: tenantId } })
      .then((r) => r.data),
  get: (tenantId: number, id: number) =>
    api.get<Meeting>(`/meetings/${id}`, { params: { tenant_id: tenantId } }).then((r) => r.data),
  uploadChunk: (
    tenantId: number,
    id: number,
    seq: number,
    durationMs: number,
    blob: Blob,
    silent?: boolean
  ) => {
    const form = new FormData();
    form.append("audio", blob, `chunk-${seq}`);
    form.append("seq", String(seq));
    form.append("duration_ms", String(durationMs));
    if (silent) form.append("silent", "1");
    return api
      .post<{ ok: boolean; seq: number }>(`/meetings/${id}/chunks`, form, {
        params: { tenant_id: tenantId },
        // Importante: sin esto, axios 1.x ve el Content-Type "application/json"
        // de la instancia y serializa el FormData como JSON (formDataToJSON),
        // rompiendo el multipart → 422. Con multipart/form-data el navegador
        // agrega el boundary automáticamente.
        headers: { "Content-Type": "multipart/form-data" },
      })
      .then((r) => r.data);
  },
  finish: (tenantId: number, id: number) =>
    api
      .post<{ ok: boolean; status: MeetingStatus }>(`/meetings/${id}/finish`, null, {
        params: { tenant_id: tenantId },
      })
      .then((r) => r.data),
  transcript: (tenantId: number, id: number) =>
    api
      .get<{ transcript: string; segments: { seq: number; text: string }[] }>(
        `/meetings/${id}/transcript`,
        { params: { tenant_id: tenantId } }
      )
      .then((r) => r.data),
  audioUrl: (tenantId: number, id: number) =>
    `/api/admin/meetings/${id}/audio?tenant_id=${tenantId}`,
};

// -- Proyectos compartidos ----------------------------------------------------

export type ProjectRole = "owner" | "editor" | "viewer";

export interface ProjectMemberInfo {
  portal_user_id: number;
  username: string;
  full_name: string | null;
  role: ProjectRole;
  tenant_role: string | null;
}

export interface ProjectSourceInfo {
  id: number;
  kind: string;
  source_key: string;
  display_name: string;
}

export interface ProjectSummary {
  id: number;
  tenant_id: number;
  name: string;
  description: string | null;
  status: string;
  my_role: ProjectRole;
  can_manage: boolean;
  can_chat: boolean;
  created_at: string | null;
  updated_at: string | null;
}

export interface ProjectDetail extends ProjectSummary {
  instructions: string | null;
  created_by: number | null;
  members: ProjectMemberInfo[];
  sources: ProjectSourceInfo[];
}

export interface ProjectCandidate {
  id: number;
  username: string;
  full_name: string | null;
  role_name: string;
}

export const projectsApi = {
  list: (tenantId: number) =>
    api.get<ProjectSummary[]>("/projects", { params: { tenant_id: tenantId } }).then((r) => r.data),
  create: (tenantId: number, payload: { name: string; description?: string; instructions?: string }) =>
    api.post<ProjectDetail>("/projects", payload, { params: { tenant_id: tenantId } }).then((r) => r.data),
  get: (tenantId: number, id: number) =>
    api.get<ProjectDetail>(`/projects/${id}`, { params: { tenant_id: tenantId } }).then((r) => r.data),
  update: (tenantId: number, id: number, payload: { name?: string; description?: string; instructions?: string }) =>
    api.patch<ProjectDetail>(`/projects/${id}`, payload, { params: { tenant_id: tenantId } }).then((r) => r.data),
  archive: (tenantId: number, id: number) =>
    api.post(`/projects/${id}/archive`, null, { params: { tenant_id: tenantId } }).then((r) => r.data),
  availableMembers: (tenantId: number, id: number) =>
    api.get<ProjectCandidate[]>(`/projects/${id}/available-members`, { params: { tenant_id: tenantId } }).then((r) => r.data),
  addMember: (tenantId: number, id: number, portalUserId: number, role: ProjectRole) =>
    api.post<ProjectDetail>(`/projects/${id}/members`, { portal_user_id: portalUserId, role }, { params: { tenant_id: tenantId } }).then((r) => r.data),
  updateMember: (tenantId: number, id: number, portalUserId: number, role: ProjectRole) =>
    api.patch<ProjectDetail>(`/projects/${id}/members/${portalUserId}`, { role }, { params: { tenant_id: tenantId } }).then((r) => r.data),
  removeMember: (tenantId: number, id: number, portalUserId: number) =>
    api.delete<ProjectDetail>(`/projects/${id}/members/${portalUserId}`, { params: { tenant_id: tenantId } }).then((r) => r.data),
  availableSources: (tenantId: number, id: number) =>
    api.get<ProjectSourceInfo[]>(`/projects/${id}/available-sources`, { params: { tenant_id: tenantId } }).then((r) => r.data),
  addSource: (tenantId: number, id: number, dataSourceId: number) =>
    api.post<ProjectDetail>(`/projects/${id}/sources`, { data_source_id: dataSourceId }, { params: { tenant_id: tenantId } }).then((r) => r.data),
  removeSource: (tenantId: number, id: number, sourceId: number) =>
    api.delete<ProjectDetail>(`/projects/${id}/sources/${sourceId}`, { params: { tenant_id: tenantId } }).then((r) => r.data),
};
