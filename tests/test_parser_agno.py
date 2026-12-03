"""Transkript AGNO çıkarımı: aday toplama, bağlam ve ölçek kuralları, belirsizlik. Bütün belgeler sentetiktir."""

import json

import pytest

from app.agents.parser import ayristir
from app.agents.parser.sozlesme import (
    AyrismaDurumu,
    BelgeTuru,
    ParserGirdisi,
    TranskriptCiktisi,
    UyariKodu,
    UyariSeviyesi,
    uyari_seviyesi,
)
from pdf_uretici import Sayfa, pdf_yaz

AGNO_UYARILARI = {UyariKodu.agno_bulunamadi, UyariKodu.agno_belirsiz, UyariKodu.agno_100luk}
BASLIK = ["ÖRNEK ÜNİVERSİTESİ", "Bölüm: Bilgisayar Mühendisliği", "2023-2024 Güz",
          "Ders Kodu Dersin Adı Kredi AKTS Not", "BLM101 Programlamaya Giriş 4 6 BB"]


def _transkript(tmp_path, satirlar, baslik=BASLIK) -> TranskriptCiktisi:
    sayfa = Sayfa()
    sayfa.satirlar(50, 800, baslik + satirlar)
    cikti = ayristir(ParserGirdisi(belge_turu=BelgeTuru.transkript, dosya_yolu=str(pdf_yaz(tmp_path / "t.pdf", [sayfa]))))
    assert isinstance(cikti, TranskriptCiktisi)
    TranskriptCiktisi.model_validate(cikti.sozlesme_json())
    return cikti


def _agno_uyarilari(cikti):
    return [u for u in cikti.uyarilar if u.kod in AGNO_UYARILARI]


def _dogrula(cikti, agno, uyari_kodu):
    """AGNO değeri, AGNO uyarısı (en fazla bir tane) ve seviyesi."""
    assert cikti.ayrisma_durumu != AyrismaDurumu.basarisiz  # Hiçbir AGNO girdisi belgeyi çökertmez
    assert cikti.mevcut_agno == agno
    uyarilar = _agno_uyarilari(cikti)
    if uyari_kodu is None:
        assert uyarilar == []
        assert cikti.agno_kaniti is not None
    else:
        assert [u.kod for u in uyarilar] == [uyari_kodu]
        assert uyari_seviyesi(uyarilar[0].kod) == UyariSeviyesi.eksik
        assert uyarilar[0].alan == "mevcut_agno"
        assert cikti.agno_kaniti is None
        assert cikti.ayrisma_durumu == AyrismaDurumu.kismi


# 1. Tek ve açık bir 4'lük AGNO
def test_tek_acik_dortluk_agno(tmp_path):
    cikti = _transkript(tmp_path, ["AGNO: 3,12"])
    _dogrula(cikti, 3.12, None)
    assert cikti.agno_kaniti.metin == "AGNO: 3,12" and cikti.agno_kaniti.sayfa == 1
    assert cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi


# 2. Aynı belgede 100'lük ve 4'lük AGNO
@pytest.mark.parametrize("satirlar", [
    ["AGNO (100'lük): 85,40 / AGNO (4'lük): 3,12"],
    ["AGNO (100'lük): 85,40", "AGNO (4'lük): 3,12"],
    ["AGNO (4'lük): 3,12", "AGNO (100'lük): 85,40"],
    ["100'lük sistemde AGNO: 85,40", "4'lük sistemde AGNO: 3,12"],
], ids=["ayni_satir", "once_100luk", "once_4luk", "olcek_oneki"])
def test_yuzluk_ve_dortluk_birlikte(tmp_path, satirlar):
    _dogrula(_transkript(tmp_path, satirlar), 3.12, None)


# 3. AGNO etiketinin yanında ölçek üst sınırı
@pytest.mark.parametrize("satir", ["AGNO: 3,12 / 4,00", "AGNO: 3,12/4", "AGNO (4,00 üzerinden): 3,12",
                                   "AGNO (4.00): 3,12", "GANO: 3,12 / 4"])
