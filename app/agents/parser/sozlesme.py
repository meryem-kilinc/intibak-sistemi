"""
Parser Agent veri sözleşmesi (v1.1).

Parser'ın girdi ve çıktı modelleri. Alan adları Türkçe ve snake_case'tir. Bütün modeller bilinmeyen
alanları reddeder (extra="forbid"); böylece sözleşmede olmayan bir alan sessizce taşınmaz.

Temel kurallar:
    - Bulunamayan veya güvenilir biçimde çıkarılamayan alan null'dır; tahmin edilmez.
    - Bulunamayan liste alanı (haftalık konular, öğrenme çıktıları) boş liste değil null'dır;
      böylece "bölüm bulunamadı" ile "bölüm var" ayırt edilir.
    - Yerel kredi tam sayıdır. Ondalıklı kredi kabul edilmez (Parser null + uyarı üretir).
    - AKTS isteğe bağlıdır ve hiçbir hesaplamada kullanılmaz.
    - Öğrenci adı, öğrenci numarası, TC kimlik numarası, e-posta, telefon ve doğum tarihi sözleşmede
      yer almaz. Bütün metin alanları çıktı üretilmeden önce merkezi kişisel veri kontrolünden geçer;
      kişisel veri içeren alan null yapılır ve `kisisel_veri_ayiklandi` uyarısı eklenir (değer yazılmaz).
    - Güven skoru 0.00–1.00 arasıdır; nasıl hesaplandığı `ortak.guven_skoru` içinde belgelenmiştir.

`not` Python'da ayrılmış bir kelime olduğu için modelde `not_` adıyla tanımlanır ve JSON'da `not`
olarak görünür. Sözleşme JSON'u için `sozlesme_json()` kullanılmalıdır (alan takma adlarıyla döner).
"""

from enum import Enum
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, model_validator

SOZLESME_SURUMU = "1.1"
KANIT_METNI_AZAMI = 300


class BelgeTuru(str, Enum):
    transkript = "transkript"
    ders_bilgi_paketi = "ders_bilgi_paketi"


class AyrismaDurumu(str, Enum):
    tamamlandi = "tamamlandi"  # Ders bulundu, uyarı yok
    kismi = "kismi"            # Ders bulundu, ancak eksik veya şüpheli alanlar var (uyarılara bakınız)
    basarisiz = "basarisiz"    # Belge okunamadı veya hiç ders bulunamadı (hata_kodu dolu)


class HataKodu(str, Enum):
    dosya_bulunamadi = "dosya_bulunamadi"
    bos_dosya = "bos_dosya"                        # 0 baytlık dosya
    pdf_degil = "pdf_degil"                        # PDF imzası yok (ör. JPG/PNG)
    bozuk_pdf = "bozuk_pdf"
    sifreli_pdf = "sifreli_pdf"                    # Parola olmadan açılamıyor
    bos_pdf = "bos_pdf"                            # Sayfa yok veya sayfalarda metin/görüntü yok
    goruntu_tabanli_pdf = "goruntu_tabanli_pdf"    # Metin yok, görüntü var (taranmış belge; OCR yapılmaz)
    metin_cozulemedi = "metin_cozulemedi"          # Font kodlaması nedeniyle metin okunamıyor
    sayfa_siniri_asildi = "sayfa_siniri_asildi"
    ders_bulunamadi = "ders_bulunamadi"
    belge_turu_uyumsuz = "belge_turu_uyumsuz"      # Ör. transkript diye verilen belgede hiç not ve AGNO yok (ders kataloğu)
    beklenmeyen_hata = "beklenmeyen_hata"


