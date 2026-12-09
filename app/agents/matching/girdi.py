"""
Matching girdisinin kurulması ve girdi düzeyi kontroller (sözleşme §2, §2.1 G1–G5; talimat §4, §5).

`girdi_olustur`, API katmanının hazırladığı onaylı Parser çıktılarını (ham çıktı + öğretim elemanı
düzeltmeleri birleştirilmiş hâlde, Parser modelleriyle) ve her birinin onay bilgisini (`GirdiBelgesi`)
alır; kontrolleri yapar ve `MatchingGirdisi` döndürür.

Parser'a dokunulmaz (M19): Parser nesneleri yalnızca okunur, değiştirilmez. Değerler olduğu gibi kopyalanır;
yeniden normalleştirilmez, null alanlar doldurulmaz. `akts` ve `guven_skoru` bilerek taşınmaz (M5).
"""

from typing import Dict, List, Mapping, Optional, Sequence, Tuple, Union

from app.agents.parser.sozlesme import (
    AyrismaDurumu,
    DersPaketiCiktisi,
    DersPaketiDersi,
    TranskriptCiktisi,
    TranskriptDersi,
)
from app.agents.matching.sozlesme import (
    DESTEKLENEN_PARSER_SOZLESME_SURUMU,
    HEDEF_DERS_ALANLARI,
    KAYNAK_DERS_ALANLARI,
    AlanKaynagi,
    BelgeRolu,
    DersRef,
    DilekceCifti,
    GirdiBelgesi,
    GirdiHataKodu,
    HedefDers,
    KaynakDers,
    MatchingGirdisi,
)

ParserCiktisi = Union[TranskriptCiktisi, DersPaketiCiktisi]
# (analiz_id, ders_sirasi) → {alan: "parser" | "ogretim_elemani"}; API katmanından gelir
AlanKaynaklariGirdisi = Mapping[Tuple[int, int], Mapping[str, Union[AlanKaynagi, str]]]

# Kaynak derste transkriptten gelen alanlar (M6) ve kaynak ders paketinden gelen içerik alanları (M3)
_TRANSKRIPT_ALANLARI = ("ders_kodu", "ders_adi", "yerel_kredi", "not", "donem")
_ICERIK_ALANLARI = ("ders_aciklamasi", "haftalik_konular", "ogrenme_ciktilari")

_BEKLENEN_CIKTI_TURU = {
    BelgeRolu.kaynak_transkript: TranskriptCiktisi,
    BelgeRolu.kaynak_ders_paketi: DersPaketiCiktisi,
    BelgeRolu.hedef_ders_paketi: DersPaketiCiktisi,
}


class GirdiHatasi(Exception):
    """Girdi düzeyi kontrol (G1–G5) sağlanmadı; Matching girdisi oluşturulmaz."""

    def __init__(self, kod: GirdiHataKodu, mesaj: str = ""):
        self.kod = GirdiHataKodu(kod)
        super().__init__(f"{self.kod.value}: {mesaj}" if mesaj else self.kod.value)


def _kullanilabilir(belge: GirdiBelgesi) -> bool:
    """Sözleşme §2: onay var ∧ onaylanan sürüm = güncel sürüm ∧ engelleyici uyarı yok ∧ ayrışma başarısız değil."""
    return (
        belge.onay_var
        and belge.onaylanan_duzeltme_surumu is not None
        and belge.onaylanan_duzeltme_surumu == belge.guncel_duzeltme_surumu
        and not belge.kapatilmamis_engelleyici_uyarilar
        and belge.ayrisma_durumu != AyrismaDurumu.basarisiz
    )


