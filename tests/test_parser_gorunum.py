"""
Parser düzeltilmiş görünümü (`app/core/parser_gorunum.py`) testleri.

Saf fonksiyon testleri veritabanı kullanmaz; son bölüm servis akışıyla (SQLite) kaydedilmiş düzeltmeleri dener.
Bütün veriler sentetiktir.
"""

import copy
import json
from types import SimpleNamespace

import pytest

from app import models
from app.agents.parser.sozlesme import (
    AyrismaDurumu, DersPaketiCiktisi, DersPaketiDersi, AlanKanitlari, Kanit, TranskriptCiktisi, TranskriptDersi,
    Uyari, UyariKodu,
)
from app.core import parser_servis as servis
from app.core.parser_gorunum import (
    BELGE_ALANLARI, OGRETIM_ELEMANI, PARSER, GorunumHatasi, analiz_gorunumu, gorunum_olustur,
)
from app.models import (
    AyrismaDurumuEnum, DersKaynagiEnum, Document, DocumentVersion, DosyaTurEnum, DuzeltmeTuruEnum, Petition, User,
)

T = DuzeltmeTuruEnum
HAM, EKLENEN = DersKaynagiEnum.ham, DersKaynagiEnum.eklenen

TRANSKRIPT = {
    "sozlesme_surumu": "1.1", "parser_surumu": "transkript-0.2.9", "belge_turu": "transkript",
    "ayrisma_durumu": "kismi", "hata_kodu": None,
    "uyarilar": [
        {"kod": "yerel_kredi_bulunamadi", "mesaj": "Kredi yok.", "ders_kodu": "MAT101", "alan": "yerel_kredi",
         "sayfa": 1},
        {"kod": "ders_satiri_atlandi", "mesaj": "1. sayfanın 8. satırı atlandı.", "ders_kodu": None, "alan": None,
         "sayfa": 1},
    ],
    "kurum": "Örnek Üniversitesi", "bolum": None, "kurum_kaniti": None, "bolum_kaniti": None,
    "mevcut_agno": 3.1, "agno_kaniti": None,
    "dersler": [
        {"ders_kodu": "MAT101", "ders_adi": "Matematik I", "yerel_kredi": None, "akts": 6.0, "guven_skoru": 0.7,
         "not": "BA", "donem": "2022-2023 Güz", "kanit": {"sayfa": 1, "metin": "MAT101 Matematik I 6 BA"}},
        {"ders_kodu": "FIZ101", "ders_adi": "Fizik I", "yerel_kredi": 3, "akts": 5.0, "guven_skoru": 0.95,
         "not": "CB", "donem": "2022-2023 Güz", "kanit": None},
    ],
}

PAKET = {
    "sozlesme_surumu": "1.1", "parser_surumu": "ders-paketi-0.2.0", "belge_turu": "ders_bilgi_paketi",
    "ayrisma_durumu": "tamamlandi", "hata_kodu": None, "uyarilar": [],
    "kurum": None, "bolum": None, "kurum_kaniti": None, "bolum_kaniti": None,
    "dersler": [
        {"ders_kodu": "BM101", "ders_adi": "Programlamaya Giriş", "yerel_kredi": 4, "akts": 6.0,
         "guven_skoru": 0.9, "ders_aciklamasi": "Algoritma ve temel programlama.",
         "haftalik_konular": ["Değişkenler", "Döngüler"], "ogrenme_ciktilari": None,
         "alan_kanitlari": {"ders_kodu": None, "ders_adi": None, "yerel_kredi": None, "akts": None,
                            "ders_aciklamasi": None, "haftalik_konular": None, "ogrenme_ciktilari": None}},
    ],
}


def _k(tur, surum_no=1, id=None, **kw):
    """Düzeltme kaydı yerine geçen basit nesne (ParserDuzeltme ile aynı alanlar)."""
    degerler = dict(ders_kaynagi=None, ders_sirasi=None, uyari_sirasi=None, alan=None, yeni_deger=None)
    degerler.update(kw)
    return SimpleNamespace(tur=tur, surum_no=surum_no, id=id, **degerler)


