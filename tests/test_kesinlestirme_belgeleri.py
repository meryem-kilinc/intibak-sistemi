"""
Kesinleştirmenin zorunlu belge denetimi ile Parser API'nin zorunlu belge denetiminin tutarlılığı.

Standart: zorunlu belgeler transkript ve KSÜ hedef ders paketi (`hedef_ders_icerigi`, frontend anahtarı
`hedef_ders_icerikleri`). `ders_icerigi` (frontend `ders_icerikleri`) ilk prototipteki "Onaylı Ders İçerikleri",
yani öğrencinin önceki üniversitesinin (kaynak) ders paketidir; isteğe bağlıdır ve hedef paketin yerine geçmez.
Eski `ders_icerigi` kayıtları dönüştürülmez. Veritabanı izole in-memory SQLite'tır; PDF'ler sentetiktir.
"""

import pytest

from app.core import parser_uygunluk
from app.models import Document, DocumentVersion, DosyaTurEnum, Petition
from app.routers import parser as parser_router
from app.routers import petitions as petitions_router
from pdf_uretici import Sayfa, pdf_baytlari


def _pdf(metin):
    sayfa = Sayfa()
    sayfa.satirlar(50, 800, [metin])
    return pdf_baytlari([sayfa])


def _yukle(client, yetki, pid, tur, metin="Sentetik belge"):
    res = client.post(f"/petitions/{pid}/documents", data={"tur": tur},
                      files={"dosya": (f"{tur}.pdf", _pdf(metin), "application/pdf")}, headers=yetki("ogrenci"))
    assert res.status_code in (200, 201), res.text
    return res.json()


def _kesinlestir(client, yetki, dilekce):
    return client.put(f"/petitions/{dilekce['id']}/degerlendirme", headers=yetki("hoca"), json={
        "islem": "kesinlestir", "intibak_sinifi": 2,
        "dersler": [{"ders_id": d["id"], "karar": "uygun"} for d in dilekce["dersler"]],
    })


def _parser_calistir(client, yetki, pid):
    return client.post(f"/api/v1/petitions/{pid}/parser-runs", headers=yetki("hoca"))


def _eksikler(res):
    """Hata metnindeki eksik belge listesi (ör. "['transkript', 'hedef_ders_icerikleri']")."""
    detay = res.json()["detail"]
    liste = detay.split("belgeler: ", 1)[1].split("]", 1)[0] + "]"
    return [p.strip().strip("'") for p in liste.strip("[]").split(",") if p.strip()]


# ── 1, 7. Hedef paketle kesinleştirme; kaynak paket isteğe bağlı ─────────────────

def test_hedef_paketle_kesinlestirme_basarili_kaynak_paket_olmadan(client, yetki, dilekce_olustur, db_session):
    dilekce = dilekce_olustur()
    _yukle(client, yetki, dilekce["id"], "transkript")
    _yukle(client, yetki, dilekce["id"], "hedef_ders_icerikleri")

    res = _kesinlestir(client, yetki, dilekce)

    assert res.status_code == 200, res.text
    assert res.json()["degerlendirme_durumu"] == "kesin"
    assert db_session.query(Document).filter(Document.tur == DosyaTurEnum.ders_icerigi).count() == 0


