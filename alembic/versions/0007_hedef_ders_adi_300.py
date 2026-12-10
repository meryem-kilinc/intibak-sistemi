"""hedef_ders_adi_300: petition_courses.hedef_ders_adi String(200) -> String(300)

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-10

0004 yalnızca kaynak_ders_adi'ni genişletmişti. Matching sonucu tablosunda (matching_pair_results) ders adları 300
olduğundan iki taraf birleştirilir. Genişletme veri kaybı yaratmaz. `0005` numarası boş bırakılmıştır (0006
yayımlandıktan sonra araya sürüm eklenmez; yeni migration'lar yalnızca ileri doğru numaralanır).
"""
from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("petition_courses") as batch:
        batch.alter_column("hedef_ders_adi", existing_type=sa.String(length=200),
                           type_=sa.String(length=300), existing_nullable=False)


def downgrade():
    # Daraltma: 200 karakterden uzun ders adı varsa PostgreSQL hata verir (veri sessizce kırpılmaz).
    with op.batch_alter_table("petition_courses") as batch:
        batch.alter_column("hedef_ders_adi", existing_type=sa.String(length=300),
                           type_=sa.String(length=200), existing_nullable=False)