def _alan(sira, alan, deger, surum_no=1, id=None, kaynak=HAM):
    return _k(T.alan_duzeltme, surum_no, id, ders_kaynagi=kaynak, ders_sirasi=sira, alan=alan, yeni_deger=deger)


def _ekle(deger, surum_no=1, id=None):
    return _k(T.ders_ekleme, surum_no, id, ders_kaynagi=EKLENEN, yeni_deger=deger)


# ── Ham görünüm ─────────────────────────────────────────────────────────────────

def test_duzeltme_yoksa_gorunum_ham_degerlerdir():
    g = gorunum_olustur(TRANSKRIPT)
    assert g.belge_turu == "transkript" and g.duzeltme_surumu == 0
    assert [d.ders_sirasi for d in g.ham_dersler] == [0, 1] and g.eklenen_dersler == []
    d = g.ham_dersler[0]
    assert d.degerler == {"ders_kodu": "MAT101", "ders_adi": "Matematik I", "yerel_kredi": None, "not": "BA",
                          "donem": "2022-2023 Güz"}
    assert set(d.alan_kaynaklari.values()) == {PARSER} and d.duzeltme_idleri == {}
    assert not d.ders_degil and d.ham is TRANSKRIPT["dersler"][0]
    assert [u.acik for u in g.uyarilar] == [True, True]


@pytest.mark.parametrize("cikti, alanlar", [
    (TRANSKRIPT, ("ders_kodu", "ders_adi", "yerel_kredi", "not", "donem")),
    (PAKET, ("ders_kodu", "ders_adi", "yerel_kredi", "ders_aciklamasi", "haftalik_konular", "ogrenme_ciktilari")),
])
def test_gorunum_belge_turunun_alanlarini_icerir(cikti, alanlar):
    g = gorunum_olustur(cikti)
    assert tuple(g.alanlar) == alanlar and tuple(g.dersler[0].degerler) == alanlar


def test_akts_ve_guven_skoru_gosterilir_ama_degerlere_girmez():
    d = gorunum_olustur(TRANSKRIPT).ham_dersler[0]
    assert "akts" not in d.degerler and "guven_skoru" not in d.degerler
    s = d.sozluk()
    assert s["akts"] == 6.0 and s["guven_skoru"] == 0.7


def test_basarisiz_ciktida_ders_yok_uyarilar_gorunur():
    cikti = dict(TRANSKRIPT, ayrisma_durumu="basarisiz", hata_kodu="belge_turu_uyumsuz", dersler=[])
    g = gorunum_olustur(cikti)
    assert g.dersler == [] and len(g.uyarilar) == 2


@pytest.mark.parametrize("cikti", [None, [], {"belge_turu": "pasaport", "dersler": []}, {"dersler": []}])
def test_gecersiz_ham_cikti_reddedilir(cikti):
    with pytest.raises(GorunumHatasi):
        gorunum_olustur(cikti)


def test_ham_cikti_degismez():
    once = copy.deepcopy(TRANSKRIPT)
    g = gorunum_olustur(TRANSKRIPT, [
        _alan(0, "yerel_kredi", 4, id=1), _ekle({"ders_adi": "Yeni"}, id=2),
        _k(T.ders_degil, id=3, ders_kaynagi=HAM, ders_sirasi=1), _k(T.uyari_kapatma, id=4, uyari_sirasi=0),
    ])
    g.ham_dersler[0].degerler["ders_adi"] = "değiştirildi"
    assert TRANSKRIPT == once


# ── Alan düzeltme ───────────────────────────────────────────────────────────────

