"""
Modelos ORM de Mind by Versat — SQLAlchemy 2.x.
Multi-tenant: casi todas las tablas tienen tenant_id → ForeignKey(tenants.id).
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from mind.db.base import Base


# ---------------------------------------------------------------------------
# Tenant
# ---------------------------------------------------------------------------

class Tenant(Base):
    """Cliente / empresa. Cada bot de Telegram pertenece a un tenant."""
    __tablename__ = "tenants"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    slug: Mapped[str] = mapped_column(Text, unique=True, nullable=False)  # ej: "micelu"
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Credenciales Telegram
    bot_token: Mapped[str] = mapped_column(Text, nullable=False)
    webhook_url: Mapped[str] = mapped_column(Text, nullable=False)
    admin_chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False)

    # Credenciales SQL Server OFIMA (cifradas en texto — mejora futura: vault)
    sqlserver_host: Mapped[str | None] = mapped_column(Text, nullable=True)
    sqlserver_db: Mapped[str | None] = mapped_column(Text, nullable=True)
    sqlserver_user: Mapped[str | None] = mapped_column(Text, nullable=True)
    sqlserver_password: Mapped[str | None] = mapped_column(Text, nullable=True)
    sqlserver_driver: Mapped[str] = mapped_column(
        Text, nullable=False, default="ODBC Driver 18 for SQL Server"
    )

    # Base de datos externa del cliente (JSONB): engine, host, port, database,
    # user, password y schema_description generado por IA
    external_db: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # Google Sheets externa del cliente (JSONB): spreadsheet_url,
    # spreadsheet_id, credentials (service account JSON) y schema_description
    external_sheets: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # Alegra (MCP): email, token y schema_description
    external_alegra: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # Excel externo (OneDrive/SharePoint) (JSONB): access_token, refresh_token,
    # token_expires_at, file_id, file_name, file_url, schema_description
    external_excel: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # Fuentes JSON R2: {"precios": {url,is_active}, "historial": {url,is_active}}
    json_sources: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # Configuración de informes contables (JSONB): company_name, company_logo,
    # sections, additional_instructions, template_style
    report_config: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=func.now(), onupdate=func.now()
    )

    # Relaciones
    roles: Mapped[list[Role]] = relationship("Role", back_populates="tenant", cascade="all, delete-orphan")
    users: Mapped[list[User]] = relationship("User", back_populates="tenant", cascade="all, delete-orphan")
    agent_configs: Mapped[list[AgentConfig]] = relationship("AgentConfig", back_populates="tenant", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Tenant id={self.id} slug={self.slug!r} active={self.is_active}>"


# ---------------------------------------------------------------------------
# Roles y permisos
# ---------------------------------------------------------------------------

class Role(Base):
    """Roles del sistema (board_member, admin, etc.) — scoped por tenant."""
    __tablename__ = "roles"
    __table_args__ = (
        Index("idx_roles_tenant_id", "tenant_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_admin: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default="false"
    )

    tenant: Mapped[Tenant] = relationship("Tenant", back_populates="roles")
    users: Mapped[list[User]] = relationship("User", back_populates="role")
    permissions: Mapped[list[RolePermission]] = relationship(
        "RolePermission", back_populates="role", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Role id={self.id} tenant_id={self.tenant_id} name={self.name!r}>"


class RolePermission(Base):
    """Permisos asociados a un rol."""
    __tablename__ = "role_permissions"

    role_id: Mapped[int] = mapped_column(
        ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True
    )
    permission_name: Mapped[str] = mapped_column(Text, primary_key=True)

    role: Mapped[Role] = relationship("Role", back_populates="permissions")

    def __repr__(self) -> str:
        return f"<RolePermission role_id={self.role_id} permission={self.permission_name!r}>"


class DataSource(Base):
    """
    Fuente de datos autorizable para un tenant.

    `kind` identifica el tipo (ofima_table, external_db_table, sheets, excel,
    alegra, mail, calendar, knowledge, etc.) y `source_key` la clave estable
    que usan las herramientas para validar acceso.
    """
    __tablename__ = "data_sources"
    __table_args__ = (
        UniqueConstraint("tenant_id", "kind", "source_key", name="uq_data_source_tenant_kind_key"),
        Index("idx_data_sources_tenant", "tenant_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    source_key: Mapped[str] = mapped_column(Text, nullable=False)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    def __repr__(self) -> str:
        return f"<DataSource tenant_id={self.tenant_id} kind={self.kind!r} key={self.source_key!r}>"


class RoleSourcePermission(Base):
    """Permiso explícito de un rol sobre una fuente de datos (read/none)."""
    __tablename__ = "role_source_permissions"
    __table_args__ = (
        CheckConstraint("access IN ('read', 'none')", name="ck_role_source_access"),
    )

    role_id: Mapped[int] = mapped_column(
        ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True
    )
    source_id: Mapped[int] = mapped_column(
        ForeignKey("data_sources.id", ondelete="CASCADE"), primary_key=True
    )
    access: Mapped[str] = mapped_column(Text, nullable=False, default="read")

    def __repr__(self) -> str:
        return f"<RoleSourcePermission role_id={self.role_id} source_id={self.source_id} access={self.access!r}>"


# ---------------------------------------------------------------------------
# Usuarios
# ---------------------------------------------------------------------------

class TenantDatabase(Base):
    """Base de datos externa adicional de un tenant."""
    __tablename__ = "tenant_databases"
    __table_args__ = (
        UniqueConstraint("tenant_id", "alias", name="uq_tenant_database_alias"),
        Index("idx_tenant_databases_tenant", "tenant_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    alias: Mapped[str] = mapped_column(Text, nullable=False)
    label: Mapped[str] = mapped_column(Text, nullable=False, default="")
    engine: Mapped[str] = mapped_column(Text, nullable=False, default="postgresql")
    config: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    def __repr__(self) -> str:
        return f"<TenantDatabase tenant={self.tenant_id} alias={self.alias!r}>"


class PortalUser(Base):
    """Cuenta global de negocio: usuario/contraseña y pertenencias por tienda."""
    __tablename__ = "portal_users"
    __table_args__ = (
        Index("idx_portal_users_active", "is_active"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    full_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default="false"
    )
    # Contraseña temporal cifrada; se borra al iniciar sesión.
    temp_password_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    def __repr__(self) -> str:
        return f"<PortalUser id={self.id} username={self.username!r}>"


class Membership(Base):
    """Pertenencia de un usuario portal a una tienda, con su rol en esa tienda."""
    __tablename__ = "memberships"
    __table_args__ = (
        UniqueConstraint("portal_user_id", "tenant_id", name="uq_membership_user_tenant"),
        Index("idx_memberships_tenant", "tenant_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    portal_user_id: Mapped[int] = mapped_column(
        ForeignKey("portal_users.id", ondelete="CASCADE"), nullable=False
    )
    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    role_id: Mapped[int] = mapped_column(
        ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    def __repr__(self) -> str:
        return f"<Membership user={self.portal_user_id} tenant={self.tenant_id} role={self.role_id}>"


class Project(Base):
    """Espacio de trabajo compartido por miembros de una tienda."""
    __tablename__ = "projects"
    __table_args__ = (
        Index("idx_projects_tenant_status", "tenant_id", "status", "updated_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, default="active", nullable=False)
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("portal_users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    def __repr__(self) -> str:
        return f"<Project id={self.id} tenant_id={self.tenant_id} name={self.name!r}>"


class ProjectMember(Base):
    """Miembro de un proyecto y su rol dentro del espacio."""
    __tablename__ = "project_members"
    __table_args__ = (
        UniqueConstraint("project_id", "portal_user_id", name="uq_project_member"),
        Index("idx_project_members_user", "portal_user_id"),
        CheckConstraint(
            "role IN ('owner', 'editor', 'viewer')", name="ck_project_member_role"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    portal_user_id: Mapped[int] = mapped_column(
        ForeignKey("portal_users.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(Text, nullable=False)
    added_by: Mapped[int | None] = mapped_column(
        ForeignKey("portal_users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    def __repr__(self) -> str:
        return f"<ProjectMember project={self.project_id} user={self.portal_user_id} role={self.role}>"


class ProjectSource(Base):
    """Fuente de datos habilitada dentro de un proyecto."""
    __tablename__ = "project_sources"
    __table_args__ = (
        UniqueConstraint("project_id", "data_source_id", name="uq_project_source"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    data_source_id: Mapped[int] = mapped_column(
        ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False
    )
    added_by: Mapped[int | None] = mapped_column(
        ForeignKey("portal_users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    def __repr__(self) -> str:
        return f"<ProjectSource project={self.project_id} source={self.data_source_id}>"


class User(Base):
    """Usuarios autorizados — scoped por tenant."""
    __tablename__ = "users"
    __table_args__ = (
        Index("idx_users_tenant_chat", "tenant_id", "chat_id"),
        Index("idx_users_portal_user", "portal_user_id"),
    )

    chat_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    username: Mapped[str | None] = mapped_column(Text, nullable=True)
    role_id: Mapped[int] = mapped_column(
        ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Cuenta global de plataforma asociada. Puede ser null solo durante la
    # migración; el backfill crea una cuenta para cada usuario de Telegram.
    portal_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("portal_users.id", ondelete="CASCADE"), nullable=True
    )

    # Pausa por consumo de tokens (bolsa agotada). Distinto de is_active:
    # is_active=False dispara el flujo de solicitud de acceso; is_paused=True
    # muestra al usuario un mensaje claro de bolsa agotada.
    is_paused: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default="false"
    )
    paused_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    paused_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=func.now(), onupdate=func.now()
    )

    tenant: Mapped[Tenant] = relationship("Tenant", back_populates="users")
    role: Mapped[Role] = relationship("Role", back_populates="users")

    def __repr__(self) -> str:
        return f"<User chat_id={self.chat_id} tenant_id={self.tenant_id} role_id={self.role_id}>"


class UserRole(Base):
    """
    Asignación de roles a usuarios (soporta múltiples roles por usuario).

    `users.role_id` se conserva como rol legado para compatibilidad; el
    resolvedor combina ambos y la migración 0023 backfillea esta tabla.
    """
    __tablename__ = "user_roles"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "chat_id"],
            ["users.tenant_id", "users.chat_id"],
            ondelete="CASCADE",
            name="fk_user_roles_user",
        ),
        Index("idx_user_roles_tenant_chat", "tenant_id", "chat_id"),
    )

    tenant_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    role_id: Mapped[int] = mapped_column(
        ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    def __repr__(self) -> str:
        return f"<UserRole tenant_id={self.tenant_id} chat_id={self.chat_id} role_id={self.role_id}>"


# ---------------------------------------------------------------------------
# Historial de conversación
# ---------------------------------------------------------------------------

class ConversationMessage(Base):
    """Historial de conversación — scoped por tenant."""
    __tablename__ = "conversation_history"
    __table_args__ = (
        Index("idx_conv_history_tenant_chat", "tenant_id", "chat_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    tool_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    tool_call_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    author_portal_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("portal_users.id", ondelete="SET NULL"), nullable=True
    )
    author_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=func.now()
    )

    def __repr__(self) -> str:
        return f"<ConversationMessage id={self.id} tenant_id={self.tenant_id} chat_id={self.chat_id}>"


# ---------------------------------------------------------------------------
# Tareas programadas
# ---------------------------------------------------------------------------

class ScheduledTask(Base):
    """Tareas programadas — scoped por tenant."""
    __tablename__ = "scheduled_tasks"
    __table_args__ = (
        Index("idx_scheduled_tasks_tenant_chat", "tenant_id", "chat_id"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    cron_expression: Mapped[str] = mapped_column(Text, nullable=False)
    timezone: Mapped[str] = mapped_column(Text, nullable=False, default="America/Bogota")
    status: Mapped[str] = mapped_column(Text, nullable=False, default="active")
    last_execution_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=func.now(), onupdate=func.now()
    )

    def __repr__(self) -> str:
        return f"<ScheduledTask id={self.id!r} tenant_id={self.tenant_id} status={self.status!r}>"


# ---------------------------------------------------------------------------
# Auditoría
# ---------------------------------------------------------------------------

class AuditLog(Base):
    """Registro de auditoría — scoped por tenant."""
    __tablename__ = "audit_log"
    __table_args__ = (
        Index("idx_audit_log_tenant_chat", "tenant_id", "chat_id", "timestamp_utc"),
        Index("idx_audit_log_timestamp", "timestamp_utc"),
        Index("idx_audit_log_project", "project_id", "timestamp_utc"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int | None] = mapped_column(
        ForeignKey("tenants.id", ondelete="SET NULL"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    timestamp_utc: Mapped[datetime] = mapped_column(
        nullable=False, server_default=func.now()
    )
    chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    project_id: Mapped[int | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL"), nullable=True
    )
    user_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    request_content: Mapped[str | None] = mapped_column(Text, nullable=True)
    tool_invoked: Mapped[str | None] = mapped_column(Text, nullable=True)
    tool_params: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    tool_result: Mapped[str | None] = mapped_column(Text, nullable=True)
    response_content: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_description: Mapped[str | None] = mapped_column(Text, nullable=True)

    def __repr__(self) -> str:
        return f"<AuditLog id={self.id} tenant_id={self.tenant_id} event={self.event_type!r}>"


# ---------------------------------------------------------------------------
# Configuración del agente
# ---------------------------------------------------------------------------

class AgentConfig(Base):
    """
    Configuración editable del agente — una fila por tenant.
    El orquestador la lee en cada request.
    """
    __tablename__ = "agent_config"
    __table_args__ = (
        Index("idx_agent_config_tenant", "tenant_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(Text, nullable=False, default="openai/gpt-4o-mini")
    temperature: Mapped[float] = mapped_column(nullable=False, default=0.7)
    conversation_window: Mapped[int] = mapped_column(nullable=False, default=20)
    max_tool_cycles: Mapped[int] = mapped_column(nullable=False, default=5)
    updated_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=func.now(), onupdate=func.now()
    )

    tenant: Mapped[Tenant] = relationship("Tenant", back_populates="agent_configs")

    def __repr__(self) -> str:
        return f"<TenantAdmin id={self.id} tenant_id={self.tenant_id} username={self.username!r}>"


class SuperAdmin(Base):
    """
    Cuentas de superadministrador creadas desde el panel.

    El superadmin raíz vive en el .env (ADMIN_USER/ADMIN_PASSWORD) y no se
    almacena aquí. Estas cuentas se crean desde /admin/superadmins y tienen
    acceso total a todos los tenants, igual que el superadmin del .env.
    """
    __tablename__ = "superadmins"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    # bcrypt hash de la contraseña
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Username del superadmin que creó la cuenta (solo atribución)
    created_by: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=func.now()
    )

    def __repr__(self) -> str:
        return f"<SuperAdmin id={self.id} username={self.username!r} active={self.is_active}>"


# ---------------------------------------------------------------------------
# Solicitudes de acceso
# ---------------------------------------------------------------------------

class TenantAdmin(Base):
    """
    Cuentas de administrador propias de un tenant.
    El superadmin las crea desde el panel; el dueño del tenant
    las usa para acceder al panel y ver únicamente su tenant.
    """
    __tablename__ = "tenant_admins"
    __table_args__ = (
        Index("idx_tenant_admins_tenant", "tenant_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    username: Mapped[str] = mapped_column(Text, nullable=False)
    # bcrypt hash de la contraseña
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    portal_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("portal_users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=func.now()
    )

    def __repr__(self) -> str:
        return f"<TenantAdmin id={self.id} tenant_id={self.tenant_id} username={self.username!r}>"


class AccessRequest(Base):
    """Solicitudes de acceso pendientes — scoped por tenant."""
    __tablename__ = "access_requests"
    __table_args__ = (
        Index("idx_access_requests_tenant_chat", "tenant_id", "chat_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    username: Mapped[str | None] = mapped_column(Text, nullable=True)
    first_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        nullable=False, server_default=func.now(), onupdate=func.now()
    )

    def __repr__(self) -> str:
        return f"<AccessRequest tenant_id={self.tenant_id} chat_id={self.chat_id} status={self.status!r}>"


# ---------------------------------------------------------------------------
# Consumo de tokens y alertas
# ---------------------------------------------------------------------------

class TokenUsage(Base):
    """
    Consumo de tokens de una interacción con el LLM — scoped por tenant.
    Una fila por interacción (chat, tarea programada, etc.) con el total
    de tokens y el costo estimado en USD del modelo usado.
    """
    __tablename__ = "token_usage"
    __table_args__ = (
        Index("idx_token_usage_tenant_created", "tenant_id", "created_at"),
        Index("idx_token_usage_tenant_chat", "tenant_id", "chat_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    user_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    username: Mapped[str | None] = mapped_column(Text, nullable=True)
    model: Mapped[str] = mapped_column(Text, nullable=False, default="")
    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    # Origen del consumo: "chat" | "scheduler"
    source: Mapped[str] = mapped_column(Text, nullable=False, default="chat")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    def __repr__(self) -> str:
        return (
            f"<TokenUsage id={self.id} tenant_id={self.tenant_id} "
            f"chat_id={self.chat_id} tokens={self.total_tokens} cost={self.cost_usd}>"
        )


class UsageAlert(Base):
    """
    Alerta generada cuando un usuario supera el umbral de consumo (USD).
    Se crea una sola vez por (tenant, chat_id, período, umbral).
    """
    __tablename__ = "usage_alerts"
    __table_args__ = (
        Index("idx_usage_alerts_tenant_status", "tenant_id", "status"),
        Index("idx_usage_alerts_tenant_chat", "tenant_id", "chat_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    user_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    username: Mapped[str | None] = mapped_column(Text, nullable=True)
    threshold_usd: Mapped[float] = mapped_column(Float, nullable=False, default=8.0)
    total_cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    # "YYYY-MM" para período mensual o "total" para acumulado histórico
    period_key: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # "active" | "acknowledged"
    status: Mapped[str] = mapped_column(Text, nullable=False, default="active")
    notified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    def __repr__(self) -> str:
        return (
            f"<UsageAlert id={self.id} tenant_id={self.tenant_id} "
            f"chat_id={self.chat_id} cost={self.total_cost_usd} status={self.status!r}>"
        )


class UsageSettings(Base):
    """Configuración de umbrales y notificaciones de consumo — una fila por tenant."""
    __tablename__ = "usage_settings"
    __table_args__ = (
        Index("idx_usage_settings_tenant", "tenant_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    threshold_usd: Mapped[float] = mapped_column(Float, nullable=False, default=8.0)
    # "month" (mes calendario) | "total" (acumulado histórico)
    period: Mapped[str] = mapped_column(Text, nullable=False, default="month")
    auto_pause: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notify_telegram: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notify_email: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    admin_email: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    def __repr__(self) -> str:
        return (
            f"<UsageSettings tenant_id={self.tenant_id} "
            f"threshold={self.threshold_usd} period={self.period!r}>"
        )


# ---------------------------------------------------------------------------
# Prompts programados (reportes/insights proactivos por Telegram)
# ---------------------------------------------------------------------------

class ScheduledPrompt(Base):
    """
    Prompt configurado por el administrador que se ejecuta de forma programada
    y envía el resultado por Telegram a un chat/grupo — scoped por tenant.
    """
    __tablename__ = "scheduled_prompts"
    __table_args__ = (
        Index("idx_scheduled_prompts_tenant_active", "tenant_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Instrucción en lenguaje natural. Admite variables {{fecha}}, {{ayer}}, etc.
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    # Chat/grupo de Telegram destino
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    chat_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Si es True, se envía a todos los contactos conocidos del tenant
    # (usuarios aprobados + chats que el bot ha visto). chat_id se ignora.
    send_to_all: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default="false"
    )
    # "daily" | "weekly" | "custom"
    frequency: Mapped[str] = mapped_column(Text, nullable=False, default="daily")
    # Expresión cron efectiva (siempre se almacena la resuelta)
    cron_expression: Mapped[str] = mapped_column(Text, nullable=False)
    timezone: Mapped[str] = mapped_column(Text, nullable=False, default="America/Bogota")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_run_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_status: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    def __repr__(self) -> str:
        return (
            f"<ScheduledPrompt id={self.id} tenant_id={self.tenant_id} "
            f"name={self.name!r} active={self.is_active}>"
        )


# ---------------------------------------------------------------------------
# Base de conocimiento por cliente
# ---------------------------------------------------------------------------

class KnowledgeEntry(Base):
    """
    Fragmento de información de negocio cargado por cliente (precios,
    políticas, catálogos, contexto de la tienda, etc.). Se inyecta en el
    system prompt del agente cuando es relevante para la consulta.
    """
    __tablename__ = "knowledge_entries"
    __table_args__ = (
        Index("idx_knowledge_entries_tenant", "tenant_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    # Origen: "manual", nombre de archivo, etc.
    source: Mapped[str | None] = mapped_column(Text, nullable=True)
    tags: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    def __repr__(self) -> str:
        return f"<KnowledgeEntry id={self.id} tenant_id={self.tenant_id} title={self.title!r}>"


# ---------------------------------------------------------------------------
# Registro de chats de Telegram conocidos por el bot
# ---------------------------------------------------------------------------

class TelegramChat(Base):
    """
    Usuarios y grupos que el bot ha visto (se registran al recibir mensajes).
    Permite elegir el destino de los prompts programados desde una lista,
    sin que el administrador tenga que conocer el chat_id.
    """
    __tablename__ = "telegram_chats"
    __table_args__ = (
        UniqueConstraint("tenant_id", "chat_id", name="uq_telegram_chats_tenant_chat"),
        Index("idx_telegram_chats_tenant", "tenant_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # "private" | "group" | "supergroup" | "channel"
    chat_type: Mapped[str] = mapped_column(Text, nullable=False, default="private")
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    username: Mapped[str | None] = mapped_column(Text, nullable=True)
    first_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    def __repr__(self) -> str:
        return (
            f"<TelegramChat tenant_id={self.tenant_id} chat_id={self.chat_id} "
            f"type={self.chat_type!r}>"
        )


# ---------------------------------------------------------------------------
# Chat web (interfaz tipo Claude dentro del panel)
# ---------------------------------------------------------------------------

class ChatConversation(Base):
    """
    Conversación de la interfaz web de chat. Cada conversación usa un chat_id
    sintético (fuera del rango de Telegram) para reutilizar el historial de
    `conversation_history` como memoria del agente.
    """
    __tablename__ = "chat_conversations"
    __table_args__ = (
        UniqueConstraint("tenant_id", "chat_id", name="uq_chat_conversations_tenant_chat"),
        Index("idx_chat_conversations_tenant_owner", "tenant_id", "owner", "updated_at"),
        Index("idx_chat_conversations_project", "project_id", "updated_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    project_id: Mapped[int | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL"), nullable=True
    )
    owner: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False, default="Nueva conversación")
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    def __repr__(self) -> str:
        return f"<ChatConversation id={self.id} tenant_id={self.tenant_id} title={self.title!r}>"


class Report(Base):
    """Informe/tablero HTML generado desde el chat web."""
    __tablename__ = "reports"
    __table_args__ = (
        Index("idx_reports_tenant_owner", "tenant_id", "owner", "created_at"),
        Index("idx_reports_conversation", "conversation_id", "message_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    owner: Mapped[str | None] = mapped_column(Text, nullable=True)
    conversation_id: Mapped[int | None] = mapped_column(
        ForeignKey("chat_conversations.id", ondelete="CASCADE"), nullable=True
    )
    chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    period: Mapped[str] = mapped_column(Text, nullable=False, default="")
    report_type: Mapped[str] = mapped_column(Text, nullable=False, default="dashboard")
    html: Mapped[str] = mapped_column(Text, nullable=False)
    sections: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    def __repr__(self) -> str:
        return f"<Report id={self.id} tenant_id={self.tenant_id} title={self.title!r}>"


# ---------------------------------------------------------------------------
# Integraciones OAuth (Outlook / Google: correo y calendario)
# ---------------------------------------------------------------------------

class IntegrationConnection(Base):
    """
    Conexión OAuth de un tenant con un proveedor de correo/calendario.
    Los tokens se guardan cifrados (Fernet) y se renuevan automáticamente.
    """
    __tablename__ = "integration_connections"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "provider", "account_email",
            name="uq_integration_connections_tenant_provider_account",
        ),
        Index("idx_integration_connections_tenant", "tenant_id", "provider"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    # "outlook" | "google"
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    # sub del admin que vinculó la cuenta
    owner: Mapped[str] = mapped_column(Text, nullable=False, default="")
    account_email: Mapped[str] = mapped_column(Text, nullable=False)
    external_account_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    access_token_encrypted: Mapped[str] = mapped_column(Text, nullable=False, default="")
    refresh_token_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    scopes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # "connected" | "error" | "revoked"
    status: Mapped[str] = mapped_column(Text, nullable=False, default="connected")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    def __repr__(self) -> str:
        return (
            f"<IntegrationConnection id={self.id} tenant_id={self.tenant_id} "
            f"provider={self.provider!r} account={self.account_email!r}>"
        )


# ---------------------------------------------------------------------------
# Reuniones (grabación + transcripción + resumen)
# ---------------------------------------------------------------------------

class Meeting(Base):
    """
    Reunión grabada desde el panel web. El audio se almacena por chunk en
    `meeting_audio_chunks` y el pipeline las transcribe y resume:
    recording → processing → ready | error.
    """
    __tablename__ = "meetings"
    __table_args__ = (
        Index("idx_meetings_tenant_created", "tenant_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
    )
    # username del admin que creó la reunión (solo atribución; el aislamiento es por tenant)
    created_by: Mapped[str] = mapped_column(Text, nullable=False, default="")
    title: Mapped[str] = mapped_column(Text, nullable=False)
    # Idioma de la reunión para el STT (ISO-639-1): "es" | "en"
    language: Mapped[str] = mapped_column(Text, nullable=False, default="es")
    # Proveedor STT: "deepgram" (default) | "openrouter"
    stt_provider: Mapped[str] = mapped_column(Text, nullable=False, default="deepgram")
    # Diarización: True → full audio al final (desktop), False → live per‑chunk (web)
    diarize: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # "recording" | "processing" | "ready" | "error"
    status: Mapped[str] = mapped_column(Text, nullable=False, default="recording")
    # Formato del audio grabado por el navegador: "webm" | "mp4"
    audio_format: Mapped[str] = mapped_column(Text, nullable=False, default="webm")
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    transcript: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False,
        server_default=func.now(), onupdate=func.now(),
    )

    chunks: Mapped[list[MeetingAudioChunk]] = relationship(
        "MeetingAudioChunk", back_populates="meeting", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Meeting id={self.id} tenant_id={self.tenant_id} status={self.status!r}>"


class MeetingAudioChunk(Base):
    """
    Chunk de audio subido por el navegador durante una reunión.
    `seq` es correlativo dentro de la reunión y único (idempotencia de retries).
    """
    __tablename__ = "meeting_audio_chunks"
    __table_args__ = (
        UniqueConstraint("meeting_id", "seq", name="uq_audio_chunks_meeting_seq"),
        Index("idx_audio_chunks_meeting_seq", "meeting_id", "seq"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    meeting_id: Mapped[int] = mapped_column(
        ForeignKey("meetings.id", ondelete="CASCADE"), nullable=False
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    transcribed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Texto transcrito de ESTE chunk (el transcript final se reconstruye desde aquí)
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    meeting: Mapped[Meeting] = relationship("Meeting", back_populates="chunks")

    def __repr__(self) -> str:
        return (
            f"<MeetingAudioChunk id={self.id} meeting_id={self.meeting_id} "
            f"seq={self.seq} transcribed={self.transcribed}>"
        )