def test_olcek_ust_siniri_deger_sayilmaz(tmp_path, satir):
    _dogrula(_transkript(tmp_path, [satir]), 3.12, None)


def test_tam_puan_agno_gecerlidir(tmp_path):
    _dogrula(_transkript(tmp_path, ["AGNO: 4,00 / 4,00"]), 4.0, None)


# 4. Önceki dönem AGNO'su ile güncel AGNO birlikte
@pytest.mark.parametrize("satirlar", [
    ["Önceki Dönem AGNO: 2,80", "Genel AGNO: 3,12"],
    ["Genel AGNO: 3,12", "Önceki Dönem AGNO: 2,80"],
    ["AGNO: 3,12", "Önceki Dönem AGNO: 2,80"],
    ["Önceki AGNO: 2,80 AGNO: 3,12"],
    ["Previous Term CGPA: 2.80", "CGPA: 3.12"],
], ids=["once_onceki", "sonra_onceki", "etiketsiz_guncel", "ayni_satir", "ingilizce"])
def test_onceki_donem_agno_secilmez(tmp_path, satirlar):
    _dogrula(_transkript(tmp_path, satirlar), 3.12, None)


# 5. AGNO değerinden sonra açıklama cümlesi
def test_aciklama_cumlesindeki_sayi_agno_sayilmaz(tmp_path):
    cikti = _transkript(tmp_path, ["AGNO: 3,12", "AGNO 2,00'ın altında olan öğrenciler sınamalıdır."])
    _dogrula(cikti, 3.12, None)
    assert cikti.agno_kaniti.metin == "AGNO: 3,12"


@pytest.mark.parametrize("satir", [
    "AGNO 2,00'ın altında olan öğrenciler sınamalıdır.",
    "AGNO 2,00 ve üzeri olan öğrenciler çift ana dala başvurabilir.",
    "AGNO'su 2,00 olan öğrenciler",
    "AGNO 2.00 olan öğrenciler başarılı sayılır.",
    "Students with CGPA 2.00 or above are in good standing.",
])
def test_yalnizca_aciklama_cumlesi_varsa_agno_bulunamaz(tmp_path, satir):
    _dogrula(_transkript(tmp_path, [satir]), None, UyariKodu.agno_bulunamadi)


# 6. Yalnızca 100'lük ortalama
# (G4.2: ölçeği yazılmamış "Genel Not Ortalaması: 85,40" artık 100'lük sayılmaz; ölçeği yazılmış biçimi denenir.)
@pytest.mark.parametrize("satir", ["AGNO (100'lük): 85,40", "Genel Not Ortalaması (100'lük): 85,40",
                                   "AGNO: 85,40 / 100"])
def test_yalnizca_yuzluk_ortalama(tmp_path, satir):
    cikti = _transkript(tmp_path, [satir])
    _dogrula(cikti, None, UyariKodu.agno_100luk)
    uyari = _agno_uyarilari(cikti)[0]
    assert uyari.sayfa == 1 and "85" not in uyari.mesaj  # Değer ve ham metin uyarıya yazılmaz


# 7. AGNO bulunmaması
def test_agno_bulunmamasi(tmp_path):
    _dogrula(_transkript(tmp_path, ["Toplam Kredi: 30"]), None, UyariKodu.agno_bulunamadi)


# 8. Birden fazla çelişkili genel AGNO adayı
@pytest.mark.parametrize("satirlar", [
    ["Genel AGNO: 3,12", "Genel AGNO: 2,90"],
    ["AGNO: 3,12", "AGNO: 2,90"],
    ["Genel Not Ortalaması: 3,12", "Mezuniyet Not Ortalaması: 3,20"],
], ids=["iki_genel", "iki_etiketsiz_ayni_donem", "genel_ve_mezuniyet"])
def test_celiskili_adaylarda_deger_secilmez(tmp_path, satirlar):
    cikti = _transkript(tmp_path, satirlar)
    _dogrula(cikti, None, UyariKodu.agno_belirsiz)
    assert not any(s in _agno_uyarilari(cikti)[0].mesaj for s in ("3,12", "2,90", "3,20"))


