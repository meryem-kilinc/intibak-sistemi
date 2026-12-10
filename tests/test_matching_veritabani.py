"""
Matching veritabanı testleri (Matching Model Taslağı v2.2). SQLite'ta çalışır; PostgreSQL'e özgü
tetikleyiciler `tests/test_postgres_tetikleyiciler.py` dosyasındadır.
"""

import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError

from app import models
from app.core import matching_servis as ms
from app.core import parser_servis as servis
from app.core.matching_gecerlilik import calistirma_gecerli_mi, en_guncel_gecerli_calistirma
from app.core.degismezlik import DegismezKayitHatasi, TutarsizMatchingHatasi
from app.core.ozet import cikti_ozeti
from app.models import (
    DosyaTurEnum, MatchingCalistirma, MatchingCalistirmaAnalizi, MatchingCiftSonucu, MatchingDurumEnum,
    MatchingRolEnum, ParserAnaliz, Petition, PetitionCourse, RolEnum,
)
from matching_yardimcilar import (
    AYARLAR, gercek_cikti_kur, GEREKLI, analizler, calistirma, cikti, dilekce, hazir, kullanici, onayli_belge, sonuc_satiri, tamamla,
)

D = MatchingDurumEnum


def sayi(db, model):
    return db.execute(select(func.count()).select_from(model)).scalar()


def hata_bekle(db, hata, islem):
    with pytest.raises(hata):
        islem()
    db.rollback()


# ── Çalıştırma oluşturma ─────────────────────────────────────────────────────────

class TestOlusturma:
    def test_olusturur_ve_ciftleri_d7_koduyla_kopyalar(self, db_session):
        h = hazir(db_session)
        c = calistirma(db_session, h, baslat=False)
        assert c.durum == D.bekliyor and c.sozlesme_surumu == "1.0" and c.baslatan_id == h["hoca"].id
        kodlar = [(g["kaynak_ders_kodu"], g["hedef_ders_kodu"]) for g in c.girdi_ciftleri]
        assert kodlar == [("CENG101", "BM101"), ("Özel-Ders", "BM102")]  # normalleşen -> normal, diğeri olduğu gibi

    def test_bos_kod_null_olur(self, db_session):
        assert ms.kod_normallestir("  ") is None and ms.kod_normallestir(None) is None
        assert ms.kod_normallestir("blm-101") == "BLM101"

    def test_ogrenci_baslatamaz_ve_kayit_yazilmaz(self, db_session):
        h = hazir(db_session)
        ogrenci = kullanici(db_session, "ogrenci@ksu.edu.tr")
        with pytest.raises(ms.CalistirmaOlusturulamaz) as e:
            ms.calistirma_olustur(db_session, h["p"].id, ogrenci, matching_surumu="m", ad_yontemi="a",
                                  ayarlar=AYARLAR, gerekli_turler=GEREKLI)
        assert e.value.neden == "baslatan_gecersiz" and sayi(db_session, MatchingCalistirma) == 0

    def test_baslatan_yok_reddedilir(self, db_session):
        h = hazir(db_session)
        with pytest.raises(ms.CalistirmaOlusturulamaz) as e:
            ms.calistirma_olustur(db_session, h["p"].id, None, matching_surumu="m", ad_yontemi="a",
                                  ayarlar=AYARLAR, gerekli_turler=GEREKLI)
        assert e.value.neden == "baslatan_gecersiz"

    def test_cift_yoksa_reddedilir(self, db_session):
        h = hazir(db_session, kodlar=())
        with pytest.raises(ms.CalistirmaOlusturulamaz) as e:
            calistirma(db_session, h)
        assert e.value.neden == "dilekcede_cift_yok" and sayi(db_session, MatchingCalistirma) == 0

    def test_onaysiz_analiz_reddedilir(self, db_session):
        hoca, p = kullanici(db_session, "hoca@ksu.edu.tr"), dilekce(db_session)
        onayli_belge(db_session, p, DosyaTurEnum.transkript, hoca)
        with pytest.raises(ms.CalistirmaOlusturulamaz) as e:
            ms.calistirma_olustur(db_session, p.id, hoca, matching_surumu="m", ad_yontemi="a", ayarlar=AYARLAR,
                                  gerekli_turler=GEREKLI)
        assert e.value.neden == "belge_yok" and sayi(db_session, MatchingCalistirma) == 0

    def test_onay_gecersizse_reddedilir(self, db_session):
        h = hazir(db_session)
        servis.duzeltmeleri_kaydet(db_session, h["kaynak"].id, 0,
                                   [servis.DuzeltmeGirdisi(tur=models.DuzeltmeTuruEnum.alan_duzeltme,
                                                           ders_kaynagi=models.DersKaynagiEnum.ham, ders_sirasi=0,
                                                           alan="yerel_kredi", yeni_deger=5)], h["hoca"])
        db_session.commit()
        with pytest.raises(ms.CalistirmaOlusturulamaz) as e:
            calistirma(db_session, h)
        assert e.value.neden == "onay_gecersiz"


# ── Durum geçişleri ──────────────────────────────────────────────────────────────

