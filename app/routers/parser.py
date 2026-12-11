"""
Parser Agent API'si (`/api/v1`): çalıştırma, ham sonuçlar, düzeltmeler ve onay.

Kurallar (İkinci Prototip İş Akışı §4–§5, Parser–Matching sözleşmesi §3):
    - Öğrenci bu endpoint'lerin hiçbirine erişemez (403). Öğrenci işleri yalnızca okur; çalıştırma, düzeltme ve
      onay yalnızca öğretim elemanınındır (`hoca`).
    - Parser senkron çalışır; bir istekteki bütün analizler tek işlemde kaydedilir. Parser okuyamadığı belgede
      hata fırlatmaz, `basarisiz` çıktı döner: bu çıktı da ham çıktı olarak saklanır ve hata kodu analize yazılır.
    - Ham çıktı hiç değişmez. Düzeltmeler ve onaylar yalnızca eklenir (servis katmanı + `degismezlik`).
    - Veritabanı kuralları `app.core.parser_servis`, belge/analiz güncelliği `app.core.parser_uygunluk`,
      düzeltilmiş görünüm `app.core.parser_gorunum` içindedir; bu modül yalnızca HTTP'ye çevirir.
    - Hata yanıtlarında `detail` insana gösterilecek metindir (frontend bunu okur); makinenin ayırt etmesi için
      hata kodu ayrıca `X-Hata-Kodu` başlığında döner.

Arşivlenmiş dilekçede çalıştırma, düzeltme ve onay yapılamaz (409); okuma serbesttir.
"""

import logging
from types import SimpleNamespace
from typing import Dict, List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.agents.parser import ayristir
from app.agents.parser.sozlesme import BelgeTuru, HataKodu, ParserGirdisi
from app.core import dosyalar
from app.core import parser_servis as servis
from app.core.deps import require_hoca, require_staff
from app.core.etiketler import belge_turu_coz, belge_turu_kodu
from app.core.parser_gorunum import BELGE_ALANLARI, GorunumHatasi, analiz_gorunumu
from app.core.parser_uygunluk import ONAY_GECERSIZ, ONAY_YOK, aday_analiz, guncel_surum, varsayilan_gerekli_turler
from app.database import get_db
from app.models import (
    BASARILI_ANALIZ_DURUMLARI, AnalizDurumEnum, AyrismaDurumuEnum, Document, DocumentVersion, DosyaTurEnum,
    DuzeltmeTuruEnum, ParserAnaliz, ParserDuzeltme, ParserOnay, Petition, User,
)
from app.schemas.parser import (
    DuzeltmeKaydetIstegi, DuzeltmeKaydetResponse, DuzeltmeListesiResponse, DuzeltmeResponse, KullaniciOzeti,
    OnayDurumuResponse, OnayIstegi, OnayKaydi, ParserRunBaslatIstegi, ParserRunBaslatResponse, ParserRunIslemi,
    ParserRunResponse, ParserSonucResponse,
)

router = APIRouter()
logger = logging.getLogger(__name__)

# Belge türü -> Parser'ın belge türü. Kaynak ve hedef ders paketleri aynı ayrıştırıcıyla okunur.
PARSER_BELGE_TURU = {
    DosyaTurEnum.transkript: BelgeTuru.transkript,
    DosyaTurEnum.hedef_ders_icerigi: BelgeTuru.ders_bilgi_paketi,
    DosyaTurEnum.ders_icerigi: BelgeTuru.ders_bilgi_paketi,
}
# İş akışı §2: transkript ve KSÜ hedef ders paketi zorunlu, kaynak üniversite ders paketi isteğe bağlı.
# Kesinleştirme (`petitions.ZORUNLU_BELGE_TURLERI`) ve Matching uygunluğu ile aynı tek kaynak.
PARSER_ZORUNLU_TURLER = tuple(varsayilan_gerekli_turler())
PARSER_ISTEGE_BAGLI_TURLER = (DosyaTurEnum.ders_icerigi,)