def test_alan_duzeltme_degeri_ve_kaynagi_degistirir():
    g = gorunum_olustur(TRANSKRIPT, [_alan(0, "yerel_kredi", 4, id=7)])
    d = g.ham_dersler[0]
    assert d.degerler["yerel_kredi"] == 4 and d.alan_kaynaklari["yerel_kredi"] == OGRETIM_ELEMANI
    assert d.duzeltme_idleri == {"yerel_kredi": 7}
    assert d.alan_kaynaklari["ders_adi"] == PARSER
    assert g.duzeltme_surumu == 1


def test_son_duzeltme_gecerlidir_verilis_sirasi_onemsizdir():
    kayitlar = [_alan(0, "not", "AA", surum_no=3, id=9), _alan(0, "not", "BB", surum_no=1, id=2),
                _alan(0, "not", "CB", surum_no=3, id=5)]
    g = gorunum_olustur(TRANSKRIPT, kayitlar)
    assert g.guncel_deger(HAM, 0, "not") == "AA" and g.ham_dersler[0].duzeltme_idleri["not"] == 9
    assert g.duzeltme_surumu == 3


def test_alan_null_yapilabilir_ve_kaynak_ogretim_elemani_olur():
    g = gorunum_olustur(TRANSKRIPT, [_alan(1, "donem", None)])
    d = g.ham_dersler[1]
    assert d.degerler["donem"] is None and d.alan_kaynaklari["donem"] == OGRETIM_ELEMANI


def test_guncel_deger_ham_veya_son_duzeltmedir():
    g = gorunum_olustur(TRANSKRIPT)
    assert g.guncel_deger(HAM, 0, "yerel_kredi") is None
    g.uygula(_alan(0, "yerel_kredi", 5))
    assert g.guncel_deger("ham", 0, "yerel_kredi") == 5


@pytest.mark.parametrize("cikti, alan", [
    (TRANSKRIPT, "ders_aciklamasi"), (TRANSKRIPT, "haftalik_konular"), (PAKET, "not"), (PAKET, "donem"),
    (TRANSKRIPT, "akts"), (TRANSKRIPT, "guven_skoru"), (TRANSKRIPT, "kanit"), (TRANSKRIPT, "bilinmeyen"),
])
def test_belge_turune_ait_olmayan_alan_duzeltilemez(cikti, alan):
    with pytest.raises(GorunumHatasi) as h:
        gorunum_olustur(cikti, [_alan(0, alan, "x")])
    assert h.value.kod == "alan_gecersiz"
    with pytest.raises(GorunumHatasi):
        gorunum_olustur(cikti).guncel_deger(HAM, 0, alan)


@pytest.mark.parametrize("kaynak, sira", [(HAM, 2), (HAM, -1), (HAM, True), (HAM, "0"), (HAM, None),
                                          (EKLENEN, 0), ("baska", 0)])
def test_olmayan_derse_duzeltme_reddedilir(kaynak, sira):
    with pytest.raises(GorunumHatasi) as h:
        gorunum_olustur(TRANSKRIPT, [_alan(sira, "not", "AA", kaynak=kaynak)])
    assert h.value.kod in ("ders_bulunamadi", "ders_kaynagi_gecersiz")


# ── Ders ekleme ─────────────────────────────────────────────────────────────────

def test_eklenen_dersler_sifirdan_ve_kaydetmeler_boyunca_numaralanir():
    g = gorunum_olustur(TRANSKRIPT, [
        _ekle({"ders_kodu": "KIM101"}, surum_no=2, id=11), _ekle({"ders_adi": "Tarih"}, surum_no=1, id=3),
        _ekle({"ders_kodu": "BIO101", "yerel_kredi": 2}, surum_no=2, id=12),
    ])
    assert [(d.ders_sirasi, d.degerler["ders_kodu"] or d.degerler["ders_adi"]) for d in g.eklenen_dersler] == [
        (0, "Tarih"), (1, "KIM101"), (2, "BIO101")]
    assert [d.ekleme_duzeltme_id for d in g.eklenen_dersler] == [3, 11, 12]
    assert [d.ders_kaynagi for d in g.dersler] == ["ham", "ham", "eklenen", "eklenen", "eklenen"]


