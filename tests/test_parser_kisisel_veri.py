"""Parser kişisel veri koruması: etiket filtresi (Katman A), çıktı alanı son kontrolü (Katman B).

Bütün kişisel bilgiler sentetiktir (gerçek öğrenci verisi yoktur).
"""

import json

import pytest

from app.agents.parser import _kisisel_veri_son_kontrolu, ayristir, ortak, transkript
from app.agents.parser.sozlesme import (
    AyrismaDurumu,
    BelgeTuru,
    DersPaketiCiktisi,
    HataKodu,
    ParserGirdisi,
    TranskriptCiktisi,
    UyariKodu,
)
from pdf_uretici import Sayfa, pdf_yaz

# Sentetik kişisel veriler ve çıktı JSON'unda hiçbir biçimde geçmemesi gereken parçaları
AD, SOYAD = "Zeynep", "Testoğlu"
OGRENCI_NO = "2020123456"
TC = "12345678901"
EPOSTA = "test@example.com"
TELEFON = "05321234567"
DOGUM = "25.12.2004"
YASAK_PARCALAR = [AD, SOYAD, OGRENCI_NO, TC, EPOSTA, "example.com", TELEFON, "532", DOGUM, "2004"]


def _json(cikti) -> str:
    return json.dumps(cikti.sozlesme_json(), ensure_ascii=False)


def _sizan_parcalar(cikti):
    metin = _json(cikti)
    return [p for p in YASAK_PARCALAR if p in metin]


def _ayristir(yol, tur):
    cikti = ayristir(ParserGirdisi(belge_turu=tur, dosya_yolu=str(yol)))
    type(cikti).model_validate(cikti.sozlesme_json())
    return cikti


def _ayiklama_uyarilari(cikti):
    return [u for u in cikti.uyarilar if u.kod == UyariKodu.kisisel_veri_ayiklandi]


# ── Transkript ────────────────────────────────────────────────────────────────

@pytest.fixture()
def kisisel_transkript(tmp_path):
    sayfa = Sayfa()
    y = sayfa.satirlar(50, 800, [
        f"ÖRNEK ÜNİVERSİTESİ Öğrenci: {AD} {SOYAD}",       # P1
        "Bölüm: Bilgisayar Mühendisliği",
        f"Adı: {AD} Soyadı: {SOYAD}",                       # P9
        f"Okul No: {OGRENCI_NO}",                            # P8
        f"E-posta: {EPOSTA}",                                # P5
        f"Tel: {TELEFON}",                                   # P6
        f"Doğum Tarihi: {DOGUM}",                            # P7
        "2022-2023 Güz",
        "Ders Kodu Dersin Adı Kredi AKTS Not",
    ])
    # P2 / P3: iki sütunlu başlık bilgisi ders satırıyla aynı hizaya düşer ve tek satır olarak okunur.
    sayfa.metin(50, y, "BLM101 Programlamaya Giriş 4 6 BB")
    sayfa.metin(330, y, f"Öğr. No: {OGRENCI_NO}")
    sayfa.metin(50, y - 14, "BLM102 Veri Yapıları 3 5 AA")
    sayfa.metin(330, y - 14, f"T.C. Kimlik No: {TC}")
    sayfa.satirlar(50, y - 28, [
        "HEM202 Doğum ve Kadın Sağlığı 4 6 CC",               # P4
        "MAT101 Matematik 1 4 6 BA",                          # P10
        "FIZ102 Fizik 2 Laboratuvarı 1 2 AA",                 # P10
        "AGNO: 3,10",
    ])
    return _ayristir(pdf_yaz(tmp_path / "transkript.pdf", [sayfa]), BelgeTuru.transkript)


def _ders(cikti, kod):
    return next(d for d in cikti.dersler if d.ders_kodu == kod)


def test_transkript_json_ciktisinda_kisisel_veri_yok(kisisel_transkript):
    assert _sizan_parcalar(kisisel_transkript) == []


