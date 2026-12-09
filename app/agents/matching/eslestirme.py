"""
Dilekçe çiftlerinin Parser dersleriyle eşlenmesi (sözleşme §2.1 C1–C5, M4, M10, M14, M15; talimat §6.5).

- Değerlendirilen tek şey dilekçedeki çiftlerdir; hedef arama, aday önerme yoktur.
- Dilekçedeki (öğrencinin yazdığı) kod yalnızca Parser'ın `ders_kodu_normallestir` fonksiyonuyla
  normalleştirilir; Parser derslerinin `ders_kodu` değeri zaten normalleştirilmiştir ve olduğu gibi kullanılır.
- Ada göre yedek arama yapılmaz.
- Kontrol sırası: C1 → C5 → C2 → C3 → C4. İlk sağlanmayan koşul manuel inceleme nedenidir.
"""

from collections import Counter
from dataclasses import dataclass
from typing import List, Optional, Sequence

from app.agents.parser.ortak import ders_kodu_normallestir
from app.agents.matching.sozlesme import DilekceCifti, HedefDers, KaynakDers, ManuelIncelemeNedeni


@dataclass(frozen=True)
class _Eslesme:
    """Bir çiftin eşleme sonucu. `neden` doluysa çift manuel incelemeye gider; bulunan dersler yine taşınır."""
    kaynak: Optional[KaynakDers] = None
    hedef: Optional[HedefDers] = None
    neden: Optional[ManuelIncelemeNedeni] = None


def _dolu(kod: Optional[str]) -> bool:
    return bool(kod and kod.strip())


def _tek_ders(dersler: Sequence, kod: str):
    """Kodu eşleşen dersler: (ders, adet)."""
    eslesenler = [ders for ders in dersler if ders.ders_kodu == kod]
    return (eslesenler[0] if len(eslesenler) == 1 else None), len(eslesenler)


def _ciftleri_esle(
    ciftler: Sequence[DilekceCifti],
    kaynak_dersler: Sequence[KaynakDers],
    hedef_dersler: Sequence[HedefDers],
) -> List[_Eslesme]:
    """Her çift için (aynı sırayla) tam olarak bir `_Eslesme` döndürür."""
    # C1: kodlar dolu ve Parser fonksiyonu ders kodu olarak tanıyor
    normal_kodlar = []
    for cift in ciftler:
        if not (_dolu(cift.kaynak_ders_kodu) and _dolu(cift.hedef_ders_kodu)):
            normal_kodlar.append(ManuelIncelemeNedeni.dilekce_kodu_yok)
            continue
        kaynak_kodu = ders_kodu_normallestir(cift.kaynak_ders_kodu)
        hedef_kodu = ders_kodu_normallestir(cift.hedef_ders_kodu)
        if kaynak_kodu is None or hedef_kodu is None:
            normal_kodlar.append(ManuelIncelemeNedeni.dilekce_kodu_gecersiz)
            continue
        normal_kodlar.append((kaynak_kodu, hedef_kodu))

    # C5: normalleştirilmiş kodlarla tekrar; C1'de elenen çiftler sayılmaz (karar 10)
    gecerli = [kodlar for kodlar in normal_kodlar if isinstance(kodlar, tuple)]
    kaynak_sayilari = Counter(k for k, _ in gecerli)
    hedef_sayilari = Counter(h for _, h in gecerli)

    sonuclar = []
    for kodlar in normal_kodlar:
        if isinstance(kodlar, ManuelIncelemeNedeni):
            sonuclar.append(_Eslesme(neden=kodlar))
            continue
        kaynak_kodu, hedef_kodu = kodlar
        if kaynak_sayilari[kaynak_kodu] > 1 or hedef_sayilari[hedef_kodu] > 1:
            sonuclar.append(_Eslesme(neden=ManuelIncelemeNedeni.cift_tekrari))
            continue

        # C2: kaynak kod onaylı transkriptte tek derse karşılık geliyor
        kaynak, adet = _tek_ders(kaynak_dersler, kaynak_kodu)
        if adet == 0:
            sonuclar.append(_Eslesme(neden=ManuelIncelemeNedeni.kaynak_transkriptte_yok))
            continue
        if adet > 1:
            sonuclar.append(_Eslesme(neden=ManuelIncelemeNedeni.kaynak_kodu_birden_fazla))
            continue

        # C3: hedef kod onaylı hedef pakette tek derse karşılık geliyor
        hedef, adet = _tek_ders(hedef_dersler, hedef_kodu)
        if adet == 0:
            sonuclar.append(_Eslesme(kaynak=kaynak, neden=ManuelIncelemeNedeni.hedef_pakette_yok))
            continue
        if adet > 1:
            sonuclar.append(_Eslesme(kaynak=kaynak, neden=ManuelIncelemeNedeni.hedef_kodu_birden_fazla))
            continue

        # C4: eşlenen derslerin adı dolu (M4; yalnızca kodla değerlendirme yapılmaz)
        if not kaynak.ders_adi or not hedef.ders_adi:
            sonuclar.append(_Eslesme(kaynak=kaynak, hedef=hedef, neden=ManuelIncelemeNedeni.ders_adi_yok))
            continue

        sonuclar.append(_Eslesme(kaynak=kaynak, hedef=hedef))
    return sonuclar
