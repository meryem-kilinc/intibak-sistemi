"""Transkript ayrıştırıcısı. Bütün belgeler sentetiktir (gerçek öğrenci verisi yoktur)."""

import json

import pytest

from app.agents.parser import ayristir, ortak, transkript
from app.agents.parser.pdf_okuyucu import PdfIcerigi
from app.agents.parser.sozlesme import (
    AyrismaDurumu,
    BelgeTuru,
    HataKodu,
    ParserGirdisi,
    TranskriptCiktisi,
    TranskriptDersi,
    UyariKodu,
)
from pdf_uretici import Sayfa, pdf_yaz

BASLIK = ["T.C.", "ÖRNEK ÜNİVERSİTESİ", "Mühendislik Fakültesi", "Bölüm: Bilgisayar Mühendisliği"]
KISISEL = ["Adı Soyadı: Ali Veli", "Öğrenci No: 2020123456", "T.C. Kimlik No: 12345678901"]


def _ayristir(yol) -> TranskriptCiktisi:
    cikti = ayristir(ParserGirdisi(belge_turu=BelgeTuru.transkript, dosya_yolu=str(yol)))
    assert isinstance(cikti, TranskriptCiktisi)
    # Çıktı sözleşme modelinden yeniden doğrulanabilmeli
    TranskriptCiktisi.model_validate(cikti.sozlesme_json())
    return cikti


def _uyari_kodlari(cikti):
    return [u.kod for u in cikti.uyarilar]


def _ders(cikti, kod):
    return next(d for d in cikti.dersler if d.ders_kodu == kod)


@pytest.fixture()
def normal_transkript(tmp_path):
    sayfa = Sayfa()
    sayfa.satirlar(50, 800, BASLIK + KISISEL + [
        "2022-2023 Güz Dönemi",
        "Ders Kodu Dersin Adı Kredi AKTS Not",
        "BLM101 Programlamaya Giriş 4 6 BB",
        "MAT 101 Matematik I 4 6 CC",
        "YNO: 2,50 AGNO: 2,50",
        "2022-2023 Bahar Dönemi",
        "BLM102 Veri Yapıları 3 5 AA",
        "FIZ102 Fizik II 3 5 FF",
        "YNO: 3,40 AGNO: 3,12",
    ])
    return pdf_yaz(tmp_path / "transkript.pdf", [sayfa])


def test_normal_transkript(normal_transkript):
    cikti = _ayristir(normal_transkript)

    assert cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi
    assert cikti.hata_kodu is None and cikti.uyarilar == []
    assert cikti.sozlesme_surumu == "1.1" and cikti.belge_turu == "transkript"
    assert cikti.kurum == "ÖRNEK ÜNİVERSİTESİ"
    assert cikti.bolum == "Bilgisayar Mühendisliği"
    assert cikti.mevcut_agno == 3.12  # dönemlik ortalamalar ve önceki AGNO değil, son AGNO
    assert cikti.agno_kaniti.metin == "YNO: 3,40 AGNO: 3,12"

    assert [(d.ders_kodu, d.ders_adi, d.yerel_kredi, d.akts, d.not_, d.donem) for d in cikti.dersler] == [
        ("BLM101", "Programlamaya Giriş", 4, 6.0, "BB", "2022-2023 Güz Dönemi"),
        ("MAT101", "Matematik I", 4, 6.0, "CC", "2022-2023 Güz Dönemi"),
        ("BLM102", "Veri Yapıları", 3, 5.0, "AA", "2022-2023 Bahar Dönemi"),
        ("FIZ102", "Fizik II", 3, 5.0, "FF", "2022-2023 Bahar Dönemi"),
    ]
    blm101 = _ders(cikti, "BLM101")
    assert blm101.kanit.sayfa == 1 and blm101.kanit.metin == "BLM101 Programlamaya Giriş 4 6 BB"
    assert blm101.guven_skoru == 0.75  # SATIR yöntemi × 4/4


def test_kisisel_veriler_ciktiya_alinmaz(normal_transkript):
    metin = json.dumps(_ayristir(normal_transkript).sozlesme_json(), ensure_ascii=False)
    for kisisel in ("Ali Veli", "2020123456", "12345678901", "Adı Soyadı", "Kimlik"):
        assert kisisel not in metin


def test_not_alani_sozlesmede_not_adiyla_doner(normal_transkript):
    ders = _ayristir(normal_transkript).sozlesme_json()["dersler"][0]
    assert ders["not"] == "BB" and "not_" not in ders


def test_cok_sayfali_transkript(tmp_path):
    s1, s2 = Sayfa(), Sayfa()
    s1.satirlar(50, 800, BASLIK + ["1. Yarıyıl", "Ders Kodu Dersin Adı Kredi AKTS Not", "BLM101 Programlamaya Giriş 4 6 BB", "Sayfa 1/2"])
    s2.satirlar(50, 800, ["2. Yarıyıl", "BLM102 Veri Yapıları 3 5 CB", "AGNO: 3,00"])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [s1, s2]))

    assert cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi
    assert [(d.ders_kodu, d.yerel_kredi, d.donem, d.kanit.sayfa) for d in cikti.dersler] == [
        ("BLM101", 4, "1. Yarıyıl", 1),
        ("BLM102", 3, "2. Yarıyıl", 2),
    ]
    assert cikti.mevcut_agno == 3.0 and cikti.agno_kaniti.sayfa == 2


def test_tablo_bicimindeki_ders_listesi_sayfalar_arasi(tmp_path):
    s1, s2 = Sayfa(), Sayfa()
    y = s1.satirlar(50, 800, BASLIK + ["2023-2024 Güz"])
    s1.tablo(50, y, [70, 220, 50, 50, 50], [
        ["Ders Kodu", "Dersin Adı", "Kredi", "AKTS", "Harf Notu"],
        ["BLM101", "Programlamaya Giriş", "4", "6", "BA"],
        ["MAT 101", "Matematik (I)", "4", "6", "DD"],
    ])
    y = s2.satirlar(50, 800, ["2023-2024 Bahar"])
    # İkinci sayfada başlık tekrar edilmez; aynı sütun düzeni kullanılır.
    s2.tablo(50, y, [70, 220, 50, 50, 50], [["BLM102", "Veri Yapıları", "3", "5", "AA"]])
    s2.metin(50, 600, "Genel Not Ortalaması: 3,25")
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [s1, s2]))

    assert cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi
    assert [(d.ders_kodu, d.ders_adi, d.yerel_kredi, d.not_, d.donem) for d in cikti.dersler] == [
        ("BLM101", "Programlamaya Giriş", 4, "BA", "2023-2024 Güz"),
        ("MAT101", "Matematik (I)", 4, "DD", "2023-2024 Güz"),
        ("BLM102", "Veri Yapıları", 3, "AA", "2023-2024 Bahar"),
    ]
    assert _ders(cikti, "BLM101").kanit.metin == "BLM101 | Programlamaya Giriş | 4 | 6 | BA"
    assert _ders(cikti, "BLM101").guven_skoru == 0.95  # TABLO yöntemi × 4/4
    assert cikti.mevcut_agno == 3.25


def test_teori_uygulama_kredi_sutunlari(tmp_path):
    sayfa = Sayfa()
    y = sayfa.satirlar(50, 800, BASLIK + ["2023-2024 Güz", "AGNO: 3,00"])
    sayfa.tablo(50, y, [60, 200, 25, 25, 25, 40, 40], [
        ["Kod", "Ders Adı", "T", "U", "K", "AKTS", "Not"],
        ["BLM103", "Mantık Devreleri", "3", "2", "4", "6", "CC"],
    ])
    ders = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa])).dersler[0]
    assert (ders.yerel_kredi, ders.akts, ders.not_) == (4, 6.0, "CC")


def test_eksik_agno(tmp_path):
    sayfa = Sayfa()
    sayfa.satirlar(50, 800, BASLIK + ["2022-2023 Güz", "Ders Kodu Dersin Adı Kredi Not", "BLM101 Programlamaya Giriş 4 BB"])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))

    assert cikti.mevcut_agno is None and cikti.agno_kaniti is None
    assert cikti.ayrisma_durumu == AyrismaDurumu.kismi
    assert _uyari_kodlari(cikti) == [UyariKodu.agno_bulunamadi]


def test_eksik_ders_kodu_ve_kredi_tahmin_edilmez(tmp_path):
    sayfa = Sayfa()
    y = sayfa.satirlar(50, 800, BASLIK + ["2022-2023 Güz", "AGNO: 3,00"])
    sayfa.tablo(50, y, [70, 220, 50, 50], [
        ["Ders Kodu", "Dersin Adı", "Kredi", "Not"],
        [None, "Seçmeli Ders", "3", "BB"],
        ["BLM104", "Ayrık Matematik", None, "CC"],
    ])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))

    secmeli, ayrik = cikti.dersler
    assert (secmeli.ders_kodu, secmeli.ders_adi, secmeli.yerel_kredi) == (None, "Seçmeli Ders", 3)
    assert (ayrik.ders_kodu, ayrik.yerel_kredi, ayrik.not_) == ("BLM104", None, "CC")
    assert secmeli.guven_skoru == ayrik.guven_skoru == 0.71  # 0.95 × 3/4
    assert cikti.ayrisma_durumu == AyrismaDurumu.kismi
    uyarilar = {(u.kod, u.ders_kodu) for u in cikti.uyarilar}
    assert (UyariKodu.ders_kodu_bulunamadi, None) in uyarilar
    assert (UyariKodu.yerel_kredi_bulunamadi, "BLM104") in uyarilar


def test_ondalikli_yerel_kredi_kabul_edilmez(tmp_path):
    sayfa = Sayfa()
    sayfa.satirlar(50, 800, BASLIK + ["2022-2023 Güz", "AGNO: 3,00", "Ders Kodu Dersin Adı Kredi AKTS Not",
                                      "BLM105 Programlama Lab 2,5 3 AA", "BLM106 Algoritmalar 4,0 6 BB"])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))

    lab, alg = cikti.dersler
    assert lab.yerel_kredi is None and lab.akts == 3.0
    assert alg.yerel_kredi == 4  # "4,0" tam sayı değerlidir
    ondalik = [u for u in cikti.uyarilar if u.kod == UyariKodu.ondalikli_kredi]
    assert len(ondalik) == 1 and (ondalik[0].ders_kodu, ondalik[0].alan, ondalik[0].sayfa) == ("BLM105", "yerel_kredi", 1)
    # Ham hücre değeri uyarı mesajına yazılmaz; değer dersin kanıtında (kaynak satır) görülür.
    assert "2,5" not in ondalik[0].mesaj and "2,5" in lab.kanit.metin


def test_yalnizca_akts_sutunu_olan_belge(tmp_path):
    sayfa = Sayfa()
    y = sayfa.satirlar(50, 800, BASLIK + ["Fall 2023", "CGPA: 3.40"])
    sayfa.tablo(50, y, [70, 220, 50, 50], [
        ["Course Code", "Course Title", "ECTS", "Grade"],
        ["CENG101", "Introduction to Programming", "7,5", "AA"],
    ])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))

    ders = cikti.dersler[0]
    assert ders.yerel_kredi is None  # AKTS yerel krediye dönüştürülmez
    assert ders.akts == 7.5 and ders.donem == "Fall 2023" and cikti.mevcut_agno == 3.4
    assert _uyari_kodlari(cikti) == [UyariKodu.yalnizca_akts]


def test_sutun_basligi_yoksa_kredi_tahmin_edilmez(tmp_path):
    sayfa = Sayfa()
    sayfa.satirlar(50, 800, BASLIK + ["2022-2023 Güz", "AGNO: 3,00", "BLM101 Programlamaya Giriş 4 6 BB"])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))

    ders = cikti.dersler[0]
    assert (ders.ders_kodu, ders.ders_adi, ders.yerel_kredi, ders.akts, ders.not_) == ("BLM101", "Programlamaya Giriş", None, None, "BB")
    assert UyariKodu.kredi_sutunu_belirsiz in _uyari_kodlari(cikti)


def test_kurum_bolum_donem_bulunamazsa_uyari(tmp_path):
    sayfa = Sayfa()
    sayfa.satirlar(50, 800, ["Not Döküm Belgesi", "Ders Kodu Dersin Adı Kredi Not", "BLM101 Programlamaya Giriş 4 BB", "AGNO: 3,00"])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))

    assert cikti.kurum is None and cikti.bolum is None and cikti.dersler[0].donem is None
    assert set(_uyari_kodlari(cikti)) == {UyariKodu.kurum_bulunamadi, UyariKodu.bolum_bulunamadi, UyariKodu.donem_bulunamadi}


def test_ders_bulunamazsa_basarisiz(tmp_path):
    sayfa = Sayfa().metin(50, 800, "Bu belgede ders listesi yok.")
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))
    assert cikti.ayrisma_durumu == AyrismaDurumu.basarisiz and cikti.hata_kodu == HataKodu.ders_bulunamadi
    assert cikti.dersler == []


@pytest.mark.parametrize(
    "hazirla, beklenen",
    [
        (lambda yol: yol.write_bytes(b""), HataKodu.bos_dosya),
        (lambda yol: yol.write_bytes(b"%PDF-1.4\nbozuk"), HataKodu.bozuk_pdf),
        (lambda yol: pdf_yaz(yol, [Sayfa().metin(50, 800, "x")], sifreli=True), HataKodu.sifreli_pdf),
        (lambda yol: pdf_yaz(yol, [Sayfa()]), HataKodu.bos_pdf),
        (lambda yol: pdf_yaz(yol, [Sayfa().goruntu()]), HataKodu.goruntu_tabanli_pdf),
    ],
    ids=["bos_dosya", "bozuk", "sifreli", "bos_pdf", "goruntu_tabanli"],
)
def test_okunamayan_belge_basarisiz_cikti_doner(tmp_path, hazirla, beklenen):
    yol = tmp_path / "belge.pdf"
    hazirla(yol)
    cikti = _ayristir(yol)
    assert cikti.ayrisma_durumu == AyrismaDurumu.basarisiz
    assert cikti.hata_kodu == beklenen
    assert cikti.dersler == [] and cikti.mevcut_agno is None


