"""Çift eşleme ve uçtan uca `eslestir`: T20–T24, T40–T49, T57 ve çıktı alanları.

Ad ve içerik skorları sahte yöntemlerle sabit verilir; gerçek ad yöntemi yalnızca varsayılan davranış testinde
kullanılır.
"""

import copy

import pytest
from pydantic import ValidationError

from app.agents.matching import eslestir, girdi_olustur
from app.agents.matching.benzerlik import IcerikYok, SabitIcerikYontemi
from app.agents.matching.sozlesme import DilekceCifti, MatchingAyarlari
from tests.test_matching_girdi import (
    HEDEF_PAKET_ID,
    KAYNAK_PAKET_ID,
    TRANSKRIPT_ID,
    belge,
    belgeler,
    cift,
    olustur,
    p_ders,
    paket,
    t_ders,
    transkript,
)


class SahteAdYontemi:
    """Sabit ad benzerliği döndürür ve hangi adlarla çağrıldığını kaydeder."""
    ad = "sahte-ad"

    def __init__(self, deger=0.8):
        self.deger = deger
        self.cagrilar = []

    def hesapla(self, kaynak_adi, hedef_adi):
        self.cagrilar.append((kaynak_adi, hedef_adi))
        return self.deger


def calistir(girdi, ad=0.8, icerik=None, ayarlar=None):
    icerik_yontemi = SabitIcerikYontemi(icerik) if icerik is not None else IcerikYok()
    return eslestir(girdi, SahteAdYontemi(ad), icerik_yontemi, ayarlar)


def tek_sonuc(ad=0.8, icerik=None, ciftler=None, **belge_alanlari):
    cikti = calistir(olustur(ciftler=ciftler, **belge_alanlari), ad=ad, icerik=icerik)
    assert len(cikti.sonuclar) == 1
    return cikti.sonuclar[0]


# ── 8.5 Eksik ders paketi ──────────────────────────────────────────────────────

def test_T20_kaynak_paket_yok():
    sonuc = tek_sonuc(icerik=0.9)
    assert sonuc.sonuc_turu == "degerlendirildi"
    assert sonuc.oneri == "kabul" and sonuc.delta_k == 0
    assert sonuc.icerik_benzerligi is None and sonuc.icerik_karsilastirmasi_yapildi is False
    assert sonuc.icerik_bilesenleri.model_dump() == {"aciklama": None, "konular": None, "ciktilar": None}
    assert sonuc.uyarilar == ["kaynak_icerik_yok"]


def test_T21_kaynak_pakette_yalnizca_konular():
    kaynak_paket = paket([p_ders(kod="BLM101", aciklama=None, konular=["Değişkenler"], ciktilar=None)])
    sonuc = tek_sonuc(icerik=0.6, kaynak_paket=kaynak_paket)
    assert sonuc.icerik_bilesenleri.model_dump() == {"aciklama": None, "konular": 0.6, "ciktilar": None}
    assert sonuc.icerik_benzerligi == 0.6 and sonuc.icerik_karsilastirmasi_yapildi
    assert sonuc.uyarilar == []  # Kısmen boş içerik ayrıca uyarı gerektirmez


def test_T23_hedef_dersin_icerigi_yok():
    hedef = paket([p_ders(aciklama=None, konular=None, ciktilar=None)])
    sonuc = tek_sonuc(icerik=0.9, hedef=hedef, kaynak_paket=paket([p_ders(kod="BLM101")]))
    assert sonuc.sonuc_turu == "degerlendirildi" and sonuc.oneri == "kabul"
    assert sonuc.uyarilar == ["hedef_icerik_eksik"]
    assert sonuc.icerik_benzerligi is None


def test_hedef_icerik_kismen_bos_uyari_yok():
    hedef = paket([p_ders(aciklama=None)])
    sonuc = tek_sonuc(icerik=0.9, hedef=hedef, kaynak_paket=paket([p_ders(kod="BLM101")]))
    assert sonuc.uyarilar == []
    assert sonuc.icerik_bilesenleri.aciklama is None and sonuc.icerik_bilesenleri.konular == 0.9


