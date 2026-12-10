"""Çift eşleme ve uçtan uca `eslestir`: T20–T24, T40–T49, T57, T64–T79 ve çıktı alanları.

Ad ve içerik skorları sahte yöntemlerle sabit verilir; gerçek ad yöntemi yalnızca varsayılan davranış testinde
kullanılır.
"""

import copy
import logging
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.agents.matching import KullanilamayanKodlayici, eslestir, girdi_olustur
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
    assert cikti.sozlesme_surumu == "1.1" and cikti.matching_surumu == "matching-0.3.0"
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


# ── 8.9 İçerik modeli (M23, Matching v0.3): T64–T79 ────────────────────────────

class SahteKodlayici:
    """Metne göre sabit vektör döndüren sahte kodlayıcı; sözlükte olmayan metne `varsayilan` döner.

    Çağrıları kaydeder; gerçek model indirilmez, torch gerekmez.
    """
    ad = "sahte-e5@test+query"

    def __init__(self, vektorler=None, varsayilan=(1.0, 0.0)):
        self.vektorler = dict(vektorler or {})
        self.varsayilan = list(varsayilan)
        self.cagrilar = []

    def kodla(self, metinler):
        self.cagrilar.append(list(metinler))
        return [list(self.vektorler.get(metin, self.varsayilan)) for metin in metinler]


class HataVerenKodlayici:
    ad = "hata-veren"

    def kodla(self, metinler):
        raise RuntimeError("model bozuk")


class SonucVerenKodlayici:
    """Metin sayısından bağımsız olarak verilen (bozuk) sonucu döndürür."""
    ad = "bozuk-sonuc"

    def __init__(self, uret):
        self.uret = uret

    def kodla(self, metinler):
        return self.uret(len(metinler))


def _yalniz_aciklama(kod, aciklama, **alanlar):
    return p_ders(kod=kod, aciklama=aciklama, konular=None, ciktilar=None, **alanlar)


def test_T64_aciklama_kosinusu_ve_icerik_yontemi():
    girdi = olustur(kaynak_paket=paket([_yalniz_aciklama("BLM101", "Kaynak açıklama")]),
                    hedef=paket([_yalniz_aciklama("BIL101", "Hedef açıklama")]))
    kodlayici = SahteKodlayici({"Kaynak açıklama": [1.0, 0.0], "Hedef açıklama": [1.0, 1.0]})
    cikti = eslestir(girdi, kodlayici=kodlayici)
    sonuc = cikti.sonuclar[0]
    assert sonuc.icerik_bilesenleri.model_dump() == {"aciklama": 0.7071, "konular": None, "ciktilar": None}
    assert sonuc.icerik_benzerligi == 0.7071 and sonuc.icerik_karsilastirmasi_yapildi
    assert cikti.icerik_yontemi == "sahte-e5@test+query"
    assert sonuc.uyarilar == []
    assert "İçerik benzerliği 0,7071 (bilgi amaçlı)." in sonuc.gerekce


def _iki_ciftli_girdi():
    tr = transkript([t_ders(), t_ders(kod="BLM102", ad="İleri Programlama")])
    kaynak_paket = paket([p_ders(kod="BLM101", aciklama="A", konular=["K"], ciktilar=None),
                          p_ders(kod="BLM102", ad="İleri Programlama", aciklama="A", konular=None, ciktilar=["Ç"])])
    hedef = paket([p_ders(kod="BIL101", aciklama="B", konular=["K"], ciktilar=None),
                   p_ders(kod="BIL102", ad="İleri Programlama", aciklama="A", konular=None, ciktilar=["Ç"])])
    return girdi_olustur(1, [cift(1), cift(2, "BLM102", "BIL102")],
                         belgeler(tr=tr, hedef=hedef, kaynak_paket=kaynak_paket))


def test_T65_kodlayici_bir_kez_benzersiz_metinlerle_ilk_gorulme_sirasinda():
    kodlayici = SahteKodlayici({"A": [1.0, 0.0], "B": [0.0, 1.0], "K": [1.0, 1.0], "Ç": [2.0, 1.0]})
    cikti = eslestir(_iki_ciftli_girdi(), kodlayici=kodlayici)
    # Çift sırası, bileşen sırası (aciklama, konular, ciktilar), önce kaynak sonra hedef
    assert kodlayici.cagrilar == [["A", "B", "K", "Ç"]]
    birinci, ikinci = cikti.sonuclar
    assert birinci.icerik_bilesenleri.model_dump() == {"aciklama": 0.0, "konular": 1.0, "ciktilar": None}
    assert birinci.icerik_benzerligi == 0.5
    assert ikinci.icerik_bilesenleri.model_dump() == {"aciklama": 1.0, "konular": None, "ciktilar": 1.0}