def test_kismen_goruntu_tabanli_sayfa_uyarisi(tmp_path):
    s1 = Sayfa()
    s1.satirlar(50, 800, BASLIK + ["2022-2023 Güz", "AGNO: 3,00", "Ders Kodu Dersin Adı Kredi Not", "BLM101 Programlamaya Giriş 4 BB"])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [s1, Sayfa().goruntu()]))
    assert cikti.ayrisma_durumu == AyrismaDurumu.kismi
    assert [(u.kod, u.sayfa) for u in cikti.uyarilar] == [(UyariKodu.goruntu_tabanli_sayfa, 2)]


# ── G5.1: tek bir dersin geçersiz alanı belgenin geri kalanını düşürmez ───────────

G51_UST = BASLIK + ["2023-2024 Güz", "AGNO: 3,00", "Ders Kodu Dersin Adı Kredi AKTS Not"]


def _metin_transkripti(tmp_path, satirlar, boyut=10):
    sayfa = Sayfa()
    sayfa.satirlar(20, 800, G51_UST + satirlar, boyut=boyut)
    return _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))


def _alanlar(cikti):
    return [(d.ders_kodu, d.ders_adi, d.yerel_kredi, d.akts, d.not_) for d in cikti.dersler]


def test_gecersiz_akts_belgeyi_dusurmez(tmp_path):
    cikti = _metin_transkripti(tmp_path, ["BLM101 Bilgisayar Programlama 4 6 85", "BLM102 Veri Yapıları 3 5 BB"])

    assert cikti.ayrisma_durumu == AyrismaDurumu.kismi and cikti.hata_kodu is None
    # "4 6 85": 85 AKTS olamaz; sayıların sütun hizası güvenilmez, hiçbiri krediye, AKTS'ye veya ada yazılmaz.
    assert _alanlar(cikti) == [("BLM101", "Bilgisayar Programlama", None, None, None),
                               ("BLM102", "Veri Yapıları", 3, 5.0, "BB")]
    assert {(u.kod, u.ders_kodu) for u in cikti.uyarilar} == {
        (UyariKodu.kredi_sutunu_belirsiz, "BLM101"), (UyariKodu.not_bulunamadi, "BLM101")}
    assert all("85" not in u.mesaj for u in cikti.uyarilar)
    assert _ders(cikti, "BLM101").kanit.metin == "BLM101 Bilgisayar Programlama 4 6 85"  # Kaynak satır korunur


def test_hatali_ders_diger_dersleri_etkilemez(tmp_path):
    cikti = _metin_transkripti(tmp_path, [
        "BLM101 Programlama 4 6 AA", "BLM102 Veri Yapıları 3 5 BB",
        "BLM103 Bilgisayar Ağları 3 85", "BLM104 İşletim Sistemleri 4 6 CC"])

    assert _alanlar(cikti) == [
        ("BLM101", "Programlama", 4, 6.0, "AA"),
        ("BLM102", "Veri Yapıları", 3, 5.0, "BB"),
        ("BLM103", "Bilgisayar Ağları", None, None, None),
        ("BLM104", "İşletim Sistemleri", 4, 6.0, "CC"),
    ]
    assert {u.ders_kodu for u in cikti.uyarilar} == {"BLM103"}
    assert [d.guven_skoru for d in cikti.dersler] == [0.75, 0.75, 0.38, 0.75]


def test_birden_fazla_hatali_ders_ayri_ele_alinir(tmp_path):
    cikti = _metin_transkripti(tmp_path, [
        "BLM101 Programlama 4 6 AA", "BLM102 Veri Yapıları 3 75 BB",
        "BLM103 Ağlar 4 6 90", "BLM104 İşletim Sistemleri 4 6 CC"])

    assert _alanlar(cikti) == [
        ("BLM101", "Programlama", 4, 6.0, "AA"),
        ("BLM102", "Veri Yapıları", None, None, "BB"),   # Harf notu güvenilir; sayılar değil
        ("BLM103", "Ağlar", None, None, None),
        ("BLM104", "İşletim Sistemleri", 4, 6.0, "CC"),
    ]
    assert sorted((u.kod.value, u.ders_kodu) for u in cikti.uyarilar) == [
        ("kredi_sutunu_belirsiz", "BLM102"), ("kredi_sutunu_belirsiz", "BLM103"), ("not_bulunamadi", "BLM103")]


@pytest.mark.parametrize("satir", [
    "BLM101 Programlama 4 6 85", "BLM101 Programlama 4 85 AA", "BLM101 Programlama 45 6 AA", "BLM101 Programlama 3 99",
])
def test_gecersiz_deger_baska_alana_tasinmaz(tmp_path, satir):
    cikti = _metin_transkripti(tmp_path, [satir, "BLM102 Veri Yapıları 3 5 BB"])
    ders = _ders(cikti, "BLM101")
    assert ders.ders_adi == "Programlama"  # Sayılar ada eklenmez
    assert ders.yerel_kredi is None and ders.akts is None
    assert ders.not_ in (None, "AA")      # Not yalnızca harf notu olarak okunabildiyse dolu
    assert _alanlar(cikti)[1] == ("BLM102", "Veri Yapıları", 3, 5.0, "BB")


def test_tablodaki_gecersiz_akts_ve_kredi_yalnizca_o_alani_bosaltir(tmp_path):
    sayfa = Sayfa()
    y = sayfa.satirlar(50, 800, BASLIK + ["2023-2024 Güz", "AGNO: 3,00"])
    sayfa.tablo(50, y, [70, 200, 45, 45, 45], [
        ["Ders Kodu", "Dersin Adı", "Kredi", "AKTS", "Not"],
        ["BLM101", "Programlama", "4", "85", "AA"],
        ["BLM102", "Veri Yapıları", "45", "5", "BB"],
        ["BLM103", "Ağlar", "3", "5", "CC"],
    ])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))

    # Tabloda sütun kesin bilindiği için yalnızca geçersiz hücre null olur, diğer alanlar korunur.
    assert _alanlar(cikti) == [("BLM101", "Programlama", 4, None, "AA"),
                               ("BLM102", "Veri Yapıları", None, 5.0, "BB"),
                               ("BLM103", "Ağlar", 3, 5.0, "CC")]
    assert [(u.kod, u.ders_kodu) for u in cikti.uyarilar] == [(UyariKodu.yerel_kredi_bulunamadi, "BLM102")]


def test_sozlesme_sinirini_asan_ders_adi_yalnizca_o_alani_bosaltir(tmp_path):
    uzun_ad = "Uzun " * 64  # 320 karakter; sözleşmede ders_adi en fazla 300
    cikti = _metin_transkripti(tmp_path, ["BLM101 " + uzun_ad + "4 6 AA", "BLM102 Veri Yapıları 3 5 BB"], boyut=2)

    assert _alanlar(cikti) == [("BLM101", None, 4, 6.0, "AA"), ("BLM102", "Veri Yapıları", 3, 5.0, "BB")]
    assert [(u.kod, u.ders_kodu, u.alan, u.sayfa) for u in cikti.uyarilar] == [
        (UyariKodu.ders_adi_bulunamadi, "BLM101", "ders_adi", 1)]
    assert _ders(cikti, "BLM101").guven_skoru == 0.56  # 0.75 × 3/4: boşaltılan alan bulunan sayılmaz


def test_normal_akts_ve_kredi_degerleri_degismez(tmp_path):
    cikti = _metin_transkripti(tmp_path, ["BLM101 Programlama 30 60 AA", "BLM102 Proje 0 7,5 BB", "BLM103 Lab 2,5 3 CC"])
    assert _alanlar(cikti) == [("BLM101", "Programlama", 30, 60.0, "AA"), ("BLM102", "Proje", 0, 7.5, "BB"),
                               ("BLM103", "Lab", None, 3.0, "CC")]
    assert [u.kod for u in cikti.uyarilar] == [UyariKodu.ondalikli_kredi]  # Ondalıklı kredi davranışı aynı


@pytest.mark.parametrize("ham, sonuc", [("30", (30, None)), ("31", (None, "gecersiz")), ("45", (None, "gecersiz")),
                                        ("30,5", (None, "gecersiz")), ("29,5", (None, "ondalikli"))])
def test_kredi_okuma_sozlesme_araligi(ham, sonuc):
    assert ortak.kredi_oku(ham) == sonuc


@pytest.mark.parametrize("ham, sonuc", [("60", 60.0), ("7,5", 7.5), ("60,5", None), ("85", None), ("99,99", None)])
def test_akts_okuma_sozlesme_araligi(ham, sonuc):
    assert ortak.akts_oku(ham) == sonuc


def test_okuyucu_sinirlari_sozlesmeyle_ayni():
    TranskriptDersi(ders_kodu="BLM101", yerel_kredi=ortak.YEREL_KREDI_AZAMI, akts=ortak.AKTS_AZAMI, guven_skoru=1)
    with pytest.raises(ValueError):
        TranskriptDersi(ders_kodu="BLM101", yerel_kredi=ortak.YEREL_KREDI_AZAMI + 1, guven_skoru=1)
    with pytest.raises(ValueError):
        TranskriptDersi(ders_kodu="BLM101", akts=ortak.AKTS_AZAMI + 0.01, guven_skoru=1)


def test_beklenmeyen_programlama_hatasi_gizlenmez(tmp_path, monkeypatch, caplog):
    def bozuk_akts_oku(deger):
        raise RuntimeError("programlama hatası")

    monkeypatch.setattr(ortak, "akts_oku", bozuk_akts_oku)
    cikti = _metin_transkripti(tmp_path, ["BLM101 Programlama 4 6 AA"])

    # Ders düzeyindeki koruma yalnızca alan doğrulama hatasını ele alır; diğer hatalar belge düzeyinde görünür kalır.
    assert cikti.ayrisma_durumu == AyrismaDurumu.basarisiz and cikti.hata_kodu == HataKodu.beklenmeyen_hata
    assert any(kayit.exc_info and kayit.exc_info[0] is RuntimeError for kayit in caplog.records)


def test_model_duzeyindeki_dogrulama_hatasi_yutulmaz():
    ayristirici = transkript._Ayristirici(PdfIcerigi(sayfalar=[]))
    alanlar = {"ders_kodu": None, "ders_adi": None, "yerel_kredi": None, "akts": None, "not": None,
               "donem": None, "kanit": None}
    with pytest.raises(ValueError):  # Kod ve ad yok: alan değil model kuralı; sessizce atlanmaz
        ayristirici._ders_olustur(alanlar, ortak.YONTEM_SATIR, None, "dersin")
    assert ayristirici.dersler == [] and ayristirici.uyarilar == []


# ── G5.2 / K2: ders kodu desenine uyan ama ders olmayan metinler ders üretmez ──────

GERCEK = ["BLM101 Programlama 4 6 AA", "BLM102 Veri Yapıları 3 5 BB"]


def _kodlar(cikti):
    return [d.ders_kodu for d in cikti.dersler]


@pytest.mark.parametrize("satir", [
    "AKTS 240 kredilik program tamamlanmıştır.",
    "YÖK 2547 sayılı Kanun uyarınca düzenlenmiştir.",
    "YÖK 2547 Sayılı Yükseköğretim Kanunu",
    "ŞUBAT 2024 tarihinde onaylanmıştır.",
    "ŞUBAT 2024",
    "MADDE 1234 hükümleri uygulanır.",
    "MADDE 1234",
], ids=["akts240", "yok2547_cumle", "yok2547_baslik", "subat2024_cumle", "subat2024_yalniz", "madde1234_cumle",
        "madde1234_yalniz"])
def test_ders_disi_metin_sahte_ders_uretmez(tmp_path, satir):
    cikti = _metin_transkripti(tmp_path, [GERCEK[0], satir, GERCEK[1]])
    assert _kodlar(cikti) == ["BLM101", "BLM102"]
    assert cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi and cikti.uyarilar == []  # Sahte dersin uyarıları da yok


@pytest.mark.parametrize("satir", ["NO 2020 123456 Ali Veli", "TC 100 000 001 46", "TEL 0532 123 45 67"])
def test_numara_satirlari_sahte_ders_uretmez(tmp_path, satir):
    cikti = _metin_transkripti(tmp_path, [GERCEK[0], satir, GERCEK[1]])
    assert _kodlar(cikti) == ["BLM101", "BLM102"]
    metin = json.dumps(cikti.sozlesme_json(), ensure_ascii=False)
    assert not any(parca in metin for parca in ("123456", "Ali Veli", "000 001", "0532", "NO2020", "TC100"))


def test_tablodan_sonraki_alt_bilgi_ve_aciklamalar_ders_uretmez(tmp_path):
    sayfa = Sayfa()
    y = sayfa.satirlar(50, 800, BASLIK + ["2023-2024 Güz"])
    alt = sayfa.tablo(50, y, [70, 200, 50, 50], [
        ["Ders Kodu", "Dersin Adı", "Kredi", "Not"], ["BLM101", "Programlama", "4", "AA"], ["BLM102", "Veri Yapıları", "3", "BB"]])
    sayfa.satirlar(50, alt - 14, [
        "YNO: 3,00 AGNO: 3,00", "Toplam Kredi: 7", "AKTS 240 kredilik program tamamlanmıştır.",
        "YÖK 2547 sayılı Kanun uyarınca düzenlenmiştir.", "FF notu başarısız sayılır.", "Sayfa 1 / 1"])
    sayfa.tablo(50, alt - 120, [70, 200, 50, 50], [["Düzenleyen", "Öğrenci İşleri", "Tarih", "12.03.2024"],
                                                   ["Onay", "Fakülte Sekreteri", "İmza", "-"]])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))
    assert _kodlar(cikti) == ["BLM101", "BLM102"]
    assert cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi


def test_kredisi_notu_veya_adi_eksik_gercek_dersler_korunur(tmp_path):
    cikti = _metin_transkripti(tmp_path, [
        "BLM101 Programlama AA", "BLM102 Veri Yapıları 3 5", "BLM103 4 6 BB", "BLM104 Bilgisayar",
        "BLM105 e-Ticaret 3 5 BA", "TAR 101 Tarih 2 2 AA", "MAT 101 Matematik I 4 6 CC"])
    assert _alanlar(cikti) == [
        ("BLM101", "Programlama", None, None, "AA"), ("BLM102", "Veri Yapıları", 3, 5.0, None),
        ("BLM103", None, 4, 6.0, "BB"), ("BLM104", "Bilgisayar", None, None, None),
        ("BLM105", "e-Ticaret", 3, 5.0, "BA"), ("TAR101", "Tarih", 2, 2.0, "AA"), ("MAT101", "Matematik I", 4, 6.0, "CC")]