def test_ayni_degerin_tekrari_celiski_degildir(tmp_path):
    cikti = _transkript(tmp_path, ["AGNO: 3,12", "Genel Not Ortalaması: 3,12"])
    _dogrula(cikti, 3.12, None)
    assert cikti.agno_kaniti.metin == "Genel Not Ortalaması: 3,12"  # Daha açık etiket kanıt olarak gösterilir


def test_donem_sonu_kumulatif_agno_serisinde_son_donem_secilir(tmp_path):
    baslik = ["ÖRNEK ÜNİVERSİTESİ", "Bölüm: Bilgisayar Mühendisliği", "Ders Kodu Dersin Adı Kredi AKTS Not"]
    cikti = _transkript(tmp_path, [
        "2022-2023 Güz", "BLM101 Programlamaya Giriş 4 6 BB", "YNO: 2,50 AGNO: 2,50",
        "2022-2023 Bahar", "BLM102 Veri Yapıları 3 5 AA", "YNO: 3,40 AGNO: 2,95",
        "2023-2024 Güz", "BLM201 Algoritmalar 4 6 BA", "YNO: 3,30 AGNO: 3,07",
    ], baslik=baslik)
    _dogrula(cikti, 3.07, None)
    assert cikti.agno_kaniti.metin == "YNO: 3,30 AGNO: 3,07"


@pytest.mark.parametrize("ust_bilgi, beklenen, uyari", [
    ("AGNO: 3,07", 3.07, None),                         # Belge başındaki özet, serinin son değeriyle aynı
    ("AGNO: 3,50", None, UyariKodu.agno_belirsiz),      # Belge başındaki özet seriyle çelişiyor
])
def test_belge_basindaki_agno_seriyle_karsilastirilir(tmp_path, ust_bilgi, beklenen, uyari):
    baslik = ["ÖRNEK ÜNİVERSİTESİ", "Bölüm: Bilgisayar Mühendisliği", ust_bilgi, "Ders Kodu Dersin Adı Kredi AKTS Not"]
    cikti = _transkript(tmp_path, [
        "2022-2023 Güz", "BLM101 Programlamaya Giriş 4 6 BB", "AGNO: 2,50",
        "2022-2023 Bahar", "BLM102 Veri Yapıları 3 5 AA", "AGNO: 3,07",
    ], baslik=baslik)
    _dogrula(cikti, beklenen, uyari)


def test_acik_genel_etiket_etiketsiz_seriden_once_gelir(tmp_path):
    baslik = ["ÖRNEK ÜNİVERSİTESİ", "Bölüm: Bilgisayar Mühendisliği", "Ders Kodu Dersin Adı Kredi AKTS Not"]
    cikti = _transkript(tmp_path, [
        "2022-2023 Güz", "BLM101 Programlamaya Giriş 4 6 BB", "AGNO: 2,50",
        "2022-2023 Bahar", "BLM102 Veri Yapıları 3 5 AA", "AGNO: 3,05",
        "Genel Ağırlıklı Not Ortalaması: 3,05",
    ], baslik=baslik)
    _dogrula(cikti, 3.05, None)


# 9. "Genel Ortalama" etiketi
def test_genel_ortalama_dogru_baglamda_kabul_edilir(tmp_path):
    _dogrula(_transkript(tmp_path, ["Genel Ortalama: 3,10"]), 3.10, None)


@pytest.mark.parametrize("satir", [
    "Güz Dönemi Genel Ortalama: 3,50",   # Satırda dönem işareti: dönemlik olabilir
    "Genel Ortalama (Yarıyıl): 3,50",
    "Genel Ortalama: 85,00",             # Ölçek yazılmamış, 0–4 dışı: ne 4'lük ne 100'lük aday
])
def test_genel_ortalama_belirsiz_baglamda_kabul_edilmez(tmp_path, satir):
    _dogrula(_transkript(tmp_path, [satir]), None, UyariKodu.agno_bulunamadi)


# 10. "Mezuniyet Not Ortalaması"
@pytest.mark.parametrize("satir", ["Mezuniyet Not Ortalaması: 3,45", "Mezuniyet Ortalaması: 3,45"])
def test_mezuniyet_not_ortalamasi(tmp_path, satir):
    _dogrula(_transkript(tmp_path, [satir]), 3.45, None)