def _belgeleri_denetle(belgeler: Sequence[Tuple[GirdiBelgesi, ParserCiktisi]]) -> None:
    """Programlama hataları: rol ile Parser çıktı türü uyuşmazlığı (karar 7) ve tekrarlanan analiz_id."""
    gorulen = set()
    for belge, cikti in belgeler:
        if not isinstance(belge, GirdiBelgesi):
            raise ValueError("Her belge bir GirdiBelgesi ile birlikte verilmelidir.")
        beklenen = _BEKLENEN_CIKTI_TURU[belge.rol]
        if not isinstance(cikti, beklenen):
            raise ValueError(
                f"analiz_id={belge.analiz_id}: '{belge.rol.value}' rolü için {beklenen.__name__} bekleniyordu, "
                f"{type(cikti).__name__} verildi."
            )
        if belge.analiz_id in gorulen:
            raise ValueError(f"analiz_id={belge.analiz_id} girdide birden fazla kez geçiyor.")
        gorulen.add(belge.analiz_id)


def _alan_kaynaklari(
    girdi: Optional[AlanKaynaklariGirdisi], ref: Optional[DersRef], alanlar: Sequence[str]
) -> Dict[str, AlanKaynagi]:
    """Verilen alanlar için kaynak bilgisini döndürür; bilinmeyen alanlar için varsayılan 'parser'."""
    sonuc = {}
    if ref is not None and girdi:
        verilen = girdi.get((ref.analiz_id, ref.ders_sirasi), {})
        for alan in alanlar:
            if alan in verilen:
                sonuc[alan] = AlanKaynagi(verilen[alan])
    return sonuc


def _liste_kopyasi(deger: Optional[List[str]]) -> Optional[List[str]]:
    """None None kalır ([] yapılmaz); liste ise kopyalanır (Parser nesnesi paylaşılmaz)."""
    return None if deger is None else list(deger)


def _kaynak_paket_dersi(
    ders_kodu: Optional[str], kaynak_paketler: Sequence[Tuple[GirdiBelgesi, DersPaketiCiktisi]]
) -> Optional[Tuple[GirdiBelgesi, DersPaketiCiktisi, int, DersPaketiDersi]]:
    """Transkript dersiyle aynı `ders_kodu`na sahip tek kaynak paket dersi (M3).

    Kodsuz derste birleştirme yapılmaz. Aynı kodlu birden fazla paket dersi varsa içerik alınmaz (karar 9).
    """
    if not ders_kodu:
        return None
    adaylar = [
        (belge, cikti, sira, ders)
        for belge, cikti in kaynak_paketler
        for sira, ders in enumerate(cikti.dersler)
        if ders.ders_kodu == ders_kodu
    ]
    return adaylar[0] if len(adaylar) == 1 else None


def _ders_uyari_kodlari(cikti: ParserCiktisi, ders_kodu: Optional[str]) -> list:
    """Parser çıktısında bu derse ait (ders_kodu eşleşen) uyarı kodları, olduğu gibi (karar 8; bilgi amaçlı)."""
    if not ders_kodu:
        return []
    return [uyari.kod for uyari in cikti.uyarilar if uyari.ders_kodu == ders_kodu]


