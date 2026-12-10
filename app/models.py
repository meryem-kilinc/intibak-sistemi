import enum
from datetime import datetime
from sqlalchemy import (
    BigInteger, CheckConstraint, Column, DateTime, Enum, Float, ForeignKey, ForeignKeyConstraint, Index,
    Integer, JSON, Numeric, String, Text, Boolean, UniqueConstraint, exists,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import object_session, relationship
from app.database import Base


# ── Değer listeleri ────────────────────────────────────────────────────────────

class RolEnum(str, enum.Enum):
    ogrenci = "ogrenci"
    hoca = "hoca"
    ogrenci_isleri = "ogrenci_isleri"


class GelisTuruEnum(str, enum.Enum):
    yatay_gecis = "yatay_gecis"
    dikey_gecis = "dikey_gecis"
    erasmus = "erasmus"
    uluslararasi = "uluslararasi"


class DurumEnum(str, enum.Enum):
    beklemede = "Beklemede"
    inceleniyor = "İnceleniyor"
    komisyon_tamamlandi = "Komisyon Değerlendirmesi Tamamlandı"
    arsivlendi = "Arşivlendi"
    onaylandi = "Onaylandı"
    kismen_onaylandi = "Kısmen Onaylandı"
    reddedildi = "Reddedildi"
    iade_edildi = "İade Edildi"


class KararEnum(str, enum.Enum):
    uygun = "Uygun"
    uygun_degil = "Uygun Değil"
    ek_belge = "Ek Belge"
    bekliyor = "Bekliyor"


class DosyaTurEnum(str, enum.Enum):
    transkript = "transkript"
    ders_icerigi = "ders_icerigi"
    hedef_ders_icerigi = "hedef_ders_icerigi"


# ── Tablolar ────────────────────────────────────────────────────────────────────

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    ad_soyad = Column(String(120), nullable=False)
    email = Column(String(200), nullable=False)
    sifre_hash = Column(String(255), nullable=False)
    rol = Column(Enum(RolEnum), nullable=False)
    ogrenci_no = Column(String(20), nullable=True)
    bolum = Column(String(200), nullable=True)
    donem = Column(String(20), nullable=True)

    __table_args__ = (UniqueConstraint("email", name="uq_users_email"),)

    petitions = relationship("Petition", back_populates="ogrenci",
                             foreign_keys="Petition.ogrenci_id",
                             cascade="all, delete-orphan")

    def __repr__(self):
        return f"<User id={self.id} email={self.email} rol={self.rol}>"


class Petition(Base):
    __tablename__ = "petitions"

    id = Column(Integer, primary_key=True, index=True)
    ogrenci_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    geldigi_universite = Column(String(200), nullable=False)
    geldigi_bolum = Column(String(200), nullable=False)
    gelis_turu = Column(Enum(GelisTuruEnum), nullable=False)
    aciklama = Column(Text, nullable=True)
    telefon = Column(String(20), nullable=True)
    adres = Column(Text, nullable=True)
    basvuru_tarihi = Column(DateTime, nullable=True)
    durum = Column(Enum(DurumEnum), nullable=False, default=DurumEnum.beklemede)
    hoca_notu = Column(Text, nullable=True)
    intibak_sinifi = Column(String(10), nullable=True)
    beyan_onayi = Column(Boolean, default=False, nullable=False)
    degerlendiren_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    degerlendirme_durumu = Column(String(20), nullable=True)  # "taslak" veya "kesin"
    degerlendirme_tarihi = Column(DateTime, nullable=True)
    arsivlendi = Column(Boolean, default=False, nullable=False)
    arsivlenme_tarihi = Column(DateTime, nullable=True)
    arsivleyen_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    olusturma_tarihi = Column(DateTime, default=datetime.utcnow, nullable=False)
    guncelleme_tarihi = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    ogrenci = relationship("User", back_populates="petitions", foreign_keys=[ogrenci_id])
    degerlendiren = relationship("User", foreign_keys=[degerlendiren_id])
    arsivleyen = relationship("User", foreign_keys=[arsivleyen_id])
    # Dersler her sorguda (joinedload dahil) artan id sırasıyla yüklenir; sıralama yalnızca burada tanımlıdır.
    dersler = relationship("PetitionCourse", back_populates="petition", cascade="all, delete-orphan",
                           order_by="PetitionCourse.id")
    belgeler = relationship("Document", back_populates="petition", cascade="all, delete-orphan")
    # Analizler belge sürümlerine NO ACTION ile bağlıdır; dilekçe silinirken önce analizler silinmelidir
    # (ORM bağımlılık sırası bunu sağlar, bu yüzden passive_deletes verilmez).
    parser_analizleri = relationship("ParserAnaliz", back_populates="petition", cascade="all, delete-orphan")
    matching_calistirmalari = relationship("MatchingCalistirma", back_populates="petition",
                                           cascade="all, delete-orphan", order_by="MatchingCalistirma.id")

    def __repr__(self):
        return f"<Petition id={self.id} ogrenci_id={self.ogrenci_id} durum={self.durum}>"


class PetitionCourse(Base):
    __tablename__ = "petition_courses"

    id = Column(Integer, primary_key=True, index=True)
    petition_id = Column(Integer, ForeignKey("petitions.id", ondelete="CASCADE"), nullable=False, index=True)

    kaynak_ders_kodu = Column(String(30), nullable=False)
    kaynak_ders_adi = Column(String(300), nullable=False)
    kaynak_akts = Column(Numeric(5, 2), nullable=True)
    kaynak_not = Column(String(10), nullable=True)

    hedef_ders_kodu = Column(String(30), nullable=False)
    hedef_ders_adi = Column(String(300), nullable=False)

    karar = Column(Enum(KararEnum), nullable=True, default=KararEnum.bekliyor)
    gerekce = Column(Text, nullable=True)

    petition = relationship("Petition", back_populates="dersler")

    def __repr__(self):
        return (
            f"<PetitionCourse id={self.id} "
            f"{self.kaynak_ders_kodu} → {self.hedef_ders_kodu} karar={self.karar}>"
        )


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    petition_id = Column(Integer, ForeignKey("petitions.id", ondelete="CASCADE"), nullable=False, index=True)
    tur = Column(Enum(DosyaTurEnum), nullable=False)
    dosya_adi = Column(String(255), nullable=False)
    dosya_yolu = Column(String(500), nullable=False)
    yuklenme_tarihi = Column(DateTime, default=datetime.utcnow, nullable=False)

    petition = relationship("Petition", back_populates="belgeler")
    # passive_deletes KULLANILMAZ: ORM sürümleri yükleyip siler; böylece birim-iş sıralaması
    # parser_analyses satırlarını document_versions satırlarından ÖNCE siler (FK: NO ACTION).
    surumler = relationship("DocumentVersion", back_populates="belge", cascade="all, delete-orphan",
                            order_by="DocumentVersion.surum_no")

    def __repr__(self):
        return f"<Document id={self.id} tur={self.tur} dosya={self.dosya_adi}>"


# ── Parser veritabanı genişletmesi (Model Taslağı v3) ────────────────────────────
#
# Yeni sabit değer listeleri yerel PostgreSQL enum'u DEĞİL, VARCHAR + CHECK kısıtıdır
# (native_enum=False): sonradan değer eklemek ayrı bir migration işlemi gerektirmez.
# Her kısıt hem SQLite (testler) hem PostgreSQL'de çalışır; yalnızca PostgreSQL'e özgü
# kısıtlar ve tetikleyiciler migration'dadır (alembic/versions/0002, 0003).

# JSON alanları: PostgreSQL'de JSONB. None, JSON "null" değil SQL NULL olarak yazılır.
JSON_TURU = JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql")


class AnalizDurumEnum(str, enum.Enum):
    bekliyor = "bekliyor"
    isleniyor = "isleniyor"
    tamamlandi = "tamamlandi"
    kismi = "kismi"
    basarisiz = "basarisiz"


# Matching'e girebilen ve onaylanabilen analiz durumları (taslak §3.5, §4.4)
BASARILI_ANALIZ_DURUMLARI = (AnalizDurumEnum.tamamlandi, AnalizDurumEnum.kismi)


class AyrismaDurumuEnum(str, enum.Enum):
    tamamlandi = "tamamlandi"
    kismi = "kismi"
    basarisiz = "basarisiz"


class DuzeltmeTuruEnum(str, enum.Enum):
    alan_duzeltme = "alan_duzeltme"
    ders_ekleme = "ders_ekleme"
    ders_degil = "ders_degil"
    ders_degil_geri_al = "ders_degil_geri_al"
    uyari_kapatma = "uyari_kapatma"
    uyari_acma = "uyari_acma"


class DersKaynagiEnum(str, enum.Enum):
    ham = "ham"
    eklenen = "eklenen"


DUZELTILEBILIR_ALANLAR = (
    "ders_kodu", "ders_adi", "yerel_kredi", "not", "donem",
    "ders_aciklamasi", "haftalik_konular", "ogrenme_ciktilari",
)


def _kisitli_enum(sinif, kisit_adi):
    """VARCHAR + CHECK (yerel PostgreSQL enum'u değil)."""
    return Enum(sinif, name=kisit_adi, native_enum=False, create_constraint=True, validate_strings=True)


class DocumentVersion(Base):
    """Bir belgenin her yüklemesi için bir satır (§3.1). `documents` "güncel belge" olarak kalır."""
    __tablename__ = "document_versions"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    surum_no = Column(Integer, nullable=False)
    dosya_adi = Column(String(255), nullable=False)
    dosya_yolu = Column(String(500), nullable=False)  # UPLOAD_DIR'e göreli
    sha256 = Column(String(64), nullable=True)  # yalnızca eski kayıtlarda boş (surum_no = 1)
    boyut_bayt = Column(BigInteger, nullable=True)
    yukleyen_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    yuklenme_tarihi = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("document_id", "surum_no", name="uq_document_versions_belge_surum"),
        CheckConstraint("surum_no >= 1", name="ck_document_versions_surum_no"),
        CheckConstraint("sha256 IS NULL OR length(sha256) = 64", name="ck_document_versions_sha256_uzunluk"),
        CheckConstraint("sha256 IS NOT NULL OR surum_no = 1", name="ck_document_versions_sha256_zorunlu"),
        CheckConstraint("boyut_bayt IS NULL OR boyut_bayt >= 0", name="ck_document_versions_boyut"),
    )

    belge = relationship("Document", back_populates="surumler")

    def __repr__(self):
        return f"<DocumentVersion id={self.id} belge={self.document_id} surum={self.surum_no}>"


