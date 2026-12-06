"""baslangic: bugünkü şema (create_all ile kurulanın aynısı)

Revision ID: 0001
Revises:
Create Date: 2026-12-06

DİKKAT: Mevcut veritabanlarında BU REVİZYON ÇALIŞTIRILMAZ. Şema zaten vardır; taslak §6.1'deki
damga kapısı geçildikten sonra `alembic stamp 0001` ile işaretlenir. Yeni (boş) veritabanında
şemayı kurar.

Adlandırma: Bugünkü modellerde kısıt adlandırma kuralı yoktur; PK/FK adlarını PostgreSQL verir.
Bu yüzden burada da açık ad VERİLMEZ (yalnızca modelde açık olan `uq_users_email` ve
`index=True` ile gelen `ix_*` indeksleri). Enum tipleri SQLAlchemy'nin ürettiği gibi üye ADLARINI
etiket olarak taşır (örn. `durumenum`: beklemede, inceleniyor, ...).

`downgrade` yalnızca boş/yeni veritabanı içindir ve tüm veriyi siler.
"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ad_soyad", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=200), nullable=False),
        sa.Column("sifre_hash", sa.String(length=255), nullable=False),
        sa.Column("rol", sa.Enum("ogrenci", "hoca", "ogrenci_isleri", name="rolenum"), nullable=False),
        sa.Column("ogrenci_no", sa.String(length=20), nullable=True),
        sa.Column("bolum", sa.String(length=200), nullable=True),
        sa.Column("donem", sa.String(length=20), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )
    op.create_index(op.f("ix_users_id"), "users", ["id"], unique=False)

    op.create_table(
        "petitions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ogrenci_id", sa.Integer(), nullable=False),
        sa.Column("geldigi_universite", sa.String(length=200), nullable=False),
        sa.Column("geldigi_bolum", sa.String(length=200), nullable=False),
        sa.Column(
            "gelis_turu",
            sa.Enum("yatay_gecis", "dikey_gecis", "erasmus", "uluslararasi", name="gelisturuenum"),
            nullable=False,
        ),
        sa.Column("aciklama", sa.Text(), nullable=True),
        sa.Column("telefon", sa.String(length=20), nullable=True),
        sa.Column("adres", sa.Text(), nullable=True),
        sa.Column("basvuru_tarihi", sa.DateTime(), nullable=True),
        sa.Column(
            "durum",
            sa.Enum(
                "beklemede", "inceleniyor", "komisyon_tamamlandi", "arsivlendi",
                "onaylandi", "kismen_onaylandi", "reddedildi", "iade_edildi",
                name="durumenum",
            ),
            nullable=False,
        ),
        sa.Column("hoca_notu", sa.Text(), nullable=True),
        sa.Column("intibak_sinifi", sa.String(length=10), nullable=True),
        sa.Column("beyan_onayi", sa.Boolean(), nullable=False),
        sa.Column("degerlendiren_id", sa.Integer(), nullable=True),
        sa.Column("degerlendirme_durumu", sa.String(length=20), nullable=True),
        sa.Column("degerlendirme_tarihi", sa.DateTime(), nullable=True),
        sa.Column("arsivlendi", sa.Boolean(), nullable=False),
        sa.Column("arsivlenme_tarihi", sa.DateTime(), nullable=True),
        sa.Column("arsivleyen_id", sa.Integer(), nullable=True),
        sa.Column("olusturma_tarihi", sa.DateTime(), nullable=False),
        sa.Column("guncelleme_tarihi", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["ogrenci_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["degerlendiren_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["arsivleyen_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_petitions_id"), "petitions", ["id"], unique=False)
    op.create_index(op.f("ix_petitions_ogrenci_id"), "petitions", ["ogrenci_id"], unique=False)

    op.create_table(
        "petition_courses",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("petition_id", sa.Integer(), nullable=False),
        sa.Column("kaynak_ders_kodu", sa.String(length=30), nullable=False),
        sa.Column("kaynak_ders_adi", sa.String(length=200), nullable=False),
        sa.Column("kaynak_akts", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("kaynak_not", sa.String(length=10), nullable=True),
        sa.Column("hedef_ders_kodu", sa.String(length=30), nullable=False),
        sa.Column("hedef_ders_adi", sa.String(length=200), nullable=False),
        sa.Column(
            "karar",
            sa.Enum("uygun", "uygun_degil", "ek_belge", "bekliyor", name="kararenum"),
            nullable=True,
        ),
        sa.Column("gerekce", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["petition_id"], ["petitions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_petition_courses_id"), "petition_courses", ["id"], unique=False)
    op.create_index(op.f("ix_petition_courses_petition_id"), "petition_courses", ["petition_id"], unique=False)

    op.create_table(
        "documents",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("petition_id", sa.Integer(), nullable=False),
        sa.Column("tur", sa.Enum("transkript", "ders_icerigi", name="dosyaturenum"), nullable=False),
        sa.Column("dosya_adi", sa.String(length=255), nullable=False),
        sa.Column("dosya_yolu", sa.String(length=500), nullable=False),
        sa.Column("yuklenme_tarihi", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["petition_id"], ["petitions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_documents_id"), "documents", ["id"], unique=False)
    op.create_index(op.f("ix_documents_petition_id"), "documents", ["petition_id"], unique=False)


def downgrade():
    # Yalnızca boş/yeni veritabanı için; mevcut veritabanında çalıştırılmaz.
    op.drop_index(op.f("ix_documents_petition_id"), table_name="documents")
    op.drop_index(op.f("ix_documents_id"), table_name="documents")
    op.drop_table("documents")
    op.drop_index(op.f("ix_petition_courses_petition_id"), table_name="petition_courses")
    op.drop_index(op.f("ix_petition_courses_id"), table_name="petition_courses")
    op.drop_table("petition_courses")
    op.drop_index(op.f("ix_petitions_ogrenci_id"), table_name="petitions")
    op.drop_index(op.f("ix_petitions_id"), table_name="petitions")
    op.drop_table("petitions")
    op.drop_index(op.f("ix_users_id"), table_name="users")
    op.drop_table("users")

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for ad in ("dosyaturenum", "kararenum", "durumenum", "gelisturuenum", "rolenum"):
            op.execute(f"DROP TYPE IF EXISTS {ad}")
