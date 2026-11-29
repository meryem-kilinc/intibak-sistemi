"""
POST /petitions/{id}/arsiv testleri.

İzole in-memory SQLite veritabanı ve her test için ayrı geçici yükleme klasörü kullanılır (bkz. conftest.py).
"""

from datetime import datetime

import pytest
from sqlalchemy.exc import OperationalError

from app.models import Document, DurumEnum, Petition, User

PDF = b"%PDF-1.4\n%%EOF\n"


def _arsivle(client, yetki, dilekce_id, rol="ogrenci_isleri"):
    return client.post(f"/petitions/{dilekce_id}/arsiv", headers=yetki(rol) if rol else {})


def _kullanici_id(db_session, email):
    return db_session.query(User).filter(User.email == email).one().id


@pytest.fixture()
def kesin_dilekce(client, yetki, dilekce_olustur):
    """Belgeleri yüklenmiş ve değerlendirmesi kesinleşmiş (Kısmen Onaylandı) dilekçe."""

    def _olustur():
        dilekce = dilekce_olustur(ders_sayisi=2, belgeli=True)
        res = client.put(
            f"/petitions/{dilekce['id']}/degerlendirme",
            json={"islem": "kesinlestir", "intibak_sinifi": 2, "dersler": [
                {"ders_id": dilekce["dersler"][0]["id"], "karar": "uygun"},
                {"ders_id": dilekce["dersler"][1]["id"], "karar": "uygun_degil", "gerekce": "İçerik örtüşmüyor."},
            ]},
            headers=yetki("hoca"),
        )
        assert res.status_code == 200, res.text
        return res.json()

    return _olustur


# ── Başarılı arşivleme ────────────────────────────────────────────────────────

def test_ogrenci_isleri_arsivleyebilir(client, yetki, kesin_dilekce, db_session):
    dilekce = kesin_dilekce()
    once = datetime.utcnow()

    res = _arsivle(client, yetki, dilekce["id"])

    assert res.status_code == 200, res.text
    govde = res.json()
    assert govde["id"] == dilekce["id"]
    assert govde["arsivlendi"] is True
    assert govde["arsivleyen_id"] == _kullanici_id(db_session, "oidb@ksu.edu.tr")
    assert govde["arsivlenme_tarihi"] is not None
    assert "dosya_yolu" not in res.text
    assert "sifre" not in res.text

    db_session.expire_all()
    kayit = db_session.get(Petition, dilekce["id"])
    assert kayit.arsivlendi is True
    assert kayit.arsivlenme_tarihi >= once


def test_arsivleyen_id_jwt_kullanicisidir(client, yetki, kesin_dilekce, db_session):
    dilekce = kesin_dilekce()

    _arsivle(client, yetki, dilekce["id"])

    db_session.expire_all()
    kayit = db_session.get(Petition, dilekce["id"])
    assert kayit.arsivleyen_id == _kullanici_id(db_session, "oidb@ksu.edu.tr")
    assert kayit.arsivleyen_id != kayit.degerlendiren_id  # değerlendiren hoca bilgisi korunur
    assert kayit.degerlendiren_id == _kullanici_id(db_session, "hoca@ksu.edu.tr")


def test_istek_govdesindeki_arsivleyen_dikkate_alinmaz(client, yetki, kesin_dilekce, db_session):
    dilekce = kesin_dilekce()

    res = client.post(
        f"/petitions/{dilekce['id']}/arsiv",
        json={"arsivleyen_id": dilekce["ogrenci_id"], "arsivlenme_tarihi": "2000-01-01T00:00:00"},
        headers=yetki("ogrenci_isleri"),
    )

    assert res.status_code == 200
    assert res.json()["arsivleyen_id"] == _kullanici_id(db_session, "oidb@ksu.edu.tr")
    assert not res.json()["arsivlenme_tarihi"].startswith("2000")


def test_arsivlenme_tarihi_kaydedilir(client, yetki, kesin_dilekce, db_session):
    dilekce = kesin_dilekce()
    once = datetime.utcnow()

    _arsivle(client, yetki, dilekce["id"])

    db_session.expire_all()
    tarih = db_session.get(Petition, dilekce["id"]).arsivlenme_tarihi
    assert once <= tarih <= datetime.utcnow()