class UyariKodu(str, Enum):
    # Belge geneli
    kurum_bulunamadi = "kurum_bulunamadi"
    bolum_bulunamadi = "bolum_bulunamadi"
    agno_bulunamadi = "agno_bulunamadi"
    agno_belirsiz = "agno_belirsiz"        # Birden fazla çelişkili genel AGNO adayı; değer seçilmedi
    agno_100luk = "agno_100luk"            # Yalnızca 100'lük ortalama bulundu; 4'lük alana yazılmadı
    donem_bulunamadi = "donem_bulunamadi"
    yalnizca_akts = "yalnizca_akts"
    kredi_sutunu_belirsiz = "kredi_sutunu_belirsiz"
    goruntu_tabanli_sayfa = "goruntu_tabanli_sayfa"
    kisisel_veri_ayiklandi = "kisisel_veri_ayiklandi"  # Belge veya ders düzeyinde; değer mesaja yazılmaz
    # Ders bazında
    ders_kodu_bulunamadi = "ders_kodu_bulunamadi"
    ders_adi_bulunamadi = "ders_adi_bulunamadi"
    yerel_kredi_bulunamadi = "yerel_kredi_bulunamadi"
    ondalikli_kredi = "ondalikli_kredi"
    not_bulunamadi = "not_bulunamadi"
    # Ders kaydı olma ihtimali yüksek bir satır ders olarak işlenemedi (GÖREV 5.7). Mesajda satırın ham metni
    # bulunmaz; yalnızca sayfa, satır sırası ve atlanma nedeni (ve biçimi doğrulanmış ders kodu) yer alır.
    ders_satiri_atlandi = "ders_satiri_atlandi"
    ders_aciklamasi_bulunamadi = "ders_aciklamasi_bulunamadi"
    aciklama_amactan_alindi = "aciklama_amactan_alindi"
    haftalik_konular_bulunamadi = "haftalik_konular_bulunamadi"
    ogrenme_ciktilari_bulunamadi = "ogrenme_ciktilari_bulunamadi"


class UyariSeviyesi(str, Enum):
    """Uyarının ağırlığı. v1.1'de JSON'a yazılmaz (sözleşme alanı değildir); v1.2'de `Uyari.seviye` olacak."""
    bilgi = "bilgi"   # Bilgi eksikliği; ders verisinin kullanılabilirliğini etkilemez
    eksik = "eksik"   # Değerlendirme için gerekli bir bilgi eksik veya belirsiz


# Şimdilik yalnızca AGNO ve atlanan ders satırı uyarıları için tanımlıdır; diğer kodların seviyesi v1.2'de belirlenecek.
UYARI_SEVIYELERI = {
    UyariKodu.agno_bulunamadi: UyariSeviyesi.eksik,
    UyariKodu.agno_belirsiz: UyariSeviyesi.eksik,
    UyariKodu.agno_100luk: UyariSeviyesi.eksik,
    UyariKodu.ders_satiri_atlandi: UyariSeviyesi.eksik,  # Belgedeki olası bir ders çıktıda yok
    UyariKodu.kredi_sutunu_belirsiz: UyariSeviyesi.eksik,  # Yerel kredi okunamadı; başlıksız satırlar atlanmış olabilir
}


def uyari_seviyesi(kod) -> Optional[UyariSeviyesi]:
    """Uyarı kodunun seviyesi; seviyesi henüz tanımlanmamış kodlar için None."""
    return UYARI_SEVIYELERI.get(UyariKodu(kod))


