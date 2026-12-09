"""
Benzerlik yöntemleri (sözleşme §3; talimat §6.3).

İki ayrı arayüz vardır; yöntemler bunların arkasında değiştirilebilir:
    - AdBenzerligiYontemi    : ders adlarının metin benzerliği (0–1). Eşikler yalnızca bu skora uygulanır (M7).
    - IcerikBenzerligiYontemi: açıklama, haftalık konular ve öğrenme çıktılarının benzerliği (0–1).
      Bilgi amaçlıdır; hiçbir kabul/ret eşiğine girmez (M7, M8).

Bu sürümde gerçek embedding yoktur. İçerik için yalnızca `SabitIcerikYontemi` (testler) ve `IcerikYok`
bulunur.

Ad normalleştirmesi yalnızca karşılaştırma içindir: yeni bir metin üretir, Parser değerini değiştirmez.
"""

import difflib
import re
import unicodedata
from typing import Dict, List, Optional, Protocol, Union, runtime_checkable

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


class MetinDifflibYontemi:
    """Varsayılan ad benzerliği: normalleştirilmiş adlar eşitse 1.0, değilse SequenceMatcher oranı.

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


class SabitIcerikYontemi:
    """Testler için: her bileşene verilen sabit değeri döndürür (bileşene özel değer önceliklidir)."""
    ad = "sabit-icerik-test"

    def __init__(self, deger: Optional[float] = None, bilesenler: Optional[Dict[str, Optional[float]]] = None):
        self._deger = deger
        self._bilesenler = dict(bilesenler or {})

    def hesapla(self, bilesen: str, kaynak: IcerikDegeri, hedef: IcerikDegeri) -> Optional[float]:
        return self._bilesenler.get(bilesen, self._deger)


class IcerikYok:
    """İçerik benzerliği hesaplanmaz; her zaman None."""
    ad = "icerik-yok"

    def hesapla(self, bilesen: str, kaynak: IcerikDegeri, hedef: IcerikDegeri) -> Optional[float]:
        return None
