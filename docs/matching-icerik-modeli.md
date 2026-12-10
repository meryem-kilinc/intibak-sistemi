# Matching içerik modeli seçimi (A3 → M23)

**Tarih:** 10 Aralık 2026 · **Hazırlayan:** Aslı · **Karar:** `ytu-ce-cosmos/turkish-e5-large` (Aslı ve Meryem onayı)

Bu belge yalnızca toplu sonuçları içerir. Ölçümde kullanılan test seti gerçek intibak kararlarından türetilmiştir ve repoda yer almaz; bu yüzden burada örnek satır, kurum adı veya ders çifti verilmez.

## 1. Amaç

Matching, ders adı ve kredi kurallarıyla öneri üretir (M7). İçerik benzerliği bu öneriye girmez; öğretim elemanına bilgi olarak gösterilir (M8). Sözleşmede üç aday embedding modeli vardı (§3.2). Bu çalışma, hangisinin Türkçe ders açıklamalarında daha kullanışlı skor ürettiğini gerçek veriyle seçmek için yapıldı.

## 2. Veri

- **Etiketler:** Test setinin ayar bölümü (komisyon kararları). Kişisel veri içermez; repoda değildir.
- **İçerik:** Üniversitelerin herkese açık ders kataloglarından alınan ders açıklamaları. Etiketler içerik paketine konmadı; vektörler etiket görmeden üretildi.
- **Kapsam:** İki tarafın da açıklaması bulunan 83 çift (78 kabul, 5 ret). Hedef aday havuzu: KSÜ Bilgisayar Mühendisliği kataloğundaki 114 ders.
- **Bileşen:** Yalnızca ders açıklaması. Kullanılan kataloglarda haftalık konu ve öğrenme çıktısı yoktu.
- Aynı kurumun eski ve yeni müfredatı arasındaki çiftlerde metinler neredeyse aynı olduğu için bu çiftler ayrı raporlandı.

## 3. Yöntem

Her model için açıklamalar vektöre çevrildi (sentence-transformers, `query: ` öneki iki tarafa da, normalize vektörler, kosinüs).

1. **Sıralama:** Her kabul çiftinde kaynak dersin açıklaması 114 KSÜ dersiyle karşılaştırıldı; komisyonun kabul ettiği hedefin kaçıncı sırada çıktığına bakıldı. İlk 1, ilk 3 ve MRR (ortalama ters sıra) hesaplandı; MRR için 2000 tekrarlı bootstrap ile %95 güven aralığı.
2. **Ölçek:** Birbiriyle ilgisiz KSÜ ders çiftlerinin skor dağılımı.
3. **Ayrım:** Kabul ve ret çiftlerinin skorları (AUC).

## 4. Sonuçlar: ayar bölümü

Sıralama (eski/yeni müfredat çiftleri dışındaki 33 kabul çifti):

| Model | İlk 1 | İlk 3 | MRR [%95 GA] |
|---|---|---|---|
| `intfloat/multilingual-e5-large` | 0,42 | 0,67 | 0,58 [0,44–0,71] |
| `intfloat/multilingual-e5-large-instruct` | 0,42 | 0,79 | 0,62 [0,49–0,74] |
| `ytu-ce-cosmos/turkish-e5-large` | 0,39 | 0,76 | 0,58 [0,45–0,70] |

Eski/yeni müfredat çiftlerinde (45 kabul) üç modelin MRR'si 0,76–0,77.

Skor ölçeği:

| Model | İlgisiz çiftler (%5 – medyan – %95) | Kabul çiftlerinin ortalaması |
|---|---|---|
| multilingual-e5-large | 0,82 – 0,85 – 0,89 | 0,94 |
| multilingual-e5-large-instruct | 0,79 – 0,83 – 0,89 | 0,96 |
| turkish-e5-large | 0,30 – 0,42 – 0,60 | 0,80 |

Kabul ve ret ayrımı: üç modelde de AUC ≈ 0,5 (5 ret çifti).

## 5. Değerlendirme ve seçim

