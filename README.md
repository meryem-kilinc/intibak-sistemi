# İntibak Sistemi – Dilekçe Prototipi

Bu proje, üniversitelerde öğrencilerin ders intibak süreçlerini dijitalleştirmek, dilekçe oluşturma ve onay mekanizmasını hızlandırmak amacıyla hazırlanan üç kişilik bir üniversite prototip projesidir.

> ✅ **İlk prototip tamamlandı ve sunuldu.** Prototip; gerçek PostgreSQL veritabanı ve FastAPI backend'i ile çalışan React arayüzü üzerinden, uçtan uca bir senaryo ile gösterilmiştir (bkz. [Prototip Senaryosu](#-prototip-senaryosu)).

> 🔄 **Mevcut aşama: Agent geliştirme (ikinci prototip).** Parser Agent tamamlandı. Agent'lar için veritabanı ve API genişletmesi sürüyor; Matching Agent ve Policy Agent geliştirilecek (bkz. aşağıdaki **Agent Mimarisi** bölümü). Sürüm numarası, bütün agent'lar tamamlanıp `main` dalına alınana kadar **0.1.0** olarak kalır.

---

## 📌 Projenin Amacı ve Temel Özellikleri

Öğrencilerin daha önce aldıkları veya eşdeğer saydırmak istedikleri dersler için intibak dilekçesi oluşturabildiği, öğretim elemanlarının veya intibak komisyonunun bu dilekçeleri ders bazında inceleyip gerekçeli karar verebildiği ve öğrenci işleri biriminin sonuçlanan dilekçeleri arşivleyebildiği modüler bir web prototipidir.

### 🔑 Kullanıcı Rolleri ve Yetkiler
Sistemde üç temel aktör için rol bazlı yetkilendirme modeli benimsenmiştir:
- **`ogrenci` (Öğrenci):** Sisteme giriş yapabilme, intibak dilekçesi oluşturabilme, transkript ve ders içerikleri belgelerini yükleyebilme, dilekçe durumunu takip edebilme ve kendisinden ek bilgi istendiğinde belgesini güncelleyebilme.
- **`hoca` (Öğretim Elemanı / İntibak Komisyonu):** Dilekçeleri inceleyebilme; her ders için `uygun` / `uygun_degil` / `ek_belge` kararı ve gerekçe girebilme; değerlendirmeyi taslak olarak kaydedebilme, öğrenciden ek bilgi isteyebilme ve kesinleştirebilme. Dilekçenin nihai durumu (Onaylandı / Kısmen Onaylandı / Reddedildi) ders kararlarından otomatik hesaplanır.
- **`ogrenci_isleri` (Öğrenci İşleri):** Bütün dilekçeleri görüntüleyebilme ve değerlendirmesi kesinleşmiş dilekçeleri arşivleyebilme. Akademik karar veremez.

---

## 👥 Ekip Katkıları ve Görev Dağılımı

| Üye | Rol | Branch |
|-----|-----|--------|
| Miray | Backend, Veritabanı & Entegrasyon · Agent'lar için veritabanı genişletmesi · Policy Agent | `backend` |
| Meryem | API, Authentication, Dilekçe / Değerlendirme / Belge / Arşiv API'leri & Testler · Agent'lar için API genişletmesi · Parser Agent | `auth-test` |
| Aslı | Frontend (React/Vite) & API Bağlantısı · Matching Agent | `frontend` |

### Miray – Backend, Veritabanı ve Entegrasyon
- PostgreSQL veritabanının kurulması ve yapılandırılması
- SQLAlchemy 2.0 bağlantı motorunun ve `get_db` oturum bağımlılığının oluşturulması
- `User`, `Petition`, `PetitionCourse` ve `Document` SQLAlchemy modellerinin kodlanması
- Enum değer listeleri (`RolEnum`, `GelisTuruEnum`, `DurumEnum`, `KararEnum`, `DosyaTurEnum`) ve cascade ilişkilerinin tanımlanması
- Frontend uyumluluğu için yeni alanların eklenmesi (öğrenci bölüm/dönem, dilekçe telefon/adres/başvuru tarihi, intibak sınıfı, arşiv bilgisi, ders bazlı karar ve gerekçe)
- Değerlendirme ve arşiv akışı için `degerlendiren_id`, `degerlendirme_durumu`, `degerlendirme_tarihi`, `arsivleyen_id`, `beyan_onayi` alanlarının eklenmesi; `arsivlendi` alanının Boolean'a çevrilmesi
- Test kullanıcıları ve örnek intibak dilekçesi içeren `seed.py` verilerinin hazırlanması
- FastAPI backend uygulama iskeletinin ve CORS konfigürasyonunun oluşturulması, `GET /health`
- **Frontend ve backend kodlarının `backend` dalında birleştirilmesi** ve prototipin gerçek veritabanı ile çalıştırılması
- **Agent aşaması:** Agent'lar için gerekli veritabanı genişletmesi (analiz ve onay kayıtları, yerel kredi sütunu vb.) *(devam ediyor)*
- **Policy Agent:** Matching sonuçlarına akademik intibak kurallarını uygular; kural ihlallerini, eksik ve belirsiz durumları raporlar; gerekçe, uyarı ve öneri üretir. **Nihai akademik kararı vermez**; karar öğretim elemanına aittir. *(planlandı)*

### Meryem – API, Authentication, İş Kuralları ve Testler
- API sözleşmesinin ve endpoint mimarisinin hazırlanması
- `passlib` ve `bcrypt==3.2.2` ile şifre doğrulama, `python-jose` ile JWT üretimi ve doğrulaması
- `HTTPBearer` ile kimlik doğrulama (`get_current_user`) ve rol bazlı yetkilendirme bağımlılıkları (`require_ogrenci`, `require_hoca`, `require_ogrenci_isleri`, `require_staff`)
- `POST /auth/login` (kullanıcı bilgileriyle birlikte token) ve `GET /auth/me`
- Dilekçe oluşturma, listeleme ve detay endpoint'leri; öğrenciye taslak kararların gösterilmemesi
- **Değerlendirme API'si** (`PUT /petitions/{id}/degerlendirme`): taslak, ek bilgi iste ve kesinleştirme; nihai durumun ders kararlarından hesaplanması
- **Belge API'si**: güvenli belge yükleme, listeleme, indirme ve aynı türdeki belgeyi değiştirme; kesinleştirme öncesi zorunlu belge kontrolü
- **Arşiv API'si** (`POST /petitions/{id}/arsiv`) ve arşivlenmiş dilekçede değişiklik engelleri
- Backend kodu ↔ frontend etiketi dönüşümlerinin tek merkezde toplanması (`app/core/etiketler.py`)
- İzole SQLite üzerinde çalışan **288 otomatik backend testi** (`tests/`)
- **Parser Agent** (`app/agents/parser/`): transkript ve ders bilgi paketi PDF'lerinden kural tabanlı veri çıkarımı ve **646 Parser / PDF okuyucu testi** *(tamamlandı)*
- **Agent aşaması:** Agent'lar için gerekli API genişletmesi; Miray ile birlikte veritabanı ve API genişletmesi *(devam ediyor)*

