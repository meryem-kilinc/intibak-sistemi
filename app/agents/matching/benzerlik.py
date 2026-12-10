"""
Benzerlik yöntemleri (sözleşme §3; talimat §6.3).

İki ayrı arayüz vardır; yöntemler bunların arkasında değiştirilebilir:
    - AdBenzerligiYontemi    : ders adlarının metin benzerliği (0–1). Eşikler yalnızca bu skora uygulanır (M7).
    - IcerikBenzerligiYontemi: açıklama, haftalık konular ve öğrenme çıktılarının benzerliği (0–1).
      Bilgi amaçlıdır; hiçbir kabul/ret eşiğine girmez (M7, M8).

Ad için varsayılan yöntem `KelimeJaccardYontemi`dir (M21, `kelime-jaccard-0.1`); v0.1'in harf düzeyindeki
`MetinDifflibYontemi` karşılaştırma için korunur.

İçerik için gerçek yöntem `KodlayiciIcerikYontemi`dir (M23, U23–U26): modeli Matching yüklemez; API'nin verdiği
`Kodlayici` nesnesinin `kodla` metodu çağrılır. Vektör işlemleri saf Python'dur (`math`); `torch`,
`sentence_transformers`, `transformers` ve `numpy` içe aktarılmaz. `SabitIcerikYontemi` (testler) ve `IcerikYok`
korunur. Bütün içerik yöntemleri metni aynı kuralla hazırlar (`_icerik_metni_hazirla`, U24).

Ad normalleştirmesi yalnızca karşılaştırma içindir: yeni bir metin üretir, Parser değerini değiştirmez.
"""

import difflib
import math
import re
import unicodedata
from typing import Dict, Iterable, List, Optional, Protocol, Sequence, Tuple, Union, runtime_checkable

IcerikDegeri = Union[str, List[str]]

# Sonda ayrı bir sözcük olarak geçen roma rakamları (ı→i katlamasından sonra)
_ROMA_RAKAMLARI = {"i": "1", "ii": "2", "iii": "3", "iv": "4"}
_NOKTALAMA = re.compile(r"[\W_]+")


@runtime_checkable
class AdBenzerligiYontemi(Protocol):
    ad: str

    def hesapla(self, kaynak_adi: str, hedef_adi: str) -> float:
        """İki ders adının 0–1 arası benzerliği."""
        ...


@runtime_checkable
class IcerikBenzerligiYontemi(Protocol):
    ad: str

    def hesapla(self, bilesen: str, kaynak: IcerikDegeri, hedef: IcerikDegeri) -> Optional[float]:
        """Bir içerik bileşeninin (`aciklama`, `konular`, `ciktilar`) 0–1 arası benzerliği; hesaplanamazsa None.

        Yalnızca iki tarafta da veri varken çağrılır.
        """
        ...


def _ad_normallestir(metin: Optional[str]) -> str:
    """Ders adını karşılaştırma için normalleştirir (talimat §6.3, karar 4b).

    - Unicode NFC, baştaki/sondaki ve fazla boşluklar temizlenir.
    - Türkçe küçük harf: önce İ→i, I→ı, sonra lower(). Ardından ı ve i aynı harf sayılır (ı→i), böylece
      İngilizce adlarda büyük/küçük harf farkı ("INTRODUCTION" / "Introduction") skoru düşürmez.
    - Noktalama ve tire boşluğa çevrilir.
    - Sonda ayrı sözcük olarak geçen I–IV roma rakamı sayıya çevrilir ("Programlama I" = "Programlama 1").
    """
    sonuc = unicodedata.normalize("NFC", metin or "")
    sonuc = sonuc.replace("İ", "i").replace("I", "ı").lower()
    sonuc = sonuc.replace("ı", "i")
    kelimeler = _NOKTALAMA.sub(" ", sonuc).split()
    if kelimeler and kelimeler[-1] in _ROMA_RAKAMLARI:
        kelimeler[-1] = _ROMA_RAKAMLARI[kelimeler[-1]]
    return " ".join(kelimeler)


