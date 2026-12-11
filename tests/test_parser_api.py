"""
Parser API (`/api/v1/.../parser-runs`) testleri.

Belgeler öğrenci API'si üzerinden yüklenir (gerçek belge sürümleri oluşur); PDF'ler `pdf_uretici` ile sentetik
verilerden üretilir. Parser gerçekten çalışır. Veritabanı izole in-memory SQLite'tır.
"""

import pytest

from app.agents.parser.sozlesme import HataKodu
from app.core import parser_uygunluk
from app.models import (
    AnalizDurumEnum, Document, DocumentVersion, DosyaTurEnum, ParserAnaliz, ParserDuzeltme, ParserHamCikti,
    ParserOnay, Petition,
)
from app.routers import parser as parser_router
from pdf_uretici import Sayfa, pdf_baytlari

API = "/api/v1"

TRANSKRIPT = ["T.C.", "ÖRNEK ÜNİVERSİTESİ", "Mühendislik Fakültesi", "Bölüm: Bilgisayar Mühendisliği",
              "2022-2023 Güz Dönemi", "Ders Kodu Dersin Adı Kredi AKTS Not",
              "BLM101 Programlamaya Giriş 4 6 BB", "MAT 101 Matematik I 4 6 CC", "YNO: 2,50 AGNO: 2,50"]
TRANSKRIPT_2 = TRANSKRIPT[:-1] + ["FIZ101 Fizik I 3 5 AA", "YNO: 2,80 AGNO: 2,80"]
PAKET = ["Örnek Üniversitesi", "Bilgisayar Mühendisliği Bölümü", "Ders Kodu: BLM101",
         "Dersin Adı: Programlamaya Giriş", "Kredi: 4   AKTS: 6", "Dersin İçeriği",
         "Programlama temelleri, algoritmalar ve", "temel veri yapıları.", "Haftalık Konular",
         "1. Hafta: Algoritma temelleri", "2. Hafta: Değişkenler", "Öğrenme Çıktıları",
         "1. Temel algoritmalar geliştirebilme"]
KATALOG = ["T.C.", "ÖRNEK ÜNİVERSİTESİ", "1. YARIYIL", "BLM101 - PROGRAMLAMAYA GİRİŞ (3–2–4–3)",
           "Algoritma kavramı.", "BLM103 - MATEMATİK I (4–0–4–8)", "Limit ve türev."]


def _pdf(satirlar):
    sayfa = Sayfa()
    sayfa.satirlar(50, 800, satirlar)
    return pdf_baytlari([sayfa])


def _yukle(client, yetki, pid, tur, satirlar, ogrenci="ogrenci"):
    res = client.post(f"/petitions/{pid}/documents", data={"tur": tur},
                      files={"dosya": (f"{tur}.pdf", _pdf(satirlar), "application/pdf")}, headers=yetki(ogrenci))
    assert res.status_code in (200, 201), res.text
    return res.json()


@pytest.fixture()
def hazir(client, yetki, dilekce_olustur):
    """Dilekçe + transkript + KSÜ hedef paketi (öğrenci API'siyle). `kaynak=True` ise kaynak paket de yüklenir."""

    def _hazir(kaynak=False, transkript=TRANSKRIPT, hedef=True, ogrenci="ogrenci"):
        pid = dilekce_olustur(ogrenci)["id"]
        if transkript is not None:
            _yukle(client, yetki, pid, "transkript", transkript, ogrenci)
        if hedef:
            _yukle(client, yetki, pid, "hedef_ders_icerikleri", PAKET, ogrenci)
        if kaynak:
            _yukle(client, yetki, pid, "ders_icerikleri", PAKET, ogrenci)
        return pid

    return _hazir


def _calistir(client, yetki, pid, rol="hoca", **govde):
    return client.post(f"{API}/petitions/{pid}/parser-runs", json=govde or None, headers=yetki(rol))


@pytest.fixture()
def calismis(client, yetki, hazir):
    """Parser'ı çalıştırılmış dilekçe. Dönüş: (petition_id, {belge_turu: analiz_id})."""

    def _calismis(**kw):
        pid = hazir(**kw)
        res = _calistir(client, yetki, pid)
        assert res.status_code == 201, res.text
        return pid, {i["belge_turu"]: i["analiz"]["analiz_id"] for i in res.json()["islemler"]}

    return _calismis


def _duzelt(client, yetki, aid, duzeltmeler, beklenen=0, rol="hoca"):
    return client.post(f"{API}/parser-runs/{aid}/corrections",
                       json={"beklenen_duzeltme_surumu": beklenen, "duzeltmeler": duzeltmeler}, headers=yetki(rol))


def _onayla(client, yetki, aid, beklenen=0, rol="hoca"):
    return client.post(f"{API}/parser-runs/{aid}/approvals", json={"beklenen_duzeltme_surumu": beklenen},
                       headers=yetki(rol))


def _kod(res):
    return res.headers.get("X-Hata-Kodu")


KREDI = {"tur": "alan_duzeltme", "ders_kaynagi": "ham", "ders_sirasi": 0, "alan": "yerel_kredi", "yeni_deger": 5}


# ── A. Çalıştırma ───────────────────────────────────────────────────────────────

