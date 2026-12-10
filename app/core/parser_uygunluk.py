"""
Matching'e girdi koşulları (Model Taslağı v3 §4.4) — tek kaynak.

Matching girdisini oluşturmadan önce API (Meryem) `matching_uygunlugu` fonksiyonunu çağırır.
Kural: gerekli her belge için, belgenin GÜNCEL sürümüne ait başarılı (`tamamlandi`/`kismi`) analizlerden
EN BÜYÜK `id`'li olan "aday analiz"dir; aday analizin geçerli onayı olmalıdır.

    K6       belge ve güncel sürümü var; aday analiz o güncel sürüme ait    -> belge_yok
    (K2)     güncel sürümde en az bir başarılı analiz var                   -> analiz_yok
    K1 / K7  aday analizin hiç onayı yok                                    -> onay_yok
    K5       onayı var ama geçersiz (düzeltme sürümü onaydan sonra arttı)   -> onay_gecersiz

K3 ve K4 (satır düzeyi ve engelleyici uyarı koşulları) onay görünümünün içeriğine bağlıdır ve burada
değil, Meryem'in tarafındadır. Kaynak ders paketi şimdilik zorunlu değildir; gerekli türler parametredir.
"""

from dataclasses import dataclass, field
from typing import Dict, Optional, Sequence

from sqlalchemy import exists
from sqlalchemy.orm import Session

from app.models import (
    BASARILI_ANALIZ_DURUMLARI, Document, DocumentVersion, DosyaTurEnum, ParserAnaliz, ParserOnay,
)

BELGE_YOK = "belge_yok"
ANALIZ_YOK = "analiz_yok"
ONAY_YOK = "onay_yok"
ONAY_GECERSIZ = "onay_gecersiz"
BELGE_BIRDEN_FAZLA = "belge_birden_fazla"  # eski verilerde aynı türden çok belge; hangisinin seçileceği tahmin edilmez


@dataclass
class TurSonucu:
    tur: DosyaTurEnum
    uygun: bool
    neden: Optional[str] = None
    belge_id: Optional[int] = None
    belge_surumu_id: Optional[int] = None
    analiz_id: Optional[int] = None


@dataclass
class MatchingUygunlugu:
    uygun: bool
    sonuclar: Dict[DosyaTurEnum, TurSonucu] = field(default_factory=dict)

    @property
    def analiz_idleri(self) -> Dict[DosyaTurEnum, Optional[int]]:
        return {tur: s.analiz_id for tur, s in self.sonuclar.items()}

    @property
    def nedenler(self) -> Dict[DosyaTurEnum, Optional[str]]:
        return {tur: s.neden for tur, s in self.sonuclar.items() if not s.uygun}


def guncel_surum(db: Session, document_id: int) -> Optional[DocumentVersion]:
    """En büyük `surum_no`'lu belge sürümü."""
    return (
        db.query(DocumentVersion)
        .filter(DocumentVersion.document_id == document_id)
        .order_by(DocumentVersion.surum_no.desc())
        .first()
    )


def aday_analiz(db: Session, document_id: int) -> Optional[ParserAnaliz]:
    """Belgenin güncel sürümüne ait başarılı analizlerden en büyük `id`'li olan (§4.4).

    Zaman damgası yerine `id` kullanılır, çünkü sıralaması kesindir. Diğer analizler geçmişte kalır."""
    surum = guncel_surum(db, document_id)
    if surum is None:
        return None
    return (
        db.query(ParserAnaliz)
        .filter(ParserAnaliz.document_version_id == surum.id,
                ParserAnaliz.durum.in_(list(BASARILI_ANALIZ_DURUMLARI)))
        .order_by(ParserAnaliz.id.desc())
        .first()
    )


def _onay_durumu(db: Session, analiz: ParserAnaliz) -> Optional[str]:
    """None = geçerli onay var; aksi halde neden kodu."""
    if db.query(exists().where(ParserOnay.analysis_id == analiz.id,
                               ParserOnay.duzeltme_surumu == analiz.duzeltme_surumu)).scalar():
        return None
    if db.query(exists().where(ParserOnay.analysis_id == analiz.id)).scalar():
        return ONAY_GECERSIZ
    return ONAY_YOK


def tur_uygunlugu(db: Session, petition_id: int, tur: DosyaTurEnum) -> TurSonucu:
    belgeler = db.query(Document).filter(Document.petition_id == petition_id, Document.tur == tur).all()
    if not belgeler:
        return TurSonucu(tur, False, BELGE_YOK)
    if len(belgeler) > 1:
        return TurSonucu(tur, False, BELGE_BIRDEN_FAZLA)
    belge = belgeler[0]
    surum = guncel_surum(db, belge.id)
    if surum is None:
        return TurSonucu(tur, False, BELGE_YOK, belge_id=belge.id)
    analiz = aday_analiz(db, belge.id)
    if analiz is None:
        return TurSonucu(tur, False, ANALIZ_YOK, belge_id=belge.id, belge_surumu_id=surum.id)
    neden = _onay_durumu(db, analiz)
    return TurSonucu(tur, neden is None, neden, belge_id=belge.id, belge_surumu_id=surum.id, analiz_id=analiz.id)


def varsayilan_gerekli_turler() -> Sequence[DosyaTurEnum]:
    """Transkript ve hedef ders paketi. `hedef_ders_icerigi` değeri, `DosyaTurEnum`'a eklendiğinde
    (migration 0005) geçerli olur."""
    try:
        hedef = DosyaTurEnum["hedef_ders_icerigi"]
    except KeyError as hata:
        raise RuntimeError(
            "DosyaTurEnum.hedef_ders_icerigi henüz tanımlı değil; gerekli_turler parametresini açıkça verin."
        ) from hata
    return (DosyaTurEnum.transkript, hedef)


def matching_uygunlugu(db: Session, petition_id: int,
                       gerekli_turler: Optional[Sequence[DosyaTurEnum]] = None) -> MatchingUygunlugu:
    """Gerekli her belge türü için §4.4 koşullarını denetler. Hepsi sağlanırsa `uygun` True'dur;
    değilse her tür için neden kodu ve (varsa) seçilen analiz numarası döner."""
    turler = tuple(gerekli_turler) if gerekli_turler is not None else tuple(varsayilan_gerekli_turler())
    sonuclar = {tur: tur_uygunlugu(db, petition_id, tur) for tur in turler}
    return MatchingUygunlugu(uygun=all(s.uygun for s in sonuclar.values()), sonuclar=sonuclar)
