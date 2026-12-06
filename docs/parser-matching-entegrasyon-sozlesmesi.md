# Parser Agent – Matching Agent Entegrasyon Sözleşmesi

| | |
|---|---|
| Belge durumu | **Taslak (GÖREV 6.0)** – Matching Agent kodlamasından önce gözden geçirilmeli |
| Parser sözleşmesi | v1.1 (`app/agents/parser/sozlesme.py`, `SOZLESME_SURUMU = "1.1"`) |
| Parser sürümleri | `transkript-0.2.9`, `ders-paketi-0.1.5` (çalışma dizinindeki, henüz commit edilmemiş kod) |
| Kapsam | Parser çıktısının Matching Agent'a hangi koşullarla ve hangi biçimde aktarılacağı |

Bu belgede iki tür bilgi var. Ayırt etmek için şu işaretler kullanılır:

- **[MEVCUT]** Kodda bugün bulunan yapı. Dosya ve alan adlarıyla verilmiştir.
- **[ÖNERİ]** Henüz kodda olmayan, bu belgenin önerdiği yapı. Uygulanmadan önce onaylanmalıdır.
- **[KARAR GEREKLİ]** Kod veya görev tanımı yanıt vermiyor; ekip kararı gerekiyor. Belge burada varsayım yapmaz.

---

## 0. Mevcut durum özeti [MEVCUT]

- Parser bağımsız bir Python modülüdür: `app.agents.parser.ayristir(ParserGirdisi) -> TranskriptCiktisi | DersPaketiCiktisi`.
- Parser **henüz API'ye veya veritabanına bağlı değildir**. `app/routers/*` Parser'ı çağırmaz. Parser çıktısını saklayan bir tablo da yoktur.
- Öğrencinin dilekçedeki ders eşleştirmeleri `petition_courses` tablosunda (`PetitionCourse`) tutulur. Bu veriyi öğrenci elle girer; Parser'dan gelmez.
- Öğretim elemanı değerlendirmesi (`PUT /petitions/{id}/degerlendirme`) ders bazında `karar` ve `gerekce` kaydeder. Parser çıktısının doğrulanması veya düzeltilmesi için bir yapı yoktur.
- Matching Agent ve Policy Agent için kod yoktur.

---

## 1. Parser'dan alınacak alanlar ve veri tipleri [MEVCUT]

Tip ve sınırlar `sozlesme.py` içindeki Pydantic modellerinden alınmıştır. Bütün modeller `extra="forbid"` kullanır. JSON için `sozlesme_json()` kullanılır; `not_` alanı JSON'da `not` adıyla görünür.

### 1.1 Ortak çıktı alanları (`_CiktiOrtak`)

| Alan | Tip | Açıklama |
|---|---|---|
| `sozlesme_surumu` | `"1.1"` | Sabit |
| `parser_surumu` | `str` | Örn. `transkript-0.2.9`. Ayrıştırmanın tekrarlanabilirliği için saklanmalı. |
| `ayrisma_durumu` | `tamamlandi` \| `kismi` \| `basarisiz` | `tamamlandi`: ders var, uyarı yok. `kismi`: ders var, en az bir uyarı var. `basarisiz`: ders yok, `hata_kodu` dolu. |
| `hata_kodu` | `HataKodu` \| null | Yalnızca `basarisiz` durumunda dolu |
| `uyarilar` | `List[Uyari]` | Bkz. §5 |
| `kurum`, `bolum` | `str` \| null | Belgeyi veren kurum ve bölüm |
| `kurum_kaniti`, `bolum_kaniti` | `Kanit` \| null | |

`Uyari` alanları: `kod: UyariKodu`, `mesaj: str`, `ders_kodu: str|null`, `alan: str|null`, `sayfa: int|null`. Uyarının **seviyesi JSON'da yoktur**; `sozlesme.uyari_seviyesi(kod)` ile kod tarafında sorgulanır (bkz. §5).

`Kanit` alanları: `sayfa: int (≥1)`, `metin: str (1–300 karakter)`. Kaynak metin kişisel veri içeriyorsa kanıt `null` olur.

