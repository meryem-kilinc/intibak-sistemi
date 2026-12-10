"""
Parser veritabanı genişletmesi testleri (Model Taslağı v3 §8).

Kapsam: kısıtlar (olumsuz testler), `petition_id` tutarlılığı, değişmezlik ve `SET NULL` istisnası,
düzeltme sürümü (kaydetme başına), onayda sürüm kontrolü, uyarı durumu, Matching uygunluğu, hash.

Testler SQLite'ta çalışır (test motorunda `PRAGMA foreign_keys=ON`). PostgreSQL'e özgü davranışlar
(tetikleyiciler, düzenli ifade kısıtı, JSONB gidiş-dönüşü, iki oturumlu çakışma) elle denenir.
"""

import json

import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError

from app import models
from app.core import parser_servis as servis
from app.core import parser_uygunluk as uygunluk
from app.core.degismezlik import DegismezKayitHatasi, TutarsizAnalizHatasi
from app.core.etiketler import BELGE_TURU_KODLARI
from app.core.ozet import cikti_ozeti
from app.models import (
    AnalizDurumEnum, AyrismaDurumuEnum, DersKaynagiEnum, Document, DocumentVersion, DosyaTurEnum,
    DuzeltmeTuruEnum, ParserAnaliz, ParserDuzeltme, ParserHamCikti, ParserOnay, Petition, User,
)

SHA = "a" * 64
UYARI = {"kod": "agno_bulunamadi", "mesaj": "AGNO bulunamadı."}
CIKTI = {"sozlesme_surumu": "1.1", "belge_turu": "transkript", "dersler": [{"ders_adi": "Programlama İ", "yerel_kredi": 4}], "guven": 0.95,
         "uyarilar": [dict(UYARI), dict(UYARI), dict(UYARI)]}


# ── Yardımcılar ──────────────────────────────────────────────────────────────────

def _kullanici(db, email):
    return db.query(User).filter(User.email == email).one()


def _dilekce(db, ogrenci_email="ogrenci@ksu.edu.tr"):
    ogrenci = _kullanici(db, ogrenci_email)
    p = Petition(ogrenci_id=ogrenci.id, geldigi_universite="U", geldigi_bolum="B",
                 gelis_turu=models.GelisTuruEnum.yatay_gecis)
    db.add(p)
    db.flush()
    return p


def _belge(db, petition, tur=DosyaTurEnum.transkript, surum_sayisi=1, yukleyen=None):
    """Belge + ardışık sürümler. Dönüş: (belge, son_surum)."""
    belge = Document(petition_id=petition.id, tur=tur, dosya_adi="t.pdf", dosya_yolu="petitions/x/0.pdf")
    db.add(belge)
    db.flush()
    surum = None
    for n in range(1, surum_sayisi + 1):
        surum = DocumentVersion(document_id=belge.id, surum_no=n, dosya_adi="t.pdf",
                                dosya_yolu=f"petitions/x/{n}.pdf", sha256=SHA, boyut_bayt=10,
                                yukleyen_id=yukleyen.id if yukleyen else None)
        db.add(surum)
    db.flush()
    return belge, surum


def _analiz(db, surum, hoca=None, durum="tamamlandi"):
    """Servis akışıyla analiz: bekliyor -> isleniyor -> sonuç."""
    a = servis.analiz_olustur(db, surum.id, hoca)
    if durum == "bekliyor":
        return a
    servis.analizi_baslat(db, a)
    if durum == "isleniyor":
        return a
    if durum == "basarisiz":
        return servis.analizi_basarisiz_yap(db, a, "bos_pdf")
    servis.analizi_basarili_bitir(db, a, cikti=CIKTI, belge_turu="transkript", parser_surumu="transkript-0.2.9",
                                  sozlesme_surumu="1.1", ayrisma_durumu=AyrismaDurumuEnum(durum))
    return a


def _hazir(db, tur=DosyaTurEnum.transkript, durum="tamamlandi", yukleyen=None):
    """Dilekçe + belge + analiz (kaydedilmiş). Dönüş: (petition, belge, surum, analiz, hoca)."""
    hoca = _kullanici(db, "hoca@ksu.edu.tr")
    p = _dilekce(db)
    belge, surum = _belge(db, p, tur, yukleyen=yukleyen)
    analiz = _analiz(db, surum, hoca, durum)
    db.commit()
    return p, belge, surum, analiz, hoca


def _hata_bekle(db, hata, islem):
    with pytest.raises(hata):
        islem()
    db.rollback()


def _kayit_sayisi(db, model):
    return db.execute(select(func.count()).select_from(model)).scalar()


def _duzeltme(**kw):
    kw.setdefault("tur", DuzeltmeTuruEnum.alan_duzeltme)
    if kw["tur"] == DuzeltmeTuruEnum.alan_duzeltme:
        kw.setdefault("ders_kaynagi", DersKaynagiEnum.ham)
        kw.setdefault("ders_sirasi", 0)
        kw.setdefault("alan", "yerel_kredi")
        kw.setdefault("yeni_deger", 4)
    return servis.DuzeltmeGirdisi(**kw)


def _uyari(tur, sira=0):
    return servis.DuzeltmeGirdisi(tur=tur, uyari_sirasi=sira)


# ── Kısıtlar (olumsuz testler) ───────────────────────────────────────────────────

class TestBelgeSurumuKisitlari:
    def _ekle(self, db, belge, **kw):
        degerler = dict(document_id=belge.id, surum_no=2, dosya_adi="a.pdf", dosya_yolu="p/a.pdf", sha256=SHA)
        degerler.update(kw)
        db.add(DocumentVersion(**degerler))
        db.flush()

    def test_surum_no_sifir_reddedilir(self, db_session):
        belge, _ = _belge(db_session, _dilekce(db_session))
        _hata_bekle(db_session, IntegrityError, lambda: self._ekle(db_session, belge, surum_no=0))

    def test_ayni_belgede_ayni_surum_no_reddedilir(self, db_session):
        belge, _ = _belge(db_session, _dilekce(db_session))
        _hata_bekle(db_session, IntegrityError, lambda: self._ekle(db_session, belge, surum_no=1))

    @pytest.mark.parametrize("uzunluk", [63, 65])
    def test_sha256_uzunlugu_64_olmali(self, db_session, uzunluk):
        belge, _ = _belge(db_session, _dilekce(db_session))
        _hata_bekle(db_session, IntegrityError, lambda: self._ekle(db_session, belge, sha256="b" * uzunluk))

    def test_surum_2_ve_bos_sha256_reddedilir(self, db_session):
        belge, _ = _belge(db_session, _dilekce(db_session))
        _hata_bekle(db_session, IntegrityError, lambda: self._ekle(db_session, belge, surum_no=2, sha256=None))

    def test_surum_1_bos_sha256_kabul_edilir(self, db_session):
        belge = Document(petition_id=_dilekce(db_session).id, tur=DosyaTurEnum.transkript, dosya_adi="t",
                         dosya_yolu="y")
        db_session.add(belge)
        db_session.flush()
        self._ekle(db_session, belge, surum_no=1, sha256=None)

    def test_negatif_boyut_reddedilir(self, db_session):
        belge, _ = _belge(db_session, _dilekce(db_session))
        _hata_bekle(db_session, IntegrityError, lambda: self._ekle(db_session, belge, boyut_bayt=-1))

    def test_ayni_belge_farkli_dilekcede_ayni_surum_no_olabilir(self, db_session):
        _belge(db_session, _dilekce(db_session))
        _belge(db_session, _dilekce(db_session))  # ikisi de surum_no = 1