def test_hoca_parseri_calistirir_zorunlu_belgeler_analiz_edilir(client, yetki, hazir, db_session):
    pid = hazir()
    res = _calistir(client, yetki, pid)
    assert res.status_code == 201, res.text
    govde = res.json()
    assert govde["petition_id"] == pid and govde["calistirilan_sayisi"] == 2
    islemler = {i["belge_turu"]: i for i in govde["islemler"]}
    assert set(islemler) == {"transkript", "hedef_ders_icerikleri"}  # kaynak paket yok: engel değil
    t, h = islemler["transkript"]["analiz"], islemler["hedef_ders_icerikleri"]["analiz"]
    assert islemler["transkript"]["islem"] == "calistirildi"
    assert (t["parser_belge_turu"], h["parser_belge_turu"]) == ("transkript", "ders_bilgi_paketi")
    assert t["durum"] in ("tamamlandi", "kismi") and t["parser_surumu"].startswith("transkript-")
    assert h["parser_surumu"] == "ders-paketi-0.2.0" and h["sozlesme_surumu"] == "1.1"
    assert t["belge_surumu_guncel"] and t["analiz_guncel"] and not t["onay_var"] and not t["onay_gecerli"]
    assert t["baslatan"]["ad_soyad"] == "Dr. Mehmet Kaya" and t["hata_kodu"] is None
    assert db_session.query(ParserHamCikti).count() == 2


def test_kaynak_ders_paketi_varsa_o_da_analiz_edilir(client, yetki, hazir):
    res = _calistir(client, yetki, hazir(kaynak=True))
    assert res.status_code == 201
    turler = {i["belge_turu"]: i["analiz"]["parser_belge_turu"] for i in res.json()["islemler"]}
    assert turler == {"transkript": "transkript", "hedef_ders_icerikleri": "ders_bilgi_paketi",
                      "ders_icerikleri": "ders_bilgi_paketi"}


def test_ikinci_cagri_mukerrer_analiz_olusturmaz(client, yetki, calismis, db_session):
    pid, idler = calismis()
    res = _calistir(client, yetki, pid)
    assert res.status_code == 200
    assert res.json()["calistirilan_sayisi"] == 0
    assert {i["islem"] for i in res.json()["islemler"]} == {"mevcut"}
    assert {i["analiz"]["analiz_id"] for i in res.json()["islemler"]} == set(idler.values())
    assert db_session.query(ParserAnaliz).count() == 2


def test_yeniden_calistir_yalnizca_istenen_turu_yeniden_analiz_eder(client, yetki, calismis, db_session):
    pid, idler = calismis()
    res = _calistir(client, yetki, pid, yeniden_calistir=["transkript"])
    assert res.status_code == 201
    islemler = {i["belge_turu"]: i for i in res.json()["islemler"]}
    assert islemler["transkript"]["islem"] == "calistirildi"
    assert islemler["hedef_ders_icerikleri"]["islem"] == "mevcut"
    yeni = islemler["transkript"]["analiz"]["analiz_id"]
    assert yeni != idler["transkript"]
    # Önceki analiz ve ham çıktısı silinmez; artık güncel değildir.
    assert db_session.query(ParserAnaliz).count() == 3 and db_session.query(ParserHamCikti).count() == 3
    eski = client.get(f"{API}/parser-runs/{idler['transkript']}", headers=yetki("hoca")).json()
    assert eski["belge_surumu_guncel"] and not eski["analiz_guncel"]


@pytest.mark.parametrize("tur", ["pasaport", ""])
def test_gecersiz_yeniden_calistir_turu_422(client, yetki, hazir, tur):
    res = _calistir(client, yetki, hazir(), yeniden_calistir=[tur])
    assert res.status_code == 422 and _kod(res) == "belge_turu_gecersiz"


@pytest.mark.parametrize("transkript, hedef, eksik", [
    (TRANSKRIPT, False, ["hedef_ders_icerikleri"]),
    (None, True, ["transkript"]),
    (None, False, ["transkript", "hedef_ders_icerikleri"]),
])
def test_zorunlu_belge_eksikse_parser_baslatilmaz(client, yetki, hazir, db_session, transkript, hedef, eksik):
    res = _calistir(client, yetki, hazir(transkript=transkript, hedef=hedef))
    assert res.status_code == 422 and _kod(res) == "zorunlu_belge_eksik"
    for tur in eksik:
        assert tur in res.json()["detail"]
    assert db_session.query(ParserAnaliz).count() == 0


def test_kaynak_paket_tek_basina_zorunlu_belgelerin_yerine_gecmez(client, yetki, hazir, db_session):
    res = _calistir(client, yetki, hazir(hedef=False, kaynak=True))
    assert res.status_code == 422 and "hedef_ders_icerikleri" in res.json()["detail"]
    assert db_session.query(ParserAnaliz).count() == 0


@pytest.mark.parametrize("rol, kod", [("ogrenci", 403), ("ogrenci_isleri", 403)])
def test_hoca_disindaki_roller_parser_calistiramaz(client, yetki, hazir, db_session, rol, kod):
    res = _calistir(client, yetki, hazir(), rol=rol)
    assert res.status_code == kod
    assert db_session.query(ParserAnaliz).count() == 0


def test_token_olmadan_401(client, hazir):
    assert client.post(f"{API}/petitions/{hazir()}/parser-runs").status_code == 401


def test_olmayan_dilekce_404(client, yetki):
    res = _calistir(client, yetki, 9999)
    assert res.status_code == 404 and _kod(res) == "dilekce_bulunamadi"


def test_arsivlenmis_dilekcede_parser_calistirilamaz(client, yetki, hazir, db_session):
    pid = hazir()
    db_session.get(Petition, pid).arsivlendi = True
    db_session.commit()
    res = _calistir(client, yetki, pid)
    assert res.status_code == 409 and _kod(res) == "dilekce_arsivlendi"
    assert db_session.query(ParserAnaliz).count() == 0


