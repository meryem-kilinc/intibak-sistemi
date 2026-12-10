"""
Parser analizi servis katmanı (Model Taslağı v3 §3.2, §3.4, §3.5, §4.1, §4.2, §4.7).

Bu modül veritabanı kurallarını tek yerde toplar; API uç noktaları (Meryem) bunları çağırır.
Fonksiyonlar `commit` yapmaz: yalnızca `flush` eder, işlemi çağıran bitirir. Her fonksiyon kendi içinde
SAVEPOINT kullanır; bir hata olursa o fonksiyonun yazdığı hiçbir satır kalmaz.

Hata sınıfları API tarafından HTTP kodlarına çevrilir:
    SurumCakismasi      -> 409 (istemcinin gördüğü sürüm güncel değil; kayıt yazılmaz)
    AnalizOnaylanamaz   -> 409 (ayrı hata kodu; yalnızca tamamlandi/kismi analiz onaylanabilir)
    OnayZatenVar        -> 409
    AnalizBulunamadi    -> 404
    GecersizDuzeltme    -> 422
    AnalizHatasi        -> 404/422 (belge sürümü yok / dilekçe uyuşmuyor)
"""

from dataclasses import dataclass
from datetime import datetime
from copy import deepcopy
from typing import Any, Dict, Iterable, List, Optional

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents.parser.sozlesme import HataKodu
from app.core.ozet import HASH_YONTEMI, cikti_ozeti
from app.core.parser_gorunum import DuzeltilmisGorunum, duzeltilebilir_alanlar, gorunum_olustur
from app.models import (
    BASARILI_ANALIZ_DURUMLARI, DUZELTILEBILIR_ALANLAR, AnalizDurumEnum, AyrismaDurumuEnum, DersKaynagiEnum,
    Document, DocumentVersion, DuzeltmeTuruEnum, ParserAnaliz, ParserDuzeltme, ParserHamCikti, ParserOnay, User,
)


class ParserServisHatasi(Exception):
    """Taban sınıf; `kod` API'de ayrı hata kodu olarak kullanılabilir."""
    kod = "parser_hatasi"


class AnalizHatasi(ParserServisHatasi):
    def __init__(self, kod: str, mesaj: str):
        super().__init__(mesaj)
        self.kod = kod


class AnalizBulunamadi(ParserServisHatasi):
    kod = "analiz_bulunamadi"


class SurumCakismasi(ParserServisHatasi):
    kod = "surum_cakismasi"

    def __init__(self, beklenen: int, guncel: int):
        super().__init__(f"Beklenen düzeltme sürümü {beklenen}, güncel sürüm {guncel}.")
        self.beklenen = beklenen
        self.guncel = guncel


class AnalizOnaylanamaz(ParserServisHatasi):
    kod = "analiz_onaylanamaz"


class OnayZatenVar(ParserServisHatasi):
    kod = "onay_zaten_var"


class GecersizDuzeltme(ParserServisHatasi):
    kod = "gecersiz_duzeltme"


# ── Analiz yaşam döngüsü ────────────────────────────────────────────────────────

def analiz_olustur(db: Session, document_version_id: int, baslatan: Optional[User],
                   *, istek_petition_id: Optional[int] = None) -> ParserAnaliz:
    """Tek giriş noktası. `petition_id`'yi çağıran VERMEZ; belge sürümünden türetilir (§4.7).

    `istek_petition_id`, yalnızca `/petitions/{id}/parser-analizleri` gibi yolda gelen dilekçe
    numarasının belgenin dilekçesiyle uyuştuğunu denetlemek içindir.
    """
    surum = db.get(DocumentVersion, document_version_id)
    if surum is None:
        raise AnalizHatasi("belge_surumu_yok", f"{document_version_id} numaralı belge sürümü bulunamadı.")
    belge = db.get(Document, surum.document_id)
    if istek_petition_id is not None and belge.petition_id != istek_petition_id:
        raise AnalizHatasi("petition_uyusmuyor", "Belge sürümü bu dilekçeye ait değil.")
    analiz = ParserAnaliz(
        petition_id=belge.petition_id,
        document_version_id=surum.id,
        baslatan_id=baslatan.id if baslatan is not None else None,
        durum=AnalizDurumEnum.bekliyor,
        duzeltme_surumu=0,
    )
    db.add(analiz)
    db.flush()
    return analiz