HATA_ACIKLAMALARI: Dict[str, str] = {
    HataKodu.dosya_bulunamadi.value: "Belge dosyası sunucuda bulunamadı.",
    HataKodu.bos_dosya.value: "Belge dosyası boş.",
    HataKodu.pdf_degil.value: "Dosya PDF değil.",
    HataKodu.bozuk_pdf.value: "PDF dosyası bozuk veya okunamıyor.",
    HataKodu.sifreli_pdf.value: "PDF parola korumalı olduğu için açılamadı.",
    HataKodu.bos_pdf.value: "PDF'te okunabilir sayfa veya içerik yok.",
    HataKodu.goruntu_tabanli_pdf.value: "PDF taranmış (görüntü tabanlı); metin içermediği için okunamadı.",
    HataKodu.metin_cozulemedi.value: "PDF'teki metin, yazı tipi kodlaması nedeniyle çözülemedi.",
    HataKodu.sayfa_siniri_asildi.value: "Belge, işlenebilecek en fazla sayfa sayısını aşıyor.",
    HataKodu.ders_bulunamadi.value: "Belgede ders bulunamadı.",
    HataKodu.belge_turu_uyumsuz.value: "Belge, beklenen belge türüne benzemiyor (ör. transkript yerine ders kataloğu).",
    HataKodu.beklenmeyen_hata.value: "Belge işlenirken beklenmeyen bir hata oluştu.",
}

# Onay geçersizlik nedenleri (GET .../approval). Matching uygunluğuyla aynı kodlar kullanılır.
BELGE_SURUMU_GUNCEL_DEGIL = "belge_surumu_guncel_degil"
ANALIZ_BASARILI_DEGIL = "analiz_basarili_degil"
ANALIZ_GUNCEL_DEGIL = "analiz_guncel_degil"


# ── Yardımcılar ─────────────────────────────────────────────────────────────────

def _hata(durum_kodu: int, kod: str, mesaj: str) -> HTTPException:
    return HTTPException(status_code=durum_kodu, detail=mesaj, headers={"X-Hata-Kodu": kod})


def _dilekce_getir(db: Session, petition_id: int, kilitle: bool = False) -> Petition:
    sorgu = db.query(Petition).filter(Petition.id == petition_id)
    if kilitle:
        sorgu = sorgu.with_for_update()
    petition = sorgu.first()
    if petition is None:
        raise _hata(status.HTTP_404_NOT_FOUND, "dilekce_bulunamadi", f"{petition_id} numaralı dilekçe bulunamadı.")
    return petition


def _arsiv_denetle(petition: Petition) -> None:
    if petition.arsivlendi:
        raise _hata(status.HTTP_409_CONFLICT, "dilekce_arsivlendi",
                    "Arşivlenmiş dilekçede Parser çalıştırılamaz, düzeltme veya onay yapılamaz.")


def _analiz_getir(db: Session, analiz_id: int) -> ParserAnaliz:
    analiz = db.get(ParserAnaliz, analiz_id)
    if analiz is None:
        raise _hata(status.HTTP_404_NOT_FOUND, "analiz_bulunamadi", f"{analiz_id} numaralı Parser analizi bulunamadı.")
    return analiz


def _kullanici(u: Optional[User]) -> Optional[KullaniciOzeti]:
    return KullaniciOzeti(id=u.id, ad_soyad=u.ad_soyad) if u is not None else None


def _kullanicilar(db: Session, idler) -> Dict[int, User]:
    idler = {i for i in idler if i is not None}
    if not idler:
        return {}
    return {u.id: u for u in db.query(User).filter(User.id.in_(idler)).all()}


def _hata_kodu(analiz: ParserAnaliz) -> Optional[str]:
    if analiz.hata_kodu:
        return analiz.hata_kodu
    ham = analiz.ham_cikti
    return ham.cikti.get("hata_kodu") if ham is not None and isinstance(ham.cikti, dict) else None


def _onay_durumu(db: Session, analiz: ParserAnaliz) -> dict:
    """Onay geçmişi ile güncel onay geçerliliği ayrı hesaplanır.

    Onay, Matching için ancak şu üçü birlikte sağlanırsa geçerlidir: analizin güncel düzeltme sürümü onaylanmış,
    analizin belge sürümü belgenin güncel sürümü, analiz o sürümün en son başarılı analizi (`aday_analiz`)."""
    surum = analiz.belge_surumu
    guncel = guncel_surum(db, surum.document_id)
    belge_guncel = guncel is not None and guncel.id == surum.id
    aday = aday_analiz(db, surum.document_id)
    analiz_guncel = aday is not None and aday.id == analiz.id
    onaylar: List[ParserOnay] = (
        db.query(ParserOnay).filter(ParserOnay.analysis_id == analiz.id)
        .order_by(ParserOnay.onay_tarihi, ParserOnay.id).all()
    )
    surume_onay = any(o.duzeltme_surumu == analiz.duzeltme_surumu for o in onaylar)
    if not belge_guncel:
        neden = BELGE_SURUMU_GUNCEL_DEGIL
    elif analiz.durum not in BASARILI_ANALIZ_DURUMLARI:
        neden = ANALIZ_BASARILI_DEGIL
    elif not analiz_guncel:
        neden = ANALIZ_GUNCEL_DEGIL
    elif not onaylar:
        neden = ONAY_YOK
    elif not surume_onay:
        neden = ONAY_GECERSIZ
    else:
        neden = None
    return {
        "onaylar": onaylar, "belge_guncel": belge_guncel, "analiz_guncel": analiz_guncel,
        "onay_gecerli": neden is None, "neden": neden,
    }


