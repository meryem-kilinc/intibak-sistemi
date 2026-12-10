"""matching_tablolari: matching_runs, matching_run_analyses, matching_pair_results

Revision ID: 0006
Revises: 0004
Create Date: 2026-12-10

0005 numarası, `hedef_ders_icerigi` enum değeri için ayrılmıştır (ayrı entegrasyon adımı); bu migration
şimdilik 0004'ün üzerine kurulur. 0005 eklendiğinde bu dosyanın `down_revision` değeri "0005" yapılır.

Sabit değer listeleri VARCHAR + CHECK, JSON alanları PostgreSQL'de JSONB. Yalnızca PostgreSQL'de:
`cikti_sha256` biçim kısıtı, `matching_runs` için `matching_calistirma_koru` tetikleyicisi (değişmez
sütunlar, durum geçişleri, terminal durumlar, `cikti` bir kez) ve diğer iki tablo için
`degismez_kayit_koru` (0003'te oluşturuldu) tetikleyicisi. Satır silme (CASCADE) tetikleyicilere takılmaz.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0006"
down_revision = "0004"
branch_labels = None
depends_on = None


def _json():
    return sa.JSON(none_as_null=True).with_variant(postgresql.JSONB(none_as_null=True), "postgresql")


def _enum(ad, *degerler):
    return sa.Enum(*degerler, name=ad, native_enum=False, create_constraint=True, validate_strings=True)


_CALISTIRMA_KORU = """
CREATE FUNCTION matching_calistirma_koru() RETURNS trigger AS $$
BEGIN
  IF NEW.id IS DISTINCT FROM OLD.id
     OR NEW.petition_id IS DISTINCT FROM OLD.petition_id
     OR NEW.sozlesme_surumu IS DISTINCT FROM OLD.sozlesme_surumu
     OR NEW.matching_surumu IS DISTINCT FROM OLD.matching_surumu
     OR NEW.ad_yontemi IS DISTINCT FROM OLD.ad_yontemi
     OR NEW.icerik_yontemi IS DISTINCT FROM OLD.icerik_yontemi
     OR NEW.ayarlar IS DISTINCT FROM OLD.ayarlar
     OR NEW.girdi_ciftleri IS DISTINCT FROM OLD.girdi_ciftleri
     OR NEW.olusturma_tarihi IS DISTINCT FROM OLD.olusturma_tarihi
  THEN
    RAISE EXCEPTION 'degismez sutun: matching_runs';
  END IF;

  IF NEW.baslatan_id IS DISTINCT FROM OLD.baslatan_id
     AND NOT (OLD.baslatan_id IS NOT NULL AND NEW.baslatan_id IS NULL)
  THEN
    RAISE EXCEPTION 'matching_runs.baslatan_id yalnizca dolu degerden NULL a gecebilir';
  END IF;

  IF NEW.durum IS DISTINCT FROM OLD.durum
     OR NEW.hata_kodu IS DISTINCT FROM OLD.hata_kodu
     OR NEW.baslangic_tarihi IS DISTINCT FROM OLD.baslangic_tarihi
     OR NEW.bitis_tarihi IS DISTINCT FROM OLD.bitis_tarihi
     OR NEW.cikti IS DISTINCT FROM OLD.cikti
     OR NEW.cikti_sha256 IS DISTINCT FROM OLD.cikti_sha256
  THEN
    IF OLD.durum IN ('tamamlandi', 'basarisiz') THEN
      RAISE EXCEPTION 'terminal durum: matching_runs';
    END IF;
    IF NEW.durum IS DISTINCT FROM OLD.durum
       AND NOT ((OLD.durum = 'bekliyor' AND NEW.durum = 'isleniyor')
             OR (OLD.durum = 'isleniyor' AND NEW.durum IN ('tamamlandi', 'basarisiz')))
    THEN
      RAISE EXCEPTION 'gecersiz durum gecisi: % -> %', OLD.durum, NEW.durum;
    END IF;
    IF (OLD.cikti IS NOT NULL OR OLD.cikti_sha256 IS NOT NULL)
       AND (NEW.cikti IS DISTINCT FROM OLD.cikti OR NEW.cikti_sha256 IS DISTINCT FROM OLD.cikti_sha256)
    THEN
      RAISE EXCEPTION 'cikti yalnizca bir kez doldurulabilir: matching_runs';
    END IF;
  END IF;
  RETURN NEW;
