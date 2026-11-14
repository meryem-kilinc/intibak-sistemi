export const mockUsers = {
  ogrenci: {
    id: 1,
    ad_soyad: "Aslı Yılmaz",
    email: "ogrenci@ksu.edu.tr",
    sifre: "123456",
    rol: "ogrenci",
    ogrenci_no: "2021111001",
    bolum: "Bilgisayar Mühendisliği",
    donem: "2024-2025 Güz"
  },
  hoca: {
    id: 2,
    ad_soyad: "Dr. Mehmet Kaya",
    email: "hoca@ksu.edu.tr",
    sifre: "123456",
    rol: "hoca",
  },
  ogrenci_isleri: {
    id: 3,
    ad_soyad: "Fatma Demir",
    email: "oidb@ksu.edu.tr",
    sifre: "123456",
    rol: "ogrenci_isleri",
  }
}

export const mockDilekçeler = [
  {
    id: 1,
    ogrenci_id: 1,
    ogrenci_ad: "Aslı Yılmaz",
    ogrenci_no: "2021111001",
    telefon: "0532 123 45 67",
    adres: "Avşar Mah. Kampüs Cad. No: 12 D: 3, Onikişubat / Kahramanmaraş",
    basvuru_tarihi: "2024-10-01",
    bolum: "Bilgisayar Mühendisliği",
    geldigi_universite: "Fırat Üniversitesi",
    onceki_kayit_yili: "2020",
    geldigi_bolum: "Bilgisayar Mühendisliği",
    gelis_turu: "OHAL özel öğrenci (6 Şubat)",
    aciklama: "Aşağıdaki derslerden muaf olmak istiyorum.",
    belgeler: {
      transkript: "firat_transkript_onayli.pdf",
      ders_icerikleri: "firat_ders_icerikleri_onayli.pdf"
    },
    durum: "Beklemede",
    atanan_hoca_id: 2,
    hoca_notu: "",
    olusturma_tarihi: "2024-10-01",
    guncelleme_tarihi: "2024-10-01",
    dersler: [
      {
        id: 1,
        kaynak_ders_kodu: "BMÜ205",
        kaynak_ders_adi: "Sinyaller ve Sistemler",
        kaynak_akts: 5,
        kaynak_not: "BA",
        hedef_ders_kodu: "BM301",
        hedef_ders_adi: "Elektrik Sinyalleri"
      },
      {
        id: 2,
        kaynak_ders_kodu: "İNG101",
        kaynak_ders_adi: "Mesleki İngilizce",
        kaynak_akts: 3,
        kaynak_not: "AA",
        hedef_ders_kodu: "YD101",
        hedef_ders_adi: "Yabancı Dil I"
      },
      {
        id: 3,
        kaynak_ders_kodu: "MAT101",
        kaynak_ders_adi: "Matematik I",
        kaynak_akts: 6,
        kaynak_not: "CB",
        hedef_ders_kodu: "MAT101",
        hedef_ders_adi: "Matematik I"
      }
    ]
  },
  {
    id: 2,
    ogrenci_id: 11,
    ogrenci_ad: "Burak Demirtaş",
    ogrenci_no: "2022111045",
    telefon: "0544 987 65 43",
    adres: "Yörükselim Mah. 12. Sok. No: 4, Dulkadiroğlu / Kahramanmaraş",
    basvuru_tarihi: "2024-09-24",
    bolum: "Bilgisayar Mühendisliği",
    geldigi_universite: "Gaziantep Üniversitesi",
    geldigi_bolum: "Bilgisayar Mühendisliği",
    gelis_turu: "Yatay geçiş (kurumlar arası)",
    aciklama: "Yatay geçiş öncesi aldığım derslerin intibakını talep ediyorum.",
    belgeler: {
      transkript: "gaun_transkript.pdf",
      ders_icerikleri: "gaun_ders_icerikleri.pdf"
    },
    durum: "İnceleniyor",
    atanan_hoca_id: 2,
    hoca_notu: "",
    olusturma_tarihi: "2024-09-24",
    guncelleme_tarihi: "2024-09-28",
    dersler: [
      { id: 1, kaynak_ders_kodu: "CENG101", kaynak_ders_adi: "Bilgisayar Mühendisliğine Giriş", kaynak_not: "BB", hedef_ders_kodu: "BM101", hedef_ders_adi: "Bilgisayar Mühendisliğine Giriş" },
      { id: 2, kaynak_ders_kodu: "CENG113", kaynak_ders_adi: "Programlama I", kaynak_not: "AA", hedef_ders_kodu: "BM103", hedef_ders_adi: "Programlamaya Giriş" }
    ]
  },
  {
    id: 3,
    ogrenci_id: 12,
    ogrenci_ad: "Zeynep Arslan",
    ogrenci_no: "2023111012",
    telefon: "0505 111 22 33",
    adres: "Hayrullah Mah. Çınar Cad. No: 8, Onikişubat / Kahramanmaraş",
    basvuru_tarihi: "2024-09-10",
    bolum: "Bilgisayar Mühendisliği",
    geldigi_universite: "Hatay Mustafa Kemal Üniversitesi",
    onceki_kayit_yili: "2021",
    geldigi_bolum: "Yazılım Mühendisliği",
    gelis_turu: "OHAL özel öğrenci (6 Şubat)",
    aciklama: "",
    belgeler: {
      transkript: "mku_transkript.pdf",
      ders_icerikleri: "mku_ders_icerikleri.pdf"
    },
    durum: "Onaylandı",
    atanan_hoca_id: 2,
    hoca_notu: "Tüm dersler uygun bulunmuştur.",
    degerlendirme: {
      durum: "kesin",
      sinif: 2,
      tarih: "2024-09-18",
      dersler: {
        1: { karar: "uygun", gerekce: "" },
        2: { karar: "uygun", gerekce: "" },
        3: { karar: "uygun", gerekce: "" },
        4: { karar: "uygun", gerekce: "" }
      }
    },
    olusturma_tarihi: "2024-09-10",
    guncelleme_tarihi: "2024-09-18",
    dersler: [
      { id: 1, kaynak_ders_kodu: "YZM101", kaynak_ders_adi: "Algoritmalar ve Programlama", kaynak_not: "BA", hedef_ders_kodu: "BM103", hedef_ders_adi: "Programlamaya Giriş" },
      { id: 2, kaynak_ders_kodu: "MAT111", kaynak_ders_adi: "Lineer Cebir", kaynak_not: "CB", hedef_ders_kodu: "MAT201", hedef_ders_adi: "Lineer Cebir" },
      { id: 3, kaynak_ders_kodu: "FIZ101", kaynak_ders_adi: "Fizik I", kaynak_not: "CC", hedef_ders_kodu: "FIZ101", hedef_ders_adi: "Fizik I" },
      { id: 4, kaynak_ders_kodu: "TDL101", kaynak_ders_adi: "Türk Dili I", kaynak_not: "AA", hedef_ders_kodu: "TD101", hedef_ders_adi: "Türk Dili I" }
    ]
  },
  {
    id: 4,
    ogrenci_id: 13,
    ogrenci_ad: "Emre Kılıç",
    ogrenci_no: "2022111078",
    telefon: "0533 444 55 66",
    adres: "Bahçelievler Mah. 45. Sok. No: 2, Onikişubat / Kahramanmaraş",
    basvuru_tarihi: "2024-08-30",
    bolum: "Bilgisayar Mühendisliği",
    geldigi_universite: "Adıyaman Üniversitesi",
    geldigi_bolum: "Bilgisayar Programcılığı (Önlisans)",
    gelis_turu: "Dikey geçiş",
    aciklama: "",
    belgeler: {
      transkript: "adyu_transkript.pdf",
      ders_icerikleri: null
    },
    durum: "Reddedildi",
    atanan_hoca_id: 2,
    hoca_notu: "Onaylı ders içerikleri eksik olduğu için değerlendirilemedi.",
    degerlendirme: {
      durum: "kesin",
      sinif: 1,
      tarih: "2024-09-05",
      dersler: {
        1: { karar: "uygun_degil", gerekce: "Onaylı ders içeriği sunulmadığı için içerik karşılaştırması yapılamadı." }
      }
    },
    olusturma_tarihi: "2024-08-30",
    guncelleme_tarihi: "2024-09-05",
    dersler: [
      { id: 1, kaynak_ders_kodu: "BP105", kaynak_ders_adi: "Veri Tabanı I", kaynak_not: "BB", hedef_ders_kodu: "BM305", hedef_ders_adi: "Veritabanı Yönetim Sistemleri" }
    ]
  },
  {
    // Henüz bir öğretim elemanına atanmamış başvuru (öğretim elemanı panelinde görünmez)
    id: 5,
    ogrenci_id: 14,
    ogrenci_ad: "Elif Şahin",
    ogrenci_no: "2024111003",
    telefon: "0542 333 22 11",
    adres: "Şazibey Mah. 3. Cad. No: 17, Onikişubat / Kahramanmaraş",
    basvuru_tarihi: "2024-10-03",
    bolum: "Bilgisayar Mühendisliği",
    geldigi_universite: "Osmaniye Korkut Ata Üniversitesi",
    geldigi_bolum: "Bilgisayar Mühendisliği",
    gelis_turu: "Yatay geçiş (kurumlar arası)",
    aciklama: "",
    belgeler: {
      transkript: "oku_transkript.pdf",
      ders_icerikleri: "oku_ders_icerikleri.pdf"
    },
    durum: "Beklemede",
    atanan_hoca_id: null,
    hoca_notu: "",
    olusturma_tarihi: "2024-10-03",
    guncelleme_tarihi: "2024-10-03",
    dersler: [
      { id: 1, kaynak_ders_kodu: "BIL102", kaynak_ders_adi: "Nesneye Yönelik Programlama", kaynak_not: "AA", hedef_ders_kodu: "BM204", hedef_ders_adi: "Nesne Yönelimli Programlama" }
    ]
  }
]