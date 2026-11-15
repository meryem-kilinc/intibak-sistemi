"""
POST /petitions/ hata yönetimi testleri.

İzole in-memory SQLite veritabanı kullanılır (bkz. conftest.py).
"""

import logging

from sqlalchemy.exc import OperationalError

from app.models import Petition, PetitionCourse
from tests.conftest import ORNEK_DILEKCE

GIZLI_MESAJ = "GIZLI_HAM_VERITABANI_MESAJI postgresql://intibak:sifre@localhost:5432/intibak"


def _bozuk_commit():
    raise OperationalError("INSERT INTO petitions (ogrenci_id, ...) VALUES (...)", {}, Exception(GIZLI_MESAJ))


def test_veritabani_hatasinda_ham_mesaj_donmez_ve_rollback_yapilir(client, yetki, db_session, monkeypatch, caplog):
    yetki_basligi = yetki("ogrenci")

    with monkeypatch.context() as m, caplog.at_level(logging.ERROR, logger="app.routers.petitions"):
        m.setattr(db_session, "commit", _bozuk_commit)
        res = client.post("/petitions/", json=ORNEK_DILEKCE, headers=yetki_basligi)

    assert res.status_code == 500
    assert res.json() == {"detail": "Dilekçe kaydedilemedi. Lütfen daha sonra tekrar deneyin."}
    for sizinti in ("GIZLI_HAM_VERITABANI_MESAJI", "INSERT INTO", "postgresql://", "sifre", "OperationalError"):
        assert sizinti not in res.text
    # Teknik ayrıntı sunucu loguna yazılır
    assert GIZLI_MESAJ in caplog.text
    # Rollback: yarım kalan dilekçe veya ders kaydı yok
    assert db_session.query(Petition).count() == 0
    assert db_session.query(PetitionCourse).count() == 0


def test_hata_sonrasi_dilekce_olusturma_normal_calisir(client, yetki, db_session, monkeypatch):
    yetki_basligi = yetki("ogrenci")
    with monkeypatch.context() as m:
        m.setattr(db_session, "commit", _bozuk_commit)
        client.post("/petitions/", json=ORNEK_DILEKCE, headers=yetki_basligi)

    res = client.post("/petitions/", json=ORNEK_DILEKCE, headers=yetki_basligi)

    assert res.status_code == 201
    assert db_session.query(Petition).count() == 1


def test_dogrulama_hatalari_ve_yetki_kodlari_degismez(client, yetki):
    """Hata yönetimi değişikliği 422/403/401 davranışlarını etkilemez."""
    eksik = {**ORNEK_DILEKCE, "dersler": []}

    assert client.post("/petitions/", json=eksik, headers=yetki("ogrenci")).status_code == 422
    assert client.post("/petitions/", json=ORNEK_DILEKCE, headers=yetki("hoca")).status_code == 403
    assert client.post("/petitions/", json=ORNEK_DILEKCE).status_code == 401
