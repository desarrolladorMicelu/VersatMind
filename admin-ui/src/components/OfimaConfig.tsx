import { useState } from "react";
import { Check, Database, Eye, EyeOff, Loader2, Search, X } from "lucide-react";
import { ofimaApi } from "../lib/api";
import type { OfimaTestResult } from "../lib/api";

export interface OfimaFields {
  sqlserver_host: string;
  sqlserver_db: string;
  sqlserver_user: string;
  sqlserver_password: string;
  sqlserver_driver: string;
}

type Status = "idle" | "testing" | "ok" | "error";

function OfimaConfig({
  value,
  onChange,
  tenantId,
}: {
  value: OfimaFields;
  onChange: (patch: Partial<OfimaFields>) => void;
  tenantId?: number;
}) {
  const [status, setStatus] = useState<Status>("idle");
  const [errorMessage, setErrorMessage] = useState("");
  const [result, setResult] = useState<OfimaTestResult | null>(null);
  const [showPass, setShowPass] = useState(false);
  const [tableFilter, setTableFilter] = useState("");

  const setField = (key: keyof OfimaFields, next: string) => {
    onChange({ [key]: next });
    setStatus("idle");
    setErrorMessage("");
    setResult(null);
  };

  const canTest =
    Boolean(tenantId) ||
    Boolean(
      value.sqlserver_host &&
        value.sqlserver_db &&
        value.sqlserver_user &&
        value.sqlserver_password
    );

  const handleTest = async () => {
    if (!canTest) return;
    setStatus("testing");
    setErrorMessage("");
    setResult(null);
    try {
      const res = await ofimaApi.testConnection(
        {
          host: value.sqlserver_host,
          database: value.sqlserver_db,
          user: value.sqlserver_user,
          password: value.sqlserver_password,
          driver: value.sqlserver_driver,
        },
        tenantId
      );
      if (res.ok) {
        setStatus("ok");
        setResult(res);
      } else {
        setStatus("error");
        setErrorMessage(res.error ?? "No se pudo conectar a OFIMA.");
      }
    } catch (e: unknown) {
      setStatus("error");
      setErrorMessage(
        (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
          (e as Error)?.message ??
          "Error de conexión con OFIMA."
      );
    }
  };

  const query = tableFilter.trim().toLowerCase();
  const filteredTables = (result?.tables ?? []).filter((table) => {
    const fullName = `${table.schema}.${table.name}`.toLowerCase();
    return !query || fullName.includes(query);
  });

  return (
    <div className="overflow-hidden rounded-xl border border-[var(--color-border-subtle)] bg-[var(--color-surface)]">
      <div className="px-4 py-2.5 border-b border-[var(--color-border-subtle)] bg-[var(--color-bg-elevated)] flex items-center gap-2">
        <Database className="w-3 h-3 text-[var(--color-accent-strong)]" />
        <span className="section-tag">SQL SERVER OFIMA</span>
      </div>

      <div className="p-4 grid grid-cols-2 gap-4">
        <div>
          <label className="label">Host / IP</label>
          <input
            className="input text-xs"
            placeholder="172.200.231.95"
            value={value.sqlserver_host}
            onChange={(e) => setField("sqlserver_host", e.target.value)}
          />
        </div>
        <div>
          <label className="label">Base de datos</label>
          <input
            className="input text-xs"
            placeholder="MICELU"
            value={value.sqlserver_db}
            onChange={(e) => setField("sqlserver_db", e.target.value)}
          />
        </div>
        <div>
          <label className="label">Usuario</label>
          <input
            className="input text-xs"
            placeholder="db_read"
            value={value.sqlserver_user}
            onChange={(e) => setField("sqlserver_user", e.target.value)}
          />
        </div>
        <div>
          <label className="label">
            Contraseña
            {value.sqlserver_password === "" && tenantId !== undefined && (
              <span className="text-[var(--color-text)] ml-2">(vacío conserva la guardada)</span>
            )}
          </label>
          <div className="relative">
            <input
              className="input pr-10 text-xs"
              placeholder="••••••••"
              type={showPass ? "text" : "password"}
              value={value.sqlserver_password}
              onChange={(e) => setField("sqlserver_password", e.target.value)}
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
        <div className="col-span-2">
          <label className="label">Controlador ODBC</label>
          <input
            className="input text-xs"
            value={value.sqlserver_driver}
            onChange={(e) => setField("sqlserver_driver", e.target.value)}
          />
        </div>

        <div className="col-span-2 flex flex-wrap items-center gap-3">
          <button
            type="button"
            className="btn-secondary"
            disabled={!canTest || status === "testing"}
            onClick={handleTest}
          >
            {status === "testing" && <Loader2 className="w-3 h-3 animate-spin" />}
            PROBAR CONEXIÓN Y VER TABLAS
          </button>

          {!canTest && (
            <span className="text-xs text-[var(--color-text)]">
              Completá host, base, usuario y contraseña para probar.
            </span>
          )}
          {status === "ok" && (
            <span className="flex items-center gap-1.5 text-xs text-[var(--color-accent-strong)]">
              <Check className="w-3.5 h-3.5" /> Conexión exitosa
            </span>
          )}
          {status === "error" && errorMessage && (
            <span className="flex items-center gap-1.5 text-xs text-red-700 break-all">
              <X className="w-3.5 h-3.5 flex-shrink-0" /> {errorMessage}
            </span>
          )}
        </div>

        {result && (
          <div className="col-span-2 rounded-lg border border-[var(--color-border-subtle)] bg-[var(--color-bg-elevated)] p-3 space-y-2">
            <div className="grid grid-cols-2 gap-2 text-xs text-[var(--color-text)]">
              <div>
                <span className="text-[var(--color-text-subtle)]">Base: </span>
                {result.database || "—"}
              </div>
              <div>
                <span className="text-[var(--color-text-subtle)]">Login: </span>
                {result.login || "—"}
              </div>
              <div className="col-span-2">
                <span className="text-[var(--color-text-subtle)]">Versión: </span>
                {result.version || "—"}
              </div>
              <div>
                <span className="text-[var(--color-text-subtle)]">Tablas/vistas: </span>
                {result.table_count ?? result.tables?.length ?? 0}
              </div>
            </div>

            {result.tables_error && (
              <p className="text-xs text-amber-700">
                No se pudieron listar las tablas: {result.tables_error}
              </p>
            )}

            {(result.tables?.length ?? 0) > 0 && (
              <div>
                <div className="relative">
                  <Search className="w-3.5 h-3.5 text-[var(--color-text-subtle)] absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    className="input text-xs pl-8"
                    placeholder="Filtrar tablas y vistas..."
                    value={tableFilter}
                    onChange={(e) => setTableFilter(e.target.value)}
                  />
                </div>
                <div className="mt-2 max-h-56 overflow-y-auto border border-[var(--color-border-subtle)] bg-[var(--color-surface)] divide-y divide-[var(--color-border-subtle)]">
                  {filteredTables.map((table) => (
                    <div
                      key={`${table.schema}.${table.name}`}
                      className="flex items-center gap-2 px-2 py-1.5 text-xs"
                    >
                      <span className="font-mono text-[var(--color-text)]">
                        {table.schema}.{table.name}
                      </span>
                      <span className="ml-auto text-[var(--color-text-subtle)] whitespace-nowrap">
                        {table.type === "view" ? "vista" : "tabla"}
                        {table.estimated_rows !== undefined
                          ? ` · ${table.estimated_rows.toLocaleString("es-CO")} filas aprox.`
                          : ""}
                      </span>
                    </div>
                  ))}
                  {filteredTables.length === 0 && (
                    <p className="px-2 py-3 text-xs text-[var(--color-text-subtle)]">
                      Sin coincidencias.
                    </p>
                  )}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export default OfimaConfig;