### Aslı – Frontend ve API Bağlantısı
- React + Vite + Tailwind CSS ile kullanıcı arayüzü
- Giriş ekranı, öğrenci paneli, dilekçe formu ve belge yükleme bölümleri
- Değerlendirici (hoca) paneli: ders bazlı karar, gerekçe, intibak sınıfı ve kesinleştirme ekranı
- Öğrenci işleri paneli: dilekçe takibi ve arşivleme
- Dilekçe PDF / yazdırma çıktısı ve komisyon formu yazdırma
- Frontend'in gerçek API'ye bağlanması: `src/services/api.js` (Axios, otomatik Bearer token, 401'de oturum kapatma), `auth.js`, `petition.js`
- Rol bazlı sayfa koruması (`ProtectedRoute`)
- **Matching Agent:** Kaynak ve hedef (KSÜ) derslerin ad, açıklama, haftalık konu ve öğrenme çıktısı benzerliği; yerel kredi kuralları; kabul / ret / belirsiz eşleşme sonuçları ve gerekçeleri *(planlandı)*
- Bütün agent'lar tamamlandıktan sonra gerekli frontend düzenlemeleri

---

## 🚀 Kullanılan Teknolojiler ve Kütüphaneler

- **Backend Framework:** Python 3.10+, FastAPI (0.111.0), Uvicorn
- **Veritabanı & ORM:** PostgreSQL, SQLAlchemy (2.0.30), Psycopg2
- **Veri Doğrulama:** Pydantic (2.7.1), Pydantic-Settings
- **Kimlik Doğrulama & Güvenlik:** JWT (`python-jose`), şifreleme (`passlib`, `bcrypt==3.2.2`)
- **PDF İşleme:** pdfplumber (0.11.4) – Parser Agent için metin ve tablo çıkarımı (OCR yoktur)
- **Frontend:** React 19, Vite, Tailwind CSS, React Router, Axios
- **Test:** pytest, httpx (FastAPI TestClient), izole in-memory SQLite
- **Versiyon Kontrolü & Süreç:** Git & GitHub

---

## 🗄️ Veritabanı Tabloları ve İlişkileri

Veritabanı yapısı `app/models.py` içinde tanımlanmış SQLAlchemy modellerinden oluşmaktadır:

```text
  ┌───────────────┐          1 : N          ┌───────────────────┐
  │     users     │ ───────────────────────< │     petitions     │
  └───────────────┘ (ondelete CASCADE)      └───────────────────┘
         │                                     │            │
         │ rol: Enum                    1 : N  │            │ 1 : N
         │ (ogrenci, hoca, ogrenci_isleri)     ▼            ▼
                                ┌───────────────────┐  ┌─────────────┐
                                │ petition_courses  │  │  documents  │
                                └───────────────────┘  └─────────────┘
```

1. **`users` Tablosu:**
   - `id` (PK), `ad_soyad`, `email` (Unique), `sifre_hash` (bcrypt)
   - `rol`: `ogrenci`, `hoca`, `ogrenci_isleri`
   - `ogrenci_no`, `bolum`, `donem`: Öğrenci bilgileri (yalnızca öğrenciler için)

2. **`petitions` Tablosu:**
   - `id` (PK), `ogrenci_id` (FK → `users.id`)
   - `geldigi_universite`, `geldigi_bolum`: Önceki üniversite/bölüm bilgisi
   - `gelis_turu`: `yatay_gecis`, `dikey_gecis`, `erasmus`, `uluslararasi`
   - `aciklama`: Öğrencinin açıklaması
   - `telefon`, `adres`, `basvuru_tarihi`, `beyan_onayi`: Modelde tanımlıdır ancak **API tarafından şu an doldurulmaz** (bkz. [Bilinen Kısıtlar](#️-bilinen-kısıtlar-ve-teknik-notlar))
   - `durum`: Dilekçe durumu (aşağıdaki tabloya bakınız)
   - `hoca_notu`: Öğretim elemanının öğrenciye gösterilen genel açıklaması (gizli/iç not değildir)
   - `intibak_sinifi`: İntibak edilen sınıf (`1`–`4`)
   - `degerlendirme_durumu` (`taslak` / `kesin`), `degerlendirme_tarihi`, `degerlendiren_id` (FK → `users.id`): Değerlendirme bilgisi
   - `arsivlendi` (Boolean), `arsivlenme_tarihi`, `arsivleyen_id` (FK → `users.id`): Arşiv bilgisi
   - `olusturma_tarihi`, `guncelleme_tarihi`: Zaman damgaları

3. **`petition_courses` Tablosu:**
   - `id` (PK), `petition_id` (FK → `petitions.id`)
   - `kaynak_ders_kodu`, `kaynak_ders_adi`, `kaynak_akts`, `kaynak_not`: Eski üniversitedeki ders bilgileri
   - `hedef_ders_kodu`, `hedef_ders_adi`: KSÜ'de intibakı istenen ders bilgileri
   - `karar` (`Uygun`, `Uygun Değil`, `Ek Belge`, `Bekliyor`), `gerekce`: Ders bazlı hoca kararı ve teknik değerlendirme açıklaması

4. **`documents` Tablosu:**
   - `id` (PK), `petition_id` (FK → `petitions.id`)
   - `tur`: `transkript`, `ders_icerigi` (frontend'de `ders_icerikleri` anahtarıyla kullanılır)
   - `dosya_adi`, `dosya_yolu`, `yuklenme_tarihi`

### Dilekçe Durum Değerleri (`DurumEnum`)

| Veritabanı değeri | API / frontend etiketi | Ne zaman? |
|-------|----------|----------|
| `beklemede` | `Beklemede` | Yeni oluşturulan dilekçe |
| `inceleniyor` | `İnceleniyor` | Hoca taslak kaydettiğinde veya `PATCH /status` ile incelemeye aldığında |
| `iade_edildi` | **`Ek Bilgi İstendi`** | Hoca "Öğrenciden Ek Bilgi İste" işlemini yaptığında |
| `onaylandi` | `Onaylandı` | Kesinleştirmede bütün dersler `uygun` ise |
| `kismen_onaylandi` | `Kısmen Onaylandı` | Kesinleştirmede derslerin bir kısmı `uygun` ise |
| `reddedildi` | `Reddedildi` | Kesinleştirmede hiçbir ders `uygun` değilse |
| `komisyon_tamamlandi` | `Komisyon Değerlendirmesi Tamamlandı` | Enum'da tanımlı, şu an API tarafından kullanılmıyor |
| `arsivlendi` | `Arşivlendi` | Enum'da tanımlı, **kullanılmıyor**: arşiv bilgisi `durum` yerine `arsivlendi` alanında tutulur, nihai karar korunur |

> ⚠️ **Önemli – "Ek Bilgi İste" nasıl saklanıyor?** Ayrı bir `eksik_bilgi` durumu **yoktur** (kaldırılmıştır). Hoca öğrenciden ek bilgi/belge istediğinde dilekçe veritabanında **`iade_edildi`** olarak saklanır; API ve frontend bu durumu **`Ek Bilgi İstendi`** etiketiyle gösterir. Veritabanında doğrudan sorgu yaparken `iade_edildi` aranmalıdır. Dönüşüm tek bir yerde yapılır: `app/core/etiketler.py`.

Backend kodları ile frontend etiketleri arasındaki dönüşümler `app/core/etiketler.py` dosyasında yapılır. API, durumları frontend etiketleriyle döndürür; girişte frontend etiketi (`Ek Bilgi İstendi`) ve enum değeri (`İade Edildi`) kabul edilir. Ders kararları da frontend kodlarıyla döner: `uygun`, `uygun_degil`, `ek_belge` veya `null` (karar bekliyor).

---

## 📡 Mevcut API Endpoint Listesi

| Metot | Endpoint | Yetki / Rol | Açıklama |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Açık | Sunucunun ayakta olduğunu doğrular (`status: ok`) |
| `POST` | `/auth/login` | Açık (JSON) | E-posta ve şifre ile giriş yapar; JWT (`access_token` ve aynı değerle `token`) ve kullanıcı bilgilerini (`id`, `ad_soyad`, `email`, `rol`, `ogrenci_no`, `bolum`, `donem`) döndürür |
| `GET` | `/auth/me` | Bearer Token | Giriş yapan kullanıcının profil bilgilerini şifresiz döndürür |
| `POST` | `/petitions/` | `ogrenci` | Yeni intibak dilekçesi ve ders eşleştirmelerini aynı transaction'da kaydeder |
| `GET` | `/petitions/mine` | `ogrenci` | Öğrencinin yalnızca kendi dilekçelerini listeler (kanonik endpoint) |
| `GET` | `/petitions/` | `hoca`, `ogrenci_isleri` | Tüm dilekçeleri listeler (isteğe bağlı `durum` filtresiyle) |
| `GET` | `/petitions/{id}` | Korumalı | Dilekçe detayı (öğrenci: yalnızca kendi, personel: tümü) |
| `PATCH` | `/petitions/{id}/status` | `hoca` | Dilekçeyi yalnızca `İnceleniyor` durumuna alır. Nihai kararlar ve `Ek Bilgi İstendi` bu endpoint ile verilemez (422); arşivlenmiş veya kesinleşmiş dilekçe için 409 döner. |
| `PUT` | `/petitions/{id}/degerlendirme` | `hoca` | Ders kararlarını kaydeder. `islem`: `taslak`, `ek_bilgi` (durum `Ek Bilgi İstendi` / `iade_edildi`) veya `kesinlestir` (nihai durum ders kararlarından hesaplanır, intibak sınıfı 1-4 zorunlu, transkript ve ders içerikleri belgeleri yüklenmiş olmalı; eksikse 422). `uygun_degil` ve `ek_belge` kararlarında gerekçe `ek_bilgi` ve `kesinlestir` işlemlerinde zorunludur, `taslak`ta değildir. Değerlendiren JWT'den alınır. |
| `POST` | `/petitions/{id}/arsiv` | `ogrenci_isleri` | Değerlendirmesi kesinleşmiş dilekçeyi arşivler (`arsivlendi`, `arsivlenme_tarihi`, `arsivleyen_id` JWT'den). Nihai karar durumu ve belgeler değişmez. Kesinleşmemiş veya zaten arşivlenmiş dilekçede 409. |
| `POST` | `/petitions/{id}/documents` | `ogrenci` (yalnızca kendi dilekçesi) | `multipart/form-data` ile belge yükler (`tur`: `transkript` veya `ders_icerikleri`, `dosya`: yalnızca PDF, en fazla `MAX_DOSYA_MB`; başka türde 415). İlk yüklemede belge ve 1. sürüm oluşturulur (201). Aynı türde belge varsa **yeni bir sürüm** eklenir (200); önceki sürümler ve dosyaları silinmez, listeleme ve indirme en son sürümü gösterir. Aynı belgeye eşzamanlı yüklemede sürüm numarası çakışırsa bir kez yeniden denenir, yine çakışırsa 409 döner. Yalnızca `Beklemede` ve `Ek Bilgi İstendi` durumundaki, arşivlenmemiş dilekçelere yüklenebilir; diğer durumlarda 409. |
| `GET` | `/petitions/{id}/documents` | Dilekçe sahibi öğrenci, `hoca`, `ogrenci_isleri` | Dilekçenin belgelerini listeler. Sunucudaki dosya yolu gösterilmez; her belge için `indirme_url` döner. |
| `GET` | `/petitions/{id}/documents/{document_id}/download` | Listeleme ile aynı | Belgeyi indirir. Belge bu dilekçeye ait değilse veya dosya sunucuda yoksa 404. |

Öğrenci kendi dilekçesini görüntülerken öğretim elemanının taslak kararlarını görmez: kesinleşmiş değerlendirmede bütün kararlar ve intibak sınıfı, ek bilgi istendiğinde yalnızca `ek_belge` kararı verilen dersler ve gerekçeleri gösterilir. `hoca_notu` ise öğrenciye gösterilen genel açıklamadır ve her zaman görünür.

**Belge saklama:** Dosyalar `UPLOAD_DIR/petitions/<dilekçe_id>/<uuid>.<uzantı>` yoluna kaydedilir (`UPLOAD_DIR` varsayılanı proje kökündeki `uploads/`, git'e eklenmez). Veritabanındaki `dosya_yolu` bu klasöre göre göreli yoldur; kullanıcının dosya adı yalnızca indirme adı olarak `dosya_adi` alanında tutulur. Uzantı, MIME türü ve dosyanın ilk baytları (`%PDF-` imzası) birlikte doğrulanır. Her yükleme `document_versions` tablosuna sürüm numarası, SHA-256 özeti ve dosya boyutuyla kaydedilir. Bu değişiklikten önce yüklenmiş JPG/PNG dosyaları doğru türle indirilmeye devam eder.

- **Swagger UI Dokümantasyonu:** `http://localhost:8000/docs`
- **ReDoc Dokümantasyonu:** `http://localhost:8000/redoc`

---

## 🎬 Prototip Senaryosu

İlk prototip, gerçek PostgreSQL veritabanı ve API üzerinden şu uçtan uca senaryo ile anlatılıp gösterilmiştir:

1. **Öğrenci** (`ogrenci@ksu.edu.tr`) giriş yapar ve intibak dilekçesini ders eşleştirmeleriyle birlikte oluşturur; transkript ve ders içerikleri belgelerini yükler. Dilekçe `Beklemede` durumundadır.
2. **Komisyon / öğretim elemanı** (`hoca@ksu.edu.tr`) dilekçeyi ve belgeleri açar, her ders için karar ve gerekçe girer, intibak sınıfını seçip değerlendirmeyi **kesinleştirir**. Dilekçenin durumu ders kararlarından otomatik hesaplanır (`Onaylandı` / `Kısmen Onaylandı` / `Reddedildi`) ve değerlendirme kilitlenir.
3. **Öğrenci işleri** (`oidb@ksu.edu.tr`) kesinleşmiş dilekçeyi **arşivler**; nihai karar ve belgeler korunur, dilekçe artık değiştirilemez.

Sistem bu akışa ek olarak şunları da destekler: değerlendirmeyi taslak olarak kaydetme (`İnceleniyor`), öğrenciden ek bilgi isteme (`Ek Bilgi İstendi`, veritabanında `iade_edildi`) ve bu durumda öğrencinin belgesini güncellemesi, öğrencinin kesinleşen kararları ve gerekçeleri görmesi.

---

## 🤖 Agent Mimarisi (İkinci Prototip)

İkinci prototipte intibak değerlendirmesi, öğretim elemanına yardımcı olan üç agent ile desteklenecektir. Agent'lar **karar vermez**; nihai akademik karar her zaman öğretim elemanına aittir.

```text
PDF belgeler ──► Parser Agent ──► Öğretim elemanı onayı ──► Matching Agent ──► Policy Agent ──► Öğretim elemanı kararı
(transkript,     (alan çıkarımı)   (düzeltme ve onay)      (ders eşleştirme)  (akademik kurallar)
 ders paketi)
```

| Agent | Görevi | Sorumlu | Durum |
|---|---|---|---|
| Parser Agent | PDF'ten ders, kredi, not, dönem, AGNO ve ders içeriği çıkarır | Meryem | ✅ Tamamlandı (API'ye bağlı değil) |
| Matching Agent | Kaynak dersleri KSÜ hedef dersleriyle karşılaştırır, eşleşme önerisi ve gerekçe üretir | Aslı | ⏳ Planlandı |
| Policy Agent | Akademik intibak kurallarını uygular, ihlal ve eksikleri raporlar | Miray | ⏳ Planlandı |

### Parser Agent

- **Girdi:** Transkript veya ders bilgi paketi (PDF). Kural tabanlıdır; OCR ve LLM kullanmaz.
- **Transkriptten:** ders kodu, ders adı, yerel kredi, AKTS, not, dönem, AGNO.
- **Ders paketinden:** ders kodu, ders adı, yerel kredi, ders açıklaması, haftalık konular, öğrenme çıktıları.
- **Çıktı sözleşmesi v1.1** (`app/agents/parser/sozlesme.py`): `ayrisma_durumu` (`tamamlandi` / `kismi` / `basarisiz`), uyarı kodları, kanıt (sayfa + satır) ve `guven_skoru`.
- **Sürümler:** `transkript-0.2.9`, `ders-paketi-0.2.0`.
- **Ders paketi biçimleri:** ders başına ayrı bilgi paketi ve birden çok dersi art arda listeleyen katalog biçimi (ör. `MTH101 Ders Adı (T-U-K)`). Sayfalarda tekrarlanan üst/alt bilgi ve e-imza satırları ders açıklamasına karıştırılmaz; alt satıra taşan ders adları birleştirilir.
- **Yanlış belge türü:** Transkript olarak verilen belgede hiç not ve AGNO bulunamazsa (ör. ders kataloğu) sonuç `basarisiz`, hata kodu `belge_turu_uyumsuz` olur.
- **Temel kurallar:**
  - Bulunamayan alan tahmin edilmez; `null` bırakılır ve uyarı eklenir.
  - Hesaplamalarda yerel kredi kullanılır; AKTS hesaplamada kullanılmaz.
  - Ondalıklı kredi kabul edilmez.
  - Ders olabileceği hâlde işlenemeyen satırlar `ders_satiri_atlandi` uyarısıyla raporlanır.
- **Kişisel veri koruması:** Öğrenci adı, öğrenci numarası, TC kimlik numarası, e-posta, telefon ve doğum tarihi çıktıya ve uyarı mesajlarına girmez. Ayıklanan alan `kisisel_veri_ayiklandi` uyarısıyla bildirilir.
- **Sınırlar:**
  - Parser henüz API'ye ve veritabanına bağlı değildir.
  - Taranmış (görüntü tabanlı) sayfalar okunamaz; `goruntu_tabanli_sayfa` uyarısı verilir.

### Parser–Matching entegrasyon sözleşmesi

Parser çıktısının Matching Agent'a hangi koşullarla aktarılacağı [docs/parser-matching-entegrasyon-sozlesmesi.md](docs/parser-matching-entegrasyon-sozlesmesi.md) belgesinde tanımlanmıştır:
- Ham Parser çıktısı değiştirilmez.
- Öğretim elemanı düzeltmeleri ayrı tutulur ve sürüm numarasıyla izlenir.
- Matching yalnızca onaylanmış veriyi kullanır.
- AKTS ve yerel kredi ayrımı.
- Uyarı kodlarının ele alınması.
- Agent'lar arasındaki sorumluluk sınırları.

---

## 🛠️ Yerel Kurulum ve Çalıştırma Adımları

Miray veritabanını yerel PostgreSQL kurulumu üzerinden çalıştırmaktadır. Docker kullanımı zorunlu değildir (tercihe bağlıdır).

### 1. Depoyu Klonlama
İlk prototipin (v0.1.0) birleştirilmiş kodu `main` dalındadır:
```bash
git clone https://github.com/meryem-kilinc/intibak-sistemi.git
cd intibak-sistemi
```

### 2. Sanal Ortam Oluşturma ve Bağımlılıkları Yükleme
```powershell
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt
```

### 3. Ortam Değişkenleri (`.env`) Yapılandırması
`.env.example` dosyasını kopyalayarak yerel `.env` dosyanızı oluşturun:
```powershell
# Windows PowerShell:
Copy-Item .env.example .env

# Bash:
cp .env.example .env
```
#### PostgreSQL bağlantısı

`.env` içerisindeki değerleri kendi yerel PostgreSQL kurulumunuza göre düzenleyin. Örnek yapılandırma:

```env
DATABASE_URL=postgresql://kullanici:sifre@localhost:5432/intibak

JWT_SECRET_KEY=your-secret-key
JWT_ALGORITHM=HS256
```

- `DATABASE_URL` biçimi: `postgresql://<kullanıcı>:<şifre>@<sunucu>:<port>/<veritabanı>`. `intibak` veritabanı PostgreSQL'de önceden oluşturulmuş olmalıdır.
- `ACCESS_TOKEN_EXPIRE_MINUTES` isteğe bağlıdır; verilmezse token süresi 60 dakikadır.
- `UPLOAD_DIR` ve `MAX_DOSYA_MB` isteğe bağlıdır; verilmezse belgeler proje kökündeki `uploads/` klasörüne kaydedilir ve dosya boyutu en fazla 10 MB olabilir. Göreli `UPLOAD_DIR` (ör. `./uploads`) uygulamanın başlatıldığı klasöre değil proje köküne göre çözülür; mutlak yol aynen kullanılır.
- Yukarıdakiler yalnızca örnek değerlerdir. `.env` dosyası `.gitignore` ile hariç tutulur; gerçek şifreler ve gizli anahtarlar GitHub'a gönderilmemelidir.

### 4. Veritabanı Şemasının Kurulması (Alembic) ve Seed Verilerinin Yüklenmesi
Şema Alembic migration'larıyla kurulur; uygulama ve `seed.py` tablo oluşturmaz. Yerel PostgreSQL servisiniz çalışırken ve `.env` içindeki `DATABASE_URL` doğru (boş) veritabanını gösterirken:
```bash
alembic upgrade head
python seed.py
```
`alembic upgrade head` tabloları kurar. `seed.py` tablolar yoksa *"Tablolar bulunamadı. Önce `alembic upgrade head` çalıştırın."* hatası verir; ardından şu test kullanıcılarını ekler (tüm şifreler: `123456`):
- **Öğrenci:** `ogrenci@ksu.edu.tr`
- **Hoca:** `hoca@ksu.edu.tr`
- **Öğrenci İşleri:** `oidb@ksu.edu.tr`

`seed.py`, veritabanında kullanıcı varsa seed'i atlar.

> ⚠️ **Mevcut bir veritabanını devralma (veritabanı sıfırlanmaz):** `create_all` ile kurulmuş, verisi olan bir veritabanında `alembic upgrade head` **doğrudan çalıştırılmaz**. Önce şemanın `0001` baseline'ı ile uyumu kanıtlanmalı, sonra `alembic stamp 0001` ile işaretlenmelidir:
> 1. Yedek alın (`pg_dump -Fc <veritabani> > yedek.dump`) ve yedeğin geri yüklenebildiğini ayrı bir veritabanında deneyin.
> 2. Yedekten bir **kopya** veritabanı kurun; sonraki denemeleri yalnızca kopyada yapın.
> 3. Boş bir veritabanında `alembic upgrade 0001` çalıştırın ve ikisinin `pg_dump --schema-only --no-owner` çıktılarını karşılaştırın. `alembic-baseline` etiketindeki kodla kopyaya `alembic stamp 0001` vurup `alembic check` çalıştırın: çıktı *"No new upgrade operations detected."* olmalı.
> 4. Fark varsa damga vurmayın; farkları kopyada tekrar çalıştırılabilir (idempotent) SQL ile giderip kontrolü yeniden yapın.
> 5. Her tablo için satır sayısı ve sıralı satırların `md5` özetini işlemden önce ve sonra karşılaştırın; aynı olmalıdır.
>
> Yalnızca bu kontroller temiz bittiyse gerçek veritabanına, taze bir yedekten sonra `alembic stamp 0001` ve ardından `alembic upgrade head` uygulanır. Verisi gerekmeyen bir **geliştirme** veritabanı için alternatif: boş yeni bir veritabanı kurup `alembic upgrade head` çalıştırmak.

#### Alembic kullanımı
`alembic/env.py` bağlantı adresini **yalnızca** `DATABASE_URL` ortam değişkeninden alır (kabuktan verilen değer `.env`'dekini ezer) ve her çalıştırmada hedef sunucu ile veritabanı adını ekrana yazar; çalıştırmadan önce bunu kontrol edin.
```bash
alembic current                                   # veritabanının hangi revizyonda olduğu
alembic upgrade head                              # son sürüme getir
alembic downgrade -1                              # bir revizyon geri al
alembic revision --autogenerate --rev-id 00NN -m "aciklama"     # modelden yeni migration üret, sonra elle gözden geçir
alembic check                                     # model ile veritabanı arasında fark var mı
```
Migration'lar elle gözden geçirilir; PostgreSQL'e özgü adımlar (tetikleyici, düzenli ifade kısıtı) yalnızca `op.get_bind().dialect.name == "postgresql"` iken çalışır. Gerçek veritabanında her işlemden önce yedek alın.

### 5. Backend Sunucusunu Başlatma
```bash
uvicorn app.main:app --reload
```
Sunucu `http://127.0.0.1:8000`, Swagger arayüzü `http://localhost:8000/docs` adresinde açılır.

### 6. Frontend'i Başlatma
Backend çalışır durumdayken, ayrı bir terminalde:
```bash
npm install
npm run dev
```
Frontend `http://localhost:5173` adresinde açılır ve `.env.development` dosyasındaki `VITE_API_BASE_URL` adresine (varsayılan `http://127.0.0.1:8000`) bağlanır. Backend farklı bir adreste çalışıyorsa bu değeri değiştirin. Backend'in CORS ayarı yalnızca `http://localhost:5173` ve `http://localhost:3000` adreslerine izin verir.

---

## 🔌 Frontend–Backend Entegrasyonu

- Frontend gerçek FastAPI backend'ine bağlıdır; mock veri kullanılmaz (`src/data/mockData.js` ve `src/services/dilekce.js` kaldırılmıştır).
- **`src/services/api.js`:** Axios istemcisi. Giriş sonrası `localStorage`'daki `access_token`'ı her isteğe `Authorization: Bearer` başlığı olarak ekler; giriş dışındaki bir istekte 401 alınırsa oturumu kapatıp `/giris` sayfasına yönlendirir.
- **`src/services/auth.js`:** `POST /auth/login`, `GET /auth/me`; kullanıcı bilgisi `localStorage`'da tutulur.
- **`src/services/petition.js`:** Dilekçe, değerlendirme, belge ve arşiv endpoint'lerini çağırır. API yanıtını sayfaların kullandığı biçime çeviren `uyarla()` fonksiyonu buradadır (ör. `degerlendirme { durum, sinif, tarih, dersler }`, `belgeler { transkript, ders_icerikleri }`).
- **`src/components/ProtectedRoute.jsx`:** Oturumu olmayan veya rolü uygun olmayan kullanıcıyı `/giris` sayfasına yönlendirir.

---

## 🧪 Testleri Çalıştırma

Otomatik testler proje kök dizinindeki `tests/` klasöründe bulunur. Test bağımlılıkları (`pytest`, `httpx`) üretim bağımlılıklarından ayrı olarak `requirements-dev.txt` dosyasında tutulur.

### Kurulum
```bash
pip install -r requirements.txt
pip install -r requirements-dev.txt
```

### Testleri çalıştırma
Proje kök dizininde:
```bash
python -m pytest tests -v
```

### Yalnızca Parser testleri
```bash
python -m pytest tests/test_parser*.py tests/test_pdf_okuyucu.py
```
Parser testleri gerçek belge kullanmaz; test PDF'leri `tests/pdf_uretici.py` ile sentetik verilerle üretilir.

### Test veritabanı
- Testler her test için sıfırdan oluşturulan **izole bir in-memory SQLite veritabanı** kullanır ve test bitince bu veritabanı silinir.
- `tests/conftest.py`, uygulama yüklenmeden önce `DATABASE_URL` değerini SQLite'a yönlendirir. Bu nedenle yerel `.env` dosyasında gerçek PostgreSQL adresi tanımlı olsa bile testler PostgreSQL'e bağlanmaz ve oradaki kayıtları **değiştirmez**.
- PostgreSQL servisinin çalışıyor olması gerekmez.

#### PostgreSQL testleri (isteğe bağlı, tetikleyiciler için)
`tests/test_postgres_tetikleyiciler.py`, PostgreSQL'e özgü davranışları (değişmezlik tetikleyicileri, regex kısıtı, JSONB, bileşik FK, gerçek işlem geri alma, migration zinciri) sınar. Test **kendi geçici veritabanını** oluşturup siler; mevcut veritabanlarına dokunmaz. Sunucuya bağlanılabilen herhangi bir veritabanı adresi verilir:
```bash
TEST_POSTGRES_URL=postgresql://kullanici@localhost:5432/postgres python -m pytest tests/test_postgres_tetikleyiciler.py -rs
ZORUNLU_POSTGRES=1 TEST_POSTGRES_URL=... python -m pytest tests/test_postgres_tetikleyiciler.py   # atlanırsa BAŞARISIZ olur
```
`TEST_POSTGRES_URL` yoksa bu testler atlanır; sonuç raporunda "skipped" sayısı ayrıca belirtilmelidir.

---

## 📋 Test Durumu

> ⚠️ **Test Durumu Bilgilendirmesi:**
> - **Backend otomatik testleri (`tests/`, pytest):** Son tam çalıştırmada **934/934 test başarılı** (0 başarısız, 0 atlanan). Komut: `python -m pytest tests` (proje kök dizininde).
>   - Testler yalnızca **izole in-memory SQLite** veritabanı üzerinde çalışır; her test için ayrı veritabanı ve ayrı geçici yükleme klasörü (`tmp_path`) kullanılır. PostgreSQL'e bağlanılmaz.
>
>   **API testleri:**
>
>   | Dosya | Test | Kapsam |
>   | :--- | ---: | :--- |
>   | `test_auth.py` | 12 | Giriş, token, `/auth/me` |
>   | `test_dilekce_olusturma.py` | 3 | `POST /petitions/` hata yönetimi (ham hata mesajı dönmez, rollback) |
>   | `test_degerlendirme.py` | 99 | `PUT /degerlendirme` (taslak, ek bilgi, kesinleştirme, zorunlu belgeler), `PATCH /status`, `hoca_notu`, ders sırası |
>   | `test_ek_bilgi.py` | 20 | Ek Bilgi İste akışı ve öğrenci görünürlüğü |
>   | `test_documents.py` | 89 | Belge yükleme, listeleme, indirme, değiştirme, durum kuralları, `UPLOAD_DIR` çözümleme |
>   | `test_arsiv.py` | 27 | `POST /arsiv` ve arşivlenmiş dilekçe kısıtları |
>   | `test_etiketler.py` | 38 | Durum, karar ve belge türü eşleştirmeleri |
>
>   **Parser Agent testleri:**
>
>   | Dosya | Test | Kapsam |
>   | :--- | ---: | :--- |
>   | `test_parser_transkript.py` | 276 | Transkript ayrıştırma: tablo / metin, sütun eşleme, dönem, not, atlanan satırlar |
>   | `test_parser_kisisel_veri.py` | 206 | Kişisel verinin çıktıya ve uyarılara sızmaması |
>   | `test_parser_agno.py` | 95 | AGNO okuma ve belirsizlik durumları |
>   | `test_parser_sozlesme.py` | 33 | Çıktı sözleşmesi ve doğrulama kuralları |
>   | `test_parser_ders_paketi.py` | 22 | Ders bilgi paketi ayrıştırma |
>   | `test_pdf_okuyucu.py` | 14 | PDF metin ve tablo okuma |
>
>   Toplam: 288 API + 632 Parser + 14 PDF okuyucu = **934 test**.
>
> - **Frontend:** Otomatik frontend testi yoktur.
> - **Canlı uçtan uca gösterim:** İlk prototip, gerçek PostgreSQL veritabanı, FastAPI backend'i ve React arayüzü birlikte çalışırken [Prototip Senaryosu](#-prototip-senaryosu)'ndaki akışla (dilekçe oluşturma → komisyon değerlendirmesi → arşivleme) gösterilmiştir. Bu gösterim elle yapılmıştır; otomatik bir uçtan uca test değildir.
> - **Repoda olmayan eski betikler:** İlk geliştirme sürecindeki 23 betik (5 AUTH + 18 dilekçe) artık güncel değildir; kapsadıkları senaryolar `tests/` altındaki testlere taşınmıştır.

---

## ⚠️ Bilinen Kısıtlar ve Teknik Notlar

İlk prototipte bilerek kapsam dışı bırakılan veya sonraki aşamada ele alınması gereken konular:

1. **Formda olup veritabanına kaydedilmeyen alanlar:** Dilekçe formunda **telefon**, **adres**, **başvuru tarihi** ve **beyan onayı** öğrenciden zorunlu olarak istenir. Bu alanlar `petitions` tablosunda (`telefon`, `adres`, `basvuru_tarihi`, `beyan_onayi`) tanımlıdır, ancak dilekçe oluşturma şeması (`PetitionCreate`) bunları kabul etmez ve frontend de API'ye göndermez. Sonuç: bu değerler **kaydedilmez**, veritabanında boş (`NULL`) veya `beyan_onayi = false` kalır ve API yanıtlarında yer almaz; dilekçe çıktılarında bu alanlar boş görünebilir.
   - *Çözüm için:* `PetitionCreate` ve `PetitionResponse` şemalarına alanların eklenmesi, `create_petition` endpoint'inde kaydedilmesi ve frontend'in (`src/services/petition.js` → `createDilekce`) bu alanları göndermesi gerekir. Başvuru tarihi için mevcut `olusturma_tarihi` alanı da kullanılabilir.
2. **"Ek Bilgi İste" = `iade_edildi`:** Ayrı bir "eksik bilgi" durumu yoktur. Veritabanında `iade_edildi`, API ve arayüzde `Ek Bilgi İstendi` olarak görünür (bkz. [Dilekçe Durum Değerleri](#dilekçe-durum-değerleri-durumenum)). Öğrenci ek belge yükledikten sonra dilekçenin durumu otomatik değişmez; öğretim elemanı değerlendirmeye kaldığı yerden devam eder.
3. **Hoca ataması yok:** Her `hoca` kullanıcısı bütün dilekçeleri görebilir, değerlendirebilir ve belgelerini indirebilir. Dilekçenin belirli bir öğretim elemanına/komisyona atanması sonraki aşamaya bırakılmıştır.
4. **Veritabanı şeması Alembic ile yönetilir:** Şema değişiklikleri `alembic/versions/` altındaki migration'larla gelir (`alembic upgrade head`); `create_all` uygulamada kullanılmaz ve veritabanı sıfırlanmaz. Mevcut bir veritabanı, kontrollerden geçirilip `alembic stamp 0001` ile devralınır (bkz. [Kurulum, adım 4](#4-veritabanı-şemasının-kurulması-alembic-ve-seed-verilerinin-yüklenmesi)). Testler SQLite'ta `create_all` ile kurulur; PostgreSQL'e özgü adımlar (tetikleyiciler, düzenli ifade kısıtları) otomatik testlerde değil, elle denenir.
5. **Belge saklama:** Belgeler sunucunun yerel diskinde (`UPLOAD_DIR`) tutulur; yedekleme, virüs taraması ve belge silme endpoint'i yoktur. Aynı türde yeni belge yüklendiğinde eski sürümlerin dosyaları **silinmez**; bu nedenle disk kullanımı her yüklemeyle büyür ve şu an otomatik temizlik yoktur. Bir dilekçe silinirse veritabanı kayıtları silinir ancak disk üzerindeki dosyalar kalır.
6. **Kullanılmayan durum değerleri:** `DurumEnum` içindeki `komisyon_tamamlandi` ve `arsivlendi` değerleri API tarafından kullanılmaz. Arşivleme `durum` alanını değiştirmez; `arsivlendi = true` alanıyla takip edilir.
7. **Testlerin kapsamı:** Backend testleri SQLite üzerinde çalışır; PostgreSQL'e özgü davranışlar (ör. satır kilitleme `SELECT ... FOR UPDATE`) otomatik testlerle doğrulanmaz. Frontend için otomatik test yoktur.
8. **`.env.development` git'te izlenir:** `.gitignore` `.env.*` dosyalarını hariç tutsa da Vite için gerekli `.env.development` dosyası repoda bulunur ve yalnızca `VITE_API_BASE_URL` içerir. Bu dosyaya **gizli bilgi (şifre, anahtar) eklenmemelidir**; eklenirse GitHub'a gönderilir.
9. **Parser Agent API'ye bağlı değil:** Parser bağımsız bir modüldür ve testlerle doğrulanmıştır, ancak henüz bir endpoint veya veritabanı tablosu üzerinden çağrılmaz.
10. **Belge türleri:** Belge yükleme API'si yalnızca PDF kabul eder. Parser ise yalnızca metin içeren PDF'leri okuyabilir; taranmış (görüntü tabanlı) PDF yüklenebilir ancak Parser tarafından okunamaz. Daha önce yüklenmiş JPG/PNG belgeler indirilebilir durumda kalır.

---

## 🌿 Git, Branch ve Pull Request Çalışma Düzeni

- **`main`:** Stabil ana dal. **İlk prototipin (v0.1.0) birleştirilmiş, sunulan hâli bu daldadır.** Bu dala doğrudan push edilmez; değişiklikler yalnızca Pull Request ile alınır.
- **`backend`:** Miray'ın veritabanı ve model geliştirmelerini yürüttüğü dal.
- **`auth-test`:** Meryem'in kimlik doğrulama, API, iş kuralları ve test geliştirmelerini yürüttüğü dal.
- **`frontend`:** Aslı'nın kullanıcı arayüzü geliştirmelerini yürüttüğü dal.

Her ekip üyesi kendi branch'inde geliştirmesini tamamladıktan sonra GitHub üzerinden `main` dalına **Pull Request (PR)** açar. Diğer ekip üyelerinin kod incelemesi ve onayı sonrasında değişiklikler `main` ile birleştirilir. İlk prototip `auth-test` dalından açılan PR ile `main`'e alınmıştır. Her ekip üyesi yeni çalışmaya başlamadan önce `main`'i kendi dalına alır.

> PR'lar GitHub'da **"Create a merge commit"** ile birleştirilir (squash/rebase kullanılmaz).

- `main` dalına açılan PR'lar için proje liderinin (code owner) onayı zorunludur (`.github/CODEOWNERS`).
- Agent aşamasında veritabanı ve API genişletmesi `backend` ve `auth-test` dallarında, Matching Agent `frontend` dalında yürütülür.

---

## 📁 Proje Yapısı

```
intibak-sistemi/
├── app/
│   ├── agents/
│   │   └── parser/
│   │       ├── __init__.py      # ayristir(): giriş noktası ve merkezi kişisel veri kontrolü
│   │       ├── sozlesme.py      # Parser çıktı sözleşmesi (v1.1), uyarı kodları
│   │       ├── transkript.py    # Transkript ayrıştırıcı
│   │       ├── ders_paketi.py   # Ders bilgi paketi ayrıştırıcı
│   │       ├── ortak.py         # Normalleştirme, kredi okuma, kişisel veri filtreleri
│   │       └── pdf_okuyucu.py   # pdfplumber ile metin ve tablo okuma
│   ├── core/
│   │   ├── degismezlik.py   # Parser kayıtlarının değişmezliği, petition_id tutarlılığı
│   │   ├── ozet.py          # SHA-256 özetleri (kanonik JSON biçimi)
│   │   ├── parser_servis.py # Analiz, düzeltme sürümü ve onay kuralları
│   │   ├── parser_uygunluk.py # Matching'e girdi koşulları (tek kaynak)
│   │   ├── security.py      # Şifre doğrulama, JWT üretimi
│   │   ├── deps.py          # get_current_user, rol tabanlı bağımlılıklar
│   │   ├── etiketler.py     # Backend kodu ↔ frontend etiketi dönüşümleri
│   │   └── dosyalar.py      # Belge doğrulama ve disk üzerinde saklama
│   ├── routers/
│   │   ├── auth.py          # /auth/login, /auth/me
│   │   ├── documents.py     # /petitions/{id}/documents endpoint'leri
│   │   └── petitions.py     # /petitions/* endpoint'leri
│   ├── schemas/
│   │   ├── auth.py          # LoginRequest, Token, UserResponse, LoginResponse
│   │   ├── documents.py     # DocumentResponse
│   │   └── petitions.py     # PetitionCreate, PetitionResponse, ...
│   ├── database.py          # SQLAlchemy bağlantısı
│   ├── models.py            # ORM modelleri ve Enum'lar
│   └── main.py              # FastAPI uygulama giriş noktası
├── alembic.ini              # Alembic yapılandırması (bağlantı adresi DATABASE_URL'den)
├── alembic/                 # env.py ve versions/ (0001 baseline, 0002–0004 belge sürümleri ve Parser, 0006–0008 Matching; 0005 numarası bilerek kullanılmadı)
├── scripts/
│   └── sha256_doldur.py     # Eski belge sürümlerinin boş sha256 değerlerini doldurur
├── tests/
│   ├── conftest.py          # İzole SQLite test veritabanı ve ortak fixture'lar
│   ├── test_arsiv.py        # POST /petitions/{id}/arsiv
│   ├── test_auth.py         # /auth/login ve /auth/me testleri
│   ├── test_degerlendirme.py # PUT /degerlendirme ve PATCH /status sınırları
│   ├── test_dilekce_olusturma.py # POST /petitions/ hata yönetimi
│   ├── test_documents.py    # Belge yükleme, listeleme, indirme ve değiştirme
│   ├── test_ek_bilgi.py     # Ek Bilgi İste akışı
│   ├── test_etiketler.py    # Durum ve karar eşleştirmeleri
│   ├── pdf_uretici.py       # Testler için sentetik PDF üretici
│   ├── test_parser_*.py     # Parser testleri (5 dosya)
│   └── test_pdf_okuyucu.py  # PDF okuyucu testleri
├── docs/
│   ├── index.html           # GitHub Pages proje sitesi
│   └── parser-matching-entegrasyon-sozlesmesi.md
├── src/                     # React frontend
│   ├── components/          # ProtectedRoute, ortak arayüz bileşenleri (ui/)
│   ├── pages/               # Login, student/, reviewer/ (hoca), admin/ (öğrenci işleri)
│   ├── services/            # api.js (Axios), auth.js, petition.js
│   └── utils/               # Tarih, hata mesajı vb. yardımcılar
├── public/
├── seed.py                  # Test kullanıcıları ve örnek dilekçe
├── requirements.txt         # Üretim bağımlılıkları
├── requirements-dev.txt     # Test bağımlılıkları (pytest, httpx)
├── package.json
├── .env.example             # Backend ortam değişkenleri örneği
├── .env.development         # Frontend API adresi (VITE_API_BASE_URL)
└── README.md
```

---

## 📄 Proje Durumu

- **Aşama:** 🟡 Agent geliştirme (ikinci prototip): Parser Agent tamamlandı; veritabanı ve API genişletmesi sürüyor; Matching ve Policy Agent planlandı
- **Önceki aşama:** 🟢 İlk prototip tamamlandı ve sunuldu (dilekçe oluşturma → komisyon değerlendirmesi → arşivleme)
- **Versiyon:** 0.1.0 (bütün agent'lar tamamlanıp `main` dalına alınana kadar değişmez)
