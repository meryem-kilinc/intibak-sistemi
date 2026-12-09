"""Alembic zinciri testleri (Model Taslağı v3 §8). Geçici SQLite dosyasında çalışır.

PostgreSQL'e özgü kısımlar (regex CHECK, tetikleyiciler) burada denenmez; onlar elle/PG üzerinde doğrulanır.
"""
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

KOK = Path(__file__).resolve().parent.parent


@pytest.fixture
def ayar(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'm.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    cfg = Config(str(KOK / "alembic.ini"))
    cfg.set_main_option("script_location", str(KOK / "alembic"))
    return cfg, url


def _tablolar(url):
    return set(inspect(create_engine(url)).get_table_names())


def test_head_yeni_tablolari_olusturur(ayar):
    cfg, url = ayar
    command.upgrade(cfg, "head")
    assert {"document_versions", "parser_analyses", "parser_raw_outputs", "parser_corrections",
            "parser_approvals", "alembic_version"} <= _tablolar(url)


def test_head_modelle_ayni_semayi_verir(ayar):
    from app.database import Base
    from app import models  # noqa: F401
    cfg, url = ayar
    command.upgrade(cfg, "head")
    with create_engine(url).connect() as c:
        fark = compare_metadata(MigrationContext.configure(c, opts={"compare_type": False}), Base.metadata)
    assert fark == []


def test_0001den_gecerken_mevcut_belgeler_surum_1_olur_ve_veri_korunur(ayar):
    cfg, url = ayar
    command.upgrade(cfg, "0001")
    e = create_engine(url)
    with e.begin() as c:
        c.execute(text("INSERT INTO users (ad_soyad, email, sifre_hash, rol) VALUES ('A','a@b.c','x','ogrenci')"))
        c.execute(text("INSERT INTO petitions (ogrenci_id, geldigi_universite, geldigi_bolum, gelis_turu, durum, "
                       "beyan_onayi, arsivlendi, olusturma_tarihi, guncelleme_tarihi) VALUES "
                       "(1,'U','B','yatay_gecis','beklemede',0,0,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)"))
        c.execute(text("INSERT INTO documents (petition_id, tur, dosya_adi, dosya_yolu, yuklenme_tarihi) "
                       "VALUES (1,'transkript','t.pdf','petitions/1/t.pdf',CURRENT_TIMESTAMP)"))
    command.upgrade(cfg, "head")
    with e.connect() as c:
        satir = c.execute(text("SELECT document_id, surum_no, dosya_adi, dosya_yolu, sha256 "
                               "FROM document_versions")).all()
        assert [tuple(r) for r in satir] == [(1, 1, "t.pdf", "petitions/1/t.pdf", None)]
        assert c.execute(text("SELECT dosya_adi, dosya_yolu FROM documents")).one() == ("t.pdf", "petitions/1/t.pdf")


def test_downgrade_base_ve_geri_head(ayar):
    cfg, url = ayar
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")
    assert _tablolar(url) <= {"alembic_version"}
    command.upgrade(cfg, "head")
    assert "parser_analyses" in _tablolar(url)


def test_head_0001e_iner_ve_tekrar_head(ayar):
    cfg, url = ayar
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0001")
    assert "document_versions" not in _tablolar(url) and "documents" in _tablolar(url)
    command.upgrade(cfg, "head")
    assert "document_versions" in _tablolar(url)