END; $$ LANGUAGE plpgsql
"""

# 0003'te oluşturulmuş olması beklenir; yoksa (ör. yalnızca 0006 uygulanan bir zincir) burada tanımlanır.
_DEGISMEZ_KAYIT_KORU = """
CREATE OR REPLACE FUNCTION degismez_kayit_koru() RETURNS trigger AS $$
DECLARE kullanici_sutunu text := TG_ARGV[0];
BEGIN
  IF kullanici_sutunu <> ''
     AND (to_jsonb(NEW) - kullanici_sutunu) = (to_jsonb(OLD) - kullanici_sutunu)
     AND (to_jsonb(OLD) -> kullanici_sutunu) <> 'null'::jsonb
     AND (to_jsonb(NEW) -> kullanici_sutunu) =  'null'::jsonb
  THEN
    RETURN NEW;
  END IF;
  RAISE EXCEPTION 'degismez kayit: %', TG_TABLE_NAME;
END; $$ LANGUAGE plpgsql
"""


def upgrade():
    op.create_table(
        "matching_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("petition_id", sa.Integer(), nullable=False),
        sa.Column("durum", _enum("ck_matching_runs_durum", "bekliyor", "isleniyor", "tamamlandi", "basarisiz"), nullable=False),
        sa.Column("hata_kodu", sa.String(length=50), nullable=True),
        sa.Column("sozlesme_surumu", sa.String(length=20), nullable=False),
        sa.Column("matching_surumu", sa.String(length=50), nullable=False),
        sa.Column("ad_yontemi", sa.String(length=100), nullable=False),
        sa.Column("icerik_yontemi", sa.String(length=100), nullable=True),
        sa.Column("ayarlar", _json(), nullable=False),
        sa.Column("girdi_ciftleri", _json(), nullable=False),
        sa.Column("cikti", _json(), nullable=True),
        sa.Column("cikti_sha256", sa.String(length=64), nullable=True),
        sa.Column("baslatan_id", sa.Integer(), nullable=True),
        sa.Column("olusturma_tarihi", sa.DateTime(), nullable=False),
        sa.Column("baslangic_tarihi", sa.DateTime(), nullable=True),
        sa.Column("bitis_tarihi", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["petition_id"], ["petitions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["baslatan_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("(cikti IS NULL) = (cikti_sha256 IS NULL)", name="ck_matching_runs_cikti_ozet_birlikte"),
        sa.CheckConstraint("(durum = 'tamamlandi') = (cikti IS NOT NULL)", name="ck_matching_runs_tamamlandi_cikti"),
        sa.CheckConstraint("(durum = 'basarisiz') = (hata_kodu IS NOT NULL)", name="ck_matching_runs_hata_kodu"),
        sa.CheckConstraint("cikti_sha256 IS NULL OR length(cikti_sha256) = 64", name="ck_matching_runs_sha256_uzunluk"),
        sa.CheckConstraint(
            "bitis_tarihi IS NULL OR baslangic_tarihi IS NULL OR bitis_tarihi >= baslangic_tarihi",
            name="ck_matching_runs_tarih_sirasi",
        ),
    )
    op.create_index(op.f("ix_matching_runs_id"), "matching_runs", ["id"], unique=False)
    op.create_index("ix_matching_runs_petition_id_id", "matching_runs", ["petition_id", "id"], unique=False)

    op.create_table(
        "matching_run_analyses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("calistirma_id", sa.Integer(), nullable=False),
        sa.Column("analiz_id", sa.Integer(), nullable=False),
        sa.Column("rol", _enum("ck_matching_run_analyses_rol", "kaynak_transkript", "kaynak_ders_paketi", "hedef_ders_paketi"), nullable=False),
        sa.Column("onaylanan_duzeltme_surumu", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["calistirma_id"], ["matching_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["analiz_id"], ["parser_analyses.id"], deferrable=True, initially="DEFERRED"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("calistirma_id", "analiz_id", name="uq_matching_run_analyses_analiz"),
        sa.UniqueConstraint("calistirma_id", "rol", name="uq_matching_run_analyses_rol"),
        sa.CheckConstraint("onaylanan_duzeltme_surumu >= 0", name="ck_matching_run_analyses_surum"),
    )
    op.create_index(op.f("ix_matching_run_analyses_id"), "matching_run_analyses", ["id"], unique=False)

    op.create_table(
        "matching_pair_results",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("calistirma_id", sa.Integer(), nullable=False),
        sa.Column("petition_course_id", sa.Integer(), nullable=False),
        sa.Column("sonuc_turu", _enum("ck_matching_pair_results_sonuc_turu", "degerlendirildi", "manuel_inceleme"), nullable=False),
        sa.Column("manuel_inceleme_nedeni", sa.String(length=50), nullable=True),
        sa.Column("kaynak_analiz_id", sa.Integer(), nullable=True),
        sa.Column("kaynak_ders_sirasi", sa.Integer(), nullable=True),
        sa.Column("hedef_analiz_id", sa.Integer(), nullable=True),
        sa.Column("hedef_ders_sirasi", sa.Integer(), nullable=True),
        sa.Column("kaynak_ders_kodu", sa.String(length=30), nullable=True),
        sa.Column("kaynak_ders_adi", sa.String(length=300), nullable=True),
        sa.Column("hedef_ders_kodu", sa.String(length=30), nullable=True),
        sa.Column("hedef_ders_adi", sa.String(length=300), nullable=True),
        sa.Column("oneri", _enum("ck_matching_pair_results_oneri", "kabul", "ret", "belirsiz"), nullable=True),
        sa.Column("uygulanan_kural", sa.String(length=50), nullable=True),
        sa.Column("gerekce", sa.Text(), nullable=True),
        sa.Column("ad_benzerligi", sa.Float(), nullable=True),
        sa.Column("icerik_benzerligi", sa.Float(), nullable=True),
        sa.Column("icerik_aciklama", sa.Float(), nullable=True),
        sa.Column("icerik_konular", sa.Float(), nullable=True),
        sa.Column("icerik_ciktilar", sa.Float(), nullable=True),
        sa.Column("icerik_karsilastirmasi_yapildi", sa.Boolean(), nullable=False),
        sa.Column("kaynak_kredi", sa.Integer(), nullable=True),
        sa.Column("hedef_kredi", sa.Integer(), nullable=True),
        sa.Column("delta_k", sa.Integer(), nullable=True),
        sa.Column("belirsizlik_nedenleri", _json(), nullable=False),
        sa.Column("uyarilar", _json(), nullable=False),
        sa.ForeignKeyConstraint(["calistirma_id"], ["matching_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["petition_course_id"], ["petition_courses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["calistirma_id", "kaynak_analiz_id"],
            ["matching_run_analyses.calistirma_id", "matching_run_analyses.analiz_id"],
            ondelete="CASCADE", name="fk_matching_pair_results_kaynak_analiz"),
        sa.ForeignKeyConstraint(
            ["calistirma_id", "hedef_analiz_id"],
            ["matching_run_analyses.calistirma_id", "matching_run_analyses.analiz_id"],
            ondelete="CASCADE", name="fk_matching_pair_results_hedef_analiz"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("calistirma_id", "petition_course_id", name="uq_matching_pair_results_cift"),
        sa.CheckConstraint(
            "(sonuc_turu = 'manuel_inceleme' AND manuel_inceleme_nedeni IS NOT NULL AND oneri IS NULL "
            "AND uygulanan_kural IS NULL AND gerekce IS NULL) OR "
            "(sonuc_turu = 'degerlendirildi' AND manuel_inceleme_nedeni IS NULL AND oneri IS NOT NULL "
            "AND uygulanan_kural IS NOT NULL AND gerekce IS NOT NULL)",
            name="ck_matching_pair_results_sonuc_alanlari"),
        sa.CheckConstraint("(kaynak_analiz_id IS NULL) = (kaynak_ders_sirasi IS NULL)",
                           name="ck_matching_pair_results_kaynak_atif"),
        sa.CheckConstraint("(hedef_analiz_id IS NULL) = (hedef_ders_sirasi IS NULL)",
                           name="ck_matching_pair_results_hedef_atif"),
        sa.CheckConstraint("(kaynak_ders_sirasi IS NULL OR kaynak_ders_sirasi >= 0) AND "
                           "(hedef_ders_sirasi IS NULL OR hedef_ders_sirasi >= 0)",
                           name="ck_matching_pair_results_ders_sirasi"),
        sa.CheckConstraint(
            "(ad_benzerligi IS NULL OR (ad_benzerligi >= 0 AND ad_benzerligi <= 1)) AND "
            "(icerik_benzerligi IS NULL OR (icerik_benzerligi >= 0 AND icerik_benzerligi <= 1)) AND "
            "(icerik_aciklama IS NULL OR (icerik_aciklama >= 0 AND icerik_aciklama <= 1)) AND "
            "(icerik_konular IS NULL OR (icerik_konular >= 0 AND icerik_konular <= 1)) AND "
            "(icerik_ciktilar IS NULL OR (icerik_ciktilar >= 0 AND icerik_ciktilar <= 1))",
            name="ck_matching_pair_results_skor_araligi"),
        sa.CheckConstraint(
            "(icerik_karsilastirmasi_yapildi IS TRUE AND icerik_benzerligi IS NOT NULL) OR "
            "(icerik_karsilastirmasi_yapildi IS FALSE AND icerik_benzerligi IS NULL AND icerik_aciklama IS NULL "
            "AND icerik_konular IS NULL AND icerik_ciktilar IS NULL)",
            name="ck_matching_pair_results_icerik"),
        sa.CheckConstraint("(kaynak_kredi IS NULL OR hedef_kredi IS NULL) = (delta_k IS NULL)",
                           name="ck_matching_pair_results_delta_k_dolu"),
        sa.CheckConstraint("delta_k IS NULL OR delta_k = kaynak_kredi - hedef_kredi",
                           name="ck_matching_pair_results_delta_k_yon"),
    )
    op.create_index(op.f("ix_matching_pair_results_id"), "matching_pair_results", ["id"], unique=False)
    op.create_index(op.f("ix_matching_pair_results_petition_course_id"), "matching_pair_results",
                    ["petition_course_id"], unique=False)

    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            "ALTER TABLE matching_runs ADD CONSTRAINT ck_matching_runs_sha256_bicim "
            "CHECK (cikti_sha256 IS NULL OR cikti_sha256 ~ '^[0-9a-f]{64}$')"
        )
        op.execute(_CALISTIRMA_KORU)
        op.execute("CREATE TRIGGER matching_runs_degismez BEFORE UPDATE ON matching_runs "
                   "FOR EACH ROW EXECUTE FUNCTION matching_calistirma_koru()")
        op.execute(_DEGISMEZ_KAYIT_KORU)
        for tablo in ("matching_run_analyses", "matching_pair_results"):
            op.execute(f"CREATE TRIGGER {tablo}_degismez BEFORE UPDATE ON {tablo} "
                       f"FOR EACH ROW EXECUTE FUNCTION degismez_kayit_koru('')")


def downgrade():
    # Yalnızca bu migration'ın oluşturduğu nesneleri kaldırır. degismez_kayit_koru() 0003'e aittir, kalır.
    if op.get_bind().dialect.name == "postgresql":
        for tablo in ("matching_pair_results", "matching_run_analyses"):
            op.execute(f"DROP TRIGGER IF EXISTS {tablo}_degismez ON {tablo}")
        op.execute("DROP TRIGGER IF EXISTS matching_runs_degismez ON matching_runs")
        op.execute("DROP FUNCTION IF EXISTS matching_calistirma_koru()")
    op.drop_index(op.f("ix_matching_pair_results_petition_course_id"), table_name="matching_pair_results")
    op.drop_index(op.f("ix_matching_pair_results_id"), table_name="matching_pair_results")
    op.drop_table("matching_pair_results")
    op.drop_index(op.f("ix_matching_run_analyses_id"), table_name="matching_run_analyses")
    op.drop_table("matching_run_analyses")
    op.drop_index("ix_matching_runs_petition_id_id", table_name="matching_runs")
    op.drop_index(op.f("ix_matching_runs_id"), table_name="matching_runs")
    op.drop_table("matching_runs")