### 1.2 Transkript çıktısı (`TranskriptCiktisi`)

| Alan | Tip | Kural |
|---|---|---|
| `mevcut_agno` | `float` 0–4 \| null | Yalnızca 4'lük ölçek. 100'lük ortalama dönüştürülmez (`agno_100luk` uyarısı). |
| `agno_kaniti` | `Kanit` \| null | |
| `dersler` | `List[TranskriptDersi]` | |

`TranskriptDersi` alanları:

| Alan | Tip | Kural |
|---|---|---|
| `ders_kodu` | `str` ≤30 \| null | Normalleştirilmiş kod. `ders_kodu` ve `ders_adi` aynı anda null olamaz. |
| `ders_adi` | `str` ≤300 \| null | |
| `yerel_kredi` | `int` 0–30 \| null | Ondalıklı değer kabul edilmez: null olur ve `ondalikli_kredi` uyarısı eklenir. "4,0" → 4 olarak okunur. |
| `akts` | `float` 0–60 \| null | Sözleşmede "isteğe bağlı; hesaplamada kullanılmaz" diye tanımlıdır. |
| `not` | `str` ≤10 \| null | **Belgedeki not, olduğu gibi.** Harf notu doğrulanmaz veya dönüştürülmez (bkz. §4.4). |
| `donem` | `str` ≤60 \| null | Belgedeki yazım ("2023-2024 Güz", "Semester 1", "1"). Normalleştirilmez. |
| `kanit` | `Kanit` \| null | Dersin okunduğu satır |
| `guven_skoru` | `float` 0–1 | Bkz. §1.4 |

### 1.3 Ders bilgi paketi çıktısı (`DersPaketiCiktisi`)

`DersPaketiDersi` alanları:

| Alan | Tip | Kural |
|---|---|---|
| `ders_kodu`, `ders_adi` | `str` \| null | Transkriptteki kuralla aynı |
| `yerel_kredi` | `int` 0–30 \| null | "Kredi" veya "T+U+K" değerinden okunur |
| `akts` | `float` \| null | Hesaplamada kullanılmaz |
| `ders_aciklamasi` | `str` \| null | Yalnızca "Dersin Amacı" bulunduysa açıklama oradan alınır ve `aciklama_amactan_alindi` uyarısı eklenir. |
| `haftalik_konular` | `List[str]` (≥1) \| null | Bulunamazsa boş liste değil null |
| `ogrenme_ciktilari` | `List[str]` (≥1) \| null | Aynı kural |
| `alan_kanitlari` | `AlanKanitlari` | Her alan için `List[Kanit]` \| null. Bir alan birden fazla sayfaya yayılabilir. |
| `guven_skoru` | `float` 0–1 | |

Ders paketinde **`not` ve `donem` alanları yoktur.**

### 1.4 Güven skoru [MEVCUT]

`guven_skoru = yontem_puani × bulunan_alan / beklenen_alan` (2 basamağa yuvarlanır; `ortak.guven_skoru`).

- **Yöntem puanı:**
  - tablo: 0,95;
  - etiketli alan: 0,90;
  - metin satırı: 0,75.
- **Beklenen alanlar:**
  - Transkriptte 4 alan: `ders_kodu`, `ders_adi`, `yerel_kredi`, `not`.
  - Ders paketinde 6 alan: `ders_kodu`, `ders_adi`, `yerel_kredi`, `ders_aciklamasi`, `haftalik_konular`, `ogrenme_ciktilari`.

Güven skoru bir **ayrıştırma kalitesi göstergesidir**. Ders benzerliği değildir ve Matching sonucuna ağırlık olarak katılmamalıdır. **[KARAR GEREKLİ]** Matching'in güven skorunu yalnızca öğretim elemanına gösterim için mi kullanacağı, yoksa bir eşik (örn. "0,5 altı manuel inceleme") mi uygulayacağı belirlenmeli.

---

## 2. Matching'e aktarılacak nihai veri yapısı [ÖNERİ]