def test_eklenen_dersin_eksik_alanlari_null_ve_kaynagi_ogretim_elemani():
    d = gorunum_olustur(TRANSKRIPT, [_ekle({"ders_adi": "Tarih", "yerel_kredi": 2})]).eklenen_dersler[0]
    assert d.degerler == {"ders_kodu": None, "ders_adi": "Tarih", "yerel_kredi": 2, "not": None, "donem": None}
    assert set(d.alan_kaynaklari.values()) == {OGRETIM_ELEMANI} and d.ham is None
    assert d.sozluk()["akts"] is None


def test_eklenen_derse_sonraki_kaydetmede_alan_duzeltme():
    g = gorunum_olustur(TRANSKRIPT, [_ekle({"ders_adi": "Tarih"}, surum_no=1, id=1),
                                     _alan(0, "not", "AA", surum_no=2, id=2, kaynak=EKLENEN)])
    d = g.ders(EKLENEN, 0)
    assert d.degerler["not"] == "AA" and d.duzeltme_idleri == {"not": 2}


def test_ayni_kaydetmede_eklenen_derse_duzeltme_kayitsiz_kayitlarla_sirayi_korur():
    """Servis kaydetmeden önce denetler: kimliksiz kayıtlar verildiği sırayla uygulanır."""
    g = gorunum_olustur(TRANSKRIPT, [_ekle({"ders_adi": "Tarih"}, id=1, surum_no=1)])
    for kayit in [_ekle({"ders_adi": "Coğrafya"}, surum_no=2), _alan(1, "yerel_kredi", 3, surum_no=2, kaynak=EKLENEN)]:
        g.uygula(kayit)
    assert g.ders(EKLENEN, 1).degerler == {"ders_kodu": None, "ders_adi": "Coğrafya", "yerel_kredi": 3,
                                           "not": None, "donem": None}
    ayni = gorunum_olustur(TRANSKRIPT, [_ekle({"ders_adi": "A"}, surum_no=1),
                                        _alan(0, "not", "AA", surum_no=1, kaynak=EKLENEN)])
    assert ayni.ders(EKLENEN, 0).degerler["not"] == "AA"


@pytest.mark.parametrize("kayit, kod", [
    (_ekle({"ders_adi": "X", "akts": 5}), "alan_gecersiz"),
    (_ekle({"ders_adi": "X", "ders_aciklamasi": "metin"}), "alan_gecersiz"),
    (_ekle(["ders_adi"]), "ders_ekleme_gecersiz"),
    (_ekle(None), "ders_ekleme_gecersiz"),
    (_k(T.ders_ekleme, ders_kaynagi=HAM, yeni_deger={"ders_adi": "X"}), "ders_kaynagi_gecersiz"),
])
def test_gecersiz_ders_ekleme_reddedilir(kayit, kod):
    with pytest.raises(GorunumHatasi) as h:
        gorunum_olustur(TRANSKRIPT, [kayit])
    assert h.value.kod == kod


def test_kod_ve_ad_bosaltilan_ders_k3_kosulunu_saglamaz():
    g = gorunum_olustur(TRANSKRIPT, [_alan(0, "ders_kodu", None), _alan(0, "ders_adi", None, id=2)])
    assert not g.ham_dersler[0].kod_veya_ad_var and g.ham_dersler[1].kod_veya_ad_var


# ── Ders değil ──────────────────────────────────────────────────────────────────