def test_kodu_olmayan_gercek_tablo_dersleri_korunur(tmp_path):
    sayfa = Sayfa()
    y = sayfa.satirlar(50, 800, BASLIK + ["2023-2024 Güz", "AGNO: 3,00"])
    sayfa.tablo(50, y, [70, 200, 50, 50], [
        ["Ders Kodu", "Dersin Adı", "Kredi", "Not"], ["BLM101", "Programlama", "4", "AA"],
        [None, "Seçmeli Ders", "3", "BB"], ["-", "Seçmeli II", None, "CC"], ["1801101", "Sayısal Kodlu Ders", "3", "85"]])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))
    assert [(d.ders_kodu, d.ders_adi, d.yerel_kredi, d.not_) for d in cikti.dersler] == [
        ("BLM101", "Programlama", 4, "AA"), (None, "Seçmeli Ders", 3, "BB"), (None, "Seçmeli II", None, "CC"),
        (None, "Sayısal Kodlu Ders", 3, "85")]


def test_gercek_ve_sahte_adaylar_birlikteyse_yalnizca_gercek_dersler_cikar(tmp_path):
    cikti = _metin_transkripti(tmp_path, [
        "BLM101 Programlama 4 6 AA", "AKTS 240 kredilik program tamamlanmıştır.", "BLM102 Veri Yapıları 3 5 BB",
        "NO 2020 123456 Ali Veli", "MAT101 Matematik I 4 6 CC", "ŞUBAT 2024 tarihinde onaylanmıştır.",
        "BLM104 Bilgisayar", "MADDE 1234 hükümleri uygulanır."])
    assert _kodlar(cikti) == ["BLM101", "BLM102", "MAT101", "BLM104"]


@pytest.mark.parametrize("kod, ad, beklenen", [
    ("AKTS 240", "kredilik program", True), ("YÖK 2547", "Sayılı Kanun", True), ("ŞUBAT 2024", None, True),
    ("MADDE 1234", "Bu yönetmelik", True), ("NO 2020", "123456 Ali Veli", True), ("ABC 123", "hükümleri uygulanır.", True),
    ("XYZ 1234", "Bu yönetmelik uygulanır.", True),
    ("BLM101", "Programlama", False), ("BLM101", None, False), ("BLM101", "Müh. Mat.", False),
    ("SAG101", "Doğum ve Kadın Sağlığı", False), ("MAT101", "Matematik 1", False), ("BLM105", "3D Modelleme", False),
])
def test_ders_disi_metin_kurali(kod, ad, beklenen):
    assert ortak.ders_disi_metin(kod, ad) is beklenen


# ── G5.3: aynı satırda birden fazla ders ────────────────────────────────────────

G53_YASAK = ["2020123456", "10000000146", "20201234", "Zeynep", "Testoğlu", "test@example.com", "123456"]


def _g53_sizinti(cikti):
    metin = json.dumps(cikti.sozlesme_json(), ensure_ascii=False)
    return [p for p in G53_YASAK if p in metin]


def _kanitlar(cikti):
    return [d.kanit.metin if d.kanit else None for d in cikti.dersler]


def test_g53_ayni_satirdaki_iki_ders_ayri_ayristirilir(tmp_path):
    cikti = _metin_transkripti(tmp_path, ["BLM101 Programlama 4 6 AA BLM102 Matematik 3 5 BA"])
    assert _alanlar(cikti) == [("BLM101", "Programlama", 4, 6.0, "AA"), ("BLM102", "Matematik", 3, 5.0, "BA")]
    # Her dersin kanıtı yalnızca kendi satır parçasıdır.
    assert _kanitlar(cikti) == ["BLM101 Programlama 4 6 AA", "BLM102 Matematik 3 5 BA"]
    assert all(d.kanit.sayfa == 1 for d in cikti.dersler)
    assert cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi and cikti.uyarilar == []


@pytest.mark.parametrize("satir, beklenen", [
    ("BLM101 Programlama 4 6 AA BLM102 Matematik 3 5 BA FIZ103 Fizik Laboratuvarı 1 2 CC",
     [("BLM101", "Programlama", 4, 6.0, "AA"), ("BLM102", "Matematik", 3, 5.0, "BA"),
      ("FIZ103", "Fizik Laboratuvarı", 1, 2.0, "CC")]),
    ("BLM101 Bilgisayar Programlama I 4 6 AA BLM102 Ayrık Matematik 3 5 BA "
     "TDE101 Türk Dili ve Edebiyatı I 2 2 BB ING101 Akademik İngilizce 3 4 CB",
     [("BLM101", "Bilgisayar Programlama I", 4, 6.0, "AA"), ("BLM102", "Ayrık Matematik", 3, 5.0, "BA"),
      ("TDE101", "Türk Dili ve Edebiyatı I", 2, 2.0, "BB"), ("ING101", "Akademik İngilizce", 3, 4.0, "CB")]),
], ids=["uc_ders", "dort_ders_cok_kelimeli"])
def test_g53_uc_ve_daha_fazla_ders_ayni_satirda(tmp_path, satir, beklenen):
    cikti = _metin_transkripti(tmp_path, [satir], boyut=7)
    assert _alanlar(cikti) == beklenen
    assert [k.split(" ")[0] for k in _kanitlar(cikti)] == [b[0] for b in beklenen]
    assert cikti.uyarilar == []


def test_g53_farkli_kod_bicimleri_ve_tek_harfli_notlar(tmp_path):
    cikti = _metin_transkripti(tmp_path, [
        "MAT 102 Analiz II 4 6 G CENG-101 Introduction to Computing 3 5 B+ FIZ101L Fizik Lab 1 2 E"], boyut=8)
    assert _alanlar(cikti) == [("MAT102", "Analiz II", 4, 6.0, "G"), ("CENG101", "Introduction to Computing", 3, 5.0, "B+"),
                               ("FIZ101L", "Fizik Lab", 1, 2.0, "E")]
    assert _kanitlar(cikti) == ["MAT 102 Analiz II 4 6 G", "CENG-101 Introduction to Computing 3 5 B+",
                                "FIZ101L Fizik Lab 1 2 E"]


def test_g53_sayisal_kodlu_ikinci_ders(tmp_path):
    cikti = _metin_transkripti(tmp_path, ["BLM101 Programlama 4 6 AA 1801102 Sayısal Kodlu Ders 3 5 BA"])
    # Sayısal kod ders kodu biçiminde değildir (tablodaki sayısal kodlu derslerle aynı): kod null, ders korunur.
    assert _alanlar(cikti) == [("BLM101", "Programlama", 4, 6.0, "AA"), (None, "Sayısal Kodlu Ders", 3, 5.0, "BA")]
    assert _kanitlar(cikti) == ["BLM101 Programlama 4 6 AA", "1801102 Sayısal Kodlu Ders 3 5 BA"]
    assert _uyari_kodlari(cikti) == [UyariKodu.ders_kodu_bulunamadi]


@pytest.mark.parametrize("satir, beklenen, uyari", [
    ("BLM101 Programlama 4 6 BLM102 Matematik 3 5 BA",
     [("BLM101", "Programlama", 4, 6.0, None), ("BLM102", "Matematik", 3, 5.0, "BA")], ("BLM101", "not")),
    ("BLM101 Programlama AA BLM102 Matematik 3 5 BA",
     [("BLM101", "Programlama", None, None, "AA"), ("BLM102", "Matematik", 3, 5.0, "BA")], ("BLM101", "yerel_kredi")),
    ("BLM101 Programlama 4 6 AA BLM102 3 5 BA",
     [("BLM101", "Programlama", 4, 6.0, "AA"), ("BLM102", None, 3, 5.0, "BA")], ("BLM102", "ders_adi")),
    ("BLM101 Programlama 4 85 AA BLM102 Matematik 3 5 BA",
     [("BLM101", "Programlama", None, None, "AA"), ("BLM102", "Matematik", 3, 5.0, "BA")], ("BLM101", "yerel_kredi")),
], ids=["not_eksik", "kredi_eksik", "ad_eksik", "gecersiz_akts"])
def test_g53_eksik_veya_hatali_ders_digerlerini_etkilemez(tmp_path, satir, beklenen, uyari):
    cikti = _metin_transkripti(tmp_path, [satir, "MAT101 Matematik I 4 6 CC"])
    assert _alanlar(cikti) == beklenen + [("MAT101", "Matematik I", 4, 6.0, "CC")]
    assert uyari in {(u.ders_kodu, u.alan) for u in cikti.uyarilar}
    # Eksik/hatalı ders yalnızca kendi uyarılarını alır; diğer dersler uyarısızdır.
    assert {u.ders_kodu for u in cikti.uyarilar} == {uyari[0]}


@pytest.mark.parametrize("ek", ["Öğr. No: 2020123456", "T.C. Kimlik No: 10000000146 Öğr. No: 2020123456"])
def test_g53_satir_sonundaki_etiketli_kisisel_veri_ayrilir_dersler_korunur(tmp_path, ek):
    cikti = _metin_transkripti(tmp_path, [f"BLM101 Programlama 4 6 AA BLM102 Matematik 3 5 BA {ek}"], boyut=8)
    assert _g53_sizinti(cikti) == []
    assert _alanlar(cikti) == [("BLM101", "Programlama", 4, 6.0, "AA"), ("BLM102", "Matematik", 3, 5.0, "BA")]
    assert _kanitlar(cikti) == ["BLM101 Programlama 4 6 AA", "BLM102 Matematik 3 5 BA"]
    assert UyariKodu.kisisel_veri_ayiklandi not in _uyari_kodlari(cikti)


def test_g53_etiketsiz_kisisel_veri_yalnizca_kendi_dersini_etkiler(tmp_path):
    # Etiketsiz e-posta son derse karışmış: G5.2.1 korumacı davranışı yalnızca o derste; ilk dersin kanıtı temiz kalır.
    cikti = _metin_transkripti(tmp_path, ["BLM101 Programlama 4 6 AA BLM102 Matematik 3 5 BA test@example.com"])
    assert _g53_sizinti(cikti) == []
    assert _alanlar(cikti)[0] == ("BLM101", "Programlama", 4, 6.0, "AA")
    assert _kanitlar(cikti)[0] == "BLM101 Programlama 4 6 AA"
    blm102 = cikti.dersler[1]
    assert (blm102.ders_kodu, blm102.kanit) == ("BLM102", None)
    assert {(u.ders_kodu, u.alan) for u in cikti.uyarilar if u.kod == UyariKodu.kisisel_veri_ayiklandi} >= {
        ("BLM102", "kanit")}
    assert all(u.ders_kodu == "BLM102" for u in cikti.uyarilar if u.kod == UyariKodu.kisisel_veri_ayiklandi)


@pytest.mark.parametrize("ek", [
    "TC 10000000146", "20201234 Zeynep Testoğlu", "2020123456 Zeynep Testoğlu", "NO 2020 123456 Zeynep",
    "AKTS 240 kredilik program",
], ids=["tc", "sekiz_haneli_no_ve_ad", "on_haneli_no_ve_ad", "no_oneki", "akts"])
def test_g53_kisisel_numara_veya_ders_disi_metin_ders_kodu_sanilmaz(tmp_path, ek):
    cikti = _metin_transkripti(tmp_path, [f"BLM101 Programlama 4 6 AA {ek}", "BLM102 Veri Yapıları 3 5 BB"])
    assert _g53_sizinti(cikti) == []
    assert _alanlar(cikti) == [("BLM101", "Programlama", 4, 6.0, "AA"), ("BLM102", "Veri Yapıları", 3, 5.0, "BB")]
    assert _kanitlar(cikti) == ["BLM101 Programlama 4 6 AA", "BLM102 Veri Yapıları 3 5 BB"]


@pytest.mark.parametrize("satir, beklenen", [
    ("END302 ISO 9001 Kalite Yönetimi 3 5 BB", [("END302", "ISO 9001 Kalite Yönetimi", 3, 5.0, "BB")]),
    ("BLM301 Yazılım Mühendisliği IEEE 829 Standardı 3 5 AA", [("BLM301", "Yazılım Mühendisliği IEEE 829 Standardı", 3, 5.0, "AA")]),
    ("HEM202 Doğum ve Kadın Sağlığı 4 6 CC SAG101 Doğum Sonrası Bakım 2 3 BB",
     [("HEM202", "Doğum ve Kadın Sağlığı", 4, 6.0, "CC"), ("SAG101", "Doğum Sonrası Bakım", 2, 3.0, "BB")]),
], ids=["iso_kodu", "ieee_kodu", "dogum_adlari"])
def test_g53_ders_adindaki_kod_benzeri_ifadeler_bolunmez(tmp_path, satir, beklenen):
    cikti = _metin_transkripti(tmp_path, [satir])
    assert _alanlar(cikti) == beklenen


def test_g53_iki_sutunlu_sayfa_tekrarlanan_metin_basligi(tmp_path):
    sayfa = Sayfa()
    y = sayfa.satirlar(20, 800, BASLIK + ["2023-2024 Güz", "AGNO: 3,00"], boyut=8)
    sol = ["Ders Kodu Dersin Adı Kredi AKTS Not", "BLM101 Programlama 4 6 AA", "BLM103 Fizik I 3 5 CC"]
    sag = ["Ders Kodu Dersin Adı Kredi AKTS Not", "BLM102 Matematik 3 5 BA", "BLM104 Kimya 2 3 G"]
    for s, d in zip(sol, sag):
        sayfa.metin(20, y, s, 8)
        sayfa.metin(310, y, d, 8)
        y -= 14
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))
    # Tekrarlanan başlık tek blok olarak okunur; sütun eşlemesi (kredi/AKTS) her ders için doğrudur.
    assert _alanlar(cikti) == [
        ("BLM101", "Programlama", 4, 6.0, "AA"), ("BLM102", "Matematik", 3, 5.0, "BA"),
        ("BLM103", "Fizik I", 3, 5.0, "CC"), ("BLM104", "Kimya", 2, 3.0, "G")]
    assert cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi


def test_g53_iki_sutunlu_tablo_her_blok_ayri_ders(tmp_path):
    sayfa = Sayfa()
    y = sayfa.satirlar(20, 800, BASLIK + ["2023-2024 Güz", "AGNO: 3,00"])
    sayfa.tablo(20, y, [50, 110, 35, 35, 35, 50, 110, 35, 35, 35], [
        ["Ders Kodu", "Dersin Adı", "Kredi", "AKTS", "Not"] * 2,
        ["BLM101", "Programlama", "4", "6", "AA", "BLM102", "Matematik", "3", "5", "BA"],
        ["BLM103", "Fizik I", "3", "5", "CC", "BLM104", "Kimya", "2", "3", "G"],
        ["BLM105", "Ağlar", "3", "5", "BB", None, None, None, None, None]])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))
    assert _alanlar(cikti) == [
        ("BLM101", "Programlama", 4, 6.0, "AA"), ("BLM102", "Matematik", 3, 5.0, "BA"),
        ("BLM103", "Fizik I", 3, 5.0, "CC"), ("BLM104", "Kimya", 2, 3.0, "G"), ("BLM105", "Ağlar", 3, 5.0, "BB")]
    assert _kanitlar(cikti)[:2] == ["BLM101 Programlama 4 6 AA", "BLM102 Matematik 3 5 BA"]
    assert cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi and cikti.uyarilar == []


S = ["kredi", "akts"]


@pytest.mark.parametrize("satir, sayisal, beklenen", [
    ("BLM101 Programlama 4 6 AA", S, ["BLM101"]),
    ("BLM101 Programlama 4 6 AA BLM102 Matematik 3 5 BA", S, ["BLM101", "BLM102"]),
    ("BLM101 Programlama 4 AA BLM102 Matematik 3 BA", [], ["BLM101", "BLM102"]),       # Başlıksız
    ("BLM101 Programlama 4 6 G BLM102 Matematik 3 5 E", S, ["BLM101", "BLM102"]),      # Tek harfli not
    ("BLM101 Fizik A BLM102 Matematik 3 5 BA", S, ["BLM101"]),          # Tek harf, önünde sayı yok: not sayılmaz
    ("BLM101 Programlama 4 6 AA BLM102", S, ["BLM101"]),                # Yalnızca kod: ders değil
    ("BLM101 Programlama 4 6 AA BLM102 dersi yerine sayılır", S, ["BLM101"]),          # Cümle devamı
    ("BLM101 Programlama 4 6 AA 1801102 Sayısal Ders 3 5 BA", S, ["BLM101", "1801102"]),
    ("BLM101 Programlama 4 6 AA 1801102 Sayısal Ders", S, ["BLM101"]),  # Sayısal kod: yeni bölüm notla bitmeli
    ("BLM101 Programlama 4 6 1801102 Sayısal Ders 3 5 BA", S, ["BLM101"]),             # Sayısal kod: önceki notlu olmalı
    ("BLM101 Programlama 4 6 AA Öğr. No: 2020 BLM205 Ağlar 3 5 BB", S, ["BLM101"]),     # Kodun önünde tam kayıt yok
])
def test_g53_ders_bolumleri_kurali(satir, sayisal, beklenen):
    kod, geri = satir.split(" ", 1)
    assert [k for k, _ in transkript._ders_bolumleri(kod, geri.split(" "), sayisal)] == beklenen


@pytest.mark.parametrize("sira, beklenen", [
    (["kod", "ad", "kredi", "not"] * 2, ["kod", "ad", "kredi", "not"]),
    (["kod", "ad", "t", "u", "kredi", "akts", "not"] * 2, ["kod", "ad", "t", "u", "kredi", "akts", "not"]),
    (["kod", "ad", "kredi", "not"] * 3, ["kod", "ad", "kredi", "not"]),
    (["kod", "ad", "kredi", "akts", "not"], ["kod", "ad", "kredi", "akts", "not"]),
    (["kod", "ad", "kredi", "not", "kod", "ad", "not"], ["kod", "ad", "kredi", "not", "kod", "ad", "not"]),
])
def test_g53_tekrarlanan_baslik_tek_bloga_iner(sira, beklenen):
    assert transkript._tek_blok(sira) == beklenen


# ── G5.4: başlık tanıma ve sütun eşleştirme ───────────────────────────────────────

G54_UST = BASLIK + ["2023-2024 Güz", "AGNO: 3,00"]
G54_GENISLIK5 = [70, 160, 75, 75, 75]


def _g54_tablo(tmp_path, basliklar, satirlar, genislik=None, ust=None):
    sayfa = Sayfa()
    y = sayfa.satirlar(50, 800, ust if ust is not None else G54_UST)
    sayfa.tablo(50, y, genislik or G54_GENISLIK5[:len(basliklar)], [basliklar] + satirlar)
    return _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))


def _tam(cikti):
    """Her dersin bütün alanları ve kanıtı."""
    return [(d.ders_kodu, d.ders_adi, d.yerel_kredi, d.akts, d.not_, d.donem, d.kanit.metin if d.kanit else None)
            for d in cikti.dersler]


G54_SATIRLAR = [["BLM101", "Programlama", "4", "6", "AA"], ["MAT102", "Matematik", "3", "5", "BA"]]
G54_BEKLENEN = [("BLM101", "Programlama", 4, 6.0, "AA", "2023-2024 Güz", "BLM101 | Programlama | 4 | 6 | AA"),
                ("MAT102", "Matematik", 3, 5.0, "BA", "2023-2024 Güz", "MAT102 | Matematik | 3 | 5 | BA")]


@pytest.mark.parametrize("basliklar", [
    ["Ders Kodu", "Ders Adı", "Yerel Kredi", "AKTS", "Not"],
    ["Kod", "Dersin Adı", "Kredi", "AKTS Kredisi", "Harf Notu"],
    ["Ders No", "Ders Adı", "Kredi", "AKTS", "Başarı Notu"],
    ["DERS KODU", "DERSİN ADI", "YEREL KREDİ", "AKTS", "HARF NOTU"],
], ids=["temel", "kredisi_harf_notu", "ders_no_basari_notu", "buyuk_harf"])
def test_g54_turkce_basliklar(tmp_path, basliklar):
    cikti = _g54_tablo(tmp_path, basliklar, G54_SATIRLAR)
    assert _tam(cikti) == G54_BEKLENEN
    assert cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi and cikti.uyarilar == []


@pytest.mark.parametrize("basliklar", [
    ["Course Code", "Course Name", "Credit", "ECTS", "Grade"],
    ["Course No", "Course Title", "Local Credit", "ECTS Credits", "Letter Grade"],
    ["Ders Kodu / Course Code", "Dersin Adı / Course Title", "Yerel Kredi (YK)", "AKTS / ECTS", "Not / Grade"],
], ids=["ingilizce", "ingilizce_uzun", "iki_dilli"])
def test_g54_ingilizce_ve_iki_dilli_basliklar(tmp_path, basliklar):
    cikti = _g54_tablo(tmp_path, basliklar, G54_SATIRLAR, genislik=[110, 130, 80, 60, 60])
    assert _tam(cikti) == G54_BEKLENEN
    assert cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi


def test_g54_ingilizce_metin_basligi(tmp_path):
    sayfa = Sayfa()
    sayfa.satirlar(50, 800, G54_UST + ["Course Code Course Name Credits ECTS Credits Grade",
                                       "BLM101 Programlama 4 6 AA", "MAT102 Matematik 3 5 BA"])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))
    # "ECTS Credits" tek sütundur (AKTS); yerel kredi sütunuyla karışmaz.
    assert _tam(cikti) == [("BLM101", "Programlama", 4, 6.0, "AA", "2023-2024 Güz", "BLM101 Programlama 4 6 AA"),
                           ("MAT102", "Matematik", 3, 5.0, "BA", "2023-2024 Güz", "MAT102 Matematik 3 5 BA")]
    assert cikti.uyarilar == []


@pytest.mark.parametrize("duzen", ["tablo", "metin"])
def test_g54_yk_kisaltmasi_yerel_kredidir(tmp_path, duzen):
    if duzen == "tablo":
        cikti = _g54_tablo(tmp_path, ["Ders Kodu", "Ders Adı", "YK", "AKTS", "Not"], G54_SATIRLAR)
        assert _tam(cikti) == G54_BEKLENEN
    else:
        sayfa = Sayfa()
        sayfa.satirlar(50, 800, G54_UST + ["Ders Kodu Ders Adı YK AKTS Not", "BLM101 Programlama 4 6 AA"])
        cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))
        assert _tam(cikti) == [("BLM101", "Programlama", 4, 6.0, "AA", "2023-2024 Güz", "BLM101 Programlama 4 6 AA")]
    assert cikti.uyarilar == []


def test_g54_ects_basligi_akts_olarak_okunur_yerel_krediye_yazilmaz(tmp_path):
    cikti = _g54_tablo(tmp_path, ["Kod", "Ad", "Kredi", "ECTS", "Not"],
                       [["BLM101", "Programlama", "3", "7,5", "AA"]])
    assert _tam(cikti) == [("BLM101", "Programlama", 3, 7.5, "AA", "2023-2024 Güz", "BLM101 | Programlama | 3 | 7,5 | AA")]
    # Yalnızca ECTS varsa yerel kredi boş kalır (AKTS dönüştürülmez).
    cikti = _g54_tablo(tmp_path, ["Course Code", "Course Name", "ECTS", "Grade"], [["BLM101", "Programlama", "6", "AA"]])
    assert _tam(cikti) == [("BLM101", "Programlama", None, 6.0, "AA", "2023-2024 Güz", "BLM101 | Programlama | 6 | AA")]
    assert _uyari_kodlari(cikti) == [UyariKodu.yalnizca_akts]


def test_g54_sayfalar_arasinda_baslik_degisir(tmp_path):
    s1, s2 = Sayfa(), Sayfa()
    y = s1.satirlar(50, 800, G54_UST)
    s1.tablo(50, y, G54_GENISLIK5, [["Ders Kodu", "Ders Adı", "Kredi", "AKTS", "Not"], ["BLM101", "Programlama", "4", "6", "AA"]])
    y = s2.satirlar(50, 800, ["2023-2024 Bahar"])
    # İkinci sayfada İngilizce başlık ve farklı sütun sırası: her sayfa kendi başlığıyla eşlenir.
    s2.tablo(50, y, G54_GENISLIK5, [["Course Code", "Course Name", "Grade", "ECTS", "YK"], ["MAT102", "Matematik", "BA", "5", "3"]])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [s1, s2]))
    assert _tam(cikti) == [
        ("BLM101", "Programlama", 4, 6.0, "AA", "2023-2024 Güz", "BLM101 | Programlama | 4 | 6 | AA"),
        ("MAT102", "Matematik", 3, 5.0, "BA", "2023-2024 Bahar", "MAT102 | Matematik | BA | 5 | 3")]
    assert [d.kanit.sayfa for d in cikti.dersler] == [1, 2]
    assert cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi


def test_g54_sayfalar_arasinda_sutun_sayisi_degisir_akts_sutunu_yok(tmp_path):
    s1, s2 = Sayfa(), Sayfa()
    y = s1.satirlar(50, 800, G54_UST)
    s1.tablo(50, y, G54_GENISLIK5, [["Kod", "Ad", "Kredi", "AKTS", "Not"], ["BLM101", "Programlama", "4", "6", "AA"]])
    y = s2.satirlar(50, 800, ["2023-2024 Bahar"])
    s2.tablo(50, y, [70, 200, 50, 50], [["Kod", "Ad", "Kredi", "Not"], ["MAT102", "Matematik", "3", "BA"]])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [s1, s2]))
    # İkinci sayfada AKTS yok: kredi ve not kaymaz, AKTS boş kalır.
    assert _tam(cikti) == [
        ("BLM101", "Programlama", 4, 6.0, "AA", "2023-2024 Güz", "BLM101 | Programlama | 4 | 6 | AA"),
        ("MAT102", "Matematik", 3, None, "BA", "2023-2024 Bahar", "MAT102 | Matematik | 3 | BA")]
    assert cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi


def test_g54_akts_sutunu_olmayan_tablo(tmp_path):
    cikti = _g54_tablo(tmp_path, ["Ders Kodu", "Ders Adı", "Kredi", "Not"],
                       [["BLM101", "Programlama", "4", "AA"], ["MAT102", "Matematik", "3", "BA"]])
    assert _tam(cikti) == [("BLM101", "Programlama", 4, None, "AA", "2023-2024 Güz", "BLM101 | Programlama | 4 | AA"),
                           ("MAT102", "Matematik", 3, None, "BA", "2023-2024 Güz", "MAT102 | Matematik | 3 | BA")]
    assert cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi and cikti.uyarilar == []


def test_g54_metin_basligi_ve_tablo_govdesi_birlikte(tmp_path):
    s1, s2 = Sayfa(), Sayfa()
    y = s1.satirlar(50, 800, G54_UST + ["Ders Kodu Ders Adı Yerel Kredi AKTS Not"])
    s1.tablo(50, y - 4, G54_GENISLIK5, G54_SATIRLAR)
    # İkinci sayfanın kendi metin başlığı (farklı sıra, AKTS yok): önceki sayfanın başlığı kullanılmaz.
    y = s2.satirlar(50, 800, ["2023-2024 Bahar", "Ders Kodu Ders Adı Not Kredi"])
    s2.tablo(50, y - 4, [70, 200, 50, 50], [["FIZ101", "Fizik", "CC", "3"]])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [s1, s2]))
    assert _tam(cikti) == G54_BEKLENEN + [("FIZ101", "Fizik", 3, None, "CC", "2023-2024 Bahar", "FIZ101 | Fizik | CC | 3")]
    assert cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi


def test_g54_basliksiz_farkli_sutun_sayili_tablo_tahmin_edilmez(tmp_path):
    s1, s2 = Sayfa(), Sayfa()
    y = s1.satirlar(50, 800, G54_UST)
    s1.tablo(50, y, G54_GENISLIK5, [["Ders Kodu", "Ders Adı", "Kredi", "AKTS", "Not"], G54_SATIRLAR[0]])
    # İkinci sayfada başlıksız, 4 sütunlu tablo: 5 sütunlu başlık uygulanmaz, değerler kaydırılmaz.
    s2.tablo(50, 800, [70, 200, 50, 50], [["MAT102", "Matematik", "3", "BA"]])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [s1, s2]))
    assert _tam(cikti) == G54_BEKLENEN[:1]
    assert cikti.ayrisma_durumu == AyrismaDurumu.kismi
    assert _uyari_kodlari(cikti) == [UyariKodu.kredi_sutunu_belirsiz]


