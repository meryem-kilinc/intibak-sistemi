"""
Matching Agent çalıştırıcısı (sözleşme §4.1, §5).

Her dilekçe çifti için: eşleme (C1–C5) → skorlar → kredi kuralı → belirsizlik → gerekçe.
Dilekçedeki her çift için tam olarak bir `CiftSonucu` üretilir. Aynı girdi ve aynı ayarla çıktı her zaman
aynıdır.

Kodlayıcı verilirse (M23) içerik metinleri çiftler değerlendirilmeden önce tek çağrıda kodlanır (U25). Kodlayıcı
hata verirse çalıştırma çökmez: içerik hiç hesaplanmamış sayılır ve içeriği hesaplanabilecek çiftlere
`icerik_modeli_yok` yazılır (U27).
"""

import logging
from typing import Iterator, List, Optional, Tuple

from app.agents.matching.benzerlik import (
    AdBenzerligiYontemi,
    IcerikBenzerligiYontemi,
    IcerikYok,
    KelimeJaccardYontemi,
    Kodlayici,
    KodlayiciIcerikYontemi,
    _icerik_metni_hazirla,
)
from app.agents.matching.eslestirme import _ciftleri_esle, _Eslesme
from app.agents.matching.kurallar import (
    _delta_k,
    _farkli_ders_numaralari,
    _genel_ad_mi,
    _gerekce,
    _kurali_uygula,
    _yuvarla,
)
from app.agents.matching.sozlesme import (
    MATCHING_SURUMU,
    CiftSonucu,
    DilekceCifti,
    HedefDers,
    IcerikBilesenleri,
    KaynakDers,
    MatchingAyarlari,
    MatchingCiktisi,
    MatchingGirdisi,
    MatchingUyariKodu,
    SonucTuru,
)

logger = logging.getLogger(__name__)

# Çıktıdaki bileşen adı → ders modelindeki alan adı
_ICERIK_BILESENLERI = (
    ("aciklama", "ders_aciklamasi"),
    ("konular", "haftalik_konular"),
    ("ciktilar", "ogrenme_ciktilari"),
)


def _kopya(deger):
    return list(deger) if isinstance(deger, list) else deger


def _icerik_yok(ders) -> bool:
    """Üç içerik alanının hepsi boş mu (U12; "boş" U24'e göre)? Kısmen boş alanlar yalnızca bileşenlerde null
    görünür."""
    return all(_icerik_metni_hazirla(getattr(ders, alan)) is None for _, alan in _ICERIK_BILESENLERI)


def _karsilastirilabilir_metinler(eslesme: _Eslesme) -> Iterator[Tuple[str, str]]:
    """Eşlemesi başarılı çiftte iki tarafı da dolu bileşenlerin (kaynak, hedef) hazırlanmış metinleri; bileşen
    sırasıyla. Başarısız eşlemede boştur."""
    if eslesme.neden is not None:
        return
    for _, alan in _ICERIK_BILESENLERI:
        kaynak_metni = _icerik_metni_hazirla(getattr(eslesme.kaynak, alan))
        hedef_metni = _icerik_metni_hazirla(getattr(eslesme.hedef, alan))
        if kaynak_metni is not None and hedef_metni is not None:
            yield kaynak_metni, hedef_metni


def _kodlanacak_metinler(eslesmeler: List[_Eslesme]) -> List[str]:
    """Kodlayıcıya gidecek metinler (U25): çift sırası, bileşen sırası, önce kaynak sonra hedef. Tekrarlar
    `hazirla` içinde ayıklanır."""
    return [metin for eslesme in eslesmeler
            for ikili in _karsilastirilabilir_metinler(eslesme) for metin in ikili]