class ParserAnaliz(Base):
    """Bir belge sürümü üzerindeki her Parser çalıştırması (§3.2). Yeniden çalıştırma yeni satırdır."""
    __tablename__ = "parser_analyses"

    id = Column(Integer, primary_key=True, index=True)
    petition_id = Column(Integer, ForeignKey("petitions.id", ondelete="CASCADE"), nullable=False, index=True)
    # Belge sürümü silinirse analiz geçmişi bozulacağı için CASCADE verilmez.
    document_version_id = Column(Integer, ForeignKey("document_versions.id"), nullable=False)
    baslatan_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    durum = Column(_kisitli_enum(AnalizDurumEnum, "ck_parser_analyses_durum"), nullable=False,
                   default=AnalizDurumEnum.bekliyor)
    hata_kodu = Column(String(60), nullable=True)  # yalnızca durum = basarisiz iken dolu
    duzeltme_surumu = Column(Integer, nullable=False, default=0)
    baslangic_tarihi = Column(DateTime, nullable=True)
    bitis_tarihi = Column(DateTime, nullable=True)
    olusturma_tarihi = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        CheckConstraint("hata_kodu IS NULL OR durum = 'basarisiz'", name="ck_parser_analyses_hata_kodu"),
        CheckConstraint("duzeltme_surumu >= 0", name="ck_parser_analyses_duzeltme_surumu"),
        CheckConstraint(
            "bitis_tarihi IS NULL OR baslangic_tarihi IS NULL OR bitis_tarihi >= baslangic_tarihi",
            name="ck_parser_analyses_tarih_sirasi",
        ),
        # §4.4 "en güncel başarılı analiz" sorgusunu karşılar
        Index("ix_parser_analyses_surum_durum_id", "document_version_id", "durum", "id"),
    )

    petition = relationship("Petition", back_populates="parser_analizleri")
    belge_surumu = relationship("DocumentVersion")
    ham_cikti = relationship("ParserHamCikti", back_populates="analiz", uselist=False,
                             cascade="all, delete-orphan", passive_deletes=True)
    duzeltmeler = relationship("ParserDuzeltme", back_populates="analiz", cascade="all, delete-orphan",
                               passive_deletes=True, order_by=lambda: (ParserDuzeltme.surum_no, ParserDuzeltme.id))
    onaylar = relationship("ParserOnay", back_populates="analiz", cascade="all, delete-orphan",
                           passive_deletes=True, order_by="ParserOnay.duzeltme_surumu")

    @property
    def onay_gecerli(self) -> bool:
        """Onay geçerliliği sütunda tutulmaz, hesaplanır (§4.3)."""
        session = object_session(self)
        if session is None or self.id is None:
            return False
        return bool(session.query(
            exists().where(ParserOnay.analysis_id == self.id,
                           ParserOnay.duzeltme_surumu == self.duzeltme_surumu)
        ).scalar())

    def __repr__(self):
        return f"<ParserAnaliz id={self.id} surum={self.document_version_id} durum={self.durum}>"