def test_nihai_karar_durumu_ve_degerlendirme_degismez(client, yetki, kesin_dilekce, db_session):
    dilekce = kesin_dilekce()
    db_session.expire_all()
    onceki = db_session.get(Petition, dilekce["id"])
    beklenen = (onceki.durum, onceki.degerlendirme_durumu, onceki.degerlendirme_tarihi,
                onceki.intibak_sinifi, sorted((d.id, d.karar, d.gerekce) for d in onceki.dersler))

    res = _arsivle(client, yetki, dilekce["id"])

    assert res.json()["durum"] == "Kısmen Onaylandı"
    db_session.expire_all()
    kayit = db_session.get(Petition, dilekce["id"])
    assert kayit.durum is DurumEnum.kismen_onaylandi
    assert kayit.durum is not DurumEnum.arsivlendi
    assert (kayit.durum, kayit.degerlendirme_durumu, kayit.degerlendirme_tarihi,
            kayit.intibak_sinifi, sorted((d.id, d.karar, d.gerekce) for d in kayit.dersler)) == beklenen


# ── Yetki ve hata durumları ───────────────────────────────────────────────────

@pytest.mark.parametrize("rol", ["ogrenci", "hoca"])
def test_ogrenci_ve_hoca_arsivleyemez(client, yetki, kesin_dilekce, db_session, rol):
    dilekce = kesin_dilekce()

    res = _arsivle(client, yetki, dilekce["id"], rol=rol)

    assert res.status_code == 403
    db_session.expire_all()
    kayit = db_session.get(Petition, dilekce["id"])
    assert (kayit.arsivlendi, kayit.arsivlenme_tarihi, kayit.arsivleyen_id) == (False, None, None)


def test_token_olmadan_arsivlenemez(client, yetki, kesin_dilekce, db_session):
    dilekce = kesin_dilekce()

    assert _arsivle(client, yetki, dilekce["id"], rol=None).status_code == 401
    db_session.expire_all()
    assert db_session.get(Petition, dilekce["id"]).arsivlendi is False


def test_olmayan_dilekce_404(client, yetki):
    assert _arsivle(client, yetki, 99999).status_code == 404


@pytest.mark.parametrize("hazirlik", ["beklemede", "taslak", "ek_bilgi"])
def test_kesinlestirilmemis_dilekce_arsivlenemez(client, yetki, dilekce_olustur, db_session, hazirlik):
    dilekce = dilekce_olustur()
    if hazirlik != "beklemede":
        client.put(
            f"/petitions/{dilekce['id']}/degerlendirme",
            json={"islem": hazirlik, "dersler": [
                {"ders_id": dilekce["dersler"][0]["id"], "karar": "ek_belge", "gerekce": "Belge gerekli."}]},
            headers=yetki("hoca"),
        )

    res = _arsivle(client, yetki, dilekce["id"])

    assert res.status_code == 409
    assert "kesinleşmiş" in res.json()["detail"]
    db_session.expire_all()
    kayit = db_session.get(Petition, dilekce["id"])
    assert (kayit.arsivlendi, kayit.arsivlenme_tarihi, kayit.arsivleyen_id) == (False, None, None)


def test_onaylandi_durumu_olsa_bile_kesin_olmayan_dilekce_arsivlenemez(client, yetki, dilekce_olustur, db_session):
    """Kural durum alanına değil, degerlendirme_durumu='kesin' bilgisine dayanır."""
    dilekce = dilekce_olustur()
    db_session.get(Petition, dilekce["id"]).durum = DurumEnum.onaylandi
    db_session.commit()

    assert _arsivle(client, yetki, dilekce["id"]).status_code == 409