def test_ders_degil_dersi_silmez_ve_siralari_kaydirmaz():
    g = gorunum_olustur(TRANSKRIPT, [
        _ekle({"ders_adi": "A"}, id=1), _ekle({"ders_adi": "B"}, id=2),
        _k(T.ders_degil, id=3, ders_kaynagi=HAM, ders_sirasi=0),
        _k(T.ders_degil, id=4, ders_kaynagi=EKLENEN, ders_sirasi=0),
        _alan(1, "not", "AA", id=5, kaynak=EKLENEN),
    ])
    assert len(g.dersler) == 4
    assert [(d.ders_kaynagi, d.ders_sirasi) for d in g.etkin_dersler] == [("ham", 1), ("eklenen", 1)]
    assert g.ders(EKLENEN, 1).degerler["ders_adi"] == "B" and g.ders(EKLENEN, 1).degerler["not"] == "AA"
    assert g.ders(HAM, 0).ders_degil_duzeltme_id == 3


def test_ayni_ders_iki_kez_ders_degil_yapilamaz():
    with pytest.raises(GorunumHatasi) as h:
        gorunum_olustur(TRANSKRIPT, [_k(T.ders_degil, id=1, ders_kaynagi=HAM, ders_sirasi=0),
                                     _k(T.ders_degil, id=2, ders_kaynagi=HAM, ders_sirasi=0)])
    assert h.value.kod == "zaten_ders_degil"


def test_ders_degil_geri_alinir_ve_siralar_kaymaz():
    g = gorunum_olustur(TRANSKRIPT, [
        _k(T.ders_degil, surum_no=1, id=1, ders_kaynagi=HAM, ders_sirasi=0),
        _k(T.ders_degil_geri_al, surum_no=2, id=2, ders_kaynagi=HAM, ders_sirasi=0),
    ])
    d = g.ders(HAM, 0)
    assert d.ders_degil is False and d.ders_degil_duzeltme_id is None
    assert len(g.dersler) == 2 and len(g.etkin_dersler) == 2 and g.duzeltme_surumu == 2


def test_geri_alinan_ders_yeniden_ders_degil_yapilabilir():
    g = gorunum_olustur(TRANSKRIPT, [
        _k(T.ders_degil, surum_no=1, id=1, ders_kaynagi=HAM, ders_sirasi=0),
        _k(T.ders_degil_geri_al, surum_no=2, id=2, ders_kaynagi=HAM, ders_sirasi=0),
        _k(T.ders_degil, surum_no=3, id=3, ders_kaynagi=HAM, ders_sirasi=0),
    ])
    assert g.ders(HAM, 0).ders_degil is True and g.ders(HAM, 0).ders_degil_duzeltme_id == 3


def test_eklenen_dersin_ders_degil_isareti_geri_alinir():
    g = gorunum_olustur(TRANSKRIPT, [
        _ekle({"ders_adi": "A"}, id=1), _k(T.ders_degil, id=2, ders_kaynagi=EKLENEN, ders_sirasi=0),
        _k(T.ders_degil_geri_al, id=3, ders_kaynagi=EKLENEN, ders_sirasi=0),
    ])
    assert g.ders(EKLENEN, 0).ders_degil is False


@pytest.mark.parametrize("kayitlar", [
    [_k(T.ders_degil_geri_al, id=1, ders_kaynagi=HAM, ders_sirasi=0)],          # hiç işaretlenmemiş
    [_k(T.ders_degil, id=1, ders_kaynagi=HAM, ders_sirasi=0),
     _k(T.ders_degil_geri_al, id=2, ders_kaynagi=HAM, ders_sirasi=0),
     _k(T.ders_degil_geri_al, id=3, ders_kaynagi=HAM, ders_sirasi=0)],          # iki kez geri alma
    [_k(T.ders_degil, id=1, ders_kaynagi=HAM, ders_sirasi=0),
     _k(T.ders_degil_geri_al, id=2, ders_kaynagi=HAM, ders_sirasi=1)],          # başka ders
])
def test_isaretli_olmayan_dersin_geri_alinmasi_reddedilir(kayitlar):
    with pytest.raises(GorunumHatasi) as h:
        gorunum_olustur(TRANSKRIPT, kayitlar)
    assert h.value.kod == "ders_degil_isaretlemesi_yok"