> Bu bölümdeki yapıların **hiçbiri kodda yoktur.** Pydantic modeli olarak `app/agents/matching/` altında, Matching kodlamasıyla birlikte yazılması önerilir. Yeni veritabanı tabloları gerekiyorsa Alembic migration ile eklenmelidir; mevcut tablolar değiştirilmez.

### 2.1 İlke

Matching Agent **Parser çıktısını doğrudan okumaz.** Yalnızca öğretim elemanının onayladığı **doğrulanmış görünümü** okur:

```
doğrulanmış görünüm = ham Parser çıktısı (değişmez) + öğretim elemanı düzeltmeleri (ayrı kayıt)
```

### 2.2 `MatchingGirdisi` (öneri)

```text
MatchingGirdisi
  girdi_surumu: "1.0"
  petition_id: int
  kaynak_kurum: str | null             # transkript.kurum (doğrulanmış)
  kaynak_bolum: str | null
  mevcut_agno: float | null            # Matching kullanmaz; Policy için taşınır (bkz. §7)
  kaynak_dersler: List[KaynakDers]
  hedef_dersler: List[HedefDers]       # [KARAR GEREKLİ] kaynağı yok, bkz. §2.4
  kaynak_belgeler: List[KaynakBelge]   # izlenebilirlik
```

```text
KaynakDers
  ders_kodu: str | null                # ≤30
  ders_adi: str | null                 # ≤300; ders_kodu ile birlikte null olamaz
  yerel_kredi: int | null              # 0–30; null = bilinmiyor (tahmin yok)
  not: str | null                      # belgedeki not, aynen
  donem: str | null
  ders_aciklamasi: str | null          # ders paketinden; eşleşen paket yoksa null
  haftalik_konular: List[str] | null
  ogrenme_ciktilari: List[str] | null
  alan_kaynaklari: Dict[alan, "parser" | "ogretim_elemani"]   # her alanın değeri nereden geldi
  kanitlar: Dict[alan, List[Kanit]]    # Parser kanıtları; düzeltilen alanda düzeltme kaydına referans
  acik_uyarilar: List[UyariKodu]       # onayda kapatılmamış, bilgi amaçlı uyarılar (bkz. §5)
  transkript_ders_ref: (belge_id, ders_sirasi)          # ham çıktıdaki konum
  ders_paketi_ref: (belge_id, ders_sirasi) | null
```

```text
KaynakBelge
  belge_id: int                        # documents.id
  belge_turu: "transkript" | "ders_bilgi_paketi"
  parser_surumu: str
  sozlesme_surumu: "1.1"
  ayrisma_durumu: AyrismaDurumu
```

**`KaynakDers` içinde `akts` yoktur** (bkz. §6). Parser'ın `guven_skoru` değeri de Matching girdisine konmaz; gösterim için ham çıktıdan okunur.

### 2.3 Transkript dersi ile ders paketi dersinin birleştirilmesi

Bir kaynak dersin notu ve dönemi transkriptten, içeriği (açıklama, konular, çıktılar) ders paketinden gelir. Kodda iki belge arasında bağlantı kuran bir mekanizma yoktur.

- **[ÖNERİ]** Birleştirme anahtarı, normalleştirilmiş `ders_kodu` (aynı kod, aynı kaynak kurum) olsun. Kodu olmayan derste otomatik birleştirme yapılmasın; öğretim elemanı eşleştirsin.
- **[KARAR GEREKLİ]** Kredi iki belgede farklıysa hangisinin geçerli olacağı belirlenmeli. Belge, çelişkinin onay ekranında gösterilmesini ve öğretim elemanının birini seçmesini önerir; otomatik seçim yapılmamalı.

### 2.4 Hedef (KSÜ) dersler – kaynak yok

Matching, kaynak dersi bir hedef dersle karşılaştırır. Bugün hedef ders hakkında kodda yalnızca öğrencinin dilekçeye yazdığı iki alan vardır: `petition_courses.hedef_ders_kodu` ve `hedef_ders_adi`.

