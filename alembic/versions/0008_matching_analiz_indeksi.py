"""matching_analiz_indeksi: matching_run_analyses.analiz_id indeksi

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-10

PostgreSQL yabancı anahtar sütunlarına kendiliğinden indeks açmaz. `parser_analyses` satırı silinirken veya
FK denetlenirken `matching_run_analyses` taranmasın diye `analiz_id` üzerine indeks eklenir (0006'da unutulmuştu).
"""
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index("ix_matching_run_analyses_analiz_id", "matching_run_analyses", ["analiz_id"], unique=False)


def downgrade():
    op.drop_index("ix_matching_run_analyses_analiz_id", table_name="matching_run_analyses")
