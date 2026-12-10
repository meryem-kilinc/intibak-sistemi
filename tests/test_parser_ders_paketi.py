"""Ders bilgi paketi ayrıştırıcısı. Bütün belgeler sentetiktir."""

import pytest

from app.agents.parser import ayristir, ders_paketi, ortak
from app.agents.parser.pdf_okuyucu import PdfIcerigi
from app.agents.parser.sozlesme import (
    AyrismaDurumu,
    BelgeTuru,
    DersPaketiCiktisi,
    HataKodu,
    ParserGirdisi,
    UyariKodu,
)
from pdf_uretici import Sayfa, pdf_yaz

BASLIK = ["Örnek Üniversitesi", "Bilgisayar Mühendisliği Bölümü"]
TAM_DERS = [
    "Ders Kodu: BLM101",
    "Dersin Adı: Programlamaya Giriş",
    "Kredi: 4   AKTS: 6",
    "Dersin İçeriği",
    "Programlama temelleri, algoritmalar ve",
    "temel veri yapıları.",
    "Haftalık Konular",
    "1. Hafta: Algoritma temelleri",
    "2. Hafta: Değişkenler",
    "3. Hafta: Kontrol yapıları",
    "Öğrenme Çıktıları",
    "1. Temel algoritmalar geliştirebilme",
    "2. Basit programlar yazabilme",
    "Kaynaklar",
    "Örnek Kitap, 2020",
]


def _ayristir(yol) -> DersPaketiCiktisi:
    cikti = ayristir(ParserGirdisi(belge_turu=BelgeTuru.ders_bilgi_paketi, dosya_yolu=str(yol)))
    assert isinstance(cikti, DersPaketiCiktisi)
    DersPaketiCiktisi.model_validate(cikti.sozlesme_json())
    return cikti


def _uyarilar(cikti):
    return {(u.kod, u.ders_kodu) for u in cikti.uyarilar}


def _tek_sayfa(tmp_path, satirlar, ad="paket.pdf"):
    sayfa = Sayfa()
    sayfa.satirlar(50, 800, satirlar)
    return _ayristir(pdf_yaz(tmp_path / ad, [sayfa]))


def test_tam_ders_paketi(tmp_path):
    cikti = _tek_sayfa(tmp_path, BASLIK + TAM_DERS)

    assert cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi and cikti.uyarilar == []
    assert (cikti.kurum, cikti.bolum) == ("Örnek Üniversitesi", "Bilgisayar Mühendisliği")
    ders = cikti.dersler[0]
    assert (ders.ders_kodu, ders.ders_adi, ders.yerel_kredi, ders.akts) == ("BLM101", "Programlamaya Giriş", 4, 6.0)
    assert ders.ders_aciklamasi == "Programlama temelleri, algoritmalar ve temel veri yapıları."
    assert ders.haftalik_konular == ["Algoritma temelleri", "Değişkenler", "Kontrol yapıları"]
    assert ders.ogrenme_ciktilari == ["Temel algoritmalar geliştirebilme", "Basit programlar yazabilme"]
    assert ders.guven_skoru == 0.9  # ETIKET yöntemi × 6/6
    k = ders.alan_kanitlari
    assert k.ders_kodu[0].metin == "Ders Kodu: BLM101" and k.ders_kodu[0].sayfa == 1
    assert k.yerel_kredi[0].metin == "Kredi: 4 AKTS: 6"
    assert [x.sayfa for x in k.haftalik_konular] == [1]
    # "Kaynaklar" bölümü hiçbir alana karışmaz
    assert "Örnek Kitap" not in str(cikti.sozlesme_json()["dersler"])


def test_ders_aciklamasi_bulunmamasi(tmp_path):
    satirlar = [s for s in TAM_DERS if s not in ("Dersin İçeriği", "Programlama temelleri, algoritmalar ve", "temel veri yapıları.")]
    cikti = _tek_sayfa(tmp_path, BASLIK + satirlar)

    ders = cikti.dersler[0]
    assert ders.ders_aciklamasi is None and ders.alan_kanitlari.ders_aciklamasi is None
    assert ders.guven_skoru == 0.75  # 0.90 × 5/6
    assert cikti.ayrisma_durumu == AyrismaDurumu.kismi
    assert _uyarilar(cikti) == {(UyariKodu.ders_aciklamasi_bulunamadi, "BLM101")}