def test_olmayan_derste_geri_alma_ders_bulunamadi():
    with pytest.raises(GorunumHatasi) as h:
        gorunum_olustur(TRANSKRIPT, [_k(T.ders_degil_geri_al, ders_kaynagi=HAM, ders_sirasi=9)])
    assert h.value.kod == "ders_bulunamadi"


def test_olmayan_ders_ders_degil_yapilamaz():
    with pytest.raises(GorunumHatasi):
        gorunum_olustur(TRANSKRIPT, [_k(T.ders_degil, ders_kaynagi=HAM, ders_sirasi=5)])


# ── Uyarılar ────────────────────────────────────────────────────────────────────

def test_uyari_kapatilir_ve_yeniden_acilir():
    g = gorunum_olustur(TRANSKRIPT, [_k(T.uyari_kapatma, surum_no=1, id=1, uyari_sirasi=1)])
    assert [u.acik for u in g.uyarilar] == [True, False] and g.uyarilar[1].son_duzeltme_id == 1
    assert [u.uyari_sirasi for u in g.acik_uyarilar] == [0]
    g = gorunum_olustur(TRANSKRIPT, [_k(T.uyari_kapatma, surum_no=1, id=1, uyari_sirasi=1),
                                     _k(T.uyari_acma, surum_no=2, id=2, uyari_sirasi=1)])
    assert g.uyarilar[1].acik and g.uyarilar[1].son_duzeltme_id == 2


@pytest.mark.parametrize("kayitlar, kod", [
    ([_k(T.uyari_acma, uyari_sirasi=0)], "uyari_zaten_acik"),
    ([_k(T.uyari_kapatma, id=1, uyari_sirasi=0), _k(T.uyari_kapatma, id=2, uyari_sirasi=0)], "uyari_zaten_kapali"),
    ([_k(T.uyari_kapatma, uyari_sirasi=2)], "uyari_bulunamadi"),
    ([_k(T.uyari_kapatma, uyari_sirasi=-1)], "uyari_bulunamadi"),
    ([_k(T.uyari_kapatma, uyari_sirasi=None)], "uyari_bulunamadi"),
    ([_k("bilinmeyen_tur")], "tur_gecersiz"),
])
def test_gecersiz_uyari_islemleri_reddedilir(kayitlar, kod):
    with pytest.raises(GorunumHatasi) as h:
        gorunum_olustur(TRANSKRIPT, kayitlar)
    assert h.value.kod == kod


def test_uyari_sozlugu_ham_alanlari_ve_durumu_icerir():
    s = gorunum_olustur(TRANSKRIPT).uyarilar[0].sozluk()
    assert s == {"uyari_sirasi": 0, "kod": "yerel_kredi_bulunamadi", "mesaj": "Kredi yok.", "ders_kodu": "MAT101",
                 "alan": "yerel_kredi", "sayfa": 1, "acik": True, "son_duzeltme_id": None}


# ── Sürüm ───────────────────────────────────────────────────────────────────────

def test_surum_verilirse_yalnizca_o_surume_kadar_uygulanir():
    kayitlar = [_alan(0, "not", "AA", surum_no=1, id=1), _alan(0, "not", "BB", surum_no=2, id=2),
                _ekle({"ders_adi": "X"}, surum_no=3, id=3)]
    g1 = gorunum_olustur(TRANSKRIPT, kayitlar, surum=1)
    assert g1.guncel_deger(HAM, 0, "not") == "AA" and g1.eklenen_dersler == [] and g1.duzeltme_surumu == 1
    g0 = gorunum_olustur(TRANSKRIPT, kayitlar, surum=0)
    assert g0.guncel_deger(HAM, 0, "not") == "BA" and g0.duzeltme_surumu == 0
    assert gorunum_olustur(TRANSKRIPT, kayitlar).duzeltme_surumu == 3


# ── Sözleşme modelleriyle uyum ve JSON ──────────────────────────────────────────

