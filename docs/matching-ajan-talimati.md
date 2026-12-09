# Claude Code Görev Talimatı: Matching Agent v0.1 (kural katmanı ve testler)

Bu belge, İntibak Sistemi projesinde Matching Agent'ın ilk sürümünü yazacak Claude Code oturumu içindir. Tamamını oku. Bir kural ile kendi tercihin çelişirse bu belgedeki kural geçerlidir. Belgenin veya sözleşmenin cevap vermediği bir durumda **varsayım yapma, dur ve sor.**

---

## 0. Bağlam

- Proje: KSÜ Bilgisayar Mühendisliği intibak süreçlerini çevrimiçi yürüten sistem. FastAPI + SQLAlchemy + PostgreSQL backend, React frontend.
- Ajan akışı: **Parser → öğretim elemanı onayı → Matching → Policy → öğretim elemanının nihai kararı.**
- **Parser Agent tamamlandı ve dondurulmuştur.** Sahibi Meryem'dir. Senin görevin Parser'ın ürettiği çıktıyı **tüketen** Matching Agent'ı yazmaktır.
- Matching, öğrencinin dilekçede seçtiği her **kaynak ders → KSÜ hedef ders** çiftini değerlendirir ve `kabul` / `ret` / `belirsiz` **önerisi** üretir. Nihai kararı vermez.
- Bu görevde **veritabanı, API ve frontend yoktur.** Yalnızca bağımsız bir Python modülü ve testleri yazılacak.

---

## 1. Başlamadan önce yapılacak kontroller

Aşağıdakileri sırayla çalıştır ve sonuçlarını not et. Bir kontrol beklenenden farklıysa **devam etme, bana bildir.**

