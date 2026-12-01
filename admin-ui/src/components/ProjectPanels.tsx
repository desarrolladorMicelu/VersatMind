import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Archive, ArrowRight, Check, Folder, Loader2, Plus, Trash2, UserPlus, X,
} from "lucide-react";
import {
  projectsApi,
  type ProjectDetail,
  type ProjectRole,
  type ProjectSummary,
} from "../lib/api";

const ROLE_LABEL: Record<ProjectRole, string> = {
  owner: "Propietario",
  editor: "Editor",
  viewer: "Lector",
};

function errorText(err: unknown, fallback: string): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  return typeof detail === "string" ? detail : fallback;
}

export function ProjectsPanel({
  tenantId,
  activeProjectId,
  onOpenProject,
  onClose,
}: {
  tenantId: number;
  activeProjectId: number | null;
  onOpenProject: (project: ProjectSummary) => void;
  onClose: () => void;
}) {
  const qc = useQueryClient();
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [instructions, setInstructions] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const { data: projects = [], isLoading } = useQuery({
    queryKey: ["projects", tenantId],
    queryFn: () => projectsApi.list(tenantId),
    enabled: tenantId > 0,
  });

  const create = async () => {
    const clean = name.trim();
    if (!clean || saving) return;
    setSaving(true);
    setError("");
    try {
      const project = await projectsApi.create(tenantId, {
        name: clean,
        description: description.trim() || undefined,
        instructions: instructions.trim() || undefined,
      });
      qc.invalidateQueries({ queryKey: ["projects", tenantId] });
      onOpenProject(project);
      onClose();
    } catch (err) {
      setError(errorText(err, "No se pudo crear el proyecto."));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="vc-modal-body vc-project-panel">
      <div className="vc-project-intro">
        <div className="vc-project-intro-icon"><Folder size={18} /></div>
        <div>
          <p className="vc-project-intro-title">Trabaja en equipo</p>
          <p className="vc-project-intro-copy">
            Comparte conversaciones, instrucciones y fuentes con las personas de tu tienda.
          </p>
        </div>
      </div>

      {error && <div className="vc-error">{error}</div>}

      {creating ? (
        <div className="vc-project-form">
          <div className="vc-field">
            <label className="label" htmlFor="project-name">Nombre</label>
            <input
              id="project-name"
              className="input"
              value={name}
              maxLength={120}
              autoFocus
              placeholder="Ej.: Presupuesto 2027"
              onChange={(e) => setName(e.target.value)}
            />
          </div>
          <div className="vc-field">
            <label className="label" htmlFor="project-description">Descripción</label>
            <input
              id="project-description"
              className="input"
              value={description}
              maxLength={1000}
              placeholder="Opcional"
              onChange={(e) => setDescription(e.target.value)}
            />
          </div>
          <div className="vc-field">
            <label className="label" htmlFor="project-instructions">Instrucciones del proyecto</label>
            <textarea
              id="project-instructions"
              className="input"
              rows={4}
              maxLength={8000}
              value={instructions}
              placeholder="Cómo debe responder el asistente dentro de este proyecto"
              onChange={(e) => setInstructions(e.target.value)}
            />
          </div>
          <div className="vc-project-form-actions">
            <button className="btn-ghost" onClick={() => setCreating(false)} disabled={saving}>
              Cancelar
            </button>
            <button className="btn-primary" onClick={create} disabled={!name.trim() || saving}>
              {saving ? <Loader2 size={14} className="vc-spin-icon" /> : <Check size={14} />}
              Crear proyecto
            </button>
          </div>
        </div>
      ) : (
        <>
          <div className="vc-project-list">
            {isLoading ? (
              <p className="vc-side-empty">Cargando proyectos…</p>
            ) : projects.length === 0 ? (
              <div className="vc-project-empty">
                <p>Aún no hay proyectos en esta tienda.</p>
                <span>Crea uno para agrupar conversaciones y compartirlas.</span>
              </div>
            ) : (
              projects.map((project) => (
                <button
                  key={project.id}
                  className={`vc-project-item ${activeProjectId === project.id ? "active" : ""}`}
                  onClick={() => { onOpenProject(project); onClose(); }}
                >
                  <span className="vc-project-item-icon"><Folder size={15} /></span>
                  <span className="vc-project-item-copy">
                    <span className="vc-project-item-name">{project.name}</span>
                    <span className="vc-project-item-desc">
                      {project.description || "Proyecto compartido"}
                    </span>
                  </span>
                  <span className={`vc-role-pill ${project.my_role}`}>
                    {ROLE_LABEL[project.my_role]}
                  </span>
                  <ArrowRight size={15} className="vc-project-arrow" />
                </button>
              ))
            )}
          </div>
          <button className="btn-primary vc-project-create" onClick={() => setCreating(true)}>
            <Plus size={14} /> Nuevo proyecto
          </button>
        </>
      )}
    </div>
  );
}

export function ProjectSettings({
  tenantId,
  projectId,
  onClose,
  onChanged,
  onArchived,
}: {
  tenantId: number;
  projectId: number;
  onClose: () => void;
  onChanged: (project: ProjectDetail) => void;
  onArchived: () => void;
}) {
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [instructions, setInstructions] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [memberId, setMemberId] = useState("");
  const [memberRole, setMemberRole] = useState<ProjectRole>("editor");
  const [sourceId, setSourceId] = useState("");

  const { data: project, isLoading } = useQuery({
    queryKey: ["project", tenantId, projectId],
    queryFn: () => projectsApi.get(tenantId, projectId),
  });
  const owner = Boolean(project?.can_manage);
  const { data: candidates = [] } = useQuery({
    queryKey: ["project-members-available", tenantId, projectId],
    queryFn: () => projectsApi.availableMembers(tenantId, projectId),
    enabled: owner,
  });
  const { data: availableSources = [] } = useQuery({
    queryKey: ["project-sources-available", tenantId, projectId],
    queryFn: () => projectsApi.availableSources(tenantId, projectId),
    enabled: owner,
  });

  useEffect(() => {
    if (!project) return;
    setName(project.name);
    setInstructions(project.instructions || "");
    setDescription(project.description || "");
  }, [project?.id]);

  const refresh = (detail: ProjectDetail) => {
    qc.setQueryData(["project", tenantId, projectId], detail);
    qc.invalidateQueries({ queryKey: ["projects", tenantId] });
    qc.invalidateQueries({ queryKey: ["project-members-available", tenantId, projectId] });
    qc.invalidateQueries({ queryKey: ["project-sources-available", tenantId, projectId] });
    onChanged(detail);
  };

  const run = async (fn: () => Promise<ProjectDetail>, fallback: string) => {
    setError("");
    try {
      refresh(await fn());
    } catch (err) {
      setError(errorText(err, fallback));
    }
  };

  const save = async () => {
    if (!project || saving || !name.trim()) return;
    setSaving(true);
    try {
      await run(
        () => projectsApi.update(tenantId, projectId, {
          name: name.trim(),
          description,
          instructions,
        }),
        "No se pudieron guardar los cambios.",
      );
    } finally {
      setSaving(false);
    }
  };

  const addMember = async () => {
    if (!memberId) return;
    await run(
      () => projectsApi.addMember(tenantId, projectId, Number(memberId), memberRole),
      "No se pudo agregar el miembro.",
    );
    setMemberId("");
  };

  const addSource = async () => {
    if (!sourceId) return;
    await run(
      () => projectsApi.addSource(tenantId, projectId, Number(sourceId)),
      "No se pudo agregar la fuente.",
    );
    setSourceId("");
  };

  const archive = async () => {
    if (!project || !window.confirm(`¿Archivar "${project.name}"? Los chats dejarán de estar visibles para el equipo.`)) return;
    setError("");
    try {
      await projectsApi.archive(tenantId, projectId);
      qc.invalidateQueries({ queryKey: ["projects", tenantId] });
      onArchived();
      onClose();
    } catch (err) {
      setError(errorText(err, "No se pudo archivar el proyecto."));
    }
  };

  return (
    <div className="vc-modal-body vc-project-settings">
      {isLoading || !project ? (
        <p className="vc-side-empty">Cargando proyecto…</p>
      ) : (
        <>
          <div className="vc-project-settings-head">
            <div>
              <p className="vc-project-settings-name">{project.name}</p>
              <p className="vc-project-settings-role">
                Tu rol: {ROLE_LABEL[project.my_role]}
                {project.sources.length === 0 && " · Sin fuentes habilitadas"}
              </p>
            </div>
            <span className="vc-role-pill owner">{ROLE_LABEL[project.my_role]}</span>
          </div>

          {error && <div className="vc-error">{error}</div>}

          <section className="vc-project-section">
            <h3 className="vc-project-section-title">Detalles</h3>
            {owner ? (
              <>
                <div className="vc-field">
                  <label className="label" htmlFor="project-name-edit">Nombre</label>
                  <input
                    id="project-name-edit"
                    className="input"
                    value={name}
                    maxLength={120}
                    onChange={(e) => setName(e.target.value)}
                  />
                </div>
                <div className="vc-field">
                  <label className="label" htmlFor="project-description-edit">Descripción</label>
                  <input
                    id="project-description-edit"
                    className="input"
                    value={description}
                    maxLength={1000}
                    onChange={(e) => setDescription(e.target.value)}
                  />
                </div>
              </>
            ) : (
              <p className="vc-project-readonly">
                {project.description || "Sin descripción."}
              </p>
            )}
          </section>

          <section className="vc-project-section">
            <h3 className="vc-project-section-title">Instrucciones</h3>
            <p className="vc-project-section-copy">
              Se aplican a todas las conversaciones del proyecto, después de las instrucciones de la tienda.
            </p>
            {owner ? (
              <>
                <textarea
                  className="input"
                  rows={5}
                  maxLength={8000}
                  value={instructions}
                  placeholder="Ej.: Responde siempre con el formato de presupuesto aprobado por la empresa."
                  onChange={(e) => setInstructions(e.target.value)}
                />
                <div className="vc-project-inline-actions">
                  <button className="btn-primary" onClick={save} disabled={saving || !name.trim()}>
                    {saving ? <Loader2 size={14} className="vc-spin-icon" /> : <Check size={14} />}
                    Guardar cambios
                  </button>
                </div>
              </>
            ) : (
              <p className="vc-project-readonly">
                {project.instructions || "El propietario aún no ha definido instrucciones."}
              </p>
            )}
          </section>

          <section className="vc-project-section">
            <h3 className="vc-project-section-title">Miembros ({project.members.length})</h3>
            <div className="vc-project-chips">
              {project.members.map((member) => (
                <div className="vc-project-member" key={member.portal_user_id}>
                  <span className="vc-project-avatar">
                    {(member.full_name || member.username).slice(0, 1).toUpperCase()}
                  </span>
                  <span className="vc-project-member-copy">
                    <span className="vc-project-member-name">
                      {member.full_name || member.username}
                    </span>
                    <span className="vc-project-member-sub">@{member.username}</span>
                  </span>
                  {owner ? (
                    <>
                      <select
                        className="vc-role-select"
                        value={member.role}
                        onChange={(e) => run(
                          () => projectsApi.updateMember(
                            tenantId, projectId, member.portal_user_id, e.target.value as ProjectRole,
                          ),
                          "No se pudo cambiar el rol.",
                        )}
                      >
                        {(Object.keys(ROLE_LABEL) as ProjectRole[]).map((role) => (
                          <option key={role} value={role}>{ROLE_LABEL[role]}</option>
                        ))}
                      </select>
                      <button
                        className="vc-mini-btn danger"
                        title="Quitar del proyecto"
                        onClick={() => {
                          if (!window.confirm(`¿Quitar a ${member.full_name || member.username} del proyecto?`)) return;
                          void run(
                            () => projectsApi.removeMember(tenantId, projectId, member.portal_user_id),
                            "No se pudo quitar al miembro.",
                          );
                        }}
                      >
                        <Trash2 size={13} />
                      </button>
                    </>
                  ) : (
                    <span className="vc-project-member-role">{ROLE_LABEL[member.role]}</span>
                  )}
                </div>
              ))}
            </div>
            {owner && candidates.length > 0 && (
              <div className="vc-project-add-row">
                <select className="input" value={memberId} onChange={(e) => setMemberId(e.target.value)}>
                  <option value="">Agregar persona…</option>
                  {candidates.map((candidate) => (
                    <option key={candidate.id} value={candidate.id}>
                      {candidate.full_name || candidate.username} (@{candidate.username})
                    </option>
                  ))}
                </select>
                <select
                  className="input vc-role-select"
                  value={memberRole}
                  onChange={(e) => setMemberRole(e.target.value as ProjectRole)}
                >
                  <option value="editor">Editor</option>
                  <option value="viewer">Lector</option>
                  <option value="owner">Propietario</option>
                </select>
                <button className="btn-secondary" onClick={addMember} disabled={!memberId}>
                  <UserPlus size={14} /> Agregar
                </button>
              </div>
            )}
          </section>

          <section className="vc-project-section">
            <h3 className="vc-project-section-title">Fuentes ({project.sources.length})</h3>
            <p className="vc-project-section-copy">
              El proyecto solo puede usar estas fuentes. Cada miembro conserva además los permisos de su rol.
            </p>
            {project.sources.length === 0 ? (
              <p className="vc-project-readonly">Sin fuentes: las herramientas de datos externos quedan deshabilitadas.</p>
            ) : (
              <div className="vc-project-chips">
                {project.sources.map((source) => (
                  <div className="vc-project-source" key={source.id}>
                    <span className="vc-project-source-copy">
                      <span className="vc-project-source-name">{source.display_name}</span>
                      <span className="vc-project-source-key">{source.source_key}</span>
                    </span>
                    {owner && (
                      <button
                        className="vc-mini-btn danger"
                        title="Quitar fuente"
                        onClick={() => void run(
                          () => projectsApi.removeSource(tenantId, projectId, source.id),
                          "No se pudo quitar la fuente.",
                        )}
                      >
                        <X size={13} />
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
            {owner && availableSources.length > 0 && (
              <div className="vc-project-add-row">
                <select className="input" value={sourceId} onChange={(e) => setSourceId(e.target.value)}>
                  <option value="">Agregar fuente…</option>
                  {availableSources.map((source) => (
                    <option key={source.id} value={source.id}>
                      {source.display_name} ({source.source_key})
                    </option>
                  ))}
                </select>
                <button className="btn-secondary" onClick={addSource} disabled={!sourceId}>
                  <Plus size={14} /> Agregar
                </button>
              </div>
            )}
          </section>

          {owner && (
            <section className="vc-project-section danger-zone">
              <h3 className="vc-project-section-title">Archivar proyecto</h3>
              <p className="vc-project-section-copy">
                Oculta el proyecto y sus conversaciones. La auditoría se conserva.
              </p>
              <button className="btn-ghost danger" onClick={archive}>
                <Archive size={14} /> Archivar proyecto
              </button>
            </section>
          )}
        </>
      )}
    </div>
  );
}