def test_ayni_turden_birden_fazla_belge_409(client, yetki, hazir, db_session):
    pid = hazir()
    db_session.add(Document(petition_id=pid, tur=DosyaTurEnum.transkript, dosya_adi="x.pdf", dosya_yolu="p/x.pdf"))
    db_session.commit()
    res = _calistir(client, yetki, pid)
    assert res.status_code == 409 and _kod(res) == "belge_birden_fazla"
    assert db_session.query(ParserAnaliz).count() == 0


def test_parser_okuyamadigi_belgede_ham_cikti_ve_hata_kodu_saklanir(client, yetki, hazir, db_session):
    res = _calistir(client, yetki, hazir(transkript=KATALOG))
    assert res.status_code == 201
    t = {i["belge_turu"]: i["analiz"] for i in res.json()["islemler"]}["transkript"]
    assert t["durum"] == "basarisiz" and t["ayrisma_durumu"] == "basarisiz"
    assert t["hata_kodu"] == "belge_turu_uyumsuz" and "ders kataloğu" in t["hata_aciklamasi"]
    analiz = db_session.get(ParserAnaliz, t["analiz_id"])
    assert analiz.hata_kodu == "belge_turu_uyumsuz" and analiz.ham_cikti.cikti["hata_kodu"] == "belge_turu_uyumsuz"
    sonuc = client.get(f"{API}/parser-runs/{t['analiz_id']}/results", headers=yetki("hoca")).json()
    assert sonuc["cikti"]["dersler"] == [] and sonuc["hata_kodu"] == "belge_turu_uyumsuz"


def test_dosya_diskte_yoksa_analiz_basarisiz_olur_ham_cikti_olmaz(client, yetki, hazir, db_session, yukleme_dizini):
    pid = hazir()
    belge = db_session.query(Document).filter_by(petition_id=pid, tur=DosyaTurEnum.transkript).one()
    (yukleme_dizini / belge.dosya_yolu).unlink()
    res = _calistir(client, yetki, pid)
    assert res.status_code == 201
    t = {i["belge_turu"]: i["analiz"] for i in res.json()["islemler"]}["transkript"]
    assert (t["durum"], t["hata_kodu"], t["ayrisma_durumu"]) == ("basarisiz", "dosya_bulunamadi", None)
    res = client.get(f"{API}/parser-runs/{t['analiz_id']}/results", headers=yetki("hoca"))
    assert res.status_code == 404 and _kod(res) == "ham_cikti_yok"


def test_parser_beklenmeyen_hata_firlatirsa_analiz_basarisiz_kaydedilir(client, yetki, hazir, monkeypatch):
    def _patla(girdi):
        raise RuntimeError("test")

    monkeypatch.setattr(parser_router, "ayristir", _patla)
    res = _calistir(client, yetki, hazir())
    assert res.status_code == 201
    assert {(i["analiz"]["durum"], i["analiz"]["hata_kodu"]) for i in res.json()["islemler"]} == {
        ("basarisiz", "beklenmeyen_hata")}


def test_yeni_belge_surumu_eski_analizi_guncel_disi_birakir_ve_yalnizca_o_belge_yeniden_islenir(
        client, yetki, calismis, db_session):
    pid, idler = calismis()
    _yukle(client, yetki, pid, "transkript", TRANSKRIPT_2)
    eski = client.get(f"{API}/parser-runs/{idler['transkript']}", headers=yetki("hoca")).json()
    assert not eski["belge_surumu_guncel"] and not eski["analiz_guncel"]
    res = _calistir(client, yetki, pid)
    assert res.status_code == 201 and res.json()["calistirilan_sayisi"] == 1
    islemler = {i["belge_turu"]: i for i in res.json()["islemler"]}
    assert islemler["transkript"]["islem"] == "calistirildi"
    assert islemler["transkript"]["analiz"]["belge_surum_no"] == 2
    assert islemler["hedef_ders_icerikleri"]["islem"] == "mevcut"


# ── B. Listeleme ────────────────────────────────────────────────────────────────

def test_liste_yalnizca_bu_dilekcenin_analizlerini_dondurur(client, yetki, calismis):
    pid1, idler1 = calismis()
    pid2, idler2 = calismis(ogrenci="ogrenci2")
    for pid, idler in ((pid1, idler1), (pid2, idler2)):
        res = client.get(f"{API}/petitions/{pid}/parser-runs", headers=yetki("hoca"))
        assert res.status_code == 200
        assert {r["analiz_id"] for r in res.json()} == set(idler.values())
        assert {r["petition_id"] for r in res.json()} == {pid}


def test_liste_gecmis_analizleri_de_icerir(client, yetki, calismis):
    pid, idler = calismis()
    _calistir(client, yetki, pid, yeniden_calistir=["transkript"])
    satirlar = client.get(f"{API}/petitions/{pid}/parser-runs", headers=yetki("hoca")).json()
    transkript = [r for r in satirlar if r["belge_turu"] == "transkript"]
    assert len(transkript) == 2 and [r["analiz_guncel"] for r in transkript] == [False, True]
    beklenen_alanlar = {"analiz_id", "belge_id", "belge_surum_no", "durum", "parser_surumu", "olusturma_tarihi",
                        "bitis_tarihi", "hata_kodu", "onay_var", "onay_gecerli"}
    assert beklenen_alanlar <= set(satirlar[0])


def test_ogrenci_isleri_listeyi_gorur_ogrenci_goremez(client, yetki, calismis):
    pid, _ = calismis()
    assert client.get(f"{API}/petitions/{pid}/parser-runs", headers=yetki("ogrenci_isleri")).status_code == 200
    assert client.get(f"{API}/petitions/{pid}/parser-runs", headers=yetki("ogrenci")).status_code == 403
    assert client.get(f"{API}/petitions/{pid}/parser-runs").status_code == 401
    assert client.get(f"{API}/petitions/9999/parser-runs", headers=yetki("hoca")).status_code == 404


