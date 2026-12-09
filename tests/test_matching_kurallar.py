"""Matching kural katmanı: kredi kuralı, eşikler, belirsizlik, genel ad ve ad normalleştirme.

Senaryolar: T01–T18, T25–T29, T50–T51. Kural testlerinde ad ve içerik skorları sabit verilir; gerçek ad
benzerliği yöntemi yalnızca T25–T29'da kullanılır.
"""

import pytest

from app.agents.matching.benzerlik import (
    AdBenzerligiYontemi,
    IcerikBenzerligiYontemi,
    IcerikYok,
    MetinDifflibYontemi,
    SabitIcerikYontemi,
    _ad_normallestir,
)
from app.agents.matching.kurallar import (
    AD_ESIGI_DK_EKSI_BIR,
    AD_ESIGI_DK_SIFIR_VE_ARTI,
    _delta_k,
    _genel_ad_mi,
    _gerekce,
    _kurali_uygula,
    _yuvarla,
)
from app.agents.matching.sozlesme import VARSAYILAN_GENEL_AD_IFADELERI

GENEL = VARSAYILAN_GENEL_AD_IFADELERI


def _degerlendir(kaynak_kredi, hedef_kredi, ad, icerik=None, tolerans=None, celiski=None, genel_ad=False):
    """Sabit skorlarla kural katmanını çalıştırır; ajanın sırasını izler (ΔK ≤ −2 iken ad kullanılmaz)."""
    dk = _delta_k(kaynak_kredi, hedef_kredi)
    ad_skoru = None if dk is not None and dk <= -2 else _yuvarla(ad)
    sonuc = _kurali_uygula(dk, ad_skoru, _yuvarla(icerik), genel_ad, tolerans, celiski)
    gerekce = _gerekce(kaynak_kredi, hedef_kredi, dk, ad_skoru, _yuvarla(icerik), sonuc)
    return dk, sonuc, gerekce


# ── 8.1 ΔK yönü ve kredi kuralları ─────────────────────────────────────────────

@pytest.mark.parametrize(
    "kaynak, hedef, ad, beklenen_dk, beklenen_kural",
    [
        (4, 4, 0.80, 0, "dk_sifir_veya_arti"),
        (5, 4, 0.60, 1, "dk_sifir_veya_arti"),
        (4, 3, 0.60, 1, "dk_sifir_veya_arti"),
        (3, 4, 0.75, -1, "dk_eksi_bir"),
    ],
    ids=["T01_dk_sifir", "T02_dk_arti_bir", "T03_dk_arti_bir_yon_kontrolu", "T04_dk_eksi_bir_yon_kontrolu"],
)
def test_kabul_kurallari(kaynak, hedef, ad, beklenen_dk, beklenen_kural):
    dk, sonuc, _ = _degerlendir(kaynak, hedef, ad)
    assert dk == beklenen_dk
    assert sonuc.oneri == "kabul"
    assert sonuc.uygulanan_kural == beklenen_kural
    assert sonuc.belirsizlik_nedenleri == ()


def test_T05_dk_eksi_bir_esik_alti_kabul_degil():
    dk, sonuc, _ = _degerlendir(3, 4, 0.65)
    assert dk == -1
    assert sonuc.oneri != "kabul"  # A1: ret mi belirsiz mi test edilmez


@pytest.mark.parametrize("kaynak, hedef, ad, beklenen_dk", [(2, 4, 1.00, -2), (0, 5, 0.90, -5)],
                         ids=["T06_dk_eksi_iki_ad_bakilmaz", "T07_dk_eksi_bes"])
def test_ret_kurali(kaynak, hedef, ad, beklenen_dk):
    dk, sonuc, gerekce = _degerlendir(kaynak, hedef, ad, tolerans=0.5, genel_ad=True)
    assert dk == beklenen_dk
    assert sonuc.oneri == "ret"
    assert sonuc.uygulanan_kural == "dk_eksi_iki_ve_alti"
    assert sonuc.belirsizlik_nedenleri == ()
    assert "en az 2 düşük" in gerekce and "ad benzerliği" not in gerekce


# ── 8.2 Eşik sınırları ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("kaynak, hedef, ad", [(4, 4, 0.50), (3, 4, 0.69)],
                         ids=["T10_dk_sifir_050_kabul_degil", "T12_dk_eksi_bir_069_kabul_degil"])
def test_esik_alti_kabul_degil(kaynak, hedef, ad):
    _, sonuc, _ = _degerlendir(kaynak, hedef, ad)
    assert sonuc.oneri != "kabul"  # A1


@pytest.mark.parametrize("kaynak, hedef, ad", [(4, 4, 0.51), (3, 4, 0.70)],
                         ids=["T11_dk_sifir_051_kabul", "T13_dk_eksi_bir_070_kabul"])
