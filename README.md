# İntibak Sistemi – Dilekçe Prototipi

Bu proje, üniversitelerde öğrencilerin ders intibak süreçlerini dijitalleştirmek, dilekçe oluşturma ve onay mekanizmasını hızlandırmak amacıyla hazırlanan üç kişilik bir üniversite prototip projesidir.

---

## 📌 Projenin Amacı

Öğrencilerin daha önce aldıkları veya eşdeğer saydırmak istedikleri dersler için intibak dilekçesi oluşturabildiği, öğretim elemanlarının veya intibak komisyonunun bu dilekçeleri inceleyerek gerekçeli şekilde onaylayabildiği/reddedebildiği ve öğrenci işleri biriminin tüm süreci izleyip arşivleyebildiği modüler bir web prototipi geliştirmektir.

---

## 🚀 Planlanan Teknolojiler

Proje geliştirme sürecinde aşağıdaki teknolojilerin kullanılması hedeflenmektedir:

- **Backend:** Python, FastAPI, SQLAlchemy, Pydantic
- **Veritabanı:** PostgreSQL
- **Frontend:** React, Vite, JavaScript
- **Kimlik Doğrulama & Güvenlik:** JWT (JSON Web Tokens), Argon2 (Şifre Hashleme)
- **Versiyon Kontrolü:** Git & GitHub

> **Not:** Projede Docker kullanımı şu an için zorunlu tutulmamıştır. Ekip kararına ve geliştirme sürecindeki ihtiyaca göre Docker yapılandırması ilerleyen aşamalarda projeye dahil edilecektir.

---

## 👥 Ekip Görev Dağılımı

Proje üç kişilik ekip tarafından iş bölümü çerçevesinde yürütülecektir:

| Ekip Üyesi | Görev Alanı | Sorumluluklar |
| :--- | :--- | :--- |
| **Üye 1** | Backend & Veritabanı | FastAPI servis mimarisi, REST API uç noktaları, PostgreSQL veritabanı modellemesi ve SQLAlchemy ORM entegrasyonu |
| **Üye 2** | Frontend | React ve Vite ile kullanıcı arayüzü tasarımı, form ve dilekçe bileşenleri, API entegrasyonu ve durum yönetimi |
| **Üye 3** | Güvenlik & Kalite | Argon2 ve JWT tabanlı kimlik doğrulama/yetkilendirme, rol bazlı erişim denetimi (RBAC), başlangıç (seed) verileri ve test senaryoları |

---

## 🔑 Hedeflenen Sistem Özellikleri (Roller ve Yetkiler)

Sistemde üç temel aktör için aşağıdaki özelliklerin geliştirilmesi planlanmaktadır:

1. **Öğrenci:**
   - Sisteme güvenli giriş yapabilme
   - Yeni ders intibak dilekçesi oluşturabilme ve ders eşleştirme talebi iletebilme
   - Gönderilen dilekçenin durumunu (Beklemede, Onaylandı, Reddedildi) anlık takip edebilme

2. **Öğretim Elemanı / İntibak Komisyonu:**
   - İnceleme bekleyen dilekçeleri listeleyebilme ve detaylarını görüntüleyebilme
   - Ders eşdeğerliklerini değerlendirebilme
   - Dilekçeleri onaylayabilme veya gerekçe belirterek reddedebilme

3. **Öğrenci İşleri:**
   - Komisyon tarafından karara bağlanan dilekçeleri görüntüleyebilme
   - Onaylanan intibak kararlarını resmi süreçler için listeleyebilme ve arşivleyebilme

---

## 📂 Planlanan Proje Klasör Yapısı

Geliştirme süreci başladığında projenin aşağıdaki monorepo dizin mimarisinde yapılandırılması öngörülmektedir:

```text
intibak-sistemi/
├── backend/                  # FastAPI backend uygulaması (planlanan)
│   ├── app/
│   │   ├── api/              # API rotaları (endpoints)
│   │   ├── core/             # Güvenlik, konfigürasyon ve JWT ayarları
│   │   ├── models/           # SQLAlchemy veritabanı modelleri
│   │   ├── schemas/          # Pydantic doğrulama şemaları
│   │   ├── services/         # İş mantığı servisleri
│   │   └── main.py           # Uygulama giriş noktası
│   ├── tests/                # Birim ve entegrasyon testleri
│   └── requirements.txt      # Python bağımlılıkları
├── frontend/                 # React + Vite frontend uygulaması (planlanan)
│   ├── src/
│   │   ├── assets/           # Statik dosyalar
│   │   ├── components/       # Tekrar kullanılabilir UI bileşenleri
│   │   ├── pages/            # Sayfa bileşenleri (Öğrenci, Akademisyen, Öğrenci İşleri)
│   │   ├── services/         # Axios/Fetch API servisleri
│   │   ├── App.jsx
│   │   └── main.jsx
│   ├── index.html
│   ├── package.json          # Node.js bağımlılıkları
│   └── vite.config.js
├── docs/                     # Şemalar, dilekçe şablonları ve proje dokümantasyonu (planlanan)
├── .gitignore                # Git tarafından takip edilmeyecek dosyalar
└── README.md                 # Proje ana tanıtım ve dokümantasyon dosyası
```

---

## 🛠️ Kurulum ve Çalıştırma (Planlanan)

> ⚠️ **Bilgilendirme:** Proje şu anda başlangıç ve hazırlık aşamasındadır. Kod tabanı henüz oluşturulmamış olup, aşağıda yer alan adımlar geliştirme başladığında devreye alınacak planlanmış yönergelerdir.

### 1. Depoyu Klonlama
```bash
git clone https://github.com/meryem-kilinc/intibak-sistemi.git
cd intibak-sistemi
```

### 2. Backend Kurulumu *(Geliştirme başladığında)*
```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt
# Uvicorn ile çalıştırma:
uvicorn app.main:app --reload
```

### 3. Frontend Kurulumu *(Geliştirme başladığında)*
```bash
cd frontend
npm install
npm run dev
```

---

## 📄 Proje Durumu

- **Aşama:** 🟡 Planlama ve Başlangıç Konfigürasyonu
- **Versiyon:** 0.1.0-alpha (Tasarım Aşaması)
