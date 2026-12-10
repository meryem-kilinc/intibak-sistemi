"""Matching kural katmanı: kredi kuralı, eşikler, belirsizlik, genel ad ve ad normalleştirme.

Senaryolar: T01–T18, T25–T29, T50–T51; v0.3 içerik yöntemi birim testleri: U24, T67, T68, U27 doğrulamaları. Kural testlerinde ad ve içerik skorları sabit verilir; gerçek ad
benzerliği yöntemi yalnızca T25–T29'da kullanılır.
"""

import pytest

from app.agents.matching.benzerlik import (
    AdBenzerligiYontemi,
    IcerikBenzerligiYontemi,
    IcerikYok,
    KelimeJaccardYontemi,
    Kodlayici,
    KodlayiciIcerikYontemi,
    KullanilamayanKodlayici,
    MetinDifflibYontemi,
    SabitIcerikYontemi,
    _ad_normallestir,
    _ad_parcalari,
    _icerik_metni_hazirla,
)
from app.agents.matching.kurallar import (
    AD_ESIGI_DK_EKSI_BIR,
    AD_ESIGI_DK_SIFIR_VE_ARTI,
    _delta_k,
    _farkli_ders_numaralari,
    _genel_ad_mi,
    _gerekce,
    _kurali_uygula,
    _yuvarla,
)
from app.agents.matching.sozlesme import VARSAYILAN_GENEL_AD_IFADELERI, BelirsizlikKodu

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
    assert "en az 2 düşük" in gerekce and "Ders adı benzerliği bu kuralda kullanılmaz" in gerekce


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
    assert _degerlendir(2, 4, 0.9)[2] == ("Kredi farkı −2; kaynak kredisi hedef kredisinden en az 2 düşük. "
                                          "Ders adı benzerliği bu kuralda kullanılmaz.")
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


# ── v0.2: kelime tabanlı ad benzerliği (M21) ve numaralı ders kontrolü (M20) ───

JACCARD = KelimeJaccardYontemi()


def _adlarla(kaynak_adi, hedef_adi, kaynak_kredi=4, hedef_kredi=4, yontem=JACCARD):
    """Gerçek ad yöntemi + M17 + M20 ile kural katmanını çalıştırır (ajanın sırasıyla)."""
    dk = _delta_k(kaynak_kredi, hedef_kredi)
    ad = None if dk is not None and dk <= -2 else _yuvarla(yontem.hesapla(kaynak_adi, hedef_adi))
    numaralar = _farkli_ders_numaralari(kaynak_adi, hedef_adi)
    genel = _genel_ad_mi(kaynak_adi, GENEL) or _genel_ad_mi(hedef_adi, GENEL)
    sonuc = _kurali_uygula(dk, ad, None, genel, ders_numarasi_farkli=numaralar is not None)
    return ad, sonuc, _gerekce(kaynak_kredi, hedef_kredi, dk, ad, None, sonuc, numaralar)


def test_yeni_yontem_arayuze_uyar():
    assert isinstance(JACCARD, AdBenzerligiYontemi)
    assert KelimeJaccardYontemi.ad == "kelime-jaccard-0.1"


def test_T58_numaralar_farkli_belirsiz():
    ad, sonuc, gerekce = _adlarla("Matematik I", "Matematik II")
    assert ad == 1.0
    assert sonuc.oneri == "belirsiz"
    assert sonuc.uygulanan_kural == "dk_sifir_veya_arti"
    assert sonuc.belirsizlik_nedenleri == ("ders_numarasi_farkli",)
    assert gerekce == ("Kredi farkı 0; ders adı benzerliği 1,0000 > 0,50. "
                       "Ders numaraları farklı (1 / 2); otomatik kabul önerilmez.")


def test_T59_yalnizca_biri_numarali_m20_uygulanmaz():
    ad, sonuc, _ = _adlarla("Görsel Programlama I", "Görsel Programlama", 5, 4)
    assert ad == 1.0
    assert sonuc.oneri == "kabul" and sonuc.belirsizlik_nedenleri == ()