class TestAnalizKisitlari:
    def test_hata_kodu_yalnizca_basarisiz_ile(self, db_session):
        _, _, surum, analiz, _ = _hazir(db_session, durum="tamamlandi")
        analiz.hata_kodu = "bos_pdf"  # durum tamamlandi iken
        _hata_bekle(db_session, IntegrityError, db_session.flush)

    def test_basarisiz_analiz_hata_koduyla_kabul_edilir(self, db_session):
        _, _, _, analiz, _ = _hazir(db_session, durum="basarisiz")
        assert analiz.durum == AnalizDurumEnum.basarisiz and analiz.hata_kodu == "bos_pdf"

    def test_bitis_baslangictan_once_olamaz(self, db_session):
        _, _, _, analiz, _ = _hazir(db_session)
        analiz.bitis_tarihi = analiz.baslangic_tarihi.replace(year=analiz.baslangic_tarihi.year - 1)
        _hata_bekle(db_session, IntegrityError, db_session.flush)

    def test_negatif_duzeltme_surumu_reddedilir(self, db_session):
        _, _, _, analiz, _ = _hazir(db_session)
        analiz.duzeltme_surumu = -1
        _hata_bekle(db_session, IntegrityError, db_session.flush)

    def test_gecersiz_durum_degeri_reddedilir(self, db_session):
        p, _, surum, _, _ = _hazir(db_session)
        with pytest.raises(IntegrityError):
            db_session.execute(text(
                "INSERT INTO parser_analyses (petition_id, document_version_id, durum, duzeltme_surumu, olusturma_tarihi)"
                f" VALUES ({p.id}, {surum.id}, 'yok_boyle_durum', 0, CURRENT_TIMESTAMP)"))
        db_session.rollback()

    def test_hata_kodu_parser_listesinde_olmali(self, db_session):
        _, _, surum, _, _ = _hazir(db_session)
        a = _analiz(db_session, surum, durum="isleniyor")
        with pytest.raises(ValueError):
            servis.analizi_basarisiz_yap(db_session, a, "uydurma_kod")


class TestHamCiktiKisitlari:
    def _ham(self, analiz, **kw):
        degerler = dict(analysis_id=analiz.id, belge_turu="transkript", parser_surumu="t-0", sozlesme_surumu="1.1",
                        ayrisma_durumu=AyrismaDurumuEnum.tamamlandi, cikti={}, cikti_sha256=SHA)
        degerler.update(kw)
        return ParserHamCikti(**degerler)

    @pytest.mark.parametrize("ozet", ["a" * 63, "a" * 65, ""])
    def test_cikti_sha256_64_karakter_olmali(self, db_session, ozet):
        _, _, surum, _, _ = _hazir(db_session)
        a = _analiz(db_session, surum, durum="isleniyor")
        db_session.add(self._ham(a, cikti_sha256=ozet))
        _hata_bekle(db_session, IntegrityError, db_session.flush)

    def test_ayni_analize_ikinci_ham_cikti_reddedilir(self, db_session):
        _, _, _, analiz, _ = _hazir(db_session)  # zaten bir ham çıktısı var
        db_session.add(self._ham(analiz))
        _hata_bekle(db_session, IntegrityError, db_session.flush)

    def test_varsayilan_hash_yontemi(self, db_session):
        _, _, _, analiz, _ = _hazir(db_session)
        assert analiz.ham_cikti.cikti_hash_yontemi == "sha256-json-v1"
        assert analiz.ham_cikti.cikti_sha256 == cikti_ozeti(CIKTI)


class TestDuzeltmeVeOnayKisitlari:
    def _ekle(self, db, analiz, **kw):
        degerler = dict(analysis_id=analiz.id, surum_no=1, tur=DuzeltmeTuruEnum.alan_duzeltme,
                        ders_kaynagi=DersKaynagiEnum.ham, ders_sirasi=0, alan="ders_adi")
        degerler.update(kw)
        db.add(ParserDuzeltme(**degerler))
        db.flush()

    def test_gecerli_alan_duzeltmesi_kabul_edilir(self, db_session):
        _, _, _, analiz, _ = _hazir(db_session)
        self._ekle(db_session, analiz)

    @pytest.mark.parametrize("eksik", ["ders_kaynagi", "ders_sirasi", "alan"])
    def test_alan_duzeltme_zorunlu_alanlar(self, db_session, eksik):
        _, _, _, analiz, _ = _hazir(db_session)
        _hata_bekle(db_session, IntegrityError, lambda: self._ekle(db_session, analiz, **{eksik: None}))

    def test_ders_ekleme_zorunlu_alanlar(self, db_session):
        _, _, _, analiz, _ = _hazir(db_session)
        temel = dict(tur=DuzeltmeTuruEnum.ders_ekleme, ders_kaynagi=DersKaynagiEnum.eklenen, ders_sirasi=0,
                     alan=None)
        _hata_bekle(db_session, IntegrityError, lambda: self._ekle(db_session, analiz, **temel))  # yeni_deger yok
        _hata_bekle(db_session, IntegrityError, lambda: self._ekle(
            db_session, analiz, **{**temel, "ders_kaynagi": DersKaynagiEnum.ham, "yeni_deger": {"ders_adi": "X"}}))
        self._ekle(db_session, analiz, **{**temel, "yeni_deger": {"ders_adi": "X"}})

    def test_ders_degil_zorunlu_alanlar(self, db_session):
        _, _, _, analiz, _ = _hazir(db_session)
        _hata_bekle(db_session, IntegrityError, lambda: self._ekle(
            db_session, analiz, tur=DuzeltmeTuruEnum.ders_degil, ders_sirasi=None, alan=None))
        self._ekle(db_session, analiz, tur=DuzeltmeTuruEnum.ders_degil, alan=None)

    @pytest.mark.parametrize("tur", [DuzeltmeTuruEnum.uyari_kapatma, DuzeltmeTuruEnum.uyari_acma])
    def test_uyari_turleri_uyari_sirasi_ister(self, db_session, tur):
        _, _, _, analiz, _ = _hazir(db_session)
        kw = dict(tur=tur, ders_kaynagi=None, ders_sirasi=None, alan=None)
        _hata_bekle(db_session, IntegrityError, lambda: self._ekle(db_session, analiz, **kw))
        self._ekle(db_session, analiz, uyari_sirasi=0, **kw)

    def test_surum_no_sifir_reddedilir(self, db_session):
        _, _, _, analiz, _ = _hazir(db_session)
        _hata_bekle(db_session, IntegrityError, lambda: self._ekle(db_session, analiz, surum_no=0))

    def test_ayni_analiz_ve_surum_icin_cift_onay_reddedilir(self, db_session):
        _, _, _, analiz, hoca = _hazir(db_session)
        db_session.add(ParserOnay(analysis_id=analiz.id, duzeltme_surumu=0, onaylayan_id=hoca.id))
        db_session.flush()
        db_session.add(ParserOnay(analysis_id=analiz.id, duzeltme_surumu=0, onaylayan_id=hoca.id))
        _hata_bekle(db_session, IntegrityError, db_session.flush)

    def test_negatif_onay_surumu_reddedilir(self, db_session):
        _, _, _, analiz, _ = _hazir(db_session)
        db_session.add(ParserOnay(analysis_id=analiz.id, duzeltme_surumu=-1))
        _hata_bekle(db_session, IntegrityError, db_session.flush)


