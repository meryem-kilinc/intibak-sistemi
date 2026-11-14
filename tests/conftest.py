"""
Test ortamı ayarları.

Testler gerçek PostgreSQL veritabanına hiçbir zaman bağlanmaz: ortam değişkenleri
uygulama import edilmeden ÖNCE izole bir in-memory SQLite veritabanına yönlendirilir.
"""

import os
import sys

# Uygulama import edilmeden önce ayarlanmalı (app.database ve app.main import anında bağlantı kurar).
# setdefault değil, doğrudan atama: yerel .env içindeki gerçek DATABASE_URL testlerde asla kullanılmamalı.
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-yalnizca-testler-icin"
os.environ["JWT_ALGORITHM"] = "HS256"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.core.security import get_password_hash
from app.database import Base, get_db
from app.main import app

TEST_SIFRE = "123456"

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
}


@pytest.fixture()
def db_session():
    """Her test için sıfırdan oluşturulan izole in-memory SQLite veritabanı."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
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
