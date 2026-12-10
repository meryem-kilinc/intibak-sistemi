"""Düzeltme denetimleri, hata_kodu ve düzeltilmiş görünüm testleri (SQLite)."""

import pytest

from app.agents.parser.sozlesme import HataKodu
from app.core import parser_servis as servis
from app.core.parser_gorunum import analiz_gorunumu, gorunum_olustur
from app.models import (
    AnalizDurumEnum, AyrismaDurumuEnum, DersKaynagiEnum, DosyaTurEnum, DuzeltmeTuruEnum, ParserAnaliz,
    ParserDuzeltme, ParserHamCikti,
)

from test_parser_veritabani import _belge, _dilekce, _kullanici

HAM, EKLENEN = DersKaynagiEnum.ham, DersKaynagiEnum.eklenen
D = DuzeltmeTuruEnum
UYARI = {"kod": "agno_bulunamadi", "mesaj": "m"}
TRANSKRIPT = {"sozlesme_surumu": "1.1", "uyarilar": [dict(UYARI), dict(UYARI)],
              "dersler": [{"ders_kodu": "BM101", "ders_adi": "Programlama I", "yerel_kredi": 4, "not": "AA"},
                          {"ders_adi": "Fizik", "yerel_kredi": 3, "not": "BB"}]}
PAKET = {"sozlesme_surumu": "1.1", "uyarilar": [],
         "dersler": [{"ders_kodu": "BIL101", "ders_adi": "Algoritma", "yerel_kredi": 4,
                      "haftalik_konular": ["Dizi", "Döngü"], "ders_aciklamasi": "x"}]}


def hazir(db, cikti=TRANSKRIPT, belge_turu="transkript", tur=DosyaTurEnum.transkript):
    hoca = _kullanici(db, "hoca@ksu.edu.tr")
    p = _dilekce(db)
    _, surum = _belge(db, p, tur)
    a = servis.analiz_olustur(db, surum.id, hoca)
    servis.analizi_baslat(db, a)
    servis.analizi_basarili_bitir(db, a, cikti=cikti, belge_turu=belge_turu, parser_surumu="p-1",
                                  sozlesme_surumu="1.1", ayrisma_durumu=AyrismaDurumuEnum.tamamlandi)
    db.commit()
    return a, hoca


def paket(db):
    return hazir(db, PAKET, "ders_bilgi_paketi", DosyaTurEnum.hedef_ders_icerigi)


def kaydet(db, a, hoca, *girdiler):
    surum = db.get(ParserAnaliz, a.id).duzeltme_surumu
    yeni = servis.duzeltmeleri_kaydet(db, a.id, surum, list(girdiler), hoca)
    db.commit()
    return yeni


def reddedilir(db, a, hoca, *girdiler):
    onceki_surum = db.get(ParserAnaliz, a.id).duzeltme_surumu
    onceki_sayi = db.query(ParserDuzeltme).count()
    with pytest.raises(servis.GecersizDuzeltme):
        servis.duzeltmeleri_kaydet(db, a.id, onceki_surum, list(girdiler), hoca)
    db.rollback()
    # savepoint: hiçbir satır yazılmaz, sürüm artmaz
    assert db.get(ParserAnaliz, a.id).duzeltme_surumu == onceki_surum
    assert db.query(ParserDuzeltme).count() == onceki_sayi


def alan(sira, ad, deger, kaynak=HAM, **kw):
    return servis.DuzeltmeGirdisi(tur=D.alan_duzeltme, ders_kaynagi=kaynak, ders_sirasi=sira, alan=ad,
                                  yeni_deger=deger, **kw)


def ekle(**alanlar):
    return servis.DuzeltmeGirdisi(tur=D.ders_ekleme, ders_kaynagi=EKLENEN, yeni_deger=alanlar)


def ders_degil(sira, kaynak=HAM):
    return servis.DuzeltmeGirdisi(tur=D.ders_degil, ders_kaynagi=kaynak, ders_sirasi=sira)


def geri_al(sira, kaynak=HAM):
    return servis.DuzeltmeGirdisi(tur=D.ders_degil_geri_al, ders_kaynagi=kaynak, ders_sirasi=sira)


def uyari(tur, sira):
    return servis.DuzeltmeGirdisi(tur=tur, uyari_sirasi=sira)


# ── hata_kodu ──────────────────────────────────────────────────────────────────────