def test_aciklama_yalnizca_amactan_alinirsa_uyari(tmp_path):
    satirlar = ["Dersin Amacı" if s == "Dersin İçeriği" else s for s in TAM_DERS]
    cikti = _tek_sayfa(tmp_path, BASLIK + satirlar)
    assert cikti.dersler[0].ders_aciklamasi == "Programlama temelleri, algoritmalar ve temel veri yapıları."
    assert _uyarilar(cikti) == {(UyariKodu.aciklama_amactan_alindi, "BLM101")}


def test_haftalik_konular_farkli_sayfalarda(tmp_path):
    s1, s2 = Sayfa(), Sayfa()
    s1.satirlar(50, 800, BASLIK + TAM_DERS[:9] + ["Sayfa 1/2"])  # 1. ve 2. hafta ilk sayfada
    s2.satirlar(50, 800, ["Sayfa 2/2", "3. Hafta: Kontrol yapıları ve", "döngüler", "4. Hafta: Fonksiyonlar"] + TAM_DERS[10:])
    cikti = _ayristir(pdf_yaz(tmp_path / "paket.pdf", [s1, s2]))

    ders = cikti.dersler[0]
    assert ders.haftalik_konular == ["Algoritma temelleri", "Değişkenler", "Kontrol yapıları ve döngüler", "Fonksiyonlar"]
    assert [(k.sayfa, k.metin) for k in ders.alan_kanitlari.haftalik_konular] == [
        (1, "1. Hafta: Algoritma temelleri 2. Hafta: Değişkenler"),
        (2, "3. Hafta: Kontrol yapıları ve döngüler 4. Hafta: Fonksiyonlar"),
    ]
    assert [k.sayfa for k in ders.alan_kanitlari.ogrenme_ciktilari] == [2]
    assert cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi


def test_ogrenme_ciktilari_bulunmamasi(tmp_path):
    cikti = _tek_sayfa(tmp_path, BASLIK + TAM_DERS[:10] + ["Kaynaklar", "Örnek Kitap"])

    ders = cikti.dersler[0]
    assert ders.ogrenme_ciktilari is None  # boş liste değil null
    assert ders.alan_kanitlari.ogrenme_ciktilari is None
    assert _uyarilar(cikti) == {(UyariKodu.ogrenme_ciktilari_bulunamadi, "BLM101")}
    assert cikti.sozlesme_json()["dersler"][0]["ogrenme_ciktilari"] is None


def test_tablo_bicimindeki_ders_bilgileri_ve_haftalik_plan(tmp_path):
    sayfa = Sayfa()
    y = sayfa.satirlar(50, 800, BASLIK)
    y = sayfa.tablo(50, y, [150, 250], [
        ["Dersin Kodu", "BLM201"],
        ["Dersin Adı", "Nesne Yönelimli Programlama"],
        ["T+U+K", "2+2+3"],
        ["AKTS", "5"],
        ["Dersin İçeriği", "Sınıflar, nesneler ve kalıtım."],
    ]) - 20
    y = sayfa.satirlar(50, y, ["Haftalık Ders Planı"])
    y = sayfa.tablo(50, y, [50, 350], [["Hafta", "Konular"], ["1", "Sınıflar"], ["2", "Kalıtım"]]) - 20
    sayfa.satirlar(50, y, ["Learning Outcomes", "- Sınıf tasarlayabilme", "- Kalıtımı kullanabilme"])
    cikti = _ayristir(pdf_yaz(tmp_path / "paket.pdf", [sayfa]))

    ders = cikti.dersler[0]
    assert (ders.ders_kodu, ders.ders_adi, ders.yerel_kredi, ders.akts) == ("BLM201", "Nesne Yönelimli Programlama", 3, 5.0)
    assert ders.ders_aciklamasi == "Sınıflar, nesneler ve kalıtım."
    assert ders.haftalik_konular == ["Sınıflar", "Kalıtım"]
    assert ders.ogrenme_ciktilari == ["Sınıf tasarlayabilme", "Kalıtımı kullanabilme"]
    assert cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi


def test_bir_pdfte_birden_fazla_ders(tmp_path):
    ikinci = [s.replace("BLM101", "BLM102").replace("Programlamaya Giriş", "Veri Yapıları") for s in TAM_DERS]
    cikti = _tek_sayfa(tmp_path, BASLIK + TAM_DERS + ikinci)
    assert [(d.ders_kodu, d.ders_adi) for d in cikti.dersler] == [("BLM101", "Programlamaya Giriş"), ("BLM102", "Veri Yapıları")]
    assert all(d.haftalik_konular and d.ogrenme_ciktilari for d in cikti.dersler)


def test_etiketsiz_baslikli_ders(tmp_path):
    satirlar = BASLIK + ["BLM301 - İşletim Sistemleri", "Ders Açıklaması: Süreçler ve bellek yönetimi.",
                         "Weekly Topics", "Week 1 Süreçler", "Week 2 Bellek"]
    ders = _tek_sayfa(tmp_path, satirlar).dersler[0]
    assert (ders.ders_kodu, ders.ders_adi) == ("BLM301", "İşletim Sistemleri")
    assert ders.ders_aciklamasi == "Süreçler ve bellek yönetimi."
    assert ders.haftalik_konular == ["Süreçler", "Bellek"]


def test_ondalikli_kredi_ve_eksik_kredi(tmp_path):
    satirlar = [("Kredi: 2,5" if s.startswith("Kredi") else s) for s in TAM_DERS]
    cikti = _tek_sayfa(tmp_path, BASLIK + satirlar)
    assert cikti.dersler[0].yerel_kredi is None
    assert _uyarilar(cikti) == {(UyariKodu.ondalikli_kredi, "BLM101")}

    satirlar = [s for s in TAM_DERS if not s.startswith("Kredi")]
    cikti = _tek_sayfa(tmp_path, BASLIK + satirlar, ad="eksik.pdf")
    assert cikti.dersler[0].yerel_kredi is None and cikti.dersler[0].akts is None
    assert _uyarilar(cikti) == {(UyariKodu.yerel_kredi_bulunamadi, "BLM101")}


def test_ders_bulunamazsa_basarisiz(tmp_path):
    cikti = _tek_sayfa(tmp_path, ["Bu belgede ders bilgisi yok."])
    assert cikti.ayrisma_durumu == AyrismaDurumu.basarisiz and cikti.hata_kodu == HataKodu.ders_bulunamadi


@pytest.mark.parametrize(
    "hazirla, beklenen",
    [
        (lambda yol: yol.write_bytes(b"%PDF-1.4\nbozuk"), HataKodu.bozuk_pdf),
        (lambda yol: pdf_yaz(yol, [Sayfa().metin(50, 800, "x")], sifreli=True), HataKodu.sifreli_pdf),
        (lambda yol: pdf_yaz(yol, [Sayfa()]), HataKodu.bos_pdf),
        (lambda yol: pdf_yaz(yol, [Sayfa().goruntu()]), HataKodu.goruntu_tabanli_pdf),
    ],
    ids=["bozuk", "sifreli", "bos_pdf", "goruntu_tabanli"],
)
def test_okunamayan_belge_basarisiz_cikti_doner(tmp_path, hazirla, beklenen):
    yol = tmp_path / "paket.pdf"
    hazirla(yol)
    cikti = _ayristir(yol)
    assert (cikti.ayrisma_durumu, cikti.hata_kodu, cikti.dersler) == (AyrismaDurumu.basarisiz, beklenen, [])


# ── G5.1.1: tek bir dersin geçersiz alanı paketin geri kalanını düşürmez ──────────

UZUN_AD = "Uzun " * 64  # 320 karakter; sözleşmede ders_adi en fazla 300
GOVDE = TAM_DERS[3:]   # Açıklama, haftalık konular, öğrenme çıktıları, kaynaklar


def _ders_satirlari(kod, ad, kredi="Kredi: 4   AKTS: 6"):
    return ([f"Ders Kodu: {kod}"] if kod else []) + [f"Dersin Adı: {ad}", kredi] + GOVDE


def _kucuk_yazili(tmp_path, satirlar):
    # 320 karakterlik satır sayfaya sığsın diye küçük punto; ayrıştırma yazı boyutundan bağımsızdır.
    sayfa = Sayfa()
    sayfa.satirlar(20, 800, satirlar, aralik=4, boyut=2)
    return _ayristir(pdf_yaz(tmp_path / "paket.pdf", [sayfa]))


