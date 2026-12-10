"""Matching sözleşmesi (çıktı şeması v1.1) Pydantic doğrulamaları: T19, T52–T54, T77–T78 ve model tutarlılığı."""

import pytest
from pydantic import ValidationError

from app.agents.matching.sozlesme import (
    MATCHING_SOZLESME_SURUMU,
    MATCHING_SURUMU,
    CiftSonucu,
    GirdiBelgesi,
    HedefDers,
    KaynakDers,
    MatchingAyarlari,
    MatchingCiktisi,
    MatchingGirdisi,
    MatchingUyariKodu,
)

REF = {"analiz_id": 1, "ders_sirasi": 0}


def _kaynak(**alanlar):
    veri = {"ders_kodu": "BLM101", "ders_adi": "Programlamaya Giriş", "yerel_kredi": 4, "not": "BB",
            "transkript_ders_ref": REF}
    veri.update(alanlar)
    return KaynakDers.model_validate(veri)


def _hedef(**alanlar):
    veri = {"ders_kodu": "BIL101", "ders_adi": "Programlamaya Giriş", "yerel_kredi": 4,
            "hedef_ders_ref": {"analiz_id": 2, "ders_sirasi": 0}}
    veri.update(alanlar)
    return HedefDers.model_validate(veri)


def _sonuc(**alanlar):
    veri = {"petition_course_id": 1, "sonuc_turu": "degerlendirildi", "ad_benzerligi": 0.8,
            "icerik_benzerligi": 0.3, "icerik_karsilastirmasi_yapildi": True, "oneri": "kabul",
            "uygulanan_kural": "dk_sifir_veya_arti", "gerekce": "Kredi farkı 0."}
    veri.update(alanlar)
    return CiftSonucu.model_validate(veri)


def test_surumler():
    assert MATCHING_SOZLESME_SURUMU == "1.1" and MATCHING_SURUMU == "matching-0.3.0"


def test_T77_surumler_ve_uyari_kodu_sirasi():
    assert MATCHING_SURUMU == "matching-0.3.0" and MATCHING_SOZLESME_SURUMU == "1.1"
    assert [kod.value for kod in MatchingUyariKodu] == [
        "kaynak_icerik_yok", "hedef_icerik_eksik", "icerik_uyumsuzlugu", "icerik_modeli_yok"]


def test_T78_icerik_celiski_esigi_varsayilan_kapali():
    assert MatchingAyarlari().icerik_celiski_esigi is None


def test_icerik_modeli_yok_cikti_uyarisi_olarak_gecerli():
    assert _sonuc(icerik_benzerligi=None, icerik_karsilastirmasi_yapildi=False,
                  uyarilar=["icerik_modeli_yok"]).sozlesme_json()["uyarilar"] == ["icerik_modeli_yok"]


def test_not_alani_json_da_not_adiyla():
    ders = _kaynak()
    assert ders.not_ == "BB"
    assert ders.sozlesme_json()["not"] == "BB"


@pytest.mark.parametrize("model", [_kaynak, _hedef], ids=["kaynak", "hedef"])
def test_T52_akts_alani_reddedilir(model):
    with pytest.raises(ValidationError):
        model(akts=6.0)


@pytest.mark.parametrize("model", [_kaynak, _hedef], ids=["kaynak", "hedef"])
def test_T53_guven_skoru_alani_reddedilir(model):
    with pytest.raises(ValidationError):
        model(guven_skoru=0.95)


@pytest.mark.parametrize("model", [_kaynak, _hedef], ids=["kaynak", "hedef"])
@pytest.mark.parametrize("kredi", [3.5, 31, -1], ids=["ondalikli", "ust_sinir", "negatif"])
def test_T54_yerel_kredi_tam_sayi_ve_aralikta(model, kredi):
    with pytest.raises(ValidationError):
        model(yerel_kredi=kredi)


def test_yerel_kredi_null_olabilir():
    assert _kaynak(yerel_kredi=None).yerel_kredi is None
    assert _hedef(yerel_kredi=None).yerel_kredi is None


def test_bos_liste_ile_null_ayrilir():
    assert _kaynak().haftalik_konular is None
    with pytest.raises(ValidationError):
        _kaynak(haftalik_konular=[])


def test_alan_kaynaklari_bilinmeyen_anahtari_reddeder():
    assert _kaynak(alan_kaynaklari={"yerel_kredi": "ogretim_elemani"}).alan_kaynaklari["yerel_kredi"] == "ogretim_elemani"
    with pytest.raises(ValidationError):
        _kaynak(alan_kaynaklari={"akts": "parser"})
    with pytest.raises(ValidationError):
        _hedef(alan_kaynaklari={"not": "parser"})