class ParserHamCikti(Base):
    """Parser `sozlesme_json()` çıktısı, olduğu gibi (§3.3). Değiştirilemez."""
    __tablename__ = "parser_raw_outputs"

    id = Column(Integer, primary_key=True, index=True)
    analysis_id = Column(Integer, ForeignKey("parser_analyses.id", ondelete="CASCADE"), nullable=False)
    belge_turu = Column(String(30), nullable=False)  # Parser adı: transkript | ders_bilgi_paketi
    parser_surumu = Column(String(40), nullable=False)
    sozlesme_surumu = Column(String(10), nullable=False)
    ayrisma_durumu = Column(_kisitli_enum(AyrismaDurumuEnum, "ck_parser_raw_outputs_ayrisma_durumu"), nullable=False)
    cikti = Column(JSON_TURU, nullable=False)
    cikti_sha256 = Column(String(64), nullable=False)
    cikti_hash_yontemi = Column(String(20), nullable=False, default="sha256-json-v1")
    ayristirma_tarihi = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("analysis_id", name="uq_parser_raw_outputs_analiz"),
        CheckConstraint("length(cikti_sha256) = 64", name="ck_parser_raw_outputs_sha256_uzunluk"),
    )

    analiz = relationship("ParserAnaliz", back_populates="ham_cikti")