- Hedef dersin yerel kredisi, açıklaması, haftalık konuları ve öğrenme çıktıları **hiçbir tabloda veya modülde yoktur.**
- **[KARAR GEREKLİ]** Hedef ders içeriğinin kaynağı belirlenmeli. Seçenekler: KSÜ ders kataloğu tablosu, KSÜ ders paketlerinin Parser'dan geçirilmesi, ya da yalnızca ad ve koda dayalı eşleştirme. Bu karar verilmeden `HedefDers` yapısı tanımlanamaz. Bu belge yapıyı uydurmaz.

### 2.5 Dilekçedeki öğrenci girişi (`petition_courses`) ile ilişki

Öğrenci dilekçede kaynak dersleri elle girer (`kaynak_ders_kodu`, `kaynak_ders_adi`, `kaynak_akts`, `kaynak_not`).

- **[ÖNERİ]** Matching için kaynak ders verisinin esası Parser'dan gelen ve onaylanan veridir; öğrenci girişi esas alınmaz. Öğrenci girişi ile doğrulanmış veri arasındaki farklar (kod, ad, not) onay ekranında gösterilmeli.
- **[KARAR GEREKLİ]**
  - Öğrencinin girdiği ders transkriptte bulunamazsa ne olacağı belirlenmeli.
  - Transkriptte olup dilekçede olmayan dersin Matching'e girip girmeyeceği belirlenmeli.

---

## 3. Öğretim elemanı onay koşulları [ÖNERİ]

### 3.1 Değişmezlik ve ayrı düzeltme kaydı

1. **Ham Parser çıktısı değişmez saklanır.** `sozlesme_json()` çıktısı tam olarak, `belge_id`, `parser_surumu` ve ayrıştırma zamanıyla birlikte saklanır. Kayıt güncellenmez; yeniden ayrıştırma yeni bir kayıt oluşturur.
2. **Düzeltmeler ayrı kayıttır.** Her düzeltme şunları içerir:
   - hangi ham çıktı ve hangi ders (sıra) düzeltildi;
   - hangi alan (`ders_kodu`, `ders_adi`, `yerel_kredi`, `not`, `donem`, içerik alanları);
   - Parser değeri ve yeni değer;
   - düzelten kullanıcı (`users.id`, rol `hoca`) ve tarih;
   - isteğe bağlı gerekçe.
3. **Yeni değerler Parser sözleşmesinin kurallarına uymalıdır.** Örneğin `yerel_kredi` 0–30 arası tam sayı olmalı ve kişisel veri içermemelidir.
4. **Öğretim elemanı ders ekleyebilir ve dersi "ders değil" olarak işaretleyebilir.** Örneğin `ders_satiri_atlandi` uyarısındaki bir satırı elle girebilir. Bu da ayrı kayıttır; `alan_kaynaklari = "ogretim_elemani"` olur.

**[KARAR GEREKLİ]** Bu kayıtlar için veritabanı tasarımı (tablo adları, JSON sütunu veya alan bazında satır) Matching kodlamasından önce kararlaştırılmalı. Mevcut tablolar değiştirilmeden yeni tablolarla yapılması önerilir.

### 3.2 Onay

- Onay **dilekçe bazındadır** ve kaynak belgelerin her biri (transkript, ders paketleri) için ayrı ayrı verilir.
- Onayı `hoca` rolündeki kullanıcı verir. Onay kaydı şunları içerir: onaylayan kullanıcı, tarih, onaylanan ham çıktı kaydı ve düzeltmelerin o anki listesi.
- Onaydan sonra düzeltme yapılırsa onay düşer ve yeniden onay gerekir.

### 3.3 Onaysız verinin Matching'e aktarılmasının engellenmesi

`MatchingGirdisi` yalnızca şu koşullar sağlandığında oluşturulur. Bu kontrol Matching'in giriş noktasında yapılmalıdır; çağıran tarafa bırakılmamalıdır.