def _ozet(ders):
    return (ders.ders_kodu, ders.ders_adi, ders.yerel_kredi, ders.akts, ders.ders_aciklamasi is not None,
            ders.haftalik_konular is not None, ders.ogrenme_ciktilari is not None)


def test_uzun_ders_adi_yalnizca_adi_bosaltir(tmp_path):
    cikti = _kucuk_yazili(tmp_path, BASLIK + _ders_satirlari("BLM101", UZUN_AD))

    assert cikti.ayrisma_durumu == AyrismaDurumu.kismi and cikti.hata_kodu is None
    ders = cikti.dersler[0]
    assert _ozet(ders) == ("BLM101", None, 4, 6.0, True, True, True)
    assert ders.guven_skoru == 0.75  # 0.90 × 5/6: boşaltılan alan bulunan sayılmaz
    assert [(u.kod, u.ders_kodu, u.alan) for u in cikti.uyarilar] == [
        (UyariKodu.ders_adi_bulunamadi, "BLM101", "ders_adi")]
    assert "Uzun" not in cikti.uyarilar[0].mesaj
    # Kanıt güvenliği değişmez: kaynak satırın kanıtı sözleşme sınırında kısaltılmış olarak kalır.
    assert all(len(k.metin) <= 300 for k in ders.alan_kanitlari.ders_adi)


def test_iki_dersli_pakette_ikinci_dersin_uzun_adi_birinciyi_etkilemez(tmp_path):
    cikti = _kucuk_yazili(tmp_path, BASLIK + _ders_satirlari("BLM101", "Programlamaya Giriş")
                          + _ders_satirlari("BLM102", UZUN_AD, "Kredi: 3   AKTS: 5"))

    assert [_ozet(d) for d in cikti.dersler] == [
        ("BLM101", "Programlamaya Giriş", 4, 6.0, True, True, True),
        ("BLM102", None, 3, 5.0, True, True, True),
    ]
    assert [(u.kod, u.ders_kodu) for u in cikti.uyarilar] == [(UyariKodu.ders_adi_bulunamadi, "BLM102")]


def test_birden_fazla_hatali_ders_gecerli_dersleri_dusurmez(tmp_path):
    cikti = _kucuk_yazili(tmp_path, BASLIK
                          + _ders_satirlari("BLM101", UZUN_AD)
                          + _ders_satirlari("BLM102", "Veri Yapıları", "Kredi: 3   AKTS: 5")
                          + _ders_satirlari("BLM103", UZUN_AD, "Kredi: 45   AKTS: 85")
                          + _ders_satirlari("BLM104", "Algoritmalar"))

    assert [_ozet(d) for d in cikti.dersler] == [
        ("BLM101", None, 4, 6.0, True, True, True),
        ("BLM102", "Veri Yapıları", 3, 5.0, True, True, True),
        ("BLM103", None, None, None, True, True, True),
        ("BLM104", "Algoritmalar", 4, 6.0, True, True, True),
    ]
    assert sorted((u.kod.value, u.ders_kodu) for u in cikti.uyarilar) == [
        ("ders_adi_bulunamadi", "BLM101"), ("ders_adi_bulunamadi", "BLM103"), ("yerel_kredi_bulunamadi", "BLM103")]


def test_kodsuz_dersin_adi_gecersizse_ders_uyariyla_atlanir(tmp_path):
    cikti = _kucuk_yazili(tmp_path, BASLIK + _ders_satirlari(None, UZUN_AD))
    # Ne kod ne geçerli ad kaldı: ders sözleşmede yer alamaz; paket başka ders içermediği için başarısızdır.
    assert (cikti.ayrisma_durumu, cikti.hata_kodu) == (AyrismaDurumu.basarisiz, HataKodu.ders_bulunamadi)


def test_normal_paket_davranisi_degismez(tmp_path):
    cikti = _tek_sayfa(tmp_path, BASLIK + TAM_DERS)
    assert cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi and cikti.uyarilar == []
    assert _ozet(cikti.dersler[0]) == ("BLM101", "Programlamaya Giriş", 4, 6.0, True, True, True)
    assert cikti.dersler[0].guven_skoru == 0.90