def test_T66_kodlayiciya_onek_eklenmemis_hazirlanmis_metin_gider():
    girdi = olustur(kaynak_paket=paket([p_ders(kod="BLM101", aciklama="  Kaynak metni \n", konular=[" K1 ", "K2"],
                                               ciktilar=None)]),
                    hedef=paket([p_ders(aciklama="Hedef metni", konular=["K1", "  ", "K2"], ciktilar=None)]))
    kodlayici = SahteKodlayici()
    eslestir(girdi, kodlayici=kodlayici)
    assert kodlayici.cagrilar == [["Kaynak metni", "Hedef metni", "K1\nK2"]]
    assert not any(metin.startswith(("query:", "passage:", "Instruct")) for metin in kodlayici.cagrilar[0])


def test_T69_bos_ogeler_atilir_bos_liste_bilesen_null():
    girdi = olustur(kaynak_paket=paket([p_ders(kod="BLM101", aciklama=None, konular=["  A ", "", "B"],
                                               ciktilar=["  "])]),
                    hedef=paket([p_ders(aciklama=None, konular=["A", "B"], ciktilar=["Ç"])]))
    kodlayici = SahteKodlayici()
    sonuc = eslestir(girdi, kodlayici=kodlayici).sonuclar[0]
    assert kodlayici.cagrilar == [["A\nB"]]
    assert sonuc.icerik_bilesenleri.model_dump() == {"aciklama": None, "konular": 1.0, "ciktilar": None}
    assert sonuc.icerik_benzerligi == 1.0


def _uc_ciftli_girdi():
    """1: iki tarafta içerik var; 2: kaynak paket dersi yok (içerik hesaplanamaz); 3: manuel inceleme."""
    tr = transkript([t_ders(), t_ders(kod="BLM102", ad="İleri Programlama", kredi=3)])
    hedef = paket([p_ders(), p_ders(kod="BIL102", ad="İleri Programlama")])
    return girdi_olustur(1, [cift(1), cift(2, "BLM102", "BIL102"), cift(3, "BLM999", "BIL999")],
                         belgeler(tr=tr, hedef=hedef, kaynak_paket=paket([p_ders(kod="BLM101")])))


def _uyarisiz(sonuc):
    veri = sonuc.model_dump()
    veri.pop("uyarilar")
    return veri


def _model_yok_dogrula(kodlayici, caplog):
    """T70: çalıştırma tamamlanır; içerik hiç hesaplanmamış sayılır; diğer her şey kodlayıcısız çalıştırmayla aynı."""
    girdi = _uc_ciftli_girdi()
    with caplog.at_level(logging.ERROR, logger="app.agents.matching.ajan"):
        cikti = eslestir(girdi, kodlayici=kodlayici)
    kodlayicisiz = eslestir(girdi)

    assert cikti.icerik_yontemi is None
    birinci, ikinci, ucuncu = cikti.sonuclar
    assert birinci.icerik_benzerligi is None and birinci.icerik_karsilastirmasi_yapildi is False
    assert birinci.icerik_bilesenleri.model_dump() == {"aciklama": None, "konular": None, "ciktilar": None}
    assert birinci.uyarilar == ["icerik_modeli_yok"]
    assert ikinci.uyarilar == ["kaynak_icerik_yok"]           # T73
    assert ucuncu.sonuc_turu == "manuel_inceleme" and ucuncu.uyarilar == []
    # Öneri, kural, nedenler, gerekçe ve skorlar kodlayıcısız çalıştırmayla birebir aynı
    assert [_uyarisiz(s) for s in cikti.sonuclar] == [_uyarisiz(s) for s in kodlayicisiz.sonuclar]
    assert [s.uyarilar for s in kodlayicisiz.sonuclar] == [[], ["kaynak_icerik_yok"], []]

    kayitlar = [k for k in caplog.records if k.name == "app.agents.matching.ajan" and k.levelno == logging.ERROR]
    assert len(kayitlar) == 1 and kayitlar[0].exc_info is not None
    # Metinler günlüğe yazılmaz
    assert "Temel programlama kavramları" not in caplog.text and "Değişkenler" not in caplog.text


def test_T70_kodlayici_istisna_firlatir(caplog):
    _model_yok_dogrula(HataVerenKodlayici(), caplog)