class TestDurumGecisleri:
    def test_baslat_yalniz_bekliyorken(self, db_session):
        h = hazir(db_session)
        c = calistirma(db_session, h)  # isleniyor
        assert c.durum == D.isleniyor and c.baslangic_tarihi is not None
        with pytest.raises(ms.GecersizDurumGecisi):
            ms.calistirmayi_baslat(db_session, c)

    def test_basarisiz_yalniz_isleniyorken(self, db_session):
        h = hazir(db_session)
        c = calistirma(db_session, h, baslat=False)
        with pytest.raises(ms.GecersizDurumGecisi):
            ms.calistirmayi_basarisiz_yap(db_session, c, "beklenmeyen_hata")
        assert c.durum == D.bekliyor and c.hata_kodu is None

    @pytest.mark.parametrize("kod", ["onay_gecersiz", "sozlesme_surumu_desteklenmiyor", "hedef_paket_yok",
                                     "cift_yok", "beklenmeyen_hata"])
    def test_basarisiz_kodlari(self, db_session, kod):
        c = calistirma(db_session, hazir(db_session))
        ms.calistirmayi_basarisiz_yap(db_session, c, kod)
        db_session.commit()
        assert c.durum == D.basarisiz and c.hata_kodu == kod and c.bitis_tarihi is not None

    def test_gecersiz_hata_kodu_durumu_degistirmez(self, db_session):
        c = calistirma(db_session, hazir(db_session))
        with pytest.raises(ms.GecersizHataKodu):
            ms.calistirmayi_basarisiz_yap(db_session, c, "uydurma")
        db_session.refresh(c)
        assert c.durum == D.isleniyor and c.hata_kodu is None

    def test_basarisiz_yap_durum_ve_hata_kodu_tek_update_ile_yazilir(self, db_session):
        """Tutarsız kayıt yok: durum, hata_kodu ve bitis_tarihi TEK UPDATE deyimiyle yazılır.

        (pysqlite SAVEPOINT/geri alma davranışı gerçek bir işlem sınırı kanıtlamaz; geri alma kanıtı
        PostgreSQL testindedir: test_basarisiz_yap_geri_alinirsa_ikisi_birlikte_geri_alinir.)"""
        from sqlalchemy import event
        c = calistirma(db_session, hazir(db_session))
        deyimler = []
        motor = db_session.get_bind()

        def yakala(conn, cursor, statement, *a):
            if statement.lstrip().upper().startswith("UPDATE MATCHING_RUNS"):
                deyimler.append(statement)

        event.listen(motor, "before_cursor_execute", yakala)
        try:
            ms.calistirmayi_basarisiz_yap(db_session, c, "beklenmeyen_hata")
        finally:
            event.remove(motor, "before_cursor_execute", yakala)
        assert len(deyimler) == 1
        for sutun in ("durum", "hata_kodu", "bitis_tarihi"):
            assert sutun in deyimler[0].split("WHERE")[0]
        db_session.commit()
        satir = db_session.execute(text("SELECT durum, hata_kodu FROM matching_runs")).one()
        assert tuple(satir) == ("basarisiz", "beklenmeyen_hata")

    def test_ikili_kisit_durum_basarisiz_hata_kodsuz_olmaz(self, db_session):
        c = calistirma(db_session, hazir(db_session))
        hata_bekle(db_session, IntegrityError, lambda: db_session.execute(
            text("UPDATE matching_runs SET durum='basarisiz' WHERE id=:i"), {"i": c.id}))

    def test_ikili_kisit_hata_kodu_basarisizsiz_olmaz(self, db_session):
        c = calistirma(db_session, hazir(db_session))
        hata_bekle(db_session, IntegrityError, lambda: db_session.execute(
            text("UPDATE matching_runs SET hata_kodu='cift_yok' WHERE id=:i"), {"i": c.id}))

    def test_terminal_durum_yeniden_baslatilamaz(self, db_session):
        c = calistirma(db_session, hazir(db_session))
        ms.calistirmayi_basarisiz_yap(db_session, c, "cift_yok")
        db_session.commit()
        with pytest.raises(ms.GecersizDurumGecisi):
            ms.calistirmayi_baslat(db_session, c)
        with pytest.raises(ms.GecersizDurumGecisi):
            ms.calistirmayi_basarisiz_yap(db_session, c, "cift_yok")

    @pytest.mark.parametrize("eski,yeni,izinli", [
        (D.bekliyor, D.isleniyor, True), (D.bekliyor, D.tamamlandi, False), (D.bekliyor, D.basarisiz, False),
        (D.isleniyor, D.bekliyor, False), (D.isleniyor, D.basarisiz, True),
        (D.basarisiz, D.isleniyor, False),
        (D.basarisiz, D.bekliyor, False),
    ])
    def test_orm_gecis_matrisi(self, db_session, eski, yeni, izinli):
        """ORM dinleyicisi, hizmet katmanından bağımsız olarak geçersiz geçişi reddeder."""
        c = calistirma(db_session, hazir(db_session), baslat=False)
        if eski != D.bekliyor:
            ms.calistirmayi_baslat(db_session, c)
        if eski == D.basarisiz:
            ms.calistirmayi_basarisiz_yap(db_session, c, "cift_yok")
        db_session.commit()
        c.durum = yeni
        if yeni == D.basarisiz:
            c.hata_kodu = "cift_yok"
        if izinli:
            db_session.flush()
        else:
            with pytest.raises(DegismezKayitHatasi):
                db_session.flush()
        db_session.rollback()

    def test_tamamlandi_terminaldir(self, db_session):
        h = hazir(db_session)
        c = tamamla(db_session, h, calistirma(db_session, h))
        c.durum = D.isleniyor
        with pytest.raises(DegismezKayitHatasi):
            db_session.flush()
        db_session.rollback()
        with pytest.raises(ms.GecersizDurumGecisi):
            ms.calistirmayi_basarisiz_yap(db_session, c, "cift_yok")