def test_beklenmeyen_programlama_hatasi_gizlenmez(tmp_path, monkeypatch, caplog):
    def bozuk_akts_oku(deger):
        raise RuntimeError("programlama hatası")

    monkeypatch.setattr(ortak, "akts_oku", bozuk_akts_oku)
    cikti = _tek_sayfa(tmp_path, BASLIK + TAM_DERS)

    assert (cikti.ayrisma_durumu, cikti.hata_kodu) == (AyrismaDurumu.basarisiz, HataKodu.beklenmeyen_hata)
    assert any(kayit.exc_info and kayit.exc_info[0] is RuntimeError for kayit in caplog.records)


def test_model_duzeyindeki_dogrulama_hatasi_yutulmaz():
    ayristirici = ders_paketi._Ayristirici(PdfIcerigi(sayfalar=[]))
    with pytest.raises(ValueError):  # Kod ve ad hiç yok: alan değil model kuralı; ele alınmaz, yukarı iletilir
        ayristirici._ders_ciktisi(ders_paketi._Ders())


# ── G5.2 / K2: ders başlığına benzeyen mevzuat/tarih satırları ders üretmez ──────

def test_baslikli_paket_mevzuat_ve_tarih_satirlarindan_ders_uretmez(tmp_path):
    cikti = _tek_sayfa(tmp_path, BASLIK + ["BLM101 - Programlamaya Giriş", "Kredi: 4   AKTS: 6"] + GOVDE
                       + ["BLM102 - Veri Yapıları", "Kredi: 3   AKTS: 5"] + GOVDE
                       + ["MADDE 1234: Bu yönetmelik hükümleri uygulanır.", "ŞUBAT 2024 - tarihinde güncellenmiştir.",
                          "YÖK 2547 - Sayılı Kanun"])
    assert [(d.ders_kodu, d.ders_adi, d.yerel_kredi) for d in cikti.dersler] == [
        ("BLM101", "Programlamaya Giriş", 4), ("BLM102", "Veri Yapıları", 3)]
    assert not any(u.ders_kodu in ("MADDE1234", "ŞUBAT2024", "YÖK2547") for u in cikti.uyarilar)


# ── 0.2.0: katalog biçimi — "KOD - AD (T–U–K–AKTS)" + başlıksız açıklama + "Kaynaklar:" ──

KATALOG = [
    "1. YARIYIL",
    "BLM101 - PROGRAMLAMAYA GİRİŞ (3–2–4–3)",
    "Algoritma kavramı, akış diyagramları ve",
    "temel programlama yapıları.",
    "Kaynaklar: Örnek Kitap, 2020.",
    "BLM103 - MATEMATİK I (4–0–4–8)",
    "Limit, türev ve integral.",
    "Kaynaklar: Örnek Kitap, 2019.",
]


def _katalog_uyarilari(cikti):
    return sorted((u.kod.value, u.ders_kodu) for u in cikti.uyarilar)


def test_parser_surumu_katalog_destegiyle_yukseltildi():
    assert ders_paketi.PARSER_SURUMU == "ders-paketi-0.2.0"


def test_katalog_bicimi_kredi_akts_ve_ortulu_aciklama(tmp_path):
    cikti = _tek_sayfa(tmp_path, BASLIK + KATALOG)

    assert [(d.ders_kodu, d.ders_adi, d.yerel_kredi, d.akts) for d in cikti.dersler] == [
        ("BLM101", "PROGRAMLAMAYA GİRİŞ", 4, 3.0), ("BLM103", "MATEMATİK I", 4, 8.0)]
    assert [d.ders_aciklamasi for d in cikti.dersler] == [
        "Algoritma kavramı, akış diyagramları ve temel programlama yapıları.", "Limit, türev ve integral."]
    # Katalogda haftalık konu ve öğrenme çıktısı yoktur: uydurulmaz, null kalır ve uyarılır.
    assert all(d.haftalik_konular is None and d.ogrenme_ciktilari is None for d in cikti.dersler)
    assert _katalog_uyarilari(cikti) == [
        ("haftalik_konular_bulunamadi", "BLM101"), ("haftalik_konular_bulunamadi", "BLM103"),
        ("ogrenme_ciktilari_bulunamadi", "BLM101"), ("ogrenme_ciktilari_bulunamadi", "BLM103")]
    ders = cikti.dersler[0]
    assert ders.guven_skoru == 0.6  # 0.90 × 4/6
    k = ders.alan_kanitlari
    assert k.yerel_kredi[0].metin == k.akts[0].metin == "BLM101 - PROGRAMLAMAYA GİRİŞ (3–2–4–3)"
    assert [x.sayfa for x in k.ders_aciklamasi] == [1]
    # "Kaynaklar" ve yarıyıl başlığı hiçbir alana karışmaz
    assert "Örnek Kitap" not in str(cikti.sozlesme_json()["dersler"])
    assert "YARIYIL" not in str(cikti.sozlesme_json()["dersler"])