def test_esik_sinirinda_kabul(kaynak, hedef, ad):
    _, sonuc, _ = _degerlendir(kaynak, hedef, ad)
    assert sonuc.oneri == "kabul"


def test_esik_sinirlari_kayan_nokta_yuvarlamasi():
    # 0.1 + 0.6 = 0.7000000000000001 ve 0.7 - 1e-12 gibi değerler 4 basamağa yuvarlanınca sınırda doğru davranır
    assert _degerlendir(3, 4, 0.7 - 1e-12)[1].oneri == "kabul"
    assert _degerlendir(4, 4, 0.5 + 1e-12)[1].oneri != "kabul"
    assert AD_ESIGI_DK_SIFIR_VE_ARTI == 0.50 and AD_ESIGI_DK_EKSI_BIR == 0.70


def test_T14_esige_yakin_tolerans_acik():
    _, sonuc, gerekce = _degerlendir(4, 4, 0.51, tolerans=0.02)
    assert sonuc.oneri == "belirsiz"
    assert sonuc.belirsizlik_nedenleri == ("esige_yakin",)
    assert "eşiğe yakın" in gerekce


def test_T15_esige_yakin_degil():
    _, sonuc, _ = _degerlendir(3, 4, 0.75, tolerans=0.02)
    assert sonuc.oneri == "kabul"


def test_esige_yakinlik_farki_yuvarlanir():
    # |0.52 − 0.50| kayan noktada 0.020000000000000018; 4 basamağa yuvarlanınca tolerans sınırında kalır
    _, sonuc, _ = _degerlendir(4, 4, 0.52, tolerans=0.02)
    assert "esige_yakin" in sonuc.belirsizlik_nedenleri


def test_tolerans_kapaliyken_esige_yakin_calismaz():
    _, sonuc, _ = _degerlendir(4, 4, 0.51)
    assert sonuc.oneri == "kabul"


# ── 8.3 Skorların ayrılığı ─────────────────────────────────────────────────────

def test_T16_icerik_skoru_esige_girmez():
    _, sonuc, _ = _degerlendir(4, 4, 0.40, icerik=0.95)
    assert sonuc.oneri != "kabul"


def test_T17_celiski_esigi_kapali_icerik_yalnizca_raporlanir():
    _, sonuc, gerekce = _degerlendir(4, 4, 0.80, icerik=0.20)
    assert sonuc.oneri == "kabul"
    assert sonuc.uyarilar == ()
    assert "İçerik benzerliği 0,2000 (bilgi amaçlı)" in gerekce


def test_T18_ad_icerik_celiskisi():
    _, sonuc, _ = _degerlendir(4, 4, 0.80, icerik=0.20, celiski=0.40)
    assert sonuc.oneri == "belirsiz"
    assert sonuc.belirsizlik_nedenleri == ("ad_icerik_celiskisi",)
    assert sonuc.uyarilar == ("icerik_uyumsuzlugu",)


def test_celiski_yalnizca_ad_esigi_gecildiginde():
    # Karar 5: ters yön (ad düşük, içerik yüksek) çelişki sayılmaz
    _, sonuc, _ = _degerlendir(4, 4, 0.40, icerik=0.95, celiski=0.40)
    assert "ad_icerik_celiskisi" not in sonuc.belirsizlik_nedenleri
    assert sonuc.uyarilar == ()


def test_celiski_esigi_acik_icerik_yoksa_calismaz():
    _, sonuc, _ = _degerlendir(4, 4, 0.80, icerik=None, celiski=0.40)
    assert sonuc.oneri == "kabul"


# ── 8.4 Ders adı normalleştirme ve genel adlar ─────────────────────────────────

AD = MetinDifflibYontemi()


@pytest.mark.parametrize(
    "kaynak, hedef",
    [("Programlama I", "PROGRAMLAMA 1"), ("Programlama-1", "Programlama I"),
     ("İşletim Sistemleri", "işletim sistemleri")],
    ids=["T25_roma_rakami_ve_buyuk_harf", "T25_tire_ve_roma_rakami", "T26_turkce_buyuk_i"],
)
def test_ad_normallestirme_esit_adlar(kaynak, hedef):
    assert AD.hesapla(kaynak, hedef) == 1.0


def test_T27_alt_kume_tam_puan_almaz():
    skor = AD.hesapla("Programlama", "Nesne Yönelimli Programlama")
    assert skor < 1.0


def test_karar_4b_ingilizce_adlarda_i_ve_noktasiz_i_ayni():
    assert AD.hesapla("INTRODUCTION TO PROGRAMMING", "Introduction to Programming") == 1.0
    assert _ad_normallestir("  Veri   Yapıları, II ") == "veri yapilari 2"


def test_ad_normallestirme_parser_degerini_degistirmez():
    ad = "Programlama I"
    _ad_normallestir(ad)
    assert ad == "Programlama I"