def test_g54_basliksiz_ayni_sutun_sayili_devam_tablosu_okunur(tmp_path):
    s1, s2 = Sayfa(), Sayfa()
    y = s1.satirlar(50, 800, G54_UST)
    s1.tablo(50, y, G54_GENISLIK5, [["Ders Kodu", "Ders Adı", "Kredi", "AKTS", "Not"], G54_SATIRLAR[0]])
    s2.tablo(50, 800, G54_GENISLIK5, [G54_SATIRLAR[1]])  # Başlık tekrarlanmayan devam tablosu (mevcut davranış)
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [s1, s2]))
    assert _tam(cikti) == G54_BEKLENEN and cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi


def test_g54_tekrarlanan_gruplar_farkli_yapida(tmp_path):
    cikti = _g54_tablo(tmp_path, ["Kod", "Ad", "Kredi", "AKTS", "Not", "Kod", "Ad", "Kredi", "Not"], [
        ["BLM101", "Programlama", "4", "6", "AA", "MAT102", "Matematik", "3", "BA"],
        ["BLM103", "Ağlar", "3", "5", "CC", "FIZ101", "Fizik", "2", "BB"]],
        genislik=[50, 90, 35, 35, 35, 50, 90, 35, 35])
    # Sol grupta AKTS var, sağda yok: sağ grubun dersine soldaki AKTS yazılmaz.
    assert _tam(cikti) == [
        ("BLM101", "Programlama", 4, 6.0, "AA", "2023-2024 Güz", "BLM101 Programlama 4 6 AA"),
        ("MAT102", "Matematik", 3, None, "BA", "2023-2024 Güz", "MAT102 Matematik 3 BA"),
        ("BLM103", "Ağlar", 3, 5.0, "CC", "2023-2024 Güz", "BLM103 Ağlar 3 5 CC"),
        ("FIZ101", "Fizik", 2, None, "BB", "2023-2024 Güz", "FIZ101 Fizik 2 BB")]
    assert cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi


def test_g54_okunamayan_ikinci_grup_yanlis_eslenmez(tmp_path):
    # İkinci grubun başlığı güvenilir değil ("Açıklama", "Kredi (AKTS)"): yalnızca ilk grup okunur; ilk grubun
    # derslerine ikinci grubun hücreleri yazılmaz ve belge "kredi sütunu belirsiz" olarak işaretlenir.
    cikti = _g54_tablo(tmp_path, ["Kod", "Ad", "Kredi", "Not", "Kod", "Açıklama", "Kredi (AKTS)"], [
        ["BLM101", "Programlama", "4", "AA", "MAT102", "Matematik", "3"]], genislik=[50, 90, 35, 35, 50, 90, 60])
    assert _tam(cikti) == [("BLM101", "Programlama", 4, None, "AA", "2023-2024 Güz", "BLM101 Programlama 4 AA")]
    assert cikti.ayrisma_durumu == AyrismaDurumu.kismi
    assert UyariKodu.kredi_sutunu_belirsiz in _uyari_kodlari(cikti)


def test_g54_iki_sutunlu_duzenler_korunur(tmp_path):
    # G5.3 düzenleri: İngilizce tekrarlanan metin başlığı ve iki sütunlu tablo.
    sayfa = Sayfa()
    y = sayfa.satirlar(20, 800, G54_UST, boyut=8)
    for sol, sag in [("Course Code Course Name YK ECTS Grade",) * 2,
                     ("BLM101 Programlama 4 6 AA", "MAT102 Matematik 3 5 BA")]:
        sayfa.metin(20, y, sol, 8)
        sayfa.metin(310, y, sag, 8)
        y -= 14
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))
    assert _tam(cikti) == [("BLM101", "Programlama", 4, 6.0, "AA", "2023-2024 Güz", "BLM101 Programlama 4 6 AA"),
                           ("MAT102", "Matematik", 3, 5.0, "BA", "2023-2024 Güz", "MAT102 Matematik 3 5 BA")]


@pytest.mark.parametrize("basliklar, satir, kanit", [
    (["Ders Kodu", "Ders Adı", "Dönem", "Kredi", "Not"], ["BLM101", "Programlama", "Güz", "4", "AA"],
     "BLM101 | Programlama | Güz | 4 | AA"),
    (["Course Code", "Course Name", "Semester", "Credit", "Grade"], ["BLM101", "Programlama", "Güz", "4", "AA"],
     "BLM101 | Programlama | Güz | 4 | AA"),
    (["Ders Kodu", "Yarıyıl", "Ders Adı", "Kredi", "Not"], ["BLM101", "Güz", "Programlama", "4", "AA"],
     "BLM101 | Güz | Programlama | 4 | AA"),
], ids=["donem", "semester", "yariyil_adin_onunde"])
def test_g54_donem_sutunu_tabloda_dogru_okunur(tmp_path, basliklar, satir, kanit):
    ikinci = ["MAT102", "Bahar", "Matematik", "3", "BA"] if basliklar[1] == "Yarıyıl" else \
        ["MAT102", "Matematik", "Bahar", "3", "BA"]
    cikti = _g54_tablo(tmp_path, basliklar, [satir, ikinci])
    # Dönem hücresi dersin dönemidir; ada veya krediye karışmaz. Dönem başlığı (2023-2024 Güz) yerine hücre kullanılır.
    assert [t[:6] for t in _tam(cikti)] == [("BLM101", "Programlama", 4, None, "AA", "Güz"),
                                            ("MAT102", "Matematik", 3, None, "BA", "Bahar")]
    assert _tam(cikti)[0][6] == kanit


def test_g54_donem_sutunu_metin_satirinda_ada_karismaz(tmp_path):
    sayfa = Sayfa()
    sayfa.satirlar(50, 800, BASLIK + ["AGNO: 3,00", "Ders Kodu Ders Adı Dönem Kredi Not",
                                      "BLM101 Programlama Güz 4 AA", "MAT102 Lineer Cebir 2023-2024 Bahar 3 BA"])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))
    assert _tam(cikti) == [("BLM101", "Programlama", 4, None, "AA", "Güz", "BLM101 Programlama Güz 4 AA"),
                           ("MAT102", "Lineer Cebir", 3, None, "BA", "2023-2024 Bahar",
                            "MAT102 Lineer Cebir 2023-2024 Bahar 3 BA")]


def test_g54_donem_son_sutunda_metin_satiri(tmp_path):
    sayfa = Sayfa()
    sayfa.satirlar(50, 800, BASLIK + ["AGNO: 3,00", "Ders Kodu Ders Adı Kredi Not Dönem", "BLM101 Programlama 4 AA Güz"])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))
    assert _tam(cikti) == [("BLM101", "Programlama", 4, None, "AA", "Güz", "BLM101 Programlama 4 AA Güz")]


def test_g54_donem_sutunu_yoksa_tahmin_edilmez(tmp_path):
    # Dönem sütunu yok: ders adındaki "Güz" kelimesi dönem sayılmaz, ad kesilmez.
    sayfa = Sayfa()
    sayfa.satirlar(50, 800, G54_UST + ["Ders Kodu Ders Adı Kredi Not", "PEY301 Peyzaj Tasarımı Güz 3 AA"])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))
    assert _tam(cikti) == [("PEY301", "Peyzaj Tasarımı Güz", 3, None, "AA", "2023-2024 Güz",
                            "PEY301 Peyzaj Tasarımı Güz 3 AA")]


def test_g54_sayfa_altindaki_donem_aciklamasi_sonraki_sayfaya_aktarilmaz(tmp_path):
    s1, s2 = Sayfa(), Sayfa()
    s1.satirlar(50, 800, G54_UST + ["Ders Kodu Ders Adı Kredi AKTS Not", "BLM101 Programlama 4 6 AA"])
    s1.satirlar(50, 80, ["2023-2024 Bahar dönemi kayıt yenileme 01.02.2024 tarihindedir.",
                         "2023-2024 Güz Dönemi Ortalaması: 3,10"])
    s2.satirlar(50, 800, ["MAT102 Matematik 3 5 BA", "2023-2024 Bahar", "FIZ101 Fizik 2 3 CC"])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [s1, s2]))
    # Açıklama/özet satırı dönem başlığı değildir: ikinci sayfanın ilk dersi Güz döneminde kalır.
    assert [(d.ders_kodu, d.donem, d.kanit.sayfa) for d in cikti.dersler] == [
        ("BLM101", "2023-2024 Güz", 1), ("MAT102", "2023-2024 Güz", 2), ("FIZ101", "2023-2024 Bahar", 2)]
    assert _tam(cikti)[1] == ("MAT102", "Matematik", 3, 5.0, "BA", "2023-2024 Güz", "MAT102 Matematik 3 5 BA")


@pytest.mark.parametrize("basliklar", [
    ["Ders Kodu", "Ders Adı", "Kredi (AKTS)", "Not"],
    ["Ders Kodu", "Ders Adı", "Credit / ECTS", "Not"],
    ["Ders Kodu", "Ders Adı", "Kredi", "Kredi", "Not"],
], ids=["kredi_akts_parantez", "credit_ects", "tekrarlanan_kredi"])
def test_g54_belirsiz_basliklar_yanlis_alana_eslenmez(tmp_path, basliklar):
    satir = ["BLM101", "Programlama"] + ["4"] * (len(basliklar) - 3) + ["AA"]
    cikti = _g54_tablo(tmp_path, basliklar, [satir], genislik=[70, 160] + [75] * (len(basliklar) - 2))
    ders = cikti.dersler[0]
    # Belirsiz sütun ne krediye ne AKTS'ye yazılır; kod, ad ve not doğru okunur; belge belirsiz olarak işaretlenir.
    assert (ders.ders_kodu, ders.ders_adi, ders.yerel_kredi, ders.akts, ders.not_) == ("BLM101", "Programlama", None, None, "AA")
    assert ders.kanit.metin == " | ".join(satir)
    assert UyariKodu.kredi_sutunu_belirsiz in _uyari_kodlari(cikti)
    assert cikti.ayrisma_durumu == AyrismaDurumu.kismi


@pytest.mark.parametrize("hucre, sutun", [
    ("Ders Kodu", "kod"), ("Course Code", "kod"), ("Course No", "kod"), ("Ders No", "kod"), ("Kod", "kod"),
    ("Ders Adı", "ad"), ("Dersin Adı", "ad"), ("Course Name", "ad"), ("Course Title", "ad"),
    ("Yerel Kredi", "kredi"), ("Kredi", "kredi"), ("YK", "kredi"), ("Local Credit", "kredi"), ("Credit", "kredi"),
    ("AKTS", "akts"), ("ECTS", "akts"), ("AKTS Kredisi", "akts"), ("ECTS Credits", "akts"),
    ("Not", "not"), ("Harf Notu", "not"), ("Başarı Notu", "not"), ("Grade", "not"), ("Letter Grade", "not"),
    ("Dönem", "donem"), ("Yarıyıl", "donem"), ("Semester", "donem"), ("Term", "donem"),
    ("ders kodu", "kod"), ("DERS ADI", "ad"), ("Yerel Kredi (YK)", "kredi"), ("Not / Grade", "not"),
    ("Kredi (AKTS)", None), ("Credit / ECTS", None), ("Ders Saati", None), ("Sıra No", None), ("No", None),
    ("Kredi (T+U)", None), ("Açıklama", None),
])
def test_g54_baslik_hucresi_eslestirme_kurali(hucre, sutun):
    assert transkript._hucre_sutunu(hucre) == sutun


@pytest.mark.parametrize("metin, beklenen", [
    ("2022-2023 Güz Dönemi", "2022-2023 Güz Dönemi"), ("1. Yarıyıl", "1. Yarıyıl"), ("Fall 2023", "Fall 2023"),
    ("Dönem: 2023-2024 Güz", "2023-2024 Güz"), ("2023-2024 Güz Yarıyılı Dersleri", "2023-2024 Güz Yarıyılı"),
    ("2023-2024 Bahar dönemi kayıt yenileme 01.02.2024 tarihindedir.", None),
    ("2023-2024 Güz Dönemi Ortalaması: 3,10", None),
])
def test_g54_donem_basligi_kurali(metin, beklenen):
    assert transkript._donem_bul(metin) == beklenen


# ── G5.5: satırlara bölünmüş ders adları ──────────────────────────────────────────

G55_MAT = ("MAT101", "Matematik I", 4, 6.0, "CC", "2023-2024 Güz", "MAT101 Matematik I 4 6 CC")


def _g55(tmp_path, satirlar):
    """G51_UST başlığı (Kod Ad Kredi AKTS Not) altında metin satırları + kontrol dersi MAT101."""
    return _metin_transkripti(tmp_path, satirlar + ["MAT101 Matematik I 4 6 CC"])


@pytest.mark.parametrize("satirlar, beklenen", [
    (["BLM101 Bilgisayar", "Programlama 4 6 AA"],
     ("BLM101", "Bilgisayar Programlama", 4, 6.0, "AA", "2023-2024 Güz", "BLM101 Bilgisayar Programlama 4 6 AA")),
    (["MAT102 Diferansiyel", "Denklemler 3 5 BB"],
     ("MAT102", "Diferansiyel Denklemler", 3, 5.0, "BB", "2023-2024 Güz", "MAT102 Diferansiyel Denklemler 3 5 BB")),
    (["FIZ101 Genel Fizik", "Laboratuvarı 2 3 BA"],
     ("FIZ101", "Genel Fizik Laboratuvarı", 2, 3.0, "BA", "2023-2024 Güz", "FIZ101 Genel Fizik Laboratuvarı 2 3 BA")),
], ids=["blm101", "mat102", "fiz101"])
def test_g55_iki_satira_bolunmus_ders_adi(tmp_path, satirlar, beklenen):
    cikti = _g55(tmp_path, satirlar)
    assert _tam(cikti) == [beklenen, G55_MAT]
    assert cikti.dersler[0].kanit.sayfa == 1
    assert cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi and cikti.uyarilar == []


@pytest.mark.parametrize("satirlar, beklenen", [
    (["FIZ101 Genel", "Fizik", "Laboratuvarı 2 3 BA"],
     ("FIZ101", "Genel Fizik Laboratuvarı", 2, 3.0, "BA", "2023-2024 Güz", "FIZ101 Genel Fizik Laboratuvarı 2 3 BA")),
    (["TDE101 Türk Dili", "ve Edebiyatı", "I 2 2 BB"],
     ("TDE101", "Türk Dili ve Edebiyatı I", 2, 2.0, "BB", "2023-2024 Güz", "TDE101 Türk Dili ve Edebiyatı I 2 2 BB")),
], ids=["genel_fizik", "turk_dili"])
def test_g55_uc_satira_bolunmus_ders_adi(tmp_path, satirlar, beklenen):
    cikti = _g55(tmp_path, satirlar)
    assert _tam(cikti) == [beklenen, G55_MAT]
    assert cikti.uyarilar == []