# 11. Dönemlik ortalama genel AGNO olarak seçilmez
@pytest.mark.parametrize("satirlar, beklenen, uyari", [
    (["Dönem AGNO: 3,50"], None, UyariKodu.agno_bulunamadi),
    (["Yarıyıl GNO: 3,50"], None, UyariKodu.agno_bulunamadi),
    (["YNO: 3,50"], None, UyariKodu.agno_bulunamadi),
    (["Dönem Not Ortalaması: 3,50"], None, UyariKodu.agno_bulunamadi),
    (["Semester GPA: 3.50", "GPA: 3.50"], None, UyariKodu.agno_bulunamadi),
    (["Dönem AGNO: 3,50", "Genel AGNO: 3,10"], 3.10, None),
    (["Dönem Ortalaması: 3,50 Genel Not Ortalaması: 2,90"], 2.90, None),
])
def test_donemlik_ortalama_secilmez(tmp_path, satirlar, beklenen, uyari):
    _dogrula(_transkript(tmp_path, satirlar), beklenen, uyari)


# 12. Geçersiz veya aralık dışı sayılar belgeyi çökertmez
@pytest.mark.parametrize("satirlar, beklenen, uyari", [
    (["AGNO: 4,50"], None, UyariKodu.agno_bulunamadi),        # Ölçek yazılmamış, 4'ten büyük: aday değil (G4.2)
    (["AGNO (4'lük): 5,20"], None, UyariKodu.agno_bulunamadi),  # Ölçekle çelişen değer
    (["AGNO (100'lük): 185,00"], None, UyariKodu.agno_bulunamadi),
    (["AGNO: 250"], None, UyariKodu.agno_bulunamadi),
    (["AGNO: 3,12 / 3,40"], None, UyariKodu.agno_bulunamadi),  # İkinci sayı ölçek değil; belirsiz, alınmaz
    (["AGNO (100'lük): 3,12 / 4"], None, UyariKodu.agno_bulunamadi),  # Çelişen ölçek bilgisi
    (["AGNO: 3,1234"], None, UyariKodu.agno_bulunamadi),
    (["AGNO (4'lük): 5,20", "Genel AGNO: 3,10"], 3.10, None),
])
def test_aralik_disi_degerler_belgeyi_cokertmez(tmp_path, satirlar, beklenen, uyari):
    cikti = _transkript(tmp_path, satirlar)
    _dogrula(cikti, beklenen, uyari)
    assert [d.ders_kodu for d in cikti.dersler] == ["BLM101"]


# 13. Virgüllü ve noktalı ondalık gösterim
@pytest.mark.parametrize("satir, beklenen", [
    ("AGNO: 3,12", 3.12), ("AGNO: 3.12", 3.12), ("AGNO: 3,1", 3.1), ("AGNO: 3", 3.0),
    ("CGPA: 3.40", 3.4), ("GANO 2,85", 2.85), ("Cumulative GPA: 3.125", 3.125),
])
def test_virgullu_ve_noktali_ondalik(tmp_path, satir, beklenen):
    _dogrula(_transkript(tmp_path, [satir]), beklenen, None)


# ── Tablo, kişisel veri, sayfa ────────────────────────────────────────────────

def test_tablo_hucresindeki_agno(tmp_path):
    sayfa = Sayfa()
    y = sayfa.satirlar(50, 800, BASLIK)
    sayfa.tablo(50, y - 10, [150, 80], [["Toplam Kredi", "30"], ["AGNO", "3,12"], ["YANO", "3,40"]])
    cikti = ayristir(ParserGirdisi(belge_turu=BelgeTuru.transkript, dosya_yolu=str(pdf_yaz(tmp_path / "t.pdf", [sayfa]))))
    _dogrula(cikti, 3.12, None)
    assert cikti.agno_kaniti.metin == "AGNO | 3,12"


