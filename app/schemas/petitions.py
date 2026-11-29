import enum
from datetime import datetime
from typing import List, Optional
from decimal import Decimal
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    computed_field,
    field_serializer,
    field_validator,
    model_validator,
)
from app.models import GelisTuruEnum, DurumEnum, KararEnum
from app.schemas.auth import UserResponse
from app.core.etiketler import (
    durum_coz,
    durum_etiketi,
    karar_coz,
    karar_kodu,
)

# İntibak edilecek sınıf yalnızca 1, 2, 3 veya 4 olabilir
INTIBAK_SINIFLARI = (1, 2, 3, 4)

# hoca_notu: öğrenciye gösterilen genel açıklama (gizli/iç not değildir).
# gerekce : her ders için ayrı teknik değerlendirme açıklaması.
HOCA_NOTU_ACIKLAMASI = (
    "Öğretim elemanının dilekçe hakkında öğrenciye gösterilen genel açıklaması "
    "(ör. 'Başvurunuz değerlendirilmiş ve uygun bulunmuştur.'). Gizli veya iç değerlendirme notu değildir; "
    "öğrenci API yanıtlarında da döner. Ders bazındaki açıklamalar için derslerin 'gerekce' alanı kullanılır."
)
GEREKCE_ACIKLAMASI = "Ders bazında teknik değerlendirme açıklaması."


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
    """Ders eşleştirmesi; kaynak ders, KSÜ karşılığı (hedef ders), karar ve gerekçe ile döner.

    `karar` frontend koduyla döner: 'uygun', 'uygun_degil', 'ek_belge' veya null (karar bekliyor).
    """
    id: int
    petition_id: int
    karar: Optional[KararEnum] = None
    gerekce: Optional[str] = Field(None, description=GEREKCE_ACIKLAMASI)

    model_config = ConfigDict(from_attributes=True)

    @field_serializer("karar")
    def _karar_kodu(self, karar: Optional[KararEnum]) -> Optional[str]:
        return karar_kodu(karar)


# ── Dilekçe Şemaları ──────────────────────────────────────────────────────────

class PetitionCreate(BaseModel):
    """Yeni dilekçe oluşturma istek gövdesi (ogrenci_id kabul edilmez, JWT'den alınır)."""
    geldigi_universite: str
    geldigi_bolum: str
    gelis_turu: GelisTuruEnum
    aciklama: Optional[str] = None
    dersler: List[PetitionCourseCreate] = Field(..., min_length=1, description="İntibak talep edilen ders eşleştirme listesi")


