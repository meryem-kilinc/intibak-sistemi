"""hedef_ders_icerigi_turu: documents.tur için 'hedef_ders_icerigi' değeri (KSÜ hedef ders bilgi paketi)

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-10

PostgreSQL'de `dosyaturenum` yerel bir enum türüdür; değer eklemek `ALTER TYPE ... ADD VALUE` ister ve bu komut
bir işlem bloğu içinde çalıştırılamaz, bu yüzden `autocommit_block()` kullanılır. `IF NOT EXISTS` migration'ı
yeniden çalıştırılabilir (idempotent) yapar. SQLite'ta tür VARCHAR olarak saklanır ve CHECK kısıtı yoktur
(SQLAlchemy `Enum(create_constraint=False)` varsayılanı), bu yüzden yapılacak bir şey yoktur.

Downgrade: PostgreSQL enum değeri doğrudan silemez; tür yeniden oluşturulur. Veritabanında `hedef_ders_icerigi`
türünde belge varsa downgrade veri kaybını önlemek için durur.
"""
from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

YENI_DEGER = "hedef_ders_icerigi"
ESKI_DEGERLER = ("transkript", "ders_icerigi")


def upgrade():
    if op.get_bind().dialect.name != "postgresql":
        return
    with op.get_context().autocommit_block():
        op.execute(f"ALTER TYPE dosyaturenum ADD VALUE IF NOT EXISTS '{YENI_DEGER}'")


def downgrade():
    baglanti = op.get_bind()
    if baglanti.dialect.name != "postgresql":
        return
    kullanan = baglanti.execute(
        sa.text("SELECT count(*) FROM documents WHERE tur::text = :d"), {"d": YENI_DEGER}).scalar()
    if kullanan:
        raise RuntimeError(
            f"{kullanan} belge '{YENI_DEGER}' türünde; downgrade bu belgeleri bozacağı için durduruldu. "
            "Önce bu belgeleri başka türe taşıyın veya silin.")
    op.execute("ALTER TYPE dosyaturenum RENAME TO dosyaturenum_eski")
    op.execute("CREATE TYPE dosyaturenum AS ENUM ('transkript', 'ders_icerigi')")
    op.execute("ALTER TABLE documents ALTER COLUMN tur TYPE dosyaturenum USING tur::text::dosyaturenum")
    op.execute("DROP TYPE dosyaturenum_eski")
