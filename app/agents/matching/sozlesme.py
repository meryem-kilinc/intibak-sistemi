"""
Matching Agent veri sözleşmesi (çıktı şeması v1.1; girdi v1.0).

Matching'in girdi ve çıktı modelleri (docs/matching-sozlesmesi.md §2, §4.2, §5). Alan adları Türkçe ve
snake_case'tir. Bütün modeller bilinmeyen alanları reddeder (extra="forbid"); böylece sözleşmede olmayan
bir alan (ör. `akts`, Parser `guven_skoru`) sessizce taşınmaz (M5).

Temel kurallar:
    - Ders bilgileri yalnızca onaylı Parser verisinden gelir; null alan null kalır, tahmin edilmez.
    - Yerel kredi 0–30 arası tam sayıdır; ondalıklı değer reddedilir.
    - Üç değer ayrı alanlardadır: `ad_benzerligi` (eşikler buna uygulanır), `icerik_benzerligi`
      (bilgi amaçlı) ve `oneri` (nihai karar değildir).

`not` Python'da ayrılmış bir kelime olduğu için `KaynakDers` içinde `not_` adıyla tanımlanır ve JSON'da
`not` olarak görünür. Sözleşme JSON'u için `sozlesme_json()` kullanılmalıdır.
"""

from enum import Enum
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.agents.parser.sozlesme import AyrismaDurumu, Kanit, UyariKodu

MATCHING_SOZLESME_SURUMU = "1.1"  # U32: 1.1 ile `icerik_modeli_yok` uyarısı eklendi
MATCHING_SURUMU = "matching-0.3.0"
GIRDI_SURUMU = "1.0"
# Matching'in kabul ettiği Parser sözleşme sürümü (G3)
DESTEKLENEN_PARSER_SOZLESME_SURUMU = "1.1"

# M17 varsayılan genel ad listesi; test setiyle genişletilir (A4)
VARSAYILAN_GENEL_AD_IFADELERI = (
    "seçmeli", "seçmeli ders", "mesleki seçmeli", "teknik seçmeli", "alan dışı seçmeli", "proje", "staj",
)


# ── Enum'lar ───────────────────────────────────────────────────────────────────

class BelgeRolu(str, Enum):
    """Parser analizinin girdideki rolü. Aynı ders paketi modeli iki farklı belgeyi temsil edebilir."""
    kaynak_transkript = "kaynak_transkript"
    kaynak_ders_paketi = "kaynak_ders_paketi"
    hedef_ders_paketi = "hedef_ders_paketi"


class AlanKaynagi(str, Enum):
    """Alan değerinin nereden geldiği."""
    parser = "parser"
    ogretim_elemani = "ogretim_elemani"


class Oneri(str, Enum):
    kabul = "kabul"
    ret = "ret"
    belirsiz = "belirsiz"


class SonucTuru(str, Enum):
    degerlendirildi = "degerlendirildi"
    manuel_inceleme = "manuel_inceleme"


class KuralKodu(str, Enum):
    dk_sifir_veya_arti = "dk_sifir_veya_arti"
    dk_eksi_bir = "dk_eksi_bir"
    dk_eksi_iki_ve_alti = "dk_eksi_iki_ve_alti"
    kredi_hesaplanamadi = "kredi_hesaplanamadi"


class BelirsizlikKodu(str, Enum):
    """Tanım sırası çıktıdaki `belirsizlik_nedenleri` sırasını belirler (determinizm)."""
    kaynak_kredi_yok = "kaynak_kredi_yok"
    genel_ders_adi = "genel_ders_adi"
    ders_numarasi_farkli = "ders_numarasi_farkli"  # M20
    esik_alti_karar_bekliyor = "esik_alti_karar_bekliyor"
    esige_yakin = "esige_yakin"
    ad_icerik_celiskisi = "ad_icerik_celiskisi"


class MatchingUyariKodu(str, Enum):
    """Tanım sırası çıktıdaki `uyarilar` sırasını belirler."""
    kaynak_icerik_yok = "kaynak_icerik_yok"
    hedef_icerik_eksik = "hedef_icerik_eksik"
    icerik_uyumsuzlugu = "icerik_uyumsuzlugu"
    icerik_modeli_yok = "icerik_modeli_yok"  # v0.3 (U27): model bu çalıştırmada kullanılamadı


class ManuelIncelemeNedeni(str, Enum):
    """Çift düzeyi kontroller (sözleşme §2.1 C1–C5)."""
    dilekce_kodu_yok = "dilekce_kodu_yok"                  # C1
    dilekce_kodu_gecersiz = "dilekce_kodu_gecersiz"        # C1
    kaynak_transkriptte_yok = "kaynak_transkriptte_yok"    # C2
    kaynak_kodu_birden_fazla = "kaynak_kodu_birden_fazla"  # C2
    hedef_pakette_yok = "hedef_pakette_yok"                # C3
    hedef_kodu_birden_fazla = "hedef_kodu_birden_fazla"    # C3
    ders_adi_yok = "ders_adi_yok"                          # C4
    cift_tekrari = "cift_tekrari"                          # C5


