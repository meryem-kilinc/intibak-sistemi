"""
seed.py — Geliştirme veritabanına test verileri ekler.

Kullanım:
    python seed.py

NOT: Tabloların önceden oluşturulmuş olması gerekir.
     (models.Base.metadata.create_all çalıştırıldıktan sonra çalıştırın)
"""

import sys
import os

# Proje kökünü Python yoluna ekle
sys.path.insert(0, os.path.dirname(__file__))

from passlib.context import CryptContext
from app.database import SessionLocal, engine
from app import models

pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")

# ── Tablolar yoksa oluştur ─────────────────────────────────────────────────────
models.Base.metadata.create_all(bind=engine)


def hash_password(plain: str) -> str:
    return pwd_ctx.hash(plain)


def seed():
    db = SessionLocal()
    try:
        # Daha önce eklendiyse çık
        if db.query(models.User).count() > 0:
            print("Seed zaten uygulanmış, atlanıyor.")
            return

        # ── Test kullanıcıları ─────────────────────────────────────────────────
        ogrenci = models.User(
            ad_soyad="Ahmet Yıldız",
            email="ahmet@ogr.ksu.edu.tr",
            sifre_hash=hash_password("test123"),
            rol=models.RolEnum.ogrenci,
            ogrenci_no="20110101001",
        )
        hoca = models.User(
            ad_soyad="Dr. Fatma Kaya",
            email="fatma.kaya@ksu.edu.tr",
            sifre_hash=hash_password("test123"),
            rol=models.RolEnum.hoca,
        )
        ogrenci_isleri = models.User(
            ad_soyad="Öğrenci İşleri",
            email="ogrenci.isleri@ksu.edu.tr",
            sifre_hash=hash_password("test123"),
            rol=models.RolEnum.ogrenci_isleri,
        )

        db.add_all([ogrenci, hoca, ogrenci_isleri])
        db.flush()  # id'leri al

        # ── Örnek dilekçe (Fırat Üniversitesi'nden gelen öğrenci) ─────────────
        petition = models.Petition(
            ogrenci_id=ogrenci.id,
            geldigi_universite="Fırat Üniversitesi",
            geldigi_bolum="Bilgisayar Mühendisliği",
            gelis_turu=models.GelisTuruEnum.yatay_gecis,
            aciklama="2023-2024 güz döneminde aldığım dersler için intibak talep ediyorum.",
            durum=models.DurumEnum.beklemede,
        )
        db.add(petition)
        db.flush()

        # Ders eşleştirmeleri
        dersler = [
            models.PetitionCourse(
                petition_id=petition.id,
                kaynak_ders_kodu="BM201",
                kaynak_ders_adi="Veri Yapıları",
                kaynak_akts=5,
                kaynak_not="BB",
                hedef_ders_kodu="BLM2001",
                hedef_ders_adi="Veri Yapıları ve Algoritmalar",
            ),
            models.PetitionCourse(
                petition_id=petition.id,
                kaynak_ders_kodu="BM301",
                kaynak_ders_adi="İşletim Sistemleri",
                kaynak_akts=4,
                kaynak_not="BA",
                hedef_ders_kodu="BLM3001",
                hedef_ders_adi="İşletim Sistemleri",
            ),
            models.PetitionCourse(
                petition_id=petition.id,
                kaynak_ders_kodu="BM205",
                kaynak_ders_adi="Nesne Yönelimli Programlama",
                kaynak_akts=4,
                kaynak_not="AA",
                hedef_ders_kodu="BLM2003",
                hedef_ders_adi="Nesne Tabanlı Programlama",
            ),
        ]
        db.add_all(dersler)

        db.commit()
        print("✓ Seed tamamlandı.")
        print(f"  Kullanıcılar: {ogrenci.email}, {hoca.email}, {ogrenci_isleri.email}")
        print(f"  Dilekçe id: {petition.id} ({len(dersler)} ders)")
        print("  Şifre (hepsi): test123")

    except Exception as e:
        db.rollback()
        print(f"✗ Seed hatası: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()
