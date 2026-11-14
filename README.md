# İntibak Sistemi – Dilekçe Prototipi

Bu proje, üniversitelerde öğrencilerin ders intibak süreçlerini dijitalleştirmek, dilekçe oluşturma ve onay mekanizmasını hızlandırmak amacıyla hazırlanan üç kişilik bir üniversite prototip projesidir.

---

## 📌 Projenin Amacı ve Temel Özellikleri

Öğrencilerin daha önce aldıkları veya eşdeğer saydırmak istedikleri dersler için intibak dilekçesi oluşturabildiği, öğretim elemanlarının veya intibak komisyonunun bu dilekçeleri inceleyerek gerekçeli şekilde onaylayabildiği/reddedebildiği ve öğrenci işleri biriminin tüm süreci izleyip arşivleyebildiği modüler bir web prototipidir.

### 🔑 Kullanıcı Rolleri ve Yetkiler
Sistemde üç temel aktör için rol bazlı yetkilendirme modeli benimsenmiştir:
- **`ogrenci` (Öğrenci):** Sisteme giriş yapabilme, intibak dilekçesi oluşturabilme, ders eşleştirme taleplerini iletebilme ve dilekçe durumunu (Beklemede, Onaylandı, Reddedildi, Eksik Bilgi) takip edebilme.
- **`hoca` (Öğretim Elemanı / İntibak Komisyonu):** Kendisine iletilen intibak dilekçelerini ve ders eşleştirmelerini inceleyebilme, onaylayabilme veya gerekçe belirterek reddedebilme.
- **`ogrenci_isleri` (Öğrenci İşleri):** Komisyon tarafından sonuçlandırılan dilekçeleri görüntüleyebilme, intibak kararlarını listeleyebilme ve resmi süreçler için arşivleyebilme.

---

## 👥 Ekip Katkıları ve Görev Dağılımı

Projede şimdiye kadar tamamlanan geliştirmeler ve ekip üyelerinin katkıları:

### Miray – Backend ve Veritabanı
- PostgreSQL veritabanının kurulması ve yapılandırılması
- SQLAlchemy 2.0 bağlantı motorunun ve `get_db` oturum bağımlılığının oluşturulması
- `User`, `Petition` ve `PetitionCourse` SQLAlchemy veritabanı modellerinin kodlanması
- Veritabanı tabloları, Enum değer listeleri ve cascade ilişkilerinin tanımlanması
- Test kullanıcıları ve örnek intibak dilekçesi içeren `seed.py` verilerinin hazırlanması
- FastAPI backend uygulama iskeletinin ve CORS konfigürasyonunun oluşturulması
- `GET /health` sistem kontrol endpoint'inin hazırlanması

### Meryem – API ve Authentication & Dilekçe Yönetimi
- API sözleşmesinin ve endpoint mimarisinin hazırlanması
- `passlib` ve `bcrypt==3.2.2` ile şifre hashleme ve doğrulama altyapısı
- `python-jose` ile JWT access token üretimi ve token imza doğrulaması
- `HTTPBearer` üzerinden Bearer token ile kullanıcı kimlik doğrulama bağımlılığı (`get_current_user`)
- `require_ogrenci`, `require_hoca` ve `require_staff` rol bazlı merkezi yetkilendirme bağımlılıkları
- `POST /auth/login` ve `GET /auth/me` kimlik doğrulama endpoint'leri
- Dilekçe yönetimi veri şemalarının (`PetitionCreate`, `PetitionResponse`, `PetitionStatusUpdate`) hazırlanması
- Dilekçe oluşturma, listeleme, detay görüntüleme ve hoca onay/red endpoint'lerinin geliştirilmesi
- Öğrenci veri gizliliği, rol kontrolleri ve dilekçe akışı için izole ortamda 15/15 otomatik test senaryolarının hazırlanması

---

## 🚀 Kullanılan Teknolojiler ve Kütüphaneler

- **Backend Framework:** Python 3.10+, FastAPI (0.111.0), Uvicorn
- **Veritabanı & ORM:** PostgreSQL 16, SQLAlchemy (2.0.30), Psycopg2
- **Veri Doğrulama:** Pydantic (2.7.1), Pydantic-Settings
- **Kimlik Doğrulama & Güvenlik:** JWT (`python-jose`), Şifreleme (`passlib`, `bcrypt==3.2.2`)
- **Frontend (Planlanan):** React, Vite, JavaScript
- **Versiyon Kontrolü & Süreç:** Git & GitHub

