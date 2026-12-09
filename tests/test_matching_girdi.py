"""Matching girdisi: onay ve girdi kontrolleri (T22, T30–T35, T55–T56) ve Parser çıktısının dönüştürülmesi.

Parser çıktıları elle kurulur (`TranskriptCiktisi.model_validate`); veritabanı, PDF veya ağ kullanılmaz.
Bu dosyadaki yardımcılar `test_matching_eslestirme.py` tarafından da kullanılır.
"""

import pytest

from app.agents.matching import GirdiHatasi, girdi_olustur
from app.agents.matching.sozlesme import GirdiBelgesi, KaynakDers
from app.agents.parser.sozlesme import DersPaketiCiktisi, TranskriptCiktisi

TRANSKRIPT_ID, KAYNAK_PAKET_ID, HEDEF_PAKET_ID = 10, 20, 30


# ── Yardımcılar ────────────────────────────────────────────────────────────────

def t_ders(kod="BLM101", ad="Programlamaya Giriş", kredi=4, **alanlar):
    veri = {"ders_kodu": kod, "ders_adi": ad, "yerel_kredi": kredi, "akts": 6.0, "not": "BB",
            "donem": "2023-2024 Güz", "kanit": {"sayfa": 1, "metin": f"{kod} {ad} {kredi} BB"}, "guven_skoru": 0.95}
    veri.update(alanlar)
    return veri


def transkript(dersler=None, uyarilar=None, **alanlar):
    uyarilar = uyarilar or []
    veri = {"parser_surumu": "transkript-0.2.9", "ayrisma_durumu": "kismi" if uyarilar else "tamamlandi",
            "uyarilar": uyarilar, "kurum": "Örnek Üniversitesi", "bolum": "Bilgisayar Mühendisliği",
            "mevcut_agno": 3.1, "dersler": dersler if dersler is not None else [t_ders()]}
    veri.update(alanlar)
    return TranskriptCiktisi.model_validate(veri)


def p_ders(kod="BIL101", ad="Programlamaya Giriş", kredi=4, aciklama="Temel programlama kavramları.",
           konular=("Değişkenler", "Döngüler"), ciktilar=("Algoritma yazar",), **alanlar):
    veri = {"ders_kodu": kod, "ders_adi": ad, "yerel_kredi": kredi, "akts": 5.0, "guven_skoru": 0.9,
            "ders_aciklamasi": aciklama,
            "haftalik_konular": list(konular) if konular is not None else None,
            "ogrenme_ciktilari": list(ciktilar) if ciktilar is not None else None,
            "alan_kanitlari": {"ders_aciklamasi": [{"sayfa": 1, "metin": "Dersin içeriği"}],
                               "akts": [{"sayfa": 1, "metin": "AKTS 5"}]}}
    veri.update(alanlar)
    return veri


def paket(dersler=None, uyarilar=None, **alanlar):
    uyarilar = uyarilar or []
    veri = {"parser_surumu": "ders-paketi-0.1.5", "ayrisma_durumu": "kismi" if uyarilar else "tamamlandi",
            "uyarilar": uyarilar, "dersler": dersler if dersler is not None else [p_ders()]}
    veri.update(alanlar)
    return DersPaketiCiktisi.model_validate(veri)


def belge(analiz_id, rol, **alanlar):
    veri = {"analiz_id": analiz_id, "belge_id": analiz_id + 100, "rol": rol,
            "parser_surumu": "transkript-0.2.9" if rol == "kaynak_transkript" else "ders-paketi-0.1.5",
            "sozlesme_surumu": "1.1", "onay_var": True, "onaylanan_duzeltme_surumu": 2, "guncel_duzeltme_surumu": 2,
            "kapatilmamis_engelleyici_uyarilar": [], "ayrisma_durumu": "tamamlandi"}
    veri.update(alanlar)
    return GirdiBelgesi.model_validate(veri)


def cift(pc_id=1, kaynak="BLM101", hedef="BIL101"):
    return {"petition_course_id": pc_id, "kaynak_ders_kodu": kaynak, "hedef_ders_kodu": hedef}