def test_T60_dk_eksi_iki_numara_farkli_yine_ret():
    ad, sonuc, gerekce = _adlarla("Fizik I", "Fizik II", 2, 4)
    assert ad is None
    assert sonuc.oneri == "ret" and sonuc.uygulanan_kural == "dk_eksi_iki_ve_alti"
    assert sonuc.belirsizlik_nedenleri == ()
    assert "Ders adı benzerliği bu kuralda kullanılmaz." in gerekce


def test_T61_ortak_kelimeler_yarim_kabul_degil():
    ad, sonuc, _ = _adlarla("Sistem Analizi ve Tasarımı", "Algoritma Analizi ve Tasarımı", 5, 4)
    assert ad == 0.5
    assert sonuc.oneri != "kabul"


def test_T62_dolgu_kelimesi_atilir():
    ad, sonuc, _ = _adlarla("Veri Yapıları ve Algoritma", "Veri Yapıları", 6, 4)
    assert ad == 0.6667
    assert sonuc.oneri == "kabul"


def test_T63_ekler_koklestirilmez():
    ad, _, _ = _adlarla("Bilgisayar Programlama I", "Bilgisayar Programlamaya Giriş")
    assert ad == 0.25


@pytest.mark.parametrize("kaynak, hedef, beklenen", [
    ("Programlama I", "PROGRAMLAMA 1", 1.0),
    ("İşletim Sistemleri", "işletim sistemleri", 1.0),
    ("Programlama", "Nesne Yönelimli Programlama", 1 / 3),
], ids=["T25_jaccard", "T26_jaccard", "T27_jaccard_ucte_bir"])
def test_T25_T27_yeni_yontemle(kaynak, hedef, beklenen):
    assert JACCARD.hesapla(kaynak, hedef) == pytest.approx(beklenen)


def test_T28_yeni_yontemle_genel_ad_belirsiz():
    _, sonuc, _ = _adlarla("Seçmeli Ders I", "Mesleki Seçmeli I")
    assert sonuc.oneri == "belirsiz"
    assert "genel_ders_adi" in sonuc.belirsizlik_nedenleri


def test_T29_yeni_yontemle_bitirme_projesi_kabul():
    ad, sonuc, _ = _adlarla("Bitirme Projesi", "Bitirme Projesi")
    assert ad == 1.0 and sonuc.oneri == "kabul"


def test_yalnizca_noktalama_olan_adlar_sifir():
    assert JACCARD.hesapla("-", ".") == 0.0


def test_dolgu_kelimeleri_normallestirilmis_hâlleriyle_atilir():
    assert JACCARD.hesapla("Mühendisler İÇİN Matematik", "Mühendisler Matematik") == 1.0
    assert JACCARD.hesapla("Ölçme ile Değerlendirme", "Ölçme Değerlendirme") == 1.0
    assert JACCARD.hesapla("Seç Fizik", "Fizik") == 1.0
    # Yalnızca dolgu kelimesinden oluşan adlar: iki küme de boş
    assert JACCARD.hesapla("Seçmeli", "Seçmeli") == 0.0


def test_jaccard_sondaki_sayi_benzerlige_girmez_ve_kume_kullanir():
    assert JACCARD.hesapla("Fizik 1", "Fizik 2") == 1.0
    assert JACCARD.hesapla("Veri Veri Yapıları", "Veri Yapıları") == 1.0


def test_m20_difflib_yontemiyle_de_calisir():
    ad, sonuc, _ = _adlarla("Matematik I", "Matematik II", yontem=MetinDifflibYontemi())
    assert ad < 1.0
    assert sonuc.oneri == "belirsiz"
    assert sonuc.belirsizlik_nedenleri == ("ders_numarasi_farkli",)


@pytest.mark.parametrize("kaynak, hedef, beklenen", [
    ("Fizik 01", "Fizik 1", None),
    ("Fizik 01", "FİZİK II", (1, 2)),
    ("Fizik-3", "Fizik IV", (3, 4)),
    ("Fizik", "Fizik", None),
    ("Fizik I", "Fizik", None),
    (None, "Fizik II", None),
], ids=["sifirli_ayni", "sifirli_farkli", "tire_ve_roma", "numarasiz", "tek_taraf", "null_ad"])
def test_ders_numaralari_sayi_olarak_karsilastirilir(kaynak, hedef, beklenen):
    assert _farkli_ders_numaralari(kaynak, hedef) == beklenen