def test_analizi_olmayan_dilekcede_bos_liste(client, yetki, hazir):
    assert client.get(f"{API}/petitions/{hazir()}/parser-runs", headers=yetki("hoca")).json() == []


# ── C. Detay ────────────────────────────────────────────────────────────────────

def test_detay_belge_surumunu_durumu_ve_onay_bilgisini_verir(client, yetki, calismis, db_session):
    pid, idler = calismis()
    res = client.get(f"{API}/parser-runs/{idler['hedef_ders_icerikleri']}", headers=yetki("ogrenci_isleri"))
    assert res.status_code == 200
    d = res.json()
    analiz = db_session.get(ParserAnaliz, idler["hedef_ders_icerikleri"])
    assert (d["petition_id"], d["belge_id"], d["belge_surumu_id"]) == (
        pid, analiz.belge_surumu.document_id, analiz.document_version_id)
    assert d["belge_turu"] == "hedef_ders_icerikleri" and d["belge_surum_no"] == 1
    assert d["baslangic_tarihi"] and d["bitis_tarihi"] and d["onay_gecerli"] is False
    assert "dosya_yolu" not in res.text and "petitions/" not in res.text


def test_detay_yetki_ve_404(client, yetki, calismis):
    _, idler = calismis()
    aid = idler["transkript"]
    assert client.get(f"{API}/parser-runs/{aid}", headers=yetki("ogrenci")).status_code == 403
    assert client.get(f"{API}/parser-runs/{aid}").status_code == 401
    res = client.get(f"{API}/parser-runs/9999", headers=yetki("hoca"))
    assert res.status_code == 404 and _kod(res) == "analiz_bulunamadi"


# ── D. Ham sonuçlar ─────────────────────────────────────────────────────────────

def test_ham_sonuc_veritabanindaki_ciktiyla_aynidir(client, yetki, calismis, db_session):
    _, idler = calismis()
    for tur, alanlar in (("transkript", ["ders_kodu", "ders_adi", "yerel_kredi", "not", "donem"]),
                         ("hedef_ders_icerikleri", ["ders_kodu", "ders_adi", "yerel_kredi", "ders_aciklamasi",
                                                    "haftalik_konular", "ogrenme_ciktilari"])):
        res = client.get(f"{API}/parser-runs/{idler[tur]}/results", headers=yetki("hoca"))
        assert res.status_code == 200
        govde = res.json()
        ham = db_session.get(ParserAnaliz, idler[tur]).ham_cikti
        assert govde["cikti"] == ham.cikti and govde["cikti_sha256"] == ham.cikti_sha256
        assert govde["ders_alanlari"] == alanlar


def test_ham_sonuc_transkriptte_paket_alanlarini_gostermez(client, yetki, calismis):
    _, idler = calismis()
    ders = client.get(f"{API}/parser-runs/{idler['transkript']}/results", headers=yetki("hoca")).json()["cikti"]["dersler"][0]
    assert "not" in ders and "ders_aciklamasi" not in ders and "guven_skoru" in ders and "kanit" in ders
    paket = client.get(f"{API}/parser-runs/{idler['hedef_ders_icerikleri']}/results",
                       headers=yetki("hoca")).json()["cikti"]["dersler"][0]
    assert "not" not in paket and paket["haftalik_konular"] and "alan_kanitlari" in paket


def test_ham_sonuc_duzeltmeden_sonra_degismez(client, yetki, calismis):
    _, idler = calismis()
    aid = idler["transkript"]
    once = client.get(f"{API}/parser-runs/{aid}/results", headers=yetki("hoca")).json()
    assert _duzelt(client, yetki, aid, [KREDI]).status_code == 201
    sonra = client.get(f"{API}/parser-runs/{aid}/results", headers=yetki("hoca")).json()
    assert sonra == once and sonra["cikti"]["dersler"][0]["yerel_kredi"] == 4


def test_ham_sonuc_ogrenciye_kapali(client, yetki, calismis):
    _, idler = calismis()
    assert client.get(f"{API}/parser-runs/{idler['transkript']}/results", headers=yetki("ogrenci")).status_code == 403
    assert client.get(f"{API}/parser-runs/9999/results", headers=yetki("hoca")).status_code == 404


# ── E. Düzeltme ekleme ──────────────────────────────────────────────────────────

def test_duzeltme_eklenir_eski_deger_sunucuda_hesaplanir(client, yetki, calismis, db_session):
    _, idler = calismis()
    aid = idler["transkript"]
    res = _duzelt(client, yetki, aid, [KREDI, {**KREDI, "alan": "not", "yeni_deger": "AA", "gerekce": "PDF'e bakıldı"}])
    assert res.status_code == 201, res.text
    govde = res.json()
    assert (govde["onceki_duzeltme_surumu"], govde["duzeltme_surumu"]) == (0, 1)
    assert [(d["alan"], d["eski_deger"], d["yeni_deger"]) for d in govde["duzeltmeler"]] == [
        ("yerel_kredi", 4, 5), ("not", "BB", "AA")]
    assert govde["duzeltmeler"][0]["duzelten"]["ad_soyad"] == "Dr. Mehmet Kaya"
    assert govde["duzeltmeler"][1]["gerekce"] == "PDF'e bakıldı"
    # Aynı alana ikinci düzeltmede eski değer, önceki düzeltmenin yeni değeridir.
    res = _duzelt(client, yetki, aid, [{**KREDI, "yeni_deger": 6}], beklenen=1)
    assert res.json()["duzeltmeler"][0]["eski_deger"] == 5
    assert db_session.query(ParserDuzeltme).count() == 3