def test_parser_sozlesme_ciktisi_dogrudan_kullanilabilir():
    transkript = TranskriptCiktisi(
        parser_surumu="transkript-0.2.9", ayrisma_durumu=AyrismaDurumu.kismi,
        uyarilar=[Uyari(kod=UyariKodu.not_bulunamadi, mesaj="Not yok.", ders_kodu="MAT101")],
        dersler=[TranskriptDersi(ders_kodu="MAT101", ders_adi="Matematik", yerel_kredi=4, guven_skoru=0.8,
                                 kanit=Kanit(sayfa=1, metin="MAT101 Matematik 4"))],
    ).sozlesme_json()
    g = gorunum_olustur(transkript, [_alan(0, "not", "AA")])
    assert g.ham_dersler[0].degerler["not"] == "AA" and g.uyarilar[0].uyari["kod"] == "not_bulunamadi"
    paket = DersPaketiCiktisi(
        parser_surumu="ders-paketi-0.2.0", ayrisma_durumu=AyrismaDurumu.tamamlandi,
        dersler=[DersPaketiDersi(ders_kodu="BM101", ders_adi="Programlama", guven_skoru=0.9,
                                 haftalik_konular=["Giriş"], alan_kanitlari=AlanKanitlari())],
    ).sozlesme_json()
    assert gorunum_olustur(paket).ham_dersler[0].degerler["haftalik_konular"] == ["Giriş"]


def test_gorunum_sozlugu_json_a_cevrilebilir():
    g = gorunum_olustur(TRANSKRIPT, [_ekle({"ders_adi": "Tarih"}, id=1), _alan(0, "yerel_kredi", 4, id=2),
                                     _k(T.uyari_kapatma, id=3, uyari_sirasi=0)])
    s = json.loads(json.dumps(g.sozluk(), ensure_ascii=False))
    assert s["belge_turu"] == "transkript" and s["duzeltme_surumu"] == 1
    assert [(d["ders_kaynagi"], d["ders_sirasi"]) for d in s["dersler"]] == [("ham", 0), ("ham", 1), ("eklenen", 0)]
    assert s["dersler"][0]["degerler"]["yerel_kredi"] == 4 and s["uyarilar"][0]["acik"] is False


def test_belge_alanlari_veritabaninda_duzeltilebilir_alanlarin_alt_kumesidir():
    for alanlar in BELGE_ALANLARI.values():
        assert set(alanlar) <= set(models.DUZELTILEBILIR_ALANLAR)


# ── Veritabanı (servis akışıyla kaydedilmiş düzeltmeler) ────────────────────────

def _kullanici(db, email):
    return db.query(User).filter(User.email == email).one()


def _analiz(db, cikti=TRANSKRIPT, bitir=True, tur=DosyaTurEnum.transkript):
    hoca = _kullanici(db, "hoca@ksu.edu.tr")
    p = Petition(ogrenci_id=_kullanici(db, "ogrenci@ksu.edu.tr").id, geldigi_universite="U", geldigi_bolum="B",
                 gelis_turu=models.GelisTuruEnum.yatay_gecis)
    db.add(p)
    db.flush()
    belge = Document(petition_id=p.id, tur=tur, dosya_adi="t.pdf", dosya_yolu="petitions/x/0.pdf")
    db.add(belge)
    db.flush()
    surum = DocumentVersion(document_id=belge.id, surum_no=1, dosya_adi="t.pdf", dosya_yolu="petitions/x/1.pdf",
                            sha256="a" * 64, boyut_bayt=10)
    db.add(surum)
    db.flush()
    a = servis.analiz_olustur(db, surum.id, hoca)
    servis.analizi_baslat(db, a)
    if bitir:
        servis.analizi_basarili_bitir(db, a, cikti=cikti, belge_turu=cikti["belge_turu"],
                                      parser_surumu=cikti["parser_surumu"], sozlesme_surumu="1.1",
                                      ayrisma_durumu=AyrismaDurumuEnum(cikti["ayrisma_durumu"]))
    db.commit()
    return a, hoca


