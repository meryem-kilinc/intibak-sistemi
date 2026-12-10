"""
Eski belge sürümlerinin boş `sha256` değerlerini dosyalardan doldurur (migration 0002 sonrası, bir kez).

Yalnızca `sha256` yazılır (`boyut_bayt` boş kalır): değişmezlik kuralı, boş `sha256`'nın doldurulması
dışında hiçbir sütunun değişmesine izin vermez. Dosyası bulunamayan kayıtlar atlanır ve raporlanır.

Kullanım:
    DATABASE_URL=postgresql://kullanici@localhost:5432/intibak_kopya python scripts/sha256_doldur.py
    DATABASE_URL=... python scripts/sha256_doldur.py --uygula      # önce varsayılan olarak yalnızca raporlar
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from sqlalchemy.engine import make_url  # noqa: E402

from app.core import dosyalar  # noqa: E402
from app.core.ozet import dosya_ozeti  # noqa: E402
from app.database import SessionLocal, engine  # noqa: E402
from app.models import DocumentVersion  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--uygula", action="store_true", help="Değişiklikleri yaz (verilmezse yalnızca rapor)")
    args = ap.parse_args()

    url = make_url(str(engine.url))
    print(f"Hedef: {url.get_backend_name()} | veritabanı={url.database} | mod={'UYGULA' if args.uygula else 'RAPOR'}")
    kok = dosyalar.yukleme_dizini()
    db = SessionLocal()
    doldurulan = eksik = 0
    try:
        for surum in db.query(DocumentVersion).filter(DocumentVersion.sha256.is_(None)).order_by(DocumentVersion.id):
            yol = kok / surum.dosya_yolu
            if not yol.is_file():
                eksik += 1
                print(f"  EKSİK dosya: sürüm {surum.id} -> {surum.dosya_yolu}")
                continue
            if args.uygula:
                surum.sha256 = dosya_ozeti(yol)
            doldurulan += 1
        if args.uygula:
            db.commit()
        print(f"Doldurulacak/doldurulan: {doldurulan}; dosyası bulunamayan: {eksik}")
    finally:
        db.close()
    return 0 if eksik == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
