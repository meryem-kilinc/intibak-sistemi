from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Petition, PetitionCourse, User, DurumEnum, RolEnum
from app.core.etiketler import EK_BILGI_DURUMU, EK_BILGI_ETIKETI, durum_coz
from app.schemas.petitions import (
    PetitionCreate,
    PetitionResponse,
    PetitionStatusUpdate,
)
from app.core.deps import (
    get_current_user,
    require_ogrenci,
    require_hoca,
    require_staff,
)

router = APIRouter()


@router.post(
    "/",
    response_model=PetitionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Yeni Dilekçe Oluştur (Öğrenci)",
    description="Öğrencinin ders intibak dilekçesini ve ilgili ders eşleştirmelerini aynı transaction içerisinde kaydeder.",
)
@router.post(
    "",
    response_model=PetitionResponse,
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
def create_petition(
    petition_in: PetitionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_ogrenci),
):
    """Yalnızca öğrenci rolündeki kullanıcının kendi adına yeni bir dilekçe ve ders kayıtları oluşturmasını sağlar."""
    try:
        new_petition = Petition(
            ogrenci_id=current_user.id,
            geldigi_universite=petition_in.geldigi_universite,
            geldigi_bolum=petition_in.geldigi_bolum,
            gelis_turu=petition_in.gelis_turu,
            aciklama=petition_in.aciklama,
            durum=DurumEnum.beklemede,
        )
        db.add(new_petition)
        db.flush()  # new_petition.id değerini almak için

        for course_in in petition_in.dersler:
            course = PetitionCourse(
                petition_id=new_petition.id,
                kaynak_ders_kodu=course_in.kaynak_ders_kodu,
                kaynak_ders_adi=course_in.kaynak_ders_adi,
                kaynak_akts=course_in.kaynak_akts,
                kaynak_not=course_in.kaynak_not,
                hedef_ders_kodu=course_in.hedef_ders_kodu,
                hedef_ders_adi=course_in.hedef_ders_adi,
            )
            db.add(course)

        db.commit()
        db.refresh(new_petition)
        return new_petition
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Dilekçe oluşturulurken veritabanı hatası oluştu: {str(e)}",
        )


@router.get(
    "/mine",
    response_model=List[PetitionResponse],
    summary="Öğrencinin Kendi Dilekçeleri",
    description="Giriş yapmış olan öğrencinin oluşturduğu tüm dilekçeleri yeniden eskiye listeler.",
)
@router.get(
    "/my",
    response_model=List[PetitionResponse],
    include_in_schema=False,
)
@router.get(
    "/me",
    response_model=List[PetitionResponse],
    include_in_schema=False,
)
def get_my_petitions(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_ogrenci),
):
    """Yalnızca öğrencinin kendi dilekçelerini kronolojik olarak (en yeni ilk) döner."""
    petitions = (
        db.query(Petition)
        .options(joinedload(Petition.dersler), joinedload(Petition.ogrenci))
        .filter(Petition.ogrenci_id == current_user.id)
        .order_by(Petition.olusturma_tarihi.desc())
        .all()
    )
    return petitions


@router.get(
    "/",
    response_model=List[PetitionResponse],
    summary="Tüm Dilekçeleri Listele (Hoca ve Öğrenci İşleri)",
    description="Hoca ve öğrenci işlerinin tüm dilekçeleri görüntülemesini sağlar. İsteğe bağlı durum filtresi uygulanabilir.",
)
@router.get(
    "",
    response_model=List[PetitionResponse],
    include_in_schema=False,
)
def list_all_petitions(
    durum: Optional[str] = Query(
        None,
        description=(
            "Filtrelenmek istenen dilekçe durumu. Frontend etiketi (ör. 'Ek Bilgi İstendi') "
            "veya enum değeri (ör. 'İade Edildi') kabul edilir."
        ),
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_staff),
):
    """Yetkili personelin (hoca, öğrenci işleri) sistemdeki dilekçeleri listelemesini sağlar."""
    query = (
        db.query(Petition)
        .options(joinedload(Petition.dersler), joinedload(Petition.ogrenci))
    )
    if durum:
        try:
            durum_filtresi = durum_coz(durum)
        except ValueError as hata:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(hata))
        query = query.filter(Petition.durum == durum_filtresi)

    petitions = query.order_by(Petition.olusturma_tarihi.desc()).all()
    return petitions


@router.get(
    "/{id}",
    response_model=PetitionResponse,
    summary="Dilekçe Detayı",
    description="Belirtilen ID'ye sahip dilekçenin detaylarını ve ders listesini döner.",
)
def get_petition_detail(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Dilekçe detayını döner. Öğrenci yalnızca kendi dilekçesini, hoca ve öğrenci işleri ise tümünü görebilir."""
    petition = (
        db.query(Petition)
        .options(joinedload(Petition.dersler), joinedload(Petition.ogrenci))
        .filter(Petition.id == id)
        .first()
    )
    if not petition:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{id} numaralı dilekçe bulunamadı.",
        )

    # Yetki kontrolü: Öğrenci yalnızca kendi dilekçesini görebilir
    if current_user.rol == RolEnum.ogrenci and petition.ogrenci_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Başka bir öğrenciye ait dilekçeyi görüntüleme yetkiniz bulunmamaktadır.",
        )

    return petition


@router.patch(
    "/{id}/status",
    response_model=PetitionResponse,
    summary="Dilekçe Durumunu Güncelle (Yalnızca Hoca)",
    description=(
        "Öğretim elemanının dilekçeyi onaylamasını, reddetmesini veya öğrenciden ek bilgi istemesini sağlar. "
        f"'{EK_BILGI_ETIKETI}' kararı backend'de iade_edildi durumu olarak saklanır."
    ),
)
@router.put(
    "/{id}/status",
    response_model=PetitionResponse,
    include_in_schema=False,
)
def update_petition_status(
    id: int,
    update_data: PetitionStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hoca),
):
    """Yalnızca hoca rolündeki personelin dilekçeyi 'Onaylandı', 'Reddedildi' veya 'Ek Bilgi İstendi' kararına bağlamasını sağlar."""
    petition = (
        db.query(Petition)
        .options(joinedload(Petition.dersler), joinedload(Petition.ogrenci))
        .filter(Petition.id == id)
        .first()
    )
    if not petition:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{id} numaralı dilekçe bulunamadı.",
        )

    # İzin verilen durumlar: Onaylandı, Reddedildi ve Ek Bilgi İstendi (backend: iade_edildi).
    # 'Beklemede' karar sonucu olarak verilemez.
    allowed_statuses = [
        DurumEnum.onaylandi,
        DurumEnum.reddedildi,
        EK_BILGI_DURUMU,
    ]
    if update_data.durum not in allowed_statuses or update_data.durum == DurumEnum.beklemede:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "Geçersiz durum güncellemesi. Karar sonucu olarak yalnızca 'Onaylandı', 'Reddedildi' "
                f"veya '{EK_BILGI_ETIKETI}' seçilebilir. 'Beklemede' durumu bir karar sonucu değildir."
            ),
        )

    petition.durum = update_data.durum
    if update_data.hoca_notu is not None:
        petition.hoca_notu = update_data.hoca_notu

    petition.guncelleme_tarihi = datetime.utcnow()

    db.commit()
    db.refresh(petition)
    return petition