class ParserDuzeltme(Base):
    """Öğretim elemanı düzeltmesi; yalnızca eklenir (§3.4)."""
    __tablename__ = "parser_corrections"

    id = Column(Integer, primary_key=True, index=True)
    analysis_id = Column(Integer, ForeignKey("parser_analyses.id", ondelete="CASCADE"), nullable=False, index=True)
    surum_no = Column(Integer, nullable=False)
    tur = Column(_kisitli_enum(DuzeltmeTuruEnum, "ck_parser_corrections_tur"), nullable=False)
    ders_kaynagi = Column(_kisitli_enum(DersKaynagiEnum, "ck_parser_corrections_ders_kaynagi"), nullable=True)
    ders_sirasi = Column(Integer, nullable=True)
    uyari_sirasi = Column(Integer, nullable=True)
    alan = Column(String(40), nullable=True)
    eski_deger = Column(JSON_TURU, nullable=True)
    yeni_deger = Column(JSON_TURU, nullable=True)
    gerekce = Column(Text, nullable=True)
    duzelten_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    duzeltme_tarihi = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        CheckConstraint("surum_no >= 1", name="ck_parser_corrections_surum_no"),
        CheckConstraint(
            "tur <> 'alan_duzeltme' OR (ders_kaynagi IS NOT NULL AND ders_sirasi IS NOT NULL AND alan IS NOT NULL)",
            name="ck_parser_corrections_alan_duzeltme",
        ),
        CheckConstraint(
            "tur <> 'ders_ekleme' OR (ders_kaynagi = 'eklenen' AND yeni_deger IS NOT NULL)",
            name="ck_parser_corrections_ders_ekleme",
        ),
        CheckConstraint(
            "tur NOT IN ('ders_degil', 'ders_degil_geri_al') OR (ders_kaynagi IS NOT NULL AND ders_sirasi IS NOT NULL)",
            name="ck_parser_corrections_ders_degil",
        ),
        CheckConstraint(
            "tur NOT IN ('uyari_kapatma', 'uyari_acma') OR uyari_sirasi IS NOT NULL",
            name="ck_parser_corrections_uyari",
        ),
    )

    analiz = relationship("ParserAnaliz", back_populates="duzeltmeler")