@pytest.mark.parametrize("uret", [
    lambda n: [[1.0, 0.0]] * (n - 1),
    lambda n: [[1.0, 0.0]] * (n + 1),
    lambda n: [[1.0, 0.0]] * (n - 1) + [[1.0, 0.0, 0.0]],
    lambda n: [[1.0, 0.0]] * (n - 1) + [[0.0, 0.0]],
    lambda n: [[1.0, 0.0]] * (n - 1) + [[float("nan"), 1.0]],
], ids=["eksik_vektor", "fazla_vektor", "farkli_boyut", "sifir_vektor", "nan"])
def test_T71_kodlayici_tutarsiz_sonuc(uret, caplog):
    _model_yok_dogrula(SonucVerenKodlayici(uret), caplog)


def test_T72_kullanilamayan_kodlayici(caplog):
    _model_yok_dogrula(KullanilamayanKodlayici("model kapalı"), caplog)


def test_T73_hedef_icerigi_yoksa_icerik_modeli_yok_yazilmaz():
    hedef = paket([p_ders(aciklama=None, konular=None, ciktilar=None)])
    sonuc = eslestir(olustur(hedef=hedef, kaynak_paket=paket([p_ders(kod="BLM101")])),
                     kodlayici=KullanilamayanKodlayici("model kapalı")).sonuclar[0]
    assert sonuc.uyarilar == ["hedef_icerik_eksik"]


def test_T74_kodlayici_verilmezse_v02_davranisi():
    girdi = _uc_ciftli_girdi()
    cikti = eslestir(girdi)
    assert cikti.model_dump() == eslestir(girdi, icerik_yontemi=IcerikYok()).model_dump()
    assert cikti.icerik_yontemi is None
    assert all("icerik_modeli_yok" not in s.uyarilar for s in cikti.sonuclar)
    assert all(s.icerik_benzerligi is None for s in cikti.sonuclar)


def test_T75_kodlayici_ve_icerik_yontemi_birlikte_verilemez():
    with pytest.raises(ValueError):
        eslestir(olustur(), icerik_yontemi=IcerikYok(), kodlayici=SahteKodlayici())


def test_T76_paket_importu_torch_yuklemez():
    kod = ("import sys, app.agents.matching\n"
           "yuklu = [m for m in ('torch', 'sentence_transformers', 'transformers', 'numpy') if m in sys.modules]\n"
           "print(','.join(yuklu))")
    sonuc = subprocess.run([sys.executable, "-c", kod], capture_output=True, text=True,
                           cwd=str(Path(__file__).resolve().parents[1]), timeout=120)
    assert sonuc.returncode == 0, sonuc.stderr
    yuklu = [m for m in sonuc.stdout.strip().split(",") if m]
    assert "torch" not in yuklu and "sentence_transformers" not in yuklu


def test_T79_ayni_girdi_ayni_kodlayici_ayni_cikti():
    def bir_calistirma():
        kodlayici = SahteKodlayici({"A": [1.0, 0.3], "B": [0.2, 1.0], "K": [1.0, 1.0], "Ç": [2.0, 1.0]})
        return eslestir(_iki_ciftli_girdi(), kodlayici=kodlayici).sozlesme_json()

    assert bir_calistirma() == bir_calistirma()


def test_iki_tarafi_dolu_bilesen_yoksa_kodlayici_cagrilmaz():
    kodlayici = SahteKodlayici()
    cikti = eslestir(olustur(), kodlayici=kodlayici)  # Kaynak paket yok
    assert kodlayici.cagrilar == []
    assert cikti.icerik_yontemi is None
    assert cikti.sonuclar[0].uyarilar == ["kaynak_icerik_yok"]


def test_manuel_incelemedeki_cift_metinleri_kodlanmaz():
    kodlayici = SahteKodlayici()
    eslestir(olustur(ciftler=[cift(kaynak="BLM999")], kaynak_paket=paket([p_ders(kod="BLM101")])),
             kodlayici=kodlayici)
    assert kodlayici.cagrilar == []


def test_U12_yalnizca_bosluktan_olusan_icerik_bos_sayilir():
    kaynak_paket = paket([p_ders(kod="BLM101", aciklama="   ", konular=["  ", ""], ciktilar=None)])
    sonuc = tek_sonuc(icerik=0.9, kaynak_paket=kaynak_paket)
    assert sonuc.uyarilar == ["kaynak_icerik_yok"]
    assert sonuc.icerik_benzerligi is None


def test_ret_kuralindaki_ciftin_icerigi_de_hesaplanir():
    tr = transkript([t_ders(kredi=2)])
    sonuc = eslestir(olustur(tr=tr, kaynak_paket=paket([p_ders(kod="BLM101")])),
                     kodlayici=SahteKodlayici()).sonuclar[0]
    assert sonuc.oneri == "ret" and sonuc.icerik_benzerligi == 1.0