def test_g55_cok_kelimeli_ders_adi(tmp_path):
    cikti = _g55(tmp_path, ["BLM201 Nesneye Yönelik", "Programlama ve Tasarım Desenleri 4 6 BA"])
    assert _tam(cikti) == [("BLM201", "Nesneye Yönelik Programlama ve Tasarım Desenleri", 4, 6.0, "BA", "2023-2024 Güz",
                            "BLM201 Nesneye Yönelik Programlama ve Tasarım Desenleri 4 6 BA"), G55_MAT]


def test_g55_devam_satirinda_yalnizca_kredi_akts_not(tmp_path):
    # Ad ilk satırda tamam, değerler alt satırda: değerler ada eklenmez, kendi alanlarına yazılır.
    cikti = _g55(tmp_path, ["BLM101 Bilgisayar Programlama", "4 6 AA"])
    assert _tam(cikti) == [("BLM101", "Bilgisayar Programlama", 4, 6.0, "AA", "2023-2024 Güz",
                            "BLM101 Bilgisayar Programlama 4 6 AA"), G55_MAT]
    assert cikti.uyarilar == []


def test_g55_yeni_ders_koduyla_baslayan_satir_eklenmez(tmp_path):
    cikti = _g55(tmp_path, ["BLM104 Bilgisayar", "BLM105 Ağlar 3 5 BA"])
    # BLM104 devam satırı bulamadı: G5.5 öncesi davranış (ad tek satır, kredi/not boş, uyarılar yalnızca BLM104'te).
    assert _tam(cikti) == [("BLM104", "Bilgisayar", None, None, None, "2023-2024 Güz", "BLM104 Bilgisayar"),
                           ("BLM105", "Ağlar", 3, 5.0, "BA", "2023-2024 Güz", "BLM105 Ağlar 3 5 BA"), G55_MAT]
    assert {u.ders_kodu for u in cikti.uyarilar} == {"BLM104"}


def test_g55_baslik_satiri_ders_adina_eklenmez(tmp_path):
    cikti = _g55(tmp_path, ["BLM101 Bilgisayar", "Ders Kodu Dersin Adı Kredi AKTS Not", "BLM102 Ağlar 3 5 BA"])
    assert _tam(cikti) == [("BLM101", "Bilgisayar", None, None, None, "2023-2024 Güz", "BLM101 Bilgisayar"),
                           ("BLM102", "Ağlar", 3, 5.0, "BA", "2023-2024 Güz", "BLM102 Ağlar 3 5 BA"), G55_MAT]


@pytest.mark.parametrize("ara", ["2023-2024 Bahar Dönemi", "2023-2024 Bahar dönemi kayıt yenileme",
                                 "Açıklama: muaf dersler", "* Muafiyet ile alınmıştır", "Toplam Kredi 30"])
def test_g55_donem_aciklama_ve_dipnot_ders_adina_eklenmez(tmp_path, ara):
    cikti = _metin_transkripti(tmp_path, ["BLM101 Bilgisayar", ara, "Programlama 4 6 AA", "MAT101 Matematik I 4 6 CC"])
    blm101 = cikti.dersler[0]
    assert (blm101.ders_kodu, blm101.ders_adi, blm101.yerel_kredi, blm101.akts, blm101.not_, blm101.kanit.metin) == (
        "BLM101", "Bilgisayar", None, None, None, "BLM101 Bilgisayar")
    assert blm101.donem == "2023-2024 Güz"           # Dönem başlığından önce yazılır
    assert [d.ders_kodu for d in cikti.dersler] == ["BLM101", "MAT101"]


@pytest.mark.parametrize("devam", ["Öğr. No: 2020123456", "Zeynep Testoğlu 2020123456 4 6 AA", "test@example.com 4 6 AA"],
                         ids=["etiketli_no", "etiketsiz_uzun_no", "eposta"])
def test_g55_kisisel_veri_iceren_satir_ders_adina_eklenmez(tmp_path, devam):
    cikti = _g55(tmp_path, ["BLM101 Bilgisayar", devam])
    assert _g53_sizinti(cikti) == []
    assert _tam(cikti) == [("BLM101", "Bilgisayar", None, None, None, "2023-2024 Güz", "BLM101 Bilgisayar"), G55_MAT]


def test_g55_ayni_satirda_iki_ders_ve_sonraki_satirda_ad_devami(tmp_path):
    cikti = _g55(tmp_path, ["BLM101 Programlama 4 6 AA BLM102 Bilgisayar", "Mühendisliği 3 5 BA"])
    assert _tam(cikti) == [
        ("BLM101", "Programlama", 4, 6.0, "AA", "2023-2024 Güz", "BLM101 Programlama 4 6 AA"),
        ("BLM102", "Bilgisayar Mühendisliği", 3, 5.0, "BA", "2023-2024 Güz", "BLM102 Bilgisayar Mühendisliği 3 5 BA"),
        G55_MAT]
    assert cikti.uyarilar == []


def test_g55_devam_satirinda_yeni_ders_baslar_kanitlar_karismaz(tmp_path):
    cikti = _metin_transkripti(tmp_path, [
        "BLM101 Bilgisayar", "Programlama 4 6 AA BLM102 Matematik 3 5 BA",
        "BLM103 Fizik 2 3 CC BLM104 Kimya 2 3 BB FIZ105 Optik 1 2 DD"], boyut=8)
    assert _tam(cikti) == [
        ("BLM101", "Bilgisayar Programlama", 4, 6.0, "AA", "2023-2024 Güz", "BLM101 Bilgisayar Programlama 4 6 AA"),
        ("BLM102", "Matematik", 3, 5.0, "BA", "2023-2024 Güz", "BLM102 Matematik 3 5 BA"),
        ("BLM103", "Fizik", 2, 3.0, "CC", "2023-2024 Güz", "BLM103 Fizik 2 3 CC"),
        ("BLM104", "Kimya", 2, 3.0, "BB", "2023-2024 Güz", "BLM104 Kimya 2 3 BB"),
        ("FIZ105", "Optik", 1, 2.0, "DD", "2023-2024 Güz", "FIZ105 Optik 1 2 DD")]
    assert cikti.uyarilar == []


def test_g55_tablo_devam_satiri_ad_hucresinde(tmp_path):
    cikti = _g54_tablo(tmp_path, ["Ders Kodu", "Ders Adı", "Kredi", "AKTS", "Not"], [
        ["BLM101", "Bilgisayar", "4", "6", "AA"], [None, "Programlama", None, None, None],
        ["MAT102", "Matematik", "3", "5", "BA"]])
    assert _tam(cikti) == [
        ("BLM101", "Bilgisayar Programlama", 4, 6.0, "AA", "2023-2024 Güz", "BLM101 | Bilgisayar | 4 | 6 | AA Programlama"),
        ("MAT102", "Matematik", 3, 5.0, "BA", "2023-2024 Güz", "MAT102 | Matematik | 3 | 5 | BA")]
    assert cikti.uyarilar == []


def test_g55_iki_sutunlu_tablo_devam_satiri(tmp_path):
    cikti = _g54_tablo(tmp_path, ["Kod", "Ad", "Kredi", "AKTS", "Not"] * 2, [
        ["BLM101", "Bilgisayar", "4", "6", "AA", "BLM102", "Veri", "3", "5", "BA"],
        [None, "Programlama", None, None, None, None, "Yapıları", None, None, None]],
        genislik=[45, 70, 35, 35, 35, 45, 70, 35, 35, 35])
    assert _tam(cikti) == [
        ("BLM101", "Bilgisayar Programlama", 4, 6.0, "AA", "2023-2024 Güz", "BLM101 Bilgisayar 4 6 AA Programlama"),
        ("BLM102", "Veri Yapıları", 3, 5.0, "BA", "2023-2024 Güz", "BLM102 Veri 3 5 BA Yapıları")]


@pytest.mark.parametrize("satir", [
    [None, "Seçmeli Dersler", None, None, None], [None, "Elective Courses", None, None, None],
    [None, "Programlama", "4", None, None],
], ids=["grup_basligi", "elective", "baska_hucre_dolu"])
def test_g55_tablo_belirsiz_satir_ada_eklenmez(tmp_path, satir):
    cikti = _g54_tablo(tmp_path, ["Ders Kodu", "Ders Adı", "Kredi", "AKTS", "Not"],
                       [["BLM101", "Bilgisayar", "4", "6", "AA"], satir, ["MAT102", "Matematik", "3", "5", "BA"]])
    assert _tam(cikti)[0] == ("BLM101", "Bilgisayar", 4, 6.0, "AA", "2023-2024 Güz", "BLM101 | Bilgisayar | 4 | 6 | AA")
    assert _tam(cikti)[-1] == ("MAT102", "Matematik", 3, 5.0, "BA", "2023-2024 Güz", "MAT102 | Matematik | 3 | 5 | BA")


def test_g55_tablo_tek_hucreli_ad_degismez(tmp_path):
    cikti = _g54_tablo(tmp_path, ["Ders Kodu", "Ders Adı", "Kredi", "AKTS", "Not"],
                       [["BLM101", "Bilgisayar Programlama", "4", "6", "AA"], ["MAT102", "Matematik", "3", "5", "BA"]])
    assert _tam(cikti) == [
        ("BLM101", "Bilgisayar Programlama", 4, 6.0, "AA", "2023-2024 Güz", "BLM101 | Bilgisayar Programlama | 4 | 6 | AA"),
        ("MAT102", "Matematik", 3, 5.0, "BA", "2023-2024 Güz", "MAT102 | Matematik | 3 | 5 | BA")]


def test_g55_belirsiz_devam_satirlari_guvenli_davranis(tmp_path):
    # Kaydı tamamlamayan açıklama satırları ve sonraki sayfadaki satır birleştirilmez.
    s1, s2 = Sayfa(), Sayfa()
    s1.satirlar(20, 800, G51_UST + ["BLM101 Bilgisayar", "Bu satır bir açıklamadır", "ve ders bilgisi içermez",
                                    "ancak üçüncü satır da var", "BLM102 Ağlar 3 5 BA", "BLM103 Bilgisayar"])
    s1.metin(20, 300, "Programlama 4 6 AA")              # Aynı sayfada ama uzak: devam satırı sayılmaz
    s1.metin(20, 100, "BLM104 Sistem")
    s2.satirlar(20, 800, ["Analizi 3 5 BB"])              # Sonraki sayfa: devam satırı sayılmaz
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [s1, s2]))
    assert _tam(cikti) == [
        ("BLM101", "Bilgisayar", None, None, None, "2023-2024 Güz", "BLM101 Bilgisayar"),
        ("BLM102", "Ağlar", 3, 5.0, "BA", "2023-2024 Güz", "BLM102 Ağlar 3 5 BA"),
        ("BLM103", "Bilgisayar", None, None, None, "2023-2024 Güz", "BLM103 Bilgisayar"),
        ("BLM104", "Sistem", None, None, None, "2023-2024 Güz", "BLM104 Sistem")]
    assert cikti.ayrisma_durumu == AyrismaDurumu.kismi


def test_g55_g52_ve_g521_davranislari_korunur(tmp_path):
    cikti = _g55(tmp_path, ["BLM101 Bilgisayar", "Programlama 4 6 AA Öğr. No: 2020123456",
                            "AKTS 240 kredilik program", "BLM102 Ağlar 3 5 BA"])
    # Kişisel veri içeren satır birleştirilmez; ders dışı metin ders üretmez; sızıntı yok.
    assert _g53_sizinti(cikti) == []
    assert [t[:5] for t in _tam(cikti)] == [("BLM101", "Bilgisayar", None, None, None),
                                            ("BLM102", "Ağlar", 3, 5.0, "BA"), G55_MAT[:5]]


@pytest.mark.parametrize("kod, parcalar, sayisal, beklenen", [
    ("BLM101", ["Bilgisayar"], ["kredi", "akts"], True),
    ("BLM101", ["Genel", "Fizik"], [], True),
    ("BLM101", ["Programlama", "4", "6", "AA"], ["kredi", "akts"], False),     # Tam kayıt
    ("BLM101", ["Programlama", "AA"], ["kredi", "akts"], False),               # Notlu
    ("BLM101", ["Fizik", "2"], ["kredi", "akts"], False),                      # Sayı içeriyor: belirsiz
    ("BLM101", ["Programlama", "Öğr.", "No:", "2020123456"], ["kredi", "akts"], False),  # Kişisel veri
    ("AKTS", ["240", "kredilik"], ["kredi", "akts"], False),                    # Ders dışı
    ("BLM101", ["dersi", "yerine"], ["kredi", "akts"], False),                  # Cümle devamı
])
def test_g55_eksik_ad_kaydi_kurali(kod, parcalar, sayisal, beklenen):
    assert transkript._eksik_ad_kaydi(kod, parcalar, sayisal) is beklenen


# ── GÖREV 5.6: sayısal alanlar, not biçimleri ve dönem eşleme ─────────────────────

def _g56_metin(tmp_path, satirlar, ust=None):
    sayfa = Sayfa()
    sayfa.satirlar(50, 800, (ust if ust is not None else G54_UST) + satirlar)
    return _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))


def test_g56_akts_krediden_once_tablo(tmp_path):
    cikti = _g54_tablo(tmp_path, ["Kod", "Ad", "AKTS", "Kredi", "Not"], [["BLM101", "Programlama", "6", "4", "AA"]])
    assert _tam(cikti) == [("BLM101", "Programlama", 4, 6.0, "AA", "2023-2024 Güz", "BLM101 | Programlama | 6 | 4 | AA")]


def test_g56_akts_krediden_once_metin(tmp_path):
    # Metin başlığında "AKTS Kredi" iki ayrı sütundur (başlıkta başka kredi sütunu yok); sıra başlıktan alınır.
    cikti = _g56_metin(tmp_path, ["Kod Ad AKTS Kredi Not", "BLM101 Programlama 6 4 AA", "MAT102 Matematik 1 5 3 BA"])
    assert _tam(cikti) == [("BLM101", "Programlama", 4, 6.0, "AA", "2023-2024 Güz", "BLM101 Programlama 6 4 AA"),
                           ("MAT102", "Matematik 1", 3, 5.0, "BA", "2023-2024 Güz", "MAT102 Matematik 1 5 3 BA")]


