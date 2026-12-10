"""belge_surumleri: document_versions + mevcut belgeler için surum_no=1

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-09

Mevcut her `documents` satırı için `surum_no = 1` kaydı eklenir (`sha256` ve `boyut_bayt` boş;
`scripts/sha256_doldur.py` dosyalardan doldurur). `documents` tablosu aynen kalır; mevcut API bozulmaz.

Yalnızca PostgreSQL'de: `sha256` biçim kısıtı (küçük harf hex) ve değişmezlik tetikleyicisi (§4.5).
Veri aktarımı ve diğer her adım iki veritabanında da aynı çalışır.

GEÇİŞ UYARISI: Bu migration `main`'e, Meryem'in yeni yükleme kodu (document_versions'a yazan,
eski dosyayı silmeyen) ile AYNI entegrasyonda girmelidir; aksi halde `documents` ile `document_versions`
ayrışır (taslak §6.2, "Geçiş penceresi uyarısı").
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

_SURUM_KAYDI_KORU = """
CREATE FUNCTION surum_kaydi_koru() RETURNS trigger AS $$
BEGIN
  IF (to_jsonb(NEW) - 'yukleyen_id') = (to_jsonb(OLD) - 'yukleyen_id')
     AND (to_jsonb(OLD) -> 'yukleyen_id') <> 'null'::jsonb
     AND (to_jsonb(NEW) -> 'yukleyen_id') = 'null'::jsonb
  THEN
    RETURN NEW;  -- ON DELETE SET NULL
  END IF;
  IF OLD.sha256 IS NULL AND NEW.sha256 IS NOT NULL
     AND (to_jsonb(NEW) - 'sha256') = (to_jsonb(OLD) - 'sha256')
  THEN
    RETURN NEW;  -- boş sha256'nın betikle bir kez doldurulması
  END IF;
  RAISE EXCEPTION 'degismez kayit: %', TG_TABLE_NAME;
END; $$ LANGUAGE plpgsql
"""


def upgrade():
    op.create_table(
        "document_versions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("surum_no", sa.Integer(), nullable=False),
        sa.Column("dosya_adi", sa.String(length=255), nullable=False),
        sa.Column("dosya_yolu", sa.String(length=500), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=True),
        sa.Column("boyut_bayt", sa.BigInteger(), nullable=True),
        sa.Column("yukleyen_id", sa.Integer(), nullable=True),
        sa.Column("yuklenme_tarihi", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["yukleyen_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("document_id", "surum_no", name="uq_document_versions_belge_surum"),
        sa.CheckConstraint("surum_no >= 1", name="ck_document_versions_surum_no"),
        sa.CheckConstraint("sha256 IS NULL OR length(sha256) = 64", name="ck_document_versions_sha256_uzunluk"),
        sa.CheckConstraint("sha256 IS NOT NULL OR surum_no = 1", name="ck_document_versions_sha256_zorunlu"),
        sa.CheckConstraint("boyut_bayt IS NULL OR boyut_bayt >= 0", name="ck_document_versions_boyut"),
    )
    op.create_index(op.f("ix_document_versions_id"), "document_versions", ["id"], unique=False)
    op.create_index(op.f("ix_document_versions_document_id"), "document_versions", ["document_id"], unique=False)

    # Mevcut belgeler: surum_no = 1 (sha256 sonradan scripts/sha256_doldur.py ile doldurulur)
    op.execute(
        "INSERT INTO document_versions (document_id, surum_no, dosya_adi, dosya_yolu, yuklenme_tarihi) "
        "SELECT id, 1, dosya_adi, dosya_yolu, yuklenme_tarihi FROM documents"
    )

    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            "ALTER TABLE document_versions ADD CONSTRAINT ck_document_versions_sha256_bicim "
            "CHECK (sha256 IS NULL OR sha256 ~ '^[0-9a-f]{64}$')"
        )
        op.execute(_SURUM_KAYDI_KORU)
        op.execute(
            "CREATE TRIGGER document_versions_degismez BEFORE UPDATE ON document_versions "
            "FOR EACH ROW EXECUTE FUNCTION surum_kaydi_koru()"
        )


def downgrade():
    # Yalnızca yeni tabloyu kaldırır; `documents` ve diğer mevcut tablolardaki veriye dokunmaz.
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS document_versions_degismez ON document_versions")
        op.execute("DROP FUNCTION IF EXISTS surum_kaydi_koru()")
    op.drop_index(op.f("ix_document_versions_document_id"), table_name="document_versions")
    op.drop_index(op.f("ix_document_versions_id"), table_name="document_versions")
    op.drop_table("document_versions")