def test_agno_ikinci_sayfada_ve_kanit_sayfasi(tmp_path):
    s1, s2 = Sayfa(), Sayfa()
    s1.satirlar(50, 800, BASLIK)
    s2.satirlar(50, 800, ["Genel AGNO: 3,12"])
    cikti = ayristir(ParserGirdisi(belge_turu=BelgeTuru.transkript, dosya_yolu=str(pdf_yaz(tmp_path / "t.pdf", [s1, s2]))))
    _dogrula(cikti, 3.12, None)
    assert cikti.agno_kaniti.sayfa == 2


def test_agno_satirinda_kisisel_veri_varsa_kanit_saklanmaz(tmp_path):
    cikti = _transkript(tmp_path, ["Öğr. No: 2020123456 AGNO: 3,12"])
    assert cikti.mevcut_agno == 3.12 and cikti.agno_kaniti is None
    assert "2020123456" not in json.dumps(cikti.sozlesme_json(), ensure_ascii=False)


# ── G4.2: çelişkili adaylarda sessiz öncelik yok ──────────────────────────────

@pytest.mark.parametrize("satirlar", [
    ["AGNO: 2,90", "Genel AGNO: 3,10"],
    ["CGPA: 2.90", "Genel AGNO: 3,10"],
    ["Mezuniyet Not Ortalaması: 3,10", "AGNO: 2,90"],
    ["Genel AGNO: 3,10", "Genel Ortalama: 2,90"],
], ids=["agno_genel_agno", "cgpa_genel_agno", "mezuniyet_agno", "genel_agno_genel_ortalama"])
def test_acik_etiket_celisen_duz_adayi_gecersiz_kilamaz(tmp_path, satirlar):
    cikti = _transkript(tmp_path, satirlar)
    _dogrula(cikti, None, UyariKodu.agno_belirsiz)
    assert not any(s in _agno_uyarilari(cikti)[0].mesaj for s in ("3,10", "2,90", "2.90"))


@pytest.mark.parametrize("satirlar", [
    ["Genel AGNO: 3,10", "AGNO: 3,10"],
    ["AGNO: 3,10", "Mezuniyet Not Ortalaması: 3,10"],
], ids=["genel_agno_agno", "agno_mezuniyet"])
def test_acik_ve_duz_aday_ayni_degerde_secilir(tmp_path, satirlar):
    cikti = _transkript(tmp_path, satirlar)
    _dogrula(cikti, 3.10, None)
    assert cikti.agno_kaniti.metin == next(s for s in satirlar if not s.startswith("AGNO"))  # Açık etiket kanıt


_SERI_BASLIK = ["ÖRNEK ÜNİVERSİTESİ", "Bölüm: Bilgisayar Mühendisliği", "Ders Kodu Dersin Adı Kredi AKTS Not"]
_SERI = ["2022-2023 Güz", "BLM101 Programlamaya Giriş 4 6 BB", "AGNO: 2,50",
         "2022-2023 Bahar", "BLM102 Veri Yapıları 3 5 AA", "AGNO: 3,05"]


@pytest.mark.parametrize("acik_satir, beklenen, uyari", [
    ("Genel Ağırlıklı Not Ortalaması: 3,05", 3.05, None),                   # Serinin son değeriyle aynı
    ("Mezuniyet Not Ortalaması: 3,05", 3.05, None),
    ("Genel Ağırlıklı Not Ortalaması: 3,20", None, UyariKodu.agno_belirsiz),  # Son değerden farklı
    ("Genel AGNO: 2,50", None, UyariKodu.agno_belirsiz),                     # Serinin eski değeriyle aynı
], ids=["acik_son_deger", "mezuniyet_son_deger", "acik_farkli", "acik_eski_deger"])
def test_acik_aday_donem_sonu_serisiyle_karsilastirilir(tmp_path, acik_satir, beklenen, uyari):
    cikti = _transkript(tmp_path, _SERI + [acik_satir], baslik=_SERI_BASLIK)
    _dogrula(cikti, beklenen, uyari)
    if beklenen is not None:
        assert cikti.agno_kaniti.metin == acik_satir


