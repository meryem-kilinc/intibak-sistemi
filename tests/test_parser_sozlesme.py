"""Parser sözleşmesi (v1.1) Pydantic doğrulamaları ve güven skoru hesabı."""

import pytest
from pydantic import ValidationError

from app.agents.parser import ortak
from app.agents.parser.sozlesme import (
    DersPaketiCiktisi,
    DersPaketiDersi,
    Kanit,
    ParserGirdisi,
    TranskriptCiktisi,
    TranskriptDersi,
)

KANIT = {"sayfa": 1, "metin": "BLM101 Programlamaya Giriş 4 BB"}


def _ders(**alanlar):
    veri = {"ders_kodu": "BLM101", "ders_adi": "Programlamaya Giriş", "yerel_kredi": 4, "not": "BB",
            "kanit": KANIT, "guven_skoru": 0.95}
    veri.update(alanlar)
    return TranskriptDersi.model_validate(veri)


def _cikti(**alanlar):
    veri = {"parser_surumu": "transkript-0.1.0", "ayrisma_durumu": "tamamlandi", "dersler": [_ders().sozlesme_json()]}
    veri.update(alanlar)
    return TranskriptCiktisi.model_validate(veri)


def test_gecerli_cikti_ve_varsayilanlar():
    cikti = _cikti()
    assert cikti.sozlesme_surumu == "1.1" and cikti.belge_turu == "transkript"
    assert cikti.sozlesme_json()["dersler"][0]["not"] == "BB"


@pytest.mark.parametrize("kredi", [3.5, "2,5", -1, 31])
def test_yerel_kredi_tam_sayi_ve_aralikta_olmali(kredi):
    with pytest.raises(ValidationError):
        _ders(yerel_kredi=kredi)


def test_yerel_kredi_null_olabilir_akts_istege_bagli():
    ders = _ders(yerel_kredi=None)
    assert ders.yerel_kredi is None and ders.akts is None
    assert _ders(akts=7.5).akts == 7.5


@pytest.mark.parametrize("skor", [-0.01, 1.01])
def test_guven_skoru_0_1_araliginda(skor):
    with pytest.raises(ValidationError):
        _ders(guven_skoru=skor)


def test_bilinmeyen_alan_reddedilir():
    with pytest.raises(ValidationError):
        _ders(ogrenci_no="2020123456")
    with pytest.raises(ValidationError):
        _cikti(ogrenci_adi="Ali Veli")


def test_kod_ve_ad_ikisi_birden_bos_olamaz():
    with pytest.raises(ValidationError):
        _ders(ders_kodu=None, ders_adi=None)


def test_kanit_sayfasi_1den_baslar_ve_metin_bos_olamaz():
    with pytest.raises(ValidationError):
        Kanit(sayfa=0, metin="x")
    with pytest.raises(ValidationError):
        Kanit(sayfa=1, metin="")


def test_sozlesme_surumu_sabit():
    with pytest.raises(ValidationError):
        _cikti(sozlesme_surumu="1.0")
    with pytest.raises(ValidationError):
        ParserGirdisi(sozlesme_surumu="2.0", belge_turu="transkript", dosya_yolu="a.pdf")


def test_durum_ve_hata_kodu_tutarliligi():
    with pytest.raises(ValidationError):  # başarısız ama hata kodu yok
        _cikti(ayrisma_durumu="basarisiz", dersler=[])
    with pytest.raises(ValidationError):  # hata kodu var ama durum başarılı
        _cikti(hata_kodu="bozuk_pdf")
    with pytest.raises(ValidationError):  # başarılı ama ders yok
        _cikti(dersler=[])
    with pytest.raises(ValidationError):  # uyarı var ama 'tamamlandi'
        _cikti(uyarilar=[{"kod": "agno_bulunamadi", "mesaj": "AGNO yok"}])
    assert _cikti(ayrisma_durumu="basarisiz", hata_kodu="bozuk_pdf", dersler=[]).dersler == []


def test_ders_paketinde_bos_liste_yerine_null():
    temel = {"ders_kodu": "BLM101", "alan_kanitlari": {}, "guven_skoru": 0.3}
    with pytest.raises(ValidationError):
        DersPaketiDersi.model_validate({**temel, "haftalik_konular": []})
    with pytest.raises(ValidationError):
        DersPaketiDersi.model_validate({**temel, "ogrenme_ciktilari": []})
    ders = DersPaketiDersi.model_validate(temel)
    assert ders.haftalik_konular is None and ders.ogrenme_ciktilari is None
    cikti = DersPaketiCiktisi(parser_surumu="ders-paketi-0.1.0", ayrisma_durumu="kismi",
                              uyarilar=[{"kod": "haftalik_konular_bulunamadi", "mesaj": "yok"}], dersler=[ders])
    assert cikti.belge_turu == "ders_bilgi_paketi"


@pytest.mark.parametrize(
    "yontem, bulunan, beklenen, skor",
    [(ortak.YONTEM_TABLO, 4, 4, 0.95), (ortak.YONTEM_TABLO, 3, 4, 0.71), (ortak.YONTEM_SATIR, 4, 4, 0.75),
     (ortak.YONTEM_ETIKET, 5, 6, 0.75), (ortak.YONTEM_ETIKET, 0, 6, 0.0)],
)
def test_guven_skoru_deterministik(yontem, bulunan, beklenen, skor):
    assert ortak.guven_skoru(yontem, bulunan, beklenen) == skor


@pytest.mark.parametrize(
    "ham, kod", [("BLM101", "BLM101"), ("blm 101", "BLM101"), ("MAT-102", "MAT102"), ("FIZ101L", "FIZ101L"),
                 ("Programlama", None), ("101", None), (None, None)],
)
def test_ders_kodu_normallestirme(ham, kod):
    assert ortak.ders_kodu_normallestir(ham) == kod


@pytest.mark.parametrize(
    "ham, sonuc", [("4", (4, None)), ("4,0", (4, None)), ("3,5", (None, "ondalikli")), ("3.5", (None, "ondalikli")),
                   ("dört", (None, "gecersiz")), ("", (None, None)), (None, (None, None))],
)
def test_kredi_okuma(ham, sonuc):
    assert ortak.kredi_oku(ham) == sonuc