| # | Koşul | Sağlanmazsa |
|---|---|---|
| K1 | Dilekçenin transkripti için geçerli bir onay kaydı var | Girdi oluşturulmaz |
| K2 | Onaylanan ham çıktının `ayrisma_durumu` ≠ `basarisiz` | Girdi oluşturulmaz (öğretim elemanı dersleri elle girmediyse) |
| K3 | Her kaynak derste `ders_kodu` veya `ders_adi` dolu | Bu ders girdiye konmaz |
| K4 | Engelleyici uyarıların her biri öğretim elemanınca kapatılmış (§5) | Girdi oluşturulmaz |
| K5 | Onaydan sonra düzeltme yapılmamış | Girdi oluşturulmaz; yeniden onay gerekir |

**[KARAR GEREKLİ]** Ders paketi onayı zorunlu mu? Ders paketi olmadan (yalnızca kod, ad ve krediyle) Matching yapılabilir mi? Belge bunu açık bırakıyor. Yapılabilirse ilgili `KaynakDers` içerik alanları null olur.

---

## 4. Eksik ve belirsiz alanların davranışı

Genel kural [MEVCUT, Parser sözleşmesi]: bulunamayan veya güvenilir biçimde çıkarılamayan alan **null'dır; tahmin edilmez.** Matching de null alanı tahminle doldurmamalıdır [ÖNERİ].

| Durum | Parser bugün ne yapıyor [MEVCUT] | Matching'de önerilen davranış [ÖNERİ] |
|---|---|---|
| **4.1 Eksik ders kodu** | `ders_kodu = null` + `ders_kodu_bulunamadi`; ders adıyla korunur | Ders onayda kod girilmeden de Matching'e girebilir; eşleştirme ad ve içerikle yapılır. Transkript–paket birleştirmesi otomatik yapılmaz (§2.3). |
| **4.2 Eksik ders adı** | `ders_adi = null` + `ders_adi_bulunamadi`; kodla korunur | Ad olmadan içerik karşılaştırması yapılamaz. Öğretim elemanı adı girmeli. **[KARAR GEREKLİ]** Ad yoksa ders girdiden çıkarılsın mı, yalnızca kodla mı karşılaştırılsın? |
| **4.3 Eksik yerel kredi** | `yerel_kredi = null` + `yerel_kredi_bulunamadi` veya `ondalikli_kredi` | Kredi karşılaştırması "yapılamadı" olarak işaretlenir. Kredi AKTS'den türetilmez, 0 sayılmaz, tahmin edilmez. |
| **4.4 Bilinmeyen harf notu** | Not belgedeki gibi saklanır ("XY", "BA+", "BB-"). Bilinen/bilinmeyen ayrımı **çıktıda yoktur**, ayrı bir uyarı kodu da yoktur. Sayısal not ("85") metin satırında okunmaz, tabloda okunur. | Matching notu yorumlamaz; değeri olduğu gibi taşır. Notun geçer olup olmadığı Matching'in değil Policy'nin işidir (§7). **[KARAR GEREKLİ]** Geçerli not listesi ve 100'lük not dönüşümü Policy kurallarında tanımlanmalı. |
| **4.5 Eksik AGNO** | `mevcut_agno = null` + `agno_bulunamadi`, `agno_belirsiz` veya `agno_100luk` | Matching AGNO kullanmaz. Değer Policy için taşınır. |
| **4.6 Eksik dönem** | `donem = null`; hiçbir derste yoksa `donem_bulunamadi` | Matching dönem kullanmaz; yalnızca gösterim ve izlenebilirlik içindir. |
| **4.7 Atlanan ders satırı** | `ders_satiri_atlandi` (seviye `eksik`) | Engelleyici (§5) |
| **4.8 Kredi sütunu belirsiz** | `kredi_sutunu_belirsiz` (seviye `eksik`): ders düzeyinde (`ders_kodu` dolu) veya belge düzeyinde | Engelleyici (§5) |

---

## 5. Uyarı kodlarının ele alınması

### 5.1 Uyarı seviyeleri – mevcut durum [MEVCUT]