class TestHataKodu:
    def _isleniyor(self, db):
        hoca = _kullanici(db, "hoca@ksu.edu.tr")
        _, surum = _belge(db, _dilekce(db), DosyaTurEnum.transkript)
        a = servis.analiz_olustur(db, surum.id, hoca)
        servis.analizi_baslat(db, a)
        db.commit()
        return a

    def _bitir(self, db, a, cikti, durum, **kw):
        return servis.analizi_basarili_bitir(db, a, cikti=cikti, belge_turu="transkript", parser_surumu="p-1",
                                             sozlesme_surumu="1.1", ayrisma_durumu=durum, **kw)

    def test_basarisiz_cikti_saklanir_ve_hata_kodu_yazilir(self, db_session):
        a = self._isleniyor(db_session)
        cikti = {"ayrisma_durumu": "basarisiz", "hata_kodu": "ders_bulunamadi", "uyarilar": [UYARI], "dersler": []}
        ham = self._bitir(db_session, a, cikti, AyrismaDurumuEnum.basarisiz, hata_kodu="ders_bulunamadi")
        db_session.commit()
        a = db_session.get(ParserAnaliz, a.id)
        assert a.durum == AnalizDurumEnum.basarisiz and a.hata_kodu == "ders_bulunamadi"
        assert a.bitis_tarihi is not None and ham.cikti["uyarilar"] == [UYARI]   # ham çıktı korunur

    @pytest.mark.parametrize("kod", [k.value for k in HataKodu])
    def test_sozlesmedeki_her_hata_kodu_kabul_edilir(self, db_session, kod):
        """Parser sözleşmesine yeni hata kodu eklenince (HataKodu listesi) servis ek değişiklik istemez."""
        a = self._isleniyor(db_session)
        self._bitir(db_session, a, {"hata_kodu": kod}, AyrismaDurumuEnum.basarisiz, hata_kodu=kod)
        db_session.commit()
        assert db_session.get(ParserAnaliz, a.id).hata_kodu == kod

    def test_cikti_hata_kodu_parametreyle_ayniysa_kabul_degilse_ret(self, db_session):
        a = self._isleniyor(db_session)
        cikti = {"hata_kodu": "bos_pdf"}
        with pytest.raises(servis.AnalizHatasi) as e:
            self._bitir(db_session, a, cikti, AyrismaDurumuEnum.basarisiz, hata_kodu="pdf_degil")
        assert e.value.kod == "hata_kodu_tutarsiz"

    @pytest.mark.parametrize("kw, kod", [
        ({}, "hata_kodu_zorunlu"), ({"hata_kodu": "uydurma"}, "hata_kodu_gecersiz"),
    ])
    def test_basarisizda_kod_zorunlu_ve_gecerli(self, db_session, kw, kod):
        a = self._isleniyor(db_session)
        with pytest.raises(servis.AnalizHatasi) as e:
            self._bitir(db_session, a, {}, AyrismaDurumuEnum.basarisiz, **kw)
        assert e.value.kod == kod
        db_session.rollback()
        # hiçbir şey yazılmadı: analiz hâlâ isleniyor ve ham çıktı yok
        assert db_session.get(ParserAnaliz, a.id).durum == AnalizDurumEnum.isleniyor
        assert db_session.query(ParserHamCikti).count() == 0

    @pytest.mark.parametrize("durum", [AyrismaDurumuEnum.tamamlandi, AyrismaDurumuEnum.kismi])
    def test_basarili_durumda_kod_verilemez(self, db_session, durum):
        a = self._isleniyor(db_session)
        with pytest.raises(servis.AnalizHatasi) as e:
            self._bitir(db_session, a, TRANSKRIPT, durum, hata_kodu="bos_pdf")
        assert e.value.kod == "hata_kodu_beklenmiyor"

    def test_basarili_cikti_hata_kodu_olmadan_calismaya_devam_eder(self, db_session):
        a = self._isleniyor(db_session)
        self._bitir(db_session, a, TRANSKRIPT, AyrismaDurumuEnum.tamamlandi)
        db_session.commit()
        assert db_session.get(ParserAnaliz, a.id).hata_kodu is None

    def test_basarisiz_analizde_duzeltme_yapilamaz(self, db_session):
        a = self._isleniyor(db_session)
        self._bitir(db_session, a, {"hata_kodu": "bos_pdf"}, AyrismaDurumuEnum.basarisiz, hata_kodu="bos_pdf")
        db_session.commit()
        hoca = _kullanici(db_session, "hoca@ksu.edu.tr")
        with pytest.raises(servis.AnalizOnaylanamaz):
            servis.duzeltmeleri_kaydet(db_session, a.id, 0, [alan(0, "yerel_kredi", 3)], hoca)