---

## 🗄️ Veritabanı Tabloları ve İlişkileri

Veritabanı yapısı `app/models.py` içinde tanımlanmış modern SQLAlchemy modellerinden oluşmaktadır:

```text
  ┌───────────────┐          1 : N          ┌───────────────────┐
  │     users     │ ───────────────────────< │     petitions     │
  └───────────────┘ (ondelete CASCADE)      └───────────────────┘
         │                                            │
         │ rol: Enum                                  │ durum: Enum
         │ (ogrenci, hoca, ogrenci_isleri)            │ gelis_turu: Enum
                                                      │
                                                      │ 1 : N (ondelete CASCADE)
                                                      ▼
                                            ┌───────────────────┐
                                            │ petition_courses  │
                                            └───────────────────┘
```

1. **`users` Tablosu:**
   - `id`: Benzersiz kullanıcı kimliği (PK)
   - `ad_soyad`: Kullanıcı adı soyadı
   - `email`: Benzersiz e-posta adresi (Unique)
   - `sifre_hash`: Bcrypt ile hashlenmiş şifre
   - `rol`: `ogrenci`, `hoca`, `ogrenci_isleri`
   - `ogrenci_no`: Öğrenci numarası (Yalnızca öğrenciler için doldurulur)

2. **`petitions` Tablosu:**
   - `id`: Dilekçe kimliği (PK)
   - `ogrenci_id`: Dilekçe sahibi öğrenci (FK -> `users.id`)
   - `geldigi_universite`, `geldigi_bolum`: Önceki üniversite/bölüm bilgisi
   - `gelis_turu`: `yatay_gecis`, `dikey_gecis`, `erasmus`, `uluslararasi`
   - `aciklama`: Öğrenci talep açıklaması
   - `durum`: `Beklemede`, `Onaylandı`, `Reddedildi`, `Eksik Bilgi`
   - `hoca_notu`: Komisyon değerlendirme gerekçesi
   - `olusturma_tarihi`, `guncelleme_tarihi`: Zaman damgaları

3. **`petition_courses` Tablosu:**
   - `id`: Ders eşleştirme kimliği (PK)
   - `petition_id`: Bağlı olduğu dilekçe (FK -> `petitions.id`)
   - `kaynak_ders_kodu`, `kaynak_ders_adi`, `kaynak_akts`, `kaynak_not`: Eski üniversitedeki ders bilgileri
   - `hedef_ders_kodu`, `hedef_ders_adi`: KSÜ'de intibakı istenen ders bilgileri

---

## 📡 Mevcut API Endpoint Listesi

| Metot | Endpoint | Yetki / Rol | Açıklama |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Açık | Sunucunun ayakta olduğunu doğrular (`status: ok`) |
| `POST` | `/auth/login` | Açık (JSON) | E-posta ve şifre ile giriş yaparak JWT access token alır |
| `GET` | `/auth/me` | Bearer Token | Giriş yapan kullanıcının profil bilgilerini şifresiz döndürür |
| `POST` | `/petitions/` | `ogrenci` | Yeni intibak dilekçesi ve ders eşleştirmelerini aynı transaction'da kaydeder (Trailing slash tutarlı) |
| `GET` | `/petitions/mine`| `ogrenci` | Öğrencinin yalnızca kendi dilekçelerini kronolojik (en yeni ilk) listeler (Kanonik endpoint) |
| `GET` | `/petitions/` | `hoca`, `ogrenci_isleri` | Sistemdeki tüm dilekçeleri listeler (isteğe bağlı `durum` filtresiyle) |
| `GET` | `/petitions/{id}` | Korumalı | Dilekçe detayı ve ders eşleştirmelerini döner (Öğrenci: Kendi, Personel: Tümü) |
| `PATCH`| `/petitions/{id}/status`| `hoca` | Dilekçeyi karara bağlar (`Onaylandı`, `Reddedildi`, `Eksik Bilgi`). Beklemede için 422 döner. |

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
`.env` dosyası içerisindeki yerel PostgreSQL bağlantı şifrenizi ve JWT gizli anahtarınızı düzenleyin:
```env
DB_USER=intibak
DB_PASSWORD=yerel_veritabani_sifreniz
DB_NAME=intibak
DB_HOST=localhost
DB_PORT=5432
DATABASE_URL=postgresql://intibak:yerel_veritabani_sifreniz@localhost:5432/intibak

JWT_SECRET_KEY=supersecretkey_change_in_production
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
```