def test_p1_kurum_adi_kisisel_etiketten_once_ayrilir(kisisel_transkript):
    assert kisisel_transkript.kurum == "ÖRNEK ÜNİVERSİTESİ"
    assert kisisel_transkript.kurum_kaniti.metin == "ÖRNEK ÜNİVERSİTESİ"
    assert kisisel_transkript.bolum == "Bilgisayar Mühendisliği"


@pytest.mark.parametrize("kod", ["BLM101", "BLM102"], ids=["p2_ogrenci_no", "p3_tc_kimlik"])
def test_p2_p3_ders_satirina_karisan_numara_ders_adini_ve_kaniti_null_yapar(kisisel_transkript, kod):
    ders = _ders(kisisel_transkript, kod)
    assert ders.ders_kodu == kod            # Ders kodu bağımsız olarak güvenli, korunur
    assert ders.ders_adi is None            # "kod + ad" yedeği yok; şüpheli ad null
    assert ders.kanit is None               # Ham satır kanıt olarak saklanmaz
    uyarilar = {u.alan: u.sayfa for u in _ayiklama_uyarilari(kisisel_transkript) if u.ders_kodu == kod}
    assert uyarilar == {"kanit": 1, "ders_adi": 1}  # Kanıt silinse de kaynak satırın sayfası korunur


def test_p4_dogum_iceren_ders_adi_korunur(kisisel_transkript):
    ders = _ders(kisisel_transkript, "HEM202")
    assert ders.ders_adi == "Doğum ve Kadın Sağlığı"
    assert ders.kanit.metin == "HEM202 Doğum ve Kadın Sağlığı 4 6 CC"
    assert (ders.yerel_kredi, ders.not_) == (4, "CC")


def test_p10_ders_adindaki_normal_sayilar_filtrelenmez(kisisel_transkript):
    assert _ders(kisisel_transkript, "MAT101").ders_adi == "Matematik 1"
    assert _ders(kisisel_transkript, "FIZ102").ders_adi == "Fizik 2 Laboratuvarı"
    assert _ders(kisisel_transkript, "FIZ102").kanit is not None


def test_uyari_mesajlarinda_kisisel_veri_ve_ham_deger_yok(kisisel_transkript):
    for uyari in kisisel_transkript.uyarilar:
        assert not ortak.kisisel_veri_iceriyor(uyari.mesaj, siki=True)
        assert "Programlamaya" not in uyari.mesaj  # Ders adı veya ham satır mesaja yazılmaz
    assert kisisel_transkript.ayrisma_durumu == AyrismaDurumu.kismi


def test_kisisel_veri_yoksa_ayiklama_uyarisi_uretilmez(tmp_path):
    sayfa = Sayfa()
    sayfa.satirlar(50, 800, ["ÖRNEK ÜNİVERSİTESİ", "Bölüm: Bilgisayar Mühendisliği", "2022-2023 Güz",
                             "Ders Kodu Dersin Adı Kredi Not", "BLM101 Programlamaya Giriş 4 BB", "AGNO: 3,00"])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]), BelgeTuru.transkript)
    assert cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi and _ayiklama_uyarilari(cikti) == []


def test_kurum_adi_ayrilamiyorsa_null(tmp_path):
    sayfa = Sayfa()
    sayfa.satirlar(50, 800, [f"Öğrenci: {AD} {SOYAD} ÖRNEK ÜNİVERSİTESİ", "Bölüm: Bilgisayar Mühendisliği",
                             "Ders Kodu Dersin Adı Kredi Not", "BLM101 Programlamaya Giriş 4 BB"])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]), BelgeTuru.transkript)
    assert cikti.kurum is None and cikti.kurum_kaniti is None
    assert _sizan_parcalar(cikti) == []


# ── Ders bilgi paketi ─────────────────────────────────────────────────────────

