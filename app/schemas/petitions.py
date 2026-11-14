from datetime import datetime
from typing import List, Optional
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.models import GelisTuruEnum, DurumEnum
from app.schemas.auth import UserResponse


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
    """Dilekçe durum güncelleme istek gövdesi (Beklemede bir karar sonucu olamaz)."""
    durum: DurumEnum
    hoca_notu: Optional[str] = None

    @field_validator("durum")
    @classmethod
    def validate_durum(cls, v: DurumEnum) -> DurumEnum:
        if v == DurumEnum.beklemede:
            raise ValueError(
                "Beklemede durumu bir karar sonucu olarak verilemez. Yalnızca 'Onaylandı', 'Reddedildi' veya 'Eksik Bilgi' kararları seçilebilir."
            )
        return v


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
    dosya_yolu: Optional[str] = None
    olusturma_tarihi: datetime
    guncelleme_tarihi: datetime
    dersler: List[PetitionCourseResponse] = []
    ogrenci: Optional[UserResponse] = None

    model_config = ConfigDict(from_attributes=True)
