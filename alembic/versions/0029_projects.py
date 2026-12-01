"""Proyectos compartidos, miembros, fuentes y autoría de mensajes

Revision ID: 0029
Revises: 0028
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0029"
down_revision: Union[str, None] = "0028"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("tenant_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("instructions", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="active"),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["portal_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_projects_tenant_status", "projects", ["tenant_id", "status", "updated_at"])

    op.create_table(
        "project_members",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("portal_user_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("added_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint("role IN ('owner', 'editor', 'viewer')", name="ck_project_member_role"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["portal_user_id"], ["portal_users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["added_by"], ["portal_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "portal_user_id", name="uq_project_member"),
    )
    op.create_index("idx_project_members_user", "project_members", ["portal_user_id"])

    op.create_table(
        "project_sources",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("data_source_id", sa.Integer(), nullable=False),
        sa.Column("added_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["data_source_id"], ["data_sources.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["added_by"], ["portal_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "data_source_id", name="uq_project_source"),
    )

    op.add_column(
        "chat_conversations",
        sa.Column("project_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_chat_conversations_project",
        "chat_conversations",
        "projects",
        ["project_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "idx_chat_conversations_project",
        "chat_conversations",
        ["project_id", "updated_at"],
    )

    op.add_column("conversation_history", sa.Column("author_portal_user_id", sa.Integer(), nullable=True))
    op.add_column("conversation_history", sa.Column("author_name", sa.Text(), nullable=True))
    op.create_foreign_key(
        "fk_conversation_history_author",
        "conversation_history",
        "portal_users",
        ["author_portal_user_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.add_column("audit_log", sa.Column("project_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_audit_log_project",
        "audit_log",
        "projects",
        ["project_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("idx_audit_log_project", "audit_log", ["project_id", "timestamp_utc"])


def downgrade() -> None:
    op.drop_index("idx_audit_log_project", table_name="audit_log")
    op.drop_constraint("fk_audit_log_project", "audit_log", type_="foreignkey")
    op.drop_column("audit_log", "project_id")

    op.drop_constraint("fk_conversation_history_author", "conversation_history", type_="foreignkey")
    op.drop_column("conversation_history", "author_name")
    op.drop_column("conversation_history", "author_portal_user_id")

    op.drop_index("idx_chat_conversations_project", table_name="chat_conversations")
    op.drop_constraint("fk_chat_conversations_project", "chat_conversations", type_="foreignkey")
    op.drop_column("chat_conversations", "project_id")

    op.drop_table("project_sources")
    op.drop_index("idx_project_members_user", table_name="project_members")
    op.drop_table("project_members")
    op.drop_index("idx_projects_tenant_status", table_name="projects")
    op.drop_table("projects")