def analizi_baslat(db: Session, analiz: ParserAnaliz) -> ParserAnaliz:
    if analiz.durum != AnalizDurumEnum.bekliyor:
        raise AnalizHatasi("durum_uygun_degil", f"Yalnızca 'bekliyor' durumundaki analiz başlatılabilir ({analiz.durum.value}).")
    analiz.durum = AnalizDurumEnum.isleniyor
    analiz.baslangic_tarihi = datetime.utcnow()
    db.flush()
    return analiz


def analizi_basarili_bitir(db: Session, analiz: ParserAnaliz, *, cikti: dict, belge_turu: str,
                           parser_surumu: str, sozlesme_surumu: str,
                           ayrisma_durumu: AyrismaDurumuEnum, hata_kodu: Optional[str] = None) -> ParserHamCikti:
    """Ham çıktıyı yazar ve analizi sonuçlandırır (§4.1). Özet, veritabanına yazmadan önce, aynı sözlük
    üzerinden hesaplanır (§4.8).

    Parser belgeyi okuyamazsa hata fırlatmaz, `ayrisma_durumu='basarisiz'` ve bir `hata_kodu` içeren çıktı döndürür.
    O zaman da bu fonksiyon çağrılır: ham çıktı saklanır (uyarılar ve hata kodu dahil, değişmez), analiz durumu
    `basarisiz` olur ve `hata_kodu` sütunu doldurulur; hepsi tek işlemde. `basarisiz` durumunda `hata_kodu`
    zorunludur ve `HataKodu` listesinde olmalıdır; diğer durumlarda verilemez. Çıktıdaki `hata_kodu` alanı doluysa
    parametreyle aynı olmalıdır. Parser hiç çıktı üretemediyse (çökme, zaman aşımı) `analizi_basarisiz_yap` kullanılır."""
    if analiz.durum != AnalizDurumEnum.isleniyor:
        raise AnalizHatasi("durum_uygun_degil", f"Yalnızca 'isleniyor' durumundaki analiz bitirilebilir ({analiz.durum.value}).")
    ayrisma_durumu = AyrismaDurumuEnum(ayrisma_durumu)
    if ayrisma_durumu == AyrismaDurumuEnum.basarisiz:
        if hata_kodu is None:
            raise AnalizHatasi("hata_kodu_zorunlu", "'basarisiz' ayrışma için hata_kodu zorunludur.")
        try:
            hata_kodu = HataKodu(hata_kodu).value
        except ValueError as hata:
            raise AnalizHatasi("hata_kodu_gecersiz", f"Tanımsız hata kodu: {hata_kodu!r}.") from hata
    elif hata_kodu is not None:
        raise AnalizHatasi("hata_kodu_beklenmiyor", "hata_kodu yalnızca 'basarisiz' ayrışmada verilebilir.")
    cikti_kodu = cikti.get("hata_kodu") if isinstance(cikti, dict) else None
    if cikti_kodu is not None and cikti_kodu != hata_kodu:
        raise AnalizHatasi("hata_kodu_tutarsiz", "Çıktıdaki hata_kodu ile verilen hata_kodu aynı olmalıdır.")
    with db.begin_nested():
        ham = ParserHamCikti(
            analysis_id=analiz.id, belge_turu=belge_turu, parser_surumu=parser_surumu,
            sozlesme_surumu=sozlesme_surumu, ayrisma_durumu=ayrisma_durumu, cikti=cikti,
            cikti_sha256=cikti_ozeti(cikti), cikti_hash_yontemi=HASH_YONTEMI,
        )
        db.add(ham)
        analiz.durum = AnalizDurumEnum(ayrisma_durumu.value)
        analiz.hata_kodu = hata_kodu
        analiz.bitis_tarihi = datetime.utcnow()
        db.flush()
    return ham


