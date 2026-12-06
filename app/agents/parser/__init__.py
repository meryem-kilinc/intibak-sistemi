"""
Parser Agent: öğrencinin yüklediği PDF belgelerini yapılandırılmış ders verisine dönüştürür.

Kural tabanlıdır (LLM kullanılmaz) ve yalnızca metin tabanlı PDF'leri işler (OCR yok).
Ders eşleştirmesi yapmaz, benzerlik hesaplamaz, kabul/ret önerisi üretmez.

Modüller:
    sozlesme     : Girdi/çıktı Pydantic modelleri (sözleşme v1.1)
    pdf_okuyucu  : PDF doğrulama, sayfa bazlı metin ve tablo çıkarma
    ortak        : İki ayrıştırıcının ortak yardımcıları ve güven skoru hesabı
    transkript   : Transkript ayrıştırıcısı
    ders_paketi  : Ders bilgi paketi ayrıştırıcısı

Kullanım:
    from app.agents.parser import ayristir
    from app.agents.parser.sozlesme import BelgeTuru, ParserGirdisi

    cikti = ayristir(ParserGirdisi(belge_turu=BelgeTuru.transkript, dosya_yolu="/yol/transkript.pdf"))
    cikti.sozlesme_json()
"""

import logging
from typing import List, Optional, Union

from app.agents.parser import ders_paketi, ortak, transkript
from app.agents.parser.pdf_okuyucu import PdfOkumaHatasi, pdf_oku
from app.agents.parser.sozlesme import (
    AyrismaDurumu,
    BelgeTuru,
    DersPaketiCiktisi,
    HataKodu,
    ParserGirdisi,
    TranskriptCiktisi,
    UyariKodu,
)

logger = logging.getLogger(__name__)

_AYRISTIRICILAR = {
    BelgeTuru.transkript: (transkript.transkript_ayristir, transkript.basarisiz_cikti),
    BelgeTuru.ders_bilgi_paketi: (ders_paketi.ders_paketi_ayristir, ders_paketi.basarisiz_cikti),
}

# Ders bilgi paketinin uzun metin alanları: zayıf etiketler ("öğrenci: ...") burada doğal metindir.
_UZUN_METIN_ALANLARI = ("ders_aciklamasi", "haftalik_konular", "ogrenme_ciktilari")
_GENEL_MESAJ = "Uyarı mesajı kişisel veri içerdiği için kaldırıldı."