def test_T24_kaynak_pakette_dersin_kodu_yok():
    sonuc = tek_sonuc(icerik=0.9, kaynak_paket=paket([p_ders(kod="MAT101")]))
    assert sonuc.uyarilar == ["kaynak_icerik_yok"] and sonuc.icerik_benzerligi is None


def test_kaynak_paket_dersi_var_ama_icerigi_bos():
    kaynak_paket = paket([p_ders(kod="BLM101", aciklama=None, konular=None, ciktilar=None)])
    sonuc = tek_sonuc(icerik=0.9, kaynak_paket=kaynak_paket)
    assert sonuc.uyarilar == ["kaynak_icerik_yok"]


def test_icerik_esit_agirlikli_ortalama():
    girdi = olustur(kaynak_paket=paket([p_ders(kod="BLM101")]))
    yontem = SabitIcerikYontemi(bilesenler={"aciklama": 0.2, "konular": 0.5, "ciktilar": 0.9})
    sonuc = eslestir(girdi, SahteAdYontemi(0.8), yontem).sonuclar[0]
    assert sonuc.icerik_benzerligi == round((0.2 + 0.5 + 0.9) / 3, 4)
    assert sonuc.oneri == "kabul"


# ── 8.6 Kredi (uçtan uca) ──────────────────────────────────────────────────────

def test_T31_paket_kredisi_hesaba_girmez():
    sonuc = tek_sonuc(tr=transkript([t_ders(kredi=4)]), kaynak_paket=paket([p_ders(kod="BLM101", kredi=3)]),
                      hedef=paket([p_ders(kredi=4)]))
    assert sonuc.kaynak_kredi == 4 and sonuc.delta_k == 0


def test_ret_kuralinda_ad_benzerligi_hesaplanmaz():
    sonuc = tek_sonuc(ad=1.0, tr=transkript([t_ders(kredi=2)]))
    assert sonuc.oneri == "ret" and sonuc.delta_k == -2
    assert sonuc.ad_benzerligi is None


def test_T50_kaynak_kredi_null_uctan_uca():
    sonuc = tek_sonuc(tr=transkript([t_ders(kredi=None)]))
    assert sonuc.sonuc_turu == "degerlendirildi"
    assert sonuc.delta_k is None and sonuc.oneri == "belirsiz"
    assert sonuc.uygulanan_kural == "kredi_hesaplanamadi"
    assert sonuc.belirsizlik_nedenleri == ["kaynak_kredi_yok"]


# ── 8.7 Çift eşleme ────────────────────────────────────────────────────────────

def test_T40_kaynak_kodu_transkriptte_yok_ada_gore_aranmaz():
    # Transkriptte aynı adlı ders var ama kodu farklı: ada göre eşleme yapılmaz
    sonuc = tek_sonuc(ciftler=[cift(kaynak="BLM999")])
    assert sonuc.sonuc_turu == "manuel_inceleme"
    assert sonuc.manuel_inceleme_nedeni == "kaynak_transkriptte_yok"
    assert sonuc.oneri is None and sonuc.kaynak_ders_ref is None


def test_T41_hedef_kodu_pakette_yok():
    sonuc = tek_sonuc(ciftler=[cift(hedef="BIL999")])
    assert sonuc.manuel_inceleme_nedeni == "hedef_pakette_yok"
    assert sonuc.kaynak_ders_ref.analiz_id == TRANSKRIPT_ID and sonuc.hedef_ders_ref is None


@pytest.mark.parametrize("kaynak, hedef", [("bil 101", "BIL101"), ("BIL-101", "bil101")],
                         ids=["T42_kucuk_harf_ve_bosluk", "T42_tire"])
def test_T42_dilekce_kodu_parser_fonksiyonuyla_normallesir(kaynak, hedef):
    tr = transkript([t_ders(kod="BIL101")])
    sonuc = tek_sonuc(ciftler=[cift(kaynak=kaynak, hedef=hedef)], tr=tr)
    assert sonuc.sonuc_turu == "degerlendirildi"
    assert sonuc.kaynak_ders_kodu == "BIL101"