def _icerik_hesapla(kaynak: KaynakDers, hedef: HedefDers, yontem: IcerikBenzerligiYontemi):
    """Bileşen skorları (yalnızca iki tarafta da veri varsa; U24) ve eşit ağırlıklı ortalama (M8, U31)."""
    bilesenler = {}
    for bilesen, alan in _ICERIK_BILESENLERI:
        kaynak_degeri = getattr(kaynak, alan)
        hedef_degeri = getattr(hedef, alan)
        if _icerik_metni_hazirla(kaynak_degeri) is None or _icerik_metni_hazirla(hedef_degeri) is None:
            bilesenler[bilesen] = None
        else:
            bilesenler[bilesen] = _yuvarla(yontem.hesapla(bilesen, _kopya(kaynak_degeri), _kopya(hedef_degeri)))
    hesaplananlar = [deger for deger in bilesenler.values() if deger is not None]
    ortalama = _yuvarla(sum(hesaplananlar) / len(hesaplananlar)) if hesaplananlar else None
    return IcerikBilesenleri(**bilesenler), ortalama


def _ortak_alanlar(cift: DilekceCifti, eslesme: _Eslesme) -> dict:
    kaynak, hedef = eslesme.kaynak, eslesme.hedef
    return {
        "petition_course_id": cift.petition_course_id,
        "kaynak_ders_ref": kaynak.transkript_ders_ref.model_copy() if kaynak else None,
        "hedef_ders_ref": hedef.hedef_ders_ref.model_copy() if hedef else None,
        "kaynak_ders_kodu": kaynak.ders_kodu if kaynak else None,
        "kaynak_ders_adi": kaynak.ders_adi if kaynak else None,
        "hedef_ders_kodu": hedef.ders_kodu if hedef else None,
        "hedef_ders_adi": hedef.ders_adi if hedef else None,
    }


def _cifti_degerlendir(
    cift: DilekceCifti,
    eslesme: _Eslesme,
    ad_yontemi: AdBenzerligiYontemi,
    icerik_yontemi: IcerikBenzerligiYontemi,
    ayarlar: MatchingAyarlari,
    icerik_modeli_yok: bool = False,
) -> CiftSonucu:
    ortak = _ortak_alanlar(cift, eslesme)
    if eslesme.neden is not None:
        return CiftSonucu(sonuc_turu=SonucTuru.manuel_inceleme, manuel_inceleme_nedeni=eslesme.neden, **ortak)

    kaynak, hedef = eslesme.kaynak, eslesme.hedef
    delta_k = _delta_k(kaynak.yerel_kredi, hedef.yerel_kredi)
    # ΔK ≤ −2 iken ad benzerliği hesaplanmaz (sözleşme §0 tablosu; karar C)
    if delta_k is not None and delta_k <= -2:
        ad_benzerligi = None
    else:
        ad_benzerligi = _yuvarla(ad_yontemi.hesapla(kaynak.ders_adi, hedef.ders_adi))
    bilesenler, icerik_benzerligi = _icerik_hesapla(kaynak, hedef, icerik_yontemi)
    genel_ad = (_genel_ad_mi(kaynak.ders_adi, ayarlar.genel_ad_ifadeleri)
                or _genel_ad_mi(hedef.ders_adi, ayarlar.genel_ad_ifadeleri))

    # M20: ad yönteminden bağımsız numaralı ders kontrolü
    ders_numaralari = _farkli_ders_numaralari(kaynak.ders_adi, hedef.ders_adi)

    sonuc = _kurali_uygula(delta_k, ad_benzerligi, icerik_benzerligi, genel_ad,
                           ayarlar.esik_yakinlik_toleransi, ayarlar.icerik_celiski_esigi,
                           ders_numarasi_farkli=ders_numaralari is not None)

    uyarilar = set(sonuc.uyarilar)
    if _icerik_yok(kaynak):
        uyarilar.add(MatchingUyariKodu.kaynak_icerik_yok)
    if _icerik_yok(hedef):
        uyarilar.add(MatchingUyariKodu.hedef_icerik_eksik)
    # U27: model kullanılamadı ve bu çiftin en az bir bileşeni hesaplanabilirdi
    if icerik_modeli_yok and any(True for _ in _karsilastirilabilir_metinler(eslesme)):
        uyarilar.add(MatchingUyariKodu.icerik_modeli_yok)

    return CiftSonucu(
        sonuc_turu=SonucTuru.degerlendirildi,
        ad_benzerligi=ad_benzerligi,
        icerik_benzerligi=icerik_benzerligi,
        icerik_bilesenleri=bilesenler,
        icerik_karsilastirmasi_yapildi=icerik_benzerligi is not None,
        kaynak_kredi=kaynak.yerel_kredi,
        hedef_kredi=hedef.yerel_kredi,
        delta_k=delta_k,
        oneri=sonuc.oneri,
        uygulanan_kural=sonuc.uygulanan_kural,
        belirsizlik_nedenleri=list(sonuc.belirsizlik_nedenleri),
        gerekce=_gerekce(kaynak.yerel_kredi, hedef.yerel_kredi, delta_k, ad_benzerligi, icerik_benzerligi, sonuc,
                         ders_numaralari),
        uyarilar=[kod for kod in MatchingUyariKodu if kod in uyarilar],
        **ortak,
    )


