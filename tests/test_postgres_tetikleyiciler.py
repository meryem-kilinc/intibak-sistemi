"""
PostgreSQL'e özgü davranışlar: tetikleyiciler, düzenli ifade kısıtı, JSONB, bileşik FK, gerçek işlem geri alma,
migration zinciri (Parser: 0002/0003; Matching: 0006).

Gerçek PostgreSQL ister: `TEST_POSTGRES_URL` (örn. postgresql://kullanici@localhost:5432/postgres, sunucuya
bağlanılabilen herhangi bir veritabanı). Test, kendi geçici veritabanını oluşturur ve siler; mevcut veritabanlarına
DOKUNMAZ. Değişken yoksa testler ATLANIR; `ZORUNLU_POSTGRES=1` ise atlanmaz, BAŞARISIZ olur.
"""

import os
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import sessionmaker

from app import models
from app.core import matching_servis as ms
from app.core.ozet import cikti_ozeti
from app.core.security import get_password_hash
from app.models import MatchingDurumEnum as D
from conftest import TEST_KULLANICILARI, TEST_SIFRE
from matching_yardimcilar import analizler, calistirma, cikti, gercek_cikti_kur, hazir, tamamla

KOK = Path(__file__).resolve().parent.parent
ADRES = os.environ.get("TEST_POSTGRES_URL")
ZORUNLU = os.environ.get("ZORUNLU_POSTGRES") == "1"