class GirdiHataKodu(str, Enum):
    """Girdi düzeyi kontroller (sözleşme §2.1 G1–G5)."""
    onay_gecersiz = "onay_gecersiz"                                    # G1, G2
    sozlesme_surumu_desteklenmiyor = "sozlesme_surumu_desteklenmiyor"  # G3
    hedef_paket_yok = "hedef_paket_yok"                                # G4
    cift_yok = "cift_yok"                                              # G5


# Ders modellerinde `alan_kaynaklari` ve `kanitlar` sözlüklerinin alabileceği anahtarlar
KAYNAK_DERS_ALANLARI = (
    "ders_kodu", "ders_adi", "yerel_kredi", "not", "donem",
    "ders_aciklamasi", "haftalik_konular", "ogrenme_ciktilari",
)
HEDEF_DERS_ALANLARI = (
    "ders_kodu", "ders_adi", "yerel_kredi", "ders_aciklamasi", "haftalik_konular", "ogrenme_ciktilari",
)


# ── Modeller ───────────────────────────────────────────────────────────────────

class _MatchingModeli(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    def sozlesme_json(self) -> dict:
        """Sözleşmedeki alan adlarıyla (ör. `not`) JSON uyumlu sözlük döner."""
        return self.model_dump(mode="json", by_alias=True)


def _anahtarlari_denetle(sozluk: dict, izinli: tuple, alan_adi: str) -> None:
    bilinmeyen = sorted(set(sozluk) - set(izinli))
    if bilinmeyen:
        raise ValueError(f"{alan_adi} içinde bilinmeyen alan: {', '.join(bilinmeyen)}")


class DersRef(_MatchingModeli):
    """Bir dersin Parser analizindeki konumu. `ders_sirasi`, `dersler` listesinin 0 tabanlı sırasıdır."""
    analiz_id: int
    ders_sirasi: int = Field(ge=0)


class DilekceCifti(_MatchingModeli):
    """`petition_courses` satırından yalnızca eşleme bilgisi (M14). Öğrencinin yazdığı ad, AKTS, not taşınmaz."""
    petition_course_id: int
    kaynak_ders_kodu: Optional[str] = None
    hedef_ders_kodu: Optional[str] = None


class GirdiBelgesi(_MatchingModeli):
    """Girdiye katılan bir Parser analizi ve onay bilgisi (API katmanı doldurur)."""
    analiz_id: int
    belge_id: int
    rol: BelgeRolu
    parser_surumu: str = Field(min_length=1)
    # Sabit değer yerine metin: desteklenmeyen sürüm model hatası değil G3 hatası olarak raporlanır.
    sozlesme_surumu: str = Field(min_length=1)
    onay_var: bool
    onaylanan_duzeltme_surumu: Optional[int] = Field(default=None, ge=0)
    guncel_duzeltme_surumu: int = Field(ge=0)
    kapatilmamis_engelleyici_uyarilar: List[str] = Field(default_factory=list)
    ayrisma_durumu: AyrismaDurumu


class KaynakDers(_MatchingModeli):
    """Onaylı transkript dersi (+ varsa aynı kodlu kaynak paket dersi). `akts` ve `guven_skoru` yoktur (M5)."""
    ders_kodu: Optional[str] = Field(default=None, max_length=30)
    ders_adi: Optional[str] = Field(default=None, max_length=300)
    yerel_kredi: Optional[int] = Field(default=None, ge=0, le=30, strict=True)
    not_: Optional[str] = Field(default=None, alias="not", max_length=10)
    donem: Optional[str] = Field(default=None, max_length=60)
    ders_aciklamasi: Optional[str] = None
    haftalik_konular: Optional[List[str]] = Field(default=None, min_length=1)
    ogrenme_ciktilari: Optional[List[str]] = Field(default=None, min_length=1)
    alan_kaynaklari: Dict[str, AlanKaynagi] = Field(default_factory=dict)
    kanitlar: Dict[str, List[Kanit]] = Field(default_factory=dict)
    acik_uyarilar: List[UyariKodu] = Field(default_factory=list)
    transkript_ders_ref: DersRef
    ders_paketi_ref: Optional[DersRef] = None

    @model_validator(mode="after")
    def _sozluk_anahtarlari(self):
        _anahtarlari_denetle(self.alan_kaynaklari, KAYNAK_DERS_ALANLARI, "alan_kaynaklari")
        _anahtarlari_denetle(self.kanitlar, KAYNAK_DERS_ALANLARI, "kanitlar")
        return self


class HedefDers(_MatchingModeli):
    """Onaylı hedef (KSÜ) paket dersi (M13). `akts` ve `guven_skoru` yoktur (M5)."""
    ders_kodu: Optional[str] = Field(default=None, max_length=30)
    ders_adi: Optional[str] = Field(default=None, max_length=300)
    yerel_kredi: Optional[int] = Field(default=None, ge=0, le=30, strict=True)
    ders_aciklamasi: Optional[str] = None
    haftalik_konular: Optional[List[str]] = Field(default=None, min_length=1)
    ogrenme_ciktilari: Optional[List[str]] = Field(default=None, min_length=1)
    alan_kaynaklari: Dict[str, AlanKaynagi] = Field(default_factory=dict)
    hedef_ders_ref: DersRef

    @model_validator(mode="after")
    def _sozluk_anahtarlari(self):
        _anahtarlari_denetle(self.alan_kaynaklari, HEDEF_DERS_ALANLARI, "alan_kaynaklari")
        return self


class MatchingGirdisi(_MatchingModeli):
    girdi_surumu: Literal["1.0"] = GIRDI_SURUMU
    petition_id: int
    kaynak_kurum: Optional[str] = None
    kaynak_bolum: Optional[str] = None
    mevcut_agno: Optional[float] = Field(default=None, ge=0, le=4)  # Matching kullanmaz; Policy için taşınır
    ciftler: List[DilekceCifti] = Field(min_length=1)
    kaynak_dersler: List[KaynakDers] = Field(default_factory=list)
    hedef_dersler: List[HedefDers] = Field(min_length=1)
    belgeler: List[GirdiBelgesi] = Field(default_factory=list)


class MatchingAyarlari(_MatchingModeli):
    """Ayarlanabilir belirsizlik koşulları. Toleranslar null iken ilgili koşul çalışmaz (§4.2)."""
    genel_ad_ifadeleri: List[str] = Field(default_factory=lambda: list(VARSAYILAN_GENEL_AD_IFADELERI))
    esik_yakinlik_toleransi: Optional[float] = Field(default=None, ge=0, le=1)
    icerik_celiski_esigi: Optional[float] = Field(default=None, ge=0, le=1)


class IcerikBilesenleri(_MatchingModeli):
    aciklama: Optional[float] = Field(default=None, ge=0, le=1)
    konular: Optional[float] = Field(default=None, ge=0, le=1)
    ciktilar: Optional[float] = Field(default=None, ge=0, le=1)


class CiftSonucu(_MatchingModeli):
    petition_course_id: int
    sonuc_turu: SonucTuru
    manuel_inceleme_nedeni: Optional[ManuelIncelemeNedeni] = None

    kaynak_ders_ref: Optional[DersRef] = None
    hedef_ders_ref: Optional[DersRef] = None
    kaynak_ders_kodu: Optional[str] = Field(default=None, max_length=30)
    kaynak_ders_adi: Optional[str] = Field(default=None, max_length=300)
    hedef_ders_kodu: Optional[str] = Field(default=None, max_length=30)
    hedef_ders_adi: Optional[str] = Field(default=None, max_length=300)

    # 1) Ders adı skoru (metin); eşikler buna uygulanır
    ad_benzerligi: Optional[float] = Field(default=None, ge=0, le=1)

    # 2) İçerik skoru, bilgi amaçlı
    icerik_benzerligi: Optional[float] = Field(default=None, ge=0, le=1)
    icerik_bilesenleri: IcerikBilesenleri = Field(default_factory=IcerikBilesenleri)
    icerik_karsilastirmasi_yapildi: bool = False

    # Kredi
    kaynak_kredi: Optional[int] = Field(default=None, ge=0, le=30, strict=True)
    hedef_kredi: Optional[int] = Field(default=None, ge=0, le=30, strict=True)
    delta_k: Optional[int] = Field(default=None, strict=True)

    # 3) Eşleşme önerisi; nihai karar değildir
    oneri: Optional[Oneri] = None
    uygulanan_kural: Optional[KuralKodu] = None
    belirsizlik_nedenleri: List[BelirsizlikKodu] = Field(default_factory=list)
    gerekce: Optional[str] = None
    uyarilar: List[MatchingUyariKodu] = Field(default_factory=list)

    @model_validator(mode="after")
    def _tutarlilik(self):
        if self.sonuc_turu == SonucTuru.manuel_inceleme:
            if self.manuel_inceleme_nedeni is None:
                raise ValueError("Manuel incelemeye giden çiftte neden bulunmalıdır.")
            if self.oneri is not None or self.uygulanan_kural is not None:
                raise ValueError("Manuel incelemeye giden çiftte öneri ve kural bulunamaz.")
        else:
            if self.manuel_inceleme_nedeni is not None:
                raise ValueError("Değerlendirilen çiftte manuel inceleme nedeni bulunamaz.")
            if self.oneri is None or self.uygulanan_kural is None or not self.gerekce:
                raise ValueError("Değerlendirilen çiftte öneri, uygulanan kural ve gerekçe zorunludur.")
        if self.icerik_karsilastirmasi_yapildi != (self.icerik_benzerligi is not None):
            raise ValueError("icerik_karsilastirmasi_yapildi, icerik_benzerligi ile tutarlı olmalıdır.")
        return self


class MatchingCiktisi(_MatchingModeli):
    sozlesme_surumu: Literal["1.1"] = MATCHING_SOZLESME_SURUMU
    matching_surumu: str = Field(min_length=1)
    ad_yontemi: str = Field(min_length=1)
    icerik_yontemi: Optional[str] = None  # İçerik hiç hesaplanmadıysa null
    ayarlar: MatchingAyarlari
    petition_id: int
    belgeler: List[GirdiBelgesi]
    sonuclar: List[CiftSonucu]
