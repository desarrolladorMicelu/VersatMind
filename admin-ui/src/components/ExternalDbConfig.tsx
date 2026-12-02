import { useState } from "react";
import { Check, Database, Eye, EyeOff, X, Loader2, ScanSearch } from "lucide-react";
import { externalDbApi } from "../lib/api";
import type { ExternalDbPayload } from "../lib/api";

type Status =
  | "idle"
  | "testing"
  | "tested"
  | "error"
  | "discovering"
  | "discovered";

function ExternalDbConfig({
  value,
  onChange,
  tenantId,
}: {
  value: ExternalDbPayload | null;
  onChange: (v: ExternalDbPayload | null) => void;
  tenantId?: number;
}) {
  const [local, setLocal] = useState<ExternalDbPayload>(
    value ?? {
      engine: "postgresql",
      host: "",
      port: 5432,
      database: "",
      user: "",
      password: "",
      schema: "public",
      tables: [] as string[],
    }
  );
  const [status, setStatus] = useState<Status>("idle");
  const [errorMessage, setErrorMessage] = useState("");
  const [schemaPreview, setSchemaPreview] = useState(value?.schema_description ?? "");
  const [showPass, setShowPass] = useState(false);
  const [availableTables, setAvailableTables] = useState<string[]>([]);
  const [tablesBusy, setTablesBusy] = useState(false);

  const isEdit = tenantId !== undefined;

  const setField = (k: keyof ExternalDbPayload, v: string | number | string[]) => {
    const next = { ...local, [k]: v };
    setLocal(next);
    onChange(next);
    setStatus("idle");
  };

  const handleTest = async () => {
    if (!tenantId) return;
    setStatus("testing");
    setErrorMessage("");
    try {
      const res = await externalDbApi.testConnection(tenantId, local);
      if (res.ok) {
        setStatus("tested");
      } else {
        setStatus("error");
        setErrorMessage(res.error ?? "No se pudo conectar a la base de datos externa.");
      }
    } catch (e: unknown) {
      setStatus("error");
      setErrorMessage(
        (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
          (e as Error)?.message ??
          "Error de conexión."
      );
    }
  };

  const handleDiscover = async () => {
    if (!tenantId) return;
    setStatus("discovering");
    setErrorMessage("");
    setSchemaPreview("");
    try {
      const res = await externalDbApi.discoverSchema(tenantId, local);
      if (res.schema_description) {
        setSchemaPreview(res.schema_description);
        const next = { ...local, schema_description: res.schema_description };
        setLocal(next);
        onChange(next);
        setStatus("discovered");
      } else {
        setStatus("error");
        setErrorMessage(res.error ?? "No se pudo detectar el esquema de la base de datos.");
      }
    } catch (e: unknown) {
      setStatus("error");
      setErrorMessage(
        (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
          (e as Error)?.message ??
          "Error al detectar el esquema."
      );
    }
  };

  const handleListTables = async () => {
    if (!tenantId) return;
    setTablesBusy(true);
    setErrorMessage("");
    try {
      const res = await externalDbApi.listTables(tenantId, local);
      if (res.ok && res.tables) {
        setAvailableTables(res.tables);
      } else {
        setAvailableTables([]);
        setErrorMessage(res.error ?? "No se pudieron listar las tablas.");
      }
    } catch (e: unknown) {
      setAvailableTables([]);
      setErrorMessage(
        (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
          (e as Error)?.message ??
          "Error listando tablas."
      );
    } finally {
      setTablesBusy(false);
    }
  };

  const toggleTable = (name: string) => {
    const current = local.tables ?? [];
    const next = current.includes(name)
      ? current.filter((t) => t !== name)
      : [...current, name];
    setField("tables", next);
  };

  return (
    <div className="overflow-hidden rounded-xl border border-[var(--color-border-subtle)] bg-[var(--color-surface)]">
      <div className="px-4 py-2.5 border-b border-[var(--color-border-subtle)] bg-[var(--color-bg-elevated)] flex items-center gap-2">
        <Database className="w-3 h-3 text-[var(--color-accent-strong)]" />
        <span className="section-tag">BASE DE DATOS EXTERNA · POSTGRESQL</span>
      </div>

      <div className="p-4 grid grid-cols-2 gap-4">
        {/* Engine */}
        <div>
          <label className="label">Motor</label>
          <select
            className="input text-xs"
            value={local.engine}
            onChange={(e) => setField("engine", e.target.value)}
          >
            <option value="postgresql">PostgreSQL</option>
          </select>
          <p className="text-xs text-[var(--color-text)] mt-1.5">
            Solo PostgreSQL, solo lectura. OFIMA (SQL Server) se configura en la sección
            SQL Server OFIMA, no aquí.
          </p>
        </div>

        {/* Puerto */}
        <div>
          <label className="label">Puerto</label>
          <input
            className="input text-xs"
            type="number"
            value={local.port || ""}
            placeholder="5432"
            onChange={(e) => setField("port", parseInt(e.target.value) || 5432)}
          />
        </div>

        <div>
                <label className="label">Servidor / IP</label>
          <input
            className="input text-xs"
            placeholder="db.cliente.com"
            value={local.host}
            onChange={(e) => setField("host", e.target.value)}
          />
        </div>

        <div>
          <label className="label">Base de datos</label>
          <input
            className="input text-xs"
            placeholder="nombre_bd"
            value={local.database}
            onChange={(e) => setField("database", e.target.value)}
          />
        </div>

        <div>
                <label className="label">Esquema (opcional)</label>
          <input
            className="input text-xs"
            placeholder="public"
            value={local.schema ?? ""}
            onChange={(e) => setField("schema", e.target.value)}
          />
          <p className="text-xs text-[var(--color-text)] mt-1.5">
            Si la base tiene varios esquemas, indicá cuál usar (default: public)
          </p>
        </div>

        {/* Selección de tablas */}
        <div className="col-span-2">
          <label className="label">Tablas a analizar (opcional)</label>
          <div className="flex items-center gap-2">
            <button
              type="button"
              className="btn-secondary"
              disabled={tablesBusy}
              onClick={handleListTables}
            >
              {tablesBusy && <Loader2 className="w-3 h-3 animate-spin" />}
              LISTAR TABLAS
            </button>
            {local.tables && local.tables.length > 0 && (
              <span className="text-xs text-[var(--color-accent-strong)]">
                {local.tables.length} seleccionada(s)
              </span>
            )}
          </div>

          {availableTables.length > 0 && (
            <div className="mt-2 max-h-40 overflow-y-auto border border-[var(--color-border-subtle)] bg-[var(--color-surface)] p-2 grid grid-cols-2 gap-1">
              {availableTables.map((t) => {
                const checked = (local.tables ?? []).includes(t);
                return (
                  <label
                    key={t}
                    className={`flex items-center gap-2 text-xs px-2 py-1 cursor-pointer hover:bg-[var(--color-bg)] ${
                      checked ? "text-[var(--color-accent-strong)]" : "text-[var(--color-text)]"
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleTable(t)}
                    />
                    {t}
                  </label>
                );
              })}
            </div>
          )}
          <p className="text-xs text-[var(--color-text)] mt-1.5">
                  Si dejás vacío se analizan todas las tablas del esquema. Si elegís
            algunas, "Detectar esquema" se enfocará solo en ellas.
          </p>
        </div>

        <div>
          <label className="label">Usuario</label>
          <input
            className="input text-xs"
            placeholder="db_read"
            value={local.user}
            onChange={(e) => setField("user", e.target.value)}
          />
        </div>

        <div>
          <label className="label">
            Contraseña
            {value && <span className="text-[var(--color-text)] ml-2">(vacío conserva la guardada)</span>}
          </label>
          <div className="relative">
            <input
              className="input pr-10 text-xs"
              placeholder="••••••••"
              type={showPass ? "text" : "password"}
              value={local.password}
              onChange={(e) => setField("password", e.target.value)}
            />
            <button
              type="button"
              onClick={() => setShowPass((v) => !v)}
              className="absolute right-3 top-1/2 -translate-y-1/2 text-[var(--color-text)] hover:text-[var(--color-text)] transition-colors"
            >
              {showPass ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
            </button>
          </div>
        </div>

        {/* En creación la conexión se valida al guardar; en edición hay acciones */}
        {isEdit ? (
          <>
            <div className="col-span-2 flex items-center gap-3">
              <button
                type="button"
                className="btn-secondary"
                disabled={status === "testing"}
                onClick={handleTest}
              >
                {status === "testing" && <Loader2 className="w-3 h-3 animate-spin" />}
                PROBAR CONEXIÓN
              </button>
              <button
                type="button"
                className="btn-secondary"
                disabled={status === "discovering"}
                onClick={handleDiscover}
              >
                {status === "discovering" && <Loader2 className="w-3 h-3 animate-spin" />}
                <ScanSearch className="w-3 h-3" />
                DETECTAR ESQUEMA
              </button>

              {status === "tested" && (
                <span className="flex items-center gap-1.5 text-xs text-[var(--color-accent-strong)]">
                  <Check className="w-3.5 h-3.5" /> Conexión exitosa
                </span>
              )}
              {status === "discovered" && (
                <span className="flex items-center gap-1.5 text-xs text-[var(--color-accent-strong)]">
                  <Check className="w-3.5 h-3.5" /> Esquema detectado — se guardará con el cliente
                </span>
              )}
              {status === "error" && errorMessage && (
                <span className="flex items-center gap-1.5 text-xs text-red-700 break-all">
                  <X className="w-3.5 h-3.5 flex-shrink-0" /> {errorMessage}
                </span>
              )}
            </div>

            {schemaPreview ? (
              <div className="col-span-2">
                <label className="label">Esquema detectado — editable (se guarda con el cliente)</label>
                <textarea
                  className="text-xs text-[var(--color-text)] p-3 border border-[var(--color-border-subtle)] bg-[var(--color-surface)] min-h-[160px] resize-y w-full"
                  value={schemaPreview}
                  onChange={(e) => {
                    setSchemaPreview(e.target.value);
                    const next = { ...local, schema_description: e.target.value };
                    setLocal(next);
                    onChange(next);
                  }}
                />
                <p className="text-xs text-[var(--color-text)] mt-1.5">
                  Podés corregir lo que la IA detectó (quitar tablas/JOINs que no correspondan)
                  antes de guardar el cliente.
                </p>
              </div>
            ) : null}
          </>
        ) : (
          <p className="col-span-2 text-xs text-[var(--color-text)] leading-relaxed">
            La conexión se probará automáticamente al guardar el cliente. El esquema se
            detecta después: edita el cliente y usa «Detectar esquema».
          </p>
        )}
      </div>
    </div>
  );
}

export default ExternalDbConfig;