def test_arsivlenmis_dilekce_tekrar_arsivlenemez(client, yetki, kesin_dilekce, db_session):
    dilekce = kesin_dilekce()
    ilk = _arsivle(client, yetki, dilekce["id"]).json()

    res = _arsivle(client, yetki, dilekce["id"])

    assert res.status_code == 409
    assert "zaten arşivlenmiş" in res.json()["detail"]
    db_session.expire_all()
    kayit = db_session.get(Petition, dilekce["id"])
    # İlk arşivleme bilgileri değişmez
    assert kayit.arsivlenme_tarihi.isoformat() == ilk["arsivlenme_tarihi"]
    assert kayit.arsivleyen_id == ilk["arsivleyen_id"]


def test_veritabani_hatasinda_rollback_ve_ham_mesaj_gizlenir(client, yetki, kesin_dilekce, db_session, monkeypatch):
    dilekce = kesin_dilekce()
    yetki_basligi = yetki("ogrenci_isleri")

    def bozuk_commit():
        raise OperationalError("UPDATE petitions SET arsivlendi ...", {}, Exception("GIZLI_HAM_VERITABANI_MESAJI"))

    with monkeypatch.context() as m:
        m.setattr(db_session, "commit", bozuk_commit)
        res = client.post(f"/petitions/{dilekce['id']}/arsiv", headers=yetki_basligi)

    assert res.status_code == 500
    assert "GIZLI_HAM_VERITABANI_MESAJI" not in res.text
    assert "UPDATE" not in res.text
    db_session.expire_all()
    kayit = db_session.get(Petition, dilekce["id"])
    assert (kayit.arsivlendi, kayit.arsivlenme_tarihi, kayit.arsivleyen_id) == (False, None, None)


# ── Belgeler ve diğer API'lerle uyum ──────────────────────────────────────────

def test_arsivlenen_dilekcenin_belgeleri_korunur(client, yetki, kesin_dilekce, db_session, yukleme_dizini):
    dilekce = kesin_dilekce()
    belgeler_once = sorted((b.id, b.dosya_yolu) for b in db_session.query(Document).filter_by(petition_id=dilekce["id"]))

    _arsivle(client, yetki, dilekce["id"])

    db_session.expire_all()
    belgeler_sonra = sorted((b.id, b.dosya_yolu) for b in db_session.query(Document).filter_by(petition_id=dilekce["id"]))
    assert belgeler_sonra == belgeler_once and len(belgeler_sonra) == 2
    for _, yol in belgeler_sonra:
        assert (yukleme_dizini / yol).is_file()
    # Belgeler listelenebilir ve indirilebilir
    liste = client.get(f"/petitions/{dilekce['id']}/documents", headers=yetki("ogrenci_isleri")).json()
    assert len(liste) == 2
    for belge in liste:
        assert client.get(belge["indirme_url"], headers=yetki("ogrenci_isleri")).content == PDF


@pytest.mark.parametrize("tur", ["transkript", "ders_icerikleri"])
def test_arsivlenen_dilekceye_belge_yuklenemez(client, yetki, kesin_dilekce, db_session, yukleme_dizini, tur):
    dilekce = kesin_dilekce()
    _arsivle(client, yetki, dilekce["id"])
    dosyalar_once = sorted(p for p in yukleme_dizini.rglob("*") if p.is_file())

    res = client.post(
        f"/petitions/{dilekce['id']}/documents",
        data={"tur": tur},
        files={"dosya": ("yeni.pdf", PDF, "application/pdf")},
        headers=yetki("ogrenci"),
    )

    assert res.status_code == 409
    assert "Arşivlenmiş" in res.json()["detail"]
    assert sorted(p for p in yukleme_dizini.rglob("*") if p.is_file()) == dosyalar_once
    assert db_session.query(Document).filter_by(petition_id=dilekce["id"]).count() == 2


def test_arsivlenen_dilekce_degerlendirilemez_ve_durumu_degistirilemez(client, yetki, kesin_dilekce):
    dilekce = kesin_dilekce()
    _arsivle(client, yetki, dilekce["id"])

    put = client.put(
        f"/petitions/{dilekce['id']}/degerlendirme",
        json={"islem": "taslak", "dersler": []},
        headers=yetki("hoca"),
    )
    patch = client.patch(f"/petitions/{dilekce['id']}/status", json={"durum": "İnceleniyor"}, headers=yetki("hoca"))

    assert put.status_code == 409
    assert patch.status_code == 409