@pytest.fixture()
def kisisel_ders_paketi(tmp_path):
    sayfa = Sayfa()
    sayfa.satirlar(50, 800, [
        f"Örnek Üniversitesi Öğrenci: {AD} {SOYAD}",      # P1
        "Hemşirelik Bölümü",
        f"Adı: {AD} Soyadı: {SOYAD}",                      # P9 (ders kodu etiketinden önce)
        "Ders Kodu: HEM202",
        "Dersin Adı: Doğum ve Kadın Sağlığı",              # P4
        "Kredi: 4   AKTS: 6",
        f"Öğretim Elemanı İletişim: {EPOSTA}",              # P5
        "Dersin İçeriği",
        "Doğum süreci ve doğum sonrası bakım.",
        f"Tel: {TELEFON}",                                  # P6
        "Haftalık Konular",
        "1. Hafta: Doğum öncesi bakım",
        "2. Hafta: Doğum eylemi",
        f"Okul No: {OGRENCI_NO}",                           # P8
        "3. Hafta: Doğum sonrası 2 haftalık izlem",         # P10
        "Öğrenme Çıktıları",
        "1. Doğum eylemini açıklar",
        "2. Bu dersi tamamlayan öğrenci: bakım planı yapar",
        f"Doğum Tarihi: {DOGUM}",                           # P7
        f"T.C. Kimlik No: {TC}",                            # P3
    ])
    return _ayristir(pdf_yaz(tmp_path / "paket.pdf", [sayfa]), BelgeTuru.ders_bilgi_paketi)


def test_ders_paketi_json_ciktisinda_kisisel_veri_yok(kisisel_ders_paketi):
    assert _sizan_parcalar(kisisel_ders_paketi) == []


def test_ders_paketi_gecerli_icerik_korunur(kisisel_ders_paketi):
    assert kisisel_ders_paketi.kurum == "Örnek Üniversitesi"
    ders = kisisel_ders_paketi.dersler[0]
    assert (ders.ders_kodu, ders.ders_adi, ders.yerel_kredi) == ("HEM202", "Doğum ve Kadın Sağlığı", 4)
    assert ders.ders_aciklamasi == "Doğum süreci ve doğum sonrası bakım."
    assert ders.haftalik_konular == ["Doğum öncesi bakım", "Doğum eylemi", "Doğum sonrası 2 haftalık izlem"]
    assert ders.ogrenme_ciktilari == ["Doğum eylemini açıklar", "Bu dersi tamamlayan öğrenci: bakım planı yapar"]
    assert ders.alan_kanitlari.ders_adi[0].metin == "Dersin Adı: Doğum ve Kadın Sağlığı"
    assert kisisel_ders_paketi.ayrisma_durumu == AyrismaDurumu.tamamlandi


def test_ders_paketinde_adi_etiketi_ders_adi_olarak_kalir(tmp_path):
    sayfa = Sayfa()
    sayfa.satirlar(50, 800, ["Örnek Üniversitesi", "Bilgisayar Mühendisliği Bölümü", "Kodu: BLM101",
                             "Adı: Programlamaya Giriş", "Kredi: 4"])
    ders = _ayristir(pdf_yaz(tmp_path / "p.pdf", [sayfa]), BelgeTuru.ders_bilgi_paketi).dersler[0]
    assert ders.ders_adi == "Programlamaya Giriş"
    assert ders.alan_kanitlari.ders_adi[0].metin == "Adı: Programlamaya Giriş"


# ── Yanlış pozitifler: bağlamsız tarih ve etiketsiz akademik sayılar korunur ──

AKADEMIK_SAYI = "2019876543"  # Etiketsiz arşiv numarası (öğrenci numarasıyla aynı uzunlukta)