def test_roma_rakami_siniri_I_IV():
    # V ve üstü sayıya çevrilmez; M20 uygulanmaz (sınır sonraki bir karar)
    assert _ad_parcalari("Matematik V") == (["matematik", "v"], None)
    assert _farkli_ders_numaralari("Matematik V", "Matematik VI") is None


def test_ad_parcalari():
    assert _ad_parcalari("Fizik II") == (["fizik"], 2)
    assert _ad_parcalari("Fizik") == (["fizik"], None)
    assert _ad_parcalari(None) == ([], None)


def test_kredi_yokken_ders_numarasi_farkli_eklenir():
    ad, sonuc, gerekce = _adlarla("Fizik I", "Fizik II", None, 4)
    assert sonuc.oneri == "belirsiz" and sonuc.uygulanan_kural == "kredi_hesaplanamadi"
    assert sonuc.belirsizlik_nedenleri == ("kaynak_kredi_yok", "ders_numarasi_farkli")
    assert gerekce == ("Kredi hesaplanamadı: kaynak dersin yerel kredisi yok. Ders adı benzerliği 1,0000. "
                       "Ders numaraları farklı (1 / 2); otomatik kabul önerilmez.")


def test_belirsizlik_kodlari_sozlesme_5_sirasinda():
    assert [k.value for k in BelirsizlikKodu] == [
        "kaynak_kredi_yok", "genel_ders_adi", "ders_numarasi_farkli",
        "esik_alti_karar_bekliyor", "esige_yakin", "ad_icerik_celiskisi"]
    sonuc = _kurali_uygula(0, 0.50, None, True, 0.02, None, ders_numarasi_farkli=True)
    assert sonuc.belirsizlik_nedenleri == (
        "genel_ders_adi", "ders_numarasi_farkli", "esik_alti_karar_bekliyor", "esige_yakin")


def test_genel_ad_ve_numara_birlikte():
    _, sonuc, gerekce = _adlarla("Seçmeli Ders I", "Seçmeli Ders II")
    assert sonuc.belirsizlik_nedenleri == ("genel_ders_adi", "ders_numarasi_farkli")
    assert gerekce.index("Ders adı genel") < gerekce.index("Ders numaraları farklı")


# ── v0.3: içerik metni hazırlama (U24) ve kodlayıcıyla içerik yöntemi (U23–U26) ─

class SozlukKodlayici:
    """Sahte kodlayıcı: metne göre sözlükten sabit vektör döndürür ve çağrıları kaydeder."""
    ad = "sahte-kodlayici"

    def __init__(self, vektorler):
        self.vektorler = vektorler
        self.cagrilar = []

    def kodla(self, metinler):
        self.cagrilar.append(list(metinler))
        return [self.vektorler[metin] for metin in metinler]


@pytest.mark.parametrize("deger, beklenen", [
    (None, None), ("  Açıklama  ", "Açıklama"), ("   ", None), ("", None),
    (["  A ", "", "B"], "A\nB"), ([], None), (["  "], None), (["B", "A"], "B\nA"),
], ids=["null", "metin", "bosluk", "bos", "liste", "bos_liste", "bosluk_liste", "sira_korunur"])
def test_U24_icerik_metni_hazirlama(deger, beklenen):
    assert _icerik_metni_hazirla(deger) == beklenen


def test_kodlayici_arayuzleri():
    assert isinstance(SozlukKodlayici({}), Kodlayici)
    assert isinstance(KullanilamayanKodlayici("x"), Kodlayici)
    yontem = KodlayiciIcerikYontemi(SozlukKodlayici({}))
    assert isinstance(yontem, IcerikBenzerligiYontemi)
    assert yontem.ad == "sahte-kodlayici"  # U29: aynen


def test_U30_kullanilamayan_kodlayici_hep_hata_verir():
    kodlayici = KullanilamayanKodlayici("model kapalı")
    assert kodlayici.ad == "kullanilamaz"
    with pytest.raises(RuntimeError, match="model kapalı"):
        kodlayici.kodla(["a"])


