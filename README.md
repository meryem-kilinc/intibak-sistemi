# İntibak Sistemi – Dilekçe Prototipi

Bu proje, üniversitelerde öğrencilerin ders intibak süreçlerini dijitalleştirmek, dilekçe oluşturma ve onay mekanizmasını hızlandırmak amacıyla hazırlanan üç kişilik bir üniversite prototip projesidir.

---

## 📌 Projenin Amacı ve Temel Özellikleri

Öğrencilerin daha önce aldıkları veya eşdeğer saydırmak istedikleri dersler için intibak dilekçesi oluşturabildiği, öğretim elemanlarının veya intibak komisyonunun bu dilekçeleri inceleyerek gerekçeli şekilde onaylayabildiği/reddedebildiği ve öğrenci işleri biriminin tüm süreci izleyip arşivleyebildiği modüler bir web prototipidir.

### 🔑 Kullanıcı Rolleri ve Yetkiler
Sistemde üç temel aktör için rol bazlı yetkilendirme modeli benimsenmiştir:
- **`ogrenci` (Öğrenci):** Sisteme giriş yapabilme, intibak dilekçesi oluşturabilme, ders eşleştirme taleplerini iletebilme ve dilekçe durumunu takip edebilme.
- **`hoca` (Öğretim Elemanı / İntibak Komisyonu):** İntibak dilekçelerini ve ders eşleştirmelerini inceleyebilme, onaylayabilme veya gerekçe belirterek reddedebilme.
- **`ogrenci_isleri` (Öğrenci İşleri):** Sonuçlandırılan dilekçeleri görüntüleyebilme, intibak kararlarını listeleyebilme ve resmi süreçler için arşivleyebilme.

---

## 👥 Ekip Katkıları ve Görev Dağılımı

| Üye | Rol | Branch |
|-----|-----|--------|
| Miray | Backend & Veritabanı | `backend` |
| Meryem | API, Authentication & Dilekçe Yönetimi | `auth-test` |
| Aslı | Frontend (React/Vite) | `frontend` |

### Miray – Backend ve Veritabanı
- PostgreSQL veritabanının kurulması ve yapılandırılması
- SQLAlchemy 2.0 bağlantı motorunun ve `get_db` oturum bağımlılığının oluşturulması
- `User`, `Petition`, `PetitionCourse` ve `Document` SQLAlchemy modellerinin kodlanması
- Enum değer listeleri (`RolEnum`, `GelisTuruEnum`, `DurumEnum`, `KararEnum`, `DosyaTurEnum`) ve cascade ilişkilerinin tanımlanması
- Frontend uyumluluğu için yeni alanların eklenmesi (öğrenci bölüm/dönem, dilekçe telefon/adres/başvuru tarihi, intibak sınıfı, arşiv bilgisi, ders bazlı karar ve gerekçe)
- Test kullanıcıları ve örnek intibak dilekçesi içeren `seed.py` verilerinin hazırlanması
- FastAPI backend uygulama iskeletinin ve CORS konfigürasyonunun oluşturulması
- `GET /health` sistem kontrol endpoint'inin hazırlanması

### Meryem – API, Authentication ve Dilekçe Yönetimi
- API sözleşmesinin ve endpoint mimarisinin hazırlanması
- `passlib` ve `bcrypt==3.2.2` ile şifre doğrulama altyapısı (`app/core/security.py`)
- `python-jose` ile JWT access token üretimi ve token imza doğrulaması
- `HTTPBearer` üzerinden Bearer token ile kullanıcı kimlik doğrulama bağımlılığı (`get_current_user`, `app/core/deps.py`)
- `require_ogrenci`, `require_hoca` ve `require_staff` rol bazlı merkezi yetkilendirme bağımlılıkları
- `POST /auth/login` ve `GET /auth/me` kimlik doğrulama endpoint'leri
- Dilekçe yönetimi veri şemalarının (`PetitionCreate`, `PetitionResponse`, `PetitionStatusUpdate`) hazırlanması
- Dilekçe oluşturma, listeleme, detay görüntüleme ve hoca onay/red endpoint'lerinin geliştirilmesi
- Authentication ve dilekçe akışı için 23 otomatik test senaryosunun hazırlanması