def test_ders_paketinde_tarih_ve_akademik_sayilar_korunur_kisisel_veri_ayiklanir(tmp_path):
    sayfa = Sayfa()
    sayfa.satirlar(50, 800, [
        "Örnek Üniversitesi", "Hemşirelik Bölümü",
        "Ders Kodu: HEM202", "Dersin Adı: Doğum ve Kadın Sağlığı", "Kredi: 4",
        "Dersin İçeriği",
        "Doğum süreci; TS EN ISO 9001:2015 ve 5510 sayılı Kanun kapsamı.",
        f"Kaynak: 2020 yılı yayını, ISBN 9786051234567, arşiv no {AKADEMIK_SAYI}",
        "Haftalık Konular",
        "1. Hafta: Giriş",
        "2. Hafta: Doğum öncesi bakım",
        "3. Hafta (12.03.2024): Ara sınav",
        "Öğrenme Çıktıları",
        "1. Doğum eylemini açıklar",
        f"Doğum Tarihi: {DOGUM}",
        f"Öğr. No: {OGRENCI_NO}",
        f"Okul No: {OGRENCI_NO}",
        f"TC Kimlik No: {TC}",
    ])
    cikti = _ayristir(pdf_yaz(tmp_path / "paket.pdf", [sayfa]), BelgeTuru.ders_bilgi_paketi)

    assert _sizan_parcalar(cikti) == []
    ders = cikti.dersler[0]
    assert ders.ders_adi == "Doğum ve Kadın Sağlığı"
    assert ders.ders_aciklamasi == ("Doğum süreci; TS EN ISO 9001:2015 ve 5510 sayılı Kanun kapsamı. "
                                    f"Kaynak: 2020 yılı yayını, ISBN 9786051234567, arşiv no {AKADEMIK_SAYI}")
    assert ders.haftalik_konular == ["Giriş", "Doğum öncesi bakım", "(12.03.2024): Ara sınav"]
    assert ders.ogrenme_ciktilari == ["Doğum eylemini açıklar"]
    assert _ayiklama_uyarilari(cikti) == [] and cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi


def test_transkriptte_sayili_ders_adlari_korunur_kisisel_veri_ayiklanir(tmp_path):
    sayfa = Sayfa()
    sayfa.satirlar(50, 800, [
        "ÖRNEK ÜNİVERSİTESİ", "Bölüm: Endüstri Mühendisliği",
        f"Doğum Tarihi: {DOGUM}", f"TC Kimlik No: {TC}", f"Öğr. No: {OGRENCI_NO}",
        "2023-2024 Bahar", "Ders Kodu Dersin Adı Kredi AKTS Not",
        "END302 ISO 9001 Kalite Yönetimi 3 5 BB",
        "HEM202 Doğum ve Kadın Sağlığı 4 6 CC",
        "AGNO: 3,00",
    ])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]), BelgeTuru.transkript)
    assert _sizan_parcalar(cikti) == []
    assert [d.ders_adi for d in cikti.dersler] == ["ISO 9001 Kalite Yönetimi", "Doğum ve Kadın Sağlığı"]
    assert all(d.kanit is not None for d in cikti.dersler)
    assert cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi


def test_ders_paketinde_uzun_metindeki_etiketli_numara_ayiklanir_sayfa_korunur(tmp_path):
    s1, s2 = Sayfa(), Sayfa()
    s1.satirlar(50, 800, ["Örnek Üniversitesi", "Bilgisayar Mühendisliği Bölümü", "Ders Kodu: BLM101",
                          "Dersin Adı: Programlamaya Giriş", "Kredi: 4", "Öğrenme Çıktıları", "1. Algoritma yazar"])
    s2.satirlar(50, 800, [f"2. Örnek çözüm, öğrenci numarası {OGRENCI_NO} ile"])
    cikti = _ayristir(pdf_yaz(tmp_path / "p.pdf", [s1, s2]), BelgeTuru.ders_bilgi_paketi)
    assert _sizan_parcalar(cikti) == []
    # Satır düzeyinde atlanır (Katman A/B); liste ilk sayfadaki maddeyle kalır.
    assert cikti.dersler[0].ogrenme_ciktilari == ["Algoritma yazar"]


# ── Doğum tarihi: yalnızca açık etiket ────────────────────────────────────────