# ── Tamamlama ────────────────────────────────────────────────────────────────────

class TestTamamlama:
    def test_basarili_tamamlama(self, db_session):
        h = hazir(db_session)
        c = calistirma(db_session, h)
        girdi = cikti(h, c)
        tamamla(db_session, h, c, girdi)
        assert c.durum == D.tamamlandi and c.cikti_sha256 == cikti_ozeti(girdi) and c.bitis_tarihi
        assert sayi(db_session, MatchingCiftSonucu) == 2
        roller = {(r.rol, r.onaylanan_duzeltme_surumu) for r in c.analizler}
        assert roller == {(MatchingRolEnum.kaynak_transkript, 0), (MatchingRolEnum.hedef_ders_paketi, 0)}

    def _hicbir_sey_yazilmadi(self, db, c):
        db.rollback()
        db.refresh(c)
        assert c.durum == D.isleniyor and c.cikti is None and c.cikti_sha256 is None
        assert sayi(db, MatchingCalistirmaAnalizi) == 0 and sayi(db, MatchingCiftSonucu) == 0

    def test_rol_eksik(self, db_session):
        h = hazir(db_session)
        c = calistirma(db_session, h)
        with pytest.raises(ms.CalistirmaTamamlanamaz):
            ms.calistirmayi_tamamla(db_session, c, cikti(h, c), {MatchingRolEnum.kaynak_transkript: h["kaynak"].id})
        self._hicbir_sey_yazilmadi(db_session, c)

    def test_cift_eksik(self, db_session):
        h = hazir(db_session)
        c = calistirma(db_session, h)
        girdi = cikti(h, c)
        girdi["sonuclar"].pop()
        with pytest.raises(ms.CalistirmaTamamlanamaz):
            ms.calistirmayi_tamamla(db_session, c, girdi, analizler(h))
        self._hicbir_sey_yazilmadi(db_session, c)

    def test_cift_tekrari(self, db_session):
        h = hazir(db_session)
        c = calistirma(db_session, h)
        girdi = cikti(h, c)
        girdi["sonuclar"].append(dict(girdi["sonuclar"][0]))
        with pytest.raises(ms.CalistirmaTamamlanamaz):
            ms.calistirmayi_tamamla(db_session, c, girdi, analizler(h))
        self._hicbir_sey_yazilmadi(db_session, c)

    def test_ders_kodu_d7e_uymuyor(self, db_session):
        h = hazir(db_session)
        c = calistirma(db_session, h)
        girdi = cikti(h, c)
        girdi["sonuclar"][0]["kaynak_ders_kodu"] = "XYZ999"
        with pytest.raises(ms.CalistirmaTamamlanamaz):
            ms.calistirmayi_tamamla(db_session, c, girdi, analizler(h))
        self._hicbir_sey_yazilmadi(db_session, c)

    def test_atif_yanlis_role_bagli(self, db_session):
        h = hazir(db_session)
        c = calistirma(db_session, h)
        girdi = cikti(h, c)
        girdi["sonuclar"][0]["kaynak_analiz_id"] = h["hedef"].id  # kaynak atfı hedef paketine
        with pytest.raises(ms.CalistirmaTamamlanamaz):
            ms.calistirmayi_tamamla(db_session, c, girdi, analizler(h))
        self._hicbir_sey_yazilmadi(db_session, c)

    def test_bilinmeyen_alan(self, db_session):
        h = hazir(db_session)
        c = calistirma(db_session, h)
        girdi = cikti(h, c)
        girdi["sonuclar"][0]["uydurma"] = 1
        with pytest.raises(ms.CalistirmaTamamlanamaz):
            ms.calistirmayi_tamamla(db_session, c, girdi, analizler(h))
        self._hicbir_sey_yazilmadi(db_session, c)

    def test_onay_gecersiz_analiz(self, db_session):
        h = hazir(db_session)
        c = calistirma(db_session, h)
        servis.duzeltmeleri_kaydet(db_session, h["hedef"].id, 0, [servis.DuzeltmeGirdisi(
            tur=models.DuzeltmeTuruEnum.alan_duzeltme, ders_kaynagi=models.DersKaynagiEnum.ham, ders_sirasi=0,
            alan="yerel_kredi", yeni_deger=9)], h["hoca"])
        db_session.commit()
        with pytest.raises(ms.CalistirmaTamamlanamaz):
            ms.calistirmayi_tamamla(db_session, c, cikti(h, c), analizler(h))
        self._hicbir_sey_yazilmadi(db_session, c)

    def test_baska_dilekcenin_analizi(self, db_session):
        h = hazir(db_session)
        h2 = hazir(db_session)
        c = calistirma(db_session, h)
        with pytest.raises(ms.CalistirmaTamamlanamaz):
            ms.calistirmayi_tamamla(db_session, c, cikti(h, c), analizler(h2))
        self._hicbir_sey_yazilmadi(db_session, c)

    def test_ayni_analiz_iki_role_baglanamaz(self, db_session):
        h = hazir(db_session)
        c = calistirma(db_session, h)
        iki = {MatchingRolEnum.kaynak_transkript: h["kaynak"].id, MatchingRolEnum.hedef_ders_paketi: h["kaynak"].id}
        with pytest.raises(ms.CalistirmaTamamlanamaz):
            ms.calistirmayi_tamamla(db_session, c, cikti(h, c), iki)
        self._hicbir_sey_yazilmadi(db_session, c)

    def test_yalniz_isleniyorken(self, db_session):
        h = hazir(db_session)
        c = calistirma(db_session, h, baslat=False)
        with pytest.raises(ms.GecersizDurumGecisi):
            ms.calistirmayi_tamamla(db_session, c, cikti(h, c), analizler(h))

    @staticmethod
    def _ic_ice(satir):
        s = dict(satir)
        s["kaynak_ders_ref"] = {"analiz_id": s.pop("kaynak_analiz_id"), "ders_sirasi": s.pop("kaynak_ders_sirasi")}
        s["hedef_ders_ref"] = {"analiz_id": s.pop("hedef_analiz_id"), "ders_sirasi": s.pop("hedef_ders_sirasi")}
        s["icerik_bilesenleri"] = {"aciklama": s.pop("icerik_aciklama"), "konular": s.pop("icerik_konular"),
                                   "ciktilar": s.pop("icerik_ciktilar")}
        return s

    def test_ic_ice_sozlesme_ciktisi_duzlestirilir(self, db_session):
        h = hazir(db_session)
        c = calistirma(db_session, h)
        girdi = cikti(h, c)
        girdi["sonuclar"] = [self._ic_ice(x) for x in girdi["sonuclar"]]
        kopya = __import__("copy").deepcopy(girdi)
        tamamla(db_session, h, c, girdi)
        assert girdi == kopya  # çağıranın sözlüğü değişmedi
        assert c.cikti == kopya and c.cikti_sha256 == cikti_ozeti(kopya)  # orijinal (iç içe) biçim saklandı
        s = db_session.query(MatchingCiftSonucu).order_by(MatchingCiftSonucu.id).first()
        assert (s.kaynak_analiz_id, s.kaynak_ders_sirasi) == (h["kaynak"].id, 0)
        assert (s.hedef_analiz_id, s.hedef_ders_sirasi) == (h["hedef"].id, 0)
        assert (s.icerik_aciklama, s.icerik_konular, s.icerik_ciktilar) == (0.7, None, 0.5)

    def test_ic_ice_manuel_inceleme_null_ref(self, db_session):
        h = hazir(db_session)
        c = calistirma(db_session, h)
        girdi = cikti(h, c)
        for x in girdi["sonuclar"]:
            x.update(sonuc_turu="manuel_inceleme", manuel_inceleme_nedeni="kod_eslesmedi", oneri=None,
                     uygulanan_kural=None, gerekce=None, kaynak_analiz_id=None, kaynak_ders_sirasi=None,
                     hedef_analiz_id=None, hedef_ders_sirasi=None, icerik_karsilastirmasi_yapildi=False,
                     icerik_benzerligi=None, icerik_aciklama=None, icerik_konular=None, icerik_ciktilar=None)
        girdi["sonuclar"] = [self._ic_ice(x) for x in girdi["sonuclar"]]
        girdi["sonuclar"][0]["kaynak_ders_ref"] = None
        girdi["sonuclar"][0]["icerik_bilesenleri"] = None
        tamamla(db_session, h, c, girdi)
        assert c.durum == D.tamamlandi

    def test_ic_ice_yanlis_role_bagli_ref(self, db_session):
        h = hazir(db_session)
        c = calistirma(db_session, h)
        girdi = cikti(h, c)
        girdi["sonuclar"] = [self._ic_ice(x) for x in girdi["sonuclar"]]
        girdi["sonuclar"][0]["kaynak_ders_ref"]["analiz_id"] = h["hedef"].id
        with pytest.raises(ms.CalistirmaTamamlanamaz):
            ms.calistirmayi_tamamla(db_session, c, girdi, analizler(h))
        self._hicbir_sey_yazilmadi(db_session, c)

    def test_gercek_eslestir_ciktisi(self, db_session):
        """Matching ekibinin `eslestir()` çıktısı örneği (tests/veri): 3 değerlendirilen + 1 manuel inceleme."""
        import copy
        h, c, girdi = gercek_cikti_kur(db_session)
        kopya = copy.deepcopy(girdi)
        tamamla(db_session, h, c, girdi)
        assert girdi == kopya and c.cikti == kopya and c.cikti_sha256 == cikti_ozeti(kopya)
        satirlar = db_session.query(MatchingCiftSonucu).order_by(MatchingCiftSonucu.id).all()
        assert [(x.sonuc_turu.value, x.oneri.value if x.oneri else None) for x in satirlar] == [
            ("degerlendirildi", "kabul"), ("degerlendirildi", "belirsiz"), ("degerlendirildi", "ret"),
            ("manuel_inceleme", None)]
        assert satirlar[0].icerik_benzerligi == 0.8123 and satirlar[0].icerik_ciktilar == 0.7969
        assert satirlar[1].belirsizlik_nedenleri == ["ders_numarasi_farkli"] and satirlar[1].uyarilar == ["kaynak_icerik_yok"]
        assert satirlar[2].delta_k == -2 and satirlar[2].ad_benzerligi is None
        assert satirlar[3].kaynak_analiz_id is None and satirlar[3].manuel_inceleme_nedeni == "kaynak_transkriptte_yok"

    def test_manuel_inceleme_satiri(self, db_session):
        h = hazir(db_session)
        c = calistirma(db_session, h)
        girdi = cikti(h, c)
        for s in girdi["sonuclar"]:
            s.update(sonuc_turu="manuel_inceleme", manuel_inceleme_nedeni="kod_eslesmedi", oneri=None,
                     uygulanan_kural=None, gerekce=None, kaynak_analiz_id=None, kaynak_ders_sirasi=None,
                     hedef_analiz_id=None, hedef_ders_sirasi=None)
        tamamla(db_session, h, c, girdi)
        assert c.durum == D.tamamlandi


