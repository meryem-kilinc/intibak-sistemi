"""ders_degil_geri_al: düzeltme türü 'ders_degil_geri_al' (yanlışlıkla "ders değil" işaretini geri almak)

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-10

`parser_corrections.tur` yerel enum değil, VARCHAR + CHECK'tir (0003). Yeni değer için iki kısıt yeniden
oluşturulur: `ck_parser_corrections_tur` (izin verilen türler) ve `ck_parser_corrections_ders_degil`
(ders_kaynagi ve ders_sirasi zorunluluğu geri alma için de geçerli). Veri değişmez.

Sütun genişliği: `tur` sütunu en uzun değere göre VARCHAR(13)'tür ('alan_duzeltme'); 'ders_degil_geri_al' 18
karakterdir. PostgreSQL uzunluğu zorlar, SQLite zorlamaz; bu yüzden sütun VARCHAR(18)'e genişletilir (model ile aynı).

Downgrade: geri alma türünde kayıt varsa veri bozulmasın diye durur.
"""
from alembic import op
import sqlalchemy as sa

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

ESKI_TURLER = ("alan_duzeltme", "ders_ekleme", "ders_degil", "uyari_kapatma", "uyari_acma")
YENI_TURLER = ("alan_duzeltme", "ders_ekleme", "ders_degil", "ders_degil_geri_al", "uyari_kapatma", "uyari_acma")
ESKI_DERS_DEGIL = "tur <> 'ders_degil' OR (ders_kaynagi IS NOT NULL AND ders_sirasi IS NOT NULL)"
YENI_DERS_DEGIL = ("tur NOT IN ('ders_degil', 'ders_degil_geri_al') "
                   "OR (ders_kaynagi IS NOT NULL AND ders_sirasi IS NOT NULL)")


def _tur_kisiti(turler):
    return "tur IN (" + ", ".join(f"'{t}'" for t in turler) + ")"


def _degistir(turler, ders_degil, eski_uzunluk, yeni_uzunluk):
    with op.batch_alter_table("parser_corrections") as batch:
        batch.alter_column("tur", existing_type=sa.String(length=eski_uzunluk),
                           type_=sa.String(length=yeni_uzunluk), existing_nullable=False)
        batch.drop_constraint("ck_parser_corrections_tur", type_="check")
        batch.drop_constraint("ck_parser_corrections_ders_degil", type_="check")
        batch.create_check_constraint("ck_parser_corrections_tur", _tur_kisiti(turler))
        batch.create_check_constraint("ck_parser_corrections_ders_degil", ders_degil)


def upgrade():
    _degistir(YENI_TURLER, YENI_DERS_DEGIL, 13, 18)


def downgrade():
    kullanan = op.get_bind().execute(
        sa.text("SELECT count(*) FROM parser_corrections WHERE tur = 'ders_degil_geri_al'")).scalar()
    if kullanan:
        raise RuntimeError(
            f"{kullanan} düzeltme 'ders_degil_geri_al' türünde; downgrade bunları bozacağı için durduruldu.")
    _degistir(ESKI_TURLER, ESKI_DERS_DEGIL, 18, 13)