def test_ders_paketinde_dogum_iceren_tarihli_icerik_korunur(tmp_path):
    sayfa = Sayfa()
    sayfa.satirlar(50, 800, [
        "Örnek Üniversitesi", "Ebelik Bölümü",
        "Ders Kodu: EBE204", "Dersin Adı: Doğum ve Kadın Sağlığı", "Kredi: 5",
        "Dersin İçeriği",
        "Doğum eylemi tarihi 12.03.2024 olan vaka üzerinden doğum sürecinin incelenmesi.",
        "Haftalık Konular",
        "1. Hafta: Doğum sonrası bakım 12.03.2024",
        "2. Hafta: Tahmini doğum tarihi 19.03.2024 olan gebede izlem",
        "3. Hafta (26.03.2024): Ara sınav",
        "Öğrenme Çıktıları",
        "1. Doğum eylemini açıklar",
        f"Doğum Tarihi {DOGUM}",                          # Etiket + tarih (iki nokta olmadan)
        f"Doğum Yeri/Tarihi: İstanbul / {DOGUM}",
        "DOB: 2004-12-25",
    ])
    cikti = _ayristir(pdf_yaz(tmp_path / "paket.pdf", [sayfa]), BelgeTuru.ders_bilgi_paketi)

    assert _sizan_parcalar(cikti) == [] and "2004-12-25" not in _json(cikti)
    ders = cikti.dersler[0]
    assert ders.ders_aciklamasi == "Doğum eylemi tarihi 12.03.2024 olan vaka üzerinden doğum sürecinin incelenmesi."
    assert ders.haftalik_konular == ["Doğum sonrası bakım 12.03.2024",
                                     "Tahmini doğum tarihi 19.03.2024 olan gebede izlem", "(26.03.2024): Ara sınav"]
    assert ders.ogrenme_ciktilari == ["Doğum eylemini açıklar"]
    assert _ayiklama_uyarilari(cikti) == [] and cikti.ayrisma_durumu == AyrismaDurumu.tamamlandi


def test_transkriptte_ders_satirina_karisan_dogum_tarihi_ayiklanir(tmp_path):
    sayfa = Sayfa()
    y = sayfa.satirlar(50, 800, ["ÖRNEK ÜNİVERSİTESİ", "Bölüm: Ebelik", "2023-2024 Güz",
                                 "Ders Kodu Dersin Adı Kredi AKTS Not"])
    sayfa.metin(50, y, "EBE101 Doğum ve Kadın Sağlığı 5 7 BB")
    sayfa.metin(330, y, f"Doğum Tarihi {DOGUM}")       # İki sütunlu başlık bilgisi aynı satıra karışır
    sayfa.metin(50, y - 14, "EBE102 Ebelikte Temel Beceriler 4 6 BA")
    sayfa.metin(330, y - 14, "DOB: 2004-12-25")
    sayfa.satirlar(50, y - 28, ["EBE103 Doğum Sonrası Bakım 3 5 AA", "AGNO: 3,20"])
    cikti = _ayristir(pdf_yaz(tmp_path / "t.pdf", [sayfa]), BelgeTuru.transkript)

    assert _sizan_parcalar(cikti) == [] and "2004-12-25" not in _json(cikti)
    assert [(d.ders_kodu, d.ders_adi) for d in cikti.dersler] == [
        ("EBE101", None), ("EBE102", None), ("EBE103", "Doğum Sonrası Bakım")]
    assert {(u.ders_kodu, u.alan, u.sayfa) for u in _ayiklama_uyarilari(cikti)} == {
        ("EBE101", "kanit", 1), ("EBE101", "ders_adi", 1), ("EBE102", "kanit", 1), ("EBE102", "ders_adi", 1)}


# ── Katman B: merkezi son kontrol ─────────────────────────────────────────────

def _transkript_ciktisi(**ders_alanlari):
    ders = {"ders_kodu": "BLM101", "ders_adi": "Programlamaya Giriş", "yerel_kredi": 4, "not": "BB",
            "donem": "2022-2023 Güz", "kanit": {"sayfa": 2, "metin": "BLM101 Programlamaya Giriş 4 BB"},
            "guven_skoru": 0.95}
    ders.update(ders_alanlari)
    return TranskriptCiktisi.model_validate({"parser_surumu": "t", "ayrisma_durumu": "tamamlandi", "dersler": [ders]})


