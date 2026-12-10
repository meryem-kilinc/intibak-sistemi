"""
Belge API testleri: POST/GET /petitions/{id}/documents ve indirme.

Veritabanı izole in-memory SQLite, dosyalar her test için ayrı geçici klasördür (bkz. conftest.py).
"""

from pathlib import Path

import pytest
from sqlalchemy.exc import OperationalError

from app.models import Document, DocumentVersion, DosyaTurEnum, DurumEnum, Petition

PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
PDF_2 = b"%PDF-1.4\n% ikinci surum\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 32


def _yukle(client, yetki, dilekce_id, tur="transkript", ad="transkript.pdf", icerik=PDF,
           mime="application/pdf", rol="ogrenci"):
    return client.post(
        f"/petitions/{dilekce_id}/documents",
        data={"tur": tur},
        files={"dosya": (ad, icerik, mime)},
        headers=yetki(rol) if rol else {},
    )


def _diskteki_dosyalar(dizin: Path):
    return sorted(p for p in dizin.rglob("*") if p.is_file()) if dizin.exists() else []


def _surumler(db_session, belge_id):
    return (db_session.query(DocumentVersion).filter_by(document_id=belge_id)
            .order_by(DocumentVersion.surum_no).all())


# ── Yükleme ───────────────────────────────────────────────────────────────────

def test_ogrenci_kendi_dilekcesine_belge_yukler(client, yetki, dilekce_olustur, db_session, yukleme_dizini):
    dilekce = dilekce_olustur()

    res = _yukle(client, yetki, dilekce["id"], ad="Fırat Transkript.pdf")

    assert res.status_code == 201, res.text
    govde = res.json()
    assert govde["petition_id"] == dilekce["id"]
    assert govde["tur"] == "transkript"
    assert govde["dosya_adi"] == "Fırat Transkript.pdf"
    assert govde["indirme_url"] == f"/petitions/{dilekce['id']}/documents/{govde['id']}/download"
    assert "dosya_yolu" not in govde
    assert str(yukleme_dizini) not in res.text

    kayit = db_session.get(Document, govde["id"])
    assert kayit.tur is DosyaTurEnum.transkript
    assert kayit.yuklenme_tarihi is not None
    # Diskte benzersiz adla, dilekçeye özel klasörde, göreli yolla saklanır
    assert kayit.dosya_yolu.startswith(f"petitions/{dilekce['id']}/")
    assert not Path(kayit.dosya_yolu).is_absolute()
    assert "Fırat" not in kayit.dosya_yolu
    assert (yukleme_dizini / kayit.dosya_yolu).read_bytes() == PDF
    assert _diskteki_dosyalar(yukleme_dizini) == [yukleme_dizini / kayit.dosya_yolu]


@pytest.mark.parametrize("tur, beklenen", [("ders_icerikleri", "ders_icerikleri"), ("ders_icerigi", "ders_icerikleri")])
def test_ders_icerigi_turu_frontend_anahtariyla_eslenir(client, yetki, dilekce_olustur, db_session, tur, beklenen):
    dilekce = dilekce_olustur()

    res = _yukle(client, yetki, dilekce["id"], tur=tur, ad="icerik.pdf")

    assert res.status_code == 201
    assert res.json()["tur"] == beklenen
    assert db_session.get(Document, res.json()["id"]).tur is DosyaTurEnum.ders_icerigi


@pytest.mark.parametrize("ad, icerik, mime", [
    ("tarama.png", PNG, "image/png"),
    ("tarama.jpg", JPG, "image/jpeg"),
    ("TARAMA.JPEG", JPG, "image/jpeg"),
])
def test_resim_dosyalari_reddedilir(client, yetki, dilekce_olustur, db_session, yukleme_dizini, ad, icerik, mime):
    # Ekip kararı: yalnızca PDF (önceden JPG/PNG kabul ediliyordu; Parser yalnızca PDF okur).
    dilekce = dilekce_olustur()

    res = _yukle(client, yetki, dilekce["id"], ad=ad, icerik=icerik, mime=mime)

    assert res.status_code == 415
    assert res.json()["detail"] == "Yalnızca PDF dosyaları yüklenebilir."
    assert db_session.query(Document).count() == 0
    assert _diskteki_dosyalar(yukleme_dizini) == []


def test_token_olmadan_yukleme_401(client, yetki, dilekce_olustur, yukleme_dizini):
    dilekce = dilekce_olustur()

    assert _yukle(client, yetki, dilekce["id"], rol=None).status_code == 401
    assert _diskteki_dosyalar(yukleme_dizini) == []


@pytest.mark.parametrize("rol", ["hoca", "ogrenci_isleri"])
def test_personel_belge_yukleyemez(client, yetki, dilekce_olustur, yukleme_dizini, rol):
    dilekce = dilekce_olustur()

    assert _yukle(client, yetki, dilekce["id"], rol=rol).status_code == 403
    assert _diskteki_dosyalar(yukleme_dizini) == []