def _kaynak_ders(
    belge: GirdiBelgesi,
    sira: int,
    ders: TranskriptDersi,
    cikti: TranskriptCiktisi,
    kaynak_paketler: Sequence[Tuple[GirdiBelgesi, DersPaketiCiktisi]],
    alan_kaynaklari: Optional[AlanKaynaklariGirdisi],
) -> KaynakDers:
    transkript_ref = DersRef(analiz_id=belge.analiz_id, ders_sirasi=sira)
    eslesen = _kaynak_paket_dersi(ders.ders_kodu, kaynak_paketler)
    paket_ref = None
    paket_dersi = None
    if eslesen is not None:
        paket_belgesi, paket_ciktisi, paket_sirasi, paket_dersi = eslesen
        paket_ref = DersRef(analiz_id=paket_belgesi.analiz_id, ders_sirasi=paket_sirasi)

    kaynaklar = {alan: AlanKaynagi.parser for alan in KAYNAK_DERS_ALANLARI}
    kaynaklar.update(_alan_kaynaklari(alan_kaynaklari, transkript_ref, _TRANSKRIPT_ALANLARI))
    kaynaklar.update(_alan_kaynaklari(alan_kaynaklari, paket_ref, _ICERIK_ALANLARI))

    # Transkriptte her dersin tek kanıtı okunduğu satırdır; değeri dolu transkript alanlarına yazılır (karar E).
    # Kanıt kişisel veri nedeniyle null ise kanıt yazılmaz; başka yerden üretilmez.
    kanitlar = {}
    if ders.kanit is not None:
        degerler = {"ders_kodu": ders.ders_kodu, "ders_adi": ders.ders_adi, "yerel_kredi": ders.yerel_kredi,
                    "not": ders.not_, "donem": ders.donem}
        for alan in _TRANSKRIPT_ALANLARI:
            if degerler[alan] is not None:
                kanitlar[alan] = [ders.kanit.model_copy()]
    uyarilar = _ders_uyari_kodlari(cikti, ders.ders_kodu)
    if paket_dersi is not None:
        for alan in _ICERIK_ALANLARI:  # `akts` kanıtı taşınmaz (M5)
            alan_kanitlari = getattr(paket_dersi.alan_kanitlari, alan)
            if alan_kanitlari is not None:
                kanitlar[alan] = [kanit.model_copy() for kanit in alan_kanitlari]
        uyarilar += _ders_uyari_kodlari(paket_ciktisi, paket_dersi.ders_kodu)

    return KaynakDers(
        ders_kodu=ders.ders_kodu,
        ders_adi=ders.ders_adi,
        yerel_kredi=ders.yerel_kredi,  # Esas değer transkriptteki (onaylı) kredidir (M6)
        not_=ders.not_,
        donem=ders.donem,
        ders_aciklamasi=paket_dersi.ders_aciklamasi if paket_dersi else None,
        haftalik_konular=_liste_kopyasi(paket_dersi.haftalik_konular) if paket_dersi else None,
        ogrenme_ciktilari=_liste_kopyasi(paket_dersi.ogrenme_ciktilari) if paket_dersi else None,
        alan_kaynaklari=kaynaklar,
        kanitlar=kanitlar,
        acik_uyarilar=uyarilar,
        transkript_ders_ref=transkript_ref,
        ders_paketi_ref=paket_ref,
    )


def _hedef_ders(
    belge: GirdiBelgesi, sira: int, ders: DersPaketiDersi, alan_kaynaklari: Optional[AlanKaynaklariGirdisi]
) -> HedefDers:
    ref = DersRef(analiz_id=belge.analiz_id, ders_sirasi=sira)
    kaynaklar = {alan: AlanKaynagi.parser for alan in HEDEF_DERS_ALANLARI}
    kaynaklar.update(_alan_kaynaklari(alan_kaynaklari, ref, HEDEF_DERS_ALANLARI))
    return HedefDers(
        ders_kodu=ders.ders_kodu,
        ders_adi=ders.ders_adi,
        yerel_kredi=ders.yerel_kredi,
        ders_aciklamasi=ders.ders_aciklamasi,
        haftalik_konular=_liste_kopyasi(ders.haftalik_konular),
        ogrenme_ciktilari=_liste_kopyasi(ders.ogrenme_ciktilari),
        alan_kaynaklari=kaynaklar,
        hedef_ders_ref=ref,
    )