@pytest.mark.parametrize("alan, deger", [
    ("donem", f"Güz {EPOSTA}"),
    ("donem", f"Güz {TELEFON}"),
    ("not", "Tel: 0532"),  # Not alanı kısa alandır; zayıf etiket ("Tel:") metin içinde de aranır
    ("ders_adi", f"Programlama Doğum Tarihi {DOGUM}"),
    ("ders_adi", "Programlama Öğrenci: Zeynep"),
    ("ders_adi", f"Programlama Öğr. No {OGRENCI_NO}"),
    ("ders_adi", "Programlama 10000000146"),  # Doğrulama algoritmasından geçen sentetik TC
])
def test_son_kontrol_alani_tamamen_null_yapar_ve_degeri_yazmaz(alan, deger):
    model = _transkript_ciktisi(**{alan: deger})
    model.dersler[0]._kaynak_sayfa = 2
    cikti = _kisisel_veri_son_kontrolu(model, transkript.basarisiz_cikti)
    veri = cikti.sozlesme_json()
    assert veri["dersler"][0][alan] is None
    assert deger not in _json(cikti) and "Zeynep" not in _json(cikti)
    uyari = _ayiklama_uyarilari(cikti)[0]
    assert (uyari.alan, uyari.ders_kodu, uyari.sayfa) == (alan, "BLM101", 2)
    assert cikti.ayrisma_durumu == AyrismaDurumu.kismi


def test_son_kontrol_sayfa_bilinmiyorsa_tahmin_etmez():
    cikti = _kisisel_veri_son_kontrolu(_transkript_ciktisi(donem=f"Güz {EPOSTA}"), transkript.basarisiz_cikti)
    assert _ayiklama_uyarilari(cikti)[0].sayfa is None


def test_son_kontrol_kaniti_null_yapar():
    cikti = _kisisel_veri_son_kontrolu(
        _transkript_ciktisi(kanit={"sayfa": 1, "metin": f"BLM101 Programlamaya Giriş 4 BB {EPOSTA}"}),
        transkript.basarisiz_cikti)
    assert cikti.dersler[0].kanit is None and cikti.dersler[0].ders_adi == "Programlamaya Giriş"


def test_son_kontrol_kodu_ve_adi_supheli_dersi_cikarir():
    cikti = _kisisel_veri_son_kontrolu(_transkript_ciktisi(ders_kodu=None, ders_adi=f"Tel: {TELEFON}"),
                                       transkript.basarisiz_cikti)
    assert cikti.ayrisma_durumu == AyrismaDurumu.basarisiz and cikti.hata_kodu == HataKodu.ders_bulunamadi


def test_son_kontrol_uyari_mesajini_temizler():
    cikti = TranskriptCiktisi.model_validate({
        "parser_surumu": "t", "ayrisma_durumu": "kismi",
        "uyarilar": [{"kod": "not_bulunamadi", "mesaj": f"Satır: T.C. Kimlik No: {TC}"}],
        "dersler": [_transkript_ciktisi().sozlesme_json()["dersler"][0]],
    })
    temiz = _kisisel_veri_son_kontrolu(cikti, transkript.basarisiz_cikti)
    assert TC not in _json(temiz) and temiz.uyarilar[0].kod == UyariKodu.not_bulunamadi