def _run_yaniti(db: Session, analiz: ParserAnaliz, onay: Optional[dict] = None) -> ParserRunResponse:
    onay = onay or _onay_durumu(db, analiz)
    surum: DocumentVersion = analiz.belge_surumu
    belge: Document = surum.belge
    ham = analiz.ham_cikti
    hata_kodu = _hata_kodu(analiz)
    baslatan = db.get(User, analiz.baslatan_id) if analiz.baslatan_id else None
    return ParserRunResponse(
        analiz_id=analiz.id, petition_id=analiz.petition_id, belge_id=belge.id,
        belge_turu=belge_turu_kodu(belge.tur), parser_belge_turu=PARSER_BELGE_TURU[belge.tur].value,
        belge_surumu_id=surum.id, belge_surum_no=surum.surum_no, belge_surumu_guncel=onay["belge_guncel"],
        analiz_guncel=onay["analiz_guncel"], durum=analiz.durum.value,
        ayrisma_durumu=ham.ayrisma_durumu.value if ham is not None else None,
        parser_surumu=ham.parser_surumu if ham is not None else None,
        sozlesme_surumu=ham.sozlesme_surumu if ham is not None else None,
        hata_kodu=hata_kodu, hata_aciklamasi=HATA_ACIKLAMALARI.get(hata_kodu) if hata_kodu else None,
        duzeltme_surumu=analiz.duzeltme_surumu, baslatan=_kullanici(baslatan),
        olusturma_tarihi=analiz.olusturma_tarihi, baslangic_tarihi=analiz.baslangic_tarihi,
        bitis_tarihi=analiz.bitis_tarihi, onay_var=bool(onay["onaylar"]), onay_gecerli=onay["onay_gecerli"],
    )


def _duzeltme_yanitlari(db: Session, kayitlar: List[ParserDuzeltme]) -> List[DuzeltmeResponse]:
    kullanicilar = _kullanicilar(db, (k.duzelten_id for k in kayitlar))
    return [
        DuzeltmeResponse(
            duzeltme_id=k.id, surum_no=k.surum_no, tur=k.tur.value,
            ders_kaynagi=k.ders_kaynagi.value if k.ders_kaynagi is not None else None,
            ders_sirasi=k.ders_sirasi, uyari_sirasi=k.uyari_sirasi, alan=k.alan, eski_deger=k.eski_deger,
            yeni_deger=k.yeni_deger, gerekce=k.gerekce, duzelten=_kullanici(kullanicilar.get(k.duzelten_id)),
            duzeltme_tarihi=k.duzeltme_tarihi,
        )
        for k in kayitlar
    ]


def _onay_yaniti(db: Session, analiz: ParserAnaliz) -> OnayDurumuResponse:
    durum = _onay_durumu(db, analiz)
    onaylar = durum["onaylar"]
    kullanicilar = _kullanicilar(db, (o.onaylayan_id for o in onaylar))
    son = onaylar[-1] if onaylar else None
    return OnayDurumuResponse(
        analiz_id=analiz.id, onay_var=son is not None,
        onaylayan=_kullanici(kullanicilar.get(son.onaylayan_id)) if son else None,
        onay_tarihi=son.onay_tarihi if son else None,
        onaylanan_duzeltme_surumu=son.duzeltme_surumu if son else None,
        guncel_duzeltme_surumu=analiz.duzeltme_surumu, belge_surumu_guncel=durum["belge_guncel"],
        analiz_guncel=durum["analiz_guncel"], onay_gecerli=durum["onay_gecerli"], gecersizlik_nedeni=durum["neden"],
        onay_gecmisi=[
            OnayKaydi(onay_id=o.id, duzeltme_surumu=o.duzeltme_surumu,
                      onaylayan=_kullanici(kullanicilar.get(o.onaylayan_id)), onay_tarihi=o.onay_tarihi)
            for o in onaylar
        ],
    )