def test_g56_akts_kredisi_ve_ects_credits_tek_sutun_kalir():
    assert transkript._sutun_sirasi("kod ad akts kredisi not") == ["kod", "ad", "akts", "not"]
    assert transkript._sutun_sirasi("course code course name credits ects credits grade") == \
        ["kod", "ad", "kredi", "akts", "not"]
    assert transkript._sutun_sirasi("kod ad kredi akts kredi not") == ["kod", "ad", "kredi", "akts", "not"]
    assert transkript._sutun_sirasi("kod ad akts kredi not") == ["kod", "ad", "akts", "kredi", "not"]


def test_g56_ondalikli_kredi_ve_akts(tmp_path):
    cikti = _g56_metin(tmp_path, ["Kod Ad Kredi AKTS Not", "BLM101 Programlama 4,0 6,5 AA", "BLM102 Veri 2,5 4 BB",
                                  "BLM103 Ağlar 3 5 CC"])
    assert _tam(cikti) == [
        ("BLM101", "Programlama", 4, 6.5, "AA", "2023-2024 Güz", "BLM101 Programlama 4,0 6,5 AA"),
        ("BLM102", "Veri", None, 4.0, "BB", "2023-2024 Güz", "BLM102 Veri 2,5 4 BB"),
        ("BLM103", "Ağlar", 3, 5.0, "CC", "2023-2024 Güz", "BLM103 Ağlar 3 5 CC")]
    uyari = [u for u in cikti.uyarilar if u.kod == UyariKodu.ondalikli_kredi]
    assert [(u.ders_kodu, u.alan) for u in uyari] == [("BLM102", "yerel_kredi")]


def test_g56_sayisal_not_aktsye_yazilmaz(tmp_path):
    # "85" not sütunundadır; AKTS olamaz, ada da eklenmez. Belgenin diğer dersleri etkilenmez.
    cikti = _g56_metin(tmp_path, ["Kod Ad Kredi AKTS Not", "BLM101 Programlama 4 6 85", "BLM102 Veri 3 5 BA"])
    assert _tam(cikti) == [("BLM101", "Programlama", None, None, None, "2023-2024 Güz", "BLM101 Programlama 4 6 85"),
                           ("BLM102", "Veri", 3, 5.0, "BA", "2023-2024 Güz", "BLM102 Veri 3 5 BA")]
    tablo = _g54_tablo(tmp_path, ["Kod", "Ad", "Kredi", "AKTS", "Not"], [["BLM101", "Programlama", "4", "6", "85"]])
    assert _tam(tablo)[0][:5] == ("BLM101", "Programlama", 4, 6.0, "85")


@pytest.mark.parametrize("not_", ["AA", "BA", "CB", "DD", "FF", "A", "B+", "C-", "F", "G", "E"])
def test_g56_harf_notu_bicimleri(tmp_path, not_):
    cikti = _g56_metin(tmp_path, ["Kod Ad Kredi AKTS Not", f"BLM101 Programlama 4 6 {not_}"])
    assert _tam(cikti) == [("BLM101", "Programlama", 4, 6.0, not_, "2023-2024 Güz", f"BLM101 Programlama 4 6 {not_}")]


def test_g56_bilinmeyen_not_diger_alanlari_bozmaz(tmp_path):
    cikti = _g56_metin(tmp_path, ["Kod Ad Kredi AKTS Not", "BLM101 Programlama 4 6 BA+", "BLM102 Veri 3 5 BB-",
                                  "BLM103 Ağlar 3 5 XY"])
    assert _tam(cikti) == [("BLM101", "Programlama", 4, 6.0, "BA+", "2023-2024 Güz", "BLM101 Programlama 4 6 BA+"),
                           ("BLM102", "Veri", 3, 5.0, "BB-", "2023-2024 Güz", "BLM102 Veri 3 5 BB-"),
                           ("BLM103", "Ağlar", 3, 5.0, "XY", "2023-2024 Güz", "BLM103 Ağlar 3 5 XY")]


def test_g56_eksik_not_alanlari_kaydirmaz(tmp_path):
    # Not eksik: kredi ve AKTS yerinde kalır; ad sonundaki Roma rakamı not sayılmaz.
    cikti = _g56_metin(tmp_path, ["Kod Ad Kredi AKTS Not", "BLM101 Programlama 4 6", "FIZ102 Fizik II 3 5"])
    assert _tam(cikti) == [("BLM101", "Programlama", 4, 6.0, None, "2023-2024 Güz", "BLM101 Programlama 4 6"),
                           ("FIZ102", "Fizik II", 3, 5.0, None, "2023-2024 Güz", "FIZ102 Fizik II 3 5")]


def test_g56_eksik_sayisal_alan_rastgele_atanmaz(tmp_path):
    # Kredi mi AKTS mi eksik bilinemez: tek sayı hiçbir alana yazılmaz, uyarı üretilir.
    cikti = _g56_metin(tmp_path, ["Kod Ad Kredi AKTS Not", "BLM101 Programlama 4 AA", "BLM102 Veri 3 5 BA"])
    assert _tam(cikti) == [("BLM101", "Programlama", None, None, "AA", "2023-2024 Güz", "BLM101 Programlama 4 AA"),
                           ("BLM102", "Veri", 3, 5.0, "BA", "2023-2024 Güz", "BLM102 Veri 3 5 BA")]
    assert UyariKodu.kredi_sutunu_belirsiz in _uyari_kodlari(cikti)


def test_g56_donem_sutunu_ortada(tmp_path):
    cikti = _g56_metin(tmp_path, ["Kod Ad Kredi Dönem AKTS Not", "BLM101 Programlama 4 Güz 6 AA",
                                  "BLM102 Veri Yapıları 3 2023-2024 Bahar 5 BA"])
    assert _tam(cikti) == [
        ("BLM101", "Programlama", 4, 6.0, "AA", "Güz", "BLM101 Programlama 4 Güz 6 AA"),
        ("BLM102", "Veri Yapıları", 3, 5.0, "BA", "2023-2024 Bahar", "BLM102 Veri Yapıları 3 2023-2024 Bahar 5 BA")]


def test_g56_donem_son_sutunda_iki_ders_ayni_satirda(tmp_path):
    cikti = _g56_metin(tmp_path, ["Kod Ad Kredi AKTS Not Dönem",
                                  "BLM101 Programlama 4 6 AA Güz BLM102 Matematik 3 5 BA+ Bahar"])
    assert _tam(cikti) == [("BLM101", "Programlama", 4, 6.0, "AA", "Güz", "BLM101 Programlama 4 6 AA Güz"),
                           ("BLM102", "Matematik", 3, 5.0, "BA+", "Bahar", "BLM102 Matematik 3 5 BA+ Bahar")]


def test_g56_sayisal_donem_yalnizca_guvenilir_baglamda(tmp_path):
    # Not ile dönem arasında: "1" dönemdir. Dönem sütunu adın hemen ardındaysa "1" ders adının parçasıdır.
    son = _g56_metin(tmp_path, ["Kod Ad Kredi Not Dönem", "BLM101 Programlama 4 AA 1"])
    assert _tam(son) == [("BLM101", "Programlama", 4, None, "AA", "1", "BLM101 Programlama 4 AA 1")]
    ad_ardi = _g56_metin(tmp_path, ["Kod Ad Dönem Kredi Not", "MAT101 Matematik 1 4 AA"])
    assert _tam(ad_ardi) == [("MAT101", "Matematik 1", 4, None, "AA", "2023-2024 Güz", "MAT101 Matematik 1 4 AA")]


def test_g56_donem_sutunu_bicimleri(tmp_path):
    cikti = _g56_metin(tmp_path, ["Kod Ad Dönem Kredi Not", "BLM101 Programlama Semester 1 4 AA",
                                  "BLM102 Veri Yapıları 1. Yarıyıl 3 BB", "BLM103 Ağlar Güz Dönemi 3 CC",
                                  "BLM104 Sistem Fall 2 BA", "BLM105 Mimari Spring 2024 3 BB",
                                  "BLM106 Grafik 2nd Semester 3 CB"])
    assert [(k, a, kr, n, d) for k, a, kr, _, n, d, _ in _tam(cikti)] == [
        ("BLM101", "Programlama", 4, "AA", "Semester 1"), ("BLM102", "Veri Yapıları", 3, "BB", "1. Yarıyıl"),
        ("BLM103", "Ağlar", 3, "CC", "Güz Dönemi"), ("BLM104", "Sistem", 2, "BA", "Fall"),
        ("BLM105", "Mimari", 3, "BB", "Spring 2024"), ("BLM106", "Grafik", 3, "CB", "2nd Semester")]
    assert _tam(cikti)[0][6] == "BLM101 Programlama Semester 1 4 AA"


@pytest.mark.parametrize("metin, beklenen", [
    ("Semester 1", "Semester 1"), ("Spring Semester", "Spring Semester"), ("2nd Semester", "2nd Semester"),
    ("Güz Dönemi", "Güz Dönemi"), ("Bahar Yarıyılı Dersleri", "Bahar Yarıyılı"), ("Fall Term", "Fall Term"),
    ("Semester 1 GPA: 3,10", None), ("Spring Semester registration ends", None), ("Güz Dönemi Ortalaması 3,10", None),
])
def test_g56_donem_basligi_bicimleri(metin, beklenen):
    assert transkript._donem_bul(metin) == beklenen


def test_g56_ingilizce_donem_basliklari_derslere_uygulanir(tmp_path):
    cikti = _g56_metin(tmp_path, ["Semester 1", "Ders Kodu Ders Adı Kredi Not", "BLM101 Programlama 4 AA",
                                  "Spring Semester", "BLM102 Veri 3 BB", "Semester 1 GPA: 3,10", "BLM103 Ağlar 3 CC"],
                       ust=BASLIK + ["AGNO: 3,00"])
    assert [(d.ders_kodu, d.donem) for d in cikti.dersler] == [
        ("BLM101", "Semester 1"), ("BLM102", "Spring Semester"), ("BLM103", "Spring Semester")]


def test_g56_bolunmus_ad_ve_donem_sutunu(tmp_path):
    # G5.5 ile birlikte: ad iki satıra bölünmüş, dönem son sütunda.
    cikti = _g56_metin(tmp_path, ["Kod Ad Kredi AKTS Not Dönem", "BLM101 Bilgisayar", "Programlama 4 6 AA Güz",
                                  "BLM102 Veri 3 5 BA Bahar"])
    assert _tam(cikti) == [
        ("BLM101", "Bilgisayar Programlama", 4, 6.0, "AA", "Güz", "BLM101 Bilgisayar Programlama 4 6 AA Güz"),
        ("BLM102", "Veri", 3, 5.0, "BA", "Bahar", "BLM102 Veri 3 5 BA Bahar")]


def test_g56_gecersiz_deger_belgeyi_dusurmez(tmp_path):
    cikti = _g56_metin(tmp_path, ["Kod Ad AKTS Kredi Not", "BLM101 Programlama 99 4 AA", "BLM102 Veri 5 3 BA"])
    assert cikti.ayrisma_durumu == AyrismaDurumu.kismi
    assert _tam(cikti) == [("BLM101", "Programlama", None, None, "AA", "2023-2024 Güz", "BLM101 Programlama 99 4 AA"),
                           ("BLM102", "Veri", 3, 5.0, "BA", "2023-2024 Güz", "BLM102 Veri 5 3 BA")]


def test_g56_parser_surumu():
    # G5.6'da 0.2.8 oldu; G5.7 (atlanan ders satırlarının raporlanması) ile 0.2.9'a yükseltildi.
    assert transkript.PARSER_SURUMU == "transkript-0.2.9"


# ── GÖREV 5.7: atlanan ve ayrıştırılamayan ders satırlarının raporlanması ─────────
from app.agents.parser.sozlesme import UyariSeviyesi, uyari_seviyesi  # noqa: E402

G57_BASLIK = "Kod Ad Kredi AKTS Not"
G57_VERI = ("BLM102", "Veri", 3, 5.0, "BA", "2023-2024 Güz", "BLM102 Veri 3 5 BA")
G57_KISISEL = ("Ali", "Veli", "Testoğlu", "2020123456", "12345678901", "0532", "ali@ornek.edu.tr")


def _atlananlar(cikti):
    return [u for u in cikti.uyarilar if u.kod == UyariKodu.ders_satiri_atlandi]


def _g57_metin(tmp_path, satirlar):
    """G54_UST (6 satır) + başlık (7. satır) + satırlar (8. satırdan itibaren)."""
    return _g56_metin(tmp_path, [G57_BASLIK] + satirlar)


def _g57_dogrula(uyari, sayfa, satir, ders_kodu, neden):
    assert uyari.kod == UyariKodu.ders_satiri_atlandi
    assert uyari_seviyesi(uyari.kod) == UyariSeviyesi.eksik
    assert (uyari.sayfa, uyari.ders_kodu, uyari.alan) == (sayfa, ders_kodu, "ders")
    assert uyari.mesaj.startswith(f"{sayfa}. sayfanın {satir}. satırı bir ders kaydı olabilir")
    assert neden in uyari.mesaj


def _ham_metin_yok(cikti, *parcalar):
    for uyari in cikti.uyarilar:
        for parca in parcalar + G57_KISISEL:
            assert parca not in uyari.mesaj


def test_g57_ders_koduyla_baslayan_eksik_satir(tmp_path):
    cikti = _g57_metin(tmp_path, ["BLM101", "BLM102 Veri 3 5 BA"])
    assert _tam(cikti) == [G57_VERI]
    [uyari] = _atlananlar(cikti)
    _g57_dogrula(uyari, 1, 8, "BLM101", "ders kaydı tamamlanamadı")
    assert cikti.ayrisma_durumu == AyrismaDurumu.kismi


def test_g57_kodsuz_ders_satiri(tmp_path):
    cikti = _g57_metin(tmp_path, ["Bilgisayar Programlama 4 6 AA", "BLM102 Veri 3 5 BA"])
    assert _tam(cikti) == [G57_VERI]
    [uyari] = _atlananlar(cikti)
    _g57_dogrula(uyari, 1, 8, None, "ders kodu belirlenemedi")
    _ham_metin_yok(cikti, "Bilgisayar", "Programlama")