# ── Satır kısıtları ──────────────────────────────────────────────────────────────

class TestSatirKisitlari:
    def _ekle(self, db, h, c, **kw):
        g = c.girdi_ciftleri[0]
        db.add(MatchingCiftSonucu(calistirma_id=c.id, **{**sonuc_satiri(h, g), **kw}))
        db.flush()

    def _kur(self, db):
        h = hazir(db)
        c = calistirma(db, h)
        for rol, a in ((MatchingRolEnum.kaynak_transkript, h["kaynak"]), (MatchingRolEnum.hedef_ders_paketi, h["hedef"])):
            db.add(MatchingCalistirmaAnalizi(calistirma_id=c.id, analiz_id=a.id, rol=rol, onaylanan_duzeltme_surumu=0))
        db.commit()
        return h, c

    def test_gecerli_satir(self, db_session):
        h, c = self._kur(db_session)
        self._ekle(db_session, h, c)

    @pytest.mark.parametrize("kw", [
        dict(sonuc_turu="manuel_inceleme"),                           # neden yok, öneri dolu
        dict(manuel_inceleme_nedeni="x"),                             # degerlendirildi iken neden dolu
        dict(oneri=None),                                             # degerlendirildi, öneri yok
        dict(gerekce=None),
        dict(uygulanan_kural=None),
        dict(kaynak_ders_sirasi=None),                                # atıf yarım
        dict(hedef_ders_sirasi=None),
        dict(kaynak_ders_sirasi=-1),
        dict(ad_benzerligi=1.1), dict(icerik_benzerligi=-0.1), dict(icerik_ciktilar=2),
        dict(icerik_karsilastirmasi_yapildi=False),                   # yapılmadı ama skorlar dolu
        dict(icerik_karsilastirmasi_yapildi=True, icerik_benzerligi=None),
        dict(kaynak_kredi=None),                                      # delta_k dolu kalamaz
        dict(delta_k=None),                                           # krediler dolu, delta_k boş
        dict(delta_k=5),                                              # yanlış fark
    ])
    def test_olumsuz(self, db_session, kw):
        h, c = self._kur(db_session)
        hata_bekle(db_session, IntegrityError, lambda: self._ekle(db_session, h, c, **kw))

    def test_icerik_yapilmadi_tum_skorlar_bos(self, db_session):
        h, c = self._kur(db_session)
        self._ekle(db_session, h, c, icerik_karsilastirmasi_yapildi=False, icerik_benzerligi=None,
                   icerik_aciklama=None, icerik_konular=None, icerik_ciktilar=None)

    def test_kredi_bos_delta_bos(self, db_session):
        h, c = self._kur(db_session)
        self._ekle(db_session, h, c, kaynak_kredi=None, delta_k=None)

    def test_ayni_cift_iki_kez(self, db_session):
        h, c = self._kur(db_session)
        self._ekle(db_session, h, c)
        hata_bekle(db_session, IntegrityError, lambda: self._ekle(db_session, h, c))

    def test_atif_baska_calistirmanin_analizine_olamaz(self, db_session):
        """Bileşik FK: (calistirma_id, analiz_id) run_analyses'te bulunmalı."""
        h, c = self._kur(db_session)
        h2 = hazir(db_session)
        hata_bekle(db_session, IntegrityError,
                   lambda: self._ekle(db_session, h, c, kaynak_analiz_id=h2["kaynak"].id))

    def test_baska_dilekcenin_ders_satiri_reddedilir(self, db_session):
        h, c = self._kur(db_session)
        h2 = hazir(db_session)
        pc = db_session.query(PetitionCourse).filter_by(petition_id=h2["p"].id).first()
        hata_bekle(db_session, TutarsizMatchingHatasi,
                   lambda: self._ekle(db_session, h, c, petition_course_id=pc.id))

    def test_run_analyses_rol_ve_analiz_tekilligi(self, db_session):
        h, c = self._kur(db_session)
        hata_bekle(db_session, IntegrityError, lambda: (db_session.add(MatchingCalistirmaAnalizi(
            calistirma_id=c.id, analiz_id=h["kaynak"].id, rol=MatchingRolEnum.kaynak_ders_paketi,
            onaylanan_duzeltme_surumu=0)), db_session.flush()))

    def test_run_analyses_baska_dilekce_analizi_reddedilir(self, db_session):
        h = hazir(db_session)
        h2 = hazir(db_session)
        c = calistirma(db_session, h)
        hata_bekle(db_session, TutarsizMatchingHatasi, lambda: (db_session.add(MatchingCalistirmaAnalizi(
            calistirma_id=c.id, analiz_id=h2["kaynak"].id, rol=MatchingRolEnum.kaynak_transkript,
            onaylanan_duzeltme_surumu=0)), db_session.flush()))

    def test_run_analyses_negatif_surum(self, db_session):
        h = hazir(db_session)
        c = calistirma(db_session, h)
        hata_bekle(db_session, IntegrityError, lambda: (db_session.add(MatchingCalistirmaAnalizi(
            calistirma_id=c.id, analiz_id=h["kaynak"].id, rol=MatchingRolEnum.kaynak_transkript,
            onaylanan_duzeltme_surumu=-1)), db_session.flush()))

    def test_tamamlandi_cikti_olmadan_olmaz(self, db_session):
        c = calistirma(db_session, hazir(db_session))
        hata_bekle(db_session, IntegrityError, lambda: db_session.execute(
            text("UPDATE matching_runs SET durum='tamamlandi' WHERE id=:i"), {"i": c.id}))

    def test_cikti_ve_sha_birlikte(self, db_session):
        c = calistirma(db_session, hazir(db_session))
        hata_bekle(db_session, IntegrityError, lambda: db_session.execute(
            text("UPDATE matching_runs SET cikti_sha256=:s WHERE id=:i"), {"i": c.id, "s": "a" * 64}))

    def test_sha_uzunlugu(self, db_session):
        c = calistirma(db_session, hazir(db_session))
        hata_bekle(db_session, IntegrityError, lambda: db_session.execute(
            text("UPDATE matching_runs SET cikti='{}', cikti_sha256='abc', durum='tamamlandi' WHERE id=:i"),
            {"i": c.id}))

    def test_gecersiz_durum_degeri(self, db_session):
        c = calistirma(db_session, hazir(db_session))
        hata_bekle(db_session, IntegrityError, lambda: db_session.execute(
            text("UPDATE matching_runs SET durum='uydurma' WHERE id=:i"), {"i": c.id}))

    def test_tarih_sirasi(self, db_session):
        c = calistirma(db_session, hazir(db_session))
        hata_bekle(db_session, IntegrityError, lambda: db_session.execute(
            text("UPDATE matching_runs SET bitis_tarihi='2000-01-01 00:00:00' WHERE id=:i"), {"i": c.id}))