def test_ders_ekleme_ve_ayni_kaydetmede_eklenen_derse_duzeltme(client, yetki, calismis):
    _, idler = calismis()
    aid = idler["transkript"]
    res = _duzelt(client, yetki, aid, [
        {"tur": "ders_ekleme", "ders_kaynagi": "eklenen", "yeni_deger": {"ders_kodu": "TUR101", "yerel_kredi": 2}},
        {"tur": "alan_duzeltme", "ders_kaynagi": "eklenen", "ders_sirasi": 0, "alan": "not", "yeni_deger": "AA"},
        {"tur": "ders_degil", "ders_kaynagi": "ham", "ders_sirasi": 1},
    ])
    assert res.status_code == 201, res.text
    assert [d["eski_deger"] for d in res.json()["duzeltmeler"]] == [None, None, None]
    gorunum = client.get(f"{API}/parser-runs/{aid}/corrections", headers=yetki("hoca")).json()["guncel_gorunum"]
    eklenen = [d for d in gorunum["dersler"] if d["ders_kaynagi"] == "eklenen"]
    assert eklenen[0]["degerler"]["ders_kodu"] == "TUR101" and eklenen[0]["degerler"]["not"] == "AA"
    assert [d["ders_degil"] for d in gorunum["dersler"] if d["ders_kaynagi"] == "ham"] == [False, True]


def test_uyari_kapatma_ve_yeniden_acma(client, yetki, hazir):
    # Kredisiz ders -> yerel_kredi_bulunamadi uyarısı
    satirlar = TRANSKRIPT[:6] + ["BLM101 Programlamaya Giriş 4 6 BB", "TAR101 Tarih AA", "YNO: 2,50 AGNO: 2,50"]
    pid = hazir(transkript=satirlar)
    res = _calistir(client, yetki, pid)
    aid = {i["belge_turu"]: i["analiz"]["analiz_id"] for i in res.json()["islemler"]}["transkript"]
    uyarilar = client.get(f"{API}/parser-runs/{aid}/results", headers=yetki("hoca")).json()["cikti"]["uyarilar"]
    assert uyarilar, "Test belgesi en az bir uyarı üretmeli"
    assert _duzelt(client, yetki, aid, [{"tur": "uyari_kapatma", "uyari_sirasi": 0}]).status_code == 201
    res = _duzelt(client, yetki, aid, [{"tur": "uyari_kapatma", "uyari_sirasi": 0}], beklenen=1)
    assert res.status_code == 422 and _kod(res) == "uyari_zaten_kapali"
    assert _duzelt(client, yetki, aid, [{"tur": "uyari_acma", "uyari_sirasi": 0}], beklenen=1).status_code == 201
    gorunum = client.get(f"{API}/parser-runs/{aid}/corrections", headers=yetki("hoca")).json()["guncel_gorunum"]
    assert gorunum["uyarilar"][0]["acik"] is True


def test_surum_uyusmazliginda_409_ve_kayit_yazilmaz(client, yetki, calismis, db_session):
    _, idler = calismis()
    aid = idler["transkript"]
    assert _duzelt(client, yetki, aid, [KREDI]).status_code == 201
    res = _duzelt(client, yetki, aid, [{**KREDI, "yeni_deger": 7}], beklenen=0)
    assert res.status_code == 409 and _kod(res) == "surum_cakismasi"
    assert db_session.query(ParserDuzeltme).count() == 1


@pytest.mark.parametrize("duzeltme, kod", [
    ({**KREDI, "ders_sirasi": 9}, "ders_bulunamadi"),
    ({**KREDI, "ders_kaynagi": "eklenen"}, "ders_bulunamadi"),
    ({**KREDI, "alan": "ders_aciklamasi", "yeni_deger": "metin"}, "alan_gecersiz"),
    ({**KREDI, "alan": "akts", "yeni_deger": 5}, "alan_gecersiz"),
    ({**KREDI, "yeni_deger": 31}, "gecersiz_duzeltme"),
    ({**KREDI, "yeni_deger": 3.5}, "gecersiz_duzeltme"),
    ({**KREDI, "alan": "not", "yeni_deger": "X" * 11}, "gecersiz_duzeltme"),
    ({"tur": "uyari_kapatma", "uyari_sirasi": 50}, "uyari_bulunamadi"),
    ({"tur": "ders_ekleme", "ders_kaynagi": "eklenen", "yeni_deger": {"yerel_kredi": 3}}, "gecersiz_duzeltme"),
    ({"tur": "ders_ekleme", "ders_kaynagi": "eklenen", "yeni_deger": {"ders_adi": "X", "yerel_kredi": 99}},
     "gecersiz_duzeltme"),
    ({"tur": "ders_ekleme", "ders_kaynagi": "eklenen", "yeni_deger": {"ders_adi": "X", "akts": 5}}, "alan_gecersiz"),
    ({"tur": "ders_ekleme", "ders_kaynagi": "eklenen", "yeni_deger": "TUR101"}, "ders_ekleme_gecersiz"),
])
def test_gecersiz_duzeltme_422_ve_kayit_yazilmaz(client, yetki, calismis, db_session, duzeltme, kod):
    _, idler = calismis()
    res = _duzelt(client, yetki, idler["transkript"], [duzeltme])
    assert res.status_code == 422 and _kod(res) == kod, res.text
    assert db_session.query(ParserDuzeltme).count() == 0
    assert db_session.get(ParserAnaliz, idler["transkript"]).duzeltme_surumu == 0