# ── petition_id tutarlılığı (§4.7) ───────────────────────────────────────────────

class TestPetitionTutarliligi:
    def test_uyumlu_durumda_analiz_olusur_ve_dilekce_belgeninkidir(self, db_session):
        p = _dilekce(db_session)
        _, surum = _belge(db_session, p)
        a = servis.analiz_olustur(db_session, surum.id, None)
        assert a.petition_id == p.id

    def test_servis_baska_dilekce_numarasini_reddeder(self, db_session):
        a_dilekcesi, b_dilekcesi = _dilekce(db_session), _dilekce(db_session)
        _, surum = _belge(db_session, a_dilekcesi)
        with pytest.raises(servis.AnalizHatasi) as hata:
            servis.analiz_olustur(db_session, surum.id, None, istek_petition_id=b_dilekcesi.id)
        assert hata.value.kod == "petition_uyusmuyor"

    def test_olmayan_belge_surumu_reddedilir(self, db_session):
        with pytest.raises(servis.AnalizHatasi) as hata:
            servis.analiz_olustur(db_session, 9999, None)
        assert hata.value.kod == "belge_surumu_yok"

    def test_analiz_olustur_petition_id_parametresi_almaz(self):
        import inspect
        parametreler = inspect.signature(servis.analiz_olustur).parameters
        assert "petition_id" not in parametreler

    def test_dogrudan_model_ile_uyusmayan_petition_id_reddedilir(self, db_session):
        a_dilekcesi, b_dilekcesi = _dilekce(db_session), _dilekce(db_session)
        _, surum = _belge(db_session, a_dilekcesi)
        db_session.add(ParserAnaliz(petition_id=b_dilekcesi.id, document_version_id=surum.id))
        _hata_bekle(db_session, TutarsizAnalizHatasi, db_session.flush)
        assert _kayit_sayisi(db_session, ParserAnaliz) == 0

    def test_olmayan_belge_surumuyle_dogrudan_model_reddedilir(self, db_session):
        p = _dilekce(db_session)
        db_session.add(ParserAnaliz(petition_id=p.id, document_version_id=424242))
        _hata_bekle(db_session, TutarsizAnalizHatasi, db_session.flush)


# ── Değişmezlik ve ON DELETE SET NULL istisnası (§4.5) ───────────────────────────

def _satirlar(db):
    """Bir analiz ve ona bağlı bütün değişmez kayıtlar (hoca bütün kullanıcı sütunlarında)."""
    hoca = _kullanici(db, "hoca@ksu.edu.tr")
    p, belge, surum, analiz, hoca = _hazir(db, yukleyen=hoca)  # yükleyen ve başlatan dolu olsun
    servis.duzeltmeleri_kaydet(db, analiz.id, 0, [_duzeltme(gerekce="neden")], hoca)
    servis.onay_ver(db, analiz.id, hoca, 1)
    db.commit()
    return dict(p=p.id, surum=surum.id, analiz=analiz.id, hoca=hoca.id,
                ham=analiz.ham_cikti.id,
                duzeltme=db.query(ParserDuzeltme).one().id, onay=db.query(ParserOnay).one().id)


class TestDegismezlik:
    def test_ham_cikti_guncellenemez(self, db_session):
        k = _satirlar(db_session)
        ham = db_session.get(ParserHamCikti, k["ham"])
        ham.parser_surumu = "baska"
        _hata_bekle(db_session, DegismezKayitHatasi, db_session.flush)

    def test_ham_cikti_json_icerigi_guncellenemez(self, db_session):
        k = _satirlar(db_session)
        db_session.get(ParserHamCikti, k["ham"]).cikti = {"degisti": True}
        _hata_bekle(db_session, DegismezKayitHatasi, db_session.flush)

    def test_duzeltme_guncellenemez(self, db_session):
        k = _satirlar(db_session)
        db_session.get(ParserDuzeltme, k["duzeltme"]).gerekce = "sonradan"
        _hata_bekle(db_session, DegismezKayitHatasi, db_session.flush)

    def test_onay_guncellenemez(self, db_session):
        k = _satirlar(db_session)
        db_session.get(ParserOnay, k["onay"]).duzeltme_surumu = 5
        _hata_bekle(db_session, DegismezKayitHatasi, db_session.flush)

    def test_belge_surumu_guncellenemez(self, db_session):
        k = _satirlar(db_session)
        db_session.get(DocumentVersion, k["surum"]).dosya_yolu = "baska/yol.pdf"
        _hata_bekle(db_session, DegismezKayitHatasi, db_session.flush)

    def test_dolu_sha256_degistirilemez(self, db_session):
        k = _satirlar(db_session)
        db_session.get(DocumentVersion, k["surum"]).sha256 = "c" * 64
        _hata_bekle(db_session, DegismezKayitHatasi, db_session.flush)

    def test_bos_sha256_bir_kez_doldurulabilir_ikinci_kez_degistirilemez(self, db_session):
        belge = Document(petition_id=_dilekce(db_session).id, tur=DosyaTurEnum.transkript, dosya_adi="t",
                         dosya_yolu="y")
        db_session.add(belge)
        db_session.flush()
        surum = DocumentVersion(document_id=belge.id, surum_no=1, dosya_adi="t", dosya_yolu="y", sha256=None)
        db_session.add(surum)
        db_session.commit()
        assert surum.sha256 is None  # eski değer yüklü olmalı (betik de NULL satırı okuyup doldurur)
        surum.sha256 = "d" * 64
        db_session.commit()  # istisna: ilk doldurma
        assert db_session.get(DocumentVersion, surum.id).sha256 == "d" * 64
        assert surum.sha256 == "d" * 64
        surum.sha256 = "e" * 64
        _hata_bekle(db_session, DegismezKayitHatasi, db_session.flush)

    def test_sha256_doldururken_baska_sutun_degisirse_reddedilir(self, db_session):
        belge = Document(petition_id=_dilekce(db_session).id, tur=DosyaTurEnum.transkript, dosya_adi="t",
                         dosya_yolu="y")
        db_session.add(belge)
        db_session.flush()
        surum = DocumentVersion(document_id=belge.id, surum_no=1, dosya_adi="t", dosya_yolu="y", sha256=None)
        db_session.add(surum)
        db_session.commit()
        assert surum.sha256 is None
        surum.sha256 = "d" * 64
        surum.boyut_bayt = 99
        _hata_bekle(db_session, DegismezKayitHatasi, db_session.flush)

    @pytest.mark.parametrize("model", [ParserHamCikti, ParserDuzeltme, ParserOnay, DocumentVersion])
    def test_toplu_update_reddedilir(self, db_session, model):
        _satirlar(db_session)
        sutun = {ParserHamCikti: "belge_turu", ParserDuzeltme: "gerekce", ParserOnay: "duzeltme_surumu",
                 DocumentVersion: "dosya_adi"}[model]
        deger = 7 if model is ParserOnay else "x"
        _hata_bekle(db_session, DegismezKayitHatasi,
                    lambda: db_session.execute(update(model).values(**{sutun: deger})))
        _hata_bekle(db_session, DegismezKayitHatasi,
                    lambda: db_session.query(model).update({sutun: deger}))

    def test_analizde_toplu_update_reddedilir_ancak_servis_guncellemesi_calisir(self, db_session):
        k = _satirlar(db_session)
        _hata_bekle(db_session, DegismezKayitHatasi,
                    lambda: db_session.execute(update(ParserAnaliz).values(duzeltme_surumu=9)))
        # servisin koşullu güncellemesi (çekirdek tablo + işaret) izinlidir
        servis.duzeltmeleri_kaydet(db_session, k["analiz"], 1, [_duzeltme(yeni_deger=5)], None)
        assert db_session.get(ParserAnaliz, k["analiz"], populate_existing=True).duzeltme_surumu == 2

    def test_analizde_yalnizca_izinli_sutunlar_guncellenir(self, db_session):
        k = _satirlar(db_session)
        analiz = db_session.get(ParserAnaliz, k["analiz"])
        analiz.durum = AnalizDurumEnum.kismi  # izinli
        db_session.flush()
        analiz.document_version_id = k["surum"]  # aynı değer: değişiklik yok
        db_session.flush()
        analiz.olusturma_tarihi = analiz.olusturma_tarihi.replace(year=2000)  # izinli değil
        _hata_bekle(db_session, DegismezKayitHatasi, db_session.flush)

    def test_analizde_petition_id_degistirilemez(self, db_session):
        k = _satirlar(db_session)
        diger = _dilekce(db_session, "ogrenci2@ksu.edu.tr")
        db_session.get(ParserAnaliz, k["analiz"]).petition_id = diger.id
        _hata_bekle(db_session, DegismezKayitHatasi, db_session.flush)