# ── Değişmezlik ──────────────────────────────────────────────────────────────────

class TestDegismezlik:
    def _tamam(self, db):
        h = hazir(db)
        return h, tamamla(db, h, calistirma(db, h))

    @pytest.mark.parametrize("alan,deger", [
        ("ayarlar", {"x": 1}), ("girdi_ciftleri", []), ("matching_surumu", "x"), ("sozlesme_surumu", "9.9"),
        ("ad_yontemi", "x"), ("icerik_yontemi", "x"), ("petition_id", 999),
    ])
    def test_run_degismez_sutunlar(self, db_session, alan, deger):
        h = hazir(db_session)
        c = calistirma(db_session, h)
        setattr(c, alan, deger)
        with pytest.raises(DegismezKayitHatasi):
            db_session.flush()
        db_session.rollback()

    def test_cikti_ikinci_kez_yazilamaz(self, db_session):
        h, c = self._tamam(db_session)
        c.cikti = {"baska": 1}
        with pytest.raises(DegismezKayitHatasi):
            db_session.flush()
        db_session.rollback()

    def test_satirlar_degismez(self, db_session):
        h, c = self._tamam(db_session)
        s = db_session.query(MatchingCiftSonucu).first()
        s.oneri = models.MatchingOneriEnum.ret
        with pytest.raises(DegismezKayitHatasi):
            db_session.flush()
        db_session.rollback()
        ba = db_session.query(MatchingCalistirmaAnalizi).first()
        ba.onaylanan_duzeltme_surumu = 7
        with pytest.raises(DegismezKayitHatasi):
            db_session.flush()
        db_session.rollback()

    def test_toplu_update_reddedilir(self, db_session):
        h, c = self._tamam(db_session)
        for model in (MatchingCiftSonucu, MatchingCalistirmaAnalizi, MatchingCalistirma):
            hata_bekle(db_session, DegismezKayitHatasi,
                       lambda m=model: db_session.execute(update(m.__table__).values(id=m.__table__.c.id)))

    def test_baslatan_dolu_degerden_null_orm(self, db_session):
        c = calistirma(db_session, hazir(db_session))
        c.baslatan_id = None
        db_session.flush()
        db_session.commit()
        c.baslatan_id = kullanici(db_session, "hoca@ksu.edu.tr").id  # NULL'dan dolu değere geçiş yasak
        with pytest.raises(DegismezKayitHatasi):
            db_session.flush()
        db_session.rollback()

    def test_kullanici_silinince_baslatan_null_olur(self, db_session):
        h = hazir(db_session)
        c = calistirma(db_session, h)
        db_session.execute(text("DELETE FROM users WHERE id=:i"), {"i": h["hoca"].id})
        db_session.commit()
        db_session.refresh(c)
        assert c.baslatan_id is None

    def test_terminalde_baslatan_null_gecebilir_ama_baska_sey_degismez(self, db_session):
        h, c = self._tamam(db_session)
        c.baslatan_id = None
        c.hata_kodu = "cift_yok"
        with pytest.raises(DegismezKayitHatasi):
            db_session.flush()
        db_session.rollback()