def _ad_parcalari(metin: Optional[str]) -> Tuple[List[str], Optional[int]]:
    """Normalleştirilmiş adı (sondaki sayı hariç kelimeler, sondaki sayı) olarak ayırır.

    Sondaki sayıyı bulan tek yerdir; kelime benzerliği (M21), numaralı ders kontrolü (M20) ve genel ad
    kontrolü (M17) bunu kullanır. Sayı tam sayı olarak döner ("01" ve "1" aynıdır). Roma rakamları
    `_ad_normallestir` içinde yalnızca I–IV için sayıya çevrilir.
    """
    kelimeler = _ad_normallestir(metin).split()
    if kelimeler and kelimeler[-1].isdigit():
        numara = int("".join(str(unicodedata.digit(karakter)) for karakter in kelimeler[-1]))
        return kelimeler[:-1], numara
    return kelimeler, None


# M21 dolgu kelimeleri; adlarla aynı normalleştirmeden geçirilerek karşılaştırılır
DOLGU_KELIMELERI = ("ve", "ile", "için", "seç", "seçmeli")
_DOLGU_NORMAL = frozenset(_ad_normallestir(kelime) for kelime in DOLGU_KELIMELERI)


class KelimeJaccardYontemi:
    """Varsayılan ad benzerliği (M21): kelime kümeleri üzerinden Jaccard, |A ∩ B| / |A ∪ B|.

    Ad normalleştirilir, sondaki sayı ayrılır (benzerliğe girmez; M20 için kullanılır), dolgu kelimeleri
    atılır. Kökleştirme yoktur: "programlama" ile "programlamaya" farklı kelimedir. İki küme de boşsa 0.0.
    """
    ad = "kelime-jaccard-0.1"

    def hesapla(self, kaynak_adi: str, hedef_adi: str) -> float:
        a = set(_ad_parcalari(kaynak_adi)[0]) - _DOLGU_NORMAL
        b = set(_ad_parcalari(hedef_adi)[0]) - _DOLGU_NORMAL
        if not a and not b:
            return 0.0
        return len(a & b) / len(a | b)


class MetinDifflibYontemi:
    """v0.1 ad benzerliği (karşılaştırma için korunur): normalleştirilmiş adlar eşitse 1.0, değilse
    SequenceMatcher oranı.

    Alt küme mantığı (token_set_ratio vb.) kullanılmaz: "Programlama" ile "Nesne Yönelimli Programlama"
    1,00 almaz (T27).
    """
    ad = "metin-difflib-0.1"

    def hesapla(self, kaynak_adi: str, hedef_adi: str) -> float:
        a = _ad_normallestir(kaynak_adi)
        b = _ad_normallestir(hedef_adi)
        if a == b:
            return 1.0
        return difflib.SequenceMatcher(None, a, b).ratio()


# ── İçerik ─────────────────────────────────────────────────────────────────────

def _icerik_metni_hazirla(deger: Optional[IcerikDegeri]) -> Optional[str]:
    """İçerik alanını karşılaştırılacak metne çevirir (U24); içerik yoksa None.

    - Metin: baştaki ve sondaki boşluklar atılır.
    - Liste (konular, çıktılar): her öğe arındırılır, boş öğeler atılır, kalanlar sırası korunarak "\\n" ile
      birleştirilir.
    - Sonuç boşsa None. Önek eklenmez; önek kodlayıcıda eklenir (U23).
    """
    if deger is None:
        return None
    if isinstance(deger, str):
        metin = deger.strip()
    else:
        metin = "\n".join(oge.strip() for oge in deger if oge.strip())
    return metin or None


@runtime_checkable
class Kodlayici(Protocol):
    """Metinleri vektöre çeviren nesne (U23). Modeli API yükler; önek ve model ayarları burada uygulanır.

    `ad`, çıktıdaki `icerik_yontemi` değeri olur (U29).
    """
    ad: str

    def kodla(self, metinler: List[str]) -> Sequence[Sequence[float]]:
        """Her metin için bir vektör; sıra metinlerin sırasıdır."""
        ...


class KullanilamayanKodlayici:
    """Model kapalıyken veya yüklenemediğinde API'nin verdiği kodlayıcı (U30): `kodla` her zaman hata verir.

    Matching bunu model hatası olarak işler (U27): içerik skorları null kalır, `icerik_modeli_yok` yazılır.
    """
    ad = "kullanilamaz"

    def __init__(self, neden: str):
        self.neden = neden

    def kodla(self, metinler: List[str]) -> Sequence[Sequence[float]]:
        raise RuntimeError(self.neden)


