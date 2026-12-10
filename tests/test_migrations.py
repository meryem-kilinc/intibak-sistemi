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


MATCHING_TABLOLARI = {"matching_runs", "matching_run_analyses", "matching_pair_results"}


def test_head_matching_tablolarini_olusturur(ayar):
    cfg, url = ayar
    command.upgrade(cfg, "head")
    assert MATCHING_TABLOLARI <= _tablolar(url)


def test_0006dan_0004e_iner_ve_parser_verisi_korunur(ayar):
    cfg, url = ayar
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0004")
    tablolar = _tablolar(url)
    assert not MATCHING_TABLOLARI & tablolar
    assert {"parser_analyses", "document_versions", "parser_approvals"} <= tablolar
    command.upgrade(cfg, "head")
    assert MATCHING_TABLOLARI <= _tablolar(url)


def test_0006_analiz_fk_ertelenmis_ve_bilesik_fk_var(ayar):
    cfg, url = ayar
    command.upgrade(cfg, "head")
    fk = inspect(create_engine(url)).get_foreign_keys("matching_pair_results")
    bilesik = [f for f in fk if len(f["constrained_columns"]) == 2]
    assert len(bilesik) == 2 and all(f["referred_table"] == "matching_run_analyses" for f in bilesik)


def test_0007_hedef_ders_adi_300(ayar):
    cfg, url = ayar
    command.upgrade(cfg, "head")
    sutunlar = {c["name"]: getattr(c["type"], "length", None)
                for c in inspect(create_engine(url)).get_columns("petition_courses")}
    assert sutunlar["kaynak_ders_adi"] == 300 and sutunlar["hedef_ders_adi"] == 300
    command.downgrade(cfg, "0006")
    sutunlar = {c["name"]: getattr(c["type"], "length", None)
                for c in inspect(create_engine(url)).get_columns("petition_courses")}
    assert sutunlar["hedef_ders_adi"] == 200 and sutunlar["kaynak_ders_adi"] == 300


def test_0008_analiz_indeksi(ayar):
    cfg, url = ayar
    command.upgrade(cfg, "head")
    ind = {i["name"] for i in inspect(create_engine(url)).get_indexes("matching_run_analyses")}
    assert "ix_matching_run_analyses_analiz_id" in ind
    command.downgrade(cfg, "0007")
    ind = {i["name"] for i in inspect(create_engine(url)).get_indexes("matching_run_analyses")}
    assert "ix_matching_run_analyses_analiz_id" not in ind


def test_0009_sqlite_icin_bos_ve_geri_alinabilir(ayar):
    """SQLite'ta tür VARCHAR'dır, 0009'un yapacağı bir şey yoktur; zincir yine de head=0009 ve iki yönlü çalışır."""
    from alembic.script import ScriptDirectory
    cfg, url = ayar
    assert ScriptDirectory.from_config(cfg).get_current_head() == "0010"
    command.upgrade(cfg, "0009")
    motor = create_engine(url)
    with motor.begin() as b:
        assert b.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0009"
    command.downgrade(cfg, "0008")
    command.upgrade(cfg, "head")
    command.upgrade(cfg, "head")
    # Yeni tür SQLite'ta da kaydedilebilir
    from sqlalchemy.orm import sessionmaker
    from app import models
    oturum = sessionmaker(bind=motor)()
    o = models.User(ad_soyad="O", email="o@x", sifre_hash="h", rol=models.RolEnum.ogrenci)
    oturum.add(o)
    oturum.flush()
    d = models.Petition(ogrenci_id=o.id, geldigi_universite="U", geldigi_bolum="B",
                        gelis_turu=models.GelisTuruEnum.yatay_gecis)
    oturum.add(d)
    oturum.flush()
    oturum.add(models.Document(petition_id=d.id, tur=models.DosyaTurEnum.hedef_ders_icerigi,
                               dosya_adi="a.pdf", dosya_yolu="a.pdf"))
    oturum.commit()
    assert oturum.query(models.Document).one().tur is models.DosyaTurEnum.hedef_ders_icerigi
    oturum.close()


def test_0010_ders_degil_geri_al_kisiti(ayar):
    """0010 sonrası 'ders_degil_geri_al' türü yazılabilir; downgrade veri varsa durur, yoksa eski kısıta döner."""
    from sqlalchemy.exc import IntegrityError
    cfg, url = ayar
    command.upgrade(cfg, "head")
    motor = create_engine(url)

    def ekle(tur, kaynagi="'ham'", sira="0"):
        with motor.begin() as b:
            b.execute(text("PRAGMA foreign_keys=OFF"))
            b.execute(text(
                "INSERT INTO parser_corrections (analysis_id, surum_no, tur, ders_kaynagi, ders_sirasi, duzeltme_tarihi) "
                f"VALUES (1, 1, '{tur}', {kaynagi}, {sira}, '2026-01-01')"))

    ekle("ders_degil_geri_al")
    with pytest.raises(IntegrityError):               # ders_kaynagi ve ders_sirasi zorunlu
        ekle("ders_degil_geri_al", kaynagi="NULL")
    with pytest.raises(IntegrityError):
        ekle("ders_degil_geri_al", sira="NULL")
    with pytest.raises(Exception, match="ders_degil_geri_al"):
        command.downgrade(cfg, "0009")
    with motor.begin() as b:
        b.execute(text("DELETE FROM parser_corrections"))
    command.downgrade(cfg, "0009")
    with pytest.raises(IntegrityError):
        ekle("ders_degil_geri_al")
    command.upgrade(cfg, "head")
    ekle("ders_degil_geri_al")
