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