# ── Silme sırası ─────────────────────────────────────────────────────────────────

class TestSilme:
    def test_dilekce_orm_ile_silinir(self, db_session):
        h = hazir(db_session)
        tamamla(db_session, h, calistirma(db_session, h))
        db_session.delete(db_session.get(Petition, h["p"].id))
        db_session.commit()
        for model in (MatchingCalistirma, MatchingCalistirmaAnalizi, MatchingCiftSonucu, ParserAnaliz):
            assert sayi(db_session, model) == 0

    def test_dilekce_sql_ile_silinir(self, db_session):
        h = hazir(db_session)
        tamamla(db_session, h, calistirma(db_session, h))
        db_session.execute(text("DELETE FROM petitions WHERE id=:i"), {"i": h["p"].id})
        db_session.commit()
        for model in (MatchingCalistirma, MatchingCalistirmaAnalizi, MatchingCiftSonucu):
            assert sayi(db_session, model) == 0

    def test_tek_dilekce_ders_satiri_silinince_yalniz_sonucu_gider(self, db_session):
        h = hazir(db_session)
        c = tamamla(db_session, h, calistirma(db_session, h))
        pc_id = c.girdi_ciftleri[0]["petition_course_id"]
        db_session.execute(text("DELETE FROM petition_courses WHERE id=:i"), {"i": pc_id})
        db_session.commit()
        assert sayi(db_session, MatchingCiftSonucu) == 1 and sayi(db_session, MatchingCalistirma) == 1
        db_session.refresh(c)
        assert calistirma_gecerli_mi(db_session, c).nedenler == ["cift_kumesi_degisti"]

    def test_tek_ders_satiri_orm_ile_silinir(self, db_session):
        h = hazir(db_session)
        tamamla(db_session, h, calistirma(db_session, h))
        satir = db_session.query(PetitionCourse).filter_by(petition_id=h["p"].id).first()
        db_session.delete(satir)
        db_session.commit()
        assert sayi(db_session, MatchingCiftSonucu) == 1

    def test_parser_analizi_matchingde_kullanilirken_tek_basina_silinemez(self, db_session):
        h = hazir(db_session)
        tamamla(db_session, h, calistirma(db_session, h))
        # FK ertelenmiş (dilekçe CASCADE'i için): ihlal işlem sonunda (commit) yakalanır
        db_session.execute(text("DELETE FROM parser_analyses WHERE id=:i"), {"i": h["kaynak"].id})
        hata_bekle(db_session, IntegrityError, db_session.commit)

    def test_belge_silinince_dilekce_zinciri_sirayla_gider(self, db_session):
        h = hazir(db_session)
        tamamla(db_session, h, calistirma(db_session, h))
        belge = db_session.query(models.Document).filter_by(petition_id=h["p"].id,
                                                             tur=DosyaTurEnum.transkript).one()
        hata_bekle(db_session, (IntegrityError, DegismezKayitHatasi), lambda: (db_session.delete(belge),
                                                                                   db_session.flush()))