1. `git branch --show-current` → beklenen: `matching` (ya da benim söylediğim Matching dalı). `main` veya `auth-test` ise **dur.**
2. `git status` → çalışma dizini temiz olmalı (`docs/matching-sozlesmesi.md` ve bu talimat dosyası dışında değişiklik yok).
3. `ls app/agents/parser/` → `__init__.py, ders_paketi.py, ortak.py, pdf_okuyucu.py, sozlesme.py, transkript.py` bulunmalı. Yoksa yanlış daldasın; **dur.**
4. `python -m pytest -q` → **başlangıç test sayısını ve sonucunu not et** (README'ye göre 934/934). Başarısız test varsa senin değişikliğinden önce de başarısız demektir; bana bildir, düzeltmeye çalışma.
5. Parser dosyalarının parmak izini al ve sakla; iş sonunda karşılaştıracaksın:
   ```
   git hash-object app/agents/parser/*.py
   ```

---

## 2. Okuma listesi (bu sırayla, tamamını)

1. `docs/matching-sozlesmesi.md` → **esas belge.** M1–M19 kararları bağlayıcıdır. §2 giriş modeli, §4 kurallar, §5 çıkış modeli, §8 test senaryoları.
2. `docs/parser-matching-entegrasyon-sozlesmesi.md` → Parser çıktısının yapısı ve sınırları (§1, §2, §4, §5, §7).
3. `app/agents/parser/sozlesme.py` → Parser'ın Pydantic modelleri. **Yalnızca oku.**
4. `app/agents/parser/ortak.py` içinde `ders_kodu_normallestir`, `normallestir`, `sadelestir` fonksiyonları. **Yalnızca oku.**
5. `tests/test_parser_sozlesme.py` → test yazım üslubu örneği.
6. `tests/conftest.py` → test ortamı (gerçek veritabanına bağlanılmaz; sen veritabanı fixture'ı kullanmayacaksın).

Okuduktan sonra koda başlamadan önce bana **5–10 maddelik kısa bir anlayış özeti** ver ve fark ettiğin çelişkileri listele. Ben onaylayınca kodlamaya geç.

---

## 3. MUTLAK KURALLAR

### 3.1 Parser'a dokunulmaz (sözleşme M19)

Bu, görevin en önemli kuralıdır.

- `app/agents/parser/` altındaki **hiçbir dosyayı** değiştirme, yeniden adlandırma, silme, biçimlendirme. Bir boşluk, bir yorum, bir import sırası bile değişmeyecek.
- `tests/test_parser_*.py`, `tests/test_pdf_okuyucu.py`, `tests/pdf_uretici.py` dosyalarını değiştirme.
- Parser'ın **kurallarını, uyarı kodlarını, uyarı seviyelerini, hata kodlarını, sürüm numaralarını, normalleştirme ve kredi okuma mantığını** değiştirme, genişletme, "düzeltme". Parser'a yeni alan, yeni enum değeri, yeni yardımcı fonksiyon **ekleme.**
- Parser'ı **yalnızca import ederek** kullan:
  - `from app.agents.parser.sozlesme import TranskriptCiktisi, DersPaketiCiktisi, TranskriptDersi, DersPaketiDersi, Kanit, UyariKodu, AyrismaDurumu`
  - `from app.agents.parser.ortak import ders_kodu_normallestir`
- **Parser çıktısına göre ilerle; Parser'ın işini tekrarlama.** Matching:
  - PDF okumaz, `pdfplumber` import etmez, `ayristir()` çağırmaz, yeniden ayrıştırma tetiklemez.
  - Parser'ın ürettiği `ders_kodu`, `ders_adi`, `yerel_kredi`, `not`, `donem` ve içerik alanlarını **olduğu gibi** okur. Yeniden normalleştirmez, düzeltmez, kırpmaz, tamamlamaz.
  - `ders_kodu` Parser tarafından **zaten normalleştirilmiştir**. Ona tekrar normalleştirme uygulama.
  - Kendi ders kodu normalleştirme kuralını **yazma.** Dilekçeden gelen (öğrencinin yazdığı) kodu Parser'ın `ders_kodu_normallestir` fonksiyonuyla normalleştir. Fonksiyon `None` dönerse kod geçersizdir (`dilekce_kodu_gecersiz`).
  - Null alanı null bırakır. Tahminle, AKTS'den, ders paketindeki başka bir değerden veya dilekçeden **doldurmaz.**
  - Parser'ın uyarılarını yeniden yorumlamaz, seviyelerini veya "engelleyici" sınıflarını yeniden tanımlamaz. Engelleyici uyarı bilgisi girdiye hazır gelir (`kapatilmamis_engelleyici_uyarilar`).
  - Parser'ın `guven_skoru` ve `akts` alanlarını Matching modellerine **taşımaz** (M5). Bu alanlar Parser modellerinde vardır; dönüştürürken bilerek dışarıda bırakılır.
  - Parser nesnelerini **değiştirmez (mutate etmez).** Gerekiyorsa yeni nesne oluşturur. Test T49 bunu doğrulayacak.
- Parser'da bir eksik, hata ya da sözleşmeyle uyumsuzluk görürsen: **Matching'de geçici çözüm yazma.** Ne gördüğünü, hangi dosya ve satırda olduğunu yazıp bana bildir. Ben Meryem'e iletirim.

### 3.2 Dokunulmayacak diğer alanlar

- `app/models.py`, `app/database.py`, `app/routers/`, `app/schemas/`, `app/core/`, `app/main.py`, `seed.py` → **dokunma.** Veritabanı ve API bu görevin dışında (tabloları Miray, API'yi Meryem yapacak).
- Alembic veya başka migration dosyası **oluşturma.**
- `src/` (frontend), `package.json`, `vite.config.js` → **dokunma.**
- `README.md`, `CLAUDE.md`, `.github/`, `CODEOWNERS` → **dokunma.**
- `docs/parser-matching-entegrasyon-sozlesmesi.md` → **dokunma.**
- `docs/matching-sozlesmesi.md` → kendi başına değiştirme. Sözleşmede değişiklik gerektiğini düşünüyorsan öneriyi bana yaz.

### 3.3 Bağımlılıklar ve ağ

- `requirements.txt` ve `requirements-dev.txt` dosyalarına **paket ekleme.** Yalnızca standart kütüphane, `pydantic==2.7.1` ve `pytest` kullan. (`rapidfuzz`, `sentence-transformers`, `torch`, `numpy` vb. yok.)
- Embedding modeli **indirme, kurma, çağırma.** İçerik benzerliği bu sürümde arayüz + test için sahte (sabit değer döndüren) yöntemle çalışacak.
- İnternete erişen kod yazma.

### 3.4 Git

- `commit`, `push`, `merge`, `rebase`, `reset`, `checkout`/`switch`, `stash`, dal oluşturma/silme **yapma.** Bütün git yazma işlemlerini ben onaylayıp ben yapacağım.
- `git status`, `git diff`, `git log`, `git hash-object` gibi okuma komutları serbest.

### 3.5 Var olan testler

- Mevcut 934 test **bozulmayacak.** Senin değişikliğinden sonra `python -m pytest -q` hepsini ve yeni testleri geçmeli.
- Mevcut bir testi geçirmek için o testi veya test edilen kodu **değiştirme.** Bozulma olursa dur ve bildir.

---

## 4. Parser çıktısını nasıl okuyacaksın (birebir alan adlarıyla)

Parser modelleri `app/agents/parser/sozlesme.py` içindedir. Hepsi `extra="forbid"` kullanır.

**`TranskriptCiktisi`**: `sozlesme_surumu` ("1.1"), `parser_surumu`, `ayrisma_durumu` (`tamamlandi`/`kismi`/`basarisiz`), `hata_kodu`, `uyarilar`, `kurum`, `bolum`, `mevcut_agno`, `dersler: List[TranskriptDersi]`, `belge_turu` ("transkript").

**`TranskriptDersi`**: `ders_kodu` (≤30, normalleştirilmiş, null olabilir), `ders_adi` (≤300, null olabilir), `yerel_kredi` (int 0–30 | null), `akts` (**Matching'e taşınmaz**), `guven_skoru` (**Matching'e taşınmaz**), `not_` (Python'da `not_`, JSON'da `not`; ≤10), `donem`, `kanit`. Kod ve ad aynı anda null olamaz (Parser doğrular).

**`DersPaketiCiktisi`**: aynı ortak alanlar + `dersler: List[DersPaketiDersi]`, `belge_turu` ("ders_bilgi_paketi").

**`DersPaketiDersi`**: `ders_kodu`, `ders_adi`, `yerel_kredi`, `akts` (taşınmaz), `guven_skoru` (taşınmaz), `ders_aciklamasi` (str | null), `haftalik_konular` (List[str] en az 1 | null), `ogrenme_ciktilari` (List[str] en az 1 | null), `alan_kanitlari`. Ders paketinde `not` ve `donem` **yoktur.**

Dikkat edilecekler:

- Bulunamayan liste alanı **boş liste değil null**'dır. `[]` ile `None`'ı ayırt et; Matching de `None`'ı `[]`'e çevirmesin.
- `not` alanını Python'da `ders.not_` ile oku. JSON üretirken Parser'ın `sozlesme_json()` yöntemini kullan, kendi alias mantığını yazma.
- KSÜ hedef paketi ve öğrencinin önceki okulunun paketi **aynı Parser modeliyle** (`DersPaketiCiktisi`) gelir. Hangisinin hangisi olduğunu Parser değil, girdideki `GirdiBelgesi.rol` söyler (`kaynak_transkript` / `kaynak_ders_paketi` / `hedef_ders_paketi`).
- `ders_sirasi`, ilgili Parser çıktısındaki `dersler` listesinin **0 tabanlı sırasıdır.** Parser'a sıra alanı ekleme.
- "Onaylı veri" = ham Parser çıktısı + öğretim elemanı düzeltmeleri. Bu birleştirmeyi API yapacak; sana birleştirilmiş hâli Parser modelleriyle (`TranskriptCiktisi` / `DersPaketiCiktisi`) ve onay bilgisi `GirdiBelgesi` alanlarıyla gelir. Düzeltme birleştirme mantığı **yazma.**
- Hangi alanın öğretim elemanınca düzeltildiği bilgisi (`alan_kaynaklari`) API'den gelir. Testlerde elle ver; bilinmiyorsa varsayılan `"parser"`.

---

## 5. Yazılacak dosyalar ve sorumlulukları

Hepsi `app/agents/matching/` altında. Adlandırma Parser'daki gibi **Türkçe ve snake_case.** Docstring ve yorumlar Türkçe.

| Dosya | İçerik |
|---|---|
| `__init__.py` | Modül açıklaması (Matching ne yapar, ne yapmaz; M19 notu) ve dışa açık fonksiyonlar: `girdi_olustur`, `eslestir` |
| `sozlesme.py` | Sözleşme §2 ve §5'teki bütün Pydantic modelleri ve enum'lar: `MatchingGirdisi`, `DilekceCifti`, `GirdiBelgesi`, `KaynakDers`, `HedefDers`, `MatchingAyarlari`, `MatchingCiktisi`, `CiftSonucu`, `IcerikBilesenleri`, `KuralKodu`, `BelirsizlikKodu`, `MatchingUyariKodu`, `ManuelIncelemeNedeni`, `GirdiHataKodu`, `Oneri`, `SonucTuru`. `MATCHING_SOZLESME_SURUMU = "1.0"`, `MATCHING_SURUMU = "matching-0.1.0"`. Bütün modeller `ConfigDict(extra="forbid")`. Sayısal aralıklar `Field(ge=, le=)` ile. |
| `girdi.py` | `girdi_olustur(...) -> MatchingGirdisi`: onaylı Parser çıktıları (`TranskriptCiktisi`, `DersPaketiCiktisi` listeleri), her biri için `GirdiBelgesi` bilgisi ve dilekçe çiftlerinden girdiyi kurar. G1–G5 kontrolleri burada; sağlanmazsa `GirdiHatasi(kod)` istisnası. Transkript dersi ↔ kaynak paket dersi birleştirmesi **aynı `ders_kodu` ile** burada (M3; kodsuz derste birleştirme yapılmaz). Parser nesnelerini değiştirmez. |
| `eslestirme.py` | Dilekçe çiftini Parser derslerine eşleme (C1–C5, M15): kod normalleştirme **yalnızca** `ders_kodu_normallestir` ile; ada göre arama yok; birden fazla eşleşme → manuel inceleme; tekrar eden çiftler → hepsi manuel inceleme. |
| `benzerlik.py` | `AdBenzerligiYontemi` ve `IcerikBenzerligiYontemi` arayüzleri (`typing.Protocol` veya soyut sınıf; her birinin `ad: str` özelliği ve `hesapla(...)` yöntemi). Varsayılan ad yöntemi: §6.3. İçerik için yalnızca `SabitIcerikYontemi` (testler için verilen değeri döndürür) ve `IcerikYok` (her zaman None). Gerçek embedding **yok.** |
| `kurallar.py` | Saf fonksiyonlar, modele ve I/O'ya bağımlılık yok: `delta_k`, kredi kuralı tablosu, eşik kontrolü, belirsizlik kontrolleri, genel ad kontrolü, gerekçe metni üretimi. |
| `ajan.py` | `eslestir(girdi, ad_yontemi, icerik_yontemi, ayarlar) -> MatchingCiktisi`: her çift için eşleme → skorlar → kural → belirsizlik → gerekçe. Dilekçedeki her çift için **tam olarak bir** `CiftSonucu`. |

`girdi_olustur` ve `eslestir` dışındaki fonksiyonları `_` ile başlatarak iç kullanıma bırak. Veritabanı, FastAPI, SQLAlchemy **import etme.**

---

## 6. İş kuralları (sözleşmeden özet; çelişkide sözleşme geçerli)

### 6.1 Kredi kuralı (M2, M7)

`delta_k = kaynak.yerel_kredi − hedef.yerel_kredi` → **yön kesin: kaynak eksi hedef.**

| Koşul | Öneri | `uygulanan_kural` |
|---|---|---|
| Kaynak veya hedef kredi null | `belirsiz` (`kaynak_kredi_yok`) | `kredi_hesaplanamadi` |
| ΔK ≤ −2 | `ret` (ad benzerliğine bakılmaz) | `dk_eksi_iki_ve_alti` |
| ΔK = −1 ve ad ≥ 0,70 | `kabul` | `dk_eksi_bir` |
| ΔK ≥ 0 ve ad > 0,50 | `kabul` | `dk_sifir_veya_arti` |
| ΔK = −1 ve ad < 0,70, ya da ΔK ≥ 0 ve ad ≤ 0,50 | **A1**: geçici `belirsiz` (`esik_alti_karar_bekliyor`) | ilgili ΔK kuralı |

- Eşikler **yalnızca `ad_benzerligi`**'ne uygulanır. `icerik_benzerligi` hiçbir eşiğe girmez.
- Sınırlar: ΔK ≥ 0 iken **kesin büyük** (0,50 → kabul değil, 0,51 → kabul). ΔK = −1 iken **büyük eşit** (0,70 → kabul).
- Eşikleri sabit olarak `kurallar.py` içinde tanımla (`AD_ESIGI_DK_SIFIR_VE_ARTI = 0.50`, `AD_ESIGI_DK_EKSI_BIR = 0.70`). Ayarlanabilir yapma; kural tablosu ekip kararıdır.
- Kayan nokta karşılaştırmasında sınır hatası olmaması için skorları karşılaştırmadan önce **4 basamağa yuvarla** ve aynı yuvarlanmış değeri çıktıya yaz.
- **Öncelik:** ΔK ≤ −2 ise her durumda `ret`. Diğer durumlarda herhangi bir belirsizlik nedeni varsa öneri `kabul` **olamaz**, `belirsiz` olur.

### 6.2 Belirsizlik nedenleri (M9, M17)

| Kod | Ne zaman | Bu sürümde |
|---|---|---|
| `kaynak_kredi_yok` | Kaynak veya hedef kredi null | açık |
| `genel_ders_adi` | §6.4 | açık |
| `esik_alti_karar_bekliyor` | A1 durumu | açık (geçici) |
| `esige_yakin` | `abs(ad − eşik) ≤ ayarlar.esik_yakinlik_toleransi` | tolerans `None` iken **kapalı** |
| `ad_icerik_celiskisi` | ad eşiği geçildi ama `icerik_benzerligi < ayarlar.icerik_celiski_esigi` | eşik `None` iken **kapalı**; açıldığında ayrıca `icerik_uyumsuzlugu` uyarısı |

`belirsizlik_nedenleri` listesi **sabit bir sırayla** (enum tanım sırası) yazılsın; aynı girdi her zaman aynı çıktıyı versin.

### 6.3 Ders adı benzerliği (M7, A2): varsayılan yöntem

Yöntem adı: `"metin-difflib-0.1"`. Yalnızca standart kütüphane.

1. Karşılaştırma için **geçici** normalleştirme (Parser değerini değiştirmeden, yeni bir string üzerinde):
   - Unicode NFC, baştaki/sondaki ve fazla boşlukları temizle.
   - **Türkçe küçük harf:** Önce `İ → i`, `I → ı` dönüşümünü yap, sonra `.lower()`. Python'un düz `.lower()` / `.casefold()` fonksiyonu "I"yı "i" yapar; Türkçede bu yanlıştır.
   - Noktalama ve tireyi boşluğa çevir.
   - Sondaki roma rakamlarını sayıya çevir: `i/ı → 1`, `ii/ıı → 2`, `iii/ııı → 3`, `iv/ıv → 4` (yalnızca ayrı bir sözcük olarak sonda geçerse).
2. Normalleştirilmiş iki ad birebir eşitse **1.0.**
3. Değilse `difflib.SequenceMatcher(None, a, b).ratio()`.

Kurallar:

- `token_set_ratio` veya alt küme mantığıyla çalışan bir yöntem **kullanma.** "Programlama" ile "Nesne Yönelimli Programlama" 1,00 **almamalı** (T27).
- Parser'ın `sadelestir` fonksiyonunu kullanmak istersen kullanabilirsin (yalnızca çağırarak). Ama İ/ı ayrımını kaybettiğini bil ve testlerde T25–T27'yi geçtiğinden emin ol.
- Yöntem `AdBenzerligiYontemi` arayüzünün arkasında olmalı ki ileride değiştirilebilsin.

### 6.4 Genel ders adı (M17)

- `MatchingAyarlari.genel_ad_ifadeleri` varsayılanı: `["seçmeli", "seçmeli ders", "mesleki seçmeli", "teknik seçmeli", "alan dışı seçmeli", "proje", "staj"]`.
- Kontrol: ad §6.3'teki normalleştirmeden geçirilir, **sondaki sayı atılır**, sonuç listedeki bir ifadeye (aynı normalleştirmeden geçmiş hâliyle) **birebir eşitse** genel addır.
- Kaynak **veya** hedef ad genelse → `belirsiz` (`genel_ders_adi`).
- "Bitirme Projesi" genel ad **değildir** (birebir eşit değil) (T29).

### 6.5 Çift eşleme (M14, M15, M16, M4, M10)

- Değerlendirilecek tek şey **dilekçedeki çiftlerdir.** Transkriptte olup dilekçede olmayan derslere dokunma; çıktıda yer almazlar (T46).
- Hedef arama, alternatif aday önerme, en iyi hedefi seçme **yok.**
- Kod eşleme yalnızca `ders_kodu_normallestir(dilekce_kodu) == parser_dersi.ders_kodu` ile. Ada göre yedek arama **yok** (T40).
- Sıra: C1 (dilekçe kodu yok/geçersiz) → C5 (çift tekrarı) → C2 (kaynak transkriptte yok/birden fazla) → C3 (hedef pakette yok/birden fazla) → C4 (eşlenen derslerden birinin adı null). İlk sağlanmayan koşul manuel inceleme nedeni olur.
- Kaynak dersin içeriği: transkript dersiyle **aynı `ders_kodu`na** sahip kaynak paket dersi varsa oradan, yoksa içerik null ve `kaynak_icerik_yok` uyarısı.
- Kaynak dersin kredisi, notu ve dönemi **transkriptten** gelir (M6). Paketteki kredi hiçbir hesaba girmez.
- Öğrencinin dilekçeye yazdığı ad, AKTS ve not **kullanılmaz** (T48).

### 6.6 İçerik benzerliği (M8)

- Bileşenler: `aciklama`, `konular`, `ciktilar`. Bir bileşen yalnızca iki tarafta da veri varsa hesaplanır; yoksa `None`.
- `icerik_benzerligi`: hesaplanan bileşenlerin **eşit ağırlıklı ortalaması**; hiçbiri yoksa `None`. (Ağırlıklar A3 ile sonra ayarlanacak.)
- `icerik_karsilastirmasi_yapildi = icerik_benzerligi is not None`.
- İçerik skoru öneriyi **değiştirmez** (eşik yok); yalnızca raporlanır ve gerekçede "bilgi amaçlı" diye geçer. Tek istisna: `icerik_celiski_esigi` ayarı açıksa `ad_icerik_celiskisi`.

### 6.7 Gerekçe metni

Şablonla, Türkçe, tek cümle. Sayılar virgüllü, 2 basamak. Örnekler:

- `"Kredi farkı 0; ders adı benzerliği 0,82 > 0,50. İçerik benzerliği 0,77 (bilgi amaçlı)."`
- `"Kredi farkı −2; kaynak kredisi hedef kredisinden en az 2 düşük."`
- `"Kredi hesaplanamadı: kaynak dersin yerel kredisi yok."`
- `"Kredi farkı −1; ders adı benzerliği 0,65 < 0,70. Eşik altı durumlar için karar bekleniyor."`

Gerekçeye kişisel veri, dosya yolu ve ham PDF metni **yazılmaz.**

---

## 7. Testler

### 7.1 Dosyalar

- `tests/test_matching_sozlesme.py` → modeller, `extra="forbid"`, aralıklar (T19, T52–T54).
- `tests/test_matching_kurallar.py` → kredi kuralı, eşikler, belirsizlik, genel ad, normalleştirme (T01–T18, T25–T29, T50–T51).
- `tests/test_matching_girdi.py` → onay ve girdi kontrolleri (T22, T30–T35, T55–T56).
- `tests/test_matching_eslestirme.py` → çift eşleme ve uçtan uca `eslestir` (T20–T24, T40–T49, T57).

### 7.2 Yazım kuralları

- Her test sözleşmedeki numarayı taşısın: fonksiyon adında ya da `pytest.mark.parametrize` `ids`'inde (`T04_dk_eksi_bir_yon_kontrolu` gibi).
- Kural testlerinde skorlar **sabit** verilir (sahte ad ve içerik yöntemleri). Gerçek benzerlik yöntemi yalnızca T25–T28'de kullanılır.
- Testler veritabanı, TestClient, PDF veya ağ **kullanmaz.** Parser çıktılarını `TranskriptCiktisi.model_validate({...})` ile elle kur (`tests/test_parser_sozlesme.py`'deki `_ders()` / `_cikti()` üslubu).
- **A1 testleri (T05, T10, T12, T16):** yalnızca `oneri != "kabul"` kontrol edilir. Önerinin `ret` mi `belirsiz` mi olduğunu **test etme** (danışman kararı bekleniyor).
- **T49 (Parser dokunulmazlığı):** `girdi_olustur` ve `eslestir` çağrılmadan önce Parser çıktılarının `sozlesme_json()` değerini `copy.deepcopy` ile sakla. Çağrıdan sonra birebir eşit olduğunu doğrula.
- **T57 (determinizm):** aynı girdiyle iki çalıştırmanın `model_dump()` çıktıları birebir eşit.
- Bir senaryo sözleşmede tanımlı ama uygulanamıyorsa testi silme veya `skip` etme; bana bildir.

---

## 8. Çalışma sırası ve kontrol noktaları

1. §1 kontrolleri → sonuçları bildir.
2. §2 okuma → anlayış özeti ve çelişki listesi → **onayımı bekle.**
3. `sozlesme.py` + `test_matching_sozlesme.py` → testleri çalıştır.
4. `kurallar.py` + `benzerlik.py` + `test_matching_kurallar.py` → testleri çalıştır.
5. `girdi.py` + `eslestirme.py` + `ajan.py` + kalan testler → testleri çalıştır.
6. Tam test: `python -m pytest -q` (eski + yeni testlerin hepsi).
7. Parser dokunulmazlık kontrolü: `git status` ve `git diff --stat` ile `app/agents/parser/` ve §3.2'deki dosyalarda **sıfır değişiklik.** `git hash-object app/agents/parser/*.py` çıktısı §1.5'teki ile birebir aynı.
8. Teslim raporu (§9).

Her adımdan sonra kısa ilerleme notu yaz. Testler başarısızsa bir sonraki adıma geçme.

---

## 9. Bitti kriterleri ve teslim raporu

Görev ancak hepsi sağlanınca biter:

- [ ] `python -m pytest -q` → başlangıçtaki testlerin tamamı + yeni Matching testleri geçiyor; atlanan (skip) veya beklenen hata (xfail) yok.
- [ ] `app/agents/parser/` altında değişiklik yok (hash'ler aynı).
- [ ] §3.2'deki dosyalarda değişiklik yok.
- [ ] `requirements*.txt` değişmedi.
- [ ] Yeni dosyalar yalnızca `app/agents/matching/` ve `tests/test_matching_*.py`.
- [ ] Hiçbir git yazma işlemi yapılmadı.

Teslim raporunda şunlar olsun:

1. Oluşturulan dosyaların listesi ve her birinin kısa açıklaması.
2. Test sonucu: önce X/X, sonra Y/Y.
3. Parser hash karşılaştırması (aynı / farklı).
4. Sözleşmeden sapma varsa: ne, neden. (Olmamalı. Varsa önce sorulmuş olmalı.)
5. Sözleşmede eksik, belirsiz veya çelişkili bulduğun noktalar.
6. Parser'da fark ettiğin ama dokunmadığın sorunlar (dosya, satır, açıklama).
7. Benim yapmam gereken git komutlarının önerisi (çalıştırmadan).

---

## 10. Sık yapılan hatalar: yapma

- Parser'daki bir fonksiyonu "küçük bir iyileştirme" için değiştirmek.
- Parser'ın `ders_kodu` değerine tekrar `upper()` / `replace()` / normalleştirme uygulamak.
- Kendi ders kodu regex'ini yazmak (`ders_kodu_normallestir` var).
- Dilekçedeki çifti bulamayınca ada göre aramak.
- Kredi null olduğunda 0 kabul etmek veya AKTS'den kredi çıkarmak.
- `None` liste alanını `[]` yapmak.
- `akts` veya `guven_skoru` alanını Matching modellerine eklemek.
- Embedding için paket kurmak veya model indirmek.
- `icerik_benzerligi`'ni kabul/ret eşiğine sokmak.
- A1 durumları için `ret` ya da `kabul` kesinleştiren test yazmak.
- `models.py`'ye tablo eklemek, router yazmak.
- Python'un düz `.lower()` fonksiyonuyla Türkçe "I"yı "i" yapmak.
- Testleri geçirmek için sözleşmedeki beklentiyi sessizce değiştirmek.
- Sormadan commit atmak.

---

## 11. Emin olmadığında

Sözleşmede yazmayan, iki şekilde yorumlanabilen ya da Parser'ın davranışıyla çelişen her durumda:

1. Dur.
2. Durumu, ilgili sözleşme maddesini ve olası seçenekleri (her birinin sonucuyla) yaz.
3. Benim cevabımı bekle.

Tahmin ederek ilerleme. Matching'in güvenilirliği Parser çıktısına sadakatine bağlıdır.