class PetitionStatusUpdate(BaseModel):
    """Dilekçe durum güncelleme istek gövdesi.

    Yalnızca 'İnceleniyor' durumu kabul edilir. Nihai kararlar (Onaylandı, Reddedildi,
    Kısmen Onaylandı) ve ek bilgi istekleri PUT /petitions/{id}/degerlendirme ile verilir.
    """
    durum: DurumEnum = Field(
        ...,
        description="Yalnızca 'İnceleniyor'. Kararlar için PUT /petitions/{id}/degerlendirme kullanılır.",
    )
    hoca_notu: Optional[str] = Field(None, description=HOCA_NOTU_ACIKLAMASI)

    @field_validator("durum", mode="before")
    @classmethod
    def validate_durum(cls, v):
        durum = durum_coz(v)
        if durum != DurumEnum.inceleniyor:
            raise ValueError(
                "Bu endpoint yalnızca 'İnceleniyor' durumunu kabul eder. Nihai kararlar ve ek bilgi "
                "istekleri PUT /petitions/{id}/degerlendirme endpoint'i ile verilmelidir."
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
    hoca_notu: Optional[str] = Field(None, description=HOCA_NOTU_ACIKLAMASI)
    intibak_sinifi: Optional[int] = None
    degerlendirme_durumu: Optional[str] = None
    degerlendirme_tarihi: Optional[datetime] = None
    degerlendiren_id: Optional[int] = None
    arsivlendi: bool = False
    arsivlenme_tarihi: Optional[datetime] = None
    arsivleyen_id: Optional[int] = None
    olusturma_tarihi: datetime
    guncelleme_tarihi: datetime
    dersler: List[PetitionCourseResponse] = []
    ogrenci: Optional[UserResponse] = None

    model_config = ConfigDict(from_attributes=True)

    @field_validator("intibak_sinifi", mode="before")
    @classmethod
    def _intibak_sinifi_sayi(cls, v):
        """Veritabanında metin olarak saklanan sınıf ('1'..'4') sayı olarak döner; başka bir değer None olur."""
        if v is None or isinstance(v, int):
            return v
        metin = str(v).strip()
        return int(metin) if metin.isdigit() and int(metin) in INTIBAK_SINIFLARI else None

    @field_serializer("durum")
    def _durum_etiketi(self, durum: DurumEnum) -> str:
        """Durum, frontend'in kullandığı etiketle döner (iade_edildi -> 'Ek Bilgi İstendi')."""
        return durum_etiketi(durum)


# ── Değerlendirme Şemaları ────────────────────────────────────────────────────

class DegerlendirmeIslemEnum(str, enum.Enum):
    taslak = "taslak"
    ek_bilgi = "ek_bilgi"
    kesinlestir = "kesinlestir"


class DersKarariGirdi(BaseModel):
    """Tek bir dersin kararı. `karar` null ise ders 'karar bekliyor' olarak kaydedilir.

    Gerekçe zorunluluğu işleme bağlıdır ve router'da kontrol edilir: taslakta zorunlu değildir;
    ek bilgi isteğinde ve kesinleştirmede 'uygun_degil' ve 'ek_belge' kararlarında zorunludur.
    """
    ders_id: int
    karar: Optional[KararEnum] = Field(
        None, description="'uygun', 'uygun_degil', 'ek_belge' veya null (karar verilmedi)."
    )
    gerekce: Optional[str] = Field(None, max_length=2000, description=GEREKCE_ACIKLAMASI)

    @field_validator("karar", mode="before")
    @classmethod
    def _karar(cls, v):
        return karar_coz(v)

    @field_validator("gerekce", mode="before")
    @classmethod
    def _gerekce(cls, v):
        if isinstance(v, str):
            v = v.strip()
            return v or None
        return v


class DegerlendirmeIstek(BaseModel):
    """PUT /petitions/{id}/degerlendirme istek gövdesi.

    Değerlendiren öğretim elemanı istek gövdesinden alınmaz, JWT'deki kullanıcıdır.
    Gönderilmeyen dersler, intibak sınıfı ve hoca notu mevcut değerlerini korur.
    """
    islem: DegerlendirmeIslemEnum
    intibak_sinifi: Optional[StrictInt] = Field(
        None, ge=1, le=4, description="1, 2, 3 veya 4. Kesinleştirmede zorunludur."
    )
    hoca_notu: Optional[str] = Field(None, max_length=4000, description=HOCA_NOTU_ACIKLAMASI)
    dersler: List[DersKarariGirdi] = Field(default_factory=list)

    @field_validator("dersler")
    @classmethod
    def _tekrarlanan_ders(cls, dersler):
        idler = [d.ders_id for d in dersler]
        tekrarlar = sorted({i for i in idler if idler.count(i) > 1})
        if tekrarlar:
            raise ValueError(f"Aynı ders birden fazla kez gönderildi: {tekrarlar}.")
        return dersler

    @model_validator(mode="after")
    def _kesinlestirme_sinifi(self):
        if self.islem == DegerlendirmeIslemEnum.kesinlestir and self.intibak_sinifi is None:
            raise ValueError("Değerlendirmeyi kesinleştirmek için intibak sınıfı (1-4) seçilmelidir.")
        return self


class DegerlendirmeOzeti(BaseModel):
    toplam: int
    uygun: int
    uygun_degil: int
    ek_belge: int
    bekleyen: int


class DegerlendirmeResponse(PetitionResponse):
    """Değerlendirme sonrası dilekçe ve ders kararlarının özeti."""

    @computed_field
    @property
    def ozet(self) -> DegerlendirmeOzeti:
        kararlar = [karar_kodu(d.karar) for d in self.dersler]
        return DegerlendirmeOzeti(
            toplam=len(kararlar),
            uygun=kararlar.count("uygun"),
            uygun_degil=kararlar.count("uygun_degil"),
            ek_belge=kararlar.count("ek_belge"),
            bekleyen=kararlar.count(None),
        )