def test_acik_aday_gecersiz_seriyle_secilmez(tmp_path):
    # Aynı dönem bloğunda iki farklı düz değer geçerli seri değildir; açık etiket bunu çözemez.
    cikti = _transkript(tmp_path, ["AGNO: 2,90", "AGNO: 3,10", "Genel AGNO: 3,10"])
    _dogrula(cikti, None, UyariKodu.agno_belirsiz)


# ── G4.2: "Genel Ortalama" ve 100'lük ölçek ───────────────────────────────────

@pytest.mark.parametrize("satirlar, beklenen, uyari", [
    (["Genel Ortalama (100'lük): 85,00"], None, UyariKodu.agno_100luk),
    (["Genel Ortalama: 85,00 / 100"], None, UyariKodu.agno_100luk),
    (["100'lük sistemde Genel Ortalama: 85,00"], None, UyariKodu.agno_100luk),
    (["Genel Ortalama: 3,10"], 3.10, None),
    (["Genel Ortalama: 85,00"], None, UyariKodu.agno_bulunamadi),        # Ölçek yazılmamış: tahmin edilmez
    (["Genel AGNO: 3,10", "Genel Ortalama (100'lük): 85,00"], 3.10, None),
    (["Genel Ortalama (100'lük): 85,00", "Genel Ortalama: 3,10"], 3.10, None),
    (["Güz Dönemi Genel Ortalama (100'lük): 85,00"], None, UyariKodu.agno_bulunamadi),  # Dönemlik
], ids=["parantez_100", "ust_100", "onek_100", "dortluk", "olceksiz_85", "dortluk_ve_yuzluk",
        "yuzluk_ve_genel_ortalama_dortluk", "donemlik_yuzluk"])
def test_genel_ortalama_olcek_kurallari(tmp_path, satirlar, beklenen, uyari):
    cikti = _transkript(tmp_path, satirlar)
    _dogrula(cikti, beklenen, uyari)
    if uyari == UyariKodu.agno_100luk:
        assert _agno_uyarilari(cikti)[0].sayfa == 1


# ── G4.2: ölçeği yazılmamış 4–100 arası değerler ──────────────────────────────

@pytest.mark.parametrize("satir, uyari", [
    ("AGNO: 4,01", UyariKodu.agno_bulunamadi),
    ("AGNO: 4,50", UyariKodu.agno_bulunamadi),
    ("AGNO: 5,20", UyariKodu.agno_bulunamadi),
    ("AGNO: 85,00", UyariKodu.agno_bulunamadi),
    ("Genel Not Ortalaması: 85,40", UyariKodu.agno_bulunamadi),
    ("AGNO (100'lük): 85,00", UyariKodu.agno_100luk),
    ("AGNO (4'lük): 4,50", UyariKodu.agno_bulunamadi),                 # Açık 4'lük ölçekte aralık dışı
], ids=["4_01", "4_50", "5_20", "85_olceksiz", "genel_not_ort_85_olceksiz", "85_yuzluk", "4luk_4_50"])
def test_olcegi_yazilmamis_buyuk_deger_yuzluk_sayilmaz(tmp_path, satir, uyari):
    _dogrula(_transkript(tmp_path, [satir]), None, uyari)


@pytest.mark.parametrize("satirlar", [
    ["AGNO: 85,00", "Genel AGNO: 3,10"],
    ["Genel AGNO: 3,10", "AGNO: 4,50"],
    ["AGNO (4'lük): 4,50", "Genel AGNO: 3,10"],
], ids=["olceksiz_85", "olceksiz_4_50", "dortluk_aralik_disi"])
def test_olcegi_belirsiz_deger_gecerli_adayi_bozmaz(tmp_path, satirlar):
    _dogrula(_transkript(tmp_path, satirlar), 3.10, None)


def test_uyari_seviyesi_yalnizca_agno_kodlari_icin_tanimli():
    assert {k: uyari_seviyesi(k) for k in AGNO_UYARILARI} == dict.fromkeys(AGNO_UYARILARI, UyariSeviyesi.eksik)
    assert uyari_seviyesi(UyariKodu.kurum_bulunamadi) is None
    assert "seviye" not in TranskriptCiktisi.model_fields["uyarilar"].annotation.__args__[0].model_fields