# ── Sıra sınırları ──────────────────────────────────────────────────────────────────

class TestSiraSiniri:
    def test_ham_ders_sirasi_sinirda_kabul_disinda_ret(self, db_session):
        a, hoca = hazir(db_session)
        kaydet(db_session, a, hoca, alan(1, "yerel_kredi", 2))            # son ders: kabul
        reddedilir(db_session, a, hoca, alan(2, "yerel_kredi", 2))        # ham çıktıda yalnızca 2 ders var
        reddedilir(db_session, a, hoca, alan(-1, "yerel_kredi", 2))

    def test_ders_degil_ve_geri_al_icin_de_sinir(self, db_session):
        a, hoca = hazir(db_session)
        reddedilir(db_session, a, hoca, ders_degil(2))
        reddedilir(db_session, a, hoca, geri_al(2))

    def test_uyari_sirasi_sinirdan_buyukse_ret(self, db_session):
        a, hoca = hazir(db_session)
        kaydet(db_session, a, hoca, uyari(D.uyari_kapatma, 1))            # son uyarı: kabul
        reddedilir(db_session, a, hoca, uyari(D.uyari_kapatma, 2))
        reddedilir(db_session, a, hoca, uyari(D.uyari_acma, 5))

    def test_uyarisi_olmayan_analizde_uyari_duzeltmesi_ret(self, db_session):
        a, hoca = paket(db_session)
        reddedilir(db_session, a, hoca, uyari(D.uyari_kapatma, 0))

    def test_eklenen_ders_sirasi_yalniz_eklenmis_derse_gider(self, db_session):
        a, hoca = hazir(db_session)
        reddedilir(db_session, a, hoca, alan(0, "yerel_kredi", 2, kaynak=EKLENEN))   # henüz ekleme yok
        kaydet(db_session, a, hoca, ekle(ders_adi="Kimya"))
        kaydet(db_session, a, hoca, alan(0, "yerel_kredi", 2, kaynak=EKLENEN))
        reddedilir(db_session, a, hoca, alan(1, "yerel_kredi", 2, kaynak=EKLENEN))

    def test_eklenen_ders_ayni_kaydetmede_eklenip_duzeltilebilir(self, db_session):
        a, hoca = hazir(db_session)
        kaydet(db_session, a, hoca, ekle(ders_adi="Kimya", yerel_kredi=3),
               alan(0, "yerel_kredi", 4, kaynak=EKLENEN))
        k = db_session.query(ParserDuzeltme).filter_by(tur=D.alan_duzeltme).one()
        assert k.eski_deger == 3 and k.yeni_deger == 4

    def test_ders_ekleme_sirasi_servis_tarafindan_yazilir_ve_numaralanmaz(self, db_session):
        a, hoca = hazir(db_session)
        kaydet(db_session, a, hoca, ekle(ders_adi="A"), ders_degil(0, EKLENEN))
        kaydet(db_session, a, hoca, ekle(ders_adi="B"))
        eklemeler = (db_session.query(ParserDuzeltme).filter_by(tur=D.ders_ekleme)
                     .order_by(ParserDuzeltme.surum_no, ParserDuzeltme.id).all())
        assert [k.ders_sirasi for k in eklemeler] == [0, 1]       # ders_degil sırayı kaydırmaz

    def test_istemcinin_gonderdigi_ders_sirasi_ders_eklemede_yok_sayilir(self, db_session):
        a, hoca = hazir(db_session)
        g = servis.DuzeltmeGirdisi(tur=D.ders_ekleme, ders_kaynagi=EKLENEN, ders_sirasi=99, yeni_deger={"ders_adi": "A"})
        kaydet(db_session, a, hoca, g)
        assert db_session.query(ParserDuzeltme).filter_by(tur=D.ders_ekleme).one().ders_sirasi == 0


# ── eski_deger ──────────────────────────────────────────────────────────────────────