# ── Geçerlilik ───────────────────────────────────────────────────────────────────

def _kredi_duzelt(db, analiz, hoca):
    servis.duzeltmeleri_kaydet(db, analiz.id, analiz.duzeltme_surumu, [servis.DuzeltmeGirdisi(
        tur=models.DuzeltmeTuruEnum.alan_duzeltme, ders_kaynagi=models.DersKaynagiEnum.ham, ders_sirasi=0,
        alan="yerel_kredi", yeni_deger=9)], hoca)
    db.commit()


class TestGecerlilik:
    def _tamam(self, db):
        h = hazir(db)
        return h, tamamla(db, h, calistirma(db, h))

    def test_gecerli(self, db_session):
        h, c = self._tamam(db_session)
        g = calistirma_gecerli_mi(db_session, c)
        assert g.gecerli and g.nedenler == []
        assert en_guncel_gecerli_calistirma(db_session, h["p"].id).id == c.id

    def test_tamamlanmamis_gecersiz(self, db_session):
        c = calistirma(db_session, hazir(db_session))
        assert calistirma_gecerli_mi(db_session, c).nedenler == ["durum_tamamlanmadi"]

    def test_cift_eklenince(self, db_session):
        h, c = self._tamam(db_session)
        db_session.add(PetitionCourse(petition_id=h["p"].id, kaynak_ders_kodu="A1", kaynak_ders_adi="x",
                                      hedef_ders_kodu="B1", hedef_ders_adi="y"))
        db_session.commit()
        assert "cift_kumesi_degisti" in calistirma_gecerli_mi(db_session, c).nedenler
        assert en_guncel_gecerli_calistirma(db_session, h["p"].id) is None

    def test_cift_kodu_degisince(self, db_session):
        h, c = self._tamam(db_session)
        pc = db_session.query(PetitionCourse).filter_by(petition_id=h["p"].id).first()
        pc.hedef_ders_kodu = "BM999"
        db_session.commit()
        assert "cift_kumesi_degisti" in calistirma_gecerli_mi(db_session, c).nedenler

    def test_d7_bicim_farki_gecerliligi_bozmaz(self, db_session):
        """Aynı kodun farklı yazımı ('ceng 101' -> 'CENG-101') D7 ile aynı sayılır."""
        h, c = self._tamam(db_session)
        pc = db_session.query(PetitionCourse).filter_by(petition_id=h["p"].id).first()
        pc.kaynak_ders_kodu = "CENG-101"
        db_session.commit()
        assert calistirma_gecerli_mi(db_session, c).gecerli

    def test_duzeltme_surumu_degisince(self, db_session):
        h, c = self._tamam(db_session)
        _kredi_duzelt(db_session, h["kaynak"], h["hoca"])
        nedenler = calistirma_gecerli_mi(db_session, c).nedenler
        assert "onay_surumu_degisti" in nedenler and "onay_gecersiz" in nedenler

    def test_yeni_analiz_olunca(self, db_session):
        h, c = self._tamam(db_session)
        surum = h["kaynak"].belge_surumu
        yeni = servis.analiz_olustur(db_session, surum.id, h["hoca"])
        servis.analizi_baslat(db_session, yeni)
        servis.analizi_basarili_bitir(db_session, yeni, cikti={"sozlesme_surumu": "1.1", "dersler": []},
                                      belge_turu="transkript", parser_surumu="p", sozlesme_surumu="1.1",
                                      ayrisma_durumu=models.AyrismaDurumuEnum.tamamlandi)
        db_session.commit()
        assert "analiz_guncel_degil" in calistirma_gecerli_mi(db_session, c).nedenler

    def test_belge_kumesi_degisince(self, db_session):
        h, c = self._tamam(db_session)
        db_session.add(models.Document(petition_id=h["p"].id, tur=DosyaTurEnum.transkript, dosya_adi="y.pdf",
                                       dosya_yolu="petitions/x/y.pdf"))
        db_session.commit()
        assert "belge_kumesi_degisti" in calistirma_gecerli_mi(db_session, c).nedenler

    def test_en_guncel_yeni_calistirma_eskisini_gecersiz_saymaz_ama_sonuncuyu_secer(self, db_session):
        h, c1 = self._tamam(db_session)
        c2 = tamamla(db_session, h, calistirma(db_session, h))
        assert en_guncel_gecerli_calistirma(db_session, h["p"].id).id == c2.id

    def test_takilmis_calistirma_yok_sayilir(self, db_session):
        h, c1 = self._tamam(db_session)
        calistirma(db_session, h)  # isleniyor'da kaldı
        assert en_guncel_gecerli_calistirma(db_session, h["p"].id).id == c1.id

    def test_takilmis_isleniyor_basarisiz_kapatilabilir(self, db_session):
        h = hazir(db_session)
        c = calistirma(db_session, h)
        ms.calistirmayi_basarisiz_yap(db_session, c, "beklenmeyen_hata")
        db_session.commit()
        assert c.durum == D.basarisiz


class TestUzunAlanlar:
    def test_300_karakterlik_ders_adlari_iki_tarafta_saklanir(self, db_session):
        p = dilekce(db_session)
        uzun = "Ü" * 300
        db_session.add(PetitionCourse(petition_id=p.id, kaynak_ders_kodu="K1", kaynak_ders_adi=uzun,
                                      hedef_ders_kodu="H1", hedef_ders_adi=uzun))
        db_session.commit()
        satir = db_session.query(PetitionCourse).filter_by(kaynak_ders_kodu="K1").one()
        assert len(satir.kaynak_ders_adi) == 300 and len(satir.hedef_ders_adi) == 300

    def test_duzeltmede_donem_60_karaktere_kadar(self, db_session):
        from app.core.parser_servis import GecersizDuzeltme, _deger_dogrula
        _deger_dogrula("donem", "D" * 60)
        with pytest.raises(GecersizDuzeltme):
            _deger_dogrula("donem", "D" * 61)
