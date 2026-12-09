"""parser_tablolari: parser_analyses, parser_raw_outputs, parser_corrections, parser_approvals

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-09

Sabit değer listeleri yerel PostgreSQL enum'u değil, VARCHAR + CHECK kısıtıdır. JSON alanları
PostgreSQL'de JSONB'dir. Yalnızca PostgreSQL'de: `cikti_sha256` biçim kısıtı ve değişmezlik
tetikleyicileri (§4.5): ham çıktı için tam yasak; düzeltme ve onay için yalnızca kullanıcı sütununun
`ON DELETE SET NULL` ile NULL'a geçmesine izin verilir. `parser_analyses` için tetikleyici konmaz;
izin verilen sütun listesi yalnızca SQLAlchemy dinleyicisindedir (app/core/degismezlik.py).
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def _json():
    return sa.JSON(none_as_null=True).with_variant(postgresql.JSONB(none_as_null=True), "postgresql")


def _enum(ad, *degerler):
    return sa.Enum(*degerler, name=ad, native_enum=False, create_constraint=True, validate_strings=True)


_DEGISMEZ_KAYIT_KORU = """
CREATE FUNCTION degismez_kayit_koru() RETURNS trigger AS $$
DECLARE kullanici_sutunu text := TG_ARGV[0];  -- bos metin: istisna yok
BEGIN
  IF kullanici_sutunu <> ''
     AND (to_jsonb(NEW) - kullanici_sutunu) = (to_jsonb(OLD) - kullanici_sutunu)
     AND (to_jsonb(OLD) -> kullanici_sutunu) <> 'null'::jsonb
     AND (to_jsonb(NEW) -> kullanici_sutunu) =  'null'::jsonb
  THEN
    RETURN NEW;  -- ON DELETE SET NULL
  END IF;
  RAISE EXCEPTION 'degismez kayit: %', TG_TABLE_NAME;