class TestEskiDeger:
    def test_servis_gercek_eski_degeri_hesaplar_istemcininkini_yok_sayar(self, db_session):
        a, hoca = hazir(db_session)
        kaydet(db_session, a, hoca, alan(0, "yerel_kredi", 5, eski_deger=999))
        kaydet(db_session, a, hoca, alan(0, "yerel_kredi", 6, eski_deger=None))
        k = db_session.query(ParserDuzeltme).order_by(ParserDuzeltme.id).all()
        assert [(x.eski_deger, x.yeni_deger) for x in k] == [(4, 5), (5, 6)]

    def test_ayni_kaydetmede_ardisik_duzeltme_oncekinin_yeni_degerini_gorur(self, db_session):
        a, hoca = hazir(db_session)
        kaydet(db_session, a, hoca, alan(0, "not", "BA"), alan(0, "not", "CB"))
        k = db_session.query(ParserDuzeltme).order_by(ParserDuzeltme.id).all()
        assert [(x.eski_deger, x.yeni_deger) for x in k] == [("AA", "BA"), ("BA", "CB")]

    def test_hamda_olmayan_alanin_eski_degeri_null(self, db_session):
        a, hoca = hazir(db_session)
        kaydet(db_session, a, hoca, alan(1, "ders_kodu", "FZ101"))     # 2. dersin kodu yoktu
        assert db_session.query(ParserDuzeltme).one().eski_deger is None


# ── Alan denetimleri ─────────────────────────────────────────────────────────────────

class TestAlanDenetimi:
    def test_transkriptte_paket_alani_duzeltilemez(self, db_session):
        a, hoca = hazir(db_session)
        reddedilir(db_session, a, hoca, alan(0, "ders_aciklamasi", "x"))
        reddedilir(db_session, a, hoca, ekle(ders_adi="A", haftalik_konular=["x"]))

    def test_pakette_transkript_alani_duzeltilemez(self, db_session):
        a, hoca = paket(db_session)
        reddedilir(db_session, a, hoca, alan(0, "not", "AA"))
        reddedilir(db_session, a, hoca, alan(0, "donem", "2023"))
        kaydet(db_session, a, hoca, alan(0, "ders_aciklamasi", "yeni"))

    @pytest.mark.parametrize("alanlar", [
        {"ders_adi": ""}, {"ders_kodu": None, "ders_adi": None}, {"yerel_kredi": 3},
        {"ders_adi": "A", "yerel_kredi": 31}, {"ders_adi": "A", "yerel_kredi": 2.5}, {"ders_adi": "A", "yerel_kredi": True},
        {"ders_adi": "A" * 301}, {"ders_kodu": "K" * 31}, {"ders_adi": "A", "not": "N" * 11},
        {"ders_adi": "A", "donem": "d" * 61}, {"ders_adi": "A", "bilinmeyen": 1}, {"ders_adi": "A", "akts": 5},
    ])
    def test_ders_ekleme_alanlari_sozlesmeye_uygun_olmali(self, db_session, alanlar):
        a, hoca = hazir(db_session)
        reddedilir(db_session, a, hoca, ekle(**alanlar))

    def test_gecerli_ders_ekleme_kabul(self, db_session):
        a, hoca = hazir(db_session)
        kaydet(db_session, a, hoca, ekle(ders_kodu="K1", yerel_kredi=0, **{"not": "AA", "donem": "2023-Güz"}))
        kaydet(db_session, a, hoca, ekle(ders_adi="Sadece ad"))

    def test_ders_ekleme_yeni_deger_sozluk_olmali(self, db_session):
        a, hoca = hazir(db_session)
        g = servis.DuzeltmeGirdisi(tur=D.ders_ekleme, ders_kaynagi=EKLENEN, yeni_deger="Kimya")
        reddedilir(db_session, a, hoca, g)

    def test_paket_ders_eklemede_listeler_dogrulanir(self, db_session):
        a, hoca = paket(db_session)
        reddedilir(db_session, a, hoca, ekle(ders_adi="A", haftalik_konular=[]))          # boş liste yasak
        reddedilir(db_session, a, hoca, ekle(ders_adi="A", haftalik_konular=["a", 3]))
        kaydet(db_session, a, hoca, ekle(ders_adi="A", haftalik_konular=["a"], ogrenme_ciktilari=None))

    def test_alan_duzeltmede_bos_liste_reddedilir_null_kabul(self, db_session):
        a, hoca = paket(db_session)
        reddedilir(db_session, a, hoca, alan(0, "haftalik_konular", []))
        kaydet(db_session, a, hoca, alan(0, "haftalik_konular", None))

    def test_k3_duzeltme_dersi_kodsuz_ve_adsiz_birakamaz(self, db_session):
        a, hoca = hazir(db_session)
        reddedilir(db_session, a, hoca, alan(1, "ders_adi", None))        # 2. dersin kodu yok, adı silinemez
        kaydet(db_session, a, hoca, alan(1, "ders_kodu", "FZ1"))
        kaydet(db_session, a, hoca, alan(1, "ders_adi", None))            # artık kod var
        reddedilir(db_session, a, hoca, alan(1, "ders_kodu", ""))         # ikisi de boşalırdı


