# Claude Code Görev Talimatı: Matching Agent v0.2 (M20, M21)

Bu talimat, Matching v0.1 kodunu sözleşme **v0.4.5**'teki M20 ve M21 kararlarına uyarlamak içindir. Tamamını oku. Belgenin veya sözleşmenin cevap vermediği bir durumda **varsayım yapma, dur ve sor.**

---

## 0. Bağlam

- Matching v0.1, `matching` dalında hazır ve 1076/1076 test geçiyor. Sözleşme v0.4.3'e uyuyor.
- Sözleşme v0.4.4 iki yeni karar getirdi (v0.4.5'te de aynen geçerli):
  - **M21:** Ders adı benzerliği harf düzeyinden (`metin-difflib-0.1`) **kelime düzeyine** (`kelime-jaccard-0.1`) geçiyor.
  - **M20:** Numaralı ders kontrolü. Matematik I → Matematik II gibi çiftler artık `kabul` olamıyor, `belirsiz` oluyor.
- Neden: gerçek komisyon kararlarıyla yapılan ölçümde mevcut yöntem, komisyonun reddettiği 10 çiftin 7'sine `kabul` diyor. Yeni yöntemle bu sayı 2'ye iniyor (sözleşme §7.4).
- Bu görevde veritabanı, API ve frontend **yok**. Sözleşme §6 (tablolar) Miray'ın işidir; ona dokunma.

---

## 1. Mutlak kurallar

`docs/matching-ajan-talimati.md` **§3'teki bütün kurallar aynen geçerlidir.** Özetle:

- `app/agents/parser/` altında **hiçbir** değişiklik yok. Parser yalnızca import edilir.
- `app/models.py`, `app/routers/`, `app/schemas/`, `app/core/`, `app/main.py`, migration dosyaları, `src/`, `README.md`, `CLAUDE.md` → dokunma.
- `requirements*.txt` → paket ekleme. Yalnızca standart kütüphane ve mevcut paketler.
- Embedding modeli indirme veya kurma.
- Git yazma işlemi yok (commit, push, merge, dal değiştirme). Okuma komutları serbest.
- `docs/matching-sozlesmesi.md` dosyasını değiştirme. Sözleşmede değişiklik gerekiyorsa bana yaz.
- Mevcut testlerin **beklenen sonuçlarını** testi geçirmek için değiştirme. Sözleşme v0.4.5 ile çelişen bir test varsa dur ve bildir.

---

## 2. Başlamadan önce

1. `git branch --show-current` → `matching` olmalı.
2. `git status` → yalnızca bu talimat dosyası ve (varsa) yok saydığımız `.claude/` ile web sitesi HTML dosyası görünmeli.
3. `head -5 docs/matching-sozlesmesi.md` → **v0.4.5** yazmalı. Yazmıyorsa **dur**, sözleşme güncellenmemiş demektir.
   v0.4.5'in v0.4.4'e göre farkları (M22, geçerlilik koşulu (e), `girdi_ciftleri` anahtarları, `baslatan_id`) yalnızca veritabanı tarafını (§6, Miray) ilgilendirir; bu görevi **etkilemez.**
4. `python -m pytest -q` → başlangıç sayısını not et (beklenen 1076/1076).
5. `git hash-object app/agents/parser/*.py` → parmak izlerini sakla.

Sonra sözleşmenin şu bölümlerini oku: **§0 M20 ve M21, §3.1, §4.2, §5 (`BelirsizlikKodu`), §7.4, §8.4 (T25–T29, T58–T63), §10 U15.** Kısa bir anlayış özeti ver ve onayımı bekle.

---

## 3. Yapılacaklar

### 3.1 Kelime tabanlı ad benzerliği (M21), `benzerlik.py`

Yeni bir `AdBenzerligiYontemi` uygulaması: `KelimeJaccardYontemi`, `ad = "kelime-jaccard-0.1"`.

1. Adı mevcut `_ad_normallestir` ile normalleştir (Türkçe küçük harf, ı/i eşitleme, noktalama, sondaki roma rakamı → sayı). Bu fonksiyon zaten var; **yeniden yazma.**
2. Kelimelere ayır. **Sondaki sayı** ayrı tutulur ve benzerliğe girmez.
3. Dolgu kelimelerini at: `ve`, `ile`, `için`, `seç`, `seçmeli`. Bu listeyi **normalleştirilmiş** hâlleriyle karşılaştır (normalleştirme ı/i'yi eşitlediği için "için" → "icin" gibi biçimlere dikkat et; listeyi de aynı normalleştirmeden geçir).
4. Kalan kelimelerin **kümeleri** üzerinden Jaccard: `|A ∩ B| / |A ∪ B|`. İki küme de boşsa **0.0**.
5. Kökleştirme **yok**. "programlama" ile "programlamaya" farklı kelimedir.

Varsayılanı değiştir: `eslestir` çağrısında ad yöntemi verilmezse kullanılan varsayılan artık `KelimeJaccardYontemi` olsun. **`MetinDifflibYontemi` silinmesin**, yalnızca varsayılan olmaktan çıksın (karşılaştırma için kalır).

Sondaki sayıyı bulan mantığı M20 de kullanacak. Bunu **tek bir yardımcı fonksiyonda** yaz, iki yerde ayrı ayrı yazma.

### 3.2 Numaralı ders kontrolü (M20), `kurallar.py` ve `sozlesme.py`

- `BelirsizlikKodu`'na `ders_numarasi_farkli` ekle. Sıra sözleşme §5'teki gibi: `kaynak_kredi_yok`, `genel_ders_adi`, **`ders_numarasi_farkli`**, `esik_alti_karar_bekliyor`, `esige_yakin`, `ad_icerik_celiskisi`.
- Koşul: normalleştirilmiş **iki ad da** bir numarayla bitiyor **ve** numaralar farklı.
- Yalnızca biri numaralıysa kontrol **uygulanmaz** (T59).
- Bu bir belirsizlik nedenidir: varsa öneri `kabul` olamaz, `belirsiz` olur. Mevcut öncelik kuralı aynen geçerli: **ΔK ≤ −2 ise her durumda `ret`** (T60).
- Kontrol, kullanılan ad yönteminden bağımsız çalışmalı (difflib seçilse de uygulanır).
- Gerekçeye bir cümle ekle, örneğin: `"Ders numaraları farklı (1 / 2); otomatik kabul önerilmez."`

### 3.3 Gerekçe düzeltmesi (U15)

Sözleşme U15: ΔK ≤ −2 gerekçesinde ad benzerliğinin bu kuralda kullanılmadığı belirtilmeli. Bugünkü metin bunu söylemiyor. Örnek: `"Kredi farkı −2; kaynak kredisi hedef kredisinden en az 2 düşük. Ders adı benzerliği bu kuralda kullanılmaz."`

### 3.4 Sürüm

`MATCHING_SURUMU = "matching-0.2.0"`. `MATCHING_SOZLESME_SURUMU` **değişmez** (`"1.0"`); giriş/çıkış modellerinin yapısı değişmiyor, yalnızca yeni bir kod değeri ekleniyor.

---

## 4. Testler

Yeni testleri mevcut dosyalara ekle (yeni test dosyası açma):

| Test | Dosya | Beklenen |
|---|---|---|
| T58 | `test_matching_kurallar.py` | "Matematik I" / "Matematik II", ΔK 0 → ad 1,00, öneri `belirsiz`, neden `ders_numarasi_farkli` |
| T59 | aynı | "Görsel Programlama I" / "Görsel Programlama", ΔK +1 → `kabul` |
| T60 | aynı | "Fizik I" / "Fizik II", ΔK −2 → `ret` |
| T61 | aynı | "Sistem Analizi ve Tasarımı" / "Algoritma Analizi ve Tasarımı" → ad **0,5**, ΔK +1 → `kabul` **değil** |
| T62 | aynı | "Veri Yapıları ve Algoritma" / "Veri Yapıları" → ad **0,6667**, ΔK +2 → `kabul` |
| T63 | aynı | "Bilgisayar Programlama I" / "Bilgisayar Programlamaya Giriş" → ad **0,25** |

Ek olarak:

- T25, T26, T27, T28, T29 **yeni varsayılan yöntemle de** geçmeli. T27'de ("Programlama" / "Nesne Yönelimli Programlama") beklenen değer 1/3.
- İki adın tamamen noktalamadan oluştuğu durum ("-" / "."): yeni yöntemle ad benzerliği **0.0** olmalı. Bunu test et.
- M20 kontrolünün `MetinDifflibYontemi` ile de çalıştığını gösteren bir test.
- `uygulanan_kural`, `belirsizlik_nedenleri` sırası ve gerekçe metni için en az birer test.
- Mevcut testlerden biri eski difflib değerlerine bağlıysa: **beklenen değeri değiştirmeden önce** hangi test, neden ve yeni değer ne olacak, bana yaz.

---

## 5. Bitti kriterleri ve teslim raporu

- [ ] `python -m pytest -q` → bütün testler geçiyor; skip/xfail yok.
- [ ] Parser parmak izleri başlangıçtakiyle aynı.
- [ ] Yalnızca `app/agents/matching/` ve `tests/test_matching_*.py` dosyaları değişti.
- [ ] `requirements*.txt` ve sözleşme değişmedi.
- [ ] Git yazma işlemi yapılmadı.

Teslim raporu:

1. Değişen dosyalar ve her birinde ne değişti.
2. Test sonucu: önce X/X, sonra Y/Y.
3. Parser parmak izi karşılaştırması.
4. Beklenen değeri değişen mevcut test varsa listesi ve gerekçesi (önceden onaylanmış olmalı).
5. Sözleşmede belirsiz bulduğun noktalar.
6. Benim çalıştıracağım git komutlarının önerisi.