class ParserOnay(Base):
    """Belge (analiz) bazında onay; yalnızca eklenir (§3.5)."""
    __tablename__ = "parser_approvals"

    id = Column(Integer, primary_key=True, index=True)
    analysis_id = Column(Integer, ForeignKey("parser_analyses.id", ondelete="CASCADE"), nullable=False, index=True)
    duzeltme_surumu = Column(Integer, nullable=False)
    onaylayan_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    onay_tarihi = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("analysis_id", "duzeltme_surumu", name="uq_parser_approvals_analiz_surum"),
        CheckConstraint("duzeltme_surumu >= 0", name="ck_parser_approvals_duzeltme_surumu"),
    )

    analiz = relationship("ParserAnaliz", back_populates="onaylar")



# ── Matching veritabanı genişletmesi (Matching Model Taslağı v2.2) ────────────────

class MatchingDurumEnum(str, enum.Enum):
    bekliyor = "bekliyor"
    isleniyor = "isleniyor"
    tamamlandi = "tamamlandi"
    basarisiz = "basarisiz"


class MatchingRolEnum(str, enum.Enum):
    kaynak_transkript = "kaynak_transkript"
    kaynak_ders_paketi = "kaynak_ders_paketi"
    hedef_ders_paketi = "hedef_ders_paketi"


class MatchingSonucTuruEnum(str, enum.Enum):
    degerlendirildi = "degerlendirildi"
    manuel_inceleme = "manuel_inceleme"


class MatchingOneriEnum(str, enum.Enum):
    kabul = "kabul"
    ret = "ret"
    belirsiz = "belirsiz"


# Matching ajanının `GirdiHataKodu` listesi (ajanın sözleşmesi; burada yalnızca değer doğrulaması için kopyalanır).
MATCHING_GIRDI_HATA_KODLARI = ("onay_gecersiz", "sozlesme_surumu_desteklenmiyor", "hedef_paket_yok", "cift_yok")
# Servis katmanına ait kod (J kararı): ajanın hata kodu sözleşmesi genişletilmez.
MATCHING_SERVIS_HATA_KODLARI = ("beklenmeyen_hata",)
MATCHING_HATA_KODLARI = MATCHING_GIRDI_HATA_KODLARI + MATCHING_SERVIS_HATA_KODLARI