class TestKullaniciSilme:
    """Kullanıcı silinince yalnızca kendi kullanıcı sütunu NULL olur (ON DELETE SET NULL)."""

    def _sil_ve_oku(self, db, k):
        db.delete(db.get(User, k["hoca"]))  # ORM yolu: dinleyicilere takılmadan çalışmalı
        db.commit()
        db.expire_all()

    def test_orm_ile_kullanici_silinince_set_null_calisir(self, db_session):
        k = _satirlar(db_session)
        oncesi = db_session.get(ParserDuzeltme, k["duzeltme"])
        oncesi_degerler = (oncesi.gerekce, oncesi.surum_no, oncesi.alan, oncesi.yeni_deger)
        self._sil_ve_oku(db_session, k)
        duzeltme = db_session.get(ParserDuzeltme, k["duzeltme"])
        assert duzeltme.duzelten_id is None
        assert (duzeltme.gerekce, duzeltme.surum_no, duzeltme.alan, duzeltme.yeni_deger) == oncesi_degerler
        assert db_session.get(ParserOnay, k["onay"]).onaylayan_id is None
        assert db_session.get(DocumentVersion, k["surum"]).yukleyen_id is None
        assert db_session.get(ParserAnaliz, k["analiz"]).baslatan_id is None

    def test_toplu_delete_ile_kullanici_silinince_de_calisir(self, db_session):
        k = _satirlar(db_session)
        db_session.execute(text(f"DELETE FROM users WHERE id = {k['hoca']}"))
        db_session.commit()
        db_session.expire_all()
        assert db_session.get(ParserDuzeltme, k["duzeltme"]).duzelten_id is None
        assert db_session.get(ParserOnay, k["onay"]).onaylayan_id is None

    def test_null_ile_birlikte_baska_sutun_degisirse_reddedilir(self, db_session):
        k = _satirlar(db_session)
        duzeltme = db_session.get(ParserDuzeltme, k["duzeltme"])
        duzeltme.duzelten_id = None
        duzeltme.gerekce = "ek degisiklik"
        _hata_bekle(db_session, DegismezKayitHatasi, db_session.flush)

    def test_nulldan_baska_kullaniciya_gecis_reddedilir(self, db_session):
        k = _satirlar(db_session)
        self._sil_ve_oku(db_session, k)
        diger = _kullanici(db_session, "oidb@ksu.edu.tr")
        db_session.get(ParserDuzeltme, k["duzeltme"]).duzelten_id = diger.id
        _hata_bekle(db_session, DegismezKayitHatasi, db_session.flush)

    def test_kullanicidan_baska_kullaniciya_gecis_reddedilir(self, db_session):
        k = _satirlar(db_session)
        diger = _kullanici(db_session, "oidb@ksu.edu.tr")
        db_session.get(ParserOnay, k["onay"]).onaylayan_id = diger.id
        _hata_bekle(db_session, DegismezKayitHatasi, db_session.flush)

    def test_belge_surumunde_yukleyen_disinda_degisiklik_reddedilir(self, db_session):
        k = _satirlar(db_session)
        surum = db_session.get(DocumentVersion, k["surum"])
        surum.yukleyen_id = None
        surum.dosya_adi = "x.pdf"
        _hata_bekle(db_session, DegismezKayitHatasi, db_session.flush)


class TestDilekceSilmeCascade:
    def _say(self, db):
        return {m.__tablename__: _kayit_sayisi(db, m) for m in
                (DocumentVersion, ParserAnaliz, ParserHamCikti, ParserDuzeltme, ParserOnay)}

    def test_orm_ile_dilekce_silinince_her_sey_gider(self, db_session):
        k = _satirlar(db_session)
        assert all(v == 1 for v in self._say(db_session).values())
        db_session.delete(db_session.get(Petition, k["p"]))
        db_session.commit()
        assert all(v == 0 for v in self._say(db_session).values())

    def test_sql_ile_dilekce_silinince_her_sey_gider(self, db_session):
        k = _satirlar(db_session)
        db_session.execute(text(f"DELETE FROM petitions WHERE id = {k['p']}"))
        db_session.commit()
        assert all(v == 0 for v in self._say(db_session).values())

    def test_belge_sureleri_dogrudan_silinemez_analiz_varken(self, db_session):
        """Analiz geçmişi bozulmasın diye belge sürümü silinirken CASCADE verilmez."""
        k = _satirlar(db_session)
        with pytest.raises(IntegrityError):
            db_session.execute(text(f"DELETE FROM document_versions WHERE id = {k['surum']}"))
        db_session.rollback()
        assert _kayit_sayisi(db_session, ParserAnaliz) == 1


# ── Düzeltme sürümü: kaydetme başına (§4.2) ─────────────────────────────────────