def test_kaynak_paket_de_yukluyse_kesinlestirme_basarili(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur()
    for tur in ("transkript", "hedef_ders_icerikleri", "ders_icerikleri"):
        _yukle(client, yetki, dilekce["id"], tur)

    assert _kesinlestir(client, yetki, dilekce).status_code == 200


def test_dosyasi_kayip_kaynak_paket_kesinlestirmeyi_engellemez(client, yetki, dilekce_olustur, belge_ekle):
    dilekce = dilekce_olustur()
    belge_ekle(dilekce["id"])  # transkript + hedef paket
    belge_ekle(dilekce["id"], DosyaTurEnum.ders_icerigi, dosya_yaz=False)

    assert _kesinlestir(client, yetki, dilekce).status_code == 200


# ── 2. Hedef paket yoksa kesinleştirme engellenir ───────────────────────────────

def test_hedef_paket_yoksa_kesinlestirme_reddedilir(client, yetki, dilekce_olustur, db_session):
    dilekce = dilekce_olustur()
    _yukle(client, yetki, dilekce["id"], "transkript")

    res = _kesinlestir(client, yetki, dilekce)

    assert res.status_code == 422
    assert _eksikler(res) == ["hedef_ders_icerikleri"]
    assert "yerine geçmez" not in res.json()["detail"]  # kaynak paket yokken not eklenmez
    db_session.expire_all()
    assert db_session.get(Petition, dilekce["id"]).degerlendirme_durumu is None


# ── 3. Yalnızca eski `ders_icerigi` kaydı olan dilekçe ───────────────────────────

def test_yalnizca_eski_ders_icerigi_hedef_paket_sayilmaz(client, yetki, dilekce_olustur, belge_ekle, db_session):
    """İlk prototipte yüklenmiş kayıt: transkript + ders_icerigi (kaynak paket). Hedef paket yerine sayılmaz,
    kayıt dönüştürülmez ve silinmez; hata mesajı karışıklığı açıklar."""
    dilekce = dilekce_olustur()
    belge_ekle(dilekce["id"], DosyaTurEnum.transkript, DosyaTurEnum.ders_icerigi)

    res = _kesinlestir(client, yetki, dilekce)

    assert res.status_code == 422
    assert _eksikler(res) == ["hedef_ders_icerikleri"]
    assert "'ders_icerikleri' belgesi kaynak üniversitenin ders paketidir" in res.json()["detail"]
    db_session.expire_all()
    turler = sorted(b.tur.value for b in db_session.query(Document).filter(Document.petition_id == dilekce["id"]))
    assert turler == ["ders_icerigi", "transkript"]
    assert db_session.get(Petition, dilekce["id"]).degerlendirme_durumu is None


def test_eski_kayitli_dilekce_hedef_paket_yuklenince_kesinlesir(client, yetki, dilekce_olustur, belge_ekle):
    """Uyumluluk yolu: eski kayıt korunur, öğrenci hedef paketi yükleyince kesinleştirme açılır."""
    dilekce = dilekce_olustur()
    belge_ekle(dilekce["id"], DosyaTurEnum.transkript, DosyaTurEnum.ders_icerigi)
    _yukle(client, yetki, dilekce["id"], "hedef_ders_icerikleri")

    assert _kesinlestir(client, yetki, dilekce).status_code == 200


# ── 4. Eski belge sürümü güncel sayılmaz ─────────────────────────────────────────

def test_guncel_surumun_dosyasi_yoksa_eski_surum_sayilmaz(client, yetki, dilekce_olustur, db_session,
                                                          yukleme_dizini):
    dilekce = dilekce_olustur()
    _yukle(client, yetki, dilekce["id"], "transkript")
    _yukle(client, yetki, dilekce["id"], "hedef_ders_icerikleri", "Birinci sürüm")
    _yukle(client, yetki, dilekce["id"], "hedef_ders_icerikleri", "İkinci sürüm")
    belge = db_session.query(Document).filter(Document.petition_id == dilekce["id"],
                                              Document.tur == DosyaTurEnum.hedef_ders_icerigi).one()
    surumler = sorted(belge.surumler, key=lambda s: s.surum_no)
    assert [s.surum_no for s in surumler] == [1, 2]
    (yukleme_dizini / surumler[1].dosya_yolu).unlink()  # güncel sürümün dosyası kayıp
    assert (yukleme_dizini / surumler[0].dosya_yolu).exists()  # eski sürümün dosyası duruyor

    res = _kesinlestir(client, yetki, dilekce)

    assert res.status_code == 422
    assert _eksikler(res) == ["hedef_ders_icerikleri"]


def test_documents_satiri_eski_surumu_gosterse_de_guncel_surum_denetlenir(client, yetki, dilekce_olustur,
                                                                         db_session, yukleme_dizini):
    """`documents` satırındaki yol değil, en yüksek numaralı sürümün yolu belirleyicidir (Parser ile aynı)."""
    dilekce = dilekce_olustur()
    _yukle(client, yetki, dilekce["id"], "transkript")
    _yukle(client, yetki, dilekce["id"], "hedef_ders_icerikleri", "Birinci sürüm")
    _yukle(client, yetki, dilekce["id"], "hedef_ders_icerikleri", "İkinci sürüm")
    belge = db_session.query(Document).filter(Document.tur == DosyaTurEnum.hedef_ders_icerigi).one()
    eski, yeni = sorted(belge.surumler, key=lambda s: s.surum_no)
    belge.dosya_yolu = eski.dosya_yolu
    db_session.commit()
    (yukleme_dizini / yeni.dosya_yolu).unlink()

    assert _kesinlestir(client, yetki, dilekce).status_code == 422


def test_surum_kaydi_olmayan_belge_eksik_sayilir(client, yetki, dilekce_olustur, belge_ekle, db_session):
    dilekce = dilekce_olustur()
    _, hedef = belge_ekle(dilekce["id"])
    db_session.query(DocumentVersion).filter(DocumentVersion.document_id == hedef.id).delete()
    db_session.commit()

    res = _kesinlestir(client, yetki, dilekce)

    assert res.status_code == 422
    assert _eksikler(res) == ["hedef_ders_icerikleri"]


# ── 5. Yeni yüklemeler doğru türle kaydedilir ────────────────────────────────────

@pytest.mark.parametrize("anahtar, beklenen", [
    ("hedef_ders_icerikleri", DosyaTurEnum.hedef_ders_icerigi),
    ("hedef_ders_icerigi", DosyaTurEnum.hedef_ders_icerigi),
    ("ders_icerikleri", DosyaTurEnum.ders_icerigi),
    ("transkript", DosyaTurEnum.transkript),
])
def test_yukleme_dogru_belge_turuyle_kaydedilir(client, yetki, dilekce_olustur, db_session, anahtar, beklenen):
    dilekce = dilekce_olustur()

    yanit = _yukle(client, yetki, dilekce["id"], anahtar)

    assert db_session.get(Document, yanit["id"]).tur is beklenen
    assert yanit["tur"] == {DosyaTurEnum.hedef_ders_icerigi: "hedef_ders_icerikleri",
                            DosyaTurEnum.ders_icerigi: "ders_icerikleri",
                            DosyaTurEnum.transkript: "transkript"}[beklenen]


# ── 6. Parser ve kesinleştirme aynı belgeleri zorunlu sayar ──────────────────────

def test_zorunlu_turler_tek_kaynaktan_gelir():
    beklenen = (DosyaTurEnum.transkript, DosyaTurEnum.hedef_ders_icerigi)
    assert petitions_router.ZORUNLU_BELGE_TURLERI == beklenen
    assert parser_router.PARSER_ZORUNLU_TURLER == beklenen
    assert tuple(parser_uygunluk.varsayilan_gerekli_turler()) == beklenen
    assert DosyaTurEnum.ders_icerigi in parser_router.PARSER_ISTEGE_BAGLI_TURLER


@pytest.mark.parametrize("turler, kabul", [
    ((), False),
    (("transkript",), False),
    (("hedef_ders_icerikleri",), False),
    (("transkript", "ders_icerikleri"), False),
    (("hedef_ders_icerikleri", "ders_icerikleri"), False),
    (("transkript", "hedef_ders_icerikleri"), True),
    (("transkript", "hedef_ders_icerikleri", "ders_icerikleri"), True),
])
def test_parser_ve_kesinlestirme_ayni_karari_verir(client, yetki, dilekce_olustur, turler, kabul):
    dilekce = dilekce_olustur()
    for tur in turler:
        _yukle(client, yetki, dilekce["id"], tur)

    parser = _parser_calistir(client, yetki, dilekce["id"])
    kesin = _kesinlestir(client, yetki, dilekce)

    if kabul:
        assert parser.status_code == 201, parser.text
        assert kesin.status_code == 200, kesin.text
    else:
        assert parser.status_code == 422 and parser.headers["X-Hata-Kodu"] == "zorunlu_belge_eksik"
        assert kesin.status_code == 422
