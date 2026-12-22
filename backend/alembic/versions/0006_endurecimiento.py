"""Fase 5 – Endurecimiento: resultado de la prueba de restauración de cada copia e índices de llaves foráneas.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-22
"""
import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

FK_INDEXES = (
    ("decision_guides", "goal_id"), ("decision_guides", "position_id"), ("decision_journal", "position_id"),
    ("portfolio_positions", "asset_id"), ("practice_positions", "signal_id"),
)


def upgrade() -> None:
    # `backup_files` ya tiene RLS y permiso de actualización para la app (0003): las columnas nuevas lo heredan.
    op.add_column("backup_files", sa.Column("restore_status", sa.String(12)))
    op.add_column("backup_files", sa.Column("restore_detail", sa.Text()))
    op.add_column("backup_files", sa.Column("restore_tested_at", sa.DateTime(timezone=True)))
    op.create_check_constraint("ck_backup_restore_status", "backup_files", "restore_status IN ('ok','error')")
    for table, column in FK_INDEXES:
        op.create_index(f"ix_{table}_{column}", table, [column])


def downgrade() -> None:
    for table, column in FK_INDEXES:
        op.drop_index(f"ix_{table}_{column}", table_name=table)
    op.drop_constraint("ck_backup_restore_status", "backup_files")
    for column in ("restore_tested_at", "restore_detail", "restore_status"):
        op.drop_column("backup_files", column)
