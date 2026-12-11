# Matching Agent Giriş/Çıkış Sözleşmesi

| | |
|---|---|
| Belge sürümü | **v0.4.9** (11 Aralık): Kaynak ders paketi kuralı (U34–U38, Meryem kararı): içerik yalnızca kaynak paketin güncel sürümündeki başarılı ve onaylı analizden alınır, kaynak paket Matching'i hiçbir zaman durdurmaz; geçerlilik koşulu (f) ve iki yeni geçersizlik nedeni (`kaynak_paket_surumu_degisti`, `kaynak_paket_analizi_degisti`); `matching_runs.kaynak_paket_belge_surumu_id` önerisi (§6.2); servis testleri T80–T88 (§8.10, Miray); belge türü adları (M3, M13). **Matching algoritması ve çıktı şeması değişmedi; kod durumu: Matching v0.3 (`matching-0.3.0`) bu sürüme uygundur.** Geçerlilik ve seçim kuralı Miray'ın servisinde, girdi hazırlama Meryem'in API'sinde uygulanacak. v0.4.8: Matching v0.3 koduyla uyum: §5 şema örneği güncellendi; U24 (boş içerik uyarılarda da yok sayılır), U25 (bileşen içinde önce kaynak), U27 (kodlayıcı hata mesajı) eklemeleri; U33 (ΔK ≤ −2 çiftlerde içerik); U32'de Miray teyidi. **Kod durumu: Matching v0.3 (`matching-0.3.0`, commit `f16c88d`) bu sürüme uygundur.** v0.4.7: İçerik modeli (M23; A3 kapandı): `turkish-e5-large`, sabit yapılandırma ve kodlayıcı arayüzü (§3.2), `icerik_modeli_yok` uyarısı, çıktı şema sürümü 1.1, U23–U32 (§10.6), T64–T79 (§8.9), içerik modeli ölçümü (§7.5). **Kod durumu: Matching v0.2 bu sürümün §3.2 ve §10.6 dışındaki kısımlarına uygundur; Matching v0.3 (`matching-0.3.0`) bekleniyor.** v0.4.6: Matching v0.2 koduyla uyum: numaralar sayı olarak karşılaştırılır, roma rakamı yalnızca I–IV, M20 kredi hesaplanamasa da uygulanır, §4.2 sıra düzeltmesi, ı/i ve "Seçmeli I / II" notları, nihai test bölümü ölçümü (§7.4). **Kod durumu: Matching v0.2 (`matching-0.2.0`) bu sürüme uygundur.** v0.4.5: Miray'ın Matching veritabanı taslağı v1 ile uyum: belge kümesi koşulu (e), tür başına tek belge (M22), `girdi_ciftleri` anahtar adları, `baslatan_id` boş olabilir. v0.4.4: ders adı yöntemi ve numaralı ders kontrolü (M20–M21), veritabanı kararları (§6). |
| Matching çıktı şema sürümü | `MATCHING_SOZLESME_SURUMU = "1.1"` (Matching v0.3 ile; v0.1–v0.2'de `"1.0"`; `app/agents/matching/sozlesme.py`) |
| Sürüm adları | Üç ayrı sürüm vardır: (1) bu belgenin **belge sürümü** (v0.4.x); (2) Matching çıktı JSON'unun **şema sürümü** (`MATCHING_SOZLESME_SURUMU`, veritabanında `matching_runs.sozlesme_surumu`); (3) ayrı bir belge olan **Parser–Matching Entegrasyon Sözleşmesi** (v1.1). Kodun sürümü ayrıca `MATCHING_SURUMU`dur (örn. `matching-0.3.0`). |
| Dayandığı belgeler | İkinci Prototip Görev Bilgilendirmesi; Parser–Matching Entegrasyon Sözleşmesi v1.1 |
| Sorumlu | Aslı (Matching Agent) |

İşaretler Parser–Matching sözleşmesindekiyle aynıdır:

- **[KARARLAŞTIRILDI]** Ekip kararı var; henüz kodda yok.
- **[ÖNERİ]** Bu belgenin önerdiği yapı; uygulanmadan önce onaylanmalı.
- **[KARAR GEREKLİ]** Ekip kararı gerekiyor; belge burada varsayım yapmaz.

Matching kodu `app/agents/matching/` altındadır. Matching v0.3 (`MATCHING_SURUMU = "matching-0.3.0"`, 10 Aralık 2026) bu sürüme uygundur. Gerçek kodlayıcı (model yükleme) API tarafındadır (Meryem).

---

## 0. Kesinleşen kararlar (6 Aralık 2026) [KARARLAŞTIRILDI]

| # | Konu | Karar |
|---|---|---|
| M1 | Öneriyi kim üretir | **Matching** kabul, ret ve belirsiz eşleşme önerisini üretir; ders adı, içerik ve yerel kredi kurallarını uygular. **Policy** Matching sonuçlarını akademik intibak kuralları açısından değerlendirir. Nihai karar öğretim elemanınındır. |
| M2 | ΔK yönü | **ΔK = kaynak dersin yerel kredisi − KSÜ hedef dersinin yerel kredisi** |
| M3 | Ders paketi | KSÜ hedef ders paketi **zorunludur**. Kaynak üniversitenin ders paketi ilk prototipte **zorunlu değildir**; yoksa Matching yalnızca ders adı ve yerel krediyle çalışır ve içerik karşılaştırmasının yapılamadığını sonuçta belirtir. **11 Aralık:** Kaynak paket yüklenmiş olsa bile içerik yalnızca güncel sürümündeki başarılı ve **onaylı** analizden alınır; değilse Matching yine çalışır, içerik karşılaştırılamadı olur (U34). Belge türleri: zorunlu `transkript` + `hedef_ders_icerigi` (frontend `hedef_ders_icerikleri`), isteğe bağlı `ders_icerigi` (frontend `ders_icerikleri`); zorunlu liste `parser_uygunluk.varsayilan_gerekli_turler()`'den gelir. |
| M4 | Adı olmayan ders | Otomatik değerlendirmeye **alınmaz**. Yalnızca ders koduyla değerlendirme yapılmaz. Manuel inceleme için raporlanır. |
| M5 | Parser güven skoru | Öğretim elemanına gösterilir; Matching benzerlik skorundan **ayrı** tutulur. Matching girdisine ve hesabına girmez. Sabit eşik yok. |
| M6 | Kredi uyuşmazlığı | Esas değer **transkriptteki** yerel kredidir. Ders paketindeki kredi farklıysa onay ekranında uyarı gösterilir; öğretim elemanı değeri kesinleştirir. Matching yalnızca **onaylanmış** yerel krediyi kullanır. |
| M7 | Skor türleri ve eşikler | **Ders adı benzerliği metin tabanlı** bir yöntemle hesaplanır; %50 ve %70 eşikleri **yalnızca bu skora** uygulanır. **Embedding yalnızca içerik** (açıklama, haftalık konular, öğrenme çıktıları) için kullanılır. Ham embedding skoru kabul/ret eşiği olarak kullanılmaz. Embedding kalibrasyonu ileride etiketli veriyle değerlendirilir. |
| M8 | İçerik benzerliğinin rolü | İçerik benzerliği **ayrı skor** olarak hesaplanır ve gerekçede gösterilir. Belirgin içerik uyuşmazlıkları **uyarı** olarak raporlanır. Kredi ve ad kurallarına içerik eşiği **eklenmez**; test sonuçlarına göre ileride eklenebilir. |
| M9 | Belirsiz sonucu | Öneri şu durumlarda **belirsiz** olur: en iyi skorun eşiğe çok yakın olması; yerel kredi eksik olduğu için ΔK'nin hesaplanamaması; ders adı veya içerik bilgisinin karşılaştırma için yetersiz olması (M17); ad eşiği geçildiği hâlde içerik benzerliğinin belirgin biçimde düşük olması (U14). Yakınlık toleransı sabit değildir; test verisiyle belirlenir. ("Birbirine yakın hedef adaylar" koşulu M14 ile geçersizleşti; aday araması yapılmıyor.) |
| M10 | Bire bir eşleştirme | Bir kaynak ders en fazla bir hedefe, bir hedef ders en fazla bir kaynak derse karşılık gelir. Öğrenci çiftleri dilekçede zaten bire bir seçer (M14). Birden fazla kaynak dersin bir hedefi birlikte karşılaması sonraki aşamaya bırakılmıştır. |
| M11 | Test seti | Gerçek intibak değerlendirmelerinden oluşturulur. Örneklerin toplanması ve anonimleştirilmesini Aslı koordine eder; etiketleri (kabul / ret / belirsiz) öğretim elemanı veya akademik uzman doğrular; Matching test formatına dönüştürme, model karşılaştırması ve performans ölçümü Matching geliştirmesinin parçasıdır. Ayar ve nihai test verisi **ayrı** tutulur (§7). |
| M12 | Veritabanı geçişi ve yerel kredi | Alembic kurulacak (önce altyapı ve baseline, sonra yedek/kopya/şema kontrolleri, sonra yeni tablolar). Veritabanı sıfırlanmaz; değişiklikler `alembic upgrade head` ile gelir. **`petition_courses` tablosuna yerel kredi sütunu eklenmeyecek** (Parser–Matching sözleşmesi v1.1'deki U4 kararı değişti). Matching yerel krediyi yalnızca onaylanmış Parser verisinden alır. |
| M13 | Hedef dersler ve tablolar | **Ayrı bir KSÜ ders kataloğu tablosu yoktur.** Öğrenci, saydırmak istediği KSÜ derslerinin bilgi paketini **"hedef ders içeriği"** türüyle (`hedef_ders_icerikleri`) yükler. Parser dersleri bu PDF'ten çıkarır; hedef ders bilgisi Parser'ın analiz, ham çıktı, düzeltme ve onay tablolarından geçer. Matching tablolarını (model ve migration) **Miray** kurar; Matching tarafı alanları bu sözleşmede tanımlar (§6). |
| M14 | **Değerlendirilecek çiftler** | Matching hedef dersler arasında **arama yapmaz**. Yalnızca öğrencinin dilekçede seçtiği kaynak → hedef çiftlerini (`petition_courses`) değerlendirir. Ders **bilgileri** (ad, kredi, içerik) yine onaylı Parser verisinden gelir; dilekçeden yalnızca **hangi derslerin eşleneceği** alınır. |
| M15 | Çiftin Parser dersleriyle eşlenmesi | Dilekçedeki kaynak ders kodu onaylı transkriptte (ve varsa kaynak ders paketinde), hedef ders kodu onaylı hedef pakette **normalleştirilmiş ders koduyla** aranır. Bulunamazsa çift değerlendirilmez; `kaynak_transkriptte_yok` veya `hedef_pakette_yok` nedeniyle **manuel incelemeye** gider. Ada göre arama yapılmaz. |
| M16 | Dilekçede olmayan dersler | Transkriptte olup dilekçede yer almayan derslere **dokunulmaz**; Matching çıktısında yer almazlar. |
| M17 | Genel adlı dersler | Adı "seçmeli", "proje", "staj" gibi genel ifadelerden oluşan çiftlerde ad benzerliği yanıltıcıdır. Bu çiftler **belirsiz** olur (`genel_ders_adi`). İfade listesi test setiyle genişletilir. |
| M20 | **Numaralı ders kontrolü** (9 Aralık, Meryem onayı) | Normalleştirilmiş iki adın ikisi de bir numarayla bitiyor ve numaralar farklıysa (I/II, 1/2) öneri `kabul` olamaz; `belirsiz` olur ve neden olarak `ders_numarasi_farkli` yazılır. Numaralar sayı olarak karşılaştırılır ("01" = "1"); gerekçede "Ders numaraları farklı (1 / 2)" biçiminde yazılır. Kontrol ad benzerliği yönteminden bağımsızdır ve kredi hesaplanamasa da (`kaynak_kredi_yok` ile birlikte) uygulanır. Bu bir akademik ret değildir: otomatik kabulü engeller, kararı öğretim elemanına bırakır. Adlardan yalnızca biri numara taşıyorsa (örn. "Görsel Programlama I" → "Görsel Programlama") kontrol uygulanmaz. ΔK ≤ −2 ise öneri her durumda `ret` kalır. |
| M21 | **Kelime tabanlı ad benzerliği** (9 Aralık, Meryem onayı; A2 kapandı) | Ders adı benzerliği harf düzeyinde değil **kelime düzeyinde** hesaplanır (§3.1). Seçim test setinin ayar bölümüyle yapıldı (§7.4). |
| M22 | **Tür başına tek belge** (9 Aralık, Miray'ın taslağı, açık nokta A) | Prototipte dilekçe başına her belge türünden (transkript, kaynak ders içeriği, hedef ders içeriği) **tek** belge yüklenir; aynı türden ikinci belge uygunluk kuralında reddedilir. Öğrenci birden fazla dersin içeriğini **tek PDF'te birleştirip** yükler; yükleme ekranı bunu söyler. Matching ve tablolar birden fazla paketi destekler; kural sonra gevşetilebilir. Bilinen kısıt olarak README'ye yazılır. |
| M23 | **İçerik modeli** (10 Aralık; Aslı ve Meryem onayı; A3 kapandı) | İçerik benzerliği `ytu-ce-cosmos/turkish-e5-large` (revision `02e2362d503bbdeafcb17143b2165c0743f9fdb1`, MIT lisansı) ile hesaplanır; yapılandırma §3.2'de sabittir. Seçim test setinin ayar bölümüyle, doğrulama test bölümünde tek seferlik ölçümle yapıldı (§7.5). Skor M7/M8 gereği hiçbir eşiğe girmez; ad–içerik çelişkisi eşiği kapalı kalır (U28). Modeli Matching yüklemez; API bir **kodlayıcı** nesnesi verir (U23). |
| M18 | Hedef paketin resmîliği | Öğrencinin yüklediği hedef paketin resmî KSÜ içeriği olduğunun doğrulanması **sonraki aşamaya** bırakıldı. Prototipte ayrı bir kontrol yoktur; bilinen kısıt olarak README'ye yazılır. |
| M19 | **Parser'a dokunulmaz** | Matching Parser çıktısını **yalnızca okur**. `app/agents/parser/` altındaki hiçbir dosya, model, kural veya sürüm Matching geliştirmesi kapsamında değiştirilmez. Matching, Parser alanlarını yeniden ayrıştırmaz, yeniden normalleştirmez, düzeltmez ve Parser'ın yaptığı işi tekrarlayan kendi kuralını yazmaz (bkz. §2.1). Parser'da bir eksik görülürse Matching'de geçici çözüm yazılmaz; Meryem'e bildirilir. |

Görev Bilgilendirmesi'ndeki kredi kuralları (ΔK yönü M2'ye, eşikler M7'ye göre ders adı skoruna):

| ΔK | Ders adı benzerliği | Öneri |
|---|---|---|
| ΔK = 0 | > 0,50 | kabul |
| ΔK ≥ +1 | > 0,50 | kabul |
| ΔK = −1 | ≥ 0,70 | kabul |
| ΔK ≤ −2 | hesaplanmaz | ret |

**[KARAR GEREKLİ] A1 – Eşik altı çiftler:** Kredi kuralı geçilip ad eşiği geçilemediğinde (örn. ΔK = 0 ve ad 0,40; ΔK = −1 ve ad 0,65) önerinin ne olacağı **danışman hocaya sorulacak**. Bu sürümde geçici olarak `belirsiz` üretilir ve neden olarak `esik_alti_karar_bekliyor` yazılır. Böylece karar öğretim elemanına kalır. Bu davranış **bu sürümde test edilmez**; testler yalnızca önerinin `kabul` olmadığını kontrol eder.

Değişmeyen kurallar: kesirli yerel kredi yok; AKTS hiçbir hesapta kullanılmaz ve kredi türetilmez; eksik kredi tahmin edilmez; Matching `petition_courses` tablosundan kredi okumaz ve `petition_courses.karar` alanına yazmaz.

---

## 1. Sorumluluk sınırı

| İş | Matching | Policy | Öğretim elemanı | Öğrenci |
|---|---|---|---|---|
| Kaynak → hedef çiftlerini seçme | | | | ✔ (dilekçe) |
| Çiftin Parser dersleriyle kod üzerinden eşlenmesi | ✔ (M15) | | bulunamazsa ✔ | |
| Ders adı benzerliği (metin) ve içerik benzerliği (embedding) | ✔ | | | |
| ΔK hesabı ve kredi kuralı | ✔ | | | |
| Kabul / ret / belirsiz **önerisi** | ✔ (M1) | değerlendirir | | |
| Not geçerliliği, AGNO, yönetmelik kuralları | ✘ (taşır) | ✔ | | |
| Nihai karar (`PUT /petitions/{id}/degerlendirme`) | ✘ | ✘ | ✔ | |

---

## 2. Giriş: `MatchingGirdisi` [ÖNERİ]

```text
MatchingGirdisi
  girdi_surumu: "1.0"
  petition_id: int
  kaynak_kurum: str | null
  kaynak_bolum: str | null
  mevcut_agno: float | null               # Matching kullanmaz; Policy için taşınır
  ciftler: List[DilekceCifti]             # en az 1 (M14)
  kaynak_dersler: List[KaynakDers]        # onaylı transkript (+ varsa kaynak paket) dersleri
  hedef_dersler: List[HedefDers]          # onaylı hedef paket dersleri; en az 1 (M3, M13)
  belgeler: List[GirdiBelgesi]            # girdiye katılan bütün onaylı analizler
```

```text
DilekceCifti                              # petition_courses satırından; yalnızca eşleme bilgisi
  petition_course_id: int
  kaynak_ders_kodu: str | null            # öğrencinin yazdığı
  hedef_ders_kodu: str | null             # öğrencinin yazdığı
```

Öğrencinin dilekçeye yazdığı ad, AKTS ve not Matching'e **taşınmaz**; ders bilgisi Parser'dan gelir (Parser–Matching sözleşmesi §2.5).

```text
GirdiBelgesi                              # her biri bir Parser analizine karşılık gelir
  analiz_id: int                          # Parser analiz kaydı (tablo adı Miray'da)
  belge_id: int                           # documents.id
  rol: "kaynak_transkript" | "kaynak_ders_paketi" | "hedef_ders_paketi"
  parser_surumu: str
  sozlesme_surumu: str                    # Parser sözleşme sürümü; "1.1" dışındaki değer G3'te reddedilir
  onay_var: bool                          # öğretim elemanı bu analizi onayladı mı
  onaylanan_duzeltme_surumu: int | null   # onay yoksa null
  guncel_duzeltme_surumu: int             # analizin şu anki düzeltme sürümü
  kapatilmamis_engelleyici_uyarilar: List[str]   # onay akışında kapatılmamış engelleyici uyarı kodları
  ayrisma_durumu: "tamamlandi" | "kismi" | "basarisiz"
```

Matching veritabanına erişmez. Onay bilgisini API katmanı (Meryem) bu alanlara doldurur; Matching G1–G2 kontrolünü yalnızca bu alanlarla yapar:

```
analiz kullanılabilir  ⇔  onay_var
                          ∧ onaylanan_duzeltme_surumu == guncel_duzeltme_surumu
                          ∧ kapatilmamis_engelleyici_uyarilar boş
                          ∧ ayrisma_durumu ≠ "basarisiz"
```

`rol` alanı, Parser'ın aynı ders paketi ayrıştırıcısıyla okuduğu iki farklı belgeyi ayırır: öğrencinin önceki okulunun paketi (`ders_icerikleri`) ve KSÜ hedef paketi (`hedef_ders_icerikleri`). Veritabanındaki belge türünden `rol`e eşleme API katmanında yapılır (Meryem).

```text
KaynakDers
  ders_kodu: str | null                   # ≤30
  ders_adi: str | null                    # ≤300
  yerel_kredi: int | null                 # 0–30; onaylanmış değer (M6); null = bilinmiyor
  not: str | null                         # aynen taşınır, yorumlanmaz
  donem: str | null
  ders_aciklamasi: str | null             # kaynak ders paketi yoksa null (M3)
  haftalik_konular: List[str] | null
  ogrenme_ciktilari: List[str] | null
  alan_kaynaklari: Dict[alan, "parser" | "ogretim_elemani"]
  kanitlar: Dict[alan, List[Kanit]]
  acik_uyarilar: List[UyariKodu]
  transkript_ders_ref: (analiz_id, ders_sirasi)
  ders_paketi_ref: (analiz_id, ders_sirasi) | null
```

```text
HedefDers                                 # onaylanmış hedef paket analizinden (M13)
  ders_kodu: str | null
  ders_adi: str | null
  yerel_kredi: int | null                 # 0–30; onaylanmış değer
  ders_aciklamasi: str | null
  haftalik_konular: List[str] | null
  ogrenme_ciktilari: List[str] | null
  alan_kaynaklari: Dict[alan, "parser" | "ogretim_elemani"]
  hedef_ders_ref: (analiz_id, ders_sirasi)
```

`KaynakDers` ve `HedefDers` içinde **`akts` ve Parser `guven_skoru` yoktur** (M5). Modeller `extra="forbid"` kullanır; bu alanlarla gelen girdi reddedilir.

### 2.1 Parser ile ilişki (M19)

| Matching ne yapar | Matching ne yapmaz |
|---|---|
| Onaylı Parser değerlerini (ham çıktı + öğretim elemanı düzeltmeleri) olduğu gibi okur | Parser dosyalarını, modellerini, uyarı kodlarını veya sürümünü değiştirmez |
| Parser'ın `ders_kodu` değerini olduğu gibi kullanır (Parser zaten normalleştirir) | Parser'ın ürettiği kodu, adı, krediyi veya içeriği yeniden normalleştirmez, düzeltmez, tamamlamaz |
| Dilekçedeki (öğrencinin yazdığı) kodu, Parser'ın kendi fonksiyonu `app.agents.parser.ortak.ders_kodu_normallestir` ile normalleştirir; bu fonksiyonu **yalnızca çağırır** | Kendi ders kodu normalleştirme kuralını yazmaz |
| `ders_sirasi` olarak Parser çıktısındaki `dersler` listesinin sırasını kullanır | PDF okumaz, yeniden ayrıştırma tetiklemez |
| Null alanı null olarak bırakır; kuralı buna göre uygular (örn. kredi null → belirsiz) | Null alanı tahminle, AKTS'den veya başka belgeden doldurmaz |
| Parser sözleşme sürümünü kontrol eder (G3) | Parser'ın uyarı seviyelerini veya engelleyici sınıflarını yeniden tanımlamaz (bunlar onay akışının işidir) |

Matching'in kendi kuralları (ad benzerliği için Türkçe metin normalleştirmesi, genel ad listesi, kredi kuralı) **yalnızca karşılaştırma içindir**: skor hesaplanırken geçici olarak uygulanır; Parser değerleri ve çıktıdaki ad/kod kopyaları değiştirilmez.

### 2.2 Giriş kontrolleri

Bu kontroller Matching'in giriş noktasında yapılır; çağıran tarafa bırakılmaz.

**Girdi düzeyi** (biri sağlanmazsa girdi oluşturulmaz):

| # | Koşul | Hata kodu |
|---|---|---|
| G1 | Kaynak transkript için Parser–Matching sözleşmesi §3.3 K1–K5 (geçerli onay, engelleyici uyarılar kapalı, onaylanan sürüm = güncel sürüm) | `onay_gecersiz` |
| G2 | Her hedef paket analizi için K1–K5 (M13); kaynak ders paketi varsa onun için de. API onaysız kaynak paketi girdiye hiç koymaz (U35); bu kontrol yanlışlıkla konmasına karşı güvenlik ağıdır | `onay_gecersiz` |
| G3 | Her `GirdiBelgesi`nde Parser sözleşme sürümü `"1.1"` | `sozlesme_surumu_desteklenmiyor` |
| G4 | En az bir onaylı hedef paket var ve `hedef_dersler` boş değil (M3) | `hedef_paket_yok` |
| G5 | `ciftler` boş değil | `cift_yok` |

**Çift düzeyi** (sağlanmazsa yalnızca o çift değerlendirilmez ve `manuel_inceleme`ye yazılır):

| # | Koşul | Manuel inceleme nedeni |
|---|---|---|
| C1 | Dilekçedeki kaynak ve hedef kodu dolu ve Parser'ın `ders_kodu_normallestir` fonksiyonu bunları ders kodu olarak tanıyor (None dönmüyor) | `dilekce_kodu_yok` / `dilekce_kodu_gecersiz` |
| C2 | Kaynak kod, Parser'ın `ders_kodu_normallestir` fonksiyonuyla normalleştirildikten sonra onaylı transkriptte tek bir derse karşılık geliyor (M15, M19) | `kaynak_transkriptte_yok` (hiç yok) / `kaynak_kodu_birden_fazla` (birden çok) |
| C3 | Hedef kod, onaylı hedef pakette tek bir derse karşılık geliyor (M15) | `hedef_pakette_yok` / `hedef_kodu_birden_fazla` |
| C4 | Eşlenen kaynak ve hedef dersin `ders_adi` dolu (M4) | `ders_adi_yok` |
| C5 | Aynı kaynak veya aynı hedef dilekçede ikinci kez geçmiyor (M10) | `cift_tekrari` (tekrar eden bütün çiftler) |

Kaynak ders paketi varsa, kaynak dersin içeriği paket içinde **aynı normalleştirilmiş kodla** bulunan dersten alınır. Bulunamazsa içerik alanları null olur ve `kaynak_icerik_yok` uyarısı eklenir (M3).

Kredi eksikliği çifti manuel incelemeye göndermez; çift değerlendirilir ve öneri `belirsiz` olur (§4.2).

---

## 3. Skorlar [ÖNERİ]

Üç değer birbirinden ayrı tutulur ve ayrı alanlarda raporlanır (M7, M8):

| Alan | Ne ölçer | Yöntem | Karara etkisi |
|---|---|---|---|
| `ad_benzerligi` | Ders adlarının metin benzerliği, 0–1 | Metin tabanlı (§3.1) | %50 / %70 eşikleri bu skora uygulanır |
| `icerik_benzerligi` | Açıklama, konular ve çıktıların anlamsal benzerliği, 0–1 | Embedding (§3.2) | Eşik yok; gerekçe, uyarı ve (açık ayarla) belirsizlik |
| `oneri` | Matching'in önerisi | Kural katmanı (§4) | Nihai karar değildir |

### 3.1 Ders adı benzerliği (metin tabanlı)

- Karşılaştırmadan önce normalleştirme: Türkçe büyük/küçük harf dönüşümü (İ/i, I/ı), noktalama ve fazla boşluk temizliği, sayı yazımlarının eşitlenmesi ("Programlama I" = "Programlama 1" = "Programlama-1").
- Türkçe küçük harfe çevrildikten sonra `ı` ve `i` aynı harf sayılır (U13). Böylece İngilizce adlarda büyük/küçük harf farkı skoru düşürmez; Türkçede yalnızca bu harfle ayrışan iki ders adı nadir olduğu için kabul edilen bir ödünleşimdir.
- Roma rakamı yalnızca adın **sonunda ayrı kelime** olarak geçen **I–IV** için sayıya çevrilir. V ve üzeri (örn. "Proje V") çevrilmez, normal kelime sayılır; gerçek veride bu numaralar görülmemiştir.
- Yöntem değiştirilebilir bir arayüzün arkasında durur; seçilen yöntemin adı çıktıda `ad_yontemi` alanında yazılır.
- **Dikkat:** Alt küme karşılaştırması yapan yöntemler (örn. `token_set_ratio`) "Programlama" ile "Nesne Yönelimli Programlama" için 1,00 verir. Bu tür yöntemler tek başına kullanılmamalıdır.
- **Yöntem (M21): `kelime-jaccard-0.1`**
  1. Ad, yukarıdaki normalleştirmeden geçirilir.
  2. Sondaki sayı ayrılır (M20 numara kontrolü için saklanır) ve benzerlik hesabına girmez.
  3. Dolgu kelimeleri atılır: `ve`, `ile`, `için`, `seç`, `seçmeli`.
  4. Kalan kelimelerin kümeleri üzerinden Jaccard: `|A ∩ B| / |A ∪ B|`. İki küme de boşsa 0.
  5. Ekler kökleştirilmez: "programlama" ile "programlamaya" farklı kelimedir. Kökleştirme ileride test setiyle değerlendirilebilir.
- Örnekler: "Sistem Analizi ve Tasarımı" / "Algoritma Analizi ve Tasarımı" → 2/4 = 0,50; "Veri Yapıları ve Algoritma" / "Veri Yapıları" → 2/3 = 0,67; "Matematik I" / "Matematik II" → 1,00 ama M20 gereği `belirsiz`.
- **Not:** "Seçmeli I" / "Seçmeli II" gibi yalnızca dolgu kelimesi ve numaradan oluşan adlarda iki küme de boş kalır ve skor 0'dır. Bu çiftler yine de `belirsiz` olur, çünkü `genel_ders_adi` (M17) ve `ders_numarasi_farkli` (M20) nedenleri skordan bağımsız çalışır.

### 3.2 İçerik benzerliği (embedding) (M23)

**Model ve yapılandırma.** Aşağıdaki değerler ölçümde kullanılanlardır (§7.5) ve birlikte sabittir. Biri değişirse yöntem adı da değişir (U29) ve yeni ölçüm gerekir.

| Ayar | Değer |
|---|---|
| Model | `ytu-ce-cosmos/turkish-e5-large` |
| Revision | `02e2362d503bbdeafcb17143b2165c0743f9fdb1` |
| Lisans | MIT (temel model `intfloat/multilingual-e5-large-instruct`, MIT) |
| Kütüphane | sentence-transformers 6.3.0, transformers 5.27.0, torch 2.15.0+cpu |
| Önek | `"query: "`, kaynak ve hedef metnin **ikisine de** (simetrik) |
| Havuzlama / uzunluk | Modelin kendi dosyalarından: mean pooling (`include_prompt = true`), `max_seq_length = 512` (uzun metin kesilir), Normalize katmanı |
| Benzerlik | Kosinüs |
| Yöntem adı (`icerik_yontemi`) | `turkish-e5-large@02e2362d503bbdeafcb17143b2165c0743f9fdb1+query` (63 karakter) |

Not: Model kartı sorgular için `Instruct: …\nQuery: ` biçimini önerir. Ölçüm `query: ` ile yapıldığı için bu yapılandırma korunur; önek değişecekse önce ayar bölümünde denenmeli ve daha önce kullanılmamış bir veriyle yeniden doğrulanmalıdır.

**Görev ayrımı.** Modeli Matching yüklemez ve `torch`, `sentence-transformers` veya `numpy` içe aktarmaz. API (Meryem) yukarıdaki yapılandırmayı uygulayan bir **kodlayıcı** nesnesi verir; önek kodlayıcıda eklenir (U23). Matching metinleri hazırlar, kodlayıcıyı bir kez çağırır, vektörleri normalleştirir ve kosinüsü hesaplar (U24–U26).

**Bileşenler.**

- `aciklama`, `konular`, `ciktilar`; her biri yalnızca iki tarafta da veri varsa hesaplanır, yoksa null.
- Metin hazırlama (U24): açıklama baştaki ve sondaki boşluklardan arındırılır; konular ve çıktılar listesinin her öğesi arındırılır, boş öğeler atılır ve kalanlar sırası korunarak `"\n"` ile birleştirilir. Sonuç boşsa bileşen null'dur.
- `icerik_benzerligi`, hesaplanabilen bileşenlerin **eşit ağırlıklı** ortalamasıdır (U31). Ölçümde yalnızca açıklama bileşeni vardı; konular ve çıktılar henüz veriyle doğrulanmadı.
- Kosinüs 0'ın altındaysa 0 yazılır (veritabanı ve model alanları 0–1 aralığındadır).

**Model kullanılamazsa (U27, U30).** Kodlayıcı hata verirse, tutarsız sonuç dönerse veya API "kullanılamaz" kodlayıcısı verirse çalıştırma çökmez: o çalıştırmada içeriği hesaplanabilecek **bütün** çiftlerde içerik skorları null kalır, `icerik_modeli_yok` uyarısı yazılır ve çıktıda `icerik_yontemi` null olur. Kısmi skor verilmez. Ad ve kredi kuralları aynen uygulanır. Hata günlüğe yazılır.

- Ham kosinüs skoru raporlanır ancak hiçbir kabul/ret eşiğine girmez (M7). Hocaya yüzde olarak gösterilmez; ekrandaki "düşük / orta / yüksek benzerlik" bantları yalnızca gösterimdir.

---

## 4. Değerlendirme adımları [ÖNERİ]

### 4.1 Her dilekçe çifti için

1. **Eşleme:** Çift, §2.2'deki C1–C5 koşullarıyla Parser derslerine eşlenir. Bir koşul sağlanmazsa çift manuel incelemeye gider ve diğer adımlar uygulanmaz.
2. **Skorlar:** `ad_benzerligi` ve (iki tarafta içerik varsa) `icerik_benzerligi` hesaplanır.
3. **Kredi:** `delta_k = kaynak.yerel_kredi − hedef.yerel_kredi` (M2).
4. **Kural:** §0'daki tablo uygulanır. ΔK ≤ −2 ise ad benzerliğine bakılmaz.
5. **Belirsizlik kontrolü:** §4.2'deki koşullardan biri sağlanırsa öneri `belirsiz` olur ve nedenleri `belirsizlik_nedenleri`ne yazılır.
6. **Gerekçe:** Uygulanan kural ve değerlerden şablonla üretilir. Örnek: "Kredi farkı −1; ders adı benzerliği 0,74 ≥ 0,70; içerik benzerliği 0,81 (bilgi amaçlı)."

Eşik sınırları: ΔK ≥ 0 iken eşik **kesin büyüktür** (0,50 kabul edilmez); ΔK = −1 iken **büyük veya eşittir** (0,70 kabul edilir).

Öncelik: ΔK ≤ −2 ise öneri her durumda `ret`tir. Diğer durumlarda belirsizlik koşulları kabulden önce gelir: bir belirsizlik nedeni varsa öneri `kabul` olamaz.

### 4.2 Belirsizlik koşulları (M9, M17, A1)

Tablo sırası `BelirsizlikKodu` enum sırasıdır (§5); çıktıdaki `belirsizlik_nedenleri` listesi de bu sırayla yazılır.

| Kod | Koşul | Durum |
|---|---|---|
| `kaynak_kredi_yok` | Kaynak veya hedef kredisi null; ΔK hesaplanamıyor | Her zaman açık |
| `genel_ders_adi` | Kaynak veya hedef ad, normalleştirmeden sonra genel ifade listesinde (örn. "seçmeli", "seçmeli ders", "mesleki seçmeli", "proje", "staj"; ardından gelen sayı yok sayılır) (M17) | Her zaman açık; liste `MatchingAyarlari`nda |
| `ders_numarasi_farkli` | İki adın ikisi de numarayla bitiyor ve numaralar farklı (M20); kredi hesaplanamasa da uygulanır | Her zaman açık |
| `esik_alti_karar_bekliyor` | Kredi kuralı geçildi, ad eşiği geçilemedi (A1) | Geçici; danışman kararıyla değişecek |
| `esige_yakin` | `ad_benzerligi` ile ilgili eşik arasındaki fark ≤ `esik_yakinlik_toleransi` | Ayar belirlenene kadar **kapalı** |
| `ad_icerik_celiskisi` | Ad eşiği geçildi ama `icerik_benzerligi < icerik_celiski_esigi` (tek yön; U14) | Kalibrasyona kadar **kapalı**; açıldığında hem uyarı (M8) hem belirsizlik nedeni olur |

Ayarlar `MatchingAyarlari` modelinde tutulur ve çıktıya yazılır. Toleranslar `null` iken ilgili koşul çalışmaz. Aynı girdi ve aynı ayarla çıktı her zaman aynıdır.

```text
MatchingAyarlari
  genel_ad_ifadeleri: List[str]              # M17; test setiyle genişletilir
  esik_yakinlik_toleransi: float | null      # null = kapalı
  icerik_celiski_esigi: float | null         # null = kapalı (kalibre edilmiş skor gerekir)
```

---

## 5. Çıkış: `MatchingCiktisi` [ÖNERİ]

```text
MatchingCiktisi
  sozlesme_surumu: "1.1"                  # MATCHING_SOZLESME_SURUMU
  matching_surumu: str                    # örn. "matching-0.3.0"
  ad_yontemi: str                         # ders adı benzerliği yöntemi
  icerik_yontemi: str | null              # kodlayıcının adı (U29); içerik hesaplanmadıysa veya model kullanılamadıysa null
  ayarlar: MatchingAyarlari
  petition_id: int
  belgeler: List[GirdiBelgesi]            # hangi onaylı analizlerden ve sürümlerden üretildi
  sonuclar: List[CiftSonucu]              # dilekçedeki her çift için tam olarak bir kayıt
```

```text
CiftSonucu
  petition_course_id: int                 # dilekçedeki çift
  sonuc_turu: "degerlendirildi" | "manuel_inceleme"
  manuel_inceleme_nedeni: str | null      # §2.2 C1–C5; yalnızca manuel_inceleme ise dolu

  kaynak_ders_ref: (analiz_id, ders_sirasi) | null
  hedef_ders_ref: (analiz_id, ders_sirasi) | null
  kaynak_ders_kodu, kaynak_ders_adi, hedef_ders_kodu, hedef_ders_adi: str | null   # Parser'daki (onaylı) değerler

  # 1) Ders adı skoru (metin)
  ad_benzerligi: float | null             # 0–1; eşikler buna uygulanır

  # 2) İçerik skoru (embedding), bilgi amaçlı
  icerik_benzerligi: float | null         # 0–1; içerik yoksa null
  icerik_bilesenleri: {aciklama, konular, ciktilar}   # her biri float | null
  icerik_karsilastirmasi_yapildi: bool

  # Kredi
  kaynak_kredi: int | null
  hedef_kredi: int | null
  delta_k: int | null

  # 3) Eşleşme önerisi
  oneri: "kabul" | "ret" | "belirsiz" | null   # yalnızca degerlendirildi ise dolu; nihai karar değildir
  uygulanan_kural: KuralKodu | null
  belirsizlik_nedenleri: List[BelirsizlikKodu]
  gerekce: str | null
  uyarilar: List[MatchingUyariKodu]
```

`KuralKodu`: `dk_sifir_veya_arti`, `dk_eksi_bir`, `dk_eksi_iki_ve_alti`, `kredi_hesaplanamadi`.

`BelirsizlikKodu`: `kaynak_kredi_yok`, `genel_ders_adi`, `ders_numarasi_farkli`, `esik_alti_karar_bekliyor`, `esige_yakin`, `ad_icerik_celiskisi`.

`MatchingUyariKodu`: `kaynak_icerik_yok`, `hedef_icerik_eksik`, `icerik_uyumsuzlugu`, `icerik_modeli_yok`.

`icerik_modeli_yok` (v0.3, şema 1.1): İçerik modeli bu çalıştırmada kullanılamadı; çiftin en az bir içerik bileşeni hesaplanabilir olduğu hâlde skor üretilmedi (§3.2, U27).

Hoca ekranında öneri, ilgili `petition_courses` satırının yanında varsayılan değer olarak gösterilebilir: `kabul` → "Uygun", `ret` → "Uygun Değil", `belirsiz` → "Bekliyor" (`KararEnum`). Kaydı her zaman öğretim elemanı yapar.

---

## 6. Veritabanı kayıt yapısı (Miray için) [ÖNERİ]

Bu bölüm M13 gereği Matching tarafının tablo için verdiği alan listesidir. Tablo adları, sütun tipleri, model ve migration Miray'ındır. Ayrıntılı tasarım: Miray'ın "Matching Veritabanı Genişletmesi – Model Taslağı v1" (önerilen tablolar `matching_runs`, `matching_run_analyses`, `matching_pair_results`; 9 Aralık itibarıyla onay bekliyor). Parser tabloları: `parser_analyses`, `parser_raw_outputs`, `parser_corrections`, `parser_approvals`. Alan adları ve durum değerleri Parser tablolarıyla aynı kuralı izler (`isleniyor`, `_tarihi`). Aşağıdaki "Parser analiz kaydı" `parser_analyses` satırıdır.

### 6.1 İlkeler

- Bir Matching çalıştırması **değişmezdir**. Sonuç güncellenmez; yeniden çalıştırma yeni bir kayıt oluşturur.
- Her çalıştırma, kullandığı **bütün** Parser analizlerine ve onaylanan düzeltme sürümlerine bağlanır (kaynak transkript, varsa kaynak ders paketleri, hedef paketler).
- Çalıştırmanın geçerliliği bir sütunda tutulmaz, **hesaplanır**:

  ```
  çalıştırma geçerli  ⇔  durum = tamamlandi
                         ∧ bağlı her analiz için:
                             (a) kaydedilen onaylanan sürüm == analizin güncel düzeltme sürümü
                           ∧ (b) analiz, belgenin güncel sürümündeki en son başarılı analizdir
                                 (Parser tarafındaki uygunluk kuralına göre)
                           ∧ (c) Parser–Matching sözleşmesi K1–K5 sağlanıyor
                         ∧ (d) girdi_ciftleri == dilekçedeki güncel çiftler (aynı kod kuralıyla, §6.5)
                         ∧ (e) çalıştırmadaki belge kümesi == dilekçedeki gerekli türlerin güncel belge kümesi
                         ∧ (f) kaynak paket (U34–U37):
                               (f1) kaydedilen kaynak_paket_belge_surumu_id == kaynak paketin şimdiki güncel sürümü
                                    (ikisi de null olabilir: o zaman da şimdi de kaynak paket yok)
                             ∧ (f2) çalıştırmada kullanılan kaynak paket analizi (yoksa null)
                                    == kaynak_paket_secimi(dilekçe)'nin şimdi döndürdüğü analiz (yoksa null)
  ```

  Koşul (e), dilekçeye sonradan gerekli türde yeni bir belge eklenmesini yakalar; (b) bunu tek başına yakalamaz. Kaynak paket artık gerekli tür olmadığından (e) onu kapsamaz; kaynak paketi (f) kapsar. Geçerlilik fonksiyonu geçersizlik nedenlerini kod olarak döndürür (Miray'ın taslağı §4): `durum_tamamlanmadi`, `cift_kumesi_degisti`, `onay_surumu_degisti`, `analiz_guncel_degil`, `onay_gecersiz`, `belge_kumesi_degisti`, ve v0.4.9 ile `kaynak_paket_surumu_degisti` (f1), `kaynak_paket_analizi_degisti` (f2). (f1) bozulmuşsa (f2) ayrıca raporlanmaz.

  **Kaynak paket seçimi** (U34, tek fonksiyon): `kaynak_paket_secimi(dilekçe)` → dilekçedeki kaynak paketin güncel sürümündeki **en son başarılı** analiz, ancak bu analiz §2 "analiz kullanılabilir" koşulunu sağlıyorsa (onay var, onaylanan sürüm = güncel düzeltme sürümü, engelleyici uyarı yok); aksi hâlde (paket yok, analiz yok, işleniyor, başarısız, onaysız, onay geçersiz) **null**. API, Matching girdisini hazırlarken ve servis, geçerliliği hesaplarken **aynı fonksiyonu** kullanır (`varsayilan_gerekli_turler()` ile aynı tek kaynak ilkesi). Fonksiyonun yeri ve adı Miray'ındır.

  Kaynak veya hedef pakette düzeltme, yeni belge sürümü, aynı belgeye yeni başarılı analiz, dilekçeye gerekli türde yeni belge eklenmesi ya da dilekçedeki çiftlerde ekleme, silme veya kod değişikliği, eski çalıştırmayı kendiliğinden geçersiz kılar. Geçersiz çalıştırma **silinmez**; geçmiş kayıt olarak kalır, güncel sonuç olarak kullanılmaz. Geçerlilik için sütun eklenmez.
- Öğretim elemanının nihai kararı bu tablolarda tutulmaz; `petition_courses.karar` ve mevcut değerlendirme akışında kalır.

### 6.2 Matching çalıştırması (dilekçe başına, her çalıştırmada bir kayıt)

| Alan | Zorunlu | Açıklama |
|---|---|---|
| `id` | ✔ | |
| `petition_id` | ✔ | `petitions.id` |
| `durum` | ✔ | `bekliyor` \| `isleniyor` \| `tamamlandi` \| `basarisiz` |
| `hata_kodu` | | Yalnızca `basarisiz` ise dolu (§2.2 G1–G5) |
| `sozlesme_surumu` | ✔ | `MATCHING_SOZLESME_SURUMU` değeri (v0.3 ile `"1.1"`). API çalıştırma kaydını açarken bu sabiti kullanır. |
| `matching_surumu` | ✔ | Örn. `matching-0.3.0` |
| `ad_yontemi` | ✔ | Ders adı benzerliği yöntemi |
| `icerik_yontemi` | | Kodlayıcının adı, örn. `turkish-e5-large@<revision>+query` (U29); içerik hiç hesaplanmadıysa veya model kullanılamadıysa null |
| `ayarlar` | ✔ | `MatchingAyarlari` (JSON) |
| `cikti` | `tamamlandi` ise ✔ | `MatchingCiktisi`nin tamamı (JSON); değiştirilmez |
| `baslatan_id` | | `users.id`, rol `hoca` (serviste kontrol). Oluşturulurken dolu; kullanıcı silinirse `NULL` olur (ON DELETE SET NULL, Parser tablolarıyla aynı). |
| `girdi_ciftleri` | ✔ | Çalıştırmanın değerlendirdiği çiftlerin değişmez kopyası (JSON, §6.5) |
| `kaynak_paket_belge_surumu_id` | | **[ÖNERİ, v0.4.9]** Çalıştırma başlatılırken dilekçedeki kaynak paketin güncel belge sürümü; kaynak paket yoksa null. Kaynak paket kullanılmasa da (onaysız, analiz yok) doldurulur; koşul (f1) için gereklidir. Kullanılan analiz ayrıca §6.3'te `kaynak_ders_paketi` rolüyle kaydedilir (yalnızca kullanıldıysa). Sütun adı, tipi ve migration Miray'ındır; aynı bilgi başka biçimde tutulabilir. |
| `olusturma_tarihi` | ✔ | |
| `baslangic_tarihi`, `bitis_tarihi` | | Çalışma başlayınca / bitince dolar |

### 6.3 Çalıştırmanın kullandığı analizler (çalıştırma başına bir veya daha çok kayıt)

| Alan | Zorunlu | Açıklama |
|---|---|---|
| `calistirma_id` | ✔ | Matching çalıştırması |
| `analiz_id` | ✔ | Parser analiz kaydı |
| `rol` | ✔ | `kaynak_transkript` \| `kaynak_ders_paketi` \| `hedef_ders_paketi` |
| `onaylanan_duzeltme_surumu` | ✔ | Geçerlilik hesabı için (§6.1) |

### 6.4 Çift sonuçları (dilekçedeki her çift için bir kayıt)

| Alan | Zorunlu | Açıklama |
|---|---|---|
| `id` | ✔ | |
| `calistirma_id` | ✔ | |
| `petition_course_id` | ✔ | `petition_courses.id`; sonucu dilekçedeki çifte bağlar |
| `sonuc_turu` | ✔ | `degerlendirildi` \| `manuel_inceleme` |
| `manuel_inceleme_nedeni` | | Yalnızca `manuel_inceleme` ise dolu |
| `kaynak_analiz_id`, `kaynak_ders_sirasi` | | Eşleme yapılabildiyse dolu |
| `hedef_analiz_id`, `hedef_ders_sirasi` | | Eşleme yapılabildiyse dolu |
| `kaynak_ders_kodu`, `kaynak_ders_adi`, `hedef_ders_kodu`, `hedef_ders_adi` | | Çalıştırma anındaki Parser (onaylı) değerlerinin kopyası; ad ≤300 |
| `oneri` | `degerlendirildi` ise ✔ | `kabul` \| `ret` \| `belirsiz` |
| `uygulanan_kural` | `degerlendirildi` ise ✔ | `KuralKodu` |
| `gerekce` | `degerlendirildi` ise ✔ | Metin |
| `ad_benzerligi` | | 0–1 |
| `icerik_benzerligi` | | 0–1; içerik yoksa null |
| `icerik_aciklama`, `icerik_konular`, `icerik_ciktilar` | | 0–1 bileşenler; her biri null olabilir |
| `icerik_karsilastirmasi_yapildi` | ✔ | |
| `kaynak_kredi`, `hedef_kredi`, `delta_k` | | Tam sayı; null olabilir |
| `belirsizlik_nedenleri` | ✔ | Liste (boş olabilir) |
| `uyarilar` | ✔ | Liste (boş olabilir) |

`petition_course_id` ile hoca ekranı her çiftin yanında Matching önerisini gösterebilir. Bu alan karar alanına yazma yetkisi vermez.

---

### 6.5 Çift kopyası ve silme davranışı

`girdi_ciftleri`, çalıştırma başlatılırken dilekçedeki çiftlerin kopyasıdır ve sonradan değiştirilmez:

```text
[{ "petition_course_id": int, "kaynak_ders_kodu": str | null, "hedef_ders_kodu": str | null }, ...]   # petition_course_id sırasıyla
```

Kod kuralı (geçerlilik koşulu (d) ile karşılaştırmada da aynısı uygulanır):

- Kod, Parser'ın `ders_kodu_normallestir` fonksiyonuyla normalleşebiliyorsa **normalleştirilmiş** hâli ("bil 101" → "BIL101").
- Normalleşemiyorsa (fonksiyon `None` döner) **ham değer olduğu gibi**. Böylece boş kod ile geçersiz kod (`dilekce_kodu_yok` / `dilekce_kodu_gecersiz`) ayırt edilir ve geçersiz bir kodun başka bir geçersiz kodla değiştirilmesi de fark edilir.
- Kod hiç yoksa (boş veya yalnızca boşluk) `null`.

Silme davranışı:

| Silinen | Sonuç |
|---|---|
| Dilekçe (`petitions`) | Bağlı Matching çalıştırmaları, kullanılan analiz kayıtları ve çift sonuçları silinir (CASCADE). Parser kayıtlarıyla aynı davranış. |
| Tek bir ders satırı (`petition_courses`) | O satıra bağlı çift sonuçları silinir (CASCADE). Çalıştırmanın kendisi kalır ama koşul (d) gereği geçersiz olur. |

---

## 7. Test seti (M11) [ÖNERİ]

### 7.1 Sorumluluklar

| İş | Sorumlu |
|---|---|
| Gerçek intibak örneklerinin toplanması ve anonimleştirilmesi | Aslı (koordinasyon) |
| Etiketlerin (kabul / ret / belirsiz) doğrulanması | Öğretim elemanı veya akademik uzman |
| Matching test formatına dönüştürme, model karşılaştırması, performans ölçümü | Matching geliştirmesi |

### 7.2 Kapsaması gereken örnek türleri

1. Aynı isimli dersler
2. Farklı isimli ama benzer içerikli dersler
3. Benzer isimli ama farklı içerikli dersler (örn. "Programlama" ve "Nesne Yönelimli Programlama")
4. Kredi farkı bulunan dersler (ΔK = +1, 0, −1, −2)
5. Genel adlı dersler (seçmeli, proje, staj)
6. Ders paketi olmayan kaynak dersler
7. Eşik altı çiftler (A1 kararı için danışmana sunulacak örnekler)

### 7.3 Ayrım ve kayıt biçimi

- Veri **ayar** (yöntem seçimi, tolerans ve ağırlık belirleme) ve **nihai test** olarak ayrılır. Nihai test verisi ayar sırasında hiç kullanılmaz.
- Aynı başvurudan gelen örnekler aynı bölümde tutulur.
- Önerilen kayıt: `{ornek_id, bolum: "ayar" | "test", kaynak_ders, hedef_ders, beklenen_oneri, etiketleyen_rol, not}`. Kişisel veri içermez.
- Ölçümler: öneri bazında kesinlik/duyarlılık (özellikle yanlış `kabul` oranı), belirsiz oranı.

---

### 7.4 Gerçek veri ve yöntem seçimi (9 Aralık 2026)

Test seti `matching_test_seti.json` (BİTİRME projesinde): 8 gerçek vaka, 157 çift (137 kabul, 20 ret). Kişisel veri içermez. Bölümler vaka bazında: ayar V01, V02, V04, V06 (92 çift, 10 ret); test V03, V05, V07, V08 (65 çift, 10 ret). Repoya eklenmeden önce ekip ve danışman onayı alınacaktır.

Ayar bölümünde yöntem karşılaştırması (M21 kararının dayanağı):

| Yöntem | Doğru kabul | Kabul → belirsiz | Kabul → ret | Yanlış kabul (ret → kabul) |
|---|---|---|---|---|
| `metin-difflib-0.1` (v0.1) | 70/82 | 11 | 1 | **7/10** |
| kelime-Dice + M20 | 66/82 | 15 | 1 | 3/10 |
| **`kelime-jaccard-0.1` + M20** | 62/82 | 19 | 1 | **2/10** |

Kalan 2 yanlış kabul (`matching_disi_sebep_olasi` bayraklı: aynı adlı Fizik II ve Yapay Zeka) Matching'in göremediği bir gerekçeyle reddedilmiş görünüyor. Tek "kabul → ret" örneği Beden Eğitimi II'dir (ΔK = −2, `kural_disi_kabul`). Nihai test bölümü yöntem seçiminde kullanılmamıştır.

**Nihai test bölümü ölçümü (10 Aralık 2026, tek seferlik).** Matching v0.2 kodunun kural fonksiyonlarıyla (`kelime-jaccard-0.1` + M20, varsayılan `MatchingAyarlari`, içerik yok) V03, V05, V07, V08 vakalarındaki 65 çift (55 kabul, 10 ret) bir kez değerlendirildi. Aynı betik ayar bölümünde yukarıdaki tabloyu birebir verdi. Ölçümden sonra hiçbir eşik veya ayar değiştirilmemiştir.

| Bölüm | Doğru kabul | Kabul → belirsiz | Kabul → ret | Yanlış kabul (ret → kabul) | Ret → ret | Ret → belirsiz |
|---|---|---|---|---|---|---|
| Ayar (92 çift) | 62/82 | 19 | 1 | 2/10 | 0 | 8 |
| **Test (65 çift)** | **32/55** | 23 | **0** | **1/10** | 1 | 8 |

- **Yanlış kabul:** Tek örnek, aynı adlı Fizik I (`matching_disi_sebep_olasi` bayraklı). Bayraksız yanlış kabul yoktur.
- **Kabul → belirsiz (23):** 6'sı kaynak kredisinin ondalıklı olması nedeniyle `kaynak_kredi_yok` (`ondalikli_kredi` bayraklı; U6 gereği). 17'si ad eşiğinin altında (A1): dil dersleri ("Yabancı Dil-1" → "İngilizce I"), formasyon dersleri, eş anlamlı adlar ("Sayısal Analiz" → "Nümerik Analiz") ve staj (ayrıca `genel_ders_adi`).
- **Ret → belirsiz (8):** 5'i yalnızca AKTS'li kaynak dersler (`kaynak_kredi_yok`), 3'ü ad eşiğinin altında.
- **Yorum:** Test bölümünde Matching'in otomatik kabul ettiği 33 çiftin 32'si komisyon tarafından da kabul edilmiştir; tek hata Matching'in göremediği bir gerekçeye dayanır. Doğru kabul oranının ayar bölümünden düşük olması (%58 / %76) eşik altı ve ondalıklı kredi örneklerinin bu vakalarda daha çok olmasındandır; bu çiftler `belirsiz` olduğu için öğretim elemanına gider, yanlış karara yol açmaz. A1 (danışman) ve ondalıklı kredi kararı bu oranı doğrudan etkiler.

### 7.5 İçerik modeli seçimi (10 Aralık 2026, M23)

Ayrıntılı rapor: `docs/matching-icerik-modeli.md`. Bu bölüm yalnızca toplu sonuçları içerir; test setinden örnek satır, üniversite veya ders adı verilmez.

- **Veri:** Test setinin ayar bölümünde iki tarafın da ders açıklaması herkese açık kataloglarda bulunan 83 çift (78 kabul, 5 ret). Hedef aday havuzu: KSÜ BM kataloğundaki 114 ders. Yalnızca açıklama bileşeni.
- **Ölçütler:** (1) Sıralama: kaynak dersin açıklaması 114 KSÜ dersiyle karşılaştırıldığında komisyonun kabul ettiği hedefin sırası. (2) Ölçek: birbiriyle ilgisiz KSÜ ders çiftlerinin skorları.
- **Ayar bölümü** (aynı kurumun eski/yeni müfredatı dışındaki 33 kabul çifti):

| Model | İlk 1 | İlk 3 | MRR [%95 GA] | İlgisiz çiftler (%5 – medyan – %95) |
|---|---|---|---|---|
| multilingual-e5-large | 0,42 | 0,67 | 0,58 [0,44–0,71] | 0,82 – 0,85 – 0,89 |
| multilingual-e5-large-instruct | 0,42 | 0,79 | 0,62 [0,49–0,74] | 0,79 – 0,83 – 0,89 |
| **turkish-e5-large** | 0,39 | 0,76 | 0,58 [0,45–0,70] | **0,30 – 0,42 – 0,60** |

- Sıralamada modeller arasında anlamlı fark yoktur. Seçim **skor ölçeğine** göre yapıldı: çok dilli iki model ilgisiz dersleri de 0,8–0,9 aralığında puanlar. Kabul ile ret içerikle ayrışmaz (AUC ≈ 0,5); ayar bölümündeki retler içerik dışı nedenlerledir. Bu M7/M8'i destekler.
- **Test bölümü (tek seferlik, yalnızca seçilen model):** 11 kabul çifti; ilk 1 = 0,55, ilk 3 = 0,64, MRR = 0,63; kabul çiftlerinin ortalaması 0,64. Ayar bölümüyle tutarlıdır. Kaynak belgesinde içeriği yanlış yazılmış bir ders ölçümden çıkarıldı. Ölçümden sonra hiçbir ayar değiştirilmedi.
- **Bulgu:** Aynı adlı ve komisyonca kabul edilmiş dil derslerinin içerik skoru ilgisiz derslerin medyanı düzeyinde kaldı (0,41–0,45), çünkü iki kurumun açıklamaları farklı yazılmış. Ad–içerik çelişkisi eşiği bu yüzden kapalı kalır (U28).
- **Sınırlılıklar:** Örneklem küçüktür (ayar 33, test 11 kabul çifti). Konular ve çıktılar bileşenleri doğrulanmadı. Ölçüm `query: ` önekiyle yapıldı (§3.2 notu).

---

## 8. Birim test senaryoları

Kural katmanı testlerinde skorlar sabit verilir (sahte ad ve içerik yöntemi). Böylece kurallar modelden bağımsız test edilir. Aksi belirtilmedikçe toleranslar `null`'dır.

### 8.1 ΔK yönü ve kredi kuralları

| # | Kaynak kredi | Hedef kredi | Ad benz. | Beklenen ΔK | Beklenen öneri |
|---|---|---|---|---|---|
| T01 | 4 | 4 | 0,80 | 0 | kabul (`dk_sifir_veya_arti`) |
| T02 | 5 | 4 | 0,60 | +1 | kabul |
| T03 | 4 | 3 | 0,60 | **+1** (yön kontrolü) | kabul |
| T04 | 3 | 4 | 0,75 | **−1** (yön kontrolü) | kabul (`dk_eksi_bir`) |
| T05 | 3 | 4 | 0,65 | −1 | kabul **değil** (A1; öneri test edilmez) |
| T06 | 2 | 4 | 1,00 | −2 | ret (`dk_eksi_iki_ve_alti`); ad bakılmaz |
| T07 | 0 | 5 | 0,90 | −5 | ret |

### 8.2 Eşik sınırları

| # | ΔK | Ad benz. | Tolerans | Beklenen |
|---|---|---|---|---|
| T10 | 0 | 0,50 | null | kabul **değil** (A1; öneri test edilmez) |
| T11 | 0 | 0,51 | null | kabul |
| T12 | −1 | 0,69 | null | kabul **değil** (A1; öneri test edilmez) |
| T13 | −1 | 0,70 | null | kabul |
| T14 | 0 | 0,51 | `esik_yakinlik_toleransi = 0,02` | belirsiz (`esige_yakin`) |
| T15 | −1 | 0,75 | `esik_yakinlik_toleransi = 0,02` | kabul (eşiğe yakın değil) |

### 8.3 Skorların ayrılığı (M7, M8)

| # | Durum | Beklenen |
|---|---|---|
| T16 | Ad 0,40; içerik 0,95; ΔK = 0 | kabul **değil**; içerik skoru eşiğe girmez |
| T17 | Ad 0,80; içerik 0,20; ΔK = 0; `icerik_celiski_esigi = null` | kabul; içerik yalnızca raporlanır |
| T18 | Ad 0,80; içerik 0,20; ΔK = 0; `icerik_celiski_esigi = 0,40` | belirsiz (`ad_icerik_celiskisi`); `icerik_uyumsuzlugu` uyarısı |
| T19 | Her sonuçta `ad_benzerligi`, `icerik_benzerligi`, `oneri` ayrı alanlarda | Model doğrulaması |

### 8.4 Ders adı normalleştirme ve genel adlar (M17)

| # | Kaynak ad | Hedef ad | Beklenen |
|---|---|---|---|
| T25 | "Programlama I" | "PROGRAMLAMA 1" | Ad benzerliği 1,00 |
| T26 | "İşletim Sistemleri" | "işletim sistemleri" | Ad benzerliği 1,00 (Türkçe İ/i) |
| T27 | "Programlama" | "Nesne Yönelimli Programlama" | Ad benzerliği 1,00 **değil** |
| T28 | "Seçmeli Ders I" | "Mesleki Seçmeli I"; ΔK = 0 | belirsiz (`genel_ders_adi`), ad skoru yüksek olsa da |
| T29 | "Bitirme Projesi" | "Bitirme Projesi"; ΔK = 0 | Ad listede tek başına "proje" değil; normal kural (kabul) |
| T58 | "Matematik I" | "Matematik II"; ΔK = 0 | Ad benzerliği 1,00 ama `belirsiz` (`ders_numarasi_farkli`) (M20) |
| T59 | "Görsel Programlama I" | "Görsel Programlama"; ΔK = +1 | Yalnızca biri numaralı; M20 uygulanmaz, kabul |
| T60 | "Fizik I" | "Fizik II"; ΔK = −2 | `ret` (ΔK önceliklidir) |
| T61 | "Sistem Analizi ve Tasarımı" | "Algoritma Analizi ve Tasarımı"; ΔK = +1 | Ad benzerliği 0,50; kabul **değil** (gerçek veride komisyon ret) (M21) |
| T62 | "Veri Yapıları ve Algoritma" | "Veri Yapıları"; ΔK = +2 | Ad benzerliği 0,6667 ("ve" dolgu kelimesi atılır); kabul |
| T63 | "Bilgisayar Programlama I" | "Bilgisayar Programlamaya Giriş" | Ad benzerliği 0,25 (ekler kökleştirilmez) |

### 8.5 Eksik ders paketi (M3)

| # | Durum | Beklenen |
|---|---|---|
| T20 | Kaynak ders paketi yok; ad ve kredi var | Öneri ad ve krediyle üretilir; `icerik_benzerligi = null`, `icerik_karsilastirmasi_yapildi = false`, `kaynak_icerik_yok` uyarısı |
| T21 | Kaynak paketi var ama yalnızca `haftalik_konular` dolu | İçerik yalnızca konularla hesaplanır; diğer bileşenler null |
| T22 | Onaylı hedef paket yok | Girdi oluşturulmaz (`hedef_paket_yok`) |
| T23 | Hedef dersin içeriği yok | Çift değerlendirilir; `hedef_icerik_eksik` uyarısı |
| T24 | Kaynak paket var ama dersin kodu pakette yok | İçerik null; `kaynak_icerik_yok` uyarısı |

### 8.6 Kredi uyuşmazlığı ve onay (M6, M13)

| # | Durum | Beklenen |
|---|---|---|
| T30 | Transkript 4, paket 3, onaylanmadı | Girdi oluşturulmaz (`onay_gecersiz`) |
| T31 | Transkript 4, paket 3, hoca 4'ü onayladı | Matching 4 kullanır; paketteki 3 hiçbir hesaba girmez |
| T32 | Transkript 4, paket 3, hoca 3'e düzeltti | Matching 3 kullanır; `alan_kaynaklari.yerel_kredi = "ogretim_elemani"` |
| T33 | Onaydan sonra transkriptte yeni düzeltme | Girdi oluşturulmaz |
| T34 | Transkript onaylı, hedef paket onaylanmamış | Girdi oluşturulmaz (G2) |
| T35 | Hedef paket onaylandıktan sonra hedef derste düzeltme | Girdi oluşturulmaz (G2) |

### 8.7 Çift eşleme (M14, M15, M16)

| # | Durum | Beklenen |
|---|---|---|
| T40 | Çiftin kaynak kodu transkriptte yok | `manuel_inceleme` (`kaynak_transkriptte_yok`); ada göre arama yapılmaz |
| T41 | Çiftin hedef kodu hedef pakette yok | `manuel_inceleme` (`hedef_pakette_yok`) |
| T42 | Dilekçede "bil 101", transkriptte "BIL101" | Parser'ın `ders_kodu_normallestir` fonksiyonuyla eşleşir |
| T49 | Matching çalıştıktan sonra Parser çıktısı ve `app/agents/parser/` | Parser çıktısı nesnesi değişmemiş (önce/sonra karşılaştırması); Parser dosyalarında değişiklik yok (M19) |
| T43 | Kaynak kod transkriptte iki kez geçiyor | `manuel_inceleme` (`kaynak_kodu_birden_fazla`) |
| T44 | Eşlenen kaynak dersin adı Parser'da null | `manuel_inceleme` (`ders_adi_yok`) (M4) |
| T45 | Aynı hedef dilekçede iki farklı kaynak dersle | İki çift de `manuel_inceleme` (`cift_tekrari`) |
| T46 | Transkriptte dilekçede olmayan 10 ders var | Çıktıda yalnızca dilekçedeki çiftler var (M16) |
| T47 | Dilekçede 5 çift | `sonuclar`da tam 5 kayıt, her biri kendi `petition_course_id`siyle |
| T48 | Öğrencinin dilekçeye yazdığı ad Parser'dakinden farklı | Ad skoru Parser'daki adla hesaplanır |

### 8.8 Eksik ve geçersiz veri

| # | Durum | Beklenen |
|---|---|---|
| T50 | Kaynak kredi null | Çift değerlendirilir; `delta_k = null`, belirsiz (`kaynak_kredi_yok`), `uygulanan_kural = kredi_hesaplanamadi` |
| T51 | Hedef kredi null | Aynı (T50) |
| T52 | Girdide `akts` alanı var | Model doğrulaması reddeder |
| T53 | Girdide `guven_skoru` alanı var | Model doğrulaması reddeder (M5) |
| T54 | `yerel_kredi = 3.5` | Model doğrulaması reddeder |
| T55 | Parser sözleşme sürümü "1.0" | Girdi oluşturulmaz |
| T56 | Dilekçede hiç çift yok | Girdi oluşturulmaz (`cift_yok`) |
| T57 | Aynı girdi ve ayarla iki çalıştırma | Çıktı birebir aynı |

### 8.9 İçerik modeli (M23, Matching v0.3)

Testlerde gerçek model indirilmez; sabit vektör döndüren **sahte kodlayıcı** kullanılır.

| # | Durum | Beklenen |
|---|---|---|
| T64 | Sahte kodlayıcı; iki tarafta açıklama var | `icerik_bilesenleri.aciklama` = iki vektörün kosinüsü; `icerik_benzerligi` aynı değer; çıktıda `icerik_yontemi` = kodlayıcının `ad`ı |
| T65 | Birden fazla çift; aynı metin birden fazla çiftte geçiyor | Kodlayıcı çalıştırma başına **bir kez** çağrılır; her benzersiz metin bir kez gönderilir; sıra ilk görülme sırasıdır |
| T66 | Kodlayıcıya giden metinler | Önek içermez; U24'e göre hazırlanmış metindir |
| T67 | Kodlayıcı normalize olmayan vektörler döndürür | Sonuç, aynı yönlü normalize vektörlerle aynıdır |
| T68 | Kosinüs negatif | Bileşen skoru 0,0 |
| T69 | Konular listesi `["  A ", "", "B"]` | Kodlayıcıya `"A\nB"` gider; liste boş veya yalnız boşluksa bileşen null |
| T70 | Kodlayıcı istisna fırlatır | Çalıştırma tamamlanır; içeriği hesaplanabilecek her çiftte içerik skorları null, `icerik_karsilastirmasi_yapildi = false`, `icerik_modeli_yok`; çıktıda `icerik_yontemi = null`; hata günlüğe yazılır; öneri, kural ve gerekçe kodlayıcısız çalıştırmayla aynı |
| T71 | Kodlayıcı yanlış sayıda vektör, farklı boyutlu vektör veya sıfır vektör döndürür | T70 ile aynı |
| T72 | `KullanilamayanKodlayici` verilir | T70 ile aynı |
| T73 | Model kullanılamaz; bir çiftte iki tarafın içeriği de yok | O çifte `icerik_modeli_yok` yazılmaz; mevcut `kaynak_icerik_yok` / `hedef_icerik_eksik` kuralları aynen geçerli |
| T74 | Kodlayıcı verilmez (varsayılan) | v0.2 davranışı: içerik hesaplanmaz, `icerik_modeli_yok` yazılmaz |
| T75 | `kodlayici` ve `icerik_yontemi` birlikte verilir | `ValueError` |
| T76 | Ayrı bir Python sürecinde `import app.agents.matching` | `torch` ve `sentence_transformers` `sys.modules`'te yok |
| T77 | Sabitler | `MATCHING_SURUMU = "matching-0.3.0"`, `MATCHING_SOZLESME_SURUMU = "1.1"`; `MatchingUyariKodu` sırası §5'teki gibi |
| T78 | `MatchingAyarlari()` varsayılanı | `icerik_celiski_esigi = None` (U28) |
| T79 | Aynı girdi ve aynı sahte kodlayıcıyla iki çalıştırma | Çıktı birebir aynı |

### 8.10 Kaynak paket seçimi ve geçerlilik (v0.4.9; servis ve API testleri)

Bu testler Matching ajanının değil, **Miray'ın servisinin** (seçim, geçerlilik) ve **Meryem'in API'sinin** (girdi hazırlama) testleridir; dosyaları onlarındır. Matching testlerinde değişiklik yoktur. "Çalıştırma" tamamlanmış ve (f) dışındaki koşulları sağlayan bir Matching çalıştırmasıdır.

| # | Durum | Beklenen |
|---|---|---|
| T80 | Kaynak paket yok; Matching çalıştırılır | Çalıştırma tamamlanır; girdide `kaynak_ders_paketi` rolü yok; `kaynak_paket_belge_surumu_id = null`; çalıştırma geçerli |
| T81 | T80'den sonra kaynak paket yüklenir (analiz yok) | Geçersiz: `kaynak_paket_surumu_degisti` |
| T82 | Kaynak paket var, analizi başarılı ama onaysız; Matching çalıştırılır | Çalıştırma tamamlanır, girdide kaynak paket yok (içerik karşılaştırılamadı); `kaynak_paket_belge_surumu_id` dolu; çalıştırma geçerli |
| T83 | T82'den sonra kaynak paket analizi onaylanır | Geçersiz: `kaynak_paket_analizi_degisti` |
| T84 | T82'den sonra kaynak paketin yeni sürümü yüklenir (yeni sürümün analizi henüz yok) | Geçersiz: `kaynak_paket_surumu_degisti`; `kaynak_paket_analizi_degisti` ayrıca raporlanmaz |
| T85 | Kaynak paket onaylı; Matching çalıştırılır | Girdide `kaynak_ders_paketi` rolüyle o analiz var; §6.3'te kayıtlı; çalıştırma geçerli |
| T86 | T85'ten sonra kaynak paket analizine düzeltme yapılır (onay geçersizleşir) | Geçersiz; mevcut `onay_surumu_degisti` / `onay_gecersiz` nedenleriyle birlikte `kaynak_paket_analizi_degisti` |
| T87 | Kaynak paket için analiz başarısız veya işleniyor | `kaynak_paket_secimi` null döner; Matching başlatılabilir (zorunlular onaylıysa); kaynak paket Matching'i engellemez |
| T88 | Aynı dilekçe için API'nin girdiye koyduğu kaynak analiz ile servisin geçerlilikte beklediği analiz | Her zaman aynı (tek fonksiyon, U34); eski sürüme ait onaylı analiz hiçbir zaman seçilmez |

---

## 9. Açık kararlar

| # | Konu | Not |
|---|---|---|
| A1 | **Eşik altı çiftler** (kredi kuralı geçildi, ad eşiği geçilemedi) | **Danışman hocaya sorulacak.** Bu sürümde geçici olarak `belirsiz` + `esik_alti_karar_bekliyor`; davranış test edilmez. |
| ~~A2~~ | ~~Ders adı benzerliği yönteminin seçimi~~ | **Kapandı:** M21, `kelime-jaccard-0.1` (§3.1, §7.4) |
| ~~A3~~ | ~~İçerik bileşenlerinin ağırlıkları ve embedding modeli~~ | **Kapandı (10 Aralık):** M23, `turkish-e5-large` (§3.2, §7.5). Ağırlıklar eşit kalır (U31); konular ve çıktılar için veri geldiğinde yeniden bakılabilir. |
| A4 | Tolerans değerleri ve genel ad listesinin genişletilmesi | Test setinin ayar bölümüyle |
| ~~A5~~ | ~~M14'ün ekip onayı~~ | **Kapandı (9 Aralık):** Miray ve Meryem onayladı; sonuçlar `petition_courses.id`'ye bağlanır. Öğrencinin seçtiği çift doğru kabul edilmez, Matching kendi kurallarıyla öneri üretir. |
| A6 | Ondalıklı yerel kredi (örn. 2,5) | Parser tam sayı üretir (U6); gerçek veride ondalıklı krediler `kaynak_kredi_yok` ile `belirsiz` oluyor (test bölümünde 6 çift). Parser'a dokunulmaz (M19); konu Meryem ve danışmanla konuşulacak. |

---

## 10. Uygulama kararları (8–9 Aralık 2026, Matching v0.1 ile birlikte) [KARARLAŞTIRILDI]

Matching v0.1 yazılırken sözleşmenin ayrıntı vermediği noktalarda verilen kararlar. Hepsi kodda uygulanmıştır.

### 10.1 Giriş

| # | Konu | Karar |
|---|---|---|
| U1 | `girdi_olustur` imzası | `girdi_olustur(petition_id, ciftler, belgeler, alan_kaynaklari=None) -> MatchingGirdisi`. `belgeler`: `List[Tuple[GirdiBelgesi, TranskriptCiktisi \| DersPaketiCiktisi]]` (onaylı görünüm, Parser modelleriyle). `alan_kaynaklari` isteğe bağlıdır; verilmezse her alan `"parser"` kabul edilir. |
| U2 | Rol ile Parser çıktı türü uyuşmazlığı | Programlama hatasıdır: `ValueError`. Hata kodu yoktur. |
| U3 | Aynı `analiz_id` girdide iki kez | Programlama hatasıdır: `ValueError`. |
| U4 | `GirdiBelgesi.sozlesme_surumu` | Serbest metin; `"1.1"` dışındaki değer G3'te `sozlesme_surumu_desteklenmiyor` ile reddedilir. |
| U5 | Kaynak transkript sayısı | Tam olarak 1 olmalı; hiç yoksa veya birden fazlaysa `onay_gecersiz`. |
| U6 | Yerel kredi tipi | Sıkı tam sayı; `3.5` gibi `3.0` da reddedilir (Parser zaten tam sayı üretir). |
| U7 | `alan_kaynaklari` | Bilinmeyen alan adı (örn. `akts`) reddedilir. |
| U8 | `acik_uyarilar` | Parser çıktısındaki, `ders_kodu` alanı o dersle eşleşen uyarı kodları olduğu gibi taşınır. Yalnızca bilgi amaçlıdır; Matching bunlarla karar vermez. |
| U9 | Kanıtlar | Transkriptin tek satır kanıtı, transkriptten gelen ve değeri dolu olan her alana (kod, ad, yerel kredi, not, dönem) yazılır. Parser kanıtı `null` ise (kişisel veri) kanıt yazılmaz, başka yerden üretilmez. İçerik alanlarının kanıtları paketteki alan bazlı kanıtlardan olduğu gibi alınır. `akts` kanıtı taşınmaz. |

### 10.2 Eşleme ve içerik

| # | Konu | Karar |
|---|---|---|
| U10 | C5 (çift tekrarı) | Parser'ın `ders_kodu_normallestir` fonksiyonuyla normalleştirilmiş kodlarla yapılır ("bil 101" ile "BIL101" tekrardır). C1'de elenen çiftler C5'e girmez. Kontrol sırası: C1 → C5 → C2 → C3 → C4. |
| U11 | Kaynak pakette aynı kodlu birden fazla ders | İçerik alınmaz; `kaynak_icerik_yok` uyarısı. |
| U12 | İçerik uyarıları | `kaynak_icerik_yok` ve `hedef_icerik_eksik` yalnızca üç içerik alanının (açıklama, konular, çıktılar) **hepsi** boşsa verilir. Eşleşen kaynak paket dersi yoksa da `kaynak_icerik_yok`. Kısmen boş alanlar `icerik_bilesenleri` içinde `null` olarak görünür. |

### 10.3 Skor ve kural

| # | Konu | Karar |
|---|---|---|
| U13 | Türkçe küçük harf | Ad karşılaştırmasında Türkçe küçük harfe çevrildikten sonra `ı` ve `i` aynı harf sayılır. Böylece İngilizce ders adları ("INTRODUCTION" / "Introduction") da eşit çıkar. (§3.1'e de işlendi.) |
| U14 | Ad–içerik çelişkisi | Yalnızca tek yön: ad eşiği geçildi ama içerik düşük. Ters yönde ad eşiği geçilmediği için öneri zaten `kabul` olamaz. |
| U15 | ΔK ≤ −2 | `ad_benzerligi = null` (hesaplanmaz). Gerekçede ad benzerliğinin kullanılmadığı belirtilir. |
| U16 | Yuvarlama ve gerekçe | Skorlar ve eşiğe yakınlık farkı 4 basamağa yuvarlanır. Gerekçede sayılar 4 basamakla yazılır ("0,5040 > 0,50"). Pozitif ΔK "+1" biçiminde yazılır. Ret gerekçesine, içerik benzerliği hesaplanmışsa bilgi amaçlı eklenir. |
| U17 | `icerik_yontemi` | Hiçbir çiftte içerik benzerliği hesaplanmadıysa `null`, en az birinde hesaplandıysa yöntemin adı. |
| U18 | Sonuç tutarlılığı | `manuel_inceleme` sonucunda neden dolu ve öneri boş olmalı; `degerlendirildi` sonucunda öneri, uygulanan kural ve gerekçe dolu olmalı; `icerik_karsilastirmasi_yapildi`, `icerik_benzerligi`nin dolu olmasıyla tutarlı olmalı. |

### 10.4 Parser ve API için açık noktalar (Matching'i etkilemez)

1. Parser'dan yapılan her import `app/agents/parser/__init__.py` üzerinden `pdfplumber`'ı yükler; Matching bu pakete dolaylı olarak bağımlıdır.
2. Parser modeli başarısız ayrıştırmada ders listesinin boş olmasını şart koşar; "başarısız ayrıştırma + elle girilen dersler" durumu bu modelle gösterilemez. Matching bu durumu her zaman kullanılamaz sayar. API'nin bu durumu nasıl ele alacağı Meryem'de.
3. Öğretim elemanı ders eklerse birleştirilmiş görünümdeki sıra ham çıktıdaki sıradan farklı olabilir; `ders_sirasi`'nin hangi listeye göre verileceğini API netleştirmeli.

### 10.5 Matching v0.2 kararları (10 Aralık 2026)

| # | Konu | Karar |
|---|---|---|
| U19 | Ders numarası tipi | Sondaki numara tam sayı olarak saklanır ve karşılaştırılır: "Programlama 01" ile "Programlama 1" aynı numaradır. Gerekçede sayı olarak yazılır ("(1 / 2)"). |
| U20 | Roma rakamı sınırı | Yalnızca adın sonunda ayrı kelime olarak geçen I–IV çevrilir (§3.1). |
| U21 | M20 ve eksik kredi | Kredi hesaplanamasa da M20 uygulanır; `kaynak_kredi_yok` ve `ders_numarasi_farkli` birlikte yazılabilir. ΔK ≤ −2 ise yalnızca `ret` (neden yazılmaz). |
| U22 | Neden sırası | `belirsizlik_nedenleri` enum sırasıyla yazılır: `kaynak_kredi_yok`, `genel_ders_adi`, `ders_numarasi_farkli`, `esik_alti_karar_bekliyor`, `esige_yakin`, `ad_icerik_celiskisi` (§4.2 ve §5 aynı sırada). |

### 10.6 Matching v0.3 kararları: içerik modeli (10 Aralık 2026)

| # | Konu | Karar |
|---|---|---|
| U23 | Kodlayıcı arayüzü | `Kodlayici` (Protocol): `ad: str` ve `kodla(metinler: List[str]) -> Sequence[Sequence[float]]`. `eslestir(..., kodlayici=...)` ile verilir. Matching `torch`, `sentence-transformers` veya `numpy` içe aktarmaz. Önek kodlayıcıda eklenir (API tarafı). |
| U24 | Metin hazırlama | Matching yapar: açıklama `strip`; konular ve çıktılar öğe öğe `strip`, boşlar atılır, sıra korunarak `"\n"` ile birleştirilir; sonuç boşsa bileşen null. Aynı kural U12 uyarılarında da uygulanır: yalnızca boşluktan oluşan içerik "içerik yok" sayılır ve `kaynak_icerik_yok` / `hedef_icerik_eksik` verilir. |
| U25 | Toplu kodlama | Bir `eslestir` çağrısında kodlayıcı **bir kez** çağrılır; benzersiz metinler ilk görülme sırasıyla gönderilir (deterministik). Toplama sırası: çiftlerin girdideki sırası, bileşen sırası (`aciklama`, `konular`, `ciktilar`), bileşen içinde **önce kaynak, sonra hedef** metni. |
| U26 | Kosinüs | Matching vektörleri kendisi normalleştirir; sonuç 0'ın altındaysa 0; mevcut yuvarlama (4 basamak) uygulanır. |
| U27 | Model hatası | İstisna, eksik/fazla vektör, farklı boyut veya sıfır vektör → o çalıştırmada içerik **hiç** hesaplanmamış sayılır; içeriği hesaplanabilecek her çifte `icerik_modeli_yok`; çıktıda `icerik_yontemi = null`; `logging` ile ERROR düzeyinde günlük. Kısmi skor yok. Matching metinleri günlüğe yazmaz; ancak kodlayıcının kendi istisna mesajı günlüğe düşer. Bu yüzden API'nin kodlayıcısı hata mesajlarına ders metni koymamalıdır. |
| U28 | Ad–içerik çelişkisi | `icerik_celiski_esigi` kapalı kalır (U14). Gerekçe: aynı adlı, komisyonca kabul edilmiş dil derslerinin içerik skoru ilgisiz dersler düzeyinde (§7.5). |
| U29 | Yöntem adı | Kodlayıcının `ad`ı aynen `icerik_yontemi` olur; üretimde `turkish-e5-large@<revision>+query`. Revision, önek, havuzlama veya `max_seq_length` değişirse ad değişir. API'deki vektör önbelleğinin anahtarı `sha256(metin) + ad`'dır (Meryem). |
| U30 | Kullanılamaz kodlayıcı | Matching `KullanilamayanKodlayici(neden)` sınıfını sağlar; API model kapalıysa veya yüklenemezse bunu verir → U27 davranışı. `kodlayici` verilmezse (varsayılan) v0.2 davranışı sürer (testler ve geriye uyum). `kodlayici` ile `icerik_yontemi` birlikte verilemez. |
| U31 | Bileşen ağırlıkları | Eşit ağırlık (değişmedi). Konular ve çıktılar henüz veriyle doğrulanmadı. |
| U32 | Sürümler | `MATCHING_SURUMU = "matching-0.3.0"`; `MATCHING_SOZLESME_SURUMU = "1.1"` (yeni uyarı kodu). Veritabanında migration gerekmez: `uyarilar` JSON sütunudur ve CHECK kısıtı yoktur; içerik alanları 0–1 aralığındadır (Miray teyit etti). Sürüm 1.1'e `f16c88d` ile geçti. `app/core/matching_servis.py` henüz kendi `SOZLESME_SURUMU = "1.0"` sabitini kullanıyor; `matching` → `backend` PR'ında bu sabit `MATCHING_SOZLESME_SURUMU`'ndan alınacak ve `tests/test_matching_veritabani.py` satır 43 ile `tests/matching_yardimcilar.py` satır 87 sabite bağlanacak (Aslı ve Miray, aynı commit'te). Miray `calistirmayi_tamamla`'ya çıktı sürümü = kayıt sürümü kontrolü ekliyor. |
| U33 | ΔK ≤ −2 çiftlerde içerik | Öneri ad benzerliğine bakılmadan `ret` olsa da içerik benzerliği (v0.2'deki gibi) hesaplanır ve kodlanır; yalnızca bilgi amaçlıdır (M7). |

### 10.7 Kaynak ders paketi kuralı (11 Aralık 2026; Meryem kararı, Aslı önerisi)

Matching algoritması ve çıktı şeması değişmez (`MATCHING_SURUMU = "matching-0.3.0"`, `MATCHING_SOZLESME_SURUMU = "1.1"`).

| # | Konu | Karar |
|---|---|---|
| U34 | Kaynak paketin kullanımı | Yüklenmemiş → ad + kredi ile çalışır. Yüklenmiş ve güncel sürümünün en son başarılı analizi onaylı (§2 "analiz kullanılabilir") → içerik de karşılaştırılır. Yüklenmiş ama analiz yok / işleniyor / başarısız / onaysız / onay geçersiz → içerik karşılaştırılamadı, Matching yine çalışır. Eski bir sürüme ait onaylı analiz kullanılmaz. İsteğe bağlı belge Matching'i hiçbir zaman durdurmaz. Seçim tek fonksiyondadır: `kaynak_paket_secimi` (§6.1). |
| U35 | Girdi hazırlama (API, Meryem) | API kaynak paketi girdiye yalnızca `kaynak_paket_secimi` bir analiz döndürürse koyar. Matching tarafında değişiklik yok; içerik gelmeyen çiftlerde mevcut `kaynak_icerik_yok` uyarısı ve `icerik_karsilastirmasi_yapildi = false` geçerlidir (T20). G2 güvenlik ağı olarak kalır. |
| U36 | Geçerlilik (servis, Miray) | Matching sonucu çalıştırıldığı andaki belge ve analiz sürümlerine bağlıdır. Koşul (f): kaynak paketin güncel sürümü değişirse (yokken yüklenmesi dahil) `kaynak_paket_surumu_degisti`; sürüm aynı kalıp seçilecek analiz değişirse (onaylanması, onayının geçersizleşmesi, onaylı yeni analiz) `kaynak_paket_analizi_degisti`. Yeni sürümün analizi henüz tamamlanmamış olsa bile eski sonuç geçersizdir. Kaynak paket hiç yüklenmemişse sonuç geçerli kalır. |
| U37 | Kayıt | Çalıştırma, başlatıldığı andaki kaynak paket belge sürümünü kaydeder (`kaynak_paket_belge_surumu_id`, §6.2, öneri); kullanılan analiz §6.3'te. |
| U38 | Gösterim (frontend, Aslı) | Geçersizlik nedenleri Türkçe gösterilir: `kaynak_paket_surumu_degisti` → "Kaynak ders paketi değişti", `kaynak_paket_analizi_degisti` → "Kaynak ders paketi analizi değişti"; hoca içerikli sonuç için Matching'i yeniden çalıştırır. İçerik karşılaştırılamadıysa nedeni Parser analiz durumundan türetilir ("kaynak paket yüklenmedi" / "kaynak paket analizi onaylanmadı"). |
