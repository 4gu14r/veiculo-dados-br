"""Add source metadata and technical-sheet change history.

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "versoes",
        sa.Column("fonte", sa.String(length=80), nullable=False, server_default="fichacompleta"),
    )
    op.add_column("versoes", sa.Column("fonte_url", sa.Text(), nullable=True))
    op.add_column(
        "versoes",
        sa.Column("ultima_verificacao_em", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "versoes_detalhes_historico",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "versao_id",
            sa.Integer(),
            sa.ForeignKey("versoes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("fonte", sa.String(length=80), nullable=False),
        sa.Column("fonte_url", sa.Text(), nullable=True),
        sa.Column("dados_anteriores", sa.JSON(), nullable=False),
        sa.Column("dados_novos", sa.JSON(), nullable=False),
        sa.Column(
            "criado_em",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_versoes_detalhes_historico_versao_id",
        "versoes_detalhes_historico",
        ["versao_id"],
    )
    op.create_index(
        "ix_versoes_detalhes_historico_criado_em",
        "versoes_detalhes_historico",
        ["criado_em"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_versoes_detalhes_historico_criado_em",
        table_name="versoes_detalhes_historico",
    )
    op.drop_index(
        "ix_versoes_detalhes_historico_versao_id",
        table_name="versoes_detalhes_historico",
    )
    op.drop_table("versoes_detalhes_historico")
    op.drop_column("versoes", "ultima_verificacao_em")
    op.drop_column("versoes", "fonte_url")
    op.drop_column("versoes", "fonte")
