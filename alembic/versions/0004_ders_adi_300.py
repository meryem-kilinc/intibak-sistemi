"""ders_adi_300: petition_courses.kaynak_ders_adi String(200) -> String(300)

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-09

Parser sözleşmesi U10: ders adı sınırı 300. Genişletme veri kaybı yaratmaz.
`op.batch_alter_table` PostgreSQL'de düz ALTER üretir, SQLite'ta tabloyu yeniden kurar.
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("petition_courses") as batch:
        batch.alter_column("kaynak_ders_adi", existing_type=sa.String(length=200),
                           type_=sa.String(length=300), existing_nullable=False)


def downgrade():
    # Daraltma: 200 karakterden uzun ders adı varsa PostgreSQL hata verir (veri sessizce kırpılmaz).
    with op.batch_alter_table("petition_courses") as batch:
        batch.alter_column("kaynak_ders_adi", existing_type=sa.String(length=300),
                           type_=sa.String(length=200), existing_nullable=False)