def _alembic(url, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", url)
    cfg = Config(str(KOK / "alembic.ini"))
    cfg.set_main_option("script_location", str(KOK / "alembic"))
    return cfg


@pytest.fixture(scope="module")
def pg_yonetici():
    if not ADRES:
        if ZORUNLU:
            pytest.fail("ZORUNLU_POSTGRES=1 ama TEST_POSTGRES_URL tanımlı değil: PostgreSQL testleri atlanamaz.")
        pytest.skip("TEST_POSTGRES_URL tanımlı değil.")
    motor = create_engine(ADRES, isolation_level="AUTOCOMMIT")
    yield motor
    motor.dispose()


def _gecici_veritabani(yonetici):
    ad = "t_matching_" + uuid.uuid4().hex[:8]
    with yonetici.connect() as b:
        b.execute(text(f'CREATE DATABASE "{ad}"'))
    return ad, make_url(ADRES).set(database=ad).render_as_string(hide_password=False)


def _sil(yonetici, ad):
    with yonetici.connect() as b:
        b.execute(text(f'DROP DATABASE IF EXISTS "{ad}" WITH (FORCE)'))


@pytest.fixture(scope="module")
def pg_motor(pg_yonetici):
    """Geçici veritabanı; şema `alembic upgrade head` ile kurulur (create_all DEĞİL)."""
    ad, url = _gecici_veritabani(pg_yonetici)
    mp = pytest.MonkeyPatch()
    try:
        command.upgrade(_alembic(url, mp), "head")
        motor = create_engine(url)
        yield motor
        motor.dispose()
    finally:
        mp.undo()
        _sil(pg_yonetici, ad)


@pytest.fixture()
def db_session(pg_motor):
    """Her test için tabloları boşaltıp kullanıcıları yeniden ekler (TRUNCATE güncelleme tetikleyicisi çalıştırmaz)."""
    tablolar = [t for t in inspect(pg_motor).get_table_names() if t != "alembic_version"]
    with pg_motor.begin() as b:
        b.execute(text("TRUNCATE " + ", ".join(f'"{t}"' for t in tablolar) + " RESTART IDENTITY CASCADE"))
    oturum = sessionmaker(autocommit=False, autoflush=False, bind=pg_motor)()
    for bilgi in TEST_KULLANICILARI.values():
        oturum.add(models.User(sifre_hash=get_password_hash(TEST_SIFRE), **bilgi))
    oturum.commit()
    try:
        yield oturum
    finally:
        oturum.close()


def sql_hatasi(db, ifade, parametre=None, mesaj=None):
    """Ham SQL (ORM dinleyicilerini atlar) bir veritabanı hatası vermeli; işlem geri alınır."""
    with pytest.raises(DBAPIError) as e:
        db.execute(text(ifade), parametre or {})
    db.rollback()
    if mesaj:
        assert mesaj in str(e.value.orig), str(e.value.orig)


def sql_basarili(db, ifade, parametre=None):
    db.execute(text(ifade), parametre or {})
    db.commit()


# ── Sunucu ve şema ───────────────────────────────────────────────────────────────

def test_gercek_postgresql_calisiyor(db_session):
    surum = db_session.execute(text("show server_version")).scalar()
    print("PostgreSQL sürümü:", surum)
    assert db_session.get_bind().dialect.name == "postgresql"


def test_sema_migrationla_kuruldu_ve_tetikleyiciler_var(db_session):
    tetikleyiciler = {r[0] for r in db_session.execute(text(
        "SELECT tgname FROM pg_trigger WHERE NOT tgisinternal"))}
    assert tetikleyiciler >= {
        "parser_raw_outputs_degismez", "parser_corrections_degismez", "parser_approvals_degismez",
        "document_versions_degismez", "matching_runs_degismez", "matching_run_analyses_degismez",
        "matching_pair_results_degismez"}


def test_json_alanlari_jsonb(db_session):
    turler = {(r[0], r[1]): r[2] for r in db_session.execute(text(
        "SELECT table_name, column_name, data_type FROM information_schema.columns "
        "WHERE column_name IN ('ayarlar','girdi_ciftleri','cikti','belirsizlik_nedenleri','uyarilar')"))}
    assert turler and set(turler.values()) == {"jsonb"}


def test_jsonb_gidis_donus_turkce_ve_sira(db_session):
    h = hazir(db_session)
    c = ms.calistirma_olustur(db_session, h["p"].id, h["hoca"], matching_surumu="m", ad_yontemi="a",
                              ayarlar={"z": 1, "a": ["Çğıöşü", None, 1.5]}, gerekli_turler=(
                                  models.DosyaTurEnum.transkript, models.DosyaTurEnum.hedef_ders_icerigi))
    db_session.commit()
    db_session.expire_all()
    assert c.ayarlar == {"a": ["Çğıöşü", None, 1.5], "z": 1}


# ── Parser tetikleyicileri (0002, 0003) ───────────────────────────────────────────

def _parser_kayitlari(db):
    h = hazir(db)
    hoca = h["hoca"]
    from app.core import parser_servis as servis
    servis.duzeltmeleri_kaydet(db, h["kaynak"].id, 0, [servis.DuzeltmeGirdisi(
        tur=models.DuzeltmeTuruEnum.alan_duzeltme, ders_kaynagi=models.DersKaynagiEnum.ham, ders_sirasi=0,
        alan="yerel_kredi", yeni_deger=5)], hoca)
    db.commit()
    return h


class TestParserTetikleyicileri:
    def test_ham_cikti_guncellenemez(self, db_session):
        hazir(db_session)
        sql_hatasi(db_session, "UPDATE parser_raw_outputs SET parser_surumu='x'", mesaj="degismez kayit")

    def test_duzeltme_guncellenemez_ama_kullanici_set_null_olur(self, db_session):
        h = _parser_kayitlari(db_session)
        sql_hatasi(db_session, "UPDATE parser_corrections SET gerekce='x'", mesaj="degismez kayit")
        sql_hatasi(db_session, "UPDATE parser_corrections SET duzelten_id = NULL, gerekce='x'", mesaj="degismez kayit")
        sql_basarili(db_session, "DELETE FROM users WHERE id=:i", {"i": h["hoca"].id})  # SET NULL: tetikleyici izin verir
        assert db_session.execute(text("SELECT count(*) FROM parser_corrections WHERE duzelten_id IS NULL")).scalar() == 1

    def test_onay_guncellenemez_ama_kullanici_set_null_olur(self, db_session):
        h = hazir(db_session)
        sql_hatasi(db_session, "UPDATE parser_approvals SET duzeltme_surumu=5", mesaj="degismez kayit")
        sql_basarili(db_session, "DELETE FROM users WHERE id=:i", {"i": h["hoca"].id})
        assert db_session.execute(text("SELECT count(*) FROM parser_approvals WHERE onaylayan_id IS NULL")).scalar() == 2

    def test_belge_surumu_guncellenemez(self, db_session):
        hazir(db_session)
        sql_hatasi(db_session, "UPDATE document_versions SET dosya_adi='x.pdf'", mesaj="degismez kayit")
        sql_hatasi(db_session, "UPDATE document_versions SET surum_no=9", mesaj="degismez kayit")

    def test_belge_surumu_bos_sha256_bir_kez_dolar(self, db_session):
        hazir(db_session)
        # sha256 NULL yalnızca surum_no=1 için CHECK'e uyar; TRUNCATE sonrası kimlikler 1'den başlar
        sql_hatasi(db_session, "UPDATE document_versions SET sha256=NULL WHERE id=1")  # dolu -> NULL yasak (tetikleyici)
        db_session.execute(text("ALTER TABLE document_versions DISABLE TRIGGER document_versions_degismez"))
        db_session.execute(text("UPDATE document_versions SET sha256=NULL WHERE id=1"))
        db_session.execute(text("ALTER TABLE document_versions ENABLE TRIGGER document_versions_degismez"))
        db_session.commit()
        sql_basarili(db_session, "UPDATE document_versions SET sha256=repeat('c',64) WHERE id=1")
        sql_hatasi(db_session, "UPDATE document_versions SET sha256=repeat('d',64) WHERE id=1", mesaj="degismez kayit")

    def test_belge_surumu_yukleyen_set_null(self, db_session):
        h = hazir(db_session)
        sql_basarili(db_session, "INSERT INTO document_versions (document_id, surum_no, dosya_adi, dosya_yolu, sha256, "
                                 "yukleyen_id, yuklenme_tarihi) SELECT document_id, 2, 'y.pdf', 'p/y.pdf', "
                                 "repeat('e',64), :u, now() FROM document_versions WHERE id=1", {"u": h["hoca"].id})
        sql_basarili(db_session, "DELETE FROM users WHERE id=:i", {"i": h["hoca"].id})  # SET NULL: tetikleyici izin verir
        assert db_session.execute(text("SELECT yukleyen_id FROM document_versions WHERE surum_no=2")).scalar() is None
        sql_hatasi(db_session, "UPDATE document_versions SET dosya_adi='z.pdf' WHERE surum_no=2", mesaj="degismez kayit")

    def test_ham_cikti_sha256_regex(self, db_session):
        hazir(db_session)
        sql_hatasi(db_session, "INSERT INTO parser_raw_outputs (analysis_id, belge_turu, parser_surumu, "
                               "sozlesme_surumu, ayrisma_durumu, cikti, cikti_sha256, cikti_hash_yontemi, "
                               "ayristirma_tarihi) SELECT analysis_id, belge_turu, parser_surumu, sozlesme_surumu, "
                               "ayrisma_durumu, cikti, upper(cikti_sha256), cikti_hash_yontemi, ayristirma_tarihi "
                               "FROM parser_raw_outputs", mesaj="ck_parser_raw_outputs_sha256_bicim")


# ── Matching: yazma yolu (servis) ─────────────────────────────────────────────────

def test_servis_tam_akis_postgresql(db_session):
    h = hazir(db_session)
    c = calistirma(db_session, h)
    girdi = cikti(h, c)
    tamamla(db_session, h, c, girdi)
    db_session.expire_all()
    assert c.durum == D.tamamlandi and c.cikti == girdi and c.cikti_sha256 == cikti_ozeti(girdi)
    assert db_session.execute(text("SELECT count(*) FROM matching_pair_results")).scalar() == 2


def test_gercek_eslestir_ciktisi_postgresql(db_session):
    """Matching ekibinin gerçek `eslestir()` örneği: JSONB'ye yazılır, düzleştirilir, tetikleyicilere takılmaz."""
    import copy
    h, c, girdi = gercek_cikti_kur(db_session)
    kopya = copy.deepcopy(girdi)
    tamamla(db_session, h, c, girdi)
    db_session.expire_all()
    assert c.cikti == kopya and c.cikti_sha256 == cikti_ozeti(kopya)
    satirlar = db_session.execute(text(
        "SELECT sonuc_turu, oneri, kaynak_analiz_id, icerik_ciktilar, belirsizlik_nedenleri "
        "FROM matching_pair_results ORDER BY id")).all()
    assert [(x[0], x[1]) for x in satirlar] == [("degerlendirildi", "kabul"), ("degerlendirildi", "belirsiz"),
                                                ("degerlendirildi", "ret"), ("manuel_inceleme", None)]
    assert satirlar[0][3] == 0.7969 and satirlar[1][4] == ["ders_numarasi_farkli"] and satirlar[3][2] is None


def test_basarisiz_yap_geri_alinirsa_ikisi_birlikte_geri_alinir(db_session):
    """Gerçek PostgreSQL işlemi: durum ve hata_kodu aynı işlemde; commit öncesi geri alma ikisini de siler."""
    c = calistirma(db_session, hazir(db_session))
    ms.calistirmayi_basarisiz_yap(db_session, c, "beklenmeyen_hata")
    db_session.rollback()
    db_session.refresh(c)
    assert (c.durum, c.hata_kodu, c.bitis_tarihi) == (D.isleniyor, None, None)
    ms.calistirmayi_basarisiz_yap(db_session, c, "beklenmeyen_hata")
    db_session.commit()
    assert tuple(db_session.execute(text("SELECT durum, hata_kodu FROM matching_runs")).one()) == (
        "basarisiz", "beklenmeyen_hata")


def test_tamamla_hata_olursa_hicbir_sey_yazilmaz(db_session):
    h = hazir(db_session)
    c = calistirma(db_session, h)
    girdi = cikti(h, c)
    girdi["sonuclar"][1]["kaynak_ders_kodu"] = "YANLIS1"
    with pytest.raises(ms.CalistirmaTamamlanamaz):
        ms.calistirmayi_tamamla(db_session, c, girdi, analizler(h))
    db_session.rollback()
    assert db_session.execute(text("SELECT count(*) FROM matching_run_analyses")).scalar() == 0
    assert db_session.execute(text("SELECT count(*) FROM matching_pair_results")).scalar() == 0


def test_cakisan_iki_oturumdan_yalniz_biri_gecis_yapar(db_session, pg_motor):
    """Koşullu UPDATE: aynı çalıştırmayı iki oturum başlatırsa yalnızca biri başarılı olur."""
    h = hazir(db_session)
    c = calistirma(db_session, h, baslat=False)
    ikinci = sessionmaker(bind=pg_motor)()
    try:
        c2 = ikinci.get(models.MatchingCalistirma, c.id)
        ms.calistirmayi_baslat(db_session, c)
        db_session.commit()
        with pytest.raises(ms.GecersizDurumGecisi):
            ms.calistirmayi_baslat(ikinci, c2)
    finally:
        ikinci.close()


# ── Matching tetikleyicileri (0006) ───────────────────────────────────────────────

def _tamamlanmis(db):
    h = hazir(db)
    return h, tamamla(db, h, calistirma(db, h))


class TestMatchingTetikleyicileri:
    @pytest.mark.parametrize("sutun,deger", [
        ("matching_surumu", "'x'"), ("sozlesme_surumu", "'9'"), ("ad_yontemi", "'x'"), ("icerik_yontemi", "'x'"),
        ("ayarlar", "CAST('{\"x\": 1}' AS jsonb)"), ("girdi_ciftleri", "CAST('[]' AS jsonb)"), ("petition_id", "999"),
        ("olusturma_tarihi", "now()"), ("id", "999"),
    ])
    def test_degismez_sutunlar(self, db_session, sutun, deger):
        calistirma(db_session, hazir(db_session))
        sql_hatasi(db_session, f"UPDATE matching_runs SET {sutun} = {deger}", mesaj="degismez sutun")

    def test_cikti_bir_kez(self, db_session):
        h, c = _tamamlanmis(db_session)
        sql_hatasi(db_session, "UPDATE matching_runs SET cikti=CAST('{\"x\": 1}' AS jsonb)", mesaj="terminal durum")

    def test_cikti_sha_tek_basina_degisemez_terminalde(self, db_session):
        _tamamlanmis(db_session)
        sql_hatasi(db_session, "UPDATE matching_runs SET cikti_sha256=repeat('b',64)", mesaj="terminal durum")

    def test_sha256_regex_kisiti(self, db_session):
        calistirma(db_session, hazir(db_session))
        sql_hatasi(db_session, "UPDATE matching_runs SET cikti=CAST('{}' AS jsonb), cikti_sha256=repeat('Z',64), "
                               "durum='tamamlandi'", mesaj="ck_matching_runs_sha256_bicim")
        sql_hatasi(db_session, "UPDATE matching_runs SET cikti=CAST('{}' AS jsonb), cikti_sha256=repeat('A',64), "
                               "durum='tamamlandi'", mesaj="ck_matching_runs_sha256_bicim")

    GECIS = [(a, b) for a in ("bekliyor", "isleniyor", "tamamlandi", "basarisiz")
             for b in ("bekliyor", "isleniyor", "tamamlandi", "basarisiz") if a != b]
    IZINLI = {("bekliyor", "isleniyor"), ("isleniyor", "tamamlandi"), ("isleniyor", "basarisiz")}

    @pytest.mark.parametrize("eski,yeni", GECIS)
    def test_gecis_matrisi_ham_sql(self, db_session, eski, yeni):
        h = hazir(db_session)
        c = calistirma(db_session, h, baslat=False)
        # satırı istenen başlangıç durumuna getir (izinli yoldan)
        if eski in ("isleniyor", "tamamlandi", "basarisiz"):
            ms.calistirmayi_baslat(db_session, c)
        if eski == "basarisiz":
            ms.calistirmayi_basarisiz_yap(db_session, c, "cift_yok")
        if eski == "tamamlandi":
            ms.calistirmayi_tamamla(db_session, c, cikti(h, c), analizler(h))
        db_session.commit()
        ek = ""
        if yeni == "basarisiz":
            ek = ", hata_kodu='cift_yok'"
        if yeni == "tamamlandi":
            ek = ", cikti=CAST('{}' AS jsonb), cikti_sha256=repeat('a',64)"
        ifade = f"UPDATE matching_runs SET durum='{yeni}'{ek}"
        if (eski, yeni) in self.IZINLI:
            sql_basarili(db_session, ifade)
        else:
            sql_hatasi(db_session, ifade, mesaj="terminal durum" if eski in ("tamamlandi", "basarisiz")
                       else "gecersiz durum gecisi")

    def test_gecersiz_gecis_mesaji_tetikleyiciden(self, db_session):
        calistirma(db_session, hazir(db_session), baslat=False)
        sql_hatasi(db_session, "UPDATE matching_runs SET durum='tamamlandi', cikti=CAST('{}' AS jsonb), "
                               "cikti_sha256=repeat('a',64)", mesaj="gecersiz durum gecisi: bekliyor -> tamamlandi")

    def test_terminal_mesaji_tetikleyiciden(self, db_session):
        c = calistirma(db_session, hazir(db_session))
        ms.calistirmayi_basarisiz_yap(db_session, c, "cift_yok")
        db_session.commit()
        sql_hatasi(db_session, "UPDATE matching_runs SET durum='isleniyor', hata_kodu=NULL",
                   mesaj="terminal durum")
        sql_hatasi(db_session, "UPDATE matching_runs SET hata_kodu='hedef_paket_yok'", mesaj="terminal durum")

    def test_baslatan_set_null_ve_yalniz_dolu_dan_null(self, db_session):
        h, c = _tamamlanmis(db_session)
        sql_basarili(db_session, "DELETE FROM users WHERE id=:i", {"i": h["hoca"].id})  # SET NULL (terminal satırda da)
        assert db_session.execute(text("SELECT baslatan_id FROM matching_runs")).scalar() is None
        yeni = db_session.execute(text("SELECT id FROM users LIMIT 1")).scalar()
        sql_hatasi(db_session, "UPDATE matching_runs SET baslatan_id=:i", {"i": yeni},
                   mesaj="baslatan_id yalnizca dolu degerden NULL")

    def test_terminalde_baslatan_null_ile_birlikte_baska_sutun_degisemez(self, db_session):
        _tamamlanmis(db_session)
        sql_hatasi(db_session, "UPDATE matching_runs SET baslatan_id=NULL, hata_kodu='cift_yok'",
                   mesaj="terminal durum")

    def test_run_analyses_guncellenemez(self, db_session):
        _tamamlanmis(db_session)
        sql_hatasi(db_session, "UPDATE matching_run_analyses SET onaylanan_duzeltme_surumu=3", mesaj="degismez kayit")
        sql_hatasi(db_session, "UPDATE matching_run_analyses SET rol='kaynak_ders_paketi'", mesaj="degismez kayit")

    def test_pair_results_guncellenemez(self, db_session):
        _tamamlanmis(db_session)
        sql_hatasi(db_session, "UPDATE matching_pair_results SET oneri='ret'", mesaj="degismez kayit")
        sql_hatasi(db_session, "UPDATE matching_pair_results SET gerekce='x'", mesaj="degismez kayit")

    def test_silme_cascade_tetikleyiciye_takilmaz(self, db_session):
        h, c = _tamamlanmis(db_session)
        sql_basarili(db_session, "DELETE FROM petition_courses WHERE id = (SELECT min(id) FROM petition_courses)")
        assert db_session.execute(text("SELECT count(*) FROM matching_pair_results")).scalar() == 1
        sql_basarili(db_session, "DELETE FROM petitions WHERE id=:i", {"i": h["p"].id})
        for t in ("matching_runs", "matching_run_analyses", "matching_pair_results", "parser_analyses"):
            assert db_session.execute(text(f"SELECT count(*) FROM {t}")).scalar() == 0

    def test_dilekce_orm_ile_silinir(self, db_session):
        h, c = _tamamlanmis(db_session)
        db_session.delete(db_session.get(models.Petition, h["p"].id))
        db_session.commit()
        for t in ("matching_runs", "matching_run_analyses", "matching_pair_results", "document_versions"):
            assert db_session.execute(text(f"SELECT count(*) FROM {t}")).scalar() == 0

    def test_tek_ders_satiri_orm_ile_silinir(self, db_session):
        h, c = _tamamlanmis(db_session)
        db_session.delete(db_session.query(models.PetitionCourse).first())
        db_session.commit()
        assert db_session.execute(text("SELECT count(*) FROM matching_pair_results")).scalar() == 1

    def test_parser_analizi_tek_basina_silinemez(self, db_session):
        h, c = _tamamlanmis(db_session)
        # FK ertelenmiş (dilekçe CASCADE'i için): ihlal işlem sonunda (commit) yakalanır
        db_session.execute(text("DELETE FROM parser_analyses WHERE id=:i"), {"i": h["kaynak"].id})
        with pytest.raises(IntegrityError) as e:
            db_session.commit()
        db_session.rollback()
        assert "matching_run_analyses_analiz_id_fkey" in str(e.value.orig)

    def test_bilesik_fk_baska_calistirmanin_analizine_baglanamaz(self, db_session):
        h, c = _tamamlanmis(db_session)
        h2 = hazir(db_session)
        c2 = calistirma(db_session, h2)  # run_analyses satırı yok
        pc = c2.girdi_ciftleri[0]["petition_course_id"]
        sql_hatasi(db_session,
                   "INSERT INTO matching_pair_results (calistirma_id, petition_course_id, sonuc_turu, "
                   "manuel_inceleme_nedeni, kaynak_analiz_id, kaynak_ders_sirasi, icerik_karsilastirmasi_yapildi, "
                   "belirsizlik_nedenleri, uyarilar) VALUES (:c, :p, 'manuel_inceleme', 'x', :a, 0, false, "
                   "CAST('[]' AS jsonb), CAST('[]' AS jsonb))", {"c": c2.id, "p": pc, "a": h["kaynak"].id},
                   mesaj="fk_matching_pair_results_kaynak_analiz")


# ── Migration zinciri ─────────────────────────────────────────────────────────────

def _nesneler(motor):
    with motor.connect() as b:
        tablolar = set(inspect(b).get_table_names())
        fonksiyonlar = {r[0] for r in b.execute(text(
            "SELECT proname FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public'"))}
        tetikleyiciler = {r[0] for r in b.execute(text("SELECT tgname FROM pg_trigger WHERE NOT tgisinternal"))}
    return tablolar, fonksiyonlar, tetikleyiciler


def test_head_downgrade_0004_head(pg_yonetici, monkeypatch):
    ad, url = _gecici_veritabani(pg_yonetici)
    try:
        cfg = _alembic(url, monkeypatch)
        command.upgrade(cfg, "head")
        motor = create_engine(url)
        t, f, g = _nesneler(motor)
        assert {"matching_runs", "matching_run_analyses", "matching_pair_results"} <= t
        assert {"matching_calistirma_koru", "degismez_kayit_koru", "surum_kaydi_koru"} <= f

        command.downgrade(cfg, "0004")
        t, f, g = _nesneler(motor)
        assert not {"matching_runs", "matching_run_analyses", "matching_pair_results"} & t
        assert "matching_calistirma_koru" not in f
        assert not {x for x in g if x.startswith("matching_")}
        # Parser nesneleri korunur
        assert {"parser_analyses", "document_versions"} <= t and {"degismez_kayit_koru", "surum_kaydi_koru"} <= f

        command.upgrade(cfg, "head")
        t, f, g = _nesneler(motor)
        assert {"matching_runs", "matching_pair_results"} <= t and "matching_calistirma_koru" in f
        motor.dispose()
    finally:
        _sil(pg_yonetici, ad)


def test_ders_adlari_postgresql_300(db_session):
    """0007 sonrası petition_courses'ta kaynak ve hedef ders adı 300; 300 karakter saklanır, 301 reddedilir."""
    uzunluklar = dict(db_session.execute(text(
        "SELECT column_name, character_maximum_length FROM information_schema.columns "
        "WHERE table_name='petition_courses' AND column_name IN ('kaynak_ders_adi','hedef_ders_adi')")).all())
    assert uzunluklar == {"kaynak_ders_adi": 300, "hedef_ders_adi": 300}
    p = hazir(db_session)["p"]
    ek = ("INSERT INTO petition_courses (petition_id, kaynak_ders_kodu, kaynak_ders_adi, hedef_ders_kodu, "
          "hedef_ders_adi) VALUES (:p, 'K', :a, 'H', :b)")
    sql_basarili(db_session, ek, {"p": p.id, "a": "Ü" * 300, "b": "Ü" * 300})
    sql_hatasi(db_session, ek, {"p": p.id, "a": "Ü" * 300, "b": "Ü" * 301})


def test_belge_surumu_ekle_postgresql_ve_indeks(db_session):
    from app.core import belge_servis as bs
    h = hazir(db_session)
    belge = db_session.query(models.Document).filter_by(petition_id=h["p"].id,
                                                        tur=models.DosyaTurEnum.transkript).one()
    s2 = bs.belge_surumu_ekle(db_session, belge, dosya_adi="y.pdf", dosya_yolu="p/y2.pdf", sha256="c" * 64,
                              boyut_bayt=7, yukleyen=h["hoca"])
    db_session.commit()
    assert s2.surum_no == 2 and belge.dosya_yolu == "p/y2.pdf"
    ind = {r[0] for r in db_session.execute(text("SELECT indexname FROM pg_indexes WHERE tablename='matching_run_analyses'"))}
    assert "ix_matching_run_analyses_analiz_id" in ind
    sql_hatasi(db_session, "UPDATE document_versions SET dosya_yolu='x' WHERE surum_no=2", mesaj="degismez kayit")


def test_alembic_check_temiz(pg_yonetici, monkeypatch):
    ad, url = _gecici_veritabani(pg_yonetici)
    try:
        cfg = _alembic(url, monkeypatch)
        command.upgrade(cfg, "head")
        command.check(cfg)  # fark varsa CommandError fırlatır
    finally:
        _sil(pg_yonetici, ad)


def test_0009_hedef_ders_icerigi_enum_degeri(pg_yonetici, monkeypatch):
    """0009: enum değeri eklenir, belge bu türle kaydedilir; yeniden upgrade sorunsuz; downgrade dolu türde durur,
    boşsa türü eski haline getirir ve tekrar upgrade çalışır."""
    ad, url = _gecici_veritabani(pg_yonetici)
    try:
        cfg = _alembic(url, monkeypatch)
        command.upgrade(cfg, "0008")
        motor = create_engine(url)

        def degerler():
            with motor.connect() as b:
                return [r[0] for r in b.execute(text(
                    "SELECT e.enumlabel FROM pg_enum e JOIN pg_type t ON t.oid=e.enumtypid "
                    "WHERE t.typname='dosyaturenum' ORDER BY e.enumsortorder"))]

        assert degerler() == ["transkript", "ders_icerigi"]
        command.upgrade(cfg, "0009")
        assert degerler() == ["transkript", "ders_icerigi", "hedef_ders_icerigi"]

        oturum = sessionmaker(bind=motor)()
        ogrenci = models.User(ad_soyad="O", email="o@x", sifre_hash="h", rol=models.RolEnum.ogrenci)
        oturum.add(ogrenci)
        oturum.flush()
        dilekce = models.Petition(ogrenci_id=ogrenci.id, geldigi_universite="U", geldigi_bolum="B",
                                  gelis_turu=models.GelisTuruEnum.yatay_gecis)
        oturum.add(dilekce)
        oturum.flush()
        oturum.add(models.Document(petition_id=dilekce.id, tur=models.DosyaTurEnum.hedef_ders_icerigi,
                                   dosya_adi="a.pdf", dosya_yolu="a.pdf"))
        oturum.commit()
        oturum.close()
        with pytest.raises(Exception, match="hedef_ders_icerigi"):
            command.downgrade(cfg, "0008")
        assert "hedef_ders_icerigi" in degerler()          # durdu, hiçbir şey değişmedi

        with motor.begin() as b:
            b.execute(text("DELETE FROM documents"))
        command.downgrade(cfg, "0008")
        assert degerler() == ["transkript", "ders_icerigi"]
        command.upgrade(cfg, "head")
        assert degerler() == ["transkript", "ders_icerigi", "hedef_ders_icerigi"]
        motor.dispose()
    finally:
        _sil(pg_yonetici, ad)


def test_0010_ders_degil_geri_al_kisitlari(pg_yonetici, monkeypatch):
    """0010: CHECK genişler; geri alma kaydı yazılabilir. Downgrade bu türde kayıt varsa durur, yoksa eski
    kısıtları getirir (eski sürümde geri alma türü reddedilir) ve tekrar upgrade çalışır."""
    from test_parser_duzeltme_denetimleri import ders_degil, geri_al, hazir as parser_hazir, kaydet
    ad, url = _gecici_veritabani(pg_yonetici)
    try:
        cfg = _alembic(url, monkeypatch)
        command.upgrade(cfg, "head")
        motor = create_engine(url)
        oturum = sessionmaker(bind=motor)()
        for bilgi in TEST_KULLANICILARI.values():
            oturum.add(models.User(sifre_hash=get_password_hash(TEST_SIFRE), **bilgi))
        oturum.commit()
        a, hoca = parser_hazir(oturum)
        kaydet(oturum, a, hoca, ders_degil(0))
        kaydet(oturum, a, hoca, geri_al(0))
        assert oturum.query(models.ParserDuzeltme).filter_by(tur=models.DuzeltmeTuruEnum.ders_degil_geri_al).count() == 1
        oturum.close()

        with pytest.raises(Exception, match="ders_degil_geri_al"):
            command.downgrade(cfg, "0009")
        with motor.begin() as b:   # kayıtlar değişmez tetikleyicili; analizi silmek düzeltmeleri de siler (CASCADE)
            b.execute(text("DELETE FROM parser_analyses"))
        command.downgrade(cfg, "0009")

        oturum = sessionmaker(bind=motor)()
        for bilgi in TEST_KULLANICILARI.values():
            if not oturum.query(models.User).filter_by(email=bilgi["email"]).first():
                oturum.add(models.User(sifre_hash=get_password_hash(TEST_SIFRE), **bilgi))
        oturum.commit()
        a, hoca = parser_hazir(oturum)
        with pytest.raises(DBAPIError):     # eski şema: sütun 13 karakter ve CHECK'te geri alma türü yok
            oturum.add(models.ParserDuzeltme(analysis_id=a.id, surum_no=1, tur=models.DuzeltmeTuruEnum.ders_degil_geri_al,
                                             ders_kaynagi=models.DersKaynagiEnum.ham, ders_sirasi=0))
            oturum.flush()
        oturum.rollback()
        oturum.close()
        command.upgrade(cfg, "head")
        motor.dispose()
    finally:
        _sil(pg_yonetici, ad)


def test_duzeltme_denetimleri_postgresql(db_session):
    """Servis denetimleri PostgreSQL'de de aynı: sıra sınırı, gerçek eski_deger (JSONB gidiş dönüş), geri alma."""
    from test_parser_duzeltme_denetimleri import alan, ders_degil, ekle, geri_al, hazir as parser_hazir, kaydet, reddedilir
    a, hoca = parser_hazir(db_session)
    kaydet(db_session, a, hoca, alan(0, "yerel_kredi", 5), ekle(ders_adi="Çğıöşü", yerel_kredi=3))
    kaydet(db_session, a, hoca, alan(0, "yerel_kredi", 6, eski_deger=999), ders_degil(1))
    k = db_session.query(models.ParserDuzeltme).filter_by(alan="yerel_kredi").order_by(models.ParserDuzeltme.id).all()
    assert [(x.eski_deger, x.yeni_deger) for x in k] == [(4, 5), (5, 6)]
    reddedilir(db_session, a, hoca, alan(2, "yerel_kredi", 1))
    reddedilir(db_session, a, hoca, geri_al(0))
    kaydet(db_session, a, hoca, geri_al(1))