def _kisisel_veri_son_kontrolu(cikti, basarisiz):
    """Katman B: çıktıdaki bütün metin alanlarını sözleşme modeline aktarılmadan önce son kez denetler.

    Kişisel veri içeren alan kesilip kısaltılmaz; tamamı null yapılır (liste alanı ise listenin tamamı)
    ve `kisisel_veri_ayiklandi` uyarısı eklenir. Uyarıya ve loglara alanın değeri yazılmaz.
    Kodu ve adı birlikte null kalan ders çıktıdan çıkarılır.
    """
    if cikti.ayrisma_durumu == AyrismaDurumu.basarisiz:
        return cikti
    transkript_mi = isinstance(cikti, TranskriptCiktisi)
    veri = cikti.sozlesme_json()
    yeni: List[dict] = []

    def supheli(metin, siki: bool) -> bool:
        # Ders bilgi paketinde "Adı:" ders adı etiketidir; kurum/bölüm ve transkript alanları her zaman sıkı denetlenir.
        return ortak.kisisel_veri_iceriyor(metin, siki=siki, ad_etiketi=siki)

    def ayikla(alan, ders_kodu=None, sayfa=None):
        yeni.append({"kod": UyariKodu.kisisel_veri_ayiklandi.value, "alan": alan, "ders_kodu": ders_kodu,
                     "sayfa": sayfa, "mesaj": f"Kişisel veri içerdiği için '{alan}' alanı boş bırakıldı."})

    def metin_alani(sozluk, alan, siki, ders_kodu=None, sayfa=None, numara=False):
        # numara=True: kısa alanlarda (ders adı) etiketsiz 9+ haneli numara da kişisel sayılır (ortak.uzun_numara_iceriyor).
        deger = sozluk.get(alan)
        if isinstance(deger, str) and (supheli(deger, siki) or (numara and ortak.uzun_numara_iceriyor(deger))):
            sozluk[alan] = None
            ayikla(alan, ders_kodu, sayfa)

    def kanit_alani(sozluk, alan, ders_kodu=None, numara=False):
        kanit = sozluk.get(alan)
        if kanit and (supheli(kanit["metin"], True) or (numara and ortak.uzun_numara_iceriyor(kanit["metin"]))):
            sozluk[alan] = None
            ayikla(alan, ders_kodu, kanit["sayfa"])

    def kanit_sayfasi(kanitlar) -> Optional[int]:
        """Alanın kanıtlarından sayfa: şüpheli kanıtın sayfası, yoksa kanıtların tek ortak sayfası; belirsizse None."""
        if not kanitlar:
            return None
        sayfalar = {k["sayfa"] for k in kanitlar if supheli(k["metin"], False)} or {k["sayfa"] for k in kanitlar}
        return next(iter(sayfalar)) if len(sayfalar) == 1 else None

    for alan in ("kurum", "bolum"):
        metin_alani(veri, alan, siki=True, sayfa=kanit_sayfasi([veri[f"{alan}_kaniti"]] if veri.get(f"{alan}_kaniti") else None))
    for alan in ("kurum_kaniti", "bolum_kaniti", "agno_kaniti"):
        kanit_alani(veri, alan)

    dersler = []
    for model, ders in zip(cikti.dersler, veri["dersler"]):

        def sayfa_bul(alan, model=model, ders=ders) -> Optional[int]:
            # Transkript dersi tek satırdan gelir: bütün alanlarının sayfası kaynak satırın sayfasıdır.
            # Ders paketinde her alanın kendi kanıtları (sayfaları) vardır.
            if transkript_mi:
                return model._kaynak_sayfa
            return kanit_sayfasi(ders["alan_kanitlari"].get(alan))

        metin_alani(ders, "ders_kodu", siki=True, sayfa=sayfa_bul("ders_kodu"))
        kod = ders["ders_kodu"]
        for alan in ("ders_adi", "not", "donem"):
            metin_alani(ders, alan, siki=transkript_mi, ders_kodu=kod, sayfa=sayfa_bul(alan), numara=alan == "ders_adi")
        for alan in _UZUN_METIN_ALANLARI:
            deger = ders.get(alan)
            if isinstance(deger, str):
                metin_alani(ders, alan, siki=False, ders_kodu=kod, sayfa=sayfa_bul(alan))
            elif deger and any(supheli(madde, False) for madde in deger):
                ders[alan] = None
                ayikla(alan, kod, sayfa_bul(alan))
        if transkript_mi:
            kanit_alani(ders, "kanit", ders_kodu=kod, numara=True)  # Transkript satırında 9+ haneli sayı olmaz
        else:
            for alan, kanitlar in ders["alan_kanitlari"].items():
                if kanitlar:
                    # Ders adı/kodu kanıtı kısa bir satırdır; içerik kanıtlarında (ISBN, mevzuat no) numara kuralı yok.
                    numara = alan in ("ders_kodu", "ders_adi")
                    temiz = [k for k in kanitlar if not supheli(k["metin"], False)
                             and not (numara and ortak.uzun_numara_iceriyor(k["metin"]))]
                    if len(temiz) != len(kanitlar):
                        ders["alan_kanitlari"][alan] = temiz or None
                        ayikla(f"alan_kanitlari.{alan}", kod, kanit_sayfasi(kanitlar))
        if not ders["ders_kodu"] and not ders["ders_adi"]:
            sayfa = sayfa_bul("ders_kodu") or sayfa_bul("ders_adi")
            yeni.append({"kod": UyariKodu.kisisel_veri_ayiklandi.value, "alan": "ders", "sayfa": sayfa,
                         "mesaj": "Kodu ve adı kişisel veri içerdiği için bir ders çıktıdan çıkarıldı."})
            continue
        dersler.append(ders)

    for uyari in veri["uyarilar"]:
        if uyari.get("ders_kodu") and supheli(uyari["ders_kodu"], True):
            uyari["ders_kodu"] = None
        if supheli(uyari["mesaj"], True):
            uyari["mesaj"] = _GENEL_MESAJ

    if not yeni and len(dersler) == len(veri["dersler"]):
        return type(cikti).model_validate(veri)  # Uyarı mesajı temizliği yapılmış olabilir
    if not dersler:
        return basarisiz(HataKodu.ders_bulunamadi)
    veri["dersler"] = dersler
    veri["uyarilar"] = veri["uyarilar"] + yeni
    veri["ayrisma_durumu"] = AyrismaDurumu.kismi.value
    return type(cikti).model_validate(veri)


def ayristir(girdi: ParserGirdisi) -> Union[TranskriptCiktisi, DersPaketiCiktisi]:
    """Belgeyi türüne göre ayrıştırır. Hata fırlatmaz: okunamayan belge 'basarisiz' çıktısı döner."""
    ayristirici, basarisiz = _AYRISTIRICILAR[girdi.belge_turu]
    try:
        icerik = pdf_oku(girdi.dosya_yolu)
    except PdfOkumaHatasi as hata:
        return basarisiz(hata.hata_kodu)
    try:
        return _kisisel_veri_son_kontrolu(ayristirici(icerik), basarisiz)
    except Exception:
        # Ham belge metni loglanmaz; yalnızca belge kimliği ve hata türü.
        logger.exception("Belge %s ayrıştırılırken beklenmeyen hata", girdi.belge_id)
        return basarisiz(HataKodu.beklenmeyen_hata)
