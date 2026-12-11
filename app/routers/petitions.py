import logging
from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Document, DosyaTurEnum, Petition, PetitionCourse, User, DurumEnum, KararEnum, RolEnum
from app.core import dosyalar
from app.core.parser_uygunluk import guncel_surum, varsayilan_gerekli_turler
from app.core.etiketler import (
    EK_BILGI_DURUMU,
    EK_BILGI_ETIKETI,
    GEREKCE_ZORUNLU_KARARLAR,
    belge_turu_kodu,
    durum_coz,
    karar_coz,
)
from app.schemas.petitions import (
    DegerlendirmeIslemEnum,
    DegerlendirmeIstek,
    DegerlendirmeResponse,
    PetitionCreate,
    PetitionResponse,
    PetitionStatusUpdate,
)
from app.core.deps import (
    get_current_user,
    require_ogrenci,
    require_ogrenci_isleri,
    require_hoca,
    require_staff,
)

router = APIRouter()
logger = logging.getLogger(__name__)

# Petition.degerlendirme_durumu değerleri
DEGERLENDIRME_TASLAK = "taslak"
DEGERLENDIRME_KESIN = "kesin"


def _ogrenci_gorunumu(petition: Petition) -> PetitionResponse:
    """Öğrenciye, öğretim elemanının taslak kararlarını göstermeyen yanıtı üretir.

    Frontend kuralıyla aynı: değerlendirme kesinleştiyse bütün kararlar ve intibak sınıfı görünür;
    ek bilgi istendiyse yalnızca 'ek_belge' kararı verilen dersler ve gerekçeleri görünür;
    diğer durumlarda bütün dersler 'karar bekliyor' olarak döner.

    `hoca_notu` gizlenmez: öğrenciye gösterilen genel açıklamadır (iç değerlendirme notu değildir).
    """
    yanit = PetitionResponse.model_validate(petition)
    if petition.degerlendirme_durumu == DEGERLENDIRME_KESIN:
        return yanit
    ek_bilgi_istendi = petition.durum == EK_BILGI_DURUMU
    for ders in yanit.dersler:
        if not (ek_bilgi_istendi and ders.karar == KararEnum.ek_belge):
            ders.karar = None
            ders.gerekce = None
    yanit.intibak_sinifi = None
    return yanit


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
    except Exception:
        db.rollback()
        # Teknik ayrıntılar (SQL, bağlantı bilgisi vb.) yalnızca sunucu loguna yazılır; istemciye genel mesaj döner.
        logger.exception("Öğrenci %s için dilekçe oluşturulurken hata oluştu", current_user.id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Dilekçe kaydedilemedi. Lütfen daha sonra tekrar deneyin.",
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
    return [_ogrenci_gorunumu(p) for p in petitions]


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

    if current_user.rol == RolEnum.ogrenci:
        return _ogrenci_gorunumu(petition)
    return petition


@router.patch(
    "/{id}/status",
    response_model=PetitionResponse,
    summary="Dilekçeyi İncelemeye Al (Yalnızca Hoca)",
    description=(
        "Dilekçeyi 'İnceleniyor' durumuna alır. Nihai kararlar (Onaylandı, Reddedildi, Kısmen Onaylandı) "
        f"ve '{EK_BILGI_ETIKETI}' kararı bu endpoint ile verilemez; PUT /petitions/{{id}}/degerlendirme kullanılır. "
        "Arşivlenmiş veya değerlendirmesi kesinleşmiş dilekçe için 409 döner."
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
    """Yalnızca hoca rolündeki personelin dilekçeyi 'İnceleniyor' durumuna almasını sağlar.

    Değerlendirme akışının atlanmaması için karar durumları şemada (PetitionStatusUpdate) reddedilir.
    """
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

    # Arşiv kontrolü PUT /degerlendirme ve belge yükleme ile aynıdır; hiçbir alan değiştirilmeden 409 döner.
    if petition.arsivlendi:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Arşivlenmiş dilekçenin durumu değiştirilemez.",
        )
    if petition.degerlendirme_durumu == DEGERLENDIRME_KESIN:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Değerlendirmesi kesinleştirilmiş dilekçenin durumu değiştirilemez.",
        )

    petition.durum = update_data.durum
    if update_data.hoca_notu is not None:
        petition.hoca_notu = update_data.hoca_notu

    petition.guncelleme_tarihi = datetime.utcnow()

    db.commit()
    db.refresh(petition)
    return petition


def _nihai_durum(kararlar: List[Optional[KararEnum]]) -> DurumEnum:
    """Kesinleştirilen ders kararlarından dilekçenin nihai durumunu hesaplar.

    Frontend ile aynı kural: uygun ders sayısı toplama eşitse Onaylandı, sıfırsa Reddedildi,
    arada ise Kısmen Onaylandı. 'ek_belge' kararı uygun sayılmaz.
    """
    uygun = sum(1 for karar in kararlar if karar == KararEnum.uygun)
    if uygun == len(kararlar):
        return DurumEnum.onaylandi
    if uygun == 0:
        return DurumEnum.reddedildi
    return DurumEnum.kismen_onaylandi


# Kesinleştirmeden önce dilekçede bulunması gereken belgeler: transkript ve KSÜ hedef ders paketi
# (`hedef_ders_icerigi`). Parser API ve Matching uygunluğu ile aynı tek kaynaktan gelir. Kaynak üniversite ders
# paketi (`ders_icerigi`, ilk prototipteki "Onaylı Ders İçerikleri") isteğe bağlıdır ve hedef paketin yerine geçmez.
ZORUNLU_BELGE_TURLERI = tuple(varsayilan_gerekli_turler())


def _eksik_zorunlu_belgeler(db: Session, petition_id: int) -> List[str]:
    """Dilekçede bulunmayan zorunlu belge türlerini frontend anahtarlarıyla döner.

    Yalnızca bu dilekçeye ait belge kayıtları sayılır. Parser API ile aynı güncel sürüm mantığı kullanılır:
    belgenin güncel (en yüksek numaralı) sürümü yoksa veya o sürümün dosyası sunucuda bulunamıyorsa
    (silinmiş, yükleme klasörü dışını gösteriyor) belge eksik kabul edilir; eski bir sürümün dosyası sayılmaz.
    """
    belgeler = (
        db.query(Document)
        .filter(Document.petition_id == petition_id, Document.tur.in_(ZORUNLU_BELGE_TURLERI))
        .all()
    )
    mevcut_turler = set()
    for belge in belgeler:
        surum = guncel_surum(db, belge.id)
        if surum is not None and dosyalar.dosya_yolunu_coz(surum.dosya_yolu) is not None:
            mevcut_turler.add(belge.tur)
        else:
            logger.warning("Belge %s (dilekçe %s) kaydı var ancak güncel sürümü veya dosyası bulunamadı",
                           belge.id, petition_id)
    return [belge_turu_kodu(tur) for tur in ZORUNLU_BELGE_TURLERI if tur not in mevcut_turler]


def _kaynak_paket_notu(db: Session, petition_id: int, eksikler: List[str]) -> str:
    """Hedef paket eksik ama kaynak üniversite paketi (`ders_icerigi`) yüklüyse karışıklığı önleyen açıklama."""
    if belge_turu_kodu(DosyaTurEnum.hedef_ders_icerigi) not in eksikler:
        return ""
    kaynak_var = db.query(Document.id).filter(
        Document.petition_id == petition_id, Document.tur == DosyaTurEnum.ders_icerigi
    ).first()
    if kaynak_var is None:
        return ""
    return (
        f" Dilekçedeki '{belge_turu_kodu(DosyaTurEnum.ders_icerigi)}' belgesi kaynak üniversitenin ders paketidir; "
        f"KSÜ hedef ders paketinin ('{belge_turu_kodu(DosyaTurEnum.hedef_ders_icerigi)}') yerine geçmez."
    )


@router.put(
    "/{id}/degerlendirme",
    response_model=DegerlendirmeResponse,
    summary="Dilekçeyi Değerlendir (Yalnızca Hoca)",
    description=(
        "Ders kararlarını kaydeder. `islem`: 'taslak' (kararlar kaydedilir, dilekçe kesinleşmez), "
        f"'ek_bilgi' (öğrenciden ek belge istenir, durum '{EK_BILGI_ETIKETI}' olur), "
        "'kesinlestir' (nihai durum ders kararlarından hesaplanır, değerlendirme kilitlenir; "
        "transkript ve KSÜ hedef ders paketi (`hedef_ders_icerikleri`) belgelerinin güncel sürümleri yüklenmiş "
        "olmalıdır; kaynak üniversite ders paketi (`ders_icerikleri`) isteğe bağlıdır). "
        "Değerlendiren öğretim elemanı JWT'den alınır."
    ),
)
def degerlendir(
    id: int,
    istek: DegerlendirmeIstek,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hoca),
):
    """Değerlendirmeyi tek transaction içinde kaydeder; herhangi bir hatada rollback yapılır."""
    try:
        # Eşzamanlı iki değerlendirme çakışmasın diye satır kilitlenir (PostgreSQL: SELECT ... FOR UPDATE).
        petition = db.query(Petition).filter(Petition.id == id).with_for_update().first()
        if not petition:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"{id} numaralı dilekçe bulunamadı.",
            )
        if petition.arsivlendi:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Arşivlenmiş dilekçe değerlendirilemez.",
            )
        if petition.degerlendirme_durumu == DEGERLENDIRME_KESIN:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Bu dilekçenin değerlendirmesi kesinleştirilmiş; artık değiştirilemez.",
            )

        dersler = {ders.id: ders for ders in petition.dersler}
        yabanci = sorted(k.ders_id for k in istek.dersler if k.ders_id not in dersler)
        if yabanci:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Şu ders ID'leri {id} numaralı dilekçeye ait değil: {yabanci}.",
            )

        # Kararların değerlendirme sonrasındaki hâli (istekte olmayan dersler mevcut kararını korur)
        yeni_kararlar = {ders_id: (karar_coz(ders.karar), ders.gerekce) for ders_id, ders in dersler.items()}
        for k in istek.dersler:
            yeni_kararlar[k.ders_id] = (k.karar, k.gerekce)

        # Taslakta gerekçe zorunlu değildir (frontend taslağı yarım hâliyle kaydedebilir).
        # Ek bilgi isteğinde ve kesinleştirmede 'uygun_degil' ve 'ek_belge' kararlarında zorunludur.
        eksik_gerekce = sorted(
            ders_id for ders_id, (karar, gerekce) in yeni_kararlar.items()
            if karar in GEREKCE_ZORUNLU_KARARLAR and not (gerekce or "").strip()
        )
        if eksik_gerekce and istek.islem != DegerlendirmeIslemEnum.taslak:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"'uygun_degil' ve 'ek_belge' kararlarında gerekçe zorunludur. Eksik dersler: {eksik_gerekce}.",
            )

        kararlar = [karar for karar, _ in yeni_kararlar.values()]
        if istek.islem == DegerlendirmeIslemEnum.ek_bilgi and KararEnum.ek_belge not in kararlar:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Ek bilgi istemek için en az bir derste 'ek_belge' kararı verilmelidir.",
            )
        if istek.islem == DegerlendirmeIslemEnum.kesinlestir:
            bekleyen = sorted(ders_id for ders_id, (karar, _) in yeni_kararlar.items() if karar is None)
            if bekleyen:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Kesinleştirmek için bütün derslere karar verilmelidir. Karar bekleyen dersler: {bekleyen}.",
                )
            eksik_belgeler = _eksik_zorunlu_belgeler(db, petition.id)
            if eksik_belgeler:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=(
                        "Kesinleştirmek için transkript ve KSÜ hedef ders paketi belgeleri yüklenmiş olmalıdır. "
                        f"Eksik veya dosyası sunucuda bulunamayan belgeler: {eksik_belgeler}."
                        + _kaynak_paket_notu(db, petition.id, eksik_belgeler)
                    ),
                )

        # ── Doğrulamalar tamamlandı: değişiklikler uygulanır ──
        simdi = datetime.utcnow()
        for k in istek.dersler:
            ders = dersler[k.ders_id]
            ders.karar = k.karar or KararEnum.bekliyor
            ders.gerekce = k.gerekce

        if istek.intibak_sinifi is not None:
            petition.intibak_sinifi = str(istek.intibak_sinifi)
        if istek.hoca_notu is not None:
            petition.hoca_notu = istek.hoca_notu
        petition.degerlendiren_id = current_user.id

        if istek.islem == DegerlendirmeIslemEnum.taslak:
            petition.degerlendirme_durumu = DEGERLENDIRME_TASLAK
            if petition.durum == DurumEnum.beklemede:
                petition.durum = DurumEnum.inceleniyor
        elif istek.islem == DegerlendirmeIslemEnum.ek_bilgi:
            petition.degerlendirme_durumu = DEGERLENDIRME_TASLAK
            petition.durum = EK_BILGI_DURUMU
        else:
            petition.degerlendirme_durumu = DEGERLENDIRME_KESIN
            petition.degerlendirme_tarihi = simdi
            petition.durum = _nihai_durum(kararlar)

        petition.guncelleme_tarihi = simdi
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        logger.exception("Dilekçe %s değerlendirilirken hata oluştu", id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Değerlendirme kaydedilemedi. Lütfen daha sonra tekrar deneyin.",
        )

    return (
        db.query(Petition)
        .options(joinedload(Petition.dersler), joinedload(Petition.ogrenci))
        .filter(Petition.id == id)
        .populate_existing()
        .first()
    )