def belgeler(tr=None, hedef=None, kaynak_paket=None, tr_belge=None, hedef_belge=None, kaynak_paket_belge=None):
    """Varsayılan: onaylı transkript + onaylı hedef paket; kaynak paket yalnızca verilirse eklenir."""
    sonuc = [(tr_belge or belge(TRANSKRIPT_ID, "kaynak_transkript"), tr or transkript()),
             (hedef_belge or belge(HEDEF_PAKET_ID, "hedef_ders_paketi"), hedef or paket())]
    if kaynak_paket is not None:
        sonuc.append((kaynak_paket_belge or belge(KAYNAK_PAKET_ID, "kaynak_ders_paketi"), kaynak_paket))
    return sonuc


def olustur(ciftler=None, **belge_alanlari):
    return girdi_olustur(1, ciftler if ciftler is not None else [cift()], belgeler(**belge_alanlari))


def hata_kodu(**alanlar):
    with pytest.raises(GirdiHatasi) as hata:
        olustur(**alanlar)
    return hata.value.kod


# ── Girdi düzeyi kontroller ────────────────────────────────────────────────────

def test_gecerli_girdi():
    girdi = olustur()
    assert girdi.petition_id == 1 and len(girdi.ciftler) == 1
    assert [d.ders_kodu for d in girdi.kaynak_dersler] == ["BLM101"]
    assert [d.ders_kodu for d in girdi.hedef_dersler] == ["BIL101"]
    assert girdi.kaynak_kurum == "Örnek Üniversitesi" and girdi.mevcut_agno == 3.1
    assert [b.analiz_id for b in girdi.belgeler] == [TRANSKRIPT_ID, HEDEF_PAKET_ID]


def test_T22_onayli_hedef_paket_yok():
    with pytest.raises(GirdiHatasi) as hata:
        girdi_olustur(1, [cift()], [(belge(TRANSKRIPT_ID, "kaynak_transkript"), transkript())])
    assert hata.value.kod == "hedef_paket_yok"


def test_T30_kredi_uyusmazligi_onaylanmadi():
    kod = hata_kodu(tr=transkript([t_ders(kredi=4)]), kaynak_paket=paket([p_ders(kod="BLM101", kredi=3)]),
                    tr_belge=belge(TRANSKRIPT_ID, "kaynak_transkript", onay_var=False, onaylanan_duzeltme_surumu=None))
    assert kod == "onay_gecersiz"


def test_T31_hoca_transkript_kredisini_onayladi():
    girdi = olustur(tr=transkript([t_ders(kredi=4)]), kaynak_paket=paket([p_ders(kod="BLM101", kredi=3)]))
    ders = girdi.kaynak_dersler[0]
    assert ders.yerel_kredi == 4  # Paketteki 3 hiçbir hesaba girmez (M6)
    assert ders.ders_paketi_ref.analiz_id == KAYNAK_PAKET_ID
    assert ders.alan_kaynaklari["yerel_kredi"] == "parser"


def test_T32_hoca_krediyi_duzeltti():
    # Onaylı (birleştirilmiş) transkriptte kredi 3; hangi alanın düzeltildiğini API bildirir
    tr = transkript([t_ders(kredi=3)])
    girdi = girdi_olustur(1, [cift()], belgeler(tr=tr, kaynak_paket=paket([p_ders(kod="BLM101", kredi=3)])),
                          alan_kaynaklari={(TRANSKRIPT_ID, 0): {"yerel_kredi": "ogretim_elemani"}})
    ders = girdi.kaynak_dersler[0]
    assert ders.yerel_kredi == 3
    assert ders.alan_kaynaklari["yerel_kredi"] == "ogretim_elemani"
    assert ders.alan_kaynaklari["ders_adi"] == "parser"


def test_T33_onaydan_sonra_transkriptte_duzeltme():
    kod = hata_kodu(tr_belge=belge(TRANSKRIPT_ID, "kaynak_transkript", onaylanan_duzeltme_surumu=1,
                                   guncel_duzeltme_surumu=2))
    assert kod == "onay_gecersiz"


def test_T34_hedef_paket_onaylanmamis():
    kod = hata_kodu(hedef_belge=belge(HEDEF_PAKET_ID, "hedef_ders_paketi", onay_var=False,
                                      onaylanan_duzeltme_surumu=None))
    assert kod == "onay_gecersiz"