@pytest.mark.parametrize("parantez", ["(3-2-4-3)", "(3+2+4+3)", "( 3 – 2 – 4 – 3 )"])
def test_katalog_parantez_ayraclari(tmp_path, parantez):
    ders = _tek_sayfa(tmp_path, BASLIK + [f"BLM101 - PROGRAMLAMAYA GİRİŞ {parantez}", "Açıklama."]).dersler[0]
    assert (ders.ders_adi, ders.yerel_kredi, ders.akts) == ("PROGRAMLAMAYA GİRİŞ", 4, 3.0)


@pytest.mark.parametrize("parantez, kredi", [("(0–0–0–6)", 0), ("(2–1–3–4)", 3), ("(2–1–2–4)", 2), ("(0–16–8–26)", 8)])
def test_katalog_kredi_t_arti_u_yarisi_ile_tutarli(tmp_path, parantez, kredi):
    # Staj (K = 0) ve tek U'da yarım değerin iki yöne yuvarlanması kabul edilir.
    ders = _tek_sayfa(tmp_path, BASLIK + [f"BLM101 - DERS {parantez}", "Açıklama."]).dersler[0]
    assert ders.yerel_kredi == kredi


def test_katalog_tutarsiz_parantezde_kredi_ve_akts_tahmin_edilmez(tmp_path):
    # K = T + U/2 tutmuyor: değerlerin sırası farklı olabilir.
    cikti = _tek_sayfa(tmp_path, BASLIK + ["BLM101 - PROGRAMLAMAYA GİRİŞ (3–0–6–4)", "Açıklama."])
    ders = cikti.dersler[0]
    assert (ders.ders_adi, ders.yerel_kredi, ders.akts) == ("PROGRAMLAMAYA GİRİŞ", None, None)
    assert ders.alan_kanitlari.yerel_kredi is None
    assert ("yerel_kredi_bulunamadi", "BLM101") in _katalog_uyarilari(cikti)


def test_katalog_alt_satira_kaymis_parantez(tmp_path):
    cikti = _tek_sayfa(tmp_path, BASLIK + [
        "BLM404 - AKILLI AĞLAR, SDN, NETWORK PROGRAMLAMA VE YAPAY ZEKA", "(3–0–3–6)",
        "Yazılım tanımlı ağlar.", "Kaynaklar: Örnek Kaynak."])
    ders = cikti.dersler[0]
    assert (ders.ders_adi, ders.yerel_kredi, ders.akts) == ("AKILLI AĞLAR, SDN, NETWORK PROGRAMLAMA VE YAPAY ZEKA", 3, 6.0)
    assert ders.ders_aciklamasi == "Yazılım tanımlı ağlar."
    assert ders.alan_kanitlari.yerel_kredi[0].metin == "(3–0–3–6)"


def test_katalog_parantez_yalnizca_basligin_hemen_altinda_kabul_edilir(tmp_path):
    ders = _tek_sayfa(tmp_path, BASLIK + ["BLM101 - PROGRAMLAMAYA GİRİŞ", "Açıklama.", "(3–2–4–3)"]).dersler[0]
    assert ders.yerel_kredi is None and ders.akts is None


def test_katalog_kaynaklar_yoksa_yariyil_basligi_aciklamaya_karismaz(tmp_path):
    cikti = _tek_sayfa(tmp_path, BASLIK + [
        "BLM101 - PROGRAMLAMAYA GİRİŞ (3–2–4–3)", "Algoritmalar.",
        "2. YARIYIL", "Seçmeli Dersler",
        "BLM102 - VERİ YAPILARI (3–0–3–4)", "Listeler ve ağaçlar."])
    assert [d.ders_aciklamasi for d in cikti.dersler] == ["Algoritmalar.", "Listeler ve ağaçlar."]