def test_T43_kaynak_kodu_transkriptte_iki_kez():
    tr = transkript([t_ders(), t_ders(donem="2023-2024 Bahar")])
    sonuc = tek_sonuc(tr=tr)
    assert sonuc.manuel_inceleme_nedeni == "kaynak_kodu_birden_fazla"


def test_hedef_kodu_pakette_iki_kez():
    hedef = paket([p_ders(), p_ders(ad="Başka")])
    assert tek_sonuc(hedef=hedef).manuel_inceleme_nedeni == "hedef_kodu_birden_fazla"


def test_T44_kaynak_dersin_adi_null():
    sonuc = tek_sonuc(tr=transkript([t_ders(ad=None)]))
    assert sonuc.manuel_inceleme_nedeni == "ders_adi_yok"
    assert sonuc.kaynak_ders_ref is not None and sonuc.hedef_ders_ref is not None
    assert sonuc.oneri is None


def test_hedef_dersin_adi_null():
    assert tek_sonuc(hedef=paket([p_ders(ad=None)])).manuel_inceleme_nedeni == "ders_adi_yok"


def test_T45_ayni_hedef_iki_kaynakla():
    tr = transkript([t_ders(), t_ders(kod="BLM102", ad="İleri Programlama")])
    cikti = calistir(olustur(ciftler=[cift(1, "BLM101", "BIL101"), cift(2, "blm 102", "bil-101")], tr=tr))
    assert [s.manuel_inceleme_nedeni for s in cikti.sonuclar] == ["cift_tekrari", "cift_tekrari"]


def test_ayni_kaynak_iki_hedefle():
    hedef = paket([p_ders(), p_ders(kod="BIL102", ad="İleri Programlama")])
    cikti = calistir(olustur(ciftler=[cift(1, "BLM101", "BIL101"), cift(2, "BLM101", "BIL102")], hedef=hedef))
    assert [s.manuel_inceleme_nedeni for s in cikti.sonuclar] == ["cift_tekrari", "cift_tekrari"]


@pytest.mark.parametrize("kaynak, hedef, neden", [
    (None, "BIL101", "dilekce_kodu_yok"), ("BLM101", "  ", "dilekce_kodu_yok"),
    ("Programlama", "BIL101", "dilekce_kodu_gecersiz"), ("BLM101", "123", "dilekce_kodu_gecersiz"),
], ids=["kaynak_null", "hedef_bosluk", "kaynak_gecersiz", "hedef_gecersiz"])
def test_C1_dilekce_kodu(kaynak, hedef, neden):
    assert tek_sonuc(ciftler=[cift(kaynak=kaynak, hedef=hedef)]).manuel_inceleme_nedeni == neden


def test_C1_de_elenen_cift_tekrar_sayilmaz():
    cikti = calistir(olustur(ciftler=[cift(1, "Geçersiz", "BIL101"), cift(2, "BLM101", "BIL101")]))
    assert cikti.sonuclar[0].manuel_inceleme_nedeni == "dilekce_kodu_gecersiz"
    assert cikti.sonuclar[1].sonuc_turu == "degerlendirildi"


def test_kontrol_sirasi_C5_C2_den_once():
    # Kaynak kod transkriptte yok ama tekrar ediyor: önce C5
    cikti = calistir(olustur(ciftler=[cift(1, "BLM999", "BIL101"), cift(2, "BLM999", "BIL101")]))
    assert {s.manuel_inceleme_nedeni for s in cikti.sonuclar} == {"cift_tekrari"}


def test_T46_dilekcede_olmayan_derslere_dokunulmaz():
    dersler = [t_ders()] + [t_ders(kod=f"MAT{100 + i}", ad=f"Ders {i}") for i in range(10)]
    cikti = calistir(olustur(tr=transkript(dersler)))
    assert [s.kaynak_ders_kodu for s in cikti.sonuclar] == ["BLM101"]