### Aslı – Frontend
- React + Vite + Tailwind CSS ile kullanıcı arayüzü
- Giriş ekranı, öğrenci paneli ve dilekçe formu
- Dilekçe PDF / yazdırma çıktısı
- Değerlendirici (hoca) paneli ve yönetici (öğrenci işleri) paneli
- API servis katmanı: `src/services/`, yardımcı fonksiyonlar: `src/utils/`

---

## 🚀 Kullanılan Teknolojiler ve Kütüphaneler

- **Backend Framework:** Python 3.10+, FastAPI (0.111.0), Uvicorn
- **Veritabanı & ORM:** PostgreSQL, SQLAlchemy (2.0.30), Psycopg2
- **Veri Doğrulama:** Pydantic (2.7.1), Pydantic-Settings
- **Kimlik Doğrulama & Güvenlik:** JWT (`python-jose`), şifreleme (`passlib`, `bcrypt==3.2.2`)
- **Frontend:** React 19, Vite, Tailwind CSS, React Router, Axios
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
   - `aciklama`, `telefon`, `adres`, `basvuru_tarihi`: Başvuru bilgileri
   - `durum`: Dilekçe durumu (aşağıdaki tabloya bakınız)
   - `hoca_notu`: Komisyon değerlendirme gerekçesi
   - `intibak_sinifi`: İntibak edilen sınıf (`1`–`4`)
   - `arsivlendi`, `arsivlenme_tarihi`: Arşiv bilgisi
   - `olusturma_tarihi`, `guncelleme_tarihi`: Zaman damgaları

3. **`petition_courses` Tablosu:**
   - `id` (PK), `petition_id` (FK → `petitions.id`)
   - `kaynak_ders_kodu`, `kaynak_ders_adi`, `kaynak_akts`, `kaynak_not`: Eski üniversitedeki ders bilgileri
   - `hedef_ders_kodu`, `hedef_ders_adi`: KSÜ'de intibakı istenen ders bilgileri
   - `karar` (`Uygun`, `Uygun Değil`, `Ek Belge`, `Bekliyor`), `gerekce`: Ders bazlı hoca kararı

4. **`documents` Tablosu:**
   - `id` (PK), `petition_id` (FK → `petitions.id`)
   - `tur`: `transkript`, `ders_icerigi`
   - `dosya_adi`, `dosya_yolu`, `yuklenme_tarihi`

### Dilekçe Durum Değerleri (`DurumEnum`)

| Değer | Açıklama |
|-------|----------|
| `Beklemede` | Yeni oluşturulan dilekçenin başlangıç durumu |
| `İnceleniyor` | Hoca incelemeye aldı |
| `Onaylandı` | Hoca onayladı |
| `Kısmen Onaylandı` | Bazı dersler onaylandı |
| `Reddedildi` | Hoca reddetti |
| `İade Edildi` | Hoca öğrenciden ek bilgi veya belge istedi. Backend'de `iade_edildi` olarak saklanır; **API ve frontend'de `Ek Bilgi İstendi` etiketiyle gösterilir** |
| `Komisyon Değerlendirmesi Tamamlandı` | Komisyon süreci bitti |
| `Arşivlendi` | Arşive alındı |

Backend kodları ile frontend etiketleri arasındaki dönüşümler tek bir yerde, `app/core/etiketler.py` dosyasında yapılır. API, durumları frontend etiketleriyle döndürür; girişte frontend etiketi (`Ek Bilgi İstendi`) ve enum değeri (`İade Edildi`) kabul edilir. Ders kararları da frontend kodlarıyla döner: `uygun`, `uygun_degil`, `ek_belge` veya `null` (karar bekliyor).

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
| `POST` | `/petitions/{id}/documents` | `ogrenci` (yalnızca kendi dilekçesi) | `multipart/form-data` ile belge yükler (`tur`: `transkript` veya `ders_icerikleri`, `dosya`: PDF/JPG/PNG, en fazla `MAX_DOSYA_MB`). Aynı türde belge varsa yenisi eskisinin yerine geçer (200); yeni belgede 201. Yalnızca `Beklemede` ve `Ek Bilgi İstendi` durumundaki, arşivlenmemiş dilekçelere yüklenebilir; diğer durumlarda 409. |
| `GET` | `/petitions/{id}/documents` | Dilekçe sahibi öğrenci, `hoca`, `ogrenci_isleri` | Dilekçenin belgelerini listeler. Sunucudaki dosya yolu gösterilmez; her belge için `indirme_url` döner. |
| `GET` | `/petitions/{id}/documents/{document_id}/download` | Listeleme ile aynı | Belgeyi indirir. Belge bu dilekçeye ait değilse veya dosya sunucuda yoksa 404. |