def test_T19_skorlar_ve_oneri_ayri_alanlarda():
    sonuc = _sonuc()
    json = sonuc.sozlesme_json()
    assert json["ad_benzerligi"] == 0.8
    assert json["icerik_benzerligi"] == 0.3
    assert json["oneri"] == "kabul"
    assert set(json["icerik_bilesenleri"]) == {"aciklama", "konular", "ciktilar"}


@pytest.mark.parametrize("alan", ["ad_benzerligi", "icerik_benzerligi"])
@pytest.mark.parametrize("deger", [-0.01, 1.01])
def test_T19_skorlar_0_1_araliginda(alan, deger):
    with pytest.raises(ValidationError):
        _sonuc(**{alan: deger})


def test_T19_degerlendirilen_cift_oneri_kural_gerekce_zorunlu():
    for eksik in ("oneri", "uygulanan_kural", "gerekce"):
        with pytest.raises(ValidationError):
            _sonuc(**{eksik: None})
    with pytest.raises(ValidationError):
        _sonuc(manuel_inceleme_nedeni="ders_adi_yok")


def test_T19_manuel_incelemede_oneri_yok_neden_var():
    sonuc = CiftSonucu(petition_course_id=1, sonuc_turu="manuel_inceleme", manuel_inceleme_nedeni="hedef_pakette_yok")
    assert sonuc.oneri is None and sonuc.ad_benzerligi is None
    with pytest.raises(ValidationError):
        CiftSonucu(petition_course_id=1, sonuc_turu="manuel_inceleme")
    with pytest.raises(ValidationError):
        CiftSonucu(petition_course_id=1, sonuc_turu="manuel_inceleme", manuel_inceleme_nedeni="ders_adi_yok",
                   oneri="kabul")


def test_T19_icerik_karsilastirmasi_bayragi_tutarli():
    with pytest.raises(ValidationError):
        _sonuc(icerik_benzerligi=None, icerik_karsilastirmasi_yapildi=True)
    with pytest.raises(ValidationError):
        _sonuc(icerik_karsilastirmasi_yapildi=False)


def test_bilinmeyen_alan_reddedilir():
    with pytest.raises(ValidationError):
        _sonuc(ogrenci_adi="Ali Veli")
    with pytest.raises(ValidationError):
        MatchingAyarlari(bilinmeyen=1)


def test_ayarlar_varsayilanlari():
    ayarlar = MatchingAyarlari()
    assert ayarlar.esik_yakinlik_toleransi is None and ayarlar.icerik_celiski_esigi is None
    assert "seçmeli" in ayarlar.genel_ad_ifadeleri and "proje" in ayarlar.genel_ad_ifadeleri
    # Varsayılan liste örnekler arasında paylaşılmaz
    ayarlar.genel_ad_ifadeleri.append("x")
    assert "x" not in MatchingAyarlari().genel_ad_ifadeleri


def test_girdi_en_az_bir_cift_ve_hedef_ders():
    belge = GirdiBelgesi(analiz_id=1, belge_id=1, rol="kaynak_transkript", parser_surumu="transkript-0.2.9",
                         sozlesme_surumu="1.1", onay_var=True, onaylanan_duzeltme_surumu=1,
                         guncel_duzeltme_surumu=1, ayrisma_durumu="tamamlandi")
    cift = {"petition_course_id": 1, "kaynak_ders_kodu": "BLM101", "hedef_ders_kodu": "BIL101"}
    girdi = MatchingGirdisi(petition_id=1, ciftler=[cift], kaynak_dersler=[_kaynak()], hedef_dersler=[_hedef()],
                            belgeler=[belge])
    assert girdi.girdi_surumu == "1.0"
    with pytest.raises(ValidationError):
        MatchingGirdisi(petition_id=1, ciftler=[], hedef_dersler=[_hedef()])
    with pytest.raises(ValidationError):
        MatchingGirdisi(petition_id=1, ciftler=[cift], hedef_dersler=[])


def test_cikti_sozlesme_surumu_sabit():
    veri = {"matching_surumu": MATCHING_SURUMU, "ad_yontemi": "metin-difflib-0.1", "ayarlar": {},
            "petition_id": 1, "belgeler": [], "sonuclar": []}
    assert MatchingCiktisi.model_validate(veri).sozlesme_surumu == "1.1"
    with pytest.raises(ValidationError):
        MatchingCiktisi.model_validate({**veri, "sozlesme_surumu": "2.0"})