`UyariSeviyesi` iki değer alır: `bilgi` ve `eksik`. Seviye **JSON'a yazılmaz**; `sozlesme.py` yorumuna göre v1.2'de `Uyari.seviye` alanı olacaktır. Bugün seviyesi tanımlı kodlar (`UYARI_SEVIYELERI`):

- `agno_bulunamadi`, `agno_belirsiz`, `agno_100luk`: `eksik`
- `ders_satiri_atlandi`: `eksik`
- `kredi_sutunu_belirsiz`: `eksik`

Diğer bütün kodlar için `uyari_seviyesi()` **`None` döner.** Seviyeleri henüz belirlenmemiştir.

### 5.2 Matching için önerilen işlem sınıfı [ÖNERİ]

Aşağıdaki "işlem sınıfı" Parser'daki seviyeden **ayrı bir kavramdır.** Onay akışının uyarıyla ne yapacağını belirler. Parser sözleşmesine eklenmesi önerilmez; onay ve Matching tarafında tutulur.

| Uyarı kodu | Kapsam | İşlem sınıfı | Gerekçe |
|---|---|---|---|
| `ders_satiri_atlandi` | Satır | **Engelleyici** | Belgedeki bir ders çıktıda yok. Öğretim elemanı dersi elle girmeli veya "ders değil" diye kapatmalı. |
| `kredi_sutunu_belirsiz` | Belge / ders | **Engelleyici** | Kredi değerleri güvenilir değil veya okunmamış. İlgili derslerin kredisi onaylanmalı ya da "bilinmiyor" diye kapatılmalı. |
| `yerel_kredi_bulunamadi`, `ondalikli_kredi` | Ders | **Onayda gösterilir** | Kredi null. Öğretim elemanı girebilir; girmezse §4.3 uygulanır. |
| `ders_kodu_bulunamadi`, `ders_adi_bulunamadi` | Ders | Onayda gösterilir | §4.1, §4.2 |
| `not_bulunamadi` | Ders | Onayda gösterilir | Matching'i etkilemez; Policy'yi etkiler |
| `yalnizca_akts` | Belge | **Engelleyici** | Belgede yerel kredi yok. AKTS'den kredi türetilmez; öğretim elemanı karar vermeli. |
| `kisisel_veri_ayiklandi` | Alan / ders | Onayda gösterilir | Alan null yapıldı. Değer hiçbir yere taşınmaz; öğretim elemanı gerekirse alanı PDF'e bakarak girer. |
| `agno_bulunamadi`, `agno_belirsiz`, `agno_100luk` | Belge | Bilgi (Matching için) | Matching AGNO kullanmaz; Policy'yi ilgilendirir |
| `kurum_bulunamadi`, `bolum_bulunamadi`, `donem_bulunamadi` | Belge | Bilgi | |
| `goruntu_tabanli_sayfa` | Sayfa | **Engelleyici** | Sayfa okunmadı (OCR yok); üzerindeki dersler eksik olabilir |
| `ders_aciklamasi_bulunamadi`, `aciklama_amactan_alindi`, `haftalik_konular_bulunamadi`, `ogrenme_ciktilari_bulunamadi` | Ders paketi dersi | Onayda gösterilir | İçerik karşılaştırması kısıtlı yapılır |

**[KARAR GEREKLİ]** Engelleyici sınıfı yukarıda öneri olarak verildi. Kesinleşmesi için ekip onayı gerekiyor. Bu sınıfların ileride Parser v1.2 `seviye` alanıyla nasıl ilişkilendirileceği de belirlenmeli.

### 5.3 Uyarı mesajlarının kullanımı [MEVCUT + ÖNERİ]

- Parser uyarı mesajları satırın ham metnini ve kişisel veriyi içermez. Merkezi son kontrol, şüpheli mesajı genel bir mesajla değiştirir.
- Matching ve onay ekranı uyarıları **`kod`, `ders_kodu`, `alan` ve `sayfa`** üzerinden işlemelidir. `mesaj` metnini ayrıştırarak karar vermemelidir; mesaj yalnızca insana gösterim içindir.
- `ders_satiri_atlandi` ve belge düzeyindeki `kredi_sutunu_belirsiz` mesajlarında satır sırası metin olarak yer alır (örn. "1. sayfanın 8. satırı"). Satır sırası **ayrı bir alan değildir** [MEVCUT].