def test_ders_paketinde_bos_liste_reddedilir(client, yetki, calismis):
    _, idler = calismis()
    res = _duzelt(client, yetki, idler["hedef_ders_icerikleri"],
                  [{**KREDI, "alan": "haftalik_konular", "yeni_deger": []}])
    assert res.status_code == 422 and _kod(res) == "gecersiz_duzeltme"
    res = _duzelt(client, yetki, idler["hedef_ders_icerikleri"],
                  [{**KREDI, "alan": "ders_aciklamasi", "yeni_deger": "Yeni açıklama."}])
    assert res.status_code == 201


@pytest.mark.parametrize("govde", [
    {"beklenen_duzeltme_surumu": 0, "duzeltmeler": []},
    {"beklenen_duzeltme_surumu": -1, "duzeltmeler": [KREDI]},
    {"duzeltmeler": [KREDI]},
    {"beklenen_duzeltme_surumu": 0, "duzeltmeler": [{**KREDI, "eski_deger": 1}]},
    {"beklenen_duzeltme_surumu": 0, "duzeltmeler": [{**KREDI, "tur": "silme"}]},
])
def test_gecersiz_duzeltme_istegi_422(client, yetki, calismis, govde):
    _, idler = calismis()
    res = client.post(f"{API}/parser-runs/{idler['transkript']}/corrections", json=govde, headers=yetki("hoca"))
    assert res.status_code == 422


@pytest.mark.parametrize("rol", ["ogrenci", "ogrenci_isleri"])
def test_hoca_disindaki_roller_duzeltme_yapamaz(client, yetki, calismis, db_session, rol):
    _, idler = calismis()
    assert _duzelt(client, yetki, idler["transkript"], [KREDI], rol=rol).status_code == 403
    assert db_session.query(ParserDuzeltme).count() == 0


def test_basarisiz_analizde_duzeltme_409(client, yetki, hazir):
    res = _calistir(client, yetki, hazir(transkript=KATALOG))
    aid = {i["belge_turu"]: i["analiz"]["analiz_id"] for i in res.json()["islemler"]}["transkript"]
    res = _duzelt(client, yetki, aid, [KREDI])
    assert res.status_code == 409 and _kod(res) == "analiz_onaylanamaz"


def test_arsivlenmis_dilekcede_duzeltme_ve_onay_409(client, yetki, calismis, db_session):
    pid, idler = calismis()
    db_session.get(Petition, pid).arsivlendi = True
    db_session.commit()
    for res in (_duzelt(client, yetki, idler["transkript"], [KREDI]), _onayla(client, yetki, idler["transkript"])):
        assert res.status_code == 409 and _kod(res) == "dilekce_arsivlendi"
    # Okuma serbest
    assert client.get(f"{API}/parser-runs/{idler['transkript']}/results", headers=yetki("hoca")).status_code == 200


def test_olmayan_analize_duzeltme_404(client, yetki):
    assert _duzelt(client, yetki, 9999, [KREDI]).status_code == 404


# ── F. Düzeltme listesi ─────────────────────────────────────────────────────────

def test_duzeltme_gecmisi_ve_guncel_gorunum(client, yetki, calismis):
    _, idler = calismis()
    aid = idler["transkript"]
    _duzelt(client, yetki, aid, [KREDI])
    _duzelt(client, yetki, aid, [{**KREDI, "yeni_deger": 6}], beklenen=1)
    res = client.get(f"{API}/parser-runs/{aid}/corrections", headers=yetki("ogrenci_isleri"))
    assert res.status_code == 200
    govde = res.json()
    assert govde["duzeltme_surumu"] == 2
    assert [(d["surum_no"], d["eski_deger"], d["yeni_deger"]) for d in govde["duzeltmeler"]] == [(1, 4, 5), (2, 5, 6)]
    assert {"duzeltme_id", "ders_kaynagi", "ders_sirasi", "tur", "alan", "duzelten", "duzeltme_tarihi"} <= set(
        govde["duzeltmeler"][0])
    ders = govde["guncel_gorunum"]["dersler"][0]
    assert ders["degerler"]["yerel_kredi"] == 6 and ders["alan_kaynaklari"]["yerel_kredi"] == "ogretim_elemani"
    assert ders["alan_kaynaklari"]["ders_adi"] == "parser"


def test_duzeltme_listesi_bos_ve_yetki(client, yetki, calismis):
    _, idler = calismis()
    aid = idler["transkript"]
    govde = client.get(f"{API}/parser-runs/{aid}/corrections", headers=yetki("hoca")).json()
    assert govde["duzeltmeler"] == [] and govde["guncel_gorunum"]["duzeltme_surumu"] == 0
    assert client.get(f"{API}/parser-runs/{aid}/corrections", headers=yetki("ogrenci")).status_code == 403
    assert client.get(f"{API}/parser-runs/9999/corrections", headers=yetki("hoca")).status_code == 404


def test_ham_ciktisi_olmayan_analizde_gorunum_null(client, yetki, hazir, monkeypatch):
    monkeypatch.setattr(parser_router.dosyalar, "dosya_yolunu_coz", lambda yol: None)
    res = _calistir(client, yetki, hazir())
    aid = res.json()["islemler"][0]["analiz"]["analiz_id"]
    govde = client.get(f"{API}/parser-runs/{aid}/corrections", headers=yetki("hoca")).json()
    assert govde["guncel_gorunum"] is None and govde["duzeltmeler"] == []


# ── G. Onay ─────────────────────────────────────────────────────────────────────