def test_ogrenci_baskasinin_dilekcesine_yukleyemez(client, yetki, dilekce_olustur, db_session, yukleme_dizini):
    dilekce = dilekce_olustur()

    res = _yukle(client, yetki, dilekce["id"], rol="ogrenci2")

    assert res.status_code == 403
    assert db_session.query(Document).count() == 0
    assert _diskteki_dosyalar(yukleme_dizini) == []


def test_olmayan_dilekceye_yukleme_404(client, yetki, yukleme_dizini):
    assert _yukle(client, yetki, 99999).status_code == 404
    assert _diskteki_dosyalar(yukleme_dizini) == []


# ── Dosya doğrulama ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("ad, mime", [
    ("zararli.exe", "application/octet-stream"),
    ("not.txt", "text/plain"),
    ("belge.pdf.exe", "application/pdf"),
    ("uzantisiz", "application/pdf"),
    ("sayfa.html", "text/html"),
    ("cizim.svg", "image/svg+xml"),
])
def test_gecersiz_uzanti_reddedilir(client, yetki, dilekce_olustur, db_session, yukleme_dizini, ad, mime):
    dilekce = dilekce_olustur()

    res = _yukle(client, yetki, dilekce["id"], ad=ad, mime=mime)

    assert res.status_code == 415
    assert db_session.query(Document).count() == 0
    assert _diskteki_dosyalar(yukleme_dizini) == []


@pytest.mark.parametrize("ad, mime", [("belge.pdf", "image/png"), ("resim.png", "application/pdf"), ("belge.pdf", "")])
def test_mime_turu_uzantiyla_uyusmazsa_reddedilir(client, yetki, dilekce_olustur, yukleme_dizini, ad, mime):
    dilekce = dilekce_olustur()

    assert _yukle(client, yetki, dilekce["id"], ad=ad, mime=mime).status_code == 415
    assert _diskteki_dosyalar(yukleme_dizini) == []


@pytest.mark.parametrize("ad, icerik, mime", [
    ("sahte.pdf", b"<script>alert(1)</script>", "application/pdf"),
    ("sahte.png", PDF, "image/png"),
    ("sahte.jpg", PNG, "image/jpeg"),
])
def test_icerik_imzasi_uyusmazsa_reddedilir(client, yetki, dilekce_olustur, db_session, yukleme_dizini, ad, icerik, mime):
    dilekce = dilekce_olustur()

    res = _yukle(client, yetki, dilekce["id"], ad=ad, icerik=icerik, mime=mime)

    assert res.status_code == 415
    assert db_session.query(Document).count() == 0
    assert _diskteki_dosyalar(yukleme_dizini) == []  # geçici dosya da kalmamalı


def test_boyut_siniri_asilirsa_413(client, yetki, dilekce_olustur, db_session, yukleme_dizini, monkeypatch):
    monkeypatch.setenv("MAX_DOSYA_MB", "0.001")  # 1048 bayt
    dilekce = dilekce_olustur()

    sinirda = _yukle(client, yetki, dilekce["id"], icerik=PDF + b"0" * (1048 - len(PDF)))
    buyuk = _yukle(client, yetki, dilekce["id"], tur="ders_icerikleri", icerik=PDF + b"0" * 2000)

    assert sinirda.status_code == 201
    assert buyuk.status_code == 413
    assert db_session.query(Document).count() == 1
    assert len(_diskteki_dosyalar(yukleme_dizini)) == 1


def test_varsayilan_boyut_siniri_10_mb(client, yetki, dilekce_olustur, yukleme_dizini):
    dilekce = dilekce_olustur()

    res = _yukle(client, yetki, dilekce["id"], icerik=PDF + b"0" * (10 * 1024 * 1024))

    assert res.status_code == 413
    assert _diskteki_dosyalar(yukleme_dizini) == []


def test_bos_dosya_reddedilir(client, yetki, dilekce_olustur, yukleme_dizini):
    dilekce = dilekce_olustur()

    assert _yukle(client, yetki, dilekce["id"], icerik=b"").status_code == 422
    assert _diskteki_dosyalar(yukleme_dizini) == []


@pytest.mark.parametrize("tur", ["diploma", "", "Transkript"])
def test_gecersiz_belge_turu_422(client, yetki, dilekce_olustur, yukleme_dizini, tur):
    dilekce = dilekce_olustur()

    assert _yukle(client, yetki, dilekce["id"], tur=tur).status_code == 422
    assert _diskteki_dosyalar(yukleme_dizini) == []