def test_son_kontrol_ders_paketi_liste_alanini_tamamen_null_yapar():
    cikti = DersPaketiCiktisi.model_validate({
        "parser_surumu": "p", "ayrisma_durumu": "tamamlandi",
        "dersler": [{"ders_kodu": "BLM101", "ders_adi": "Programlama", "guven_skoru": 0.9,
                     "haftalik_konular": ["Giriş", f"İletişim {EPOSTA}"], "ogrenme_ciktilari": ["Algoritma yazar"],
                     "alan_kanitlari": {"haftalik_konular": [{"sayfa": 1, "metin": f"1. Giriş 2. İletişim {EPOSTA}"}],
                                        "ogrenme_ciktilari": [{"sayfa": 1, "metin": "1. Algoritma yazar"}]}}],
    })
    temiz = _kisisel_veri_son_kontrolu(cikti, None)
    ders = temiz.dersler[0]
    assert ders.haftalik_konular is None and ders.alan_kanitlari.haftalik_konular is None
    assert ders.ogrenme_ciktilari == ["Algoritma yazar"]
    assert {u.alan: u.sayfa for u in _ayiklama_uyarilari(temiz)} == {
        "haftalik_konular": 1, "alan_kanitlari.haftalik_konular": 1}


def test_son_kontrol_ders_paketinde_sayfa_supheli_kanittan_alinir():
    cikti = DersPaketiCiktisi.model_validate({
        "parser_surumu": "p", "ayrisma_durumu": "tamamlandi",
        "dersler": [{"ders_kodu": "BLM101", "guven_skoru": 0.9, "haftalik_konular": ["Giriş", f"İletişim {EPOSTA}"],
                     "alan_kanitlari": {"haftalik_konular": [{"sayfa": 3, "metin": "1. Giriş"},
                                                             {"sayfa": 4, "metin": f"2. İletişim {EPOSTA}"}]}}],
    })
    uyarilar = _ayiklama_uyarilari(_kisisel_veri_son_kontrolu(cikti, None))
    assert {u.alan: u.sayfa for u in uyarilar} == {"haftalik_konular": 4, "alan_kanitlari.haftalik_konular": 4}


# ── Desen kuralları ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("metin", [
    f"Doğum Tarihi: {DOGUM}", f"Öğr. No: {OGRENCI_NO}", "ÖĞRENCİ NO : 15", "Öğrenci Numarası: 15", "Okul No: 15",
    "T.C.: 15", "T.C. Kimlik No: 15", "Kimlik No: 15", "E-posta: x", "Email: x", "e-mail: x", "Tel: 1",
    "Telefon: 1", "Name: X", "First Name: X", "Last Name: X", "Full Name: X", "Student ID: 1", "Student Number: 1",
    "Adı: X", "Soyadı: X", "Ad Soyad: X", "ADI SOYADI: X", "Öğrenci: X", "Öğrenci No | 15",
    EPOSTA, TELEFON, "+90 532 123 45 67", "0532 123 45 67", "(0532) 123 45 67", "532 123 45 67", "0 344 300 00 00",
    # TC: doğrulama algoritmasından geçen sentetik numara, bitişik ve gruplu
    "10000000146", "100 000 001 46", "1000 0000 146", "Kişi 10000000146 kaydı",
    # Etiketli numara: iki nokta olmadan da
    f"Öğr. No {OGRENCI_NO}", f"Okul No {OGRENCI_NO}", f"Student No. {OGRENCI_NO}", f"TC Kimlik No {TC}",
    f"T.C. {TC}", f"Programlamaya Giriş Öğr. No: {OGRENCI_NO}", f"TC Kimlik No: {TC}",
    # Açık doğum tarihi etiketi (iki noktalı veya etiketin hemen ardından tarih)
    f"Doğum Tarihi: {DOGUM}", f"Doğum Tarihi {DOGUM}", f"Doğum Yeri/Tarihi: İstanbul / {DOGUM}",
    f"Doğum Yeri ve Tarihi: İstanbul, {DOGUM}", "Date of Birth: 2004-12-25", "Date of birth 2004-12-25",
    "DOB: 2004-12-25", "Birth Date 25/12/2004", f"BLM101 Programlamaya Giriş Doğum Tarihi {DOGUM}",
])
def test_kisisel_veri_algilanir(metin):
    assert ortak.kisisel_veri_iceriyor(metin)