END; $$ LANGUAGE plpgsql
"""


def upgrade():
    op.create_table(
        "parser_analyses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("petition_id", sa.Integer(), nullable=False),
        sa.Column("document_version_id", sa.Integer(), nullable=False),
        sa.Column("baslatan_id", sa.Integer(), nullable=True),
        sa.Column("durum", _enum("ck_parser_analyses_durum", "bekliyor", "isleniyor", "tamamlandi", "kismi", "basarisiz"), nullable=False),
        sa.Column("hata_kodu", sa.String(length=60), nullable=True),
        sa.Column("duzeltme_surumu", sa.Integer(), nullable=False),
        sa.Column("baslangic_tarihi", sa.DateTime(), nullable=True),
        sa.Column("bitis_tarihi", sa.DateTime(), nullable=True),
        sa.Column("olusturma_tarihi", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["petition_id"], ["petitions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["document_version_id"], ["document_versions.id"]),
        sa.ForeignKeyConstraint(["baslatan_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("hata_kodu IS NULL OR durum = 'basarisiz'", name="ck_parser_analyses_hata_kodu"),
        sa.CheckConstraint("duzeltme_surumu >= 0", name="ck_parser_analyses_duzeltme_surumu"),
        sa.CheckConstraint(
            "bitis_tarihi IS NULL OR baslangic_tarihi IS NULL OR bitis_tarihi >= baslangic_tarihi",
            name="ck_parser_analyses_tarih_sirasi",
        ),
    )
    op.create_index(op.f("ix_parser_analyses_id"), "parser_analyses", ["id"], unique=False)
    op.create_index(op.f("ix_parser_analyses_petition_id"), "parser_analyses", ["petition_id"], unique=False)
    op.create_index("ix_parser_analyses_surum_durum_id", "parser_analyses", ["document_version_id", "durum", "id"], unique=False)

    op.create_table(
        "parser_raw_outputs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("analysis_id", sa.Integer(), nullable=False),
        sa.Column("belge_turu", sa.String(length=30), nullable=False),
        sa.Column("parser_surumu", sa.String(length=40), nullable=False),
        sa.Column("sozlesme_surumu", sa.String(length=10), nullable=False),
        sa.Column("ayrisma_durumu", _enum("ck_parser_raw_outputs_ayrisma_durumu", "tamamlandi", "kismi", "basarisiz"), nullable=False),
        sa.Column("cikti", _json(), nullable=False),
        sa.Column("cikti_sha256", sa.String(length=64), nullable=False),
        sa.Column("cikti_hash_yontemi", sa.String(length=20), nullable=False),
        sa.Column("ayristirma_tarihi", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["analysis_id"], ["parser_analyses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("analysis_id", name="uq_parser_raw_outputs_analiz"),
        sa.CheckConstraint("length(cikti_sha256) = 64", name="ck_parser_raw_outputs_sha256_uzunluk"),
    )
    op.create_index(op.f("ix_parser_raw_outputs_id"), "parser_raw_outputs", ["id"], unique=False)

    op.create_table(
        "parser_corrections",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("analysis_id", sa.Integer(), nullable=False),
        sa.Column("surum_no", sa.Integer(), nullable=False),
        sa.Column("tur", _enum("ck_parser_corrections_tur", "alan_duzeltme", "ders_ekleme", "ders_degil", "uyari_kapatma", "uyari_acma"), nullable=False),
        sa.Column("ders_kaynagi", _enum("ck_parser_corrections_ders_kaynagi", "ham", "eklenen"), nullable=True),
        sa.Column("ders_sirasi", sa.Integer(), nullable=True),
        sa.Column("uyari_sirasi", sa.Integer(), nullable=True),
        sa.Column("alan", sa.String(length=40), nullable=True),
        sa.Column("eski_deger", _json(), nullable=True),
        sa.Column("yeni_deger", _json(), nullable=True),
        sa.Column("gerekce", sa.Text(), nullable=True),
        sa.Column("duzelten_id", sa.Integer(), nullable=True),
        sa.Column("duzeltme_tarihi", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["analysis_id"], ["parser_analyses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["duzelten_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("surum_no >= 1", name="ck_parser_corrections_surum_no"),
        sa.CheckConstraint(
            "tur <> 'alan_duzeltme' OR (ders_kaynagi IS NOT NULL AND ders_sirasi IS NOT NULL AND alan IS NOT NULL)",
            name="ck_parser_corrections_alan_duzeltme",
        ),
        sa.CheckConstraint(
            "tur <> 'ders_ekleme' OR (ders_kaynagi = 'eklenen' AND yeni_deger IS NOT NULL)",
            name="ck_parser_corrections_ders_ekleme",
        ),
        sa.CheckConstraint(
            "tur <> 'ders_degil' OR (ders_kaynagi IS NOT NULL AND ders_sirasi IS NOT NULL)",
            name="ck_parser_corrections_ders_degil",
        ),
        sa.CheckConstraint(
            "tur NOT IN ('uyari_kapatma', 'uyari_acma') OR uyari_sirasi IS NOT NULL",
            name="ck_parser_corrections_uyari",
        ),
    )
    op.create_index(op.f("ix_parser_corrections_id"), "parser_corrections", ["id"], unique=False)
    op.create_index(op.f("ix_parser_corrections_analysis_id"), "parser_corrections", ["analysis_id"], unique=False)

    op.create_table(
        "parser_approvals",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("analysis_id", sa.Integer(), nullable=False),
        sa.Column("duzeltme_surumu", sa.Integer(), nullable=False),
        sa.Column("onaylayan_id", sa.Integer(), nullable=True),
        sa.Column("onay_tarihi", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["analysis_id"], ["parser_analyses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["onaylayan_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("analysis_id", "duzeltme_surumu", name="uq_parser_approvals_analiz_surum"),
        sa.CheckConstraint("duzeltme_surumu >= 0", name="ck_parser_approvals_duzeltme_surumu"),
    )
    op.create_index(op.f("ix_parser_approvals_id"), "parser_approvals", ["id"], unique=False)
    op.create_index(op.f("ix_parser_approvals_analysis_id"), "parser_approvals", ["analysis_id"], unique=False)

    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            "ALTER TABLE parser_raw_outputs ADD CONSTRAINT ck_parser_raw_outputs_sha256_bicim "
            "CHECK (cikti_sha256 ~ '^[0-9a-f]{64}$')"
        )
        op.execute(_DEGISMEZ_KAYIT_KORU)
        for tablo, sutun in (("parser_raw_outputs", ""), ("parser_corrections", "duzelten_id"),
                             ("parser_approvals", "onaylayan_id")):
            op.execute(
                f"CREATE TRIGGER {tablo}_degismez BEFORE UPDATE ON {tablo} "
                f"FOR EACH ROW EXECUTE FUNCTION degismez_kayit_koru('{sutun}')"
            )


def downgrade():
    # Yalnızca bu migration'ın oluşturduğu tabloları kaldırır; mevcut tablolardaki veriye dokunmaz.
    if op.get_bind().dialect.name == "postgresql":
        for tablo in ("parser_approvals", "parser_corrections", "parser_raw_outputs"):
            op.execute(f"DROP TRIGGER IF EXISTS {tablo}_degismez ON {tablo}")
        op.execute("DROP FUNCTION IF EXISTS degismez_kayit_koru()")
    op.drop_index(op.f("ix_parser_approvals_analysis_id"), table_name="parser_approvals")
    op.drop_index(op.f("ix_parser_approvals_id"), table_name="parser_approvals")
    op.drop_table("parser_approvals")
    op.drop_index(op.f("ix_parser_corrections_analysis_id"), table_name="parser_corrections")
    op.drop_index(op.f("ix_parser_corrections_id"), table_name="parser_corrections")
    op.drop_table("parser_corrections")
    op.drop_index(op.f("ix_parser_raw_outputs_id"), table_name="parser_raw_outputs")
    op.drop_table("parser_raw_outputs")
    op.drop_index("ix_parser_analyses_surum_durum_id", table_name="parser_analyses")
    op.drop_index(op.f("ix_parser_analyses_petition_id"), table_name="parser_analyses")
    op.drop_index(op.f("ix_parser_analyses_id"), table_name="parser_analyses")
    op.drop_table("parser_analyses")
