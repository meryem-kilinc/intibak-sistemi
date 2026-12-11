"""
Test ortamı ayarları.

Testler gerçek PostgreSQL veritabanına hiçbir zaman bağlanmaz: ortam değişkenleri
uygulama import edilmeden ÖNCE izole bir in-memory SQLite veritabanına yönlendirilir.
"""

import os
import sys
import uuid

# Uygulama import edilmeden önce ayarlanmalı (app.database ve app.main import anında bağlantı kurar).
# setdefault değil, doğrudan atama: yerel .env içindeki gerçek DATABASE_URL testlerde asla kullanılmamalı.
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-yalnizca-testler-icin"
os.environ["JWT_ALGORITHM"] = "HS256"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.core.security import get_password_hash
from app.database import Base, get_db
from app.main import app

TEST_SIFRE = "123456"
ORNEK_PDF = b"%PDF-1.4\n%%EOF\n"

# seed.py'deki test kullanıcılarıyla aynı yapı (öğrenci işleri hesabında bölüm/dönem bilerek boş)
TEST_KULLANICILARI = {
    "ogrenci": dict(
        ad_soyad="Ahmet Yıldız",
        email="ogrenci@ksu.edu.tr",
        rol=models.RolEnum.ogrenci,
        ogrenci_no="2022111045",
        bolum="Bilgisayar Mühendisliği",
        donem="2024-2025 Güz",
    ),
    "hoca": dict(
        ad_soyad="Dr. Mehmet Kaya",
        email="hoca@ksu.edu.tr",
        rol=models.RolEnum.hoca,
        bolum="Bilgisayar Mühendisliği",
    ),
    "ogrenci_isleri": dict(
        ad_soyad="Öğrenci İşleri",
        email="oidb@ksu.edu.tr",
        rol=models.RolEnum.ogrenci_isleri,
    ),
    # Sahiplik kontrolleri için ikinci öğrenci
    "ogrenci2": dict(
        ad_soyad="Elif Şahin",
        email="ogrenci2@ksu.edu.tr",
        rol=models.RolEnum.ogrenci,
        ogrenci_no="2024111003",
        bolum="Bilgisayar Mühendisliği",
        donem="2024-2025 Güz",
    ),
}

ORNEK_DILEKCE = {
    "geldigi_universite": "Gaziantep Üniversitesi",
    "geldigi_bolum": "Bilgisayar Mühendisliği",
    "gelis_turu": "yatay_gecis",
    "aciklama": "Derslerimin intibakını talep ediyorum.",
    "dersler": [
        {
            "kaynak_ders_kodu": "CENG101",
            "kaynak_ders_adi": "Bilgisayar Mühendisliğine Giriş",
            "kaynak_akts": 3,
            "kaynak_not": "AA",
            "hedef_ders_kodu": "BM101",
            "hedef_ders_adi": "Bilgisayar Mühendisliğine Giriş",
        }
    ],
}


@pytest.fixture(autouse=True)
def yukleme_dizini(tmp_path, monkeypatch):
    """Testlerde yüklenen belgeler her test için ayrı geçici klasöre yazılır (proje klasörüne asla)."""
    dizin = tmp_path / "uploads"
    monkeypatch.setenv("UPLOAD_DIR", str(dizin))
    monkeypatch.delenv("MAX_DOSYA_MB", raising=False)
    return dizin


