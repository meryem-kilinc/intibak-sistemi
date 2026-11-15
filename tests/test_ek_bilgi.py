"""
Ek Bilgi İste akışı API testleri.

Backend durumu iade_edildi olarak saklanır, API yanıtında "Ek Bilgi İstendi" etiketiyle döner.
İzole in-memory SQLite veritabanı kullanılır (bkz. conftest.py).
"""

import pytest
from sqlalchemy import text

from app.models import DurumEnum, Petition

EK_BILGI = "Ek Bilgi İstendi"


def _durum_guncelle(client, yetki, dilekce_id, durum, rol="hoca", **ek):
    return client.patch(
        f"/petitions/{dilekce_id}/status",
        json={"durum": durum, **ek},
        headers=yetki(rol),
    )


# ── Kayıt ve yanıt ────────────────────────────────────────────────────────────

def test_ek_bilgi_iade_edildi_olarak_kaydedilir(client, yetki, dilekce_olustur, db_session):
    dilekce = dilekce_olustur()

    res = _durum_guncelle(client, yetki, dilekce["id"], EK_BILGI, hoca_notu="Onaylı ders içeriği eksik.")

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

    res = _durum_guncelle(client, yetki, dilekce["id"], EK_BILGI)

    assert res.json()["durum"] == EK_BILGI


def test_enum_degeriyle_de_ek_bilgi_istenebilir(client, yetki, dilekce_olustur):
    """Geriye dönük uyumluluk: 'İade Edildi' değeri de kabul edilir, yanıt yine frontend etiketidir."""
    dilekce = dilekce_olustur()

    res = _durum_guncelle(client, yetki, dilekce["id"], "İade Edildi")

    assert res.status_code == 200
    assert res.json()["durum"] == EK_BILGI


@pytest.mark.parametrize("eski_deger", ["Eksik Bilgi", "eksik_bilgi"])
def test_eski_eksik_bilgi_degeri_reddedilir(client, yetki, dilekce_olustur, eski_deger):
    dilekce = dilekce_olustur()

    res = _durum_guncelle(client, yetki, dilekce["id"], eski_deger)

    assert res.status_code == 422


# ── Öğrencinin görüntülemesi ──────────────────────────────────────────────────

def test_ogrenci_ek_bilgi_istenen_dilekcesini_gorur(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur()
    _durum_guncelle(client, yetki, dilekce["id"], EK_BILGI, hoca_notu="Transkript onaysız.")

    detay = client.get(f"/petitions/{dilekce['id']}", headers=yetki("ogrenci"))
    liste = client.get("/petitions/mine", headers=yetki("ogrenci"))

    assert detay.status_code == 200
    assert detay.json()["durum"] == EK_BILGI
    assert detay.json()["hoca_notu"] == "Transkript onaysız."
    assert liste.status_code == 200
    assert [d["durum"] for d in liste.json()] == [EK_BILGI]


def test_baska_ogrenci_ek_bilgi_istenen_dilekceyi_goremez(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur()
    _durum_guncelle(client, yetki, dilekce["id"], EK_BILGI)

    res = client.get(f"/petitions/{dilekce['id']}", headers=yetki("ogrenci2"))

    assert res.status_code == 403
    assert client.get("/petitions/mine", headers=yetki("ogrenci2")).json() == []


@pytest.mark.parametrize("rol", ["hoca", "ogrenci_isleri"])
def test_personel_ek_bilgi_istenen_dilekceyi_gorur(client, yetki, dilekce_olustur, rol):
    dilekce = dilekce_olustur()
    _durum_guncelle(client, yetki, dilekce["id"], EK_BILGI)

    res = client.get(f"/petitions/{dilekce['id']}", headers=yetki(rol))

    assert res.status_code == 200
    assert res.json()["durum"] == EK_BILGI


# ── Listeleme filtresi ────────────────────────────────────────────────────────

@pytest.mark.parametrize("filtre", [EK_BILGI, "İade Edildi", "iade_edildi"])
def test_durum_filtresi_ek_bilgi_etiketini_kabul_eder(client, yetki, dilekce_olustur, filtre):
    ek_bilgili = dilekce_olustur()
    bekleyen = dilekce_olustur()
    _durum_guncelle(client, yetki, ek_bilgili["id"], EK_BILGI)

    res = client.get("/petitions/", params={"durum": filtre}, headers=yetki("hoca"))

    assert res.status_code == 200
    assert [d["id"] for d in res.json()] == [ek_bilgili["id"]]
    assert bekleyen["id"] not in [d["id"] for d in res.json()]


def test_gecersiz_durum_filtresi_422(client, yetki):
    res = client.get("/petitions/", params={"durum": "Eksik Bilgi"}, headers=yetki("hoca"))

    assert res.status_code == 422


# ── Hocanın değerlendirmeye devam etmesi ve diğer durumlar ────────────────────

@pytest.mark.parametrize("sonuc", ["Onaylandı", "Reddedildi"])
def test_hoca_ek_bilgiden_sonra_karar_verebilir(client, yetki, dilekce_olustur, sonuc):
    dilekce = dilekce_olustur()
    _durum_guncelle(client, yetki, dilekce["id"], EK_BILGI)

    res = _durum_guncelle(client, yetki, dilekce["id"], sonuc)

    assert res.status_code == 200
    assert res.json()["durum"] == sonuc


def test_yeni_dilekce_beklemede_olarak_doner(dilekce_olustur):
    assert dilekce_olustur()["durum"] == "Beklemede"


@pytest.mark.parametrize("durum", ["Onaylandı", "Reddedildi"])
def test_diger_durum_guncellemeleri_etkilenmez(client, yetki, dilekce_olustur, db_session, durum):
    dilekce = dilekce_olustur()

    res = _durum_guncelle(client, yetki, dilekce["id"], durum)

    assert res.status_code == 200
    assert res.json()["durum"] == durum
    db_session.expire_all()
    assert db_session.get(Petition, dilekce["id"]).durum.value == durum


def test_beklemede_karar_olarak_verilemez(client, yetki, dilekce_olustur):
    dilekce = dilekce_olustur()

    assert _durum_guncelle(client, yetki, dilekce["id"], "Beklemede").status_code == 422


@pytest.mark.parametrize("rol", ["ogrenci", "ogrenci_isleri"])
def test_hoca_disindaki_roller_ek_bilgi_isteyemez(client, yetki, dilekce_olustur, rol):
    dilekce = dilekce_olustur()

    res = _durum_guncelle(client, yetki, dilekce["id"], EK_BILGI, rol=rol)

    assert res.status_code == 403


def test_token_olmadan_ek_bilgi_istenemez(client, dilekce_olustur):
    dilekce = dilekce_olustur()

    res = client.patch(f"/petitions/{dilekce['id']}/status", json={"durum": EK_BILGI})

    assert res.status_code == 401
