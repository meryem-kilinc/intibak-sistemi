"""
seed.py — Geliştirme veritabanına test verileri ekler.

Kullanım:
    python seed.py
"""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import bcrypt
from sqlalchemy import inspect

from app.database import SessionLocal, engine
from app import models

# Şema Alembic ile kurulur; seed tablo oluşturmaz.
if not inspect(engine).has_table("users"):
    sys.exit("Tablolar bulunamadı. Önce `alembic upgrade head` çalıştırın.")


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain[:72].encode(), bcrypt.gensalt()).decode()


def seed():
    db = SessionLocal()
    try:
        if db.query(models.User).count() > 0:
            print("Seed zaten uygulanmış, atlanıyor.")
            return

        # ── Test kullanıcıları ─────────────────────────────────────────────────
        ogrenci = models.User(
            ad_soyad="Ahmet Yıldız",
            email="ogrenci@ksu.edu.tr",
            sifre_hash=hash_password("123456"),
            rol=models.RolEnum.ogrenci,
            ogrenci_no="2022111045",
            bolum="Bilgisayar Mühendisliği",
            donem="2024-2025 Güz",
        )
        hoca = models.User(
            ad_soyad="Dr. Mehmet Kaya",
            email="hoca@ksu.edu.tr",
            sifre_hash=hash_password("123456"),
            rol=models.RolEnum.hoca,
            bolum="Bilgisayar Mühendisliği",
        )
        ogrenci_isleri = models.User(
            ad_soyad="Öğrenci İşleri",
            email="oidb@ksu.edu.tr",
            sifre_hash=hash_password("123456"),
            rol=models.RolEnum.ogrenci_isleri,
        )

        db.add_all([ogrenci, hoca, ogrenci_isleri])
        db.flush()

        # ── Örnek dilekçe ──────────────────────────────────────────────────────
        from datetime import datetime
        petition = models.Petition(
            ogrenci_id=ogrenci.id,
            geldigi_universite="Gaziantep Üniversitesi",
            geldigi_bolum="Bilgisayar Mühendisliği",
            gelis_turu=models.GelisTuruEnum.yatay_gecis,
            aciklama="Yatay geçiş öncesi aldığım derslerin intibakını talep ediyorum.",
            telefon="05001234567",
            adres="Kahramanmaraş, Türkiye",
            basvuru_tarihi=datetime(2024, 9, 24),
            durum=models.DurumEnum.beklemede,
        )
        db.add(petition)
        db.flush()

        dersler = [
            models.PetitionCourse(
                petition_id=petition.id,
                kaynak_ders_kodu="CENG101",
                kaynak_ders_adi="Bilgisayar Mühendisliğine Giriş",
                kaynak_akts=3,
                kaynak_not="AA",
                hedef_ders_kodu="BM101",
                hedef_ders_adi="Bilgisayar Mühendisliğine Giriş",
                karar=models.KararEnum.bekliyor,
            ),
            models.PetitionCourse(
                petition_id=petition.id,
                kaynak_ders_kodu="CENG201",
                kaynak_ders_adi="Veri Yapıları",
                kaynak_akts=4,
                kaynak_not="BA",
                hedef_ders_kodu="BM201",
                hedef_ders_adi="Veri Yapıları ve Algoritmalar",
                karar=models.KararEnum.bekliyor,
            ),
        ]
        db.add_all(dersler)
        db.commit()

        print("✓ Seed tamamlandı.")
        print(f"  Kullanıcılar: {ogrenci.email}, {hoca.email}, {ogrenci_isleri.email}")
        print(f"  Dilekçe id: {petition.id} ({len(dersler)} ders)")
        print("  Şifre (hepsi): 123456")

    except Exception as e:
        db.rollback()
        print(f"✗ Seed hatası: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()
