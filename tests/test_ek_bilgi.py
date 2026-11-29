"""
Ek Bilgi İste akışı API testleri.

Ek bilgi, PUT /petitions/{id}/degerlendirme ile islem='ek_bilgi' olarak istenir.
Backend durumu iade_edildi olarak saklanır, API yanıtında "Ek Bilgi İstendi" etiketiyle döner.
İzole in-memory SQLite veritabanı kullanılır (bkz. conftest.py).
"""

import pytest
from sqlalchemy import text

from app.models import DurumEnum, Petition

EK_BILGI = "Ek Bilgi İstendi"
GEREKCE = "Onaylı ders içeriği belgesi gerekli."


def _degerlendir(client, yetki, dilekce_id, islem, dersler, rol="hoca", **ek):
    return client.put(
        f"/petitions/{dilekce_id}/degerlendirme",
        json={"islem": islem, "dersler": dersler, **ek},
        headers=yetki(rol),
    )


def _ek_bilgi_iste(client, yetki, dilekce, rol="hoca", **ek):
    dersler = [{"ders_id": d["id"], "karar": "ek_belge", "gerekce": GEREKCE} for d in dilekce["dersler"]]
    return _degerlendir(client, yetki, dilekce["id"], "ek_bilgi", dersler, rol=rol, **ek)


# ── Kayıt ve yanıt ────────────────────────────────────────────────────────────

def test_ek_bilgi_iade_edildi_olarak_kaydedilir(client, yetki, dilekce_olustur, db_session):
    dilekce = dilekce_olustur()

    res = _ek_bilgi_iste(client, yetki, dilekce, hoca_notu="Onaylı ders içeriği eksik.")

    assert res.status_code == 200, res.text
    db_session.expire_all()
    kayit = db_session.get(Petition, dilekce["id"])
    assert kayit.durum is DurumEnum.iade_edildi
    assert kayit.hoca_notu == "Onaylı ders içeriği eksik."
    # Veritabanına enum adı yazılır (PostgreSQL enum tipindeki değer de 'iade_edildi'dir)
    ham = db_session.execute(text("SELECT durum FROM petitions WHERE id = :id"), {"id": dilekce["id"]}).scalar()
    assert ham == "iade_edildi"