def _girdi(tur, **kw):
    return servis.DuzeltmeGirdisi(tur=tur, **kw)


def test_veritabanindaki_duzeltmelerle_gorunum(db_session):
    a, hoca = _analiz(db_session)
    servis.duzeltmeleri_kaydet(db_session, a.id, 0, [
        _girdi(T.alan_duzeltme, ders_kaynagi=HAM, ders_sirasi=0, alan="yerel_kredi", eski_deger=None, yeni_deger=4),
        _girdi(T.ders_ekleme, ders_kaynagi=EKLENEN, yeni_deger={"ders_adi": "Tarih", "yerel_kredi": 2}),
        _girdi(T.uyari_kapatma, uyari_sirasi=0),
    ], hoca)
    servis.duzeltmeleri_kaydet(db_session, a.id, 1, [
        _girdi(T.alan_duzeltme, ders_kaynagi=EKLENEN, ders_sirasi=0, alan="not", yeni_deger="AA"),
        _girdi(T.ders_degil, ders_kaynagi=HAM, ders_sirasi=1),
    ], hoca)
    db_session.commit()

    g = analiz_gorunumu(db_session, a.id)
    assert g.duzeltme_surumu == 2
    assert g.guncel_deger(HAM, 0, "yerel_kredi") == 4 and g.ham_dersler[0].duzeltme_idleri["yerel_kredi"]
    assert g.ders(EKLENEN, 0).degerler["not"] == "AA" and g.ders(EKLENEN, 0).ekleme_duzeltme_id
    assert [(d.ders_kaynagi, d.ders_sirasi) for d in g.etkin_dersler] == [("ham", 0), ("eklenen", 0)]
    assert [u.acik for u in g.uyarilar] == [False, True]

    g1 = analiz_gorunumu(db_session, a.id, surum=1)
    assert g1.duzeltme_surumu == 1 and g1.ders(EKLENEN, 0).degerler["not"] is None
    assert not g1.ham_dersler[1].ders_degil
    g0 = analiz_gorunumu(db_session, a.id, surum=0)
    assert g0.guncel_deger(HAM, 0, "yerel_kredi") is None and g0.eklenen_dersler == []


def test_ders_paketi_analizinin_gorunumu(db_session):
    a, hoca = _analiz(db_session, cikti=PAKET, tur=DosyaTurEnum.hedef_ders_icerigi)
    servis.duzeltmeleri_kaydet(db_session, a.id, 0, [
        _girdi(T.alan_duzeltme, ders_kaynagi=HAM, ders_sirasi=0, alan="ogrenme_ciktilari",
               yeni_deger=["Program yazar."]),
    ], hoca)
    db_session.commit()
    g = analiz_gorunumu(db_session, a.id)
    assert g.belge_turu == "ders_bilgi_paketi"
    assert g.guncel_deger(HAM, 0, "ogrenme_ciktilari") == ["Program yazar."]


@pytest.mark.parametrize("surum", [-1, 1, True, "0"])
def test_gecersiz_surum_reddedilir(db_session, surum):
    a, _ = _analiz(db_session)
    with pytest.raises(GorunumHatasi) as h:
        analiz_gorunumu(db_session, a.id, surum=surum)
    assert h.value.kod == "surum_gecersiz"


def test_ham_ciktisi_olmayan_analizin_gorunumu_yok(db_session):
    a, _ = _analiz(db_session, bitir=False)
    with pytest.raises(GorunumHatasi) as h:
        analiz_gorunumu(db_session, a.id)
    assert h.value.kod == "ham_cikti_yok"


def test_olmayan_analiz(db_session):
    with pytest.raises(GorunumHatasi) as h:
        analiz_gorunumu(db_session, 999)
    assert h.value.kod == "analiz_bulunamadi"
