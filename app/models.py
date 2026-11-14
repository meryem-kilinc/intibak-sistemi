import enum
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Text, Enum, ForeignKey,
    DateTime, UniqueConstraint, Numeric
)
from sqlalchemy.orm import relationship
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
    onaylandi = "Onaylandı"
    reddedildi = "Reddedildi"
    eksik_bilgi = "Eksik Bilgi"


# ── Tablolar ────────────────────────────────────────────────────────────────────

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    ad_soyad = Column(String(120), nullable=False)
    email = Column(String(200), nullable=False)
    sifre_hash = Column(String(255), nullable=False)
    rol = Column(Enum(RolEnum), nullable=False)
    # Yalnızca öğrenciler için
    ogrenci_no = Column(String(20), nullable=True)

    __table_args__ = (UniqueConstraint("email", name="uq_users_email"),)

    petitions = relationship("Petition", back_populates="ogrenci", cascade="all, delete-orphan")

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
    durum = Column(Enum(DurumEnum), nullable=False, default=DurumEnum.beklemede)
    hoca_notu = Column(Text, nullable=True)
    # Transkript dosya yolu (ileride eklenecek)
    dosya_yolu = Column(String(500), nullable=True)
    olusturma_tarihi = Column(DateTime, default=datetime.utcnow, nullable=False)
    guncelleme_tarihi = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    ogrenci = relationship("User", back_populates="petitions")
    dersler = relationship("PetitionCourse", back_populates="petition", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Petition id={self.id} ogrenci_id={self.ogrenci_id} durum={self.durum}>"


class PetitionCourse(Base):
    __tablename__ = "petition_courses"

    id = Column(Integer, primary_key=True, index=True)
    petition_id = Column(Integer, ForeignKey("petitions.id", ondelete="CASCADE"), nullable=False, index=True)

    # Kaynak ders (gelinen üniversitedeki)
    kaynak_ders_kodu = Column(String(30), nullable=False)
    kaynak_ders_adi = Column(String(200), nullable=False)
    kaynak_akts = Column(Numeric(5, 2), nullable=True)
    kaynak_not = Column(String(10), nullable=True)   # AA, BA, BB … veya sayısal

    # Hedef ders (KSÜ'deki)
    hedef_ders_kodu = Column(String(30), nullable=False)
    hedef_ders_adi = Column(String(200), nullable=False)

    petition = relationship("Petition", back_populates="dersler")

    def __repr__(self):
        return (
            f"<PetitionCourse id={self.id} "
            f"{self.kaynak_ders_kodu} → {self.hedef_ders_kodu}>"
        )