def test_api_yanitinda_ek_bilgi_istendi_etiketi_doner(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur()

    res = _ek_bilgi_iste(client, yetki, dilekce)

    assert res.json()["durum"] == EK_BILGI


@pytest.mark.parametrize("deger", ["Ek Bilgi İstendi", "İade Edildi", "Eksik Bilgi", "eksik_bilgi"])
def test_patch_ile_ek_bilgi_istenemez(client, yetki, dilekce_olustur, deger):
    """Ek bilgi kararı yalnızca değerlendirme endpoint'inden verilir; eski 'Eksik Bilgi' değeri de tanınmaz."""
    dilekce = dilekce_olustur()

    res = client.patch(f"/petitions/{dilekce['id']}/status", json={"durum": deger}, headers=yetki("hoca"))

    assert res.status_code == 422


# ── Öğrencinin görüntülemesi ──────────────────────────────────────────────────

def test_ogrenci_ek_bilgi_istenen_dilekcesini_gorur(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur(ders_sayisi=2)
    ek_belge_ders, uygun_ders = dilekce["dersler"]
    _degerlendir(
        client, yetki, dilekce["id"], "ek_bilgi",
        [
            {"ders_id": ek_belge_ders["id"], "karar": "ek_belge", "gerekce": GEREKCE},
            {"ders_id": uygun_ders["id"], "karar": "uygun"},
        ],
        hoca_notu="Transkript onaysız.",
        intibak_sinifi=2,
    )

    detay = client.get(f"/petitions/{dilekce['id']}", headers=yetki("ogrenci"))
    liste = client.get("/petitions/mine", headers=yetki("ogrenci"))

    assert detay.status_code == 200
    govde = detay.json()
    assert govde["durum"] == EK_BILGI
    assert govde["hoca_notu"] == "Transkript onaysız."
    # Öğrenci ne göndereceğini bilmek için ek belge istenen dersi ve gerekçesini görür...
    dersler = {d["id"]: d for d in govde["dersler"]}
    assert dersler[ek_belge_ders["id"]]["karar"] == "ek_belge"
    assert dersler[ek_belge_ders["id"]]["gerekce"] == GEREKCE
    # ...ama taslak hâldeki diğer kararlar ve intibak sınıfı gösterilmez.
    assert dersler[uygun_ders["id"]]["karar"] is None
    assert govde["intibak_sinifi"] is None
    assert liste.status_code == 200
    assert [d["durum"] for d in liste.json()] == [EK_BILGI]
    assert liste.json()[0]["dersler"] == govde["dersler"]


def test_baska_ogrenci_ek_bilgi_istenen_dilekceyi_goremez(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur()
    _ek_bilgi_iste(client, yetki, dilekce)

    res = client.get(f"/petitions/{dilekce['id']}", headers=yetki("ogrenci2"))

    assert res.status_code == 403
    assert client.get("/petitions/mine", headers=yetki("ogrenci2")).json() == []


@pytest.mark.parametrize("rol", ["hoca", "ogrenci_isleri"])
def test_personel_ek_bilgi_istenen_dilekceyi_gorur(client, yetki, dilekce_olustur, rol):
    dilekce = dilekce_olustur()
    _ek_bilgi_iste(client, yetki, dilekce)

    res = client.get(f"/petitions/{dilekce['id']}", headers=yetki(rol))

    assert res.status_code == 200
    assert res.json()["durum"] == EK_BILGI
    assert res.json()["dersler"][0]["karar"] == "ek_belge"


# ── Listeleme filtresi ────────────────────────────────────────────────────────

@pytest.mark.parametrize("filtre", [EK_BILGI, "İade Edildi", "iade_edildi"])
def test_durum_filtresi_ek_bilgi_etiketini_kabul_eder(client, yetki, dilekce_olustur, filtre):
    ek_bilgili = dilekce_olustur()
    bekleyen = dilekce_olustur()
    _ek_bilgi_iste(client, yetki, ek_bilgili)

    res = client.get("/petitions/", params={"durum": filtre}, headers=yetki("hoca"))

    assert res.status_code == 200
    assert [d["id"] for d in res.json()] == [ek_bilgili["id"]]
    assert bekleyen["id"] not in [d["id"] for d in res.json()]


def test_gecersiz_durum_filtresi_422(client, yetki):
    res = client.get("/petitions/", params={"durum": "Eksik Bilgi"}, headers=yetki("hoca"))

    assert res.status_code == 422


# ── Hocanın değerlendirmeye devam etmesi ve yetkiler ──────────────────────────

@pytest.mark.parametrize("karar, sonuc", [("uygun", "Onaylandı"), ("uygun_degil", "Reddedildi")])
def test_hoca_ek_bilgiden_sonra_kesinlestirebilir(client, yetki, dilekce_olustur, karar, sonuc):
    dilekce = dilekce_olustur(belgeli=True)
    _ek_bilgi_iste(client, yetki, dilekce)

    res = _degerlendir(
        client, yetki, dilekce["id"], "kesinlestir",
        [{"ders_id": dilekce["dersler"][0]["id"], "karar": karar, "gerekce": "Belge incelendi."}],
        intibak_sinifi=1,
    )

    assert res.status_code == 200, res.text
    assert res.json()["durum"] == sonuc


def test_yeni_dilekce_beklemede_olarak_doner(dilekce_olustur):
    assert dilekce_olustur()["durum"] == "Beklemede"


@pytest.mark.parametrize("rol", ["ogrenci", "ogrenci_isleri"])
def test_hoca_disindaki_roller_ek_bilgi_isteyemez(client, yetki, dilekce_olustur, rol):
    dilekce = dilekce_olustur()

    res = _ek_bilgi_iste(client, yetki, dilekce, rol=rol)

    assert res.status_code == 403


def test_token_olmadan_ek_bilgi_istenemez(client, dilekce_olustur):
    dilekce = dilekce_olustur()

    res = client.put(
        f"/petitions/{dilekce['id']}/degerlendirme",
        json={"islem": "ek_bilgi", "dersler": []},
    )

    assert res.status_code == 401