Öğrenci kendi dilekçesini görüntülerken öğretim elemanının taslak kararlarını görmez: kesinleşmiş değerlendirmede bütün kararlar ve intibak sınıfı, ek bilgi istendiğinde yalnızca `ek_belge` kararı verilen dersler ve gerekçeleri gösterilir.

**Belge saklama:** Dosyalar `UPLOAD_DIR/petitions/<dilekçe_id>/<uuid>.<uzantı>` yoluna kaydedilir (`UPLOAD_DIR` varsayılanı proje kökündeki `uploads/`, git'e eklenmez). Veritabanındaki `dosya_yolu` bu klasöre göre göreli yoldur; kullanıcının dosya adı yalnızca indirme adı olarak `dosya_adi` alanında tutulur. Uzantı, MIME türü ve dosyanın ilk baytları (PDF/JPG/PNG imzası) birlikte doğrulanır.

- **Swagger UI Dokümantasyonu:** `http://localhost:8000/docs`
- **ReDoc Dokümantasyonu:** `http://localhost:8000/redoc`

---

## 🛠️ Yerel Kurulum ve Çalıştırma Adımları

Miray veritabanını yerel PostgreSQL kurulumu üzerinden çalıştırmaktadır. Docker kullanımı zorunlu değildir (tercihe bağlıdır).

### 1. Depoyu Klonlama ve Branch'e Geçiş
```bash
git clone https://github.com/meryem-kilinc/intibak-sistemi.git
cd intibak-sistemi
git switch auth-test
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

### 4. Tabloların Oluşturulması ve Seed Verilerinin Yüklenmesi
Yerel PostgreSQL servisiniz çalışır durumdayken:
```bash
python seed.py
```
Bu script tabloları oluşturur ve şu test kullanıcılarını ekler (tüm şifreler: `123456`):
- **Öğrenci:** `ogrenci@ksu.edu.tr`
- **Hoca:** `hoca@ksu.edu.tr`
- **Öğrenci İşleri:** `oidb@ksu.edu.tr`

> ⚠️ **Model güncellemesi notu:** `seed.py`, veritabanında kullanıcı varsa çalışmaz ve `create_all` mevcut tablolara yeni sütun/enum değeri eklemez. Modeller (yeni alanlar, `documents` tablosu, yeni `DurumEnum` değerleri) güncellendiği için eski bir geliştirme veritabanı kullanıyorsanız veritabanını sıfırlayıp `python seed.py` komutunu yeniden çalıştırmanız gerekir.

### 5. Backend Sunucusunu Başlatma
```bash
uvicorn app.main:app --reload
```
Sunucu `http://127.0.0.1:8000`, Swagger arayüzü `http://localhost:8000/docs` adresinde açılır.

### 6. Frontend'i Başlatma
```bash
npm install
npm run dev
```
Frontend `http://localhost:5173` adresinde açılır.

---

## 🔌 Frontend Entegrasyon Durumu

- React frontend sayfaları tamamlanmıştır (giriş, öğrenci paneli, dilekçe formu, hoca paneli, öğrenci işleri paneli, PDF çıktıları).
- Frontend şu anda mock verilerle çalışmaktadır (`src/data/mockData.js` ve tarayıcı `localStorage`).
- Gerçek FastAPI bağlantısı henüz tamamlanmamıştır.
- API entegrasyonu `src/services/` klasörü üzerinden yapılacaktır (`auth.js`, `dilekce.js`, `petition.js`).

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

### Test veritabanı
- Testler her test için sıfırdan oluşturulan **izole bir in-memory SQLite veritabanı** kullanır ve test bitince bu veritabanı silinir.
- `tests/conftest.py`, uygulama yüklenmeden önce `DATABASE_URL` değerini SQLite'a yönlendirir. Bu nedenle yerel `.env` dosyasında gerçek PostgreSQL adresi tanımlı olsa bile testler PostgreSQL'e bağlanmaz ve oradaki kayıtları **değiştirmez**.
- PostgreSQL servisinin çalışıyor olması gerekmez.

---

## 📋 Test Durumu

> ⚠️ **Test Durumu Bilgilendirmesi:**
> - **Repodaki Otomatik Testler (`tests/`, pytest):** Son tam çalıştırmada **289/289 test başarılı** (0 başarısız, 0 atlanan). Komut: `python -m pytest tests` (proje kök dizininde).
>   - Testler yalnızca **izole in-memory SQLite** veritabanı üzerinde çalışır; her test için ayrı veritabanı ve ayrı geçici yükleme klasörü (`tmp_path`) kullanılır. PostgreSQL'e bağlanılmaz.
>
>   | Dosya | Test | Kapsam |
>   | :--- | ---: | :--- |
>   | `test_auth.py` | 12 | Giriş, token, `/auth/me` |
>   | `test_dilekce_olusturma.py` | 3 | `POST /petitions/` hata yönetimi (ham hata mesajı dönmez, rollback) |
>   | `test_degerlendirme.py` | 99 | `PUT /degerlendirme` (taslak, ek bilgi, kesinleştirme, zorunlu belgeler), `PATCH /status`, `hoca_notu`, ders sırası |
>   | `test_ek_bilgi.py` | 20 | Ek Bilgi İste akışı ve öğrenci görünürlüğü |
>   | `test_documents.py` | 89 | Belge yükleme, listeleme, indirme, değiştirme, durum kuralları, `UPLOAD_DIR` çözümleme |
>   | `test_arsiv.py` | 27 | `POST /arsiv` ve arşivlenmiş dilekçe kısıtları |
>   | `test_etiketler.py` | 39 | Durum, karar ve belge türü eşleştirmeleri |
>
> - **Repoda olmayan eski betikler:** Antigravity oturumundaki 23 betik (5 AUTH + 18 dilekçe) artık güncel değildir. Dilekçe betiklerinden "hoca onayı" testi, nihai kararların `PATCH /status` yerine `PUT /degerlendirme` ile verilmesi kuralı nedeniyle bilerek başarısız olur. Kapsadıkları senaryolar `tests/` altındaki testlere taşınmıştır.
> - **Canlı Entegrasyon Testleri (Gerçek PostgreSQL & Swagger UI):**
>   - Gerçek yerel PostgreSQL ve Swagger arayüzü (`/docs`) üzerinden uçtan uca testler **henüz yapılmamıştır**. Swagger testleri Miray tarafından gerçekleştirilecektir.

---

## 🌿 Git, Branch ve Pull Request Çalışma Düzeni

- **`main`:** Stabil ana dal. Bu dala doğrudan kod push edilmez.
- **`backend`:** Miray'ın veritabanı, model ve temel servisleri geliştirdiği dal.
- **`auth-test`:** Meryem'in kimlik doğrulama, API, dilekçe yönetimi ve test geliştirmelerini yürüttüğü dal.
- **`frontend`:** Aslı'nın kullanıcı arayüzü geliştirmelerini yürüttüğü dal.

Her ekip üyesi kendi branch'inde geliştirmesini tamamladıktan sonra GitHub üzerinden `main` dalına **Pull Request (PR)** açar. Diğer ekip üyelerinin kod incelemesi ve onayı sonrasında değişiklikler `main` ile birleştirilir.

---

## 📁 Proje Yapısı

```
intibak-sistemi/
├── app/
│   ├── core/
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
├── tests/
│   ├── conftest.py          # İzole SQLite test veritabanı ve ortak fixture'lar
│   ├── test_arsiv.py        # POST /petitions/{id}/arsiv
│   ├── test_auth.py         # /auth/login ve /auth/me testleri
│   ├── test_degerlendirme.py # PUT /degerlendirme ve PATCH /status sınırları
│   ├── test_dilekce_olusturma.py # POST /petitions/ hata yönetimi
│   ├── test_documents.py    # Belge yükleme, listeleme, indirme ve değiştirme
│   ├── test_ek_bilgi.py     # Ek Bilgi İste akışı
│   └── test_etiketler.py    # Durum ve karar eşleştirmeleri
├── src/                     # React frontend (pages, components, services, utils)
├── public/
├── seed.py                  # Test kullanıcıları ve örnek dilekçe
├── requirements.txt         # Üretim bağımlılıkları
├── requirements-dev.txt     # Test bağımlılıkları (pytest, httpx)
├── package.json
├── .env.example
└── README.md
```

---

## 📄 Proje Durumu

- **Aşama:** 🟢 Backend, Authentication, Dilekçe Yönetimi ve Frontend tamamlandı / Canlı entegrasyon testi aşaması
- **Versiyon:** 0.4.0