# ── Ders değil ve geri alma ──────────────────────────────────────────────────────────

class TestDersDegil:
    def test_isaretlenen_ders_geri_alinir(self, db_session):
        a, hoca = hazir(db_session)
        kaydet(db_session, a, hoca, ders_degil(0))
        assert analiz_gorunumu(db_session, a.id).dersler[0].ders_degil is True
        kaydet(db_session, a, hoca, geri_al(0))
        g = analiz_gorunumu(db_session, a.id)
        assert g.dersler[0].ders_degil is False and len(g.dersler) == 2   # sıra kaymaz

    def test_isaretsiz_ders_geri_alinamaz(self, db_session):
        a, hoca = hazir(db_session)
        reddedilir(db_session, a, hoca, geri_al(0))

    def test_ayni_kaydetmede_isaretle_ve_geri_al_sonra_tekrar_geri_al_ret(self, db_session):
        a, hoca = hazir(db_session)
        kaydet(db_session, a, hoca, ders_degil(0), geri_al(0))
        reddedilir(db_session, a, hoca, geri_al(0))

    def test_eklenen_ders_de_isaretlenip_geri_alinir(self, db_session):
        a, hoca = hazir(db_session)
        kaydet(db_session, a, hoca, ekle(ders_adi="Kimya"), ders_degil(0, EKLENEN))
        kaydet(db_session, a, hoca, geri_al(0, EKLENEN))
        assert analiz_gorunumu(db_session, a.id).dersler[-1].ders_degil is False

    def test_geri_al_icin_ders_alanlari_zorunlu(self, db_session):
        a, hoca = hazir(db_session)
        reddedilir(db_session, a, hoca, servis.DuzeltmeGirdisi(tur=D.ders_degil_geri_al))


# ── Düzeltilmiş görünüm ──────────────────────────────────────────────────────────────

class TestGorunum:
    def test_ham_cikti_artı_duzeltmeler(self, db_session):
        a, hoca = hazir(db_session)
        kaydet(db_session, a, hoca, alan(0, "yerel_kredi", 5), ekle(ders_adi="Kimya", yerel_kredi=3),
               uyari(D.uyari_kapatma, 1))
        kaydet(db_session, a, hoca, ders_degil(1), alan(0, "yerel_kredi", 6))
        g = analiz_gorunumu(db_session, a.id)
        assert g.belge_turu == "transkript"
        assert [(d.kaynak, d.sira) for d in g.dersler] == [(HAM, 0), (HAM, 1), (EKLENEN, 0)]
        assert g.dersler[0].alanlar["yerel_kredi"] == 6 and g.dersler[0].duzeltilen_alanlar == ["yerel_kredi"]
        assert g.dersler[1].ders_degil and not g.dersler[0].ders_degil
        assert g.dersler[2].alanlar == {"ders_adi": "Kimya", "yerel_kredi": 3}
        assert [u.etkin for u in g.uyarilar] == [True, False]

    def test_ham_cikti_degismez(self, db_session):
        a, hoca = hazir(db_session)
        kaydet(db_session, a, hoca, alan(0, "yerel_kredi", 5))
        ham = db_session.query(ParserHamCikti).one()
        assert ham.cikti["dersler"][0]["yerel_kredi"] == 4

    def test_gorunum_ham_ciktiyi_kirletmez(self):
        cikti = {"dersler": [{"ders_adi": "A", "haftalik_konular": ["x"]}], "uyarilar": []}
        g = gorunum_olustur(cikti, "ders_bilgi_paketi", [])
        g.dersler[0].alanlar["haftalik_konular"].append("y")
        assert cikti["dersler"][0]["haftalik_konular"] == ["x"]

    def test_ham_cikti_yoksa_none(self, db_session):
        hoca = _kullanici(db_session, "hoca@ksu.edu.tr")
        _, surum = _belge(db_session, _dilekce(db_session), DosyaTurEnum.transkript)
        a = servis.analiz_olustur(db_session, surum.id, hoca)
        db_session.commit()
        assert analiz_gorunumu(db_session, a.id) is None

    def test_ham_cikti_olmayan_analizde_duzeltme_ret(self, db_session, monkeypatch):
        """Başarılı durumda ama ham çıktısız bir analiz (tutarsız veri) düzeltme kabul etmez."""
        a, hoca = hazir(db_session)
        db_session.query(ParserHamCikti).delete(synchronize_session=False)
        db_session.commit()
        reddedilir(db_session, a, hoca, alan(0, "yerel_kredi", 3))
