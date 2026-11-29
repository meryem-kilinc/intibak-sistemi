"""
AUTH endpoint testleri: POST /auth/login ve GET /auth/me.

İzole in-memory SQLite veritabanı kullanılır (bkz. conftest.py).
Çalıştırma: python -m pytest tests -v
"""

import pytest

from app.core.security import decode_access_token
from conftest import TEST_KULLANICILARI

KULLANICI_ALANLARI = {"id", "ad_soyad", "email", "rol", "ogrenci_no", "bolum", "donem"}
YASAK_ALANLAR = {"sifre", "sifre_hash", "password"}


def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


# ── POST /auth/login ──────────────────────────────────────────────────────────

def test_dogru_bilgilerle_ogrenci_girisi(login):
    res = login("ogrenci@ksu.edu.tr")

    assert res.status_code == 200
    veri = res.json()
    assert veri["token_type"] == "bearer"
    assert veri["access_token"]


def test_yanlis_sifre_401(login):
    res = login("ogrenci@ksu.edu.tr", "yanlis_sifre")

    assert res.status_code == 401
    assert res.json()["detail"] == "E-posta veya şifre hatalı."
    assert res.headers.get("www-authenticate") == "Bearer"


def test_kayitli_olmayan_eposta_401(login):
    res = login("yok@ksu.edu.tr")

    assert res.status_code == 401
    assert res.json()["detail"] == "E-posta veya şifre hatalı."


def test_token_ve_access_token_ayni(login):
    veri = login("ogrenci@ksu.edu.tr").json()

    assert veri["token"] == veri["access_token"]
    # Token geçerli bir JWT ve payload yapısı değişmemiş
    payload = decode_access_token(veri["token"])
    assert payload["sub"] == "ogrenci@ksu.edu.tr"
    assert payload["rol"] == "ogrenci"
    assert payload["id"] == veri["id"]
    assert "exp" in payload


def test_login_yaniti_kullanici_bilgilerini_icerir(login, db_session):
    from app.models import User

    veri = login("ogrenci@ksu.edu.tr").json()
    kayit = db_session.query(User).filter(User.email == "ogrenci@ksu.edu.tr").one()

    assert KULLANICI_ALANLARI <= veri.keys()
    assert veri["id"] == kayit.id
    assert veri["ad_soyad"] == kayit.ad_soyad
    assert veri["email"] == kayit.email
    assert veri["rol"] == "ogrenci"
    assert veri["ogrenci_no"] == kayit.ogrenci_no
    assert veri["bolum"] == kayit.bolum
    assert veri["donem"] == kayit.donem
    assert not (YASAK_ALANLAR & veri.keys())


def test_login_yaniti_veritabani_degisikligini_yansitir(login, db_session):
    """Kullanıcı bilgileri sabit değil, her girişte veritabanından okunur."""
    from app.models import User

    kayit = db_session.query(User).filter(User.email == "ogrenci@ksu.edu.tr").one()
    kayit.bolum = "Yazılım Mühendisliği"
    kayit.donem = "2025-2026 Bahar"
    db_session.commit()

    veri = login("ogrenci@ksu.edu.tr").json()
    assert veri["bolum"] == "Yazılım Mühendisliği"
    assert veri["donem"] == "2025-2026 Bahar"


@pytest.mark.parametrize("anahtar", ["hoca", "ogrenci_isleri"])
def test_ogretim_elemani_ve_ogrenci_isleri_girisi(login, anahtar):
    beklenen = TEST_KULLANICILARI[anahtar]
    res = login(beklenen["email"])

    assert res.status_code == 200
    veri = res.json()
    assert veri["token"] == veri["access_token"]
    assert veri["rol"] == beklenen["rol"].value
    assert veri["ad_soyad"] == beklenen["ad_soyad"]
    # Öğrenci olmayan hesaplarda öğrenci alanları boş (null) döner
    assert veri["ogrenci_no"] is None
    assert veri["bolum"] == beklenen.get("bolum")
    assert veri["donem"] is None
    assert not (YASAK_ALANLAR & veri.keys())


# ── GET /auth/me ──────────────────────────────────────────────────────────────

def test_me_bolum_ve_donem_icerir(client, login):
    token = login("ogrenci@ksu.edu.tr").json()["access_token"]
    res = client.get("/auth/me", headers=_bearer(token))

    assert res.status_code == 200
    veri = res.json()
    assert set(veri.keys()) == KULLANICI_ALANLARI
    assert veri["bolum"] == "Bilgisayar Mühendisliği"
    assert veri["donem"] == "2024-2025 Güz"
    assert veri["ogrenci_no"] == "2022111045"


def test_me_login_ile_ayni_kullanici_bilgilerini_doner(client, login):
    giris = login("hoca@ksu.edu.tr").json()
    me = client.get("/auth/me", headers=_bearer(giris["token"])).json()

    for alan in KULLANICI_ALANLARI:
        assert me[alan] == giris[alan]


def test_me_gecersiz_token_401(client):
    res = client.get("/auth/me", headers=_bearer("gecersiz.token.burada"))

    assert res.status_code == 401
    assert res.json()["detail"] == "Geçersiz veya süresi dolmuş token."


def test_me_token_olmadan_401(client):
    res = client.get("/auth/me")

    assert res.status_code == 401
    assert res.json()["detail"] == "Kimlik doğrulama başlığı (Bearer token) bulunamadı."