def test_T47_her_cift_icin_tam_bir_sonuc():
    tr = transkript([t_ders(kod=f"BLM10{i}", ad=f"Ders {i}") for i in range(1, 5)])
    hedef = paket([p_ders(kod=f"BIL10{i}", ad=f"Ders {i}") for i in range(1, 5)])
    ciftler = [cift(100 + i, f"BLM10{i}", f"BIL10{i}") for i in range(1, 5)] + [cift(105, "BLM999", "BIL999")]
    cikti = calistir(olustur(ciftler=ciftler, tr=tr, hedef=hedef))
    assert [s.petition_course_id for s in cikti.sonuclar] == [101, 102, 103, 104, 105]
    assert [s.sonuc_turu for s in cikti.sonuclar] == ["degerlendirildi"] * 4 + ["manuel_inceleme"]


def test_T48_ad_skoru_parserdaki_adla_hesaplanir():
    # Dilekçe modeli öğrencinin yazdığı adı kabul etmez; ad skoru Parser'daki adlarla hesaplanır
    with pytest.raises(ValidationError):
        DilekceCifti(petition_course_id=1, kaynak_ders_kodu="BLM101", hedef_ders_kodu="BIL101",
                     kaynak_ders_adi="Öğrencinin yazdığı ad")
    tr = transkript([t_ders(ad="Bilgisayar Programlama I")])
    hedef = paket([p_ders(ad="Programlama 1")])
    ad_yontemi = SahteAdYontemi(0.9)
    eslestir(olustur(tr=tr, hedef=hedef), ad_yontemi, IcerikYok())
    assert ad_yontemi.cagrilar == [("Bilgisayar Programlama I", "Programlama 1")]


def test_T49_parser_ciktisi_degismez():
    tr = transkript([t_ders(), t_ders(kod="MAT101", ad="Matematik", kanit=None)],
                    uyarilar=[{"kod": "not_bulunamadi", "mesaj": "Not yok", "ders_kodu": "BLM101"}])
    kaynak_paket = paket([p_ders(kod="BLM101", konular=None)])
    hedef = paket([p_ders(), p_ders(kod="BIL102", ad="Matematik")])
    ciktilar = [tr, kaynak_paket, hedef]
    once = [copy.deepcopy(c.sozlesme_json()) for c in ciktilar]
    once_nesne = [copy.deepcopy(c) for c in ciktilar]

    girdi = girdi_olustur(1, [cift(1), cift(2, "MAT101", "BIL102")],
                          belgeler(tr=tr, hedef=hedef, kaynak_paket=kaynak_paket),
                          alan_kaynaklari={(TRANSKRIPT_ID, 0): {"yerel_kredi": "ogretim_elemani"}})
    cikti = eslestir(girdi, SahteAdYontemi(0.8), SabitIcerikYontemi(0.5),
                     MatchingAyarlari(esik_yakinlik_toleransi=0.1, icerik_celiski_esigi=0.6))
    # Girdi ve çıktı üzerinde değişiklik yapmak Parser nesnelerine yansımamalı
    girdi.kaynak_dersler[0].ogrenme_ciktilari.append("x")
    girdi.kaynak_dersler[0].kanitlar["ders_kodu"][0].metin = "değişti"
    cikti.belgeler[0].kapatilmamis_engelleyici_uyarilar.append("x")

    assert [c.sozlesme_json() for c in ciktilar] == once
    assert ciktilar == once_nesne


def test_T57_ayni_girdi_ayni_cikti():
    def bir_calistirma():
        tr = transkript([t_ders(), t_ders(kod="BLM102", ad="Seçmeli Ders I", kredi=None)])
        hedef = paket([p_ders(), p_ders(kod="BIL102", ad="Mesleki Seçmeli I")])
        girdi = girdi_olustur(7, [cift(1), cift(2, "BLM102", "BIL102"), cift(3, "X", "Y")],
                              belgeler(tr=tr, hedef=hedef, kaynak_paket=paket([p_ders(kod="BLM101")])))
        return eslestir(girdi, icerik_yontemi=SabitIcerikYontemi(0.3),
                        ayarlar=MatchingAyarlari(esik_yakinlik_toleransi=0.05, icerik_celiski_esigi=0.4)).model_dump()

    assert bir_calistirma() == bir_calistirma()