def test_acik_aciklama_bolumu_varsa_ortulu_paragraf_kullanilmaz(tmp_path):
    # Bologna biçiminde başlıklı ders: açık "Dersin İçeriği" bölümü örtük paragrafa göre önceliklidir.
    ders = _tek_sayfa(tmp_path, BASLIK + [
        "BLM301 - İşletim Sistemleri", "Bu ders bölüm tarafından verilir.",
        "Dersin İçeriği", "Süreçler ve bellek yönetimi.", "Kaynaklar", "Örnek Kitap"]).dersler[0]
    assert ders.ders_aciklamasi == "Süreçler ve bellek yönetimi."


def test_etiketli_pakette_kredi_etiketi_degismez_ve_ad_parantezi_ayrilmaz(tmp_path):
    # Katalog kuralları yalnızca etiketsiz başlık satırlarına uygulanır; etiketli paket davranışı aynıdır.
    satirlar = [("Dersin Adı: Programlamaya Giriş (3–2–4–3)" if s.startswith("Dersin Adı") else s) for s in TAM_DERS]
    ders = _tek_sayfa(tmp_path, BASLIK + satirlar).dersler[0]
    assert (ders.ders_adi, ders.yerel_kredi, ders.akts) == ("Programlamaya Giriş (3–2–4–3)", 4, 6.0)


# ── Katalog başlığının devamı alt satırda + sayfa üst/alt bilgisi (e-imza) ──

def _sayfalar(tmp_path, sayfa_satirlari, alt_bilgi=()):
    """Her sayfa için (üstten satırlar) yazar; alt_bilgi her sayfanın en altına eklenir."""
    sayfalar = []
    for satirlar in sayfa_satirlari:
        s = Sayfa()
        s.satirlar(50, 800, satirlar)
        s.satirlar(50, 60, list(alt_bilgi))
        sayfalar.append(s)
    return _ayristir(pdf_yaz(tmp_path / "paket.pdf", sayfalar))


def test_katalog_basligin_devami_ve_parantez_alt_satirda(tmp_path):
    ders = _tek_sayfa(tmp_path, BASLIK + [
        "BLM404 - AKILLI AĞLAR, SDN, NETWORK PROGRAMLAMA VE YAPAY ZEKA",
        "UYGULAMALARI ULAK HABERLEŞME (3–0–3–6)",
        "Yazılım tanımlı ağlar.", "Kaynaklar: Örnek Kaynak."]).dersler[0]
    assert (ders.ders_adi, ders.yerel_kredi, ders.akts) == (
        "AKILLI AĞLAR, SDN, NETWORK PROGRAMLAMA VE YAPAY ZEKA UYGULAMALARI ULAK HABERLEŞME", 3, 6.0)
    assert ders.ders_aciklamasi == "Yazılım tanımlı ağlar."
    assert [k.metin for k in ders.alan_kanitlari.ders_adi] == [
        "BLM404 - AKILLI AĞLAR, SDN, NETWORK PROGRAMLAMA VE YAPAY ZEKA", "UYGULAMALARI ULAK HABERLEŞME (3–0–3–6)"]
    assert ders.alan_kanitlari.yerel_kredi[0].metin == "UYGULAMALARI ULAK HABERLEŞME (3–0–3–6)"


def test_katalog_basligin_devaminda_tutarsiz_parantez_ad_birlesir_kredi_tahmin_edilmez(tmp_path):
    ders = _tek_sayfa(tmp_path, BASLIK + ["BLM404 - AKILLI AĞLAR", "VE UYGULAMALARI (3–0–6–4)", "Ağlar."]).dersler[0]
    assert (ders.ders_adi, ders.yerel_kredi, ders.akts) == ("AKILLI AĞLAR VE UYGULAMALARI", None, None)


def test_katalog_alt_satirdaki_ders_basligi_onceki_derse_birlestirilmez(tmp_path):
    cikti = _tek_sayfa(tmp_path, BASLIK + [
        "BLM101 - PROGRAMLAMAYA GİRİŞ", "BLM102 - VERİ YAPILARI (3–0–3–4)", "Listeler ve ağaçlar."])
    assert [(d.ders_kodu, d.ders_adi, d.yerel_kredi) for d in cikti.dersler] == [
        ("BLM101", "PROGRAMLAMAYA GİRİŞ", None), ("BLM102", "VERİ YAPILARI", 3)]