def test_T35_hedef_paket_onaydan_sonra_duzeltildi():
    kod = hata_kodu(hedef_belge=belge(HEDEF_PAKET_ID, "hedef_ders_paketi", onaylanan_duzeltme_surumu=1,
                                      guncel_duzeltme_surumu=2))
    assert kod == "onay_gecersiz"


def test_kaynak_paket_onaylanmamis():
    kod = hata_kodu(kaynak_paket=paket([p_ders(kod="BLM101")]),
                    kaynak_paket_belge=belge(KAYNAK_PAKET_ID, "kaynak_ders_paketi", onay_var=False))
    assert kod == "onay_gecersiz"


@pytest.mark.parametrize("alanlar", [
    {"kapatilmamis_engelleyici_uyarilar": ["ders_satiri_atlandi"]},
    {"ayrisma_durumu": "basarisiz"},
    {"onay_var": True, "onaylanan_duzeltme_surumu": None},
], ids=["engelleyici_uyari_acik", "ayrisma_basarisiz", "onay_surumu_yok"])
def test_onay_formulu(alanlar):
    kod = hata_kodu(tr_belge=belge(TRANSKRIPT_ID, "kaynak_transkript", **alanlar))
    assert kod == "onay_gecersiz"


def test_kaynak_transkript_hic_yok_veya_birden_fazla():
    hedef = (belge(HEDEF_PAKET_ID, "hedef_ders_paketi"), paket())
    with pytest.raises(GirdiHatasi) as hata:
        girdi_olustur(1, [cift()], [hedef])
    assert hata.value.kod == "onay_gecersiz"
    iki = [(belge(1, "kaynak_transkript"), transkript()), (belge(2, "kaynak_transkript"), transkript()), hedef]
    with pytest.raises(GirdiHatasi) as hata:
        girdi_olustur(1, [cift()], iki)
    assert hata.value.kod == "onay_gecersiz"


def test_T55_parser_sozlesme_surumu_desteklenmiyor():
    kod = hata_kodu(tr_belge=belge(TRANSKRIPT_ID, "kaynak_transkript", sozlesme_surumu="1.0"))
    assert kod == "sozlesme_surumu_desteklenmiyor"


def test_T56_dilekcede_cift_yok():
    assert hata_kodu(ciftler=[]) == "cift_yok"


def test_rol_ile_cikti_turu_uyusmazsa_value_error():
    with pytest.raises(ValueError):
        girdi_olustur(1, [cift()], [(belge(TRANSKRIPT_ID, "kaynak_transkript"), paket()),
                                    (belge(HEDEF_PAKET_ID, "hedef_ders_paketi"), paket())])
    with pytest.raises(ValueError):
        girdi_olustur(1, [cift()], [(belge(TRANSKRIPT_ID, "kaynak_transkript"), transkript()),
                                    (belge(HEDEF_PAKET_ID, "hedef_ders_paketi"), transkript())])


def test_ayni_analiz_iki_kez_verilirse_value_error():
    with pytest.raises(ValueError):
        girdi_olustur(1, [cift()], [(belge(TRANSKRIPT_ID, "kaynak_transkript"), transkript()),
                                    (belge(TRANSKRIPT_ID, "hedef_ders_paketi"), paket())])


# ── Parser çıktısının dönüştürülmesi ──────────────────────────────────────────

def test_akts_ve_guven_skoru_tasinmaz():
    girdi = olustur(kaynak_paket=paket([p_ders(kod="BLM101")]))
    for ders in girdi.kaynak_dersler + girdi.hedef_dersler:
        json = ders.sozlesme_json()
        assert "akts" not in json and "guven_skoru" not in json
    assert "akts" not in girdi.kaynak_dersler[0].kanitlar


def test_degerler_olduğu_gibi_tasinir():
    tr = transkript([t_ders(kod="BLM101", ad="programlamaya  giriş", kredi=None, **{"not": "XY"}, donem=None)])
    ders = olustur(tr=tr).kaynak_dersler[0]
    assert ders.ders_adi == "programlamaya  giriş"  # yeniden normalleştirilmez
    assert ders.yerel_kredi is None and ders.donem is None and ders.not_ == "XY"