class TestDuzeltmeSurumu:
    def test_uc_duzeltmeli_tek_kaydetme_surumu_bir_artirir(self, db_session):
        _, _, _, analiz, hoca = _hazir(db_session)
        yeni = servis.duzeltmeleri_kaydet(db_session, analiz.id, 0, [
            _duzeltme(alan="yerel_kredi", yeni_deger=4),
            _duzeltme(alan="ders_adi", yeni_deger="Programlama I"),
            _uyari(DuzeltmeTuruEnum.uyari_kapatma, 0),
        ], hoca)
        db_session.commit()
        assert yeni == 1
        assert db_session.get(ParserAnaliz, analiz.id).duzeltme_surumu == 1
        kayitlar = db_session.query(ParserDuzeltme).all()
        assert len(kayitlar) == 3 and {k.surum_no for k in kayitlar} == {1}

    def test_bos_kaydetme_surumu_artirmaz(self, db_session):
        _, _, _, analiz, hoca = _hazir(db_session)
        assert servis.duzeltmeleri_kaydet(db_session, analiz.id, 0, [], hoca) == 0
        assert db_session.get(ParserAnaliz, analiz.id).duzeltme_surumu == 0
        assert _kayit_sayisi(db_session, ParserDuzeltme) == 0

    def test_ardisik_kaydetmeler_ardisik_surum_verir(self, db_session):
        _, _, _, analiz, hoca = _hazir(db_session)
        assert servis.duzeltmeleri_kaydet(db_session, analiz.id, 0, [_duzeltme()], hoca) == 1
        assert servis.duzeltmeleri_kaydet(db_session, analiz.id, 1, [_duzeltme(yeni_deger=3)], hoca) == 2
        assert [k.surum_no for k in db_session.query(ParserDuzeltme).order_by(ParserDuzeltme.id)] == [1, 2]

    def test_eski_surumle_ikinci_kaydetme_reddedilir_ve_hicbir_sey_yazilmaz(self, db_session):
        _, _, _, analiz, hoca = _hazir(db_session)
        servis.duzeltmeleri_kaydet(db_session, analiz.id, 0, [_duzeltme()], hoca)
        db_session.commit()
        with pytest.raises(servis.SurumCakismasi) as hata:
            servis.duzeltmeleri_kaydet(db_session, analiz.id, 0, [_duzeltme(yeni_deger=2)], hoca)
        assert (hata.value.beklenen, hata.value.guncel) == (0, 1)
        db_session.rollback()
        assert db_session.get(ParserAnaliz, analiz.id, populate_existing=True).duzeltme_surumu == 1
        assert _kayit_sayisi(db_session, ParserDuzeltme) == 1

    def test_gecersiz_duzeltme_surumu_artirmaz(self, db_session):
        _, _, _, analiz, hoca = _hazir(db_session)
        with pytest.raises(servis.GecersizDuzeltme):
            servis.duzeltmeleri_kaydet(db_session, analiz.id, 0, [_duzeltme(yeni_deger=3.5)], hoca)  # kesirli kredi
        db_session.rollback()
        assert db_session.get(ParserAnaliz, analiz.id).duzeltme_surumu == 0

    def test_toplu_kaydetmede_ikinci_hata_birinciyi_de_geri_alir(self, db_session):
        _, _, _, analiz, hoca = _hazir(db_session)
        with pytest.raises(servis.GecersizDuzeltme):
            servis.duzeltmeleri_kaydet(db_session, analiz.id, 0, [
                _uyari(DuzeltmeTuruEnum.uyari_kapatma, 0),
                _uyari(DuzeltmeTuruEnum.uyari_kapatma, 0),  # zaten kapalı
            ], hoca)
        db_session.rollback()
        assert db_session.get(ParserAnaliz, analiz.id).duzeltme_surumu == 0
        assert _kayit_sayisi(db_session, ParserDuzeltme) == 0

    @pytest.mark.parametrize("durum", ["bekliyor", "isleniyor", "basarisiz"])
    def test_basarisiz_olmayan_analizde_duzeltme_reddedilir(self, db_session, durum):
        _, _, surum, _, hoca = _hazir(db_session)
        analiz = _analiz(db_session, surum, hoca, durum)
        with pytest.raises(servis.AnalizOnaylanamaz):
            servis.duzeltmeleri_kaydet(db_session, analiz.id, 0, [_duzeltme()], hoca)

    @pytest.mark.parametrize("alan,deger", [("yerel_kredi", 31), ("yerel_kredi", -1), ("yerel_kredi", "4"),
                                            ("yerel_kredi", True), ("ders_adi", "x" * 301), ("bilinmeyen", 1)])
    def test_sozlesmeye_aykiri_degerler_reddedilir(self, db_session, alan, deger):
        _, _, _, analiz, hoca = _hazir(db_session)
        with pytest.raises(servis.GecersizDuzeltme):
            servis.duzeltmeleri_kaydet(db_session, analiz.id, 0, [_duzeltme(alan=alan, yeni_deger=deger)], hoca)

    def test_sinir_degerleri_kabul_edilir(self, db_session):
        _, _, _, analiz, hoca = _hazir(db_session)
        servis.duzeltmeleri_kaydet(db_session, analiz.id, 0, [_duzeltme(yeni_deger=0)], hoca)
        servis.duzeltmeleri_kaydet(db_session, analiz.id, 1, [_duzeltme(yeni_deger=30)], hoca)
        servis.duzeltmeleri_kaydet(db_session, analiz.id, 2, [_duzeltme(alan="ders_adi", yeni_deger="x" * 300)], hoca)


# ── Onay ve sürüm kontrolü (§3.5, §4.3) ─────────────────────────────────────────