def _parser_calistir(db: Session, belge: Document, surum: DocumentVersion, kullanici: User) -> ParserAnaliz:
    """Tek belge sürümü için analiz oluşturur, Parser'ı çalıştırır ve sonucu kaydeder (flush; commit çağıranda)."""
    analiz = servis.analiz_olustur(db, surum.id, kullanici, istek_petition_id=belge.petition_id)
    servis.analizi_baslat(db, analiz)
    yol = dosyalar.dosya_yolunu_coz(surum.dosya_yolu)
    if yol is None:
        # Parser'a hiç gidilmez (yükleme klasörü dışı veya kayıp dosya): çıktı yok, yalnızca hata kodu.
        logger.warning("Belge %s sürüm %s: dosya bulunamadı", belge.id, surum.id)
        return servis.analizi_basarisiz_yap(db, analiz, HataKodu.dosya_bulunamadi.value)
    try:
        cikti = ayristir(ParserGirdisi(belge_turu=PARSER_BELGE_TURU[belge.tur], dosya_yolu=str(yol),
                                       belge_id=belge.id)).sozlesme_json()
        servis.analizi_basarili_bitir(
            db, analiz, cikti=cikti, belge_turu=cikti["belge_turu"], parser_surumu=cikti["parser_surumu"],
            sozlesme_surumu=cikti["sozlesme_surumu"], ayrisma_durumu=AyrismaDurumuEnum(cikti["ayrisma_durumu"]),
        )
        if cikti.get("hata_kodu"):
            # GEÇİCİ: servis `analizi_basarili_bitir(hata_kodu=...)` parametresini alınca (Miray, M-1) hata kodu
            # aynı çağrıda verilecek ve bu satır kaldırılacak. `hata_kodu` analizde güncellenebilir sütundur.
            analiz.hata_kodu = HataKodu(cikti["hata_kodu"]).value
            db.flush()
    except Exception:
        logger.exception("Belge %s sürüm %s Parser ile işlenirken beklenmeyen hata", belge.id, surum.id)
        if analiz.durum not in (AnalizDurumEnum.bekliyor, AnalizDurumEnum.isleniyor):
            raise
        servis.analizi_basarisiz_yap(db, analiz, HataKodu.beklenmeyen_hata.value)
    return analiz


def _servis_hatasi(hata: servis.ParserServisHatasi) -> HTTPException:
    if isinstance(hata, servis.SurumCakismasi):
        return _hata(status.HTTP_409_CONFLICT, hata.kod,
                     f"{hata} Sayfayı yenileyip güncel sürüm üzerinden tekrar deneyin.")
    if isinstance(hata, (servis.AnalizOnaylanamaz, servis.OnayZatenVar)):
        return _hata(status.HTTP_409_CONFLICT, hata.kod, str(hata))
    if isinstance(hata, servis.GecersizDuzeltme):
        return _hata(status.HTTP_422_UNPROCESSABLE_ENTITY, hata.kod, str(hata))
    if isinstance(hata, servis.AnalizBulunamadi):
        return _hata(status.HTTP_404_NOT_FOUND, hata.kod, str(hata))
    return _hata(status.HTTP_422_UNPROCESSABLE_ENTITY, hata.kod, str(hata))


_LISTE_ALANLARI = ("haftalik_konular", "ogrenme_ciktilari")


def _deger_kurallari(girdi) -> None:
    """GEÇİCİ (Miray'ın M-2 servis denetimleri gelene kadar): servisin bugün denetlemediği değer kuralları.
    Kurallar servisin `_deger_dogrula` fonksiyonundan alınır; burada yalnızca eksik kalan durumlar eklenir."""
    if girdi.tur == DuzeltmeTuruEnum.ders_ekleme:
        for alan, deger in girdi.yeni_deger.items():
            servis._deger_dogrula(alan, deger)
            if alan in _LISTE_ALANLARI and deger == []:
                raise servis.GecersizDuzeltme(f"{alan} boş liste olamaz; bilgi yoksa null verin.")
        if not (girdi.yeni_deger.get("ders_kodu") or girdi.yeni_deger.get("ders_adi")):
            raise servis.GecersizDuzeltme("Eklenen derste ders_kodu veya ders_adi alanlarından en az biri dolu olmalıdır.")
    elif girdi.tur == DuzeltmeTuruEnum.alan_duzeltme and girdi.alan in _LISTE_ALANLARI and girdi.yeni_deger == []:
        raise servis.GecersizDuzeltme(f"{girdi.alan} boş liste olamaz; bilgi yoksa null verin.")


# ── A. Parser çalıştırmasını başlatma ───────────────────────────────────────────

@router.post(
    "/petitions/{id}/parser-runs",
    response_model=ParserRunBaslatResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Parser çalıştır (Öğretim elemanı)",
    description=(
        "Dilekçenin transkriptini ve KSÜ hedef ders bilgi paketini (zorunlu) ve varsa kaynak üniversite ders "
        "bilgi paketini (isteğe bağlı) ayrı ayrı analiz eder. Her belgenin GÜNCEL sürümü işlenir. Güncel sürümünde "
        "zaten analizi olan belge atlanır (`islem='mevcut'`); yeniden analiz için türü `yeniden_calistir` "
        "listesinde verin. Önceki analizler silinmez. En az bir analiz oluşturulduysa 201, hiçbiri "
        "oluşturulmadıysa 200 döner."
    ),
    responses={
        200: {"description": "Bütün belgelerin güncel sürümü zaten analiz edilmiş; yeni analiz oluşturulmadı"},
        404: {"description": "Dilekçe bulunamadı"},
        409: {"description": "Dilekçe arşivlenmiş veya aynı türden birden fazla belge kaydı var"},
        422: {"description": "Zorunlu belge eksik veya geçersiz belge türü"},
    },
)
def parser_calistir(
    id: int,
    response: Response,
    istek: Optional[ParserRunBaslatIstegi] = Body(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hoca),
):
    istek = istek or ParserRunBaslatIstegi()
    try:
        yeniden = {belge_turu_coz(t) for t in istek.yeniden_calistir}
    except ValueError as hata:
        raise _hata(status.HTTP_422_UNPROCESSABLE_ENTITY, "belge_turu_gecersiz", str(hata))

    try:
        # Aynı dilekçede eşzamanlı iki çalıştırma sıraya girsin diye dilekçe satırı kilitlenir (PostgreSQL).
        petition = _dilekce_getir(db, id, kilitle=True)
        _arsiv_denetle(petition)

        islenecek = []  # (belge, güncel sürüm)
        eksik = []
        for tur in PARSER_ZORUNLU_TURLER + PARSER_ISTEGE_BAGLI_TURLER:
            belgeler = db.query(Document).filter(Document.petition_id == petition.id, Document.tur == tur).all()
            if len(belgeler) > 1:
                raise _hata(status.HTTP_409_CONFLICT, "belge_birden_fazla",
                            f"Dilekçede '{belge_turu_kodu(tur)}' türünden birden fazla belge kaydı var; "
                            "hangisinin analiz edileceği belirlenemedi.")
            surum = guncel_surum(db, belgeler[0].id) if belgeler else None
            if surum is None:
                if tur in PARSER_ZORUNLU_TURLER:
                    eksik.append(belge_turu_kodu(tur))
                continue
            islenecek.append((belgeler[0], surum))
        if eksik:
            raise _hata(status.HTTP_422_UNPROCESSABLE_ENTITY, "zorunlu_belge_eksik",
                        "Parser başlatılamadı; zorunlu belgeler eksik: " + ", ".join(eksik) + ".")

        islemler = []
        for belge, surum in islenecek:
            mevcut = (
                db.query(ParserAnaliz).filter(ParserAnaliz.document_version_id == surum.id)
                .order_by(ParserAnaliz.id.desc()).first()
            )
            if mevcut is not None and belge.tur not in yeniden:
                islemler.append(("mevcut", belge, mevcut))
            else:
                islemler.append(("calistirildi", belge, _parser_calistir(db, belge, surum, current_user)))
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        logger.exception("Dilekçe %s için Parser çalıştırılırken hata oluştu", id)
        raise _hata(status.HTTP_500_INTERNAL_SERVER_ERROR, "beklenmeyen_hata",
                    "Parser çalıştırılırken beklenmeyen bir hata oluştu. Lütfen tekrar deneyin.")

    calistirilan = sum(1 for islem, _, _ in islemler if islem == "calistirildi")
    if calistirilan == 0:
        response.status_code = status.HTTP_200_OK
    return ParserRunBaslatResponse(
        petition_id=id, calistirilan_sayisi=calistirilan,
        islemler=[ParserRunIslemi(belge_turu=belge_turu_kodu(b.tur), belge_id=b.id, islem=islem,
                                  analiz=_run_yaniti(db, a)) for islem, b, a in islemler],
    )


# ── B. Dilekçenin Parser çalıştırmaları ─────────────────────────────────────────

@router.get(
    "/petitions/{id}/parser-runs",
    response_model=List[ParserRunResponse],
    summary="Dilekçenin Parser analizleri",
    description="Dilekçeye ait bütün Parser analizleri (eskiden yeniye). Yalnızca bu dilekçenin kayıtları döner.",
)
def parser_calistirmalari(id: int, db: Session = Depends(get_db), current_user: User = Depends(require_staff)):
    petition = _dilekce_getir(db, id)
    analizler = (
        db.query(ParserAnaliz).filter(ParserAnaliz.petition_id == petition.id).order_by(ParserAnaliz.id).all()
    )
    return [_run_yaniti(db, a) for a in analizler]


# ── C. Parser çalıştırma detayı ─────────────────────────────────────────────────

@router.get("/parser-runs/{id}", response_model=ParserRunResponse, summary="Parser analizi detayı")
def parser_calistirmasi(id: int, db: Session = Depends(get_db), current_user: User = Depends(require_staff)):
    return _run_yaniti(db, _analiz_getir(db, id))


# ── D. Ham sonuçlar ─────────────────────────────────────────────────────────────

@router.get(
    "/parser-runs/{id}/results",
    response_model=ParserSonucResponse,
    summary="Parser ham sonuçları",
    description=(
        "Parser'ın çıkardığı ham sonuç, değiştirilmeden (öğretim elemanı düzeltmeleri UYGULANMAMIŞ). Düzeltmeler ve "
        "güncel görünüm için `GET /parser-runs/{id}/corrections`. Ham çıktısı olmayan analizde 404."
    ),
    responses={404: {"description": "Analiz veya ham çıktısı yok (bekliyor, işleniyor ya da çıktı üretilemeden başarısız)"}},
)
def parser_sonuclari(id: int, db: Session = Depends(get_db), current_user: User = Depends(require_staff)):
    analiz = _analiz_getir(db, id)
    ham = analiz.ham_cikti
    if ham is None:
        raise _hata(status.HTTP_404_NOT_FOUND, "ham_cikti_yok",
                    f"{id} numaralı analizin ham sonucu yok (durum: {analiz.durum.value}).")
    return ParserSonucResponse(
        analiz_id=analiz.id, belge_turu=belge_turu_kodu(analiz.belge_surumu.belge.tur),
        parser_belge_turu=ham.belge_turu, parser_surumu=ham.parser_surumu, sozlesme_surumu=ham.sozlesme_surumu,
        ayrisma_durumu=ham.ayrisma_durumu.value, hata_kodu=_hata_kodu(analiz), cikti_sha256=ham.cikti_sha256,
        ayristirma_tarihi=ham.ayristirma_tarihi, ders_alanlari=list(BELGE_ALANLARI.get(ham.belge_turu, ())),
        cikti=ham.cikti,
    )


# ── E. Düzeltme ekleme ──────────────────────────────────────────────────────────

@router.post(
    "/parser-runs/{id}/corrections",
    response_model=DuzeltmeKaydetResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Parser sonucuna düzeltme ekle (Öğretim elemanı)",
    description=(
        "Bir kaydetmedeki bütün düzeltmeler tek işlemde eklenir ve analizin düzeltme sürümünü bir artırır; önceki "
        "onay böylece geçersiz olur. `beklenen_duzeltme_surumu` güncel sürümle aynı değilse 409. Ham çıktı ve "
        "önceki düzeltmeler değişmez. `eski_deger` sunucu tarafından güncel görünümden hesaplanır."
    ),
    responses={
        404: {"description": "Analiz bulunamadı"},
        409: {"description": "Sürüm çakışması, analiz düzeltilebilir durumda değil veya dilekçe arşivlenmiş"},
        422: {"description": "Geçersiz düzeltme (olmayan ders/uyarı, türe ait olmayan alan, geçersiz değer)"},
    },
)
def duzeltme_ekle(
    id: int,
    istek: DuzeltmeKaydetIstegi,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hoca),
):
    try:
        analiz = _analiz_getir(db, id)
        _arsiv_denetle(_dilekce_getir(db, analiz.petition_id))
        if analiz.durum not in BASARILI_ANALIZ_DURUMLARI:
            raise _hata(status.HTTP_409_CONFLICT, "analiz_onaylanamaz",
                        f"'{analiz.durum.value}' durumundaki analizde düzeltme yapılamaz; "
                        "yalnızca tamamlandi veya kismi analiz düzeltilebilir.")
        if istek.beklenen_duzeltme_surumu != analiz.duzeltme_surumu:
            raise _servis_hatasi(servis.SurumCakismasi(istek.beklenen_duzeltme_surumu, analiz.duzeltme_surumu))

        gorunum = analiz_gorunumu(db, analiz.id)
        girdiler = []
        for sira, d in enumerate(istek.duzeltmeler):
            try:
                eski = (gorunum.guncel_deger(d.ders_kaynagi, d.ders_sirasi, d.alan)
                        if d.tur == DuzeltmeTuruEnum.alan_duzeltme else None)
                gorunum.uygula(SimpleNamespace(tur=d.tur, ders_kaynagi=d.ders_kaynagi, ders_sirasi=d.ders_sirasi,
                                               uyari_sirasi=d.uyari_sirasi, alan=d.alan, yeni_deger=d.yeni_deger))
                _deger_kurallari(d)
            except GorunumHatasi as hata:
                # ENTEGRASYON NOTU: görünüm modülünün hata kodları `X-Hata-Kodu` başlığında olduğu gibi iletilir.
                # `origin/backend` ile birleştirmeden sonra `ders_degil_geri_al` desteği gelir; işaretsiz derste
                # kod `ders_degil_isaretlemesi_yok` olur (Miray, 35481bf; eski adı `ders_degil_degil`).
                raise _hata(status.HTTP_422_UNPROCESSABLE_ENTITY, hata.kod, f"{sira + 1}. düzeltme: {hata.mesaj}")
            except servis.GecersizDuzeltme as hata:
                raise _hata(status.HTTP_422_UNPROCESSABLE_ENTITY, hata.kod, f"{sira + 1}. düzeltme: {hata}")
            girdiler.append(servis.DuzeltmeGirdisi(
                tur=d.tur, ders_kaynagi=d.ders_kaynagi, ders_sirasi=d.ders_sirasi, uyari_sirasi=d.uyari_sirasi,
                alan=d.alan, eski_deger=eski, yeni_deger=d.yeni_deger, gerekce=d.gerekce,
            ))
        onceki = analiz.duzeltme_surumu
        yeni_surum = servis.duzeltmeleri_kaydet(db, analiz.id, istek.beklenen_duzeltme_surumu, girdiler,
                                                current_user)
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except servis.ParserServisHatasi as hata:
        db.rollback()
        raise _servis_hatasi(hata)
    except Exception:
        db.rollback()
        logger.exception("Analiz %s için düzeltme kaydedilirken hata oluştu", id)
        raise _hata(status.HTTP_500_INTERNAL_SERVER_ERROR, "beklenmeyen_hata",
                    "Düzeltme kaydedilirken beklenmeyen bir hata oluştu. Lütfen tekrar deneyin.")

    analiz = _analiz_getir(db, id)
    kayitlar = (
        db.query(ParserDuzeltme).filter(ParserDuzeltme.analysis_id == id, ParserDuzeltme.surum_no == yeni_surum)
        .order_by(ParserDuzeltme.id).all()
    )
    return DuzeltmeKaydetResponse(
        analiz_id=id, onceki_duzeltme_surumu=onceki, duzeltme_surumu=yeni_surum,
        duzeltmeler=_duzeltme_yanitlari(db, kayitlar), onay_gecerli=_onay_durumu(db, analiz)["onay_gecerli"],
    )


# ── F. Düzeltmeleri listeleme ───────────────────────────────────────────────────

@router.get(
    "/parser-runs/{id}/corrections",
    response_model=DuzeltmeListesiResponse,
    summary="Parser düzeltme geçmişi ve güncel görünüm",
    description="Bütün düzeltmeler (eskiden yeniye, değiştirilmeden) ve ham çıktı + düzeltmelerden oluşan güncel görünüm.",
)
def duzeltmeler(id: int, db: Session = Depends(get_db), current_user: User = Depends(require_staff)):
    analiz = _analiz_getir(db, id)
    kayitlar = (
        db.query(ParserDuzeltme).filter(ParserDuzeltme.analysis_id == id)
        .order_by(ParserDuzeltme.surum_no, ParserDuzeltme.id).all()
    )
    gorunum = analiz_gorunumu(db, id).sozluk() if analiz.ham_cikti is not None else None
    return DuzeltmeListesiResponse(analiz_id=id, duzeltme_surumu=analiz.duzeltme_surumu,
                                   duzeltmeler=_duzeltme_yanitlari(db, kayitlar), guncel_gorunum=gorunum)


# ── G. Onay ─────────────────────────────────────────────────────────────────────

@router.post(
    "/parser-runs/{id}/approvals",
    response_model=OnayDurumuResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Parser analizini onayla (Öğretim elemanı)",
    description=(
        "Analizin `beklenen_duzeltme_surumu` sürümünü onaylar. Yalnızca belgenin güncel sürümündeki en son başarılı "
        "(tamamlandi/kismi) analiz onaylanabilir. Sürüm güncel değilse, aynı sürüm zaten onaylanmışsa veya analiz "
        "onaylanabilir durumda değilse 409. Sonradan yapılan düzeltme onayı geçersiz kılar."
    ),
    responses={
        404: {"description": "Analiz bulunamadı"},
        409: {"description": "Sürüm çakışması, mükerrer onay, analiz/belge sürümü güncel değil veya dilekçe arşivlenmiş"},
    },
)
def onayla(
    id: int,
    istek: OnayIstegi,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_hoca),
):
    try:
        analiz = _analiz_getir(db, id)
        _arsiv_denetle(_dilekce_getir(db, analiz.petition_id))
        if analiz.durum not in BASARILI_ANALIZ_DURUMLARI:
            raise _hata(status.HTTP_409_CONFLICT, "analiz_onaylanamaz",
                        f"'{analiz.durum.value}' durumundaki analiz onaylanamaz; "
                        "yalnızca tamamlandi veya kismi analiz onaylanabilir.")
        durum = _onay_durumu(db, analiz)
        if not durum["belge_guncel"]:
            raise _hata(status.HTTP_409_CONFLICT, BELGE_SURUMU_GUNCEL_DEGIL,
                        "Bu analiz belgenin eski bir sürümüne ait; güncel sürüm analiz edilmeden onay verilemez.")
        if not durum["analiz_guncel"]:
            raise _hata(status.HTTP_409_CONFLICT, ANALIZ_GUNCEL_DEGIL,
                        "Bu belge sürümünün daha yeni bir başarılı analizi var; yalnızca en son analiz onaylanabilir.")
        servis.onay_ver(db, analiz.id, current_user, istek.beklenen_duzeltme_surumu)
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except servis.ParserServisHatasi as hata:
        db.rollback()
        raise _servis_hatasi(hata)
    except Exception:
        db.rollback()
        logger.exception("Analiz %s onaylanırken hata oluştu", id)
        raise _hata(status.HTTP_500_INTERNAL_SERVER_ERROR, "beklenmeyen_hata",
                    "Onay kaydedilirken beklenmeyen bir hata oluştu. Lütfen tekrar deneyin.")
    return _onay_yaniti(db, _analiz_getir(db, id))


# ── H. Onay durumu ──────────────────────────────────────────────────────────────

@router.get(
    "/parser-runs/{id}/approval",
    response_model=OnayDurumuResponse,
    summary="Parser onay durumu",
    description=(
        "Son onay, onay geçmişi ve onayın Matching için hâlâ geçerli olup olmadığı. Geçersizlik nedenleri: "
        f"'{BELGE_SURUMU_GUNCEL_DEGIL}', '{ANALIZ_BASARILI_DEGIL}', '{ANALIZ_GUNCEL_DEGIL}', '{ONAY_YOK}', "
        f"'{ONAY_GECERSIZ}' (onaydan sonra düzeltme yapılmış)."
    ),
)
def onay_durumu(id: int, db: Session = Depends(get_db), current_user: User = Depends(require_staff)):
    return _onay_yaniti(db, _analiz_getir(db, id))