class _SozlesmeModeli(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    def sozlesme_json(self) -> dict:
        """Sözleşmedeki alan adlarıyla (ör. `not`) JSON uyumlu sözlük döner."""
        return self.model_dump(mode="json", by_alias=True)


class Kanit(_SozlesmeModeli):
    """Çıkarılan bilginin belgedeki kaynağı."""
    sayfa: int = Field(ge=1, description="1'den başlayan sayfa numarası")
    metin: str = Field(min_length=1, max_length=KANIT_METNI_AZAMI, description="Bilginin alındığı kaynak metin")


class Uyari(_SozlesmeModeli):
    kod: UyariKodu
    mesaj: str = Field(min_length=1)
    ders_kodu: Optional[str] = None
    alan: Optional[str] = None
    sayfa: Optional[int] = Field(default=None, ge=1)


class ParserGirdisi(_SozlesmeModeli):
    """Parser'a verilen iş: hangi dosya, hangi belge türü olarak işlenecek."""
    sozlesme_surumu: Literal["1.1"] = SOZLESME_SURUMU
    belge_turu: BelgeTuru
    dosya_yolu: str = Field(min_length=1, description="Okunacak PDF'in sunucudaki yolu (yanıtlarda gösterilmez)")
    belge_id: Optional[int] = None


class _DersOrtak(_SozlesmeModeli):
    ders_kodu: Optional[str] = Field(default=None, max_length=30)
    ders_adi: Optional[str] = Field(default=None, max_length=300)
    yerel_kredi: Optional[int] = Field(default=None, ge=0, le=30)
    akts: Optional[float] = Field(default=None, ge=0, le=60, description="İsteğe bağlı; hesaplamada kullanılmaz")
    guven_skoru: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def _kod_veya_ad(self):
        if not self.ders_kodu and not self.ders_adi:
            raise ValueError("Bir derste en az ders kodu veya ders adı bulunmalıdır.")
        return self


class TranskriptDersi(_DersOrtak):
    not_: Optional[str] = Field(default=None, alias="not", max_length=10, description="Belgedeki not, aynen")
    donem: Optional[str] = Field(default=None, max_length=60)
    kanit: Optional[Kanit] = Field(default=None, description="Kaynak satır kişisel veri içeriyorsa null")
    # Sözleşmeye dahil değildir (JSON'a yazılmaz): kaynak satırın sayfası. Kanıt kişisel veri nedeniyle
    # null olsa bile `kisisel_veri_ayiklandi` uyarısının sayfa bilgisi için kullanılır.
    _kaynak_sayfa: Optional[int] = PrivateAttr(default=None)


class AlanKanitlari(_SozlesmeModeli):
    """Ders bilgi paketinde her alanın ayrı kanıtı (bir alan birden fazla sayfaya yayılabilir)."""
    ders_kodu: Optional[List[Kanit]] = None
    ders_adi: Optional[List[Kanit]] = None
    yerel_kredi: Optional[List[Kanit]] = None
    akts: Optional[List[Kanit]] = None
    ders_aciklamasi: Optional[List[Kanit]] = None
    haftalik_konular: Optional[List[Kanit]] = None
    ogrenme_ciktilari: Optional[List[Kanit]] = None


class DersPaketiDersi(_DersOrtak):
    ders_aciklamasi: Optional[str] = None
    haftalik_konular: Optional[List[str]] = Field(default=None, min_length=1)
    ogrenme_ciktilari: Optional[List[str]] = Field(default=None, min_length=1)
    alan_kanitlari: AlanKanitlari


class _CiktiOrtak(_SozlesmeModeli):
    sozlesme_surumu: Literal["1.1"] = SOZLESME_SURUMU
    parser_surumu: str = Field(min_length=1)
    ayrisma_durumu: AyrismaDurumu
    hata_kodu: Optional[HataKodu] = None
    uyarilar: List[Uyari] = Field(default_factory=list)
    kurum: Optional[str] = None
    bolum: Optional[str] = None
    kurum_kaniti: Optional[Kanit] = None
    bolum_kaniti: Optional[Kanit] = None

    @model_validator(mode="after")
    def _durum_tutarliligi(self):
        basarisiz = self.ayrisma_durumu == AyrismaDurumu.basarisiz
        if basarisiz != (self.hata_kodu is not None):
            raise ValueError("Hata kodu yalnızca ve her zaman 'basarisiz' durumunda bulunmalıdır.")
        if basarisiz and self.dersler:
            raise ValueError("Başarısız ayrışmada ders bulunamaz.")
        if not basarisiz and not self.dersler:
            raise ValueError("Başarılı veya kısmi ayrışmada en az bir ders bulunmalıdır.")
        if self.ayrisma_durumu == AyrismaDurumu.tamamlandi and self.uyarilar:
            raise ValueError("Uyarı içeren ayrışma 'tamamlandi' olamaz; 'kismi' olmalıdır.")
        return self


class TranskriptCiktisi(_CiktiOrtak):
    belge_turu: Literal["transkript"] = BelgeTuru.transkript.value
    mevcut_agno: Optional[float] = Field(default=None, ge=0, le=4)
    agno_kaniti: Optional[Kanit] = None
    dersler: List[TranskriptDersi] = Field(default_factory=list)


class DersPaketiCiktisi(_CiktiOrtak):
    belge_turu: Literal["ders_bilgi_paketi"] = BelgeTuru.ders_bilgi_paketi.value
    dersler: List[DersPaketiDersi] = Field(default_factory=list)