@pytest.mark.parametrize("metin", [
    "Doğum ve Kadın Sağlığı", "Doğum öncesi bakım", "Dersin Adı: Programlamaya Giriş", "Kurum Adı: Örnek Üniversitesi",
    "Bölüm Adı: Bilgisayar Mühendisliği", "Matematik 1", "Fizik 2 Laboratuvarı 1 2 AA", "2022-2023 Güz", "AGNO: 3,12",
    "BLM101 Programlamaya Giriş 4 6 BB", "Kredi: 4 AKTS: 6", "T+U+K: 2+2+3", "Hafta 1 2 3 4 5 6 7 8 9 10 11",
    "Sayfa 1/2", "Telekomünikasyon", "Bu dersi tamamlayan öğrenci: algoritma yazar", "Ders saati 13.30-15.20",
    "Kaynak: Örnek Kitap, 3. baskı, 2020", "Toplam Kredi: 240",
    # Etiketsiz tarihler (sınav, yayın, mevzuat tarihi) ve "doğum" geçen ders içeriği
    "3. Hafta (12.03.2024): Ara sınav", "Kaynak: 2020 yılı yayını", "Final sınavı 2024-06-15",
    "Doğum eylemi (12.03.2024)", "Resmî Gazete, 30.12.2019, Sayı: 30994",
    "Doğum eylemi tarihi 12.03.2024", "Doğum sonrası bakım 12.03.2024", "Doğum tarihinin hesaplanması 12.03.2024",
    "Doğum ve tarih öncesi toplumlar 12.03.2024", "Tahmini doğum tarihi hesaplama yöntemleri",
    "Tahmini doğum tarihi 12.03.2024 olan gebede izlem",
    # Belirsiz kısaltma: tahmin yürütülmez
    "D. Tarihi 25/12/2004",
    # Etiketsiz akademik uzun sayılar
    "ISBN 9786051234567", "ISBN 978-605-123-456-7", "Proje No: 2020123456", "Arşiv kayıt numarası 2020123456",
    "TS EN ISO 9001:2015", "5510 sayılı Kanun", "DOI 10.1000/182", OGRENCI_NO, "123456789",
    TC,  # Etiketsiz ve doğrulama algoritmasından geçmeyen 11 haneli sayı
])
def test_kisisel_olmayan_metin_filtrelenmez(metin):
    assert not ortak.kisisel_veri_iceriyor(metin)


def test_zayif_etiket_metin_icinde_yalnizca_siki_kontrolde_aranir():
    metin = "Programlama Öğrenci: Zeynep"
    assert ortak.kisisel_veri_iceriyor(metin, siki=True)
    assert not ortak.kisisel_veri_iceriyor(metin, siki=False)


def test_ders_paketinde_adi_etiketi_kisisel_sayilmaz():
    assert ortak.kisisel_veri_iceriyor("Adı: Programlamaya Giriş")
    assert not ortak.kisisel_veri_iceriyor("Adı: Programlamaya Giriş", ad_etiketi=False)
    assert ortak.kisisel_veri_iceriyor(f"Adı: {AD} Soyadı: {SOYAD}", ad_etiketi=False)


@pytest.mark.parametrize("rakamlar, gecerli", [("10000000146", True), (TC, False), ("01234567890", False),
                                               ("1000000014", False)])
def test_tc_kimlik_dogrulama_algoritmasi(rakamlar, gecerli):
    assert ortak.tc_kimlik_gecerli(rakamlar) is gecerli


@pytest.mark.parametrize("metin, beklenen", [
    (f"ÖRNEK ÜNİVERSİTESİ Öğrenci: {AD} {SOYAD}", "ÖRNEK ÜNİVERSİTESİ"),
    (f"Örnek Üniversitesi | Öğr. No: {OGRENCI_NO}", "Örnek Üniversitesi"),
    ("ÖRNEK ÜNİVERSİTESİ", "ÖRNEK ÜNİVERSİTESİ"),
    ("Kurum Adı: Örnek Üniversitesi", "Kurum Adı: Örnek Üniversitesi"),
])
def test_kisisel_etiketten_onceki_kisim(metin, beklenen):
    assert ortak.kisisel_etiketten_once(metin) == beklenen