class TestOnay:
    def test_guncel_surumle_onay_olusur(self, db_session):
        _, _, _, analiz, hoca = _hazir(db_session)
        onay = servis.onay_ver(db_session, analiz.id, hoca, 0)
        db_session.commit()
        assert onay.duzeltme_surumu == 0
        assert db_session.get(ParserAnaliz, analiz.id).onay_gecerli is True

    def test_onaylamadan_once_onay_gecerli_degildir(self, db_session):
        _, _, _, analiz, _ = _hazir(db_session)
        assert analiz.onay_gecerli is False

    def test_hoca_ekrani_actiktan_sonra_baska_duzeltme_girmisse_onay_409(self, db_session):
        _, _, _, analiz, hoca = _hazir(db_session)
        servis.duzeltmeleri_kaydet(db_session, analiz.id, 0, [_duzeltme()], hoca)  # sürüm 0 -> 1
        db_session.commit()
        satir_sayisi = _kayit_sayisi(db_session, ParserOnay)
        with pytest.raises(servis.SurumCakismasi):
            servis.onay_ver(db_session, analiz.id, hoca, 0)  # eski ekran
        db_session.rollback()
        assert _kayit_sayisi(db_session, ParserOnay) == satir_sayisi == 0

    def test_ikinci_kez_ayni_surum_onaylanamaz(self, db_session):
        _, _, _, analiz, hoca = _hazir(db_session)
        servis.onay_ver(db_session, analiz.id, hoca, 0)
        with pytest.raises(servis.OnayZatenVar):
            servis.onay_ver(db_session, analiz.id, hoca, 0)
        db_session.rollback()

    @pytest.mark.parametrize("durum", ["bekliyor", "isleniyor", "basarisiz"])
    def test_basarili_olmayan_analiz_onaylanamaz(self, db_session, durum):
        _, _, surum, _, hoca = _hazir(db_session)
        analiz = _analiz(db_session, surum, hoca, durum)
        with pytest.raises(servis.AnalizOnaylanamaz) as hata:
            servis.onay_ver(db_session, analiz.id, hoca, 0)
        assert hata.value.kod == "analiz_onaylanamaz"  # SurumCakismasi'ndan ayrı hata kodu
        db_session.rollback()
        assert _kayit_sayisi(db_session, ParserOnay) == 0

    def test_kismi_analiz_onaylanabilir(self, db_session):
        _, _, surum, _, hoca = _hazir(db_session)
        analiz = _analiz(db_session, surum, hoca, "kismi")
        servis.onay_ver(db_session, analiz.id, hoca, 0)

    def test_olmayan_analiz(self, db_session):
        with pytest.raises(servis.AnalizBulunamadi):
            servis.onay_ver(db_session, 9999, None, 0)

    def test_onay_duzeltme_yeniden_onay_senaryosu(self, db_session):
        _, _, _, analiz, hoca = _hazir(db_session)
        servis.onay_ver(db_session, analiz.id, hoca, 0)
        assert servis.onay_gecerli_mi(db_session, analiz.id)
        servis.duzeltmeleri_kaydet(db_session, analiz.id, 0, [_duzeltme()], hoca)
        assert not servis.onay_gecerli_mi(db_session, analiz.id)  # onaydan sonra düzeltme -> geçersiz
        db_session.commit()
        with pytest.raises(servis.SurumCakismasi):
            servis.onay_ver(db_session, analiz.id, hoca, 0)
        db_session.rollback()
        servis.onay_ver(db_session, analiz.id, hoca, 1)  # yeni sürümle yeniden onay
        assert servis.onay_gecerli_mi(db_session, analiz.id)
        assert _kayit_sayisi(db_session, ParserOnay) == 2  # eski onay satırı geçmişte kalır

    def test_onay_kaydi_beklenen_surumu_tasir(self, db_session):
        _, _, _, analiz, hoca = _hazir(db_session)
        servis.duzeltmeleri_kaydet(db_session, analiz.id, 0, [_duzeltme()], hoca)
        assert servis.onay_ver(db_session, analiz.id, hoca, 1).duzeltme_surumu == 1


# ── Uyarı durumu (§3.4) ──────────────────────────────────────────────────────────

class TestUyariDurumu:
    def test_kapat_sonra_ac(self, db_session):
        _, _, _, analiz, hoca = _hazir(db_session)
        assert servis.uyari_etkin_durumlari(db_session, analiz.id) == {}  # kayıt yok = açık
        servis.duzeltmeleri_kaydet(db_session, analiz.id, 0, [_uyari(DuzeltmeTuruEnum.uyari_kapatma)], hoca)
        assert servis.uyari_etkin_durumlari(db_session, analiz.id) == {0: False}
        servis.duzeltmeleri_kaydet(db_session, analiz.id, 1, [_uyari(DuzeltmeTuruEnum.uyari_acma)], hoca)
        assert servis.uyari_etkin_durumlari(db_session, analiz.id) == {0: True}

    def test_kapali_uyariyi_yeniden_kapatma_reddedilir(self, db_session):
        _, _, _, analiz, hoca = _hazir(db_session)
        servis.duzeltmeleri_kaydet(db_session, analiz.id, 0, [_uyari(DuzeltmeTuruEnum.uyari_kapatma)], hoca)
        with pytest.raises(servis.GecersizDuzeltme):
            servis.duzeltmeleri_kaydet(db_session, analiz.id, 1, [_uyari(DuzeltmeTuruEnum.uyari_kapatma)], hoca)

    def test_acik_uyariyi_acma_reddedilir(self, db_session):
        _, _, _, analiz, hoca = _hazir(db_session)
        with pytest.raises(servis.GecersizDuzeltme):
            servis.duzeltmeleri_kaydet(db_session, analiz.id, 0, [_uyari(DuzeltmeTuruEnum.uyari_acma)], hoca)

    def test_onaydan_sonra_uyari_acilmasi_onayi_gecersiz_kilar(self, db_session):
        _, _, _, analiz, hoca = _hazir(db_session)
        servis.duzeltmeleri_kaydet(db_session, analiz.id, 0, [_uyari(DuzeltmeTuruEnum.uyari_kapatma)], hoca)
        servis.onay_ver(db_session, analiz.id, hoca, 1)
        assert servis.onay_gecerli_mi(db_session, analiz.id)
        servis.duzeltmeleri_kaydet(db_session, analiz.id, 1, [_uyari(DuzeltmeTuruEnum.uyari_acma)], hoca)
        assert not servis.onay_gecerli_mi(db_session, analiz.id)

    def test_ayni_kaydetmede_kapat_ve_ac_son_kayit_belirler(self, db_session):
        _, _, _, analiz, hoca = _hazir(db_session)
        servis.duzeltmeleri_kaydet(db_session, analiz.id, 0, [
            _uyari(DuzeltmeTuruEnum.uyari_kapatma), _uyari(DuzeltmeTuruEnum.uyari_acma)], hoca)
        assert servis.uyari_etkin_durumlari(db_session, analiz.id) == {0: True}
        assert {k.surum_no for k in db_session.query(ParserDuzeltme)} == {1}

    def test_uyarilar_birbirinden_bagimsizdir(self, db_session):
        _, _, _, analiz, hoca = _hazir(db_session)
        servis.duzeltmeleri_kaydet(db_session, analiz.id, 0, [_uyari(DuzeltmeTuruEnum.uyari_kapatma, 2)], hoca)
        assert servis.uyari_etkin_durumlari(db_session, analiz.id) == {2: False}


# ── Analiz yaşam döngüsü ─────────────────────────────────────────────────────────

class TestAnalizYasamDongusu:
    def test_basarili_akis(self, db_session):
        _, _, surum, _, hoca = _hazir(db_session)
        a = servis.analiz_olustur(db_session, surum.id, hoca)
        assert a.durum == AnalizDurumEnum.bekliyor and a.duzeltme_surumu == 0 and a.baslatan_id == hoca.id
        servis.analizi_baslat(db_session, a)
        assert a.durum == AnalizDurumEnum.isleniyor and a.baslangic_tarihi is not None
        ham = servis.analizi_basarili_bitir(db_session, a, cikti=CIKTI, belge_turu="transkript",
                                            parser_surumu="transkript-0.2.9", sozlesme_surumu="1.1",
                                            ayrisma_durumu=AyrismaDurumuEnum.kismi)
        assert a.durum == AnalizDurumEnum.kismi and a.bitis_tarihi is not None and ham.analysis_id == a.id

    def test_hata_yalnizca_kod_saklar_ham_cikti_yazilmaz(self, db_session):
        _, _, surum, _, _ = _hazir(db_session)
        a = _analiz(db_session, surum, durum="isleniyor")
        servis.analizi_basarisiz_yap(db_session, a, "sifreli_pdf")
        assert a.durum == AnalizDurumEnum.basarisiz and a.hata_kodu == "sifreli_pdf" and a.ham_cikti is None
        assert db_session.query(ParserHamCikti).filter_by(analysis_id=a.id).count() == 0

    def test_durum_gecisleri_korunur(self, db_session):
        _, _, _, analiz, _ = _hazir(db_session)  # tamamlandi
        with pytest.raises(servis.AnalizHatasi):
            servis.analizi_baslat(db_session, analiz)
        with pytest.raises(servis.AnalizHatasi):
            servis.analizi_basarisiz_yap(db_session, analiz)

    def test_yeniden_calistirma_yeni_satirdir_eskisi_korunur(self, db_session):
        _, _, surum, ilk, hoca = _hazir(db_session)
        ikinci = _analiz(db_session, surum, hoca)
        assert ikinci.id != ilk.id
        assert db_session.query(ParserAnaliz).filter_by(document_version_id=surum.id).count() == 2