def eslestir(
    girdi: MatchingGirdisi,
    ad_yontemi: Optional[AdBenzerligiYontemi] = None,
    icerik_yontemi: Optional[IcerikBenzerligiYontemi] = None,
    ayarlar: Optional[MatchingAyarlari] = None,
    kodlayici: Optional[Kodlayici] = None,
) -> MatchingCiktisi:
    """Dilekçedeki her çift için öneri üretir.

    Args:
        girdi: `girdi_olustur` ile kurulmuş, kontrolleri geçmiş girdi.
        ad_yontemi: Ders adı benzerliği yöntemi; varsayılan `kelime-jaccard-0.1` (M21).
        icerik_yontemi: İçerik benzerliği yöntemi; varsayılan `IcerikYok` (içerik hesaplanmaz).
        ayarlar: Belirsizlik ayarları; varsayılan `MatchingAyarlari()` (toleranslar kapalı).
        kodlayici: İçerik modeli kodlayıcısı (M23, U23); verilirse içerik `KodlayiciIcerikYontemi` ile
            hesaplanır. `icerik_yontemi` ile birlikte verilemez (U30).

    Raises:
        ValueError: `kodlayici` ve `icerik_yontemi` birlikte verildiyse.
    """
    if kodlayici is not None and icerik_yontemi is not None:
        raise ValueError("kodlayici ve icerik_yontemi birlikte verilemez.")
    ad_yontemi = ad_yontemi if ad_yontemi is not None else KelimeJaccardYontemi()
    ayarlar = ayarlar.model_copy(deep=True) if ayarlar is not None else MatchingAyarlari()

    eslesmeler = _ciftleri_esle(girdi.ciftler, girdi.kaynak_dersler, girdi.hedef_dersler)

    icerik_modeli_yok = False
    if kodlayici is not None:
        icerik_yontemi = KodlayiciIcerikYontemi(kodlayici)
        try:
            icerik_yontemi.hazirla(_kodlanacak_metinler(eslesmeler))
        except Exception:
            # U27: metinler günlüğe yazılmaz; içerik bu çalıştırmada hiç hesaplanmamış sayılır
            logger.error("İçerik modeli kullanılamadı (kodlayıcı: %s); içerik skorları üretilmedi.",
                         kodlayici.ad, exc_info=True)
            icerik_yontemi = IcerikYok()
            icerik_modeli_yok = True
    elif icerik_yontemi is None:
        icerik_yontemi = IcerikYok()

    sonuclar = [
        _cifti_degerlendir(cift, eslesme, ad_yontemi, icerik_yontemi, ayarlar, icerik_modeli_yok)
        for cift, eslesme in zip(girdi.ciftler, eslesmeler)
    ]
    icerik_hesaplandi = any(sonuc.icerik_karsilastirmasi_yapildi for sonuc in sonuclar)

    return MatchingCiktisi(
        matching_surumu=MATCHING_SURUMU,
        ad_yontemi=ad_yontemi.ad,
        icerik_yontemi=icerik_yontemi.ad if icerik_hesaplandi else None,  # karar D
        ayarlar=ayarlar,
        petition_id=girdi.petition_id,
        belgeler=[belge.model_copy(deep=True) for belge in girdi.belgeler],
        sonuclar=sonuclar,
    )