def _kodlayici_yontemi(vektorler):
    yontem = KodlayiciIcerikYontemi(SozlukKodlayici(vektorler))
    yontem.hazirla(list(vektorler))
    return yontem


def test_T67_normalize_olmayan_vektorler_olcekten_bagimsiz():
    yontem = _kodlayici_yontemi({"a": [3.0, 4.0], "b": [6.0, 8.0], "c": [4.0, 3.0]})
    assert yontem.hesapla("aciklama", "a", "b") == 1.0
    # [3,4]·[4,3] / (5·5) = 24/25
    assert yontem.hesapla("aciklama", "a", "c") == pytest.approx(0.96)


def test_T68_ters_yonlu_vektorler_sifir():
    yontem = _kodlayici_yontemi({"a": [1.0, 2.0], "b": [-1.0, -2.0], "c": [2.0, -1.0]})
    assert yontem.hesapla("aciklama", "a", "b") == 0.0
    assert yontem.hesapla("aciklama", "a", "c") == 0.0  # dik: 0


def test_U26_kosinus_birin_ustune_cikmaz():
    yontem = _kodlayici_yontemi({"a": [0.1] * 7, "b": [0.1] * 7})
    assert yontem.hesapla("aciklama", "a", "b") <= 1.0


def test_hesapla_listeleri_ve_bosluklari_U24_ile_hazirlar():
    yontem = _kodlayici_yontemi({"A\nB": [1.0, 0.0], "A": [1.0, 1.0]})
    assert yontem.hesapla("konular", ["  A ", "", "B"], [" A\nB "]) == 1.0
    assert yontem.hesapla("konular", ["  "], ["A"]) is None
    assert yontem.hesapla("aciklama", "A", "   ") is None


def test_hesapla_hazirla_olmadan_hata_verir():
    yontem = KodlayiciIcerikYontemi(SozlukKodlayici({"a": [1.0]}))
    with pytest.raises(RuntimeError):
        yontem.hesapla("aciklama", "a", "a")
    yontem.hazirla(["a"])
    with pytest.raises(RuntimeError):
        yontem.hesapla("aciklama", "a", "kodlanmamış metin")


def test_hazirla_benzersiz_metinleri_bir_kez_ve_sirayla_gonderir():
    kodlayici = SozlukKodlayici({"b": [1.0], "a": [2.0], "c": [3.0]})
    KodlayiciIcerikYontemi(kodlayici).hazirla(["b", "a", "b", "c", "a"])
    assert kodlayici.cagrilar == [["b", "a", "c"]]


def test_hazirla_metin_yoksa_kodlayiciyi_cagirmaz():
    kodlayici = SozlukKodlayici({})
    KodlayiciIcerikYontemi(kodlayici).hazirla([])
    assert kodlayici.cagrilar == []


class SabitSonucKodlayici:
    ad = "sabit-sonuc"

    def __init__(self, sonuc):
        self.sonuc = sonuc

    def kodla(self, metinler):
        return self.sonuc


@pytest.mark.parametrize("sonuc", [
    [[1.0, 0.0]],                                   # eksik vektör
    [[1.0, 0.0], [0.0, 1.0], [1.0, 1.0]],           # fazla vektör
    [[1.0, 0.0], [1.0, 0.0, 0.0]],                  # farklı boyut
    [[], []],                                       # sıfır boyut
    [[1.0, 0.0], [0.0, 0.0]],                       # sıfır vektör
    [[1.0, float("nan")], [1.0, 0.0]],              # nan
    [[1.0, float("inf")], [1.0, 0.0]],              # sonsuz
    None,                                           # vektör listesi değil
], ids=["eksik", "fazla", "farkli_boyut", "sifir_boyut", "sifir_vektor", "nan", "sonsuz", "none"])
def test_U27_hazirla_gecersiz_sonucu_reddeder(sonuc):
    with pytest.raises((ValueError, TypeError)):
        KodlayiciIcerikYontemi(SabitSonucKodlayici(sonuc)).hazirla(["a", "b"])


def test_sabit_icerik_yontemi_bos_tarafta_none():
    yontem = SabitIcerikYontemi(0.5)
    assert yontem.hesapla("aciklama", "   ", "b") is None
    assert yontem.hesapla("konular", ["a"], ["  ", ""]) is None