def test_kaynak_paket_ayni_kodla_birlestirilir():
    kaynak_paket = paket([p_ders(kod="MAT101", ad="Matematik"),
                          p_ders(kod="BLM101", ad="Programlama", aciklama="Açıklama", konular=None, ciktilar=["Ç1"])])
    ders = olustur(kaynak_paket=kaynak_paket).kaynak_dersler[0]
    assert ders.ders_paketi_ref.ders_sirasi == 1
    assert ders.ders_aciklamasi == "Açıklama"
    assert ders.haftalik_konular is None  # null [] yapılmaz
    assert ders.ogrenme_ciktilari == ["Ç1"]
    assert ders.ders_adi == "Programlamaya Giriş"  # ad transkriptten gelir


def test_kaynak_pakette_ayni_kodlu_birden_fazla_ders_icerik_alinmaz():
    kaynak_paket = paket([p_ders(kod="BLM101"), p_ders(kod="BLM101", ad="Başka")])
    ders = olustur(kaynak_paket=kaynak_paket).kaynak_dersler[0]
    assert ders.ders_paketi_ref is None and ders.ders_aciklamasi is None


def test_kodsuz_transkript_dersinde_birlestirme_yapilmaz():
    tr = transkript([t_ders(kod=None, ad="Programlamaya Giriş")])
    ders = olustur(tr=tr, kaynak_paket=paket([p_ders(kod="BLM101", ad="Programlamaya Giriş")])).kaynak_dersler[0]
    assert ders.ders_paketi_ref is None


def test_hedef_dersler_birden_fazla_paketten_sirayla():
    ikinci = (belge(31, "hedef_ders_paketi"), paket([p_ders(kod="BIL102"), p_ders(kod="BIL103")]))
    girdi = girdi_olustur(1, [cift()], belgeler() + [ikinci])
    assert [(d.hedef_ders_ref.analiz_id, d.hedef_ders_ref.ders_sirasi, d.ders_kodu) for d in girdi.hedef_dersler] == [
        (HEDEF_PAKET_ID, 0, "BIL101"), (31, 0, "BIL102"), (31, 1, "BIL103")]


def test_acik_uyarilar_ders_kodu_eslesenler_olduğu_gibi():
    uyarilar = [{"kod": "not_bulunamadi", "mesaj": "Not yok", "ders_kodu": "BLM101", "alan": "not"},
                {"kod": "kurum_bulunamadi", "mesaj": "Kurum yok"},
                {"kod": "ondalikli_kredi", "mesaj": "Kredi", "ders_kodu": "MAT101"}]
    tr = transkript([t_ders(), t_ders(kod="MAT101", ad="Matematik")], uyarilar=uyarilar)
    paket_uyarilari = [{"kod": "haftalik_konular_bulunamadi", "mesaj": "Konu yok", "ders_kodu": "BLM101"}]
    girdi = olustur(tr=tr, kaynak_paket=paket([p_ders(kod="BLM101", konular=None)], uyarilar=paket_uyarilari))
    assert girdi.kaynak_dersler[0].acik_uyarilar == ["not_bulunamadi", "haftalik_konular_bulunamadi"]
    assert girdi.kaynak_dersler[1].acik_uyarilar == ["ondalikli_kredi"]


def test_kanitlar_transkript_satiri_dolu_alanlara_yazilir():
    tr = transkript([t_ders(donem=None)])
    ders = olustur(tr=tr, kaynak_paket=paket([p_ders(kod="BLM101")])).kaynak_dersler[0]
    assert set(ders.kanitlar) == {"ders_kodu", "ders_adi", "yerel_kredi", "not", "ders_aciklamasi"}
    assert ders.kanitlar["yerel_kredi"][0].metin.startswith("BLM101")


def test_transkript_kaniti_null_ise_kanit_yazilmaz():
    ders = olustur(tr=transkript([t_ders(kanit=None)])).kaynak_dersler[0]
    assert ders.kanitlar == {}


def test_kaynak_ders_modeli_dogrudan_kullanilabilir():
    assert isinstance(olustur().kaynak_dersler[0], KaynakDers)
