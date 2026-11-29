"""
Dilekçe belgeleri: yükleme, listeleme ve indirme.

Her dilekçede her belge türünden (transkript, ders içeriği) bir belge bulunur. Aynı türde yeni
belge yüklemek mevcut belgeyi değiştirir: yeni dosya diske yazılır, veritabanı kaydı yeni dosyayı
gösterecek şekilde güncellenir ve ancak commit başarılı olduktan sonra eski dosya silinir.
"""

import logging
from datetime import datetime
from typing import List

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core import dosyalar
from app.core.deps import get_current_user, require_ogrenci
from app.core.etiketler import (
    BELGE_TURU_KODLARI,
    EK_BILGI_DURUMU,
    EK_BILGI_ETIKETI,
    belge_turu_coz,
    durum_etiketi,
)
from app.database import get_db
from app.models import Document, DurumEnum, Petition, RolEnum, User
from app.schemas.documents import DocumentResponse

router = APIRouter()
logger = logging.getLogger(__name__)

TUR_ACIKLAMASI = "Belge türü: " + ", ".join(f"'{kod}'" for kod in BELGE_TURU_KODLARI.values())

# Öğrenci yalnızca dilekçe henüz incelemeye alınmamışken veya kendisinden ek bilgi istendiğinde
# belge yükleyebilir/değiştirebilir. Diğer bütün durumlarda (İnceleniyor, kararlar, arşiv) yükleme kapalıdır.
BELGE_YUKLENEBILIR_DURUMLAR = {DurumEnum.beklemede, EK_BILGI_DURUMU}


def _dilekce_getir(db: Session, petition_id: int, kullanici: User, kilitle: bool = False) -> Petition:
    """Dilekçeyi getirir; yoksa 404, öğrenci başkasının dilekçesine erişiyorsa 403 döner."""
    sorgu = db.query(Petition).filter(Petition.id == petition_id)
    if kilitle:
        sorgu = sorgu.with_for_update()
    petition = sorgu.first()
    if not petition:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"{petition_id} numaralı dilekçe bulunamadı.")
    if kullanici.rol == RolEnum.ogrenci and petition.ogrenci_id != kullanici.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Başka bir öğrenciye ait dilekçenin belgelerine erişim yetkiniz bulunmamaktadır.",
        )
    return petition


