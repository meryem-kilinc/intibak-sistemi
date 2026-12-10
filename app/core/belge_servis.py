"""
Belge sürümü servisi (Parser Model Taslağı v3 §3.1, İkinci Prototip Görev Bilgilendirmesi).

Yükleme endpoint'i dosyayı diske yazar, SHA-256'yı ve boyutu hesaplar, sonra `belge_surumu_ekle`'yi çağırır.
Fonksiyon yalnızca `flush` eder; işlemi çağıran bitirir. Eski dosya SİLİNMEZ (her sürümün `dosya_yolu`'ndaki dosya
kalır). `documents.dosya_adi/dosya_yolu`, her zaman en yüksek sürümü gösterir ("güncel belge").

Yeni sürüm eklenince belgenin eski analizleri "güncel sürümün analizi" olmaktan çıkar: `aday_analiz` yeni sürüm için
yeni bir başarılı analiz bulunana kadar `None` döner ve o belgeye bağlı Matching çalıştırmaları `analiz_guncel_degil`
nedeniyle geçersiz sayılır (hesaplanır, saklanmaz).

SQLite notu: Sürüm numarası çakışmasını yakalamak için `begin_nested()` (SAVEPOINT) kullanılır. Python'un sqlite3
sürücüsü dış işlemi yalnızca ilk INSERT/UPDATE/DELETE'te başlatır; oturumdaki ilk komut SAVEPOINT ise SQLite onu dış
işlem gibi ele alır ve RELEASE'te kalıcı yapar, sonraki rollback sürüm kaydını geri almaz. PostgreSQL'de bu sorun yok.
SQLite'ta (geliştirme veya test) gerçek geri alma için motorda `isolation_level=None` ve `begin` olayında açık `BEGIN`
gerekir (bkz. tests/conftest.py).
"""

import hashlib
import re
from datetime import datetime
from typing import Optional

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Document, DocumentVersion, User

_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class BelgeServisHatasi(Exception):
    kod = "belge_hatasi"


class GecersizSurumBilgisi(BelgeServisHatasi):
    kod = "gecersiz_surum_bilgisi"


class BelgeSurumuCakismasi(BelgeServisHatasi):
    """Aynı belge için aynı anda iki yükleme aynı sürüm numarasını almaya çalıştı; yeniden denenebilir."""
    kod = "belge_surumu_cakismasi"


def sha256_hesapla(veri: bytes) -> str:
    return hashlib.sha256(veri).hexdigest()


def _sonraki_surum_no(db: Session, belge_id: int) -> int:
    en_yuksek = db.query(func.max(DocumentVersion.surum_no)).filter(DocumentVersion.document_id == belge_id).scalar()
    return (en_yuksek or 0) + 1


def belge_surumu_ekle(db: Session, belge: Document, *, dosya_adi: str, dosya_yolu: str, sha256: str,
                      boyut_bayt: int, yukleyen: Optional[User] = None) -> DocumentVersion:
    if not isinstance(sha256, str) or not _SHA256.match(sha256):
        raise GecersizSurumBilgisi("sha256, 64 karakterlik küçük harfli onaltılık özet olmalıdır.")
    if isinstance(boyut_bayt, bool) or not isinstance(boyut_bayt, int) or boyut_bayt < 0:
        raise GecersizSurumBilgisi("boyut_bayt negatif olmayan tam sayı olmalıdır.")
    if not dosya_adi or not dosya_yolu:
        raise GecersizSurumBilgisi("dosya_adi ve dosya_yolu boş olamaz.")
    if belge.id is None:
        db.flush()
    try:
        with db.begin_nested():
            surum = DocumentVersion(
                document_id=belge.id, surum_no=_sonraki_surum_no(db, belge.id), dosya_adi=dosya_adi,
                dosya_yolu=dosya_yolu, sha256=sha256, boyut_bayt=boyut_bayt,
                yukleyen_id=yukleyen.id if yukleyen is not None else None, yuklenme_tarihi=datetime.utcnow())
            db.add(surum)
            db.flush()
    except IntegrityError as e:
        raise BelgeSurumuCakismasi("Sürüm numarası başka bir yükleme tarafından alındı; yeniden deneyin.") from e
    belge.dosya_adi, belge.dosya_yolu, belge.yuklenme_tarihi = dosya_adi, dosya_yolu, surum.yuklenme_tarihi
    db.flush()
    return surum