def test_g57_kod_satiri_ve_kodsuz_kaydi_tek_uyari(tmp_path):
    # Kod bir satırda, kaydın geri kalanı alt satırda: aynı ders, tek uyarı (kod satırında).
    cikti = _g57_metin(tmp_path, ["BLM101", "Programlama 4 6 AA", "BLM102 Veri 3 5 BA"])
    assert _tam(cikti) == [G57_VERI]
    [uyari] = _atlananlar(cikti)
    _g57_dogrula(uyari, 1, 8, "BLM101", "ders kaydı tamamlanamadı")


def test_g57_basliksiz_tablo_satiri_tek_genel_uyariyla_raporlanir(tmp_path):
    sayfa = Sayfa()
    y = sayfa.satirlar(50, 800, G54_UST + ["Ders Kodu Ders Adı Kredi Not", "BLM201 Mevcut 3 AA"])
    sayfa.tablo(50, y - 4, [70, 160, 50, 50, 50], [["BLM101", "Programlama", "4", "6", "AA"],
                                                   ["BLM102", "Veri", "3", "5", "BA"]])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))
    assert _tam(cikti) == [("BLM201", "Mevcut", 3, None, "AA", "2023-2024 Güz", "BLM201 Mevcut 3 AA")]
    # Sütun belirsizliği ve atlanan satırlar tek uyarıda: ayrı `ders_satiri_atlandi` üretilmez.
    assert _uyari_kodlari(cikti) == [UyariKodu.kredi_sutunu_belirsiz]
    [uyari] = cikti.uyarilar
    assert uyari_seviyesi(uyari.kod) == UyariSeviyesi.eksik
    assert uyari.sayfa == 1
    assert "eşleşmeyen 2 tablo satırı" in uyari.mesaj and "1. sayfa 9. satır; 1. sayfa 10. satır" in uyari.mesaj
    _ham_metin_yok(cikti, "Programlama", "Veri", "BLM101")
    assert cikti.ayrisma_durumu == AyrismaDurumu.kismi


def test_g57_okunamayan_tablo_grubu(tmp_path):
    cikti = _g54_tablo(tmp_path, ["Kod", "Ad", "Kredi", "Not", "Kod", "Açıklama", "Xyz", "Qwe"],
                       [["BLM101", "Programlama", "4", "AA", "BLM102", "Veri", "3", "BA"]],
                       genislik=[55, 85, 40, 40, 55, 85, 40, 40])
    assert [t[:5] for t in _tam(cikti)] == [("BLM101", "Programlama", 4, None, "AA")]
    [uyari] = _atlananlar(cikti)
    _g57_dogrula(uyari, 1, 8, "BLM102", "tablo grubunun sütun yapısı belirsiz")
    _ham_metin_yok(cikti, "Veri")


def test_g57_sayisal_alan_eslesmedi_ders_korunur_tek_uyari(tmp_path):
    # Ders oluşur; sayısal alanların eşleşmediği dersin kendi uyarısıyla (tek) bildirilir, atlanan satır sayılmaz.
    cikti = _g57_metin(tmp_path, ["BLM101 Programlama 4 AA", "BLM102 Veri 3 5 BA"])
    assert _tam(cikti)[0] == ("BLM101", "Programlama", None, None, "AA", "2023-2024 Güz", "BLM101 Programlama 4 AA")
    assert [(u.kod, u.ders_kodu, u.sayfa) for u in cikti.uyarilar] == [
        (UyariKodu.kredi_sutunu_belirsiz, "BLM101", 1)]
    assert _atlananlar(cikti) == []


def test_g57_g53_ayrilamayan_ders_bolumu(tmp_path):
    # İlk dersin kaydı tamamlanmadığı için ikinci ders güvenle ayrılamaz; ayrı ders uydurulmaz, raporlanır.
    cikti = _g57_metin(tmp_path, ["BLM101 Programlama BLM103 Matematik 3 5 BA", "BLM102 Veri 3 5 BA"])
    assert [d.ders_kodu for d in cikti.dersler] == ["BLM101", "BLM102"]
    [uyari] = _atlananlar(cikti)
    _g57_dogrula(uyari, 1, 8, "BLM103", "önceki dersten güvenli biçimde ayrılamadı")
    _ham_metin_yok(cikti, "Programlama", "Matematik")


def test_g57_g53_ad_icindeki_standart_numarasi_uyari_uretmez(tmp_path):
    cikti = _g57_metin(tmp_path, ["END302 ISO 9001 Kalite Yönetimi 3 5 BA"])
    assert _tam(cikti)[0][:5] == ("END302", "ISO 9001 Kalite Yönetimi", 3, 5.0, "BA")
    assert _atlananlar(cikti) == []


def test_g57_g55_birlestirilemeyen_ad_tek_uyari(tmp_path):
    # Ad satırları arasına altbilgi girmiş: altbilgi ada eklenmez; ders ilk satırıyla yazılır, kayıt satırı ayrıca
    # raporlanmaz (aynı ders tek uyarı).
    cikti = _g57_metin(tmp_path, ["BLM101 Bilgisayar", "Ağları", "Sayfa 1/2 - Bu belge elektronik olarak üretilmiştir.",
                                  "Programlama 4 6 AA", "BLM102 Veri 3 5 BA"])
    assert [(d.ders_kodu, d.ders_adi) for d in cikti.dersler] == [("BLM101", "Bilgisayar"), ("BLM102", "Veri")]
    [uyari] = _atlananlar(cikti)
    _g57_dogrula(uyari, 1, 9, "BLM101", "adının devamı olabilecek satır")
    _ham_metin_yok(cikti, "Ağları", "Programlama", "Sayfa 1/2")


def test_g57_g55_altbilgi_ada_eklenmez(tmp_path):
    cikti = _g57_metin(tmp_path, ["BLM101 Bilgisayar", "Page 2 of 3", "BLM102 Veri 3 5 BA"])
    assert [(d.ders_kodu, d.ders_adi) for d in cikti.dersler] == [("BLM101", "Bilgisayar"), ("BLM102", "Veri")]
    assert _atlananlar(cikti) == []


def test_g57_ders_disi_metin_uyari_uretmez(tmp_path):
    cikti = _g57_metin(tmp_path, ["BLM102 Veri 3 5 BA", "YÖK 2547 sayılı kanun hükümlerine göre düzenlenmiştir.",
                                  "AKTS 240 kredilik program", "Bu belge 5070 sayılı kanuna göre imzalanmıştır.",
                                  "Kayıt yenileme 01.02.2024 tarihindedir.", "ÖRNEK ÜNİVERSİTESİ ÖĞRENCİ İŞLERİ"])
    assert _tam(cikti) == [G57_VERI]
    assert cikti.uyarilar == []
    assert cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi


@pytest.mark.parametrize("satir", ["Sayfa 1 / 2", "1/2", "Page 2 of 3", "- 2 -", "Sayfa 2"])
def test_g57_sayfa_altbilgisi_uyari_uretmez(tmp_path, satir):
    cikti = _g57_metin(tmp_path, ["BLM102 Veri 3 5 BA", satir])
    assert _tam(cikti) == [G57_VERI]
    assert cikti.uyarilar == [] and cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi


def test_g57_agno_ve_toplam_satirlari_uyari_uretmez(tmp_path):
    cikti = _g57_metin(tmp_path, ["BLM102 Veri 3 5 BA", "Toplam 30 60", "Genel Toplam 120 240", "YANO 3,10",
                                  "Dönem Ortalaması 3,20"])
    assert _tam(cikti) == [G57_VERI]
    assert _atlananlar(cikti) == []
    assert UyariKodu.kredi_sutunu_belirsiz not in _uyari_kodlari(cikti)


def test_g57_kisisel_veri_iceren_satirlar_uyariya_girmez(tmp_path):
    # Kişisel bilgi satırları ders adayı değildir; atlanan ders satırının uyarısına da ham metin girmez.
    cikti = _g57_metin(tmp_path, ["Adı Soyadı: Ali Veli Testoğlu", "Öğrenci No: 2020123456",
                                  "Ali Veli 2020123456 4 6 AA", "Tel 0532 123 45 67 ali@ornek.edu.tr 4 6 AA",
                                  "BLM101", "BLM102 Veri 3 5 BA"])
    assert _tam(cikti) == [G57_VERI]
    [uyari] = _atlananlar(cikti)
    _g57_dogrula(uyari, 1, 12, "BLM101", "ders kaydı tamamlanamadı")
    _ham_metin_yok(cikti)


def test_g57_ayni_satir_icin_tek_uyari(tmp_path):
    # Satırda iki ayrılamayan ders kodu: satır başına tek uyarı.
    cikti = _g57_metin(tmp_path, ["BLM101 Programlama BLM103 Fizik BLM104 Kimya 3 5 BA", "BLM102 Veri 3 5 BA"])
    assert len(_atlananlar(cikti)) == 1
    assert len(cikti.uyarilar) == len({(u.kod, u.ders_kodu, u.sayfa, u.mesaj) for u in cikti.uyarilar})


def test_g57_basarili_dersler_atlanan_sayilmaz(tmp_path):
    # G5.3 (aynı satırda iki ders), G5.5 (bölünmüş ad), G5.6 (dönem ortada) başarıyla işlenir: uyarı yok.
    sayfa = Sayfa()
    sayfa.satirlar(50, 800, G54_UST + ["Kod Ad Kredi Dönem AKTS Not", "BLM101 Programlama 4 Güz 6 AA",
                                       "BLM102 Veri 3 Güz 5 BA MAT101 Matematik 4 Bahar 6 CC",
                                       "FIZ101 Genel", "Fizik 3 Bahar 5 BB"])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))
    assert [(d.ders_kodu, d.ders_adi, d.donem) for d in cikti.dersler] == [
        ("BLM101", "Programlama", "Güz"), ("BLM102", "Veri", "Güz"), ("MAT101", "Matematik", "Bahar"),
        ("FIZ101", "Genel Fizik", "Bahar")]
    assert cikti.uyarilar == [] and cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi


def test_g57_atlanan_satir_varken_dersler_korunur(tmp_path):
    cikti = _g57_metin(tmp_path, ["BLM101 Programlama 4 6 AA", "BLM103", "Bilgisayar Ağları 3 5 BB",
                                  "Yazılım Mühendisliği 3 5 CC", "BLM102 Veri 3 5 BA"])
    assert [d.ders_kodu for d in cikti.dersler] == ["BLM101", "BLM102"]
    assert _tam(cikti)[1] == G57_VERI
    # BLM103 + alt satırı tek uyarı; ayrı kodsuz satır ayrı uyarı.
    assert [(u.ders_kodu, u.sayfa) for u in _atlananlar(cikti)] == [("BLM103", 1), (None, 1)]
    assert cikti.ayrisma_durumu == AyrismaDurumu.kismi


def test_g57_hic_ders_olusmayan_belge_basarisiz(tmp_path):
    sayfa = Sayfa()
    y = sayfa.satirlar(50, 800, G54_UST)
    sayfa.tablo(50, y - 4, [70, 160, 50, 50], [["BLM101", "Programlama", "4", "AA"]])
    sayfa.satirlar(50, 600, [G57_BASLIK, "BLM102", "Veri Yapıları 3 5 BA"])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))
    assert cikti.ayrisma_durumu == AyrismaDurumu.basarisiz
    assert cikti.hata_kodu == HataKodu.ders_bulunamadi and cikti.dersler == []


def test_g57_seviye_ve_kod_tanimi():
    assert UyariKodu("ders_satiri_atlandi") == UyariKodu.ders_satiri_atlandi
    assert uyari_seviyesi("ders_satiri_atlandi") == UyariSeviyesi.eksik
    assert uyari_seviyesi("kredi_sutunu_belirsiz") == UyariSeviyesi.eksik


# ── P3: transkript olarak verilen başka tür belge (ör. ders kataloğu) ─────────
KATALOG_SATIRLARI = ["1. YARIYIL", "BLM101 - PROGRAMLAMAYA GİRİŞ (3–2–4–3)", "Algoritma kavramı.",
                     "BLM103 - MATEMATİK I (4–0–4–8)", "Limit ve türev."]
NOTSUZ_TABLO = ["2023-2024 Güz", "Kod Ad AKTS Kredi Not", "BLM101 Programlama 5 4", "BLM102 Veri 5 3"]


def _p3(tmp_path, satirlar):
    sayfa = Sayfa()
    sayfa.satirlar(50, 800, BASLIK + satirlar)
    return _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]))


def test_p3_hata_kodu_tanimli():
    assert HataKodu("belge_turu_uyumsuz") == HataKodu.belge_turu_uyumsuz


@pytest.mark.parametrize("satirlar", [KATALOG_SATIRLARI, NOTSUZ_TABLO], ids=["ders_katalogu", "notsuz_tablo"])
def test_p3_hic_not_ve_agno_yoksa_belge_turu_uyumsuz(tmp_path, satirlar):
    cikti = _p3(tmp_path, satirlar)
    assert cikti.ayrisma_durumu == AyrismaDurumu.basarisiz
    assert cikti.hata_kodu == HataKodu.belge_turu_uyumsuz
    assert cikti.dersler == [] and cikti.uyarilar == []


@pytest.mark.parametrize("satirlar", [KATALOG_SATIRLARI, NOTSUZ_TABLO], ids=["ders_katalogu", "notsuz_tablo"])
def test_p3_agno_satiri_varsa_notsuz_belge_kismi_kalir(tmp_path, satirlar):
    # Notları okunamayan ama AGNO satırı olan belge transkripttir: hoca notları düzeltebilsin diye kısmi kalır.
    cikti = _p3(tmp_path, satirlar + ["AGNO: 3.10"])
    assert cikti.ayrisma_durumu == AyrismaDurumu.kismi
    assert cikti.hata_kodu is None and cikti.mevcut_agno == 3.1
    assert [d.not_ for d in cikti.dersler] == [None, None]
    assert UyariKodu.not_bulunamadi in _uyari_kodlari(cikti)


def test_p3_tek_derste_not_varsa_agno_olmasa_da_kismi_kalir(tmp_path):
    cikti = _p3(tmp_path, ["2023-2024 Güz", "Kod Ad AKTS Kredi Not", "BLM101 Programlama 5 4 AA", "BLM102 Veri 5 3"])
    assert cikti.ayrisma_durumu == AyrismaDurumu.kismi
    assert [(d.ders_kodu, d.not_) for d in cikti.dersler] == [("BLM101", "AA"), ("BLM102", None)]