---

## 6. AKTS ve yerel kredi ayrımı

| Kural | Kaynak |
|---|---|
| Matching'de kredi karşılaştırması yalnızca `yerel_kredi` ile yapılır. | Görev tanımı; sözleşme: "AKTS isteğe bağlıdır ve hiçbir hesaplamada kullanılmaz" [MEVCUT] |
| `akts` Matching girdisine konmaz. | [ÖNERİ] (§2.2) |
| Yerel kredi tam sayıdır (0–30). Ondalıklı kredi null olur ve `ondalikli_kredi` uyarısı eklenir; "4,0" gibi tam değerli yazım 4 kabul edilir. | [MEVCUT] `ortak.kredi_oku` |
| Eksik veya belirsiz kredi tahmin edilmez. AKTS'den, T+U'dan veya başka bir dersten türetilmez. | [MEVCUT] Parser kuralı; Matching için [ÖNERİ] |
| Yalnızca AKTS içeren belgede yerel kredi null kalır ve `yalnizca_akts` uyarısı eklenir. | [MEVCUT] |
| Metin başlığındaki "AKTS Kredi" ifadesi, başlıkta başka kredi sütunu yoksa iki ayrı sütun (AKTS, Kredi) olarak okunur. "AKTS Kredisi" ve "ECTS Credits" tek AKTS sütunudur. | [MEVCUT] G5.6 |

**Uyuşmazlık [MEVCUT]:** Dilekçe tablosunda kaynak ders için **`kaynak_akts` sütunu var, yerel kredi sütunu yok** (`PetitionCourse.kaynak_akts`, `PetitionCourseBase.kaynak_akts`). Bu, "yerel kredi kullanılır, AKTS kullanılmaz" kuralıyla çelişir. **[KARAR GEREKLİ]** Matching'in krediyi bu tablodan okuması mümkün değildir. Kredi doğrulanmış Parser görünümünden (§2) alınmalıdır. Tabloya yerel kredi sütunu eklenip eklenmeyeceği ayrı bir karardır; bu görevde tablolar değiştirilmemiştir.

---

## 7. Parser ile Matching arasındaki sorumluluk sınırları

| Konu | Parser Agent | Onay akışı (öğretim elemanı) | Matching Agent | Policy Agent / karar |
|---|---|---|---|---|
| PDF okuma, alan çıkarma | ✔ | | | |
| Kanıt (sayfa + metin) | ✔ | | taşır | |
| Kişisel veri ayıklama | ✔ (çıktıda kişisel veri yok) | düzeltmede kişisel veri girilmez | kişisel veri almaz, üretmez | |
| Eksik/belirsiz alanı işaretleme | ✔ (null + uyarı) | kapatır veya düzeltir | null'ı tahminle doldurmaz | |
| Alan düzeltme ve onay | ✘ | ✔ | ✘ | |
| Transkript ↔ ders paketi birleştirme | ✘ | belirsiz durumda ✔ | ✔ (kod eşitliğiyle, §2.3) | |
| Kaynak ↔ hedef ders benzerliği | ✘ | | ✔ | |
| Kredi karşılaştırması (yerel kredi) | ✘ (yalnızca okur) | | ✔ (karşılaştırma sonucunu raporlar) | eşik/kural |
| Notun geçerliliği, harf notu yorumu | ✘ (aynen taşır) | | ✘ | ✔ [KARAR GEREKLİ] |
| AGNO kullanımı | ✘ (okur) | | ✘ | ✔ [KARAR GEREKLİ] |
| Uygun / uygun değil kararı | ✘ | ✔ (`PUT /petitions/{id}/degerlendirme`) | ✘ (öneri üretir, karar vermez) | öneri |

Sınır kuralları:

- **Parser** eşleştirme yapmaz, benzerlik hesaplamaz, kabul veya ret önerisi üretmez (`app/agents/parser/__init__.py` modül açıklaması) [MEVCUT].
- **Matching** ham Parser çıktısını okumaz, değiştirmez ve yeniden ayrıştırma tetiklemez. Girdisi yalnızca onaylı `MatchingGirdisi`dir [ÖNERİ].
- **Matching** `petition_courses.karar` alanına yazmaz. Nihai karar öğretim elemanının değerlendirme endpoint'iyle verilir [ÖNERİ; mevcut endpoint davranışıyla uyumlu].
- **Matching** Parser sözleşme sürümünü (`sozlesme_surumu = "1.1"`) kontrol etmeli. Bilinmeyen sürümde girdi oluşturulmamalı [ÖNERİ].

---

## 8. Mevcut kodla uyuşmayan veya kodda karşılığı olmayan noktalar

| # | Konu | Durum |
|---|---|---|
| U1 | Parser API'ye ve veritabanına bağlı değil | Parser'ı çağıran endpoint, servis ve tablo yok |
| U2 | Ham Parser çıktısının saklanması | Tablo yok |
| U3 | Öğretim elemanı düzeltme ve onay kaydı | Yapı yok. Mevcut değerlendirme yalnızca ders kararı (`karar`, `gerekce`) tutar. |
| U4 | `petition_courses` içinde yerel kredi | Yok; yalnızca `kaynak_akts` var (§6) |
| U5 | Hedef (KSÜ) ders içeriği ve kredisi | Yok; yalnızca `hedef_ders_kodu`, `hedef_ders_adi` var (§2.4) |
| U6 | Transkript dersi ↔ ders paketi dersi ↔ dilekçe dersi bağlantısı | Yok (§2.3, §2.5) |
| U7 | Uyarı seviyesi | JSON'da yok; yalnızca 5 kod için tanımlı (§5.1) |
| U8 | Bilinmeyen harf notu ayrımı | Çıktıda ayrım ve uyarı kodu yok (§4.4) |
| U9 | Belge türü adları | Veritabanında `DosyaTurEnum.ders_icerigi`, API'de `ders_icerikleri`; bu ikisinin eşlemesi `app/core/etiketler.py` içinde var. Parser'da tür `BelgeTuru.ders_bilgi_paketi`; veritabanı türü ile Parser türü arasındaki eşleme kodda tanımlı değil. |
| U10 | Ad uzunluğu | Parser `ders_adi` ≤300; `petition_courses.kaynak_ders_adi` `String(200)`. Parser'dan dilekçe tablosuna aktarılırsa kesilme riski var. |
| U11 | `ParserGirdisi.belge_id` | İsteğe bağlı; `documents.id` ile bağlantı zorunlu değil. Onay ve izlenebilirlik için zorunlu hale gelmesi gerekebilir [KARAR GEREKLİ]. |
| U12 | Satır sırası | Yalnızca uyarı mesajı metninde var; ayrı bir alan değil (§5.3) |

---

## 9. Karar gerektiren konuların listesi

1. Hedef (KSÜ) ders içeriğinin ve kredisinin kaynağı (§2.4, U5).
2. Ham çıktı, düzeltme ve onay için veritabanı tasarımı (§3.1, U2, U3).
3. Ders paketi onayı zorunlu mu (§3.3)?
4. Transkript ve ders paketi kredi çelişkisinin çözümü (§2.3).
5. Dilekçe dersleri ile transkript dersleri arasındaki farkların ele alınması (§2.5).
6. Engelleyici uyarı sınıfının kesinleştirilmesi (§5.2).
7. Güven skorunun Matching'de kullanımı (§1.4).
8. Adı olmayan dersin Matching'e girip girmeyeceği (§4.2).
9. Geçerli not listesi, sayısal not ve AGNO kurallarının Policy'de tanımlanması (§4.4, §4.5).
10. `petition_courses` tablosuna yerel kredi eklenip eklenmeyeceği (§6, U4).