@pytest.mark.parametrize("rol", ["ogrenci", "hoca", "ogrenci_isleri"])
def test_arsivlenen_dilekce_goruntulenebilir(client, yetki, kesin_dilekce, rol):
    dilekce = kesin_dilekce()
    _arsivle(client, yetki, dilekce["id"])

    res = client.get(f"/petitions/{dilekce['id']}", headers=yetki(rol))

    assert res.status_code == 200
    assert res.json()["arsivlendi"] is True
    assert res.json()["durum"] == "Kısmen Onaylandı"


def test_arsivlenmemis_dilekce_yanitinda_arsiv_alanlari_bos(dilekce_olustur):
    dilekce = dilekce_olustur()

    assert (dilekce["arsivlendi"], dilekce["arsivlenme_tarihi"], dilekce["arsivleyen_id"]) == (False, None, None)


# ── Arşivlenmiş dilekçede PATCH /status ───────────────────────────────────────

def _petition_alanlari(db_session, dilekce_id):
    db_session.expire_all()
    p = db_session.get(Petition, dilekce_id)
    return {
        "durum": p.durum, "hoca_notu": p.hoca_notu, "guncelleme_tarihi": p.guncelleme_tarihi,
        "degerlendirme_durumu": p.degerlendirme_durumu, "degerlendirme_tarihi": p.degerlendirme_tarihi,
        "degerlendiren_id": p.degerlendiren_id, "intibak_sinifi": p.intibak_sinifi,
        "arsivlendi": p.arsivlendi, "arsivlenme_tarihi": p.arsivlenme_tarihi, "arsivleyen_id": p.arsivleyen_id,
        "dersler": [(d.id, d.karar, d.gerekce) for d in p.dersler],
    }


def test_arsivlenmis_dilekcede_patch_409_ve_hicbir_alan_degismez(client, yetki, kesin_dilekce, db_session):
    dilekce = kesin_dilekce()
    _arsivle(client, yetki, dilekce["id"])
    onceki = _petition_alanlari(db_session, dilekce["id"])

    res = client.patch(
        f"/petitions/{dilekce['id']}/status",
        json={"durum": "İnceleniyor", "hoca_notu": "Arşivden sonra değiştirme denemesi"},
        headers=yetki("hoca"),
    )

    assert res.status_code == 409
    assert "Arşivlenmiş" in res.json()["detail"]
    assert _petition_alanlari(db_session, dilekce["id"]) == onceki


def test_kesinlesmemis_ama_arsivlenmis_eski_kayitta_patch_409(client, yetki, dilekce_olustur, db_session):
    """Eski veride arsivlendi=True olup değerlendirmesi kesinleşmemiş dilekçe de PATCH ile değiştirilemez."""
    dilekce = dilekce_olustur()
    kayit = db_session.get(Petition, dilekce["id"])
    kayit.arsivlendi = True
    db_session.commit()
    onceki = _petition_alanlari(db_session, dilekce["id"])

    res = client.patch(
        f"/petitions/{dilekce['id']}/status",
        json={"durum": "İnceleniyor", "hoca_notu": "Not"},
        headers=yetki("hoca"),
    )

    assert res.status_code == 409
    assert _petition_alanlari(db_session, dilekce["id"]) == onceki
    assert onceki["durum"] is DurumEnum.beklemede


@pytest.mark.parametrize("rol", ["ogrenci", "ogrenci_isleri"])
def test_arsivlenmis_dilekcede_patch_rol_kontrolu_korunur(client, yetki, kesin_dilekce, rol):
    """Rol kontrolü arşiv kontrolünden önce gelir: hoca olmayan kullanıcı yine 403 alır."""
    dilekce = kesin_dilekce()
    _arsivle(client, yetki, dilekce["id"])

    res = client.patch(f"/petitions/{dilekce['id']}/status", json={"durum": "İnceleniyor"}, headers=yetki(rol))

    assert res.status_code == 403