def _birim_vektorler(sonuc: Sequence[Sequence[float]], beklenen_sayi: int) -> List[Tuple[float, ...]]:
    """Kodlayıcının sonucunu doğrular ve L2 normalleştirir (U26, U27). Hata mesajları metin içermez."""
    vektorler = [tuple(float(deger) for deger in vektor) for vektor in sonuc]
    if len(vektorler) != beklenen_sayi:
        raise ValueError(f"Kodlayıcı {len(vektorler)} vektör döndürdü; beklenen {beklenen_sayi}.")
    boyut = len(vektorler[0])
    if boyut == 0:
        raise ValueError("Kodlayıcı boş vektör döndürdü.")
    birimler = []
    for sira, vektor in enumerate(vektorler):
        if len(vektor) != boyut:
            raise ValueError(f"Vektör boyutları farklı: {sira}. vektör {len(vektor)}, beklenen {boyut}.")
        if not all(math.isfinite(deger) for deger in vektor):
            raise ValueError(f"{sira}. vektörde sonlu olmayan değer var.")
        uzunluk = math.hypot(*vektor)
        if uzunluk == 0:
            raise ValueError(f"{sira}. vektör sıfır vektör.")
        birimler.append(tuple(deger / uzunluk for deger in vektor))
    return birimler


class KodlayiciIcerikYontemi:
    """Kodlayıcıyla içerik benzerliği (M23, U24–U26).

    Kullanım: önce `hazirla` bütün metinlerle bir kez çağrılır (U25), sonra `hesapla` her bileşen için kosinüs
    döner. Vektörler saf Python ile normalleştirilir; kosinüs 0'ın altındaysa 0, 1'in üstündeyse 1 yazılır.
    """

    def __init__(self, kodlayici: Kodlayici):
        self._kodlayici = kodlayici
        self.ad = kodlayici.ad  # U29: aynen
        self._vektorler: Optional[Dict[str, Tuple[float, ...]]] = None

    def hazirla(self, metinler: Iterable[str]) -> None:
        """Benzersiz metinleri ilk görülme sırasıyla tek çağrıda kodlar. Sonuç geçersizse istisna fırlatır.

        Metin yoksa kodlayıcı çağrılmaz.
        """
        self._vektorler = None
        benzersiz = list(dict.fromkeys(metinler))
        if not benzersiz:
            self._vektorler = {}
            return
        sonuc = self._kodlayici.kodla(list(benzersiz))
        self._vektorler = dict(zip(benzersiz, _birim_vektorler(sonuc, len(benzersiz))))

    def _vektor(self, metin: str) -> Tuple[float, ...]:
        if self._vektorler is None:
            raise RuntimeError("KodlayiciIcerikYontemi: hesapla, hazirla çağrılmadan kullanılamaz.")
        if metin not in self._vektorler:
            raise RuntimeError("KodlayiciIcerikYontemi: metin hazirla ile kodlanmamış.")
        return self._vektorler[metin]

    def hesapla(self, bilesen: str, kaynak: IcerikDegeri, hedef: IcerikDegeri) -> Optional[float]:
        kaynak_metni = _icerik_metni_hazirla(kaynak)
        hedef_metni = _icerik_metni_hazirla(hedef)
        if kaynak_metni is None or hedef_metni is None:
            return None
        kosinus = math.fsum(a * b for a, b in zip(self._vektor(kaynak_metni), self._vektor(hedef_metni)))
        return min(1.0, max(0.0, kosinus))


class SabitIcerikYontemi:
    """Testler için: her bileşene verilen sabit değeri döndürür (bileşene özel değer önceliklidir).

    Taraflardan biri U24'e göre boşsa None döner.
    """
    ad = "sabit-icerik-test"

    def __init__(self, deger: Optional[float] = None, bilesenler: Optional[Dict[str, Optional[float]]] = None):
        self._deger = deger
        self._bilesenler = dict(bilesenler or {})

    def hesapla(self, bilesen: str, kaynak: IcerikDegeri, hedef: IcerikDegeri) -> Optional[float]:
        if _icerik_metni_hazirla(kaynak) is None or _icerik_metni_hazirla(hedef) is None:
            return None
        return self._bilesenler.get(bilesen, self._deger)


class IcerikYok:
    """İçerik benzerliği hesaplanmaz; her zaman None."""
    ad = "icerik-yok"

    def hesapla(self, bilesen: str, kaynak: IcerikDegeri, hedef: IcerikDegeri) -> Optional[float]:
        return None