def girdi_olustur(
    petition_id: int,
    ciftler: Sequence[Union[DilekceCifti, dict]],
    belgeler: Sequence[Tuple[GirdiBelgesi, ParserCiktisi]],
    alan_kaynaklari: Optional[AlanKaynaklariGirdisi] = None,
) -> MatchingGirdisi:
    """Onaylı Parser çıktılarından ve dilekçe çiftlerinden `MatchingGirdisi` kurar.

    Args:
        petition_id: Dilekçe.
        ciftler: Dilekçedeki kaynak → hedef çiftleri (`petition_courses`); yalnızca kodlar kullanılır.
        belgeler: (GirdiBelgesi, Parser çıktısı) çiftleri. Çıktılar onaylı (düzeltmeleri uygulanmış) hâldedir.
        alan_kaynaklari: (analiz_id, ders_sirasi) → {alan: "parser" | "ogretim_elemani"}. Verilmeyen alan "parser".

    Raises:
        GirdiHatasi: G1–G5 kontrollerinden biri sağlanmadı (`kod` alanında hata kodu).
        ValueError: Rol ile Parser çıktı türü uyuşmuyor veya bir analiz iki kez verilmiş (programlama hatası).
    """
    _belgeleri_denetle(belgeler)
    ciftler = [c.model_copy() if isinstance(c, DilekceCifti) else DilekceCifti.model_validate(c) for c in ciftler]

    transkriptler = [(b, c) for b, c in belgeler if b.rol == BelgeRolu.kaynak_transkript]
    kaynak_paketler = [(b, c) for b, c in belgeler if b.rol == BelgeRolu.kaynak_ders_paketi]
    hedef_paketler = [(b, c) for b, c in belgeler if b.rol == BelgeRolu.hedef_ders_paketi]

    # G1: tam olarak bir kaynak transkript ve kullanılabilir (karar 9: hiç yoksa veya birden fazlaysa onay_gecersiz)
    if len(transkriptler) != 1:
        raise GirdiHatasi(GirdiHataKodu.onay_gecersiz, f"{len(transkriptler)} kaynak transkript verildi; tam 1 olmalı.")
    if not _kullanilabilir(transkriptler[0][0]):
        raise GirdiHatasi(GirdiHataKodu.onay_gecersiz, "Kaynak transkriptin onayı geçerli değil.")
    # G2: her hedef paket ve varsa her kaynak paket kullanılabilir
    for belge, _ in kaynak_paketler + hedef_paketler:
        if not _kullanilabilir(belge):
            raise GirdiHatasi(GirdiHataKodu.onay_gecersiz, f"analiz_id={belge.analiz_id} onayı geçerli değil.")
    # G3: Parser sözleşme sürümü
    for belge, _ in belgeler:
        if belge.sozlesme_surumu != DESTEKLENEN_PARSER_SOZLESME_SURUMU:
            raise GirdiHatasi(GirdiHataKodu.sozlesme_surumu_desteklenmiyor,
                              f"analiz_id={belge.analiz_id}: sürüm {belge.sozlesme_surumu}")

    transkript_belgesi, transkript = transkriptler[0]
    kaynak_dersler = [
        _kaynak_ders(transkript_belgesi, sira, ders, transkript, kaynak_paketler, alan_kaynaklari)
        for sira, ders in enumerate(transkript.dersler)
    ]
    hedef_dersler = [
        _hedef_ders(belge, sira, ders, alan_kaynaklari)
        for belge, cikti in hedef_paketler
        for sira, ders in enumerate(cikti.dersler)
    ]

    # G4: en az bir onaylı hedef paket ve en az bir hedef ders (M3)
    if not hedef_paketler or not hedef_dersler:
        raise GirdiHatasi(GirdiHataKodu.hedef_paket_yok)
    # G5: dilekçede en az bir çift
    if not ciftler:
        raise GirdiHatasi(GirdiHataKodu.cift_yok)

    return MatchingGirdisi(
        petition_id=petition_id,
        kaynak_kurum=transkript.kurum,
        kaynak_bolum=transkript.bolum,
        mevcut_agno=transkript.mevcut_agno,
        ciftler=ciftler,
        kaynak_dersler=kaynak_dersler,
        hedef_dersler=hedef_dersler,
        belgeler=[belge.model_copy(deep=True) for belge, _ in belgeler],
    )