# ── Belge sürümleri ve belge/sürüm ilişkisi ──────────────────────────────────────

class TestBelgeSurumleri:
    def test_iki_surum_icin_ayri_analiz_ve_eski_kayitlar_korunur(self, db_session):
        p = _dilekce(db_session)
        belge, surum2 = _belge(db_session, p, surum_sayisi=2)
        surum1 = db_session.query(DocumentVersion).filter_by(document_id=belge.id, surum_no=1).one()
        a1, a2 = _analiz(db_session, surum1), _analiz(db_session, surum2)
        assert a1.document_version_id == surum1.id and a2.document_version_id == surum2.id
        assert [s.surum_no for s in belge.surumler] == [1, 2]
        assert db_session.query(ParserAnaliz).count() == 2

    def test_belge_silinince_surumleri_de_gider(self, db_session):
        p = _dilekce(db_session)
        belge, _ = _belge(db_session, p, surum_sayisi=3)
        db_session.delete(belge)
        db_session.commit()
        assert _kayit_sayisi(db_session, DocumentVersion) == 0

    def test_documents_ile_en_buyuk_surum_ayni_yolu_gosterir_kurali_yardimcisiyle(self, db_session):
        """§3.1 tutarlılık kuralı: yükleme kodu `documents.dosya_yolu`'nu en büyük sürümün yoluna eşitler."""
        p = _dilekce(db_session)
        belge, son = _belge(db_session, p, surum_sayisi=3)
        belge.dosya_yolu = son.dosya_yolu  # yükleme kodunun (Meryem) yapacağı işlem
        db_session.flush()
        en_buyuk = max(belge.surumler, key=lambda s: s.surum_no)
        assert belge.dosya_yolu == en_buyuk.dosya_yolu


# ── Matching uygunluğu (§4.4) ────────────────────────────────────────────────────

GEREKLI = (DosyaTurEnum.transkript, DosyaTurEnum.ders_icerigi)  # tür fark etmez; hedef paket için bkz. test_hedef_paketi_*


def _onayli(db, p, tur, hoca):
    belge, surum = _belge(db, p, tur)
    a = _analiz(db, surum, hoca)
    servis.onay_ver(db, a.id, hoca, 0)
    return belge, surum, a


class TestMatchingUygunlugu:
    def test_iki_belge_onayli_ve_guncel_uygun(self, db_session):
        hoca, p = _kullanici(db_session, "hoca@ksu.edu.tr"), _dilekce(db_session)
        _, _, a1 = _onayli(db_session, p, DosyaTurEnum.transkript, hoca)
        _, _, a2 = _onayli(db_session, p, DosyaTurEnum.ders_icerigi, hoca)
        sonuc = uygunluk.matching_uygunlugu(db_session, p.id, GEREKLI)
        assert sonuc.uygun and sonuc.nedenler == {}
        assert sonuc.analiz_idleri == {DosyaTurEnum.transkript: a1.id, DosyaTurEnum.ders_icerigi: a2.id}

    def test_belge_yoksa_belge_yok(self, db_session):
        hoca, p = _kullanici(db_session, "hoca@ksu.edu.tr"), _dilekce(db_session)
        _onayli(db_session, p, DosyaTurEnum.transkript, hoca)
        sonuc = uygunluk.matching_uygunlugu(db_session, p.id, GEREKLI)
        assert not sonuc.uygun and sonuc.nedenler == {DosyaTurEnum.ders_icerigi: uygunluk.BELGE_YOK}

    def test_analiz_yoksa_analiz_yok(self, db_session):
        p = _dilekce(db_session)
        _belge(db_session, p, DosyaTurEnum.transkript)
        sonuc = uygunluk.matching_uygunlugu(db_session, p.id, (DosyaTurEnum.transkript,))
        assert sonuc.nedenler == {DosyaTurEnum.transkript: uygunluk.ANALIZ_YOK}

    def test_onaysiz_onay_yok(self, db_session):
        hoca, p = _kullanici(db_session, "hoca@ksu.edu.tr"), _dilekce(db_session)
        _, surum = _belge(db_session, p, DosyaTurEnum.transkript)
        _analiz(db_session, surum, hoca)
        sonuc = uygunluk.matching_uygunlugu(db_session, p.id, (DosyaTurEnum.transkript,))
        assert sonuc.nedenler == {DosyaTurEnum.transkript: uygunluk.ONAY_YOK}

    def test_onaydan_sonra_duzeltme_onay_gecersiz(self, db_session):
        hoca, p = _kullanici(db_session, "hoca@ksu.edu.tr"), _dilekce(db_session)
        _, _, a = _onayli(db_session, p, DosyaTurEnum.transkript, hoca)
        servis.duzeltmeleri_kaydet(db_session, a.id, 0, [_duzeltme()], hoca)
        sonuc = uygunluk.matching_uygunlugu(db_session, p.id, (DosyaTurEnum.transkript,))
        assert sonuc.nedenler == {DosyaTurEnum.transkript: uygunluk.ONAY_GECERSIZ}

    def test_ayni_surumde_uc_analizden_yalnizca_en_buyuk_idli_basarili_aday_olur(self, db_session):
        hoca, p = _kullanici(db_session, "hoca@ksu.edu.tr"), _dilekce(db_session)
        belge, surum = _belge(db_session, p, DosyaTurEnum.transkript)
        eski_basarili = _analiz(db_session, surum, hoca, "tamamlandi")
        yeni_basarili = _analiz(db_session, surum, hoca, "kismi")
        basarisiz = _analiz(db_session, surum, hoca, "basarisiz")  # en büyük id ama başarısız
        assert eski_basarili.id < yeni_basarili.id < basarisiz.id
        aday = uygunluk.aday_analiz(db_session, belge.id)
        assert aday.id == yeni_basarili.id
        assert db_session.query(ParserAnaliz).count() == 3  # eskiler kayıtlı kalır

    def test_daha_yeni_basarili_ama_onaysiz_analiz_varsa_eski_onayli_aday_olmaz(self, db_session):
        hoca, p = _kullanici(db_session, "hoca@ksu.edu.tr"), _dilekce(db_session)
        _, surum, eski = _onayli(db_session, p, DosyaTurEnum.transkript, hoca)
        yeni = _analiz(db_session, surum, hoca)  # başarılı, onaysız
        sonuc = uygunluk.matching_uygunlugu(db_session, p.id, (DosyaTurEnum.transkript,))
        assert not sonuc.uygun
        assert sonuc.sonuclar[DosyaTurEnum.transkript].analiz_id == yeni.id
        assert sonuc.nedenler == {DosyaTurEnum.transkript: uygunluk.ONAY_YOK}
        servis.onay_ver(db_session, yeni.id, hoca, 0)  # yeni analiz onaylanınca girdi oluşur
        assert uygunluk.matching_uygunlugu(db_session, p.id, (DosyaTurEnum.transkript,)).uygun

    @pytest.mark.parametrize("durum", ["bekliyor", "isleniyor", "basarisiz"])
    def test_daha_yeni_basarisiz_veya_surmekte_olan_analiz_eski_onayliyi_engellemez(self, db_session, durum):
        hoca, p = _kullanici(db_session, "hoca@ksu.edu.tr"), _dilekce(db_session)
        _, surum, eski = _onayli(db_session, p, DosyaTurEnum.transkript, hoca)
        _analiz(db_session, surum, hoca, durum)
        sonuc = uygunluk.matching_uygunlugu(db_session, p.id, (DosyaTurEnum.transkript,))
        assert sonuc.uygun and sonuc.sonuclar[DosyaTurEnum.transkript].analiz_id == eski.id

    def test_yeni_belge_surumu_yuklenince_eski_surumun_onayli_analizi_aday_olamaz(self, db_session):
        hoca, p = _kullanici(db_session, "hoca@ksu.edu.tr"), _dilekce(db_session)
        belge, _, _ = _onayli(db_session, p, DosyaTurEnum.transkript, hoca)
        db_session.add(DocumentVersion(document_id=belge.id, surum_no=2, dosya_adi="y.pdf",
                                       dosya_yolu="p/y.pdf", sha256="f" * 64))
        db_session.flush()
        sonuc = uygunluk.matching_uygunlugu(db_session, p.id, (DosyaTurEnum.transkript,))
        assert sonuc.nedenler == {DosyaTurEnum.transkript: uygunluk.ANALIZ_YOK}

    def test_gerekli_turler_parametresi_kuralin_hangi_belgeye_uygulanacagini_belirler(self, db_session):
        hoca, p = _kullanici(db_session, "hoca@ksu.edu.tr"), _dilekce(db_session)
        _onayli(db_session, p, DosyaTurEnum.transkript, hoca)
        _, surum = _belge(db_session, p, DosyaTurEnum.ders_icerigi)
        _analiz(db_session, surum, hoca)  # kaynak paket onaysız
        assert uygunluk.matching_uygunlugu(db_session, p.id, (DosyaTurEnum.transkript,)).uygun
        sonuc = uygunluk.matching_uygunlugu(db_session, p.id, GEREKLI)
        assert sonuc.nedenler == {DosyaTurEnum.ders_icerigi: uygunluk.ONAY_YOK}

    def test_baska_dilekcenin_belgesi_sayilmaz(self, db_session):
        hoca = _kullanici(db_session, "hoca@ksu.edu.tr")
        a, b = _dilekce(db_session), _dilekce(db_session, "ogrenci2@ksu.edu.tr")
        _onayli(db_session, a, DosyaTurEnum.transkript, hoca)
        assert uygunluk.matching_uygunlugu(db_session, b.id, (DosyaTurEnum.transkript,)).nedenler == {
            DosyaTurEnum.transkript: uygunluk.BELGE_YOK}

    def test_ayni_turden_birden_fazla_belge_tahmin_edilmez(self, db_session):
        p = _dilekce(db_session)
        _belge(db_session, p, DosyaTurEnum.transkript)
        _belge(db_session, p, DosyaTurEnum.transkript)
        assert uygunluk.matching_uygunlugu(db_session, p.id, (DosyaTurEnum.transkript,)).nedenler == {
            DosyaTurEnum.transkript: uygunluk.BELGE_BIRDEN_FAZLA}