EIMZA_UST = ["Bu belge, güvenli elektronik imza ile imzalanmıştır.",
             "Evrak sorgulaması https://turkiye.gov.tr/ebd?eK=1&eD=ORNEK&eS=1 adresinden yapılabilir."]
EIMZA_ALT = ["Mevcut Elektronik İmzalar",
             "Prof. Dr. DENEME KİŞİ (Örnek Bölüm Başkanlığı - Bölüm Başkanı) 01.01.2026 10:00"]


def test_e_imza_satirlari_sayfaya_tasan_aciklamaya_karismaz(tmp_path):
    cikti = _sayfalar(tmp_path, [
        EIMZA_UST + BASLIK + ["BLM101 - PROGRAMLAMAYA GİRİŞ (3–2–4–3)", "Algoritma kavramı ve"],
        EIMZA_UST + ["temel programlama yapıları.", "Kaynaklar: Örnek Kitap.",
                     "BLM103 - MATEMATİK I (4–0–4–8)", "Limit ve türev."],
        EIMZA_UST + ["BLM105 - FİZİK I (3–0–3–5)", "Kuvvet ve hareket.", "Kaynaklar: Örnek Kitap."],
    ], alt_bilgi=EIMZA_ALT)

    assert [(d.ders_kodu, d.ders_aciklamasi) for d in cikti.dersler] == [
        ("BLM101", "Algoritma kavramı ve temel programlama yapıları."),
        ("BLM103", "Limit ve türev."), ("BLM105", "Kuvvet ve hareket.")]
    assert [k.sayfa for k in cikti.dersler[0].alan_kanitlari.ders_aciklamasi] == [1, 2]
    json_metni = str(cikti.sozlesme_json())
    for parca in ("elektronik imza", "turkiye.gov.tr", "DENEME", "Mevcut Elektronik"):
        assert parca not in json_metni


def test_e_imza_satirlari_tek_sayfali_belgede_de_atlanir(tmp_path):
    ders = _tek_sayfa(tmp_path, BASLIK + ["BLM101 - PROGRAMLAMAYA GİRİŞ (3–2–4–3)", "Algoritma kavramı ve"]
                      + EIMZA_ALT + EIMZA_UST + ["temel programlama yapıları.", "Kaynaklar: Örnek Kitap."]).dersler[0]
    assert ders.ders_aciklamasi == "Algoritma kavramı ve temel programlama yapıları."


def test_tekrarlayan_alt_bilgi_atlanir_baslik_ve_etiketler_korunur(tmp_path):
    # "Dersin İçeriği" başlığı ve "Kredi: 3" etiketi her sayfada tekrar eder ama üst/alt bilgi sayılmaz.
    sayfalar = [(BASLIK if i == 1 else []) + [
        f"Ders Kodu: BLM10{i}", f"Dersin Adı: Ders {i}", "Kredi: 3", "Dersin İçeriği", f"İçerik {i}."]
        for i in (1, 2, 3)]
    cikti = _sayfalar(tmp_path, sayfalar, alt_bilgi=["Örnek Meslek Yüksekokulu Ders Bilgi Paketi"])

    assert [(d.ders_kodu, d.yerel_kredi, d.ders_aciklamasi) for d in cikti.dersler] == [
        ("BLM101", 3, "İçerik 1."), ("BLM102", 3, "İçerik 2."), ("BLM103", 3, "İçerik 3.")]


def test_iki_sayfali_belgede_tekrar_kurali_uygulanmaz(tmp_path):
    # Tekrar kuralı en az 3 sayfada devreye girer; 2 sayfada aynı satır bir içerik satırı olabilir.
    cikti = _sayfalar(tmp_path, [
        BASLIK + ["BLM101 - PROGRAMLAMAYA GİRİŞ (3–2–4–3)", "Algoritmalar."],
        ["BLM103 - MATEMATİK I (4–0–4–8)", "Limit ve türev."],
    ], alt_bilgi=["Ortak satır."])
    assert [d.ders_aciklamasi for d in cikti.dersler] == ["Algoritmalar. Ortak satır.", "Limit ve türev. Ortak satır."]