# Durum geçişleri (taslak §2.1.1): tamamlandi ve basarisiz terminaldir.
MATCHING_DURUM_GECISLERI = {
    MatchingDurumEnum.bekliyor: frozenset({MatchingDurumEnum.isleniyor}),
    MatchingDurumEnum.isleniyor: frozenset({MatchingDurumEnum.tamamlandi, MatchingDurumEnum.basarisiz}),
    MatchingDurumEnum.tamamlandi: frozenset(),
    MatchingDurumEnum.basarisiz: frozenset(),
}


class MatchingCalistirma(Base):
    """Dilekçe başına her Matching çalıştırması için bir satır (§2.1). Değişmezdir; geçerliliği hesaplanır."""
    __tablename__ = "matching_runs"

    id = Column(Integer, primary_key=True, index=True)
    petition_id = Column(Integer, ForeignKey("petitions.id", ondelete="CASCADE"), nullable=False)
    durum = Column(_kisitli_enum(MatchingDurumEnum, "ck_matching_runs_durum"), nullable=False,
                   default=MatchingDurumEnum.bekliyor)
    hata_kodu = Column(String(50), nullable=True)
    sozlesme_surumu = Column(String(20), nullable=False)  # Matching çıktı biçiminin sürümü ("1.0")
    matching_surumu = Column(String(50), nullable=False)
    ad_yontemi = Column(String(100), nullable=False)
    icerik_yontemi = Column(String(100), nullable=True)
    ayarlar = Column(JSON_TURU, nullable=False)
    girdi_ciftleri = Column(JSON_TURU, nullable=False)  # D2/D7: değişmez çift kopyası
    cikti = Column(JSON_TURU, nullable=True)
    cikti_sha256 = Column(String(64), nullable=True)
    baslatan_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    olusturma_tarihi = Column(DateTime, default=datetime.utcnow, nullable=False)
    baslangic_tarihi = Column(DateTime, nullable=True)
    bitis_tarihi = Column(DateTime, nullable=True)

    __table_args__ = (
        CheckConstraint("(cikti IS NULL) = (cikti_sha256 IS NULL)", name="ck_matching_runs_cikti_ozet_birlikte"),
        CheckConstraint("(durum = 'tamamlandi') = (cikti IS NOT NULL)", name="ck_matching_runs_tamamlandi_cikti"),
        CheckConstraint("(durum = 'basarisiz') = (hata_kodu IS NOT NULL)", name="ck_matching_runs_hata_kodu"),
        CheckConstraint("cikti_sha256 IS NULL OR length(cikti_sha256) = 64", name="ck_matching_runs_sha256_uzunluk"),
        CheckConstraint(
            "bitis_tarihi IS NULL OR baslangic_tarihi IS NULL OR bitis_tarihi >= baslangic_tarihi",
            name="ck_matching_runs_tarih_sirasi",
        ),
        Index("ix_matching_runs_petition_id_id", "petition_id", "id"),
    )

    petition = relationship("Petition", back_populates="matching_calistirmalari")
    # passive_deletes YOK: ORM bağlantıları yükleyip siler, böylece parser_analyses'ten önce silinirler.
    analizler = relationship("MatchingCalistirmaAnalizi", back_populates="calistirma",
                             cascade="all, delete-orphan", order_by="MatchingCalistirmaAnalizi.id")
    # Çift sonuçlarını veritabanı siler (CASCADE); ORM yüklemez.
    sonuclar = relationship("MatchingCiftSonucu", back_populates="calistirma", cascade="all, delete-orphan",
                            passive_deletes=True, order_by="MatchingCiftSonucu.id")

    def __repr__(self):
        return f"<MatchingCalistirma id={self.id} petition={self.petition_id} durum={self.durum}>"