@pytest.fixture()
def db_session():
    """Her test için sıfırdan oluşturulan izole in-memory SQLite veritabanı."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    # SQLite yabancı anahtar eylemlerini (ON DELETE CASCADE / SET NULL) varsayılan olarak çalıştırmaz.
    # Yalnızca bu test motoruna bağlanır; uygulama kodu etkilenmez.
    @event.listens_for(engine, "connect")
    def _yabanci_anahtarlari_ac(dbapi_baglantisi, _kayit):
        imlec = dbapi_baglantisi.cursor()
        imlec.execute("PRAGMA foreign_keys=ON")
        imlec.close()
        # pysqlite tuzağı: sürücü dış işlemi yalnızca ilk INSERT/UPDATE/DELETE'te başlatır. Oturumdaki ilk komut
        # SAVEPOINT (begin_nested) olursa SQLite onu dış işlem sayar, RELEASE'te kalıcılaştırır ve sonraki rollback
        # onu geri almaz. SQLAlchemy'nin önerdiği tarif: sürücüye işlem yönettirme, BEGIN'i kendimiz gönderelim.
        dbapi_baglantisi.isolation_level = None

    @event.listens_for(engine, "begin")
    def _acikca_begin(baglanti):
        baglanti.exec_driver_sql("BEGIN")

    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    session = TestingSession()
    for bilgi in TEST_KULLANICILARI.values():
        session.add(models.User(sifre_hash=get_password_hash(TEST_SIFRE), **bilgi))
    session.commit()

    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(db_session):
    """get_db bağımlılığı test veritabanına yönlendirilmiş TestClient."""

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.fixture()
def login(client):
    """Verilen e-posta ve şifreyle giriş yapıp yanıtı döndüren yardımcı."""

    def _login(email, sifre=TEST_SIFRE):
        return client.post("/auth/login", json={"email": email, "sifre": sifre})

    return _login


@pytest.fixture()
def yetki(login):
    """Rol anahtarına göre Authorization başlığı döndüren yardımcı (ör. yetki("hoca"))."""

    def _yetki(anahtar):
        token = login(TEST_KULLANICILARI[anahtar]["email"]).json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    return _yetki


@pytest.fixture()
def belge_ekle(db_session, yukleme_dizini):
    """Dilekçeye doğrudan (API'yi ve durum kuralını atlayarak) belge kaydı ve diskte dosyası ekler.

    Tür verilmezse kesinleştirme için zorunlu iki belge (transkript, KSÜ hedef ders paketi) eklenir.
    Her belgeye, migration 0002'nin eski belgelere eklediği gibi 1. sürüm kaydı da eklenir (kesinleştirme
    güncel sürümü denetler). dosya_yaz=False ise dosya diske yazılmaz (dosyası kaybolmuş belge senaryosu).
    """

    def _ekle(dilekce_id, *turler, dosya_yaz=True):
        belgeler = []
        for tur in turler or (models.DosyaTurEnum.transkript, models.DosyaTurEnum.hedef_ders_icerigi):
            goreli_yol = f"petitions/{dilekce_id}/{uuid.uuid4().hex}.pdf"
            if dosya_yaz:
                yol = yukleme_dizini / goreli_yol
                yol.parent.mkdir(parents=True, exist_ok=True)
                yol.write_bytes(ORNEK_PDF)
            belge = models.Document(petition_id=dilekce_id, tur=tur, dosya_adi=f"{tur.name}.pdf", dosya_yolu=goreli_yol)
            db_session.add(belge)
            db_session.flush()
            db_session.add(models.DocumentVersion(document_id=belge.id, surum_no=1, dosya_adi=belge.dosya_adi,
                                                  dosya_yolu=goreli_yol))
            belgeler.append(belge)
        db_session.commit()
        return belgeler

    return _ekle


@pytest.fixture()
def dilekce_olustur(client, yetki, belge_ekle):
    """Verilen öğrenci adına API üzerinden dilekçe oluşturup yanıt JSON'unu döndüren yardımcı.

    belgeli=True ise kesinleştirme için zorunlu iki belge de eklenir.
    """

    def _olustur(ogrenci="ogrenci", ders_sayisi=1, belgeli=False):
        ornek_ders = ORNEK_DILEKCE["dersler"][0]
        dersler = [
            {**ornek_ders, "kaynak_ders_kodu": f"CENG10{i + 1}", "hedef_ders_kodu": f"BM10{i + 1}"}
            for i in range(ders_sayisi)
        ]
        govde = {**ORNEK_DILEKCE, "dersler": dersler}
        res = client.post("/petitions/", json=govde, headers=yetki(ogrenci))
        assert res.status_code == 201, res.text
        if belgeli:
            belge_ekle(res.json()["id"])
        return res.json()

    return _olustur
