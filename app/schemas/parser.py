"""
Parser API şemaları (`/api/v1/.../parser-runs`).

"Parser çalıştırması" (parser run) veritabanındaki bir `parser_analyses` kaydıdır: bir belge sürümü üzerinde
Parser'ın bir kez çalıştırılması. Ham çıktı, düzeltmeler ve onaylar bu kayda bağlıdır.

Belge türü yanıtlarda frontend anahtarıyla döner (`transkript`, `hedef_ders_icerikleri`, `ders_icerikleri`);
Parser'ın kendi belge türü (`transkript`, `ders_bilgi_paketi`) ayrıca `parser_belge_turu` alanındadır.
Sunucudaki dosya yolları hiçbir yanıtta yer almaz.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.models import DersKaynagiEnum, DuzeltmeTuruEnum


class _Istek(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ── İstekler ────────────────────────────────────────────────────────────────────

class ParserRunBaslatIstegi(_Istek):
    yeniden_calistir: List[str] = Field(
        default_factory=list,
        description=(
            "Güncel sürümünde zaten analizi olan hangi belge türleri yeniden analiz edilsin "
            "(ör. ['transkript']). Boşsa analizi olan belgeler atlanır, yalnızca analizi olmayanlar işlenir."
        ),
    )


class DuzeltmeIstegi(_Istek):
    tur: DuzeltmeTuruEnum
    ders_kaynagi: Optional[DersKaynagiEnum] = Field(default=None, description="'ham' veya 'eklenen'")
    ders_sirasi: Optional[int] = Field(default=None, ge=0, description="Ham veya eklenen derslerdeki 0'dan başlayan sıra")
    uyari_sirasi: Optional[int] = Field(default=None, ge=0, description="Ham çıktının uyarılar listesindeki sıra")
    alan: Optional[str] = Field(default=None, max_length=40)
    yeni_deger: Any = Field(default=None, description="alan_duzeltme: alanın yeni değeri; ders_ekleme: alan sözlüğü")
    gerekce: Optional[str] = Field(default=None, max_length=2000)


class DuzeltmeKaydetIstegi(_Istek):
    beklenen_duzeltme_surumu: int = Field(ge=0, description="İstemcinin gördüğü güncel düzeltme sürümü")
    duzeltmeler: List[DuzeltmeIstegi] = Field(min_length=1, max_length=500)


class OnayIstegi(_Istek):
    beklenen_duzeltme_surumu: int = Field(ge=0, description="Onaylanan (ekranda görülen) düzeltme sürümü")


# ── Yanıtlar ────────────────────────────────────────────────────────────────────

class KullaniciOzeti(BaseModel):
    id: int
    ad_soyad: str


class ParserRunResponse(BaseModel):
    analiz_id: int
    petition_id: int
    belge_id: int
    belge_turu: str
    parser_belge_turu: Optional[str] = None
    belge_surumu_id: int
    belge_surum_no: int
    belge_surumu_guncel: bool
    analiz_guncel: bool = Field(description="Belgenin güncel sürümündeki en son başarılı analiz bu mu")
    durum: str
    ayrisma_durumu: Optional[str] = None
    parser_surumu: Optional[str] = None
    sozlesme_surumu: Optional[str] = None
    hata_kodu: Optional[str] = None
    hata_aciklamasi: Optional[str] = None
    duzeltme_surumu: int
    baslatan: Optional[KullaniciOzeti] = None
    olusturma_tarihi: datetime
    baslangic_tarihi: Optional[datetime] = None
    bitis_tarihi: Optional[datetime] = None
    onay_var: bool
    onay_gecerli: bool


class ParserRunIslemi(BaseModel):
    belge_turu: str
    belge_id: int
    islem: str = Field(description="'calistirildi' veya 'mevcut' (güncel sürümün analizi zaten vardı)")
    analiz: ParserRunResponse


class ParserRunBaslatResponse(BaseModel):
    petition_id: int
    calistirilan_sayisi: int
    islemler: List[ParserRunIslemi]


class ParserSonucResponse(BaseModel):
    analiz_id: int
    belge_turu: str
    parser_belge_turu: str
    parser_surumu: str
    sozlesme_surumu: str
    ayrisma_durumu: str
    hata_kodu: Optional[str] = None
    cikti_sha256: str
    ayristirma_tarihi: datetime
    ders_alanlari: List[str] = Field(description="Bu belge türünde derslerde bulunan alanlar")
    cikti: Dict[str, Any] = Field(description="Parser ham çıktısı; olduğu gibi, değiştirilmeden")


class DuzeltmeResponse(BaseModel):
    duzeltme_id: int
    surum_no: int
    tur: str
    ders_kaynagi: Optional[str] = None
    ders_sirasi: Optional[int] = None
    uyari_sirasi: Optional[int] = None
    alan: Optional[str] = None
    eski_deger: Any = None
    yeni_deger: Any = None
    gerekce: Optional[str] = None
    duzelten: Optional[KullaniciOzeti] = None
    duzeltme_tarihi: datetime


class DuzeltmeListesiResponse(BaseModel):
    analiz_id: int
    duzeltme_surumu: int
    duzeltmeler: List[DuzeltmeResponse]
    guncel_gorunum: Optional[Dict[str, Any]] = Field(
        default=None, description="Ham çıktı + düzeltmeler (ham çıktısı olmayan analizde null)")


class DuzeltmeKaydetResponse(BaseModel):
    analiz_id: int
    onceki_duzeltme_surumu: int
    duzeltme_surumu: int
    duzeltmeler: List[DuzeltmeResponse]
    onay_gecerli: bool


class OnayKaydi(BaseModel):
    onay_id: int
    duzeltme_surumu: int
    onaylayan: Optional[KullaniciOzeti] = None
    onay_tarihi: datetime


class OnayDurumuResponse(BaseModel):
    analiz_id: int
    onay_var: bool
    onaylayan: Optional[KullaniciOzeti] = None
    onay_tarihi: Optional[datetime] = None
    onaylanan_duzeltme_surumu: Optional[int] = None
    guncel_duzeltme_surumu: int
    belge_surumu_guncel: bool
    analiz_guncel: bool
    onay_gecerli: bool
    gecersizlik_nedeni: Optional[str] = None
    onay_gecmisi: List[OnayKaydi]