def test_onay_verilir_ve_matching_uygunlugu_saglanir(client, yetki, calismis, db_session):
    pid, idler = calismis()
    for aid in idler.values():
        res = _onayla(client, yetki, aid)
        assert res.status_code == 201, res.text
        govde = res.json()
        assert govde["onay_gecerli"] and govde["onaylanan_duzeltme_surumu"] == 0
        assert govde["onaylayan"]["ad_soyad"] == "Dr. Mehmet Kaya"
    uygunluk = parser_uygunluk.matching_uygunlugu(db_session, pid)
    assert uygunluk.uygun and set(uygunluk.analiz_idleri.values()) == set(idler.values())


def test_ayni_surum_iki_kez_onaylanamaz(client, yetki, calismis, db_session):
    _, idler = calismis()
    assert _onayla(client, yetki, idler["transkript"]).status_code == 201
    res = _onayla(client, yetki, idler["transkript"])
    assert res.status_code == 409 and _kod(res) == "onay_zaten_var"
    assert db_session.query(ParserOnay).count() == 1


def test_onayda_surum_uyusmazligi_409(client, yetki, calismis, db_session):
    _, idler = calismis()
    _duzelt(client, yetki, idler["transkript"], [KREDI])
    res = _onayla(client, yetki, idler["transkript"], beklenen=0)
    assert res.status_code == 409 and _kod(res) == "surum_cakismasi"
    assert db_session.query(ParserOnay).count() == 0


def test_duzeltme_sonrasi_onay_gecersiz_olur_ve_yeniden_onaylanabilir(client, yetki, calismis, db_session):
    pid, idler = calismis()
    aid = idler["transkript"]
    _onayla(client, yetki, aid)
    res = _duzelt(client, yetki, aid, [KREDI])
    assert res.json()["onay_gecerli"] is False
    durum = client.get(f"{API}/parser-runs/{aid}/approval", headers=yetki("hoca")).json()
    assert durum["onay_var"] and not durum["onay_gecerli"] and durum["gecersizlik_nedeni"] == "onay_gecersiz"
    assert (durum["onaylanan_duzeltme_surumu"], durum["guncel_duzeltme_surumu"]) == (0, 1)
    assert not parser_uygunluk.tur_uygunlugu(db_session, pid, DosyaTurEnum.transkript).uygun
    assert _onayla(client, yetki, aid, beklenen=1).status_code == 201
    durum = client.get(f"{API}/parser-runs/{aid}/approval", headers=yetki("hoca")).json()
    assert durum["onay_gecerli"] and [o["duzeltme_surumu"] for o in durum["onay_gecmisi"]] == [0, 1]


def test_basarisiz_analiz_onaylanamaz(client, yetki, hazir, db_session):
    res = _calistir(client, yetki, hazir(transkript=KATALOG))
    aid = {i["belge_turu"]: i["analiz"]["analiz_id"] for i in res.json()["islemler"]}["transkript"]
    res = _onayla(client, yetki, aid)
    assert res.status_code == 409 and _kod(res) == "analiz_onaylanamaz"
    assert db_session.query(ParserOnay).count() == 0


@pytest.mark.parametrize("durum", [AnalizDurumEnum.bekliyor, AnalizDurumEnum.isleniyor])
def test_tamamlanmamis_analiz_onaylanamaz(client, yetki, hazir, db_session, durum):
    from app.core import parser_servis as servis
    from app.models import User
    pid = hazir()
    surum = (db_session.query(DocumentVersion).join(Document)
             .filter(Document.petition_id == pid, Document.tur == DosyaTurEnum.transkript).one())
    hoca = db_session.query(User).filter_by(email="hoca@ksu.edu.tr").one()
    analiz = servis.analiz_olustur(db_session, surum.id, hoca)
    if durum == AnalizDurumEnum.isleniyor:
        servis.analizi_baslat(db_session, analiz)
    db_session.commit()
    res = _onayla(client, yetki, analiz.id)
    assert res.status_code == 409 and _kod(res) == "analiz_onaylanamaz"


def test_eski_belge_surumunun_analizi_onaylanamaz(client, yetki, calismis):
    pid, idler = calismis()
    _yukle(client, yetki, pid, "transkript", TRANSKRIPT_2)
    res = _onayla(client, yetki, idler["transkript"])
    assert res.status_code == 409 and _kod(res) == "belge_surumu_guncel_degil"


def test_yeni_analizi_olan_eski_analiz_onaylanamaz(client, yetki, calismis):
    pid, idler = calismis()
    _calistir(client, yetki, pid, yeniden_calistir=["transkript"])
    res = _onayla(client, yetki, idler["transkript"])
    assert res.status_code == 409 and _kod(res) == "analiz_guncel_degil"


@pytest.mark.parametrize("rol", ["ogrenci", "ogrenci_isleri"])
def test_hoca_disindaki_roller_onay_veremez(client, yetki, calismis, db_session, rol):
    _, idler = calismis()
    assert _onayla(client, yetki, idler["transkript"], rol=rol).status_code == 403
    assert db_session.query(ParserOnay).count() == 0


def test_onay_istegi_dogrulanir(client, yetki, calismis):
    _, idler = calismis()
    for govde in ({}, {"beklenen_duzeltme_surumu": -1}, {"beklenen_duzeltme_surumu": 0, "fazla": 1}):
        res = client.post(f"{API}/parser-runs/{idler['transkript']}/approvals", json=govde, headers=yetki("hoca"))
        assert res.status_code == 422
    assert _onayla(client, yetki, 9999).status_code == 404


# ── H. Onay durumu ──────────────────────────────────────────────────────────────