def test_dosya_gonderilmezse_422(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur()

    res = client.post(f"/petitions/{dilekce['id']}/documents", data={"tur": "transkript"}, headers=yetki("ogrenci"))

    assert res.status_code == 422


@pytest.mark.parametrize("ad, beklenen", [
    ("../../../etc/passwd.pdf", "passwd.pdf"),
    ("..\\..\\windows\\evil.pdf", "evil.pdf"),
    ("C:\\Users\\ali\\transkript.pdf", "transkript.pdf"),
    ("kötü<ad>|.pdf", "kötü_ad__.pdf"),
])
def test_dosya_adi_guvenli_hale_getirilir(client, yetki, dilekce_olustur, db_session, yukleme_dizini, ad, beklenen):
    dilekce = dilekce_olustur()

    res = _yukle(client, yetki, dilekce["id"], ad=ad)

    assert res.status_code == 201, res.text
    assert res.json()["dosya_adi"] == beklenen
    yol = (yukleme_dizini / db_session.get(Document, res.json()["id"]).dosya_yolu).resolve()
    assert yol.is_relative_to(yukleme_dizini.resolve())


@pytest.mark.parametrize("ad, beklenen", [
    ('rapor"son".pdf', "rapor_son_.pdf"),
    ("satır\nsonu\x00.pdf", "satırsonu.pdf"),
    ("  .gizli.pdf  ", "gizli.pdf"),
    ("a" * 300 + ".pdf", "a" * 196 + ".pdf"),
])
def test_guvenli_dosya_adi_birim(ad, beklenen):
    from app.core.dosyalar import guvenli_dosya_adi

    assert guvenli_dosya_adi(ad) == beklenen


@pytest.mark.parametrize("ad", ["", None, "../", "...", "\x00\x01"])
def test_gecerli_ad_kalmazsa_hata(ad):
    from app.core.dosyalar import DosyaHatasi, guvenli_dosya_adi

    with pytest.raises(DosyaHatasi):
        guvenli_dosya_adi(ad)


# ── Dilekçe durumuna göre yükleme kuralı ──────────────────────────────────────

def _hoca_degerlendir(client, yetki, dilekce, islem, karar, **ek):
    res = client.put(
        f"/petitions/{dilekce['id']}/degerlendirme",
        json={"islem": islem, "dersler": [
            {"ders_id": dilekce["dersler"][0]["id"], "karar": karar, "gerekce": "Onaylı içerik gerekli."}], **ek},
        headers=yetki("hoca"),
    )
    assert res.status_code == 200, res.text
    return res


def test_beklemede_belge_yukleme_basarili(client, yetki, dilekce_olustur, db_session):
    dilekce = dilekce_olustur()
    assert db_session.get(Petition, dilekce["id"]).durum is DurumEnum.beklemede

    assert _yukle(client, yetki, dilekce["id"]).status_code == 201


def test_ek_bilgi_istendi_durumunda_yuklenebilir(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur()
    _hoca_degerlendir(client, yetki, dilekce, "ek_bilgi", "ek_belge")

    assert _yukle(client, yetki, dilekce["id"], tur="ders_icerikleri").status_code == 201


def test_ek_bilgi_istendi_durumunda_belge_degistirilebilir(client, yetki, dilekce_olustur, db_session, yukleme_dizini):
    dilekce = dilekce_olustur()
    ilk = _yukle(client, yetki, dilekce["id"], tur="ders_icerikleri", ad="eksik_icerik.pdf").json()
    eski_yol = db_session.get(Document, ilk["id"]).dosya_yolu
    _hoca_degerlendir(client, yetki, dilekce, "ek_bilgi", "ek_belge")

    res = _yukle(client, yetki, dilekce["id"], tur="ders_icerikleri", ad="onayli_icerik.pdf", icerik=PDF_2)

    assert res.status_code == 200, res.text
    assert res.json()["id"] == ilk["id"]
    assert res.json()["dosya_adi"] == "onayli_icerik.pdf"
    db_session.expire_all()
    kayit = db_session.get(Document, ilk["id"])
    # Yeni yükleme yeni sürümdür; önceki sürümün dosyası silinmez.
    assert (yukleme_dizini / eski_yol).read_bytes() == PDF
    assert (yukleme_dizini / kayit.dosya_yolu).read_bytes() == PDF_2
    # Belge yüklemek dilekçenin durumunu değiştirmez
    assert db_session.get(Petition, dilekce["id"]).durum is DurumEnum.iade_edildi


def test_inceleniyor_durumunda_yukleme_reddedilir(client, yetki, dilekce_olustur, db_session, yukleme_dizini):
    dilekce = dilekce_olustur()
    ilk = _yukle(client, yetki, dilekce["id"]).json()
    eski_yol = db_session.get(Document, ilk["id"]).dosya_yolu
    _hoca_degerlendir(client, yetki, dilekce, "taslak", "uygun")  # Beklemede -> İnceleniyor

    yeni = _yukle(client, yetki, dilekce["id"], tur="ders_icerikleri")
    degistir = _yukle(client, yetki, dilekce["id"], ad="yeni.pdf")

    assert yeni.status_code == 409
    assert degistir.status_code == 409
    assert "İnceleniyor" in degistir.json()["detail"]
    db_session.expire_all()
    assert db_session.get(Document, ilk["id"]).dosya_yolu == eski_yol
    assert db_session.query(Document).count() == 1
    assert _diskteki_dosyalar(yukleme_dizini) == [yukleme_dizini / eski_yol]


def test_patch_ile_incelemeye_alinan_dilekceye_yuklenemez(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur()
    client.patch(f"/petitions/{dilekce['id']}/status", json={"durum": "İnceleniyor"}, headers=yetki("hoca"))

    assert _yukle(client, yetki, dilekce["id"]).status_code == 409


def test_kesinlesmis_dilekceye_yukleme_reddedilir(client, yetki, dilekce_olustur, db_session, yukleme_dizini):
    dilekce = dilekce_olustur(belgeli=True)
    _hoca_degerlendir(client, yetki, dilekce, "kesinlestir", "uygun", intibak_sinifi=1)
    onceki = sorted(_diskteki_dosyalar(yukleme_dizini))

    res = _yukle(client, yetki, dilekce["id"], ad="sonradan.pdf")

    assert res.status_code == 409
    assert "Onaylandı" in res.json()["detail"]
    assert sorted(_diskteki_dosyalar(yukleme_dizini)) == onceki


@pytest.mark.parametrize("durum", [
    DurumEnum.inceleniyor,
    DurumEnum.komisyon_tamamlandi,
    DurumEnum.onaylandi,
    DurumEnum.kismen_onaylandi,
    DurumEnum.reddedildi,
    DurumEnum.arsivlendi,
])
def test_uygun_olmayan_durumlarda_yukleme_reddedilir(client, yetki, dilekce_olustur, db_session, yukleme_dizini, durum):
    dilekce = dilekce_olustur()
    db_session.get(Petition, dilekce["id"]).durum = durum
    db_session.commit()

    res = _yukle(client, yetki, dilekce["id"])

    assert res.status_code == 409
    assert db_session.query(Document).count() == 0
    assert _diskteki_dosyalar(yukleme_dizini) == []


@pytest.mark.parametrize("durum", [DurumEnum.beklemede, DurumEnum.iade_edildi])
def test_arsivlenmis_dilekceye_yukleme_reddedilir(client, yetki, dilekce_olustur, db_session, yukleme_dizini, durum):
    """arsivlendi bayrağı, durum yüklemeye uygun olsa bile yüklemeyi engeller."""
    dilekce = dilekce_olustur()
    kayit = db_session.get(Petition, dilekce["id"])
    kayit.durum = durum
    kayit.arsivlendi = True
    db_session.commit()

    res = _yukle(client, yetki, dilekce["id"])

    assert res.status_code == 409
    assert "Arşivlenmiş" in res.json()["detail"]
    assert _diskteki_dosyalar(yukleme_dizini) == []


# ── Listeleme ─────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("rol", ["ogrenci", "hoca", "ogrenci_isleri"])
def test_yetkili_roller_belgeleri_listeler(client, yetki, dilekce_olustur, yukleme_dizini, rol):
    dilekce = dilekce_olustur()
    _yukle(client, yetki, dilekce["id"])
    _yukle(client, yetki, dilekce["id"], tur="ders_icerikleri", ad="icerik.pdf")

    res = client.get(f"/petitions/{dilekce['id']}/documents", headers=yetki(rol))

    assert res.status_code == 200
    assert sorted(b["tur"] for b in res.json()) == ["ders_icerikleri", "transkript"]
    for belge in res.json():
        assert set(belge) == {"id", "petition_id", "tur", "dosya_adi", "yuklenme_tarihi", "indirme_url"}
    assert "petitions/" not in res.text.replace("/petitions/", "")  # göreli disk yolu da sızmamalı
    assert str(yukleme_dizini) not in res.text


def test_baska_ogrencinin_belgeleri_listelenemez(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur()
    _yukle(client, yetki, dilekce["id"])

    assert client.get(f"/petitions/{dilekce['id']}/documents", headers=yetki("ogrenci2")).status_code == 403


def test_listeleme_olmayan_dilekce_404_ve_token_yok_401(client, yetki):
    assert client.get("/petitions/99999/documents", headers=yetki("hoca")).status_code == 404
    assert client.get("/petitions/99999/documents").status_code == 401


def test_belgesi_olmayan_dilekce_bos_liste_doner(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur()

    assert client.get(f"/petitions/{dilekce['id']}/documents", headers=yetki("hoca")).json() == []


# ── İndirme ───────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("rol", ["ogrenci", "hoca", "ogrenci_isleri"])
def test_yetkili_roller_belgeyi_indirir(client, yetki, dilekce_olustur, rol):
    dilekce = dilekce_olustur()
    belge = _yukle(client, yetki, dilekce["id"], ad="Çağrı Transkript.pdf").json()

    res = client.get(belge["indirme_url"], headers=yetki(rol))

    assert res.status_code == 200
    assert res.content == PDF
    assert res.headers["content-type"] == "application/pdf"
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["content-disposition"].startswith("attachment")
    assert "%C3%87a%C4%9Fr%C4%B1%20Transkript.pdf" in res.headers["content-disposition"]


def test_baska_ogrenci_belgeyi_indiremez(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur()
    belge = _yukle(client, yetki, dilekce["id"]).json()

    assert client.get(belge["indirme_url"], headers=yetki("ogrenci2")).status_code == 403
    assert client.get(belge["indirme_url"]).status_code == 401


def test_baska_dilekceye_ait_belge_bu_dilekce_uzerinden_indirilemez(client, yetki, dilekce_olustur):
    """ogrenci2, kendi dilekçesinin ID'siyle ogrenci'nin belgesine ulaşamaz."""
    hedef = dilekce_olustur()
    belge = _yukle(client, yetki, hedef["id"]).json()
    kendi = dilekce_olustur(ogrenci="ogrenci2")

    res = client.get(f"/petitions/{kendi['id']}/documents/{belge['id']}/download", headers=yetki("ogrenci2"))
    personel = client.get(f"/petitions/{kendi['id']}/documents/{belge['id']}/download", headers=yetki("hoca"))

    assert res.status_code == 404
    assert personel.status_code == 404


def test_olmayan_belge_404(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur()

    assert client.get(f"/petitions/{dilekce['id']}/documents/99999/download", headers=yetki("hoca")).status_code == 404
    assert client.get("/petitions/99999/documents/1/download", headers=yetki("hoca")).status_code == 404


def test_diskte_olmayan_dosya_404(client, yetki, dilekce_olustur, db_session, yukleme_dizini):
    dilekce = dilekce_olustur()
    belge = _yukle(client, yetki, dilekce["id"]).json()
    (yukleme_dizini / db_session.get(Document, belge["id"]).dosya_yolu).unlink()

    res = client.get(belge["indirme_url"], headers=yetki("hoca"))

    assert res.status_code == 404
    assert str(yukleme_dizini) not in res.text


@pytest.mark.parametrize("bozuk_yol", ["../../conftest.py", "/etc/passwd", "C:/Windows/win.ini", "petitions/../../x.pdf"])
def test_yukleme_klasoru_disindaki_yol_indirilemez(client, yetki, dilekce_olustur, db_session, tmp_path, bozuk_yol):
    (tmp_path / "x.pdf").write_bytes(PDF)  # UPLOAD_DIR'ın hemen dışında gerçek bir dosya
    dilekce = dilekce_olustur()
    belge = _yukle(client, yetki, dilekce["id"]).json()
    db_session.get(Document, belge["id"]).dosya_yolu = bozuk_yol
    db_session.commit()

    assert client.get(belge["indirme_url"], headers=yetki("hoca")).status_code == 404


# ── Aynı türde belgeyi değiştirme ─────────────────────────────────────────────

def test_ayni_turde_belge_yuklemek_yeni_surum_ekler(client, yetki, dilekce_olustur, db_session, yukleme_dizini):
    # Önceden: yeni dosya eskisinin yerine geçer ve eski dosya silinirdi. Şimdi: yeni sürüm eklenir, eski
    # sürümün dosyası ve kaydı saklanır, belge (ve indirme) güncel sürümü gösterir.
    dilekce = dilekce_olustur()
    ilk = _yukle(client, yetki, dilekce["id"], ad="eski.pdf").json()
    diger = _yukle(client, yetki, dilekce["id"], tur="ders_icerikleri", ad="icerik.pdf").json()
    eski_yol = db_session.get(Document, ilk["id"]).dosya_yolu
    diger_yol = db_session.get(Document, diger["id"]).dosya_yolu

    res = _yukle(client, yetki, dilekce["id"], ad="yeni.pdf", icerik=PDF_2)

    assert res.status_code == 200, res.text
    assert res.json()["id"] == ilk["id"]  # aynı belge kaydı
    assert res.json()["dosya_adi"] == "yeni.pdf"
    db_session.expire_all()
    kayit = db_session.get(Document, ilk["id"])
    assert kayit.dosya_yolu != eski_yol
    assert db_session.query(Document).filter_by(petition_id=dilekce["id"], tur=DosyaTurEnum.transkript).count() == 1
    # Eski sürümün dosyası, yeni sürüm ve diğer türdeki belge yerinde
    assert (yukleme_dizini / eski_yol).read_bytes() == PDF
    assert (yukleme_dizini / kayit.dosya_yolu).read_bytes() == PDF_2
    assert (yukleme_dizini / diger_yol).read_bytes() == PDF
    assert len(_diskteki_dosyalar(yukleme_dizini)) == 3
    assert [(s.surum_no, s.dosya_yolu) for s in _surumler(db_session, ilk["id"])] == [
        (1, eski_yol), (2, kayit.dosya_yolu)]
    indirilen = client.get(res.json()["indirme_url"], headers=yetki("hoca"))
    assert indirilen.content == PDF_2
    assert indirilen.headers["content-type"] == "application/pdf"


def test_gecersiz_yeni_dosya_eski_belgeyi_bozmaz(client, yetki, dilekce_olustur, db_session, yukleme_dizini):
    dilekce = dilekce_olustur()
    ilk = _yukle(client, yetki, dilekce["id"]).json()
    eski_yol = db_session.get(Document, ilk["id"]).dosya_yolu

    res = _yukle(client, yetki, dilekce["id"], ad="sahte.pdf", icerik=b"bozuk")

    assert res.status_code == 415
    db_session.expire_all()
    assert db_session.get(Document, ilk["id"]).dosya_yolu == eski_yol
    assert _diskteki_dosyalar(yukleme_dizini) == [yukleme_dizini / eski_yol]


def test_baska_ogrenci_ayni_turdeki_belgeyi_degistiremez(client, yetki, dilekce_olustur, db_session, yukleme_dizini):
    dilekce = dilekce_olustur()
    ilk = _yukle(client, yetki, dilekce["id"]).json()
    eski_yol = db_session.get(Document, ilk["id"]).dosya_yolu

    res = _yukle(client, yetki, dilekce["id"], ad="degistir.pdf", rol="ogrenci2")

    assert res.status_code == 403
    db_session.expire_all()
    kayit = db_session.get(Document, ilk["id"])
    assert (kayit.dosya_adi, kayit.dosya_yolu) == ("transkript.pdf", eski_yol)
    assert _diskteki_dosyalar(yukleme_dizini) == [yukleme_dizini / eski_yol]


def test_degistirme_diger_dilekcenin_belgesine_dokunmaz(client, yetki, dilekce_olustur, db_session, yukleme_dizini):
    birinci = dilekce_olustur()
    ikinci = dilekce_olustur(ogrenci="ogrenci2")
    _yukle(client, yetki, birinci["id"])
    baska = _yukle(client, yetki, ikinci["id"], rol="ogrenci2").json()
    baska_yol = db_session.get(Document, baska["id"]).dosya_yolu

    res = _yukle(client, yetki, birinci["id"], ad="yeni.pdf")

    assert res.status_code == 200
    db_session.expire_all()
    assert db_session.get(Document, baska["id"]).dosya_yolu == baska_yol
    assert (yukleme_dizini / baska_yol).read_bytes() == PDF


def test_eski_verideki_coklu_kayitta_degistirme_yapilmaz(client, yetki, dilekce_olustur, db_session, yukleme_dizini):
    """Aynı türden birden fazla kayıt varsa hiçbir kayıt veya dosya silinmez."""
    dilekce = dilekce_olustur()
    for i in range(2):
        db_session.add(Document(petition_id=dilekce["id"], tur=DosyaTurEnum.transkript,
                                dosya_adi=f"eski{i}.pdf", dosya_yolu=f"petitions/{dilekce['id']}/eski{i}.pdf"))
    db_session.commit()

    res = _yukle(client, yetki, dilekce["id"])

    assert res.status_code == 409
    assert db_session.query(Document).count() == 2
    assert _diskteki_dosyalar(yukleme_dizini) == []


# ── Dosya sistemi ve veritabanı tutarlılığı ───────────────────────────────────

def _bozuk_commit():
    raise OperationalError("INSERT INTO documents ...", {}, Exception("GIZLI_HAM_VERITABANI_MESAJI"))


def test_yeni_belgede_commit_hatasi_dosyayi_temizler(client, yetki, dilekce_olustur, db_session, yukleme_dizini, monkeypatch):
    dilekce = dilekce_olustur()
    yetki_basligi = yetki("ogrenci")

    # context(): yalnızca commit yaması geri alınır (autouse UPLOAD_DIR ayarı korunur)
    with monkeypatch.context() as m:
        m.setattr(db_session, "commit", _bozuk_commit)
        res = client.post(f"/petitions/{dilekce['id']}/documents", data={"tur": "transkript"},
                          files={"dosya": ("t.pdf", PDF, "application/pdf")}, headers=yetki_basligi)

    assert res.status_code == 500
    assert "GIZLI_HAM_VERITABANI_MESAJI" not in res.text
    assert db_session.query(Document).count() == 0
    assert _diskteki_dosyalar(yukleme_dizini) == []


def test_degistirmede_commit_hatasi_eski_dosyayi_korur(client, yetki, dilekce_olustur, db_session, yukleme_dizini, monkeypatch):
    dilekce = dilekce_olustur()
    ilk = _yukle(client, yetki, dilekce["id"]).json()
    eski_yol = db_session.get(Document, ilk["id"]).dosya_yolu
    yetki_basligi = yetki("ogrenci")

    with monkeypatch.context() as m:
        m.setattr(db_session, "commit", _bozuk_commit)
        res = client.post(f"/petitions/{dilekce['id']}/documents", data={"tur": "transkript"},
                          files={"dosya": ("yeni.pdf", PDF_2, "application/pdf")}, headers=yetki_basligi)

    assert res.status_code == 500
    db_session.expire_all()
    kayit = db_session.get(Document, ilk["id"])
    assert (kayit.dosya_adi, kayit.dosya_yolu) == ("transkript.pdf", eski_yol)
    assert [s.surum_no for s in _surumler(db_session, ilk["id"])] == [1]  # yarım sürüm kaydı kalmaz
    # Eski dosya silinmedi, yarım kalan yeni dosya temizlendi
    assert _diskteki_dosyalar(yukleme_dizini) == [yukleme_dizini / eski_yol]
    assert client.get(ilk["indirme_url"], headers=yetki("hoca")).content == PDF


# ── UPLOAD_DIR çözümleme ──────────────────────────────────────────────────────

from app.core.dosyalar import PROJE_KOKU, yukleme_dizini  # noqa: E402


@pytest.mark.parametrize("deger", [None, "", "   "])
def test_upload_dir_verilmezse_proje_kokundeki_uploads(monkeypatch, tmp_path, deger):
    if deger is None:
        monkeypatch.delenv("UPLOAD_DIR", raising=False)
    else:
        monkeypatch.setenv("UPLOAD_DIR", deger)
    monkeypatch.chdir(tmp_path)  # çalışma klasörü proje kökünden farklı

    assert yukleme_dizini() == (PROJE_KOKU / "uploads").resolve()


@pytest.mark.parametrize("deger", ["./uploads", "uploads", "veri/belgeler"])
def test_goreli_upload_dir_calisma_klasorune_degil_proje_kokune_gore_cozulur(monkeypatch, tmp_path, deger):
    monkeypatch.setenv("UPLOAD_DIR", deger)
    monkeypatch.chdir(tmp_path)

    sonuc = yukleme_dizini()

    assert sonuc == (PROJE_KOKU / deger).resolve()
    assert not sonuc.is_relative_to(tmp_path.resolve())


def test_mutlak_upload_dir_aynen_korunur(monkeypatch, tmp_path):
    hedef = tmp_path / "baska_disk" / "belgeler"
    monkeypatch.setenv("UPLOAD_DIR", str(hedef))
    monkeypatch.chdir(PROJE_KOKU)

    assert yukleme_dizini() == hedef.resolve()


def test_calisma_klasoru_degisse_de_yukleme_ve_indirme_ayni_klasoru_kullanir(
    client, yetki, dilekce_olustur, db_session, yukleme_dizini, monkeypatch, tmp_path
):
    dilekce = dilekce_olustur()
    monkeypatch.chdir(tmp_path)  # uygulama başka klasörden çalıştırılmış gibi
    belge = _yukle(client, yetki, dilekce["id"]).json()
    kayit = db_session.get(Document, belge["id"])

    assert (yukleme_dizini / kayit.dosya_yolu).read_bytes() == PDF
    assert client.get(belge["indirme_url"], headers=yetki("hoca")).content == PDF


# ── Belge sürümleri (document_versions) ───────────────────────────────────────
import hashlib  # noqa: E402

from app.core import belge_servis  # noqa: E402
from app.models import User  # noqa: E402


def test_ilk_yukleme_surum_1_kaydi_olusturur(client, yetki, dilekce_olustur, db_session):
    dilekce = dilekce_olustur()

    belge = _yukle(client, yetki, dilekce["id"]).json()

    ogrenci = db_session.query(User).filter_by(email="ogrenci@ksu.edu.tr").one()
    kayit = db_session.get(Document, belge["id"])
    [surum] = _surumler(db_session, belge["id"])
    assert (surum.surum_no, surum.dosya_adi, surum.dosya_yolu) == (1, "transkript.pdf", kayit.dosya_yolu)
    assert surum.sha256 == hashlib.sha256(PDF).hexdigest()
    assert surum.boyut_bayt == len(PDF)
    assert surum.yukleyen_id == ogrenci.id
    assert kayit.yuklenme_tarihi == surum.yuklenme_tarihi


def test_her_yukleme_kendi_ozetiyle_yeni_surum_olur(client, yetki, dilekce_olustur, db_session, yukleme_dizini):
    dilekce = dilekce_olustur()
    belge = _yukle(client, yetki, dilekce["id"]).json()
    _yukle(client, yetki, dilekce["id"], icerik=PDF_2)
    _yukle(client, yetki, dilekce["id"])  # aynı içerik yeniden yüklense de yeni sürümdür

    surumler = _surumler(db_session, belge["id"])
    assert [s.surum_no for s in surumler] == [1, 2, 3]
    assert [s.sha256 for s in surumler] == [hashlib.sha256(x).hexdigest() for x in (PDF, PDF_2, PDF)]
    assert len({s.dosya_yolu for s in surumler}) == 3
    assert all((yukleme_dizini / s.dosya_yolu).is_file() for s in surumler)
    db_session.expire_all()
    assert db_session.get(Document, belge["id"]).dosya_yolu == surumler[-1].dosya_yolu


def test_onceden_yuklenmis_resim_dogru_turle_indirilir(client, yetki, dilekce_olustur, db_session, yukleme_dizini):
    # JPG/PNG artık yüklenemez, ama eski kayıtların dosyaları silinmez ve indirilebilir kalır.
    dilekce = dilekce_olustur()
    yol = f"petitions/{dilekce['id']}/eski_tarama.png"
    (yukleme_dizini / yol).parent.mkdir(parents=True, exist_ok=True)
    (yukleme_dizini / yol).write_bytes(PNG)
    belge = Document(petition_id=dilekce["id"], tur=DosyaTurEnum.transkript, dosya_adi="tarama.png", dosya_yolu=yol)
    db_session.add(belge)
    db_session.commit()

    res = client.get(f"/petitions/{dilekce['id']}/documents/{belge.id}/download", headers=yetki("hoca"))

    assert res.status_code == 200
    assert res.content == PNG
    assert res.headers["content-type"] == "image/png"


def _cakisan_surum_ekle(monkeypatch, cakisma_sayisi):
    """belge_surumu_ekle ilk `cakisma_sayisi` çağrıda sürüm çakışması verir, sonra gerçek fonksiyonu çağırır."""
    gercek = belge_servis.belge_surumu_ekle
    cagrilar = []

    def sahte(*args, **kwargs):
        cagrilar.append(1)
        if len(cagrilar) <= cakisma_sayisi:
            raise belge_servis.BelgeSurumuCakismasi("test: sürüm numarası alındı")
        return gercek(*args, **kwargs)

    monkeypatch.setattr(belge_servis, "belge_surumu_ekle", sahte)
    return cagrilar


def test_surum_cakismasinda_bir_kez_yeniden_denenir(client, yetki, dilekce_olustur, db_session, monkeypatch):
    dilekce = dilekce_olustur()
    cagrilar = _cakisan_surum_ekle(monkeypatch, cakisma_sayisi=1)

    res = _yukle(client, yetki, dilekce["id"])

    assert res.status_code == 201, res.text
    assert len(cagrilar) == 2
    assert [s.surum_no for s in _surumler(db_session, res.json()["id"])] == [1]


def test_yeni_belgede_surum_cakismasi_surerse_409_ve_dosya_temizlenir(
    client, yetki, dilekce_olustur, db_session, yukleme_dizini, monkeypatch
):
    dilekce = dilekce_olustur()
    cagrilar = _cakisan_surum_ekle(monkeypatch, cakisma_sayisi=2)

    res = _yukle(client, yetki, dilekce["id"])

    assert res.status_code == 409
    assert "eşzamanlı" in res.json()["detail"]
    assert len(cagrilar) == 2  # bir kez yeniden denendi, üçüncü deneme yok
    assert db_session.query(Document).count() == 0
    assert db_session.query(DocumentVersion).count() == 0
    assert _diskteki_dosyalar(yukleme_dizini) == []


def test_degistirmede_surum_cakismasi_surerse_409_ve_eski_surum_korunur(
    client, yetki, dilekce_olustur, db_session, yukleme_dizini, monkeypatch
):
    dilekce = dilekce_olustur()
    ilk = _yukle(client, yetki, dilekce["id"]).json()
    eski_yol = db_session.get(Document, ilk["id"]).dosya_yolu
    _cakisan_surum_ekle(monkeypatch, cakisma_sayisi=2)

    res = _yukle(client, yetki, dilekce["id"], ad="yeni.pdf", icerik=PDF_2)

    assert res.status_code == 409
    db_session.expire_all()
    assert (db_session.get(Document, ilk["id"]).dosya_adi, db_session.get(Document, ilk["id"]).dosya_yolu) == (
        "transkript.pdf", eski_yol)
    assert [s.surum_no for s in _surumler(db_session, ilk["id"])] == [1]
    assert _diskteki_dosyalar(yukleme_dizini) == [yukleme_dizini / eski_yol]