class MatchingCalistirmaAnalizi(Base):
    """Çalıştırmanın kullandığı Parser analizi ve onaylanan düzeltme sürümü (§2.2). Değişmezdir."""
    __tablename__ = "matching_run_analyses"

    id = Column(Integer, primary_key=True, index=True)
    calistirma_id = Column(Integer, ForeignKey("matching_runs.id", ondelete="CASCADE"), nullable=False)
    # Analiz geçmişi tek başına silinemesin: CASCADE verilmez.
    # DEFERRABLE INITIALLY DEFERRED: dilekçe silinince aynı deyimde hem parser_analyses hem matching_runs
    # CASCADE ile gider; denetim işlem sonunda yapılır, analiz tek başına silinmeye çalışılırsa yine reddedilir.
    analiz_id = Column(Integer, ForeignKey("parser_analyses.id", deferrable=True, initially="DEFERRED"),
                       nullable=False)
    rol = Column(_kisitli_enum(MatchingRolEnum, "ck_matching_run_analyses_rol"), nullable=False)
    onaylanan_duzeltme_surumu = Column(Integer, nullable=False)

    __table_args__ = (
        UniqueConstraint("calistirma_id", "analiz_id", name="uq_matching_run_analyses_analiz"),
        UniqueConstraint("calistirma_id", "rol", name="uq_matching_run_analyses_rol"),
        CheckConstraint("onaylanan_duzeltme_surumu >= 0", name="ck_matching_run_analyses_surum"),
        # PostgreSQL yabancı anahtar sütununa kendiliğinden indeks açmaz; parser_analyses silinirken/kontrol
        # edilirken bu tablo taranmasın.
        Index("ix_matching_run_analyses_analiz_id", "analiz_id"),
    )

    calistirma = relationship("MatchingCalistirma", back_populates="analizler")
    analiz = relationship("ParserAnaliz")