@router.post(
    "/{id}/arsiv",
    response_model=PetitionResponse,
    summary="Dilekçeyi Arşivle (Yalnızca Öğrenci İşleri)",
    description=(
        "Değerlendirmesi kesinleşmiş dilekçeyi arşivler. Dilekçenin nihai karar durumu değişmez; "
        "yalnızca arsivlendi, arsivlenme_tarihi ve arsivleyen_id alanları kaydedilir. Arşivleyen JWT'den alınır. "
        "Belgeler silinmez; arşivlenmiş dilekçeye belge yüklenemez ve değerlendirme yapılamaz. "
        "Kesinleşmemiş veya zaten arşivlenmiş dilekçe için 409 döner."
    ),
    responses={404: {"description": "Dilekçe bulunamadı"}, 409: {"description": "Dilekçe arşivlenemez"}},
)
def arsivle(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_ogrenci_isleri),
):
    """Arşivlemeyi tek transaction içinde yapar; herhangi bir hatada rollback yapılır."""
    try:
        # Eşzamanlı iki arşivleme isteği çakışmasın diye satır kilitlenir (PostgreSQL: SELECT ... FOR UPDATE).
        petition = db.query(Petition).filter(Petition.id == id).with_for_update().first()
        if not petition:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"{id} numaralı dilekçe bulunamadı.",
            )
        if petition.arsivlendi:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Bu dilekçe zaten arşivlenmiş.",
            )
        if petition.degerlendirme_durumu != DEGERLENDIRME_KESIN:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Yalnızca değerlendirmesi kesinleşmiş dilekçeler arşivlenebilir.",
            )

        # Nihai karar durumu (petition.durum) bilerek değiştirilmez; arşiv bilgisi ayrı alanlarda tutulur.
        simdi = datetime.utcnow()
        petition.arsivlendi = True
        petition.arsivlenme_tarihi = simdi
        petition.arsivleyen_id = current_user.id
        petition.guncelleme_tarihi = simdi
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        logger.exception("Dilekçe %s arşivlenirken hata oluştu", id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Dilekçe arşivlenemedi. Lütfen daha sonra tekrar deneyin.",
        )

    return (
        db.query(Petition)
        .options(joinedload(Petition.dersler), joinedload(Petition.ogrenci))
        .filter(Petition.id == id)
        .populate_existing()
        .first()
    )