def test_onay_durumu_onaysiz_analiz(client, yetki, calismis):
    _, idler = calismis()
    res = client.get(f"{API}/parser-runs/{idler['transkript']}/approval", headers=yetki("ogrenci_isleri"))
    assert res.status_code == 200
    d = res.json()
    assert (d["onay_var"], d["onay_gecerli"], d["gecersizlik_nedeni"]) == (False, False, "onay_yok")
    assert d["belge_surumu_guncel"] and d["analiz_guncel"] and d["onay_gecmisi"] == []
    assert d["onaylayan"] is None and d["guncel_duzeltme_surumu"] == 0


def test_onay_durumu_yeni_belge_surumu_ve_yeni_analizle_gecersizlesir(client, yetki, calismis, db_session):
    pid, idler = calismis()
    aid = idler["transkript"]
    _onayla(client, yetki, aid)
    _calistir(client, yetki, pid, yeniden_calistir=["transkript"])
    d = client.get(f"{API}/parser-runs/{aid}/approval", headers=yetki("hoca")).json()
    assert d["onay_var"] and not d["onay_gecerli"] and d["gecersizlik_nedeni"] == "analiz_guncel_degil"
    _yukle(client, yetki, pid, "transkript", TRANSKRIPT_2)
    d = client.get(f"{API}/parser-runs/{aid}/approval", headers=yetki("hoca")).json()
    assert not d["belge_surumu_guncel"] and d["gecersizlik_nedeni"] == "belge_surumu_guncel_degil"
    assert len(d["onay_gecmisi"]) == 1  # geçmiş korunur
    assert not parser_uygunluk.tur_uygunlugu(db_session, pid, DosyaTurEnum.transkript).uygun


def test_onay_durumu_basarisiz_analiz(client, yetki, hazir):
    res = _calistir(client, yetki, hazir(transkript=KATALOG))
    aid = {i["belge_turu"]: i["analiz"]["analiz_id"] for i in res.json()["islemler"]}["transkript"]
    d = client.get(f"{API}/parser-runs/{aid}/approval", headers=yetki("hoca")).json()
    assert d["gecersizlik_nedeni"] == "analiz_basarili_degil" and not d["onay_gecerli"]


def test_onay_durumu_yetki_ve_404(client, yetki, calismis):
    _, idler = calismis()
    assert client.get(f"{API}/parser-runs/{idler['transkript']}/approval", headers=yetki("ogrenci")).status_code == 403
    assert client.get(f"{API}/parser-runs/9999/approval", headers=yetki("hoca")).status_code == 404


# ── Genel ───────────────────────────────────────────────────────────────────────

def test_her_hata_kodunun_aciklamasi_var():
    assert set(parser_router.HATA_ACIKLAMALARI) == {k.value for k in HataKodu}


def test_sekiz_endpoint_openapi_semasinda(client):
    yollar = client.get("/openapi.json").json()["paths"]
    beklenen = {
        (f"{API}/petitions/{{id}}/parser-runs", "post"), (f"{API}/petitions/{{id}}/parser-runs", "get"),
        (f"{API}/parser-runs/{{id}}", "get"), (f"{API}/parser-runs/{{id}}/results", "get"),
        (f"{API}/parser-runs/{{id}}/corrections", "post"), (f"{API}/parser-runs/{{id}}/corrections", "get"),
        (f"{API}/parser-runs/{{id}}/approvals", "post"), (f"{API}/parser-runs/{{id}}/approval", "get"),
    }
    bulunan = {(yol, metot) for yol, metotlar in yollar.items() if yol.startswith(API) for metot in metotlar}
    assert bulunan == beklenen


def test_ogrenci_hicbir_parser_endpointine_erisemez(client, yetki, calismis):
    pid, idler = calismis()
    aid = idler["transkript"]
    h = yetki("ogrenci")
    istekler = [
        client.post(f"{API}/petitions/{pid}/parser-runs", headers=h),
        client.get(f"{API}/petitions/{pid}/parser-runs", headers=h),
        client.get(f"{API}/parser-runs/{aid}", headers=h),
        client.get(f"{API}/parser-runs/{aid}/results", headers=h),
        client.post(f"{API}/parser-runs/{aid}/corrections",
                    json={"beklenen_duzeltme_surumu": 0, "duzeltmeler": [KREDI]}, headers=h),
        client.get(f"{API}/parser-runs/{aid}/corrections", headers=h),
        client.post(f"{API}/parser-runs/{aid}/approvals", json={"beklenen_duzeltme_surumu": 0}, headers=h),
        client.get(f"{API}/parser-runs/{aid}/approval", headers=h),
    ]
    assert [r.status_code for r in istekler] == [403] * 8


@pytest.mark.parametrize("koken", ["http://localhost:5173", "http://localhost:3000"])
def test_hata_kodu_basligi_tarayiciya_acik(client, yetki, koken):
    """Frontend farklı kökenden çağırır; `X-Hata-Kodu` CORS ile açılmazsa tarayıcı JavaScript'e göstermez."""
    res = client.get(f"{API}/parser-runs/9999", headers={**yetki("hoca"), "Origin": koken})

    assert res.status_code == 404 and _kod(res) == "analiz_bulunamadi"
    assert res.headers["access-control-allow-origin"] == koken
    acik = [b.strip().lower() for b in res.headers["access-control-expose-headers"].split(",")]
    assert "x-hata-kodu" in acik


def test_izin_verilmeyen_kokene_cors_basligi_verilmez(client, yetki):
    res = client.get(f"{API}/parser-runs/9999", headers={**yetki("hoca"), "Origin": "http://kotu.example"})

    assert "access-control-allow-origin" not in res.headers