class MatchingCiftSonucu(Base):
    """Dilekçedeki her çift için bir sonuç satırı (§2.3). Değişmezdir; öneri nihai karar değildir."""
    __tablename__ = "matching_pair_results"

    id = Column(Integer, primary_key=True, index=True)
    calistirma_id = Column(Integer, ForeignKey("matching_runs.id", ondelete="CASCADE"), nullable=False)
    petition_course_id = Column(Integer, ForeignKey("petition_courses.id", ondelete="CASCADE"), nullable=False,
                                index=True)
    sonuc_turu = Column(_kisitli_enum(MatchingSonucTuruEnum, "ck_matching_pair_results_sonuc_turu"), nullable=False)
    manuel_inceleme_nedeni = Column(String(50), nullable=True)

    kaynak_analiz_id = Column(Integer, nullable=True)
    kaynak_ders_sirasi = Column(Integer, nullable=True)
    hedef_analiz_id = Column(Integer, nullable=True)
    hedef_ders_sirasi = Column(Integer, nullable=True)

    kaynak_ders_kodu = Column(String(30), nullable=True)
    kaynak_ders_adi = Column(String(300), nullable=True)
    hedef_ders_kodu = Column(String(30), nullable=True)
    hedef_ders_adi = Column(String(300), nullable=True)

    oneri = Column(_kisitli_enum(MatchingOneriEnum, "ck_matching_pair_results_oneri"), nullable=True)
    uygulanan_kural = Column(String(50), nullable=True)
    gerekce = Column(Text, nullable=True)

    ad_benzerligi = Column(Float, nullable=True)
    icerik_benzerligi = Column(Float, nullable=True)
    icerik_aciklama = Column(Float, nullable=True)
    icerik_konular = Column(Float, nullable=True)
    icerik_ciktilar = Column(Float, nullable=True)
    icerik_karsilastirmasi_yapildi = Column(Boolean, nullable=False)

    kaynak_kredi = Column(Integer, nullable=True)
    hedef_kredi = Column(Integer, nullable=True)
    delta_k = Column(Integer, nullable=True)

    belirsizlik_nedenleri = Column(JSON_TURU, nullable=False)
    uyarilar = Column(JSON_TURU, nullable=False)

    __table_args__ = (
        UniqueConstraint("calistirma_id", "petition_course_id", name="uq_matching_pair_results_cift"),
        # Bir sonuç yalnızca kendi çalıştırmasının analizlerine bağlanabilir. NULL atıf kontrol edilmez.
        ForeignKeyConstraint(
            ["calistirma_id", "kaynak_analiz_id"],
            ["matching_run_analyses.calistirma_id", "matching_run_analyses.analiz_id"],
            ondelete="CASCADE", name="fk_matching_pair_results_kaynak_analiz"),
        ForeignKeyConstraint(
            ["calistirma_id", "hedef_analiz_id"],
            ["matching_run_analyses.calistirma_id", "matching_run_analyses.analiz_id"],
            ondelete="CASCADE", name="fk_matching_pair_results_hedef_analiz"),
        CheckConstraint(
            "(sonuc_turu = 'manuel_inceleme' AND manuel_inceleme_nedeni IS NOT NULL AND oneri IS NULL "
            "AND uygulanan_kural IS NULL AND gerekce IS NULL) OR "
            "(sonuc_turu = 'degerlendirildi' AND manuel_inceleme_nedeni IS NULL AND oneri IS NOT NULL "
            "AND uygulanan_kural IS NOT NULL AND gerekce IS NOT NULL)",
            name="ck_matching_pair_results_sonuc_alanlari"),
        CheckConstraint("(kaynak_analiz_id IS NULL) = (kaynak_ders_sirasi IS NULL)",
                        name="ck_matching_pair_results_kaynak_atif"),
        CheckConstraint("(hedef_analiz_id IS NULL) = (hedef_ders_sirasi IS NULL)",
                        name="ck_matching_pair_results_hedef_atif"),
        CheckConstraint("(kaynak_ders_sirasi IS NULL OR kaynak_ders_sirasi >= 0) AND "
                        "(hedef_ders_sirasi IS NULL OR hedef_ders_sirasi >= 0)",
                        name="ck_matching_pair_results_ders_sirasi"),
        CheckConstraint(
            "(ad_benzerligi IS NULL OR (ad_benzerligi >= 0 AND ad_benzerligi <= 1)) AND "
            "(icerik_benzerligi IS NULL OR (icerik_benzerligi >= 0 AND icerik_benzerligi <= 1)) AND "
            "(icerik_aciklama IS NULL OR (icerik_aciklama >= 0 AND icerik_aciklama <= 1)) AND "
            "(icerik_konular IS NULL OR (icerik_konular >= 0 AND icerik_konular <= 1)) AND "
            "(icerik_ciktilar IS NULL OR (icerik_ciktilar >= 0 AND icerik_ciktilar <= 1))",
            name="ck_matching_pair_results_skor_araligi"),
        # İçerik, iki yönlü: yapıldı <=> ana benzerlik dolu; yapılmadıysa tüm içerik skorları boş.
        CheckConstraint(
            "(icerik_karsilastirmasi_yapildi IS TRUE AND icerik_benzerligi IS NOT NULL) OR "
            "(icerik_karsilastirmasi_yapildi IS FALSE AND icerik_benzerligi IS NULL AND icerik_aciklama IS NULL "
            "AND icerik_konular IS NULL AND icerik_ciktilar IS NULL)",
            name="ck_matching_pair_results_icerik"),
        # Kredi, iki yönlü: kredilerden biri boşsa delta_k boş; ikisi doluysa delta_k = kaynak - hedef.
        CheckConstraint("(kaynak_kredi IS NULL OR hedef_kredi IS NULL) = (delta_k IS NULL)",
                        name="ck_matching_pair_results_delta_k_dolu"),
        CheckConstraint("delta_k IS NULL OR delta_k = kaynak_kredi - hedef_kredi",
                        name="ck_matching_pair_results_delta_k_yon"),
    )

    calistirma = relationship("MatchingCalistirma", back_populates="sonuclar")


# Değişmezlik ve petition_id tutarlılığı dinleyicileri (§4.5, §4.7). Sınıflar tanımlandıktan sonra
# kaydolmaları için dosyanın sonunda içe aktarılır.
from app.core import degismezlik  # noqa: E402,F401