def test_T28_genel_ad_belirsiz():
    kaynak, hedef = "Seçmeli Ders I", "Mesleki Seçmeli I"
    genel = _genel_ad_mi(kaynak, GENEL) or _genel_ad_mi(hedef, GENEL)
    assert genel
    _, sonuc, _ = _degerlendir(4, 4, 0.99, genel_ad=genel)
    assert sonuc.oneri == "belirsiz"
    assert "genel_ders_adi" in sonuc.belirsizlik_nedenleri


def test_T29_bitirme_projesi_genel_ad_degil():
    ad = "Bitirme Projesi"
    assert not _genel_ad_mi(ad, GENEL)
    skor = AD.hesapla(ad, ad)
    _, sonuc, _ = _degerlendir(4, 4, skor, genel_ad=False)
    assert sonuc.oneri == "kabul"


@pytest.mark.parametrize("ad", ["Seçmeli", "SEÇMELİ 3", "Proje", "Staj II", "Teknik Seçmeli-2", "Alan Dışı Seçmeli"])
def test_genel_adlar(ad):
    assert _genel_ad_mi(ad, GENEL)


@pytest.mark.parametrize("ad", ["Mühendislik Projesi", "Yaz Stajı", "Seçmeli Fizik", None, ""])
def test_genel_olmayan_adlar(ad):
    assert not _genel_ad_mi(ad, GENEL)


def test_genel_ad_listesi_ayarlanabilir():
    assert _genel_ad_mi("Uzmanlık Alan Dersi", ["uzmanlık alan dersi"])
    assert not _genel_ad_mi("Proje", [])


# ── 8.8 Eksik kredi ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("kaynak, hedef, metin",
                         [(None, 4, "kaynak dersin"), (4, None, "hedef dersin"), (None, None, "kaynak ve hedef")],
                         ids=["T50_kaynak_kredi_null", "T51_hedef_kredi_null", "iki_kredi_null"])
def test_kredi_null_belirsiz(kaynak, hedef, metin):
    dk, sonuc, gerekce = _degerlendir(kaynak, hedef, 0.95)
    assert dk is None
    assert sonuc.oneri == "belirsiz"
    assert sonuc.uygulanan_kural == "kredi_hesaplanamadi"
    assert sonuc.belirsizlik_nedenleri == ("kaynak_kredi_yok",)
    assert gerekce.startswith(f"Kredi hesaplanamadı: {metin}")


def test_belirsizlik_nedenleri_sabit_sirada():
    _, sonuc, _ = _degerlendir(4, 4, 0.50, tolerans=0.02, genel_ad=True)
    assert sonuc.belirsizlik_nedenleri == ("genel_ders_adi", "esik_alti_karar_bekliyor", "esige_yakin")


# ── Gerekçe ────────────────────────────────────────────────────────────────────

def test_gerekce_kabul_ornegi():
    _, _, gerekce = _degerlendir(4, 4, 0.82, icerik=0.77)
    assert gerekce == "Kredi farkı 0; ders adı benzerliği 0,8200 > 0,50. İçerik benzerliği 0,7700 (bilgi amaçlı)."


def test_gerekce_esik_alti_ornegi():
    _, _, gerekce = _degerlendir(3, 4, 0.65)
    assert gerekce == "Kredi farkı −1; ders adı benzerliği 0,6500 < 0,70. Eşik altı durumlar için karar bekleniyor."


def test_gerekce_ret_ve_arti_kredi():
    assert _degerlendir(2, 4, 0.9)[2] == "Kredi farkı −2; kaynak kredisi hedef kredisinden en az 2 düşük."
    assert _degerlendir(5, 4, 0.9)[2].startswith("Kredi farkı +1; ders adı benzerliği 0,9000 > 0,50.")


def test_gerekce_dort_basamak_sinir_tutarliligi():
    # Karar 11: 0,5040 iki basamakta "0,50 > 0,50" görünürdü
    _, _, gerekce = _degerlendir(4, 4, 0.504)
    assert "0,5040 > 0,50" in gerekce


# ── Benzerlik yöntemi arayüzleri ───────────────────────────────────────────────

def test_yontemler_arayuzlere_uyar():
    assert isinstance(MetinDifflibYontemi(), AdBenzerligiYontemi)
    assert isinstance(SabitIcerikYontemi(0.5), IcerikBenzerligiYontemi)
    assert isinstance(IcerikYok(), IcerikBenzerligiYontemi)
    assert MetinDifflibYontemi.ad == "metin-difflib-0.1"


def test_sabit_icerik_yontemi():
    yontem = SabitIcerikYontemi(0.5, bilesenler={"konular": 0.9})
    assert yontem.hesapla("aciklama", "a", "b") == 0.5
    assert yontem.hesapla("konular", ["a"], ["b"]) == 0.9
    assert IcerikYok().hesapla("aciklama", "a", "b") is None