# ── Çıktı alanları ─────────────────────────────────────────────────────────────

def test_cikti_ust_bilgileri():
    girdi = olustur(kaynak_paket=paket([p_ders(kod="BLM101")]))
    cikti = calistir(girdi, icerik=0.7)
    assert cikti.sozlesme_surumu == "1.0" and cikti.matching_surumu == "matching-0.2.0"
    assert cikti.ad_yontemi == "sahte-ad" and cikti.icerik_yontemi == "sabit-icerik-test"
    assert cikti.petition_id == 1
    assert [b.analiz_id for b in cikti.belgeler] == [TRANSKRIPT_ID, HEDEF_PAKET_ID, KAYNAK_PAKET_ID]
    assert cikti.ayarlar == MatchingAyarlari()


def test_icerik_hic_hesaplanmadiysa_icerik_yontemi_null():
    cikti = calistir(olustur(), icerik=0.7)  # Kaynak paket yok: içerik hesaplanamaz
    assert cikti.icerik_yontemi is None
    assert calistir(olustur(kaynak_paket=paket([p_ders(kod="BLM101")]))).icerik_yontemi is None  # IcerikYok


def test_degerlendirilen_cift_alanlari():
    sonuc = tek_sonuc(ad=0.8234567, icerik=0.4, kaynak_paket=paket([p_ders(kod="BLM101")]))
    assert sonuc.kaynak_ders_ref.model_dump() == {"analiz_id": TRANSKRIPT_ID, "ders_sirasi": 0}
    assert sonuc.hedef_ders_ref.model_dump() == {"analiz_id": HEDEF_PAKET_ID, "ders_sirasi": 0}
    assert (sonuc.kaynak_ders_kodu, sonuc.hedef_ders_kodu) == ("BLM101", "BIL101")
    assert sonuc.ad_benzerligi == 0.8235  # 4 basamak
    assert sonuc.gerekce == ("Kredi farkı 0; ders adı benzerliği 0,8235 > 0,50. "
                             "İçerik benzerliği 0,4000 (bilgi amaçlı).")


def test_varsayilan_yontemler_ve_genel_ad():
    tr = transkript([t_ders(ad="Seçmeli Ders I")])
    hedef = paket([p_ders(ad="Mesleki Seçmeli I")])
    cikti = eslestir(olustur(tr=tr, hedef=hedef))
    sonuc = cikti.sonuclar[0]
    assert cikti.ad_yontemi == "kelime-jaccard-0.1" and cikti.icerik_yontemi is None
    assert sonuc.oneri == "belirsiz" and "genel_ders_adi" in sonuc.belirsizlik_nedenleri


def test_T58_uctan_uca_varsayilan_yontemle_numarali_ders():
    tr = transkript([t_ders(ad="Matematik I")])
    hedef = paket([p_ders(ad="Matematik II")])
    sonuc = eslestir(olustur(tr=tr, hedef=hedef)).sonuclar[0]
    assert sonuc.ad_benzerligi == 1.0
    assert sonuc.oneri == "belirsiz" and sonuc.uygulanan_kural == "dk_sifir_veya_arti"
    assert sonuc.belirsizlik_nedenleri == ["ders_numarasi_farkli"]
    assert "Ders numaraları farklı (1 / 2); otomatik kabul önerilmez." in sonuc.gerekce


def test_T18_uctan_uca_ad_icerik_celiskisi():
    girdi = olustur(kaynak_paket=paket([p_ders(kod="BLM101")]))
    sonuc = calistir(girdi, ad=0.8, icerik=0.2, ayarlar=MatchingAyarlari(icerik_celiski_esigi=0.4)).sonuclar[0]
    assert sonuc.oneri == "belirsiz"
    assert sonuc.belirsizlik_nedenleri == ["ad_icerik_celiskisi"]
    assert sonuc.uyarilar == ["icerik_uyumsuzlugu"]


def test_sozlesme_json_uretilebilir():
    json = calistir(olustur()).sozlesme_json()
    assert json["sonuclar"][0]["oneri"] == "kabul"
