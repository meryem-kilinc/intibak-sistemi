from datetime import datetime
from typing import List, Optional
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator
from app.models import GelisTuruEnum, DurumEnum
from app.schemas.auth import UserResponse
from app.core.etiketler import EK_BILGI_ETIKETI, durum_coz, durum_etiketi


# ── Ders Eşleştirme Şemaları ──────────────────────────────────────────────────

class PetitionCourseBase(BaseModel):
    kaynak_ders_kodu: str
    kaynak_ders_adi: str
    kaynak_akts: Optional[Decimal] = None
    kaynak_not: Optional[str] = None
    hedef_ders_kodu: str
    hedef_ders_adi: str


class PetitionCourseCreate(PetitionCourseBase):
    pass


class PetitionCourseResponse(PetitionCourseBase):
    id: int
    petition_id: int

    model_config = ConfigDict(from_attributes=True)


# ── Dilekçe Şemaları ──────────────────────────────────────────────────────────

class PetitionCreate(BaseModel):
    """Yeni dilekçe oluşturma istek gövdesi (ogrenci_id kabul edilmez, JWT'den alınır)."""
    geldigi_universite: str
    geldigi_bolum: str
    gelis_turu: GelisTuruEnum
    aciklama: Optional[str] = None
    dersler: List[PetitionCourseCreate] = Field(..., min_length=1, description="İntibak talep edilen ders eşleştirme listesi")


class PetitionStatusUpdate(BaseModel):
    """Dilekçe durum güncelleme istek gövdesi (Beklemede bir karar sonucu olamaz).

    `durum` frontend etiketiyle ("Ek Bilgi İstendi") veya enum değeriyle ("İade Edildi") gönderilebilir.
    """
    durum: DurumEnum = Field(
        ...,
        description="Karar: 'Onaylandı', 'Reddedildi' veya 'Ek Bilgi İstendi' (backend'de iade_edildi).",
    )
    hoca_notu: Optional[str] = None

    @field_validator("durum", mode="before")
    @classmethod
    def validate_durum(cls, v):
        durum = durum_coz(v)
        if durum == DurumEnum.beklemede:
            raise ValueError(
                "Beklemede durumu bir karar sonucu olarak verilemez. "
                f"Yalnızca 'Onaylandı', 'Reddedildi' veya '{EK_BILGI_ETIKETI}' kararları seçilebilir."
            )
        return durum


class PetitionResponse(BaseModel):
    """Dilekçe ve ilişkili ders detaylarını içeren tam yanıt şeması."""
    id: int
    ogrenci_id: int
    geldigi_universite: str
    geldigi_bolum: str
    gelis_turu: GelisTuruEnum
    aciklama: Optional[str] = None
    durum: DurumEnum
    hoca_notu: Optional[str] = None
    olusturma_tarihi: datetime
    guncelleme_tarihi: datetime
    dersler: List[PetitionCourseResponse] = []
    ogrenci: Optional[UserResponse] = None

    model_config = ConfigDict(from_attributes=True)

    @field_serializer("durum")
    def _durum_etiketi(self, durum: DurumEnum) -> str:
        """Durum, frontend'in kullandığı etiketle döner (iade_edildi -> 'Ek Bilgi İstendi')."""
        return durum_etiketi(durum)