- **Sıralamada anlamlı fark yok.** Güven aralıkları büyük ölçüde örtüşüyor; instruct biraz önde.
- **Ölçekte açık fark var.** Çok dilli iki model birbiriyle ilgisiz dersleri de 0,8–0,9 aralığında puanlıyor. Bu skor öğretim elemanına gösterildiğinde yanıltıcı olur. turkish-e5-large'da ilgisiz dersler ~0,42, kabul edilenler ~0,80.
- **İçerik kabul ile reddi ayırmıyor.** Ayar bölümündeki retler kredi farkı veya Matching'in göremediği nedenlerle verilmiş; içerikler zaten benzer. Bu, içerik skorunun karar vermemesi (M7, M8) ilkesini destekliyor.
- **Ad benzerliğinin kaçırdığı çiftlerde yararlı.** Adı farklı ama komisyonca kabul edilmiş çiftlerin (eş anlamlı adlar, farklı adlandırılmış dil dersleri, yazım hatalı adlar) önemli bir kısmında doğru hedef ilk sıralarda çıkıyor.

**Seçim: `ytu-ce-cosmos/turkish-e5-large`.** Sıralamada diğerleriyle eşdeğer, skoru okunabilir ve Türkçe odaklı.

## 6. Test bölümü: tek seferlik doğrulama

- Yalnızca seçilen model; test bölümünden kaynak içeriği bulunabilen **11 kabul çifti**. Kaynak belgesinde içeriği yanlış yazılmış bir ders çıkarıldı. Ölçümden sonra hiçbir ayar değiştirilmedi.

| | İlk 1 | İlk 3 | MRR | Kabul ortalaması |
|---|---|---|---|---|
| Test (11 çift) | 0,55 | 0,64 | 0,63 | 0,64 |
| Ayar (33 çift) | 0,39 | 0,76 | 0,58 | — |

- Sonuç ayar bölümüyle tutarlı. İlk sıradaki adayın yaklaşık yarısının doğru çıkması, nihai kararın öğretim elemanında kalması ilkesini destekliyor.
- **Bulgu:** Aynı adlı ve kabul edilmiş dil derslerinin içerik skoru ilgisiz derslerin medyanı düzeyinde kaldı (0,41–0,45); iki kurumun açıklamaları çok farklı yazılmış. Bu yüzden ad–içerik çelişkisi eşiği (`icerik_celiski_esigi`) kapalı kalıyor (U28).

## 7. Sabit yapılandırma (sözleşme §3.2)

| Ayar | Değer |
|---|---|
| Model | `ytu-ce-cosmos/turkish-e5-large` |
| Revision | `02e2362d503bbdeafcb17143b2165c0743f9fdb1` |
| Lisans | MIT (temel model `intfloat/multilingual-e5-large-instruct`, MIT) |
| Kütüphane | sentence-transformers 6.3.0, transformers 5.27.0, torch 2.15.0+cpu |
| Önek | `query: ` (iki tarafa da) |
| Havuzlama / uzunluk | mean pooling, `max_seq_length = 512`, Normalize |
| Yöntem adı | `turkish-e5-large@02e2362d503bbdeafcb17143b2165c0743f9fdb1+query` |

Model kartı sorgular için `Instruct: …\nQuery: ` biçimini öneriyor. Ölçüm `query: ` ile yapıldığı için bu yapılandırma korunuyor. Önek değişecekse önce ayar bölümünde denenmeli ve daha önce kullanılmamış bir veriyle yeniden doğrulanmalı.

## 8. Sınırlılıklar

- Örneklem küçük: ayar bölümünde 33 zor kabul çifti ve 5 ret, test bölümünde 11 kabul çifti.
- Bir vakanın kaynak içeriği, öğrencinin okuduğu birimin değil aynı üniversitenin başka bir biriminin kataloğundan alındı.
- Yalnızca açıklama bileşeni ölçüldü; konular ve öğrenme çıktıları doğrulanmadı.
- Süre ölçümleri (model yükleme dahil) hız karşılaştırması için kullanılamaz. Aslı'nın dizüstü bilgisayarında (CPU) 125 metin, model önbellekten yüklenerek 42,7 saniyede kodlandı.

## Atıf

Model: YTÜ COSMOS, `ytu-ce-cosmos/turkish-e5-large` (Hugging Face). Temel model: Wang vd., *Multilingual E5 Text Embeddings*, `intfloat/multilingual-e5-large-instruct`.