def analizi_basarisiz_yap(db: Session, analiz: ParserAnaliz, hata_kodu: str = HataKodu.beklenmeyen_hata.value) -> ParserAnaliz:
    """Yalnızca hata KODU saklanır; hata izi ve ham metin veritabanına yazılmaz (§3.2)."""
    if analiz.durum not in (AnalizDurumEnum.bekliyor, AnalizDurumEnum.isleniyor):
        raise AnalizHatasi("durum_uygun_degil", f"Sonuçlanmış analiz başarısız yapılamaz ({analiz.durum.value}).")
    hata_kodu = HataKodu(hata_kodu).value  # listede olmayan kod ValueError
    analiz.durum = AnalizDurumEnum.basarisiz
    analiz.hata_kodu = hata_kodu
    analiz.bitis_tarihi = datetime.utcnow()
    db.flush()
    return analiz


# ── Düzeltme ────────────────────────────────────────────────────────────────────

@dataclass
class DuzeltmeGirdisi:
    """Bir kaydetmedeki tek düzeltme (§3.4). Tür başına zorunlu alanlar `duzeltmeleri_kaydet`te denetlenir."""
    tur: DuzeltmeTuruEnum
    ders_kaynagi: Optional[DersKaynagiEnum] = None
    ders_sirasi: Optional[int] = None
    uyari_sirasi: Optional[int] = None
    alan: Optional[str] = None
    eski_deger: Any = None   # YOK SAYILIR: servis gerçek eski değeri (ham çıktı + önceki düzeltmeler) kendisi hesaplar
    yeni_deger: Any = None
    gerekce: Optional[str] = None


_TAM_SAYI_ALANLARI = {"yerel_kredi"}
_METIN_SINIRLARI = {"ders_kodu": 30, "ders_adi": 300, "not": 10, "donem": 60}  # donem: Parser sözleşmesi (sozlesme.py) max_length=60
_LISTE_ALANLARI = {"haftalik_konular", "ogrenme_ciktilari"}


def _deger_dogrula(alan: str, deger: Any) -> None:
    """Yeni değerin Parser sözleşmesine uygunluğu servis katmanında denetlenir; veritabanı JSON'u doğrulamaz."""
    if deger is None:
        return
    if alan in _TAM_SAYI_ALANLARI:
        if isinstance(deger, bool) or not isinstance(deger, int) or not 0 <= deger <= 30:
            raise GecersizDuzeltme("yerel_kredi 0–30 arasında tam sayı olmalıdır (kesirli kredi ve AKTS kullanılmaz).")
    elif alan in _METIN_SINIRLARI:
        if not isinstance(deger, str) or len(deger) > _METIN_SINIRLARI[alan]:
            raise GecersizDuzeltme(f"{alan} en fazla {_METIN_SINIRLARI[alan]} karakterlik metin olmalıdır.")
    elif alan in _LISTE_ALANLARI:
        if not isinstance(deger, list) or not all(isinstance(e, str) for e in deger):
            raise GecersizDuzeltme(f"{alan} metin listesi olmalıdır.")
        if not deger:
            raise GecersizDuzeltme(f"{alan} boş liste olamaz; değer yoksa null kullanılır (Parser sözleşmesi).")
    elif alan == "ders_aciklamasi":
        if not isinstance(deger, str):
            raise GecersizDuzeltme("ders_aciklamasi metin olmalıdır.")


def _girdi_dogrula(g: DuzeltmeGirdisi) -> None:
    t = g.tur
    if t == DuzeltmeTuruEnum.alan_duzeltme:
        if g.ders_kaynagi is None or g.ders_sirasi is None or g.alan is None:
            raise GecersizDuzeltme("alan_duzeltme için ders_kaynagi, ders_sirasi ve alan zorunludur.")
        if g.alan not in DUZELTILEBILIR_ALANLAR:
            raise GecersizDuzeltme(f"'{g.alan}' düzeltilebilir bir alan değildir.")
        _deger_dogrula(g.alan, g.yeni_deger)
    elif t == DuzeltmeTuruEnum.ders_ekleme:
        if g.ders_kaynagi != DersKaynagiEnum.eklenen or g.yeni_deger is None:
            raise GecersizDuzeltme("ders_ekleme için ders_kaynagi='eklenen' ve yeni_deger zorunludur.")
        if not isinstance(g.yeni_deger, dict):
            raise GecersizDuzeltme("ders_ekleme için yeni_deger alan adı -> değer sözlüğü olmalıdır.")
    elif t in (DuzeltmeTuruEnum.ders_degil, DuzeltmeTuruEnum.ders_degil_geri_al):
        if g.ders_kaynagi is None or g.ders_sirasi is None:
            raise GecersizDuzeltme(f"{t.value} için ders_kaynagi ve ders_sirasi zorunludur.")
    elif g.uyari_sirasi is None:
        raise GecersizDuzeltme(f"{t.value} için uyari_sirasi zorunludur.")
    for ad in ("ders_sirasi", "uyari_sirasi"):
        deger = getattr(g, ad)
        if deger is not None and (isinstance(deger, bool) or not isinstance(deger, int) or deger < 0):
            raise GecersizDuzeltme(f"{ad} sıfır veya pozitif tam sayı olmalıdır.")


def _kod_veya_ad_var(alanlar: Dict[str, Any]) -> bool:
    """Parser sözleşmesi K3: bir derste ders kodu veya ders adından en az biri dolu olmalıdır."""
    return bool(alanlar.get("ders_kodu")) or bool(alanlar.get("ders_adi"))


def _durumla_dogrula_ve_uygula(g: DuzeltmeGirdisi, gorunum: DuzeltilmisGorunum) -> Dict[str, Any]:
    """Düzeltmeyi, önceki düzeltmelerin uygulandığı görünüme göre denetler ve görünüme uygular. Veritabanına
    yazılacak, servisin hesapladığı değerleri döner: `eski_deger` ve (ders_ekleme için) `ders_sirasi`."""
    t = g.tur
    yazilacak: Dict[str, Any] = {"eski_deger": None, "ders_sirasi": g.ders_sirasi}
    if t == DuzeltmeTuruEnum.ders_ekleme:
        izinli = duzeltilebilir_alanlar(gorunum.belge_turu)
        for alan, deger in g.yeni_deger.items():
            if alan not in izinli:
                raise GecersizDuzeltme(f"Eklenen derste '{alan}' alanı bu belge türünde kullanılamaz.")
            _deger_dogrula(alan, deger)
        if not _kod_veya_ad_var(g.yeni_deger):
            raise GecersizDuzeltme("Eklenen derste ders_kodu veya ders_adi alanlarından en az biri dolu olmalıdır.")
        yazilacak["ders_sirasi"] = gorunum.eklenen_ders_sayisi  # sıra, eklenme sırasından türetilir
    elif t in (DuzeltmeTuruEnum.alan_duzeltme, DuzeltmeTuruEnum.ders_degil, DuzeltmeTuruEnum.ders_degil_geri_al):
        d = gorunum.ders(g.ders_kaynagi, g.ders_sirasi)
        if d is None:
            raise GecersizDuzeltme(f"{g.ders_kaynagi.value} kaynaklı {g.ders_sirasi}. sırada ders yok.")
        if t == DuzeltmeTuruEnum.alan_duzeltme:
            if g.alan not in duzeltilebilir_alanlar(gorunum.belge_turu):
                raise GecersizDuzeltme(f"'{g.alan}' alanı bu belge türünde düzeltilemez.")
            if g.alan in ("ders_kodu", "ders_adi") and not _kod_veya_ad_var({**d.alanlar, g.alan: g.yeni_deger}):
                raise GecersizDuzeltme("Düzeltme sonrası dersin ders_kodu veya ders_adi alanlarından en az biri dolu olmalıdır.")
            yazilacak["eski_deger"] = deepcopy(d.alanlar.get(g.alan))
        elif t == DuzeltmeTuruEnum.ders_degil_geri_al and not d.ders_degil:
            raise GecersizDuzeltme("Ders 'ders değil' olarak işaretli değil; yalnızca işaretli ders geri alınabilir.")
    else:
        u = gorunum.uyari(g.uyari_sirasi)
        if u is None:
            raise GecersizDuzeltme(f"{g.uyari_sirasi}. sırada ham çıktıda uyarı yok.")
        if t == DuzeltmeTuruEnum.uyari_kapatma and not u.etkin:
            raise GecersizDuzeltme(f"{g.uyari_sirasi}. uyarı zaten kapalı; yalnızca açık uyarı kapatılabilir.")
        if t == DuzeltmeTuruEnum.uyari_acma and u.etkin:
            raise GecersizDuzeltme(f"{g.uyari_sirasi}. uyarı zaten açık; yalnızca kapalı uyarı açılabilir.")
    gorunum.uygula(t, ders_kaynagi=g.ders_kaynagi, ders_sirasi=yazilacak["ders_sirasi"], uyari_sirasi=g.uyari_sirasi,
                   alan=g.alan, yeni_deger=g.yeni_deger)
    return yazilacak


def uyari_etkin_durumlari(db: Session, analiz_id: int) -> Dict[int, bool]:
    """uyari_sirasi -> açık mı. Son `(surum_no, id)` kaydı belirler; kayıt yoksa uyarı açıktır (§3.4).
    Yalnızca kaydı olan uyarılar döner; olmayanlar açıktır."""
    durum: Dict[int, bool] = {}
    kayitlar = (
        db.query(ParserDuzeltme)
        .filter(ParserDuzeltme.analysis_id == analiz_id,
                ParserDuzeltme.tur.in_([DuzeltmeTuruEnum.uyari_kapatma, DuzeltmeTuruEnum.uyari_acma]))
        .order_by(ParserDuzeltme.surum_no, ParserDuzeltme.id)
        .all()
    )
    for k in kayitlar:
        durum[k.uyari_sirasi] = k.tur == DuzeltmeTuruEnum.uyari_acma
    return durum


def _surum_kapisi(db: Session, analiz_id: int, beklenen: int, *, artir: bool) -> None:
    """Koşullu güncelleme: sürüm beklenenle aynı ve analiz başarılıysa satırı kilitler (`artir=False`)
    ya da sürümü bir artırır (`artir=True`). 0 satır etkilenirse nedeni bulunup uygun hata fırlatılır."""
    tablo = ParserAnaliz.__table__
    sonuc = db.execute(
        update(tablo)
        .where(tablo.c.id == analiz_id, tablo.c.duzeltme_surumu == beklenen,
               tablo.c.durum.in_(list(BASARILI_ANALIZ_DURUMLARI)))
        .values(duzeltme_surumu=tablo.c.duzeltme_surumu + 1 if artir else tablo.c.duzeltme_surumu),
        execution_options={"parser_servis": True},
    )
    if sonuc.rowcount == 1:
        db.expire_all()  # çekirdek güncelleme nesne durumunu bilmez
        return
    analiz = db.get(ParserAnaliz, analiz_id, populate_existing=True)
    if analiz is None:
        raise AnalizBulunamadi(f"{analiz_id} numaralı analiz bulunamadı.")
    if analiz.durum not in BASARILI_ANALIZ_DURUMLARI:
        raise AnalizOnaylanamaz(
            f"'{analiz.durum.value}' durumundaki analizde düzeltme veya onay yapılamaz; "
            "yalnızca tamamlandi veya kismi analiz kullanılabilir."
        )
    raise SurumCakismasi(beklenen, analiz.duzeltme_surumu)


def duzeltmeleri_kaydet(db: Session, analiz_id: int, beklenen_duzeltme_surumu: int,
                        duzeltmeler: Iterable[DuzeltmeGirdisi], duzelten: Optional[User]) -> int:
    """Bir kaydetme işlemi sürümü tam bir kez artırır (§4.2). Aynı kaydetmedeki bütün düzeltmeler aynı
    `surum_no`'yu taşır. Hiç düzeltme yoksa sürüm artmaz ve mevcut sürüm döner. Beklenen sürüm güncelle
    aynı değilse `SurumCakismasi`; hiçbir satır yazılmaz. Yeni sürüm numarasını döner."""
    liste: List[DuzeltmeGirdisi] = list(duzeltmeler)
    for g in liste:
        _girdi_dogrula(g)
    if not liste:
        return beklenen_duzeltme_surumu

    with db.begin_nested():
        _surum_kapisi(db, analiz_id, beklenen_duzeltme_surumu, artir=True)
        yeni_surum = beklenen_duzeltme_surumu + 1
        ham = db.query(ParserHamCikti).filter_by(analysis_id=analiz_id).one_or_none()
        if ham is None:
            raise GecersizDuzeltme("Ham çıktısı olmayan analizde düzeltme yapılamaz.")
        onceki = (db.query(ParserDuzeltme).filter(ParserDuzeltme.analysis_id == analiz_id)
                  .order_by(ParserDuzeltme.surum_no, ParserDuzeltme.id).all())
        gorunum = gorunum_olustur(ham.cikti, ham.belge_turu, onceki)  # önceki kaydetmelerin durumu
        for g in liste:
            hesaplanan = _durumla_dogrula_ve_uygula(g, gorunum)
            db.add(ParserDuzeltme(
                analysis_id=analiz_id, surum_no=yeni_surum, tur=g.tur, ders_kaynagi=g.ders_kaynagi,
                ders_sirasi=hesaplanan["ders_sirasi"], uyari_sirasi=g.uyari_sirasi, alan=g.alan,
                eski_deger=hesaplanan["eski_deger"], yeni_deger=g.yeni_deger, gerekce=g.gerekce,
                duzelten_id=duzelten.id if duzelten is not None else None,
            ))
        db.flush()
    return yeni_surum


# ── Onay ────────────────────────────────────────────────────────────────────────

def onay_ver(db: Session, analiz_id: int, onaylayan: Optional[User], beklenen_duzeltme_surumu: int) -> ParserOnay:
    """Onay isteği istemcinin gördüğü sürümü taşır (§3.5). Sürüm denetimi ve yazma tek işlemde,
    satır kilidiyle yapılır: eşzamanlı bir düzeltme bizim işlemimiz bitene kadar bekler.

    Güncel sürüm beklenenle aynı değilse `SurumCakismasi` (API 409); onay satırı oluşmaz.
    `bekliyor`, `isleniyor`, `basarisiz` analiz için `AnalizOnaylanamaz` (API 409, ayrı kod).
    """
    with db.begin_nested():
        _surum_kapisi(db, analiz_id, beklenen_duzeltme_surumu, artir=False)
        onay = ParserOnay(
            analysis_id=analiz_id, duzeltme_surumu=beklenen_duzeltme_surumu,
            onaylayan_id=onaylayan.id if onaylayan is not None else None,
        )
        db.add(onay)
        try:
            db.flush()
        except IntegrityError as hata:
            raise OnayZatenVar(f"Analiz {analiz_id}, sürüm {beklenen_duzeltme_surumu} zaten onaylanmış.") from hata
    return onay


def onay_gecerli_mi(db: Session, analiz_id: int) -> bool:
    analiz = db.get(ParserAnaliz, analiz_id, populate_existing=True)
    return bool(analiz and analiz.onay_gecerli)