### 4. Tabloların Oluşturulması ve Seed Verilerinin Yüklenmesi
Yerel PostgreSQL servisiniz çalışır durumdayken:
```bash
python seed.py
```
Bu script veritabanı tablolarını otomatik oluşturur ve şu test kullanıcılarını ekler:
- **Öğrenci:** `ahmet@ogr.ksu.edu.tr` (Şifre: `test123`)
- **Hoca:** `fatma.kaya@ksu.edu.tr` (Şifre: `test123`)
- **Öğrenci İşleri:** `ogrenci.isleri@ksu.edu.tr` (Şifre: `test123`)

### 5. Backend Sunucusunu Başlatma
```bash
uvicorn app.main:app --reload
```
Sunucu `http://127.0.0.1:8000` adresinde başlayacaktır.

---

## 🧪 Test Durumu

> ⚠️ **Test Durumu Bilgilendirmesi:**  
> - **Birim ve Mantık Testleri (İzole TestClient & SQLite Ortamı):**  
>   - **Authentication:** FastAPI `TestClient` ve izole in-memory SQLite ortamında hazırlanan **5/5 otomatik test başarıyla geçmiştir** (Doğru login 200, Yanlış şifre 401, Geçerli token 200, Geçersiz token 401, Eksik token 401).  
>   - **Dilekçe Yönetimi (Petitions):** Rol kontrolleri, dilekçe oluşturma, hoca onay mekanizması, kanonik `/petitions/mine` doğrulaması ve yetki izolasyonu için hazırlanan **18/18 doğrulanmış otomatik test başarıyla geçmiştir** (Giriş/token 200, öğrenci dilekçe oluşturma 201, trailing slash tutarlılığı 201, hoca dilekçe engeli 403, öğrenci işleri dilekçe engeli 403, öğrenci kendi dilekçelerini listeleme 200, başka öğrencinin listesinde gizlilik 200, başka öğrencinin dilekçe detayına erişim engeli 403, öğrencinin tümünü listeleme engeli 403, hocanın tümünü listelemesi 200, öğrenci işlerinin tümünü listelemesi 200, durum filtreleme 200, var olmayan kayıt 404, öğrencinin durum güncelleme engeli 403, öğrenci işlerinin durum güncelleme engeli 403, geçersiz 'Beklemede' durumu verme engeli 422, hocanın geçerli onayı 200, tokensız erişimler 401).  
>   - **Toplam:** **23/23 Otomatik Test Başarılıdır.**  
> - **Canlı Entegrasyon Testleri (Gerçek PostgreSQL & Swagger UI):**  
>   - Gerçek yerel PostgreSQL servisi ve Swagger arayüzü (`/docs`) üzerinden canlı uçtan uca testler henüz tamamlanmamıştır. **Swagger testleri ekip planlaması doğrultusunda Miray tarafından gerçekleştirilecektir.**

---

## 🌿 Git, Branch ve Pull Request Çalışma Düzeni

Projede kod bütünlüğünü ve kararlılığı korumak amacıyla aşağıdaki branch stratejisi uygulanmaktadır:
- **`main`:** Canlı ve stabil ana dal. Bu dala doğrudan kod push edilmez.
- **`backend`:** Miray'ın veritabanı, model ve temel servisleri geliştirdiği dal.
- **`auth-test`:** Meryem'in kimlik doğrulama, API, dilekçe yönetimi ve test geliştirmelerini yürüttüğü dal.
- **`frontend`:** Frontend kullanıcı arayüzü geliştirmelerinin yürütüleceği dal.

Her ekip üyesi kendi branch'inde geliştirmesini tamamladıktan sonra GitHub üzerinden `main` dalına **Pull Request (PR)** açar. Diğer ekip üyelerinin kod incelemesi (Code Review) ve onayı sonrasında değişiklikler `main` dalı ile birleştirilir (Merge).

---

## 📄 Proje Durumu

- **Aşama:** 🟢 Backend İskeleti, Authentication ve Dilekçe Yönetimi Tamamlandı / Canlı Test Aşaması
- **Versiyon:** 0.3.0-petitions