# ── Belge türü ───────────────────────────────────────────────────────────────────

def test_her_dosya_turunun_frontend_anahtari_vardir():
    """Eşleme eksikse yeni türle yükleme yanıt serileştirmesinde KeyError ile 500 verir (taslak §3.6)."""
    eksikler = [t.name for t in DosyaTurEnum if t not in BELGE_TURU_KODLARI]
    assert eksikler == []


# ── Hash (§4.8) ──────────────────────────────────────────────────────────────────

class TestHash:
    def test_anahtar_sirasindan_bagimsiz(self):
        assert cikti_ozeti({"a": 1, "b": {"x": 1, "y": 2}}) == cikti_ozeti({"b": {"y": 2, "x": 1}, "a": 1})

    def test_turkce_karakterler_kararli(self):
        a = {"ders_adi": "Ağ Güvenliği İşlem Şifreleme", "not": "ÇĞİÖŞÜ çğıöşü"}
        assert cikti_ozeti(a) == cikti_ozeti(json.loads(json.dumps(a, ensure_ascii=True)))
        assert len(cikti_ozeti(a)) == 64 and cikti_ozeti(a) == cikti_ozeti(a).lower()

    def test_icerik_degisince_ozet_degisir(self):
        assert cikti_ozeti({"a": 1}) != cikti_ozeti({"a": 2})
        assert cikti_ozeti({"a": 4}) != cikti_ozeti({"a": 4.0})  # tür farkı özetle görünür

    def test_nan_reddedilir(self):
        with pytest.raises(ValueError):
            cikti_ozeti({"a": float("nan")})

    def test_veritabanindan_okunan_json_ayni_ozeti_verir(self, db_session):
        cikti = {"dersler": [{"ders_adi": "Ağ Güvenliği", "yerel_kredi": 4, "guven_skoru": 0.95, "iki": 2.0}],
                 "ic": {"ic2": [1, 2, {"x": None}]}}
        _, _, surum, _, _ = _hazir(db_session)
        a = _analiz(db_session, surum, durum="isleniyor")
        servis.analizi_basarili_bitir(db_session, a, cikti=cikti, belge_turu="transkript", parser_surumu="t-0",
                                      sozlesme_surumu="1.1", ayrisma_durumu=AyrismaDurumuEnum.tamamlandi)
        db_session.commit()
        db_session.expire_all()
        ham = db_session.query(ParserHamCikti).filter_by(analysis_id=a.id).one()
        assert ham.cikti == cikti
        assert cikti_ozeti(ham.cikti) == ham.cikti_sha256

    def test_none_degeri_sql_null_degil_json_ic_degeri_olarak_korunur(self, db_session):
        _, _, surum, _, _ = _hazir(db_session)
        a = _analiz(db_session, surum, durum="isleniyor")
        servis.analizi_basarili_bitir(db_session, a, cikti={"agno": None}, belge_turu="transkript",
                                      parser_surumu="t-0", sozlesme_surumu="1.1",
                                      ayrisma_durumu=AyrismaDurumuEnum.kismi)
        db_session.commit()
        db_session.expire_all()
        assert db_session.query(ParserHamCikti).filter_by(analysis_id=a.id).one().cikti == {"agno": None}