@router.post(
    "/{id}/documents",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Belge Yükle (Öğrenci)",
    description=(
        "Öğrencinin kendi dilekçesine PDF, JPG veya PNG belge yüklemesini sağlar (multipart/form-data). "
        "Aynı türde belge varsa yeni dosya eskisinin yerine geçer ve 200 döner; yeni belgede 201 döner. "
        f"Yalnızca 'Beklemede' veya '{EK_BILGI_ETIKETI}' durumundaki, arşivlenmemiş dilekçelere yüklenebilir; "
        "diğer durumlarda 409 döner."
    ),
    responses={
        200: {"description": "Aynı türdeki mevcut belge değiştirildi", "model": DocumentResponse},
        409: {"description": "Dilekçe belge yüklemeye uygun durumda değil veya arşivlenmiş"},
        413: {"description": "Dosya boyutu sınırı aşıldı"},
        415: {"description": "Desteklenmeyen dosya türü"},
    },
)
def belge_yukle(
    id: int,
    response: Response,
    tur: str = Form(..., description=TUR_ACIKLAMASI),
    dosya: UploadFile = File(..., description="PDF, JPG veya PNG; en fazla MAX_DOSYA_MB (varsayılan 10 MB)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_ogrenci),
):
    yeni_yol = None
    try:
        # Aynı dilekçeye eşzamanlı yüklemeler sıraya girsin diye dilekçe satırı kilitlenir (PostgreSQL).
        petition = _dilekce_getir(db, id, current_user, kilitle=True)
        if petition.arsivlendi:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Arşivlenmiş dilekçeye belge yüklenemez veya belge değiştirilemez.",
            )
        if petition.durum not in BELGE_YUKLENEBILIR_DURUMLAR or petition.degerlendirme_durumu == "kesin":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Dilekçe '{durum_etiketi(petition.durum)}' durumundayken belge yüklenemez veya değiştirilemez. "
                    f"Belge yalnızca '{durum_etiketi(DurumEnum.beklemede)}' veya '{EK_BILGI_ETIKETI}' "
                    "durumundaki dilekçelere yüklenebilir."
                ),
            )
        try:
            belge_turu = belge_turu_coz(tur)
        except ValueError as hata:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(hata))

        mevcutlar = (
            db.query(Document)
            .filter(Document.petition_id == petition.id, Document.tur == belge_turu)
            .all()
        )
        if len(mevcutlar) > 1:
            # Eski verilerde aynı türden birden fazla belge olabilir; hangisinin değişeceği tahmin edilmez.
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Bu dilekçede aynı türden birden fazla belge kaydı var; değiştirme işlemi yapılamadı.",
            )

        try:
            dosya_adi, yeni_yol = dosyalar.dosyayi_kaydet(dosya, petition.id)
        except dosyalar.DosyaHatasi as hata:
            raise HTTPException(status_code=hata.durum_kodu, detail=hata.mesaj)

        simdi = datetime.utcnow()
        eski_yol = None
        if mevcutlar:
            belge = mevcutlar[0]
            eski_yol = belge.dosya_yolu
            belge.dosya_adi = dosya_adi
            belge.dosya_yolu = yeni_yol
            belge.yuklenme_tarihi = simdi
            response.status_code = status.HTTP_200_OK
        else:
            belge = Document(
                petition_id=petition.id,
                tur=belge_turu,
                dosya_adi=dosya_adi,
                dosya_yolu=yeni_yol,
                yuklenme_tarihi=simdi,
            )
            db.add(belge)
        petition.guncelleme_tarihi = simdi
        db.commit()
    except HTTPException:
        db.rollback()
        dosyalar.dosyayi_sil(yeni_yol)
        raise
    except Exception:
        db.rollback()
        dosyalar.dosyayi_sil(yeni_yol)
        logger.exception("Dilekçe %s için belge kaydedilirken hata oluştu", id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Belge kaydedilemedi. Lütfen daha sonra tekrar deneyin.",
        )

    # Veritabanı artık yeni dosyayı gösteriyor; eski dosya ancak şimdi silinir.
    if eski_yol and eski_yol != yeni_yol:
        dosyalar.dosyayi_sil(eski_yol)
    db.refresh(belge)
    return belge


@router.get(
    "/{id}/documents",
    response_model=List[DocumentResponse],
    summary="Dilekçe Belgelerini Listele",
    description="Dilekçe sahibi öğrenci, öğretim elemanı ve öğrenci işleri görüntüleyebilir. Sunucu dosya yolu gösterilmez.",
)
def belgeleri_listele(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    petition = _dilekce_getir(db, id, current_user)
    return (
        db.query(Document)
        .filter(Document.petition_id == petition.id)
        .order_by(Document.tur, Document.yuklenme_tarihi.desc())
        .all()
    )


@router.get(
    "/{id}/documents/{document_id}/download",
    response_class=FileResponse,
    summary="Belge İndir",
    description="Listeleme ile aynı yetki kuralları geçerlidir. Belge bu dilekçeye ait değilse 404 döner.",
    responses={200: {"content": {"application/pdf": {}, "image/jpeg": {}, "image/png": {}}}},
)
def belge_indir(
    id: int,
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    petition = _dilekce_getir(db, id, current_user)
    belge = (
        db.query(Document)
        .filter(Document.id == document_id, Document.petition_id == petition.id)
        .first()
    )
    if not belge:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{document_id} numaralı belge bu dilekçede bulunamadı.",
        )

    yol = dosyalar.dosya_yolunu_coz(belge.dosya_yolu)
    if yol is None:
        logger.error("Belge %s kaydı var ancak dosyası bulunamadı", belge.id)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Belge dosyası sunucuda bulunamadı.")

    return FileResponse(
        yol,
        media_type=dosyalar.indirme_mime_turu(belge.dosya_yolu),
        filename=belge.dosya_adi,
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )
