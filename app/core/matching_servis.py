"""
Matching çalıştırma servis katmanı (Matching Model Taslağı v2.2 §2, §3).

Fonksiyonlar `commit` yapmaz, yalnızca `flush` eder; işlemi çağıran bitirir. Her yazma fonksiyonu SAVEPOINT
kullanır: hata olursa o fonksiyonun yazdığı hiçbir satır kalmaz.

Hata aşamaları:
  1. Kayıt açılmadan önce (`CalistirmaOlusturulamaz`): satır YAZILMAZ. `neden` ∈ Parser uygunluk nedenleri,
     `dilekcede_cift_yok`, `baslatan_gecersiz`.
  2. Kayıt açıldıktan sonra: `calistirmayi_basarisiz_yap` ile `basarisiz` + hata kodu (ajanın GirdiHataKodu
     değerleri veya servise ait `beklenmeyen_hata`; teknik ayrıntı günlüğe yazılır, veritabanına değil).

Beklenen `cikti` biçimi: Matching sözleşmesi §5 (`MatchingCiktisi.sozlesme_json()`): `cikti["sonuclar"]` her dilekçe
çifti için bir `CiftSonucu` sözlüğü. İç içe `kaynak_ders_ref`, `hedef_ders_ref`, `icerik_bilesenleri` alanları
`matching_pair_results` sütunlarına düzleştirilir (§6.4); `cikti` sütununa ve `cikti_sha256`'ya orijinal biçim girer.
"""

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Sequence

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.agents.parser.ortak import ders_kodu_normallestir
from app.core.ozet import cikti_ozeti
from app.core.parser_uygunluk import (
    ANALIZ_YOK, BELGE_BIRDEN_FAZLA, BELGE_YOK, ONAY_GECERSIZ, ONAY_YOK, aday_analiz, matching_uygunlugu,
    _onay_durumu,
)
from app.models import (
    BASARILI_ANALIZ_DURUMLARI, MATCHING_DURUM_GECISLERI, MATCHING_HATA_KODLARI, Document, DosyaTurEnum,
    MatchingCalistirma, MatchingCalistirmaAnalizi, MatchingCiftSonucu, MatchingDurumEnum, MatchingOneriEnum,
    MatchingRolEnum, MatchingSonucTuruEnum, ParserAnaliz, Petition, PetitionCourse, RolEnum, User,
)

log = logging.getLogger(__name__)

SOZLESME_SURUMU = "1.0"
GEREKLI_ROLLER = (MatchingRolEnum.kaynak_transkript, MatchingRolEnum.hedef_ders_paketi)
# rol -> belge türü
ROL_TURU = {
    MatchingRolEnum.kaynak_transkript: DosyaTurEnum.transkript,
    MatchingRolEnum.kaynak_ders_paketi: DosyaTurEnum.ders_icerigi,
}


class MatchingServisHatasi(Exception):
    kod = "matching_hatasi"


class CalistirmaOlusturulamaz(MatchingServisHatasi):
    kod = "calistirma_olusturulamaz"

    def __init__(self, neden: str, mesaj: str = ""):
        super().__init__(mesaj or neden)
        self.neden = neden


class GecersizDurumGecisi(MatchingServisHatasi):
    kod = "gecersiz_durum_gecisi"


class GecersizHataKodu(MatchingServisHatasi):
    kod = "gecersiz_hata_kodu"


class CalistirmaTamamlanamaz(MatchingServisHatasi):
    """Çıktı veya analiz bağlantıları doğrulanamadı; hiçbir satır yazılmaz."""
    kod = "calistirma_tamamlanamaz"


def kod_normallestir(deger: Optional[str]) -> Optional[str]:
    """D7: normalleşebilen kod -> normal biçim; normalleşemeyen -> olduğu gibi; boş -> None."""
    if deger is None or not str(deger).strip():
        return None
    normal = ders_kodu_normallestir(deger)
    return normal if normal is not None else deger


def _cift_listesi(db: Session, petition_id: int) -> List[Dict[str, Any]]:
    satirlar = db.query(PetitionCourse).filter(PetitionCourse.petition_id == petition_id) \
        .order_by(PetitionCourse.id).all()
    return [{"petition_course_id": s.id, "kaynak_ders_kodu": kod_normallestir(s.kaynak_ders_kodu),
             "hedef_ders_kodu": kod_normallestir(s.hedef_ders_kodu)} for s in satirlar]


def _hedef_turu() -> Optional[DosyaTurEnum]:
    # `hedef_ders_icerigi` enum değeri henüz yoksa (enum migration'ı gelene kadar) None döner. Çağıranlar GEÇİCİ
    # olarak `ders_icerigi`'ne düşer; bu düşüş yalnızca testlerin çalışması içindir ve enum eklendiğinde KALDIRILACAK
    # (hedef paket yalnızca `hedef_ders_icerigi` olabilir).
    try:
        return DosyaTurEnum["hedef_ders_icerigi"]
    except KeyError:
        return None


def calistirma_olustur(db: Session, petition_id: int, baslatan: User, *, matching_surumu: str, ad_yontemi: str,
                       ayarlar: dict, icerik_yontemi: Optional[str] = None,
                       sozlesme_surumu: str = SOZLESME_SURUMU,
                       gerekli_turler: Optional[Sequence[DosyaTurEnum]] = None) -> MatchingCalistirma:
    if baslatan is None or baslatan.id is None or baslatan.rol != RolEnum.hoca:
        raise CalistirmaOlusturulamaz("baslatan_gecersiz", "Çalıştırmayı yalnızca hoca başlatabilir.")
    if db.get(Petition, petition_id) is None:
        raise CalistirmaOlusturulamaz("dilekce_yok", f"{petition_id} numaralı dilekçe yok.")
    ciftler = _cift_listesi(db, petition_id)
    if not ciftler:
        raise CalistirmaOlusturulamaz("dilekcede_cift_yok", "Dilekçede ders çifti yok.")
    uygunluk = matching_uygunlugu(db, petition_id, gerekli_turler)
    if not uygunluk.uygun:
        neden = next(iter(uygunluk.nedenler.values()))
        raise CalistirmaOlusturulamaz(neden, f"Matching girdisi uygun değil: {dict((t.value, n) for t, n in uygunluk.nedenler.items())}")
    with db.begin_nested():
        c = MatchingCalistirma(
            petition_id=petition_id, durum=MatchingDurumEnum.bekliyor, sozlesme_surumu=sozlesme_surumu,
            matching_surumu=matching_surumu, ad_yontemi=ad_yontemi, icerik_yontemi=icerik_yontemi,
            ayarlar=ayarlar, girdi_ciftleri=ciftler, baslatan_id=baslatan.id)
        db.add(c)
        db.flush()
    return c


def _durum_gecisi(db: Session, c: MatchingCalistirma, beklenen: MatchingDurumEnum, yeni: MatchingDurumEnum,
                  **degerler) -> None:
    """Koşullu tek UPDATE (WHERE durum = beklenen). 0 satır etkilenirse GecersizDurumGecisi."""
    if yeni not in MATCHING_DURUM_GECISLERI[beklenen]:
        raise GecersizDurumGecisi(f"{beklenen.value} -> {yeni.value} geçişi tanımlı değil.")
    tablo = MatchingCalistirma.__table__
    sonuc = db.execute(
        update(tablo).where(tablo.c.id == c.id, tablo.c.durum == beklenen.value)
        .values(durum=yeni.value, **degerler),
        execution_options={"matching_servis": True})
    if sonuc.rowcount != 1:
        db.refresh(c)
        raise GecersizDurumGecisi(f"Çalıştırma {c.durum.value} durumunda; {beklenen.value} bekleniyordu.")
    db.refresh(c)


def calistirmayi_baslat(db: Session, c: MatchingCalistirma) -> MatchingCalistirma:
    with db.begin_nested():
        _durum_gecisi(db, c, MatchingDurumEnum.bekliyor, MatchingDurumEnum.isleniyor,
                      baslangic_tarihi=datetime.utcnow())
    return c


def calistirmayi_basarisiz_yap(db: Session, c: MatchingCalistirma, hata_kodu: str) -> MatchingCalistirma:
    """durum, hata_kodu ve bitis_tarihi TEK UPDATE ile yazılır (tutarsız kayıt oluşmaz)."""
    if hata_kodu not in MATCHING_HATA_KODLARI:
        raise GecersizHataKodu(f"'{hata_kodu}' geçerli bir Matching hata kodu değil: {MATCHING_HATA_KODLARI}.")
    with db.begin_nested():
        _durum_gecisi(db, c, MatchingDurumEnum.isleniyor, MatchingDurumEnum.basarisiz,
                      hata_kodu=hata_kodu, bitis_tarihi=datetime.utcnow())
    return c


def _hata(mesaj: str):
    return CalistirmaTamamlanamaz(mesaj)


def _satiri_duzlestir(satir: dict) -> dict:
    """Matching sözleşmesi §5 (CiftSonucu) iç içe alanlarını `matching_pair_results` sütunlarına çevirir.

    Orijinal `cikti` DEĞİŞTİRİLMEZ (cikti_sha256 ona göre hesaplanır); kopya döner. Ref'ler manuel incelemede
    null gelebilir, bu durumda sütunlar NULL yazılır. Zaten düz gelen alanlar olduğu gibi kabul edilir.
    """
    s = dict(satir)
    for ad, (analiz, sira) in (("kaynak_ders_ref", ("kaynak_analiz_id", "kaynak_ders_sirasi")),
                               ("hedef_ders_ref", ("hedef_analiz_id", "hedef_ders_sirasi"))):
        if ad in s:
            ref = s.pop(ad) or {}
            s[analiz], s[sira] = ref.get("analiz_id"), ref.get("ders_sirasi")
    if "icerik_bilesenleri" in s:
        b = s.pop("icerik_bilesenleri") or {}
        s["icerik_aciklama"], s["icerik_konular"], s["icerik_ciktilar"] = (
            b.get("aciklama"), b.get("konular"), b.get("ciktilar"))
    return s


def _satirlari_dogrula_ve_kur(db: Session, c: MatchingCalistirma, cikti: dict,
                              rol_analiz: Dict[MatchingRolEnum, ParserAnaliz]) -> List[MatchingCiftSonucu]:
    ham = cikti.get("sonuclar") if isinstance(cikti, dict) else None
    if not isinstance(ham, list) or not all(isinstance(x, dict) for x in ham):
        raise _hata("cikti['sonuclar'] sözlük listesi olmalı.")
    ham = [_satiri_duzlestir(x) for x in ham]
    girdi = {g["petition_course_id"]: g for g in c.girdi_ciftleri}
    gelen_idler = [s.get("petition_course_id") for s in ham]
    if len(set(gelen_idler)) != len(gelen_idler) or set(gelen_idler) != set(girdi):
        raise _hata("Sonuçlar, çalıştırmanın girdi çiftlerini tam olarak birer kez kapsamalı.")
    kaynak_id = rol_analiz[MatchingRolEnum.kaynak_transkript].id
    hedef_id = rol_analiz[MatchingRolEnum.hedef_ders_paketi].id
    sutunlar = {k.name for k in MatchingCiftSonucu.__table__.columns} - {"id", "calistirma_id"}
    satirlar = []
    for s in ham:
        bilinmeyen = set(s) - sutunlar
        if bilinmeyen:
            raise _hata(f"Bilinmeyen sonuç alanları: {sorted(bilinmeyen)}")
        g = girdi[s["petition_course_id"]]
        if s.get("kaynak_analiz_id") not in (None, kaynak_id):
            raise _hata("kaynak atfı kaynak_transkript analizine bağlanmalı.")
        if s.get("hedef_analiz_id") not in (None, hedef_id):
            raise _hata("hedef atfı hedef_ders_paketi analizine bağlanmalı.")
        for taraf in ("kaynak", "hedef"):
            if s.get(f"{taraf}_analiz_id") is not None and \
                    kod_normallestir(s.get(f"{taraf}_ders_kodu")) != g[f"{taraf}_ders_kodu"]:
                raise _hata(f"{taraf} ders kodu girdi çiftindeki koda (D7) uymuyor.")
        satirlar.append(MatchingCiftSonucu(calistirma_id=c.id, **s))
    return satirlar


def calistirmayi_tamamla(db: Session, c: MatchingCalistirma, cikti: dict,
                         analizler: Dict[MatchingRolEnum, int]) -> MatchingCalistirma:
    """`analizler`: rol -> parser_analyses.id. Önce her şey doğrulanır; hata olursa hiçbir şey yazılmaz."""
    db.refresh(c)
    if c.durum != MatchingDurumEnum.isleniyor:
        raise GecersizDurumGecisi(f"Yalnızca 'isleniyor' çalıştırma tamamlanabilir ({c.durum.value}).")
    for rol in GEREKLI_ROLLER:
        if rol not in analizler:
            raise _hata(f"Gerekli rol eksik: {rol.value}.")
    if len(set(analizler.values())) != len(analizler):
        raise _hata("Aynı analiz birden çok role bağlanamaz.")
    rol_analiz: Dict[MatchingRolEnum, ParserAnaliz] = {}
    for rol, analiz_id in analizler.items():
        a = db.get(ParserAnaliz, analiz_id)
        if a is None or a.petition_id != c.petition_id:
            raise _hata(f"{rol.value}: analiz bulunamadı veya başka dilekçeye ait.")
        belge = a.belge_surumu.belge
        beklenen_tur = ROL_TURU.get(rol) or _hedef_turu() or DosyaTurEnum.ders_icerigi
        if belge.tur != beklenen_tur:
            raise _hata(f"{rol.value}: belge türü '{belge.tur.value}', beklenen '{beklenen_tur.value}'.")
        guncel = aday_analiz(db, belge.id)
        if guncel is None or guncel.id != a.id:
            raise _hata(f"{rol.value}: analiz, belgenin güncel sürümündeki en güncel başarılı analiz değil.")
        if a.durum not in BASARILI_ANALIZ_DURUMLARI:
            raise _hata(f"{rol.value}: analiz başarılı değil.")
        if _onay_durumu(db, a) is not None:
            raise _hata(f"{rol.value}: analizin geçerli onayı yok.")
        rol_analiz[rol] = a
    satirlar = _satirlari_dogrula_ve_kur(db, c, cikti, rol_analiz)
    ozet = cikti_ozeti(cikti)
    with db.begin_nested():
        for rol, a in rol_analiz.items():
            db.add(MatchingCalistirmaAnalizi(calistirma_id=c.id, analiz_id=a.id, rol=rol,
                                             onaylanan_duzeltme_surumu=a.duzeltme_surumu))
        db.flush()
        db.add_all(satirlar)
        db.flush()
        _durum_gecisi(db, c, MatchingDurumEnum.isleniyor, MatchingDurumEnum.tamamlandi,
                      cikti=cikti, cikti_sha256=ozet, bitis_tarihi=datetime.utcnow())
    return c
