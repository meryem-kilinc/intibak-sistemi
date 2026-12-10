# Claude Code Görev Talimatı: Matching Agent v0.3 (içerik modeli, M23)

Bu talimat, Matching v0.2 koduna içerik benzerliğini (embedding) eklemek içindir. Sözleşme: `docs/matching-sozlesmesi.md` **v0.4.7**, özellikle §3.2, §5, §8.9 ve §10.6 (U23–U32). Tamamını oku. Belgenin veya sözleşmenin cevap vermediği bir durumda varsayım yapma; dur ve sor.

## 0. Bağlam

- Matching v0.2 `matching` dalında. Dal 10 Aralık'ta `backend` ile birleştirildi; Aslı'nın bilgisayarında tam test seti 1336 geçti, 53 atlandı (PostgreSQL gerektirenler).
- İçerik modeli seçildi: `ytu-ce-cosmos/turkish-e5-large` (M23). **Modeli Matching yüklemez.** API (Meryem) modeli yükleyen bir **kodlayıcı** nesnesi verecek; Matching yalnızca bu nesnenin `kodla` metodunu çağırır.
- Bu görevde Matching'e şunlar eklenir: kodlayıcı arayüzü, kodlayıcıyı kullanan içerik yöntemi, toplu kodlama, hata davranışı, yeni uyarı kodu ve sürüm değişiklikleri.
- Bu görevde veritabanı, API, endpoint ve frontend yok. Kodlayıcının gerçek (torch'lu) sınıfı, model indirme betiği ve `requirements-ml.txt` Meryem'in işidir; **yazma**.

## 1. Mutlak kurallar

`docs/matching-ajan-talimati.md` §3'teki bütün kurallar aynen geçerlidir. Özetle ve ek olarak:

- `app/agents/parser/` altında hiçbir değişiklik yok. Parser yalnızca import edilir (M19).
- `app/models.py`, `app/routers/`, `app/schemas/`, `app/core/`, `app/main.py`, `alembic/`, `src/`, `README.md`, `CLAUDE.md`, `tests/conftest.py`, `tests/test_matching_veritabani.py`, `tests/matching_yardimcilar.py`, `tests/veri/` → dokunma.
- `requirements*.txt` → değiştirme. Yeni dosya da açma (`requirements-ml.txt` Meryem'in).
- Matching kodunda **`torch`, `sentence_transformers`, `transformers`, `numpy` içe aktarılmaz**; doğrudan da dolaylı da. Vektör işlemleri saf Python ile yazılır (`math`).
- Model indirme, kurma veya çalıştırma yok. Testlerde yalnızca sahte kodlayıcı kullanılır.
- Git yazma işlemi yok (commit, push, merge, dal değiştirme). Okuma komutları serbest.
- `docs/matching-sozlesmesi.md` dosyasını değiştirme. Sözleşmede değişiklik gerekiyorsa bana yaz.
- Mevcut testlerin beklenen sonuçlarını testi geçirmek için değiştirme. Sözleşme v0.4.7 ile çelişen bir test varsa dur ve bildir.

## 2. Başlamadan önce

1. `git branch --show-current` → `matching`.
2. `git status` → yalnızca bu talimat dosyası, sözleşme v0.4.7 ve `docs/matching-icerik-modeli.md` (varsa) ile yok saydığımız `.claude/` ve web sitesi HTML dosyası görünmeli.
3. `head -5 docs/matching-sozlesmesi.md` → **v0.4.7** yazmalı. Yazmıyorsa dur.
4. `python -m pytest -q` (Windows'ta `py -m pytest -q`) → başlangıç sayısını not et.
5. `git hash-object app/agents/parser/*.py` → parmak izlerini sakla.
6. Sözleşmenin şu bölümlerini oku: §0 M7, M8, M23; §3.2; §5 (`MatchingUyariKodu`); §6.2 (`sozlesme_surumu`, `icerik_yontemi`); §8.3; §8.5; §8.9 (T64–T79); §10.2 U12; §10.6 (U23–U32).
7. Mevcut kodu oku: `app/agents/matching/benzerlik.py` (`IcerikBenzerligiYontemi`, `SabitIcerikYontemi`, `IcerikYok`), `ajan.py` (`_icerik_hesapla`, `_cifti_degerlendir`, `eslestir`), `sozlesme.py`.
8. Kısa bir anlayış özeti ver ve **onayımı bekle**. Özette özellikle şunları yaz: kodlayıcının nerede ve kaç kez çağrılacağı; hata durumunda hangi çiftlere `icerik_modeli_yok` yazılacağı; U24'ün mevcut testlerden birinin sonucunu değiştirip değiştirmediği.

## 3. Yapılacaklar

### 3.1 Kodlayıcı arayüzü ve içerik yöntemi, `benzerlik.py` (U23–U26, U30)

- **`Kodlayici` (Protocol):** `ad: str` ve `kodla(self, metinler: List[str]) -> Sequence[Sequence[float]]`.
- **`KullanilamayanKodlayici`:** `__init__(self, neden: str)`; `ad = "kullanilamaz"`; `kodla` her zaman `RuntimeError(neden)` fırlatır. API model kapalıyken veya yüklenemediğinde bunu verecek (U30).
- **Metin hazırlama (U24)** için tek bir yardımcı fonksiyon yaz ve bütün içerik yöntemleri bunu kullansın:
  - `str` → `strip()`; boşsa `None`.
  - Liste → her öğe `strip()`, boş öğeler atılır, kalanlar sırası korunarak `"\n"` ile birleştirilir; sonuç boşsa `None`.
  - `None` → `None`.
  - **Önek eklenmez** (önek kodlayıcıda).
- **`KodlayiciIcerikYontemi(kodlayici)`:**
  - `ad` = `kodlayici.ad` (U29; aynen kopyalanır, değiştirilmez).
  - `hazirla(metinler: Iterable[str]) -> None`: Benzersiz metinleri **ilk görülme sırasıyla** toplar ve `kodlayici.kodla` metodunu **bir kez** çağırır (U25). Dönen sonucu doğrular: vektör sayısı metin sayısına eşit, bütün vektörler aynı boyutta ve sıfırdan büyük boyutlu, hiçbiri sıfır vektör değil, bütün değerler sonlu sayı. Doğrulama başarısızsa istisna fırlatır.
  - Vektörleri saf Python ile L2 normalleştirip metin → vektör sözlüğünde saklar.
  - `hesapla(bilesen, kaynak, hedef)`: İki tarafı U24'e göre hazırlar; biri `None` ise `None` döner. İkisi de varsa kosinüs (normalize vektörlerin iç çarpımı); 0'ın altındaysa `0.0`, 1'in üstündeyse (yuvarlama hatası) `1.0` (U26).
  - `hazirla` çağrılmadan `hesapla` çağrılırsa veya metin sözlükte yoksa açık bir hata fırlatır (programlama hatası; sessizce `None` dönmez).
- `SabitIcerikYontemi` ve `IcerikYok` silinmez. Metin hazırlama yardımcısını onlar da kullanır, böylece "boş liste = içerik yok" kuralı bütün yöntemlerde aynı olur.

### 3.2 Matching akışı, `ajan.py` (U25, U27, U30)

- `eslestir` imzasına `kodlayici: Optional[Kodlayici] = None` eklenir.
  - `kodlayici` ile `icerik_yontemi` birlikte verilirse `ValueError` (U30, T75).
  - `kodlayici` verilirse içerik yöntemi `KodlayiciIcerikYontemi(kodlayici)` olur.
  - İkisi de verilmezse v0.2 davranışı (`IcerikYok`; uyarı yok) sürer (T74).
- **Toplu kodlama:** Çiftler değerlendirilmeden önce, eşlemesi başarılı olan her çift için **iki tarafı da dolu** olan bileşenlerin hazırlanmış metinleri toplanır ve `hazirla` bir kez çağrılır. Hiç metin yoksa kodlayıcı çağrılmaz. Toplama sırası çiftlerin girdideki sırası ve bileşen sırası (`aciklama`, `konular`, `ciktilar`) olmalı; böylece sonuç deterministiktir.
- **Hata (U27):** `hazirla` sırasında herhangi bir istisna oluşursa:
  - `logging.getLogger(__name__)` ile ERROR düzeyinde, istisna bilgisiyle günlüğe yaz. Metinlerin kendisini günlüğe yazma.
  - O çalıştırmada içerik hiç hesaplanmamış sayılır. İçeriği hesaplanabilecek (en az bir bileşeninin iki tarafı dolu) **her** çiftte: bütün içerik skorları `None`, `icerik_karsilastirmasi_yapildi = False`, `uyarilar`'a `icerik_modeli_yok` eklenir (enum sırasıyla).
  - İçeriği hesaplanamayacak çiftlere `icerik_modeli_yok` yazılmaz; mevcut `kaynak_icerik_yok` / `hedef_icerik_eksik` kuralları (U12) aynen uygulanır (T73).
  - Öneri, kural, belirsizlik nedenleri ve gerekçe, kodlayıcısız çalıştırmadakiyle **birebir aynı** olmalı (T70). İçerik skoru zaten hiçbir kurala girmiyor; bu yüzden fark çıkmamalı.
  - Çıktıda `icerik_yontemi = None` (mevcut "karar D" mantığı bunu zaten sağlıyor; doğrula).
- Kısmi skor yok: bir çiftte skor üretilip diğerinde üretilmemesi mümkün olmamalı (hata tüm çalıştırmayı etkiler).
- `icerik_celiski_esigi` varsayılanı `None` kalır (U28); değiştirme.

### 3.3 Sözleşme modelleri, `sozlesme.py` (U32)

- `MatchingUyariKodu`'na en sona `icerik_modeli_yok` eklenir. Sıra: `kaynak_icerik_yok`, `hedef_icerik_eksik`, `icerik_uyumsuzlugu`, `icerik_modeli_yok`.
- `MATCHING_SURUMU = "matching-0.3.0"`.
- `MATCHING_SOZLESME_SURUMU = "1.1"`.
- Giriş modelleri değişmez.

### 3.4 Dışa açılanlar, `__init__.py`

`Kodlayici`, `KodlayiciIcerikYontemi` ve `KullanilamayanKodlayici` paketten içe aktarılabilir olmalı (API bunları kullanacak).

## 4. Testler

Yeni testleri mevcut Matching test dosyalarına ekle (`tests/test_matching_eslestirme.py`, `tests/test_matching_sozlesme.py`, gerekirse `tests/test_matching_kurallar.py`). Yeni test dosyası açma. Testlerde model indirilmez, torch kurulu olması gerekmez.

| Test | Beklenen |
|---|---|
| T64 | Sahte kodlayıcı (metne göre sabit vektör döndüren sözlük); iki tarafta açıklama → `aciklama` bileşeni = kosinüs; `icerik_benzerligi` aynı; çıktıda `icerik_yontemi` = kodlayıcının `ad`ı |
| T65 | Birden fazla çift, ortak metinler → `kodla` **bir kez** çağrılır; giden liste benzersiz ve ilk görülme sırasında |
| T66 | Kodlayıcıya giden metinler önek içermez ve U24'e göre hazırlanmıştır |
| T67 | Normalize olmayan vektörler (ör. `[3, 4]` ve `[6, 8]`) → sonuç 1,0; ölçekten bağımsız |
| T68 | Ters yönlü vektörler → bileşen 0,0 |
| T69 | Konular `["  A ", "", "B"]` → kodlayıcıya `"A\nB"` gider; `[]` ve `["  "]` → bileşen `None` |
| T70 | Kodlayıcı istisna fırlatır → çalıştırma tamamlanır; içeriği olan bütün çiftlerde skorlar `None`, `icerik_karsilastirmasi_yapildi = False`, `icerik_modeli_yok` var; `icerik_yontemi` `None`; `caplog` ile ERROR kaydı var; öneri/kural/nedenler/gerekçe kodlayıcısız çalıştırmayla aynı |
| T71 | Eksik vektör, fazla vektör, farklı boyut, sıfır vektör, `nan` → her biri T70 ile aynı (parametreli test) |
| T72 | `KullanilamayanKodlayici("model kapalı")` → T70 ile aynı |
| T73 | Hata durumunda iki tarafında da içerik olmayan çifte `icerik_modeli_yok` yazılmaz |
| T74 | Kodlayıcı verilmez → v0.2 çıktısıyla aynı; `icerik_modeli_yok` yok |
| T75 | `kodlayici` ve `icerik_yontemi` birlikte → `ValueError` |
| T76 | **Ayrı süreçte** (`subprocess.run([sys.executable, "-c", ...])`): `import app.agents.matching` sonrası `torch` ve `sentence_transformers` `sys.modules`'te yok. Aynı pytest oturumunda test etme; başka bir test torch'u önceden yüklerse sonuç yanıltır |
| T77 | `MATCHING_SURUMU == "matching-0.3.0"`, `MATCHING_SOZLESME_SURUMU == "1.1"`, `MatchingUyariKodu` sırası |
| T78 | `MatchingAyarlari().icerik_celiski_esigi is None` |
| T79 | Aynı girdi ve aynı sahte kodlayıcıyla iki çalıştırma → çıktı birebir aynı |

Ek olarak:

- Kodlayıcıya hiç metin gitmeyen durumda (hiçbir çiftte iki taraf dolu değil) `kodla` çağrılmamalı.
- `KodlayiciIcerikYontemi.hesapla`, `hazirla` çağrılmadan kullanılırsa hata vermeli.
- **Mevcut testler:** `MATCHING_SURUMU` veya `MATCHING_SOZLESME_SURUMU` değerini sınayan, ya da U24 nedeniyle sonucu değişen bir test varsa (örn. boş liste içeren içerik): beklenen değeri değiştirmeden önce hangi test, neden ve yeni değer ne olacak, bana yaz. Sürüm değerini sınayan testlerin güncellenmesi önceden onaylıdır; yalnızca listele.
- `tests/test_matching_veritabani.py` Miray'ındır ve `"1.0"` sınıyor olabilir. **Dokunma**; kırılırsa raporda listele, Miray'la birlikte güncellenecek.

## 5. Bitti kriterleri ve teslim raporu

- [ ] `python -m pytest -q` → Matching testleri geçiyor. Miray'ın veritabanı testlerinde yalnızca sürüm `"1.0"` kaynaklı başarısızlık varsa ayrıca listelenmiş.
- [ ] Matching kodunda `torch`, `sentence_transformers`, `transformers`, `numpy` importu yok (`grep` ile göster).
- [ ] Parser parmak izleri başlangıçtakiyle aynı.
- [ ] Yalnızca `app/agents/matching/` ve `tests/test_matching_{sozlesme,kurallar,girdi,eslestirme}.py` değişti.
- [ ] `requirements*.txt` ve sözleşme değişmedi.
- [ ] Git yazma işlemi yapılmadı.

Teslim raporu:

1. Değişen dosyalar ve her birinde ne değişti.
2. Test sonucu: önce X, sonra Y (geçen / atlanan / başarısız).
3. Parser parmak izi karşılaştırması.
4. Beklenen değeri değişen mevcut testler ve gerekçesi.
5. Sözleşmede belirsiz bulduğun noktalar.
6. Benim çalıştıracağım git komutlarının önerisi. `git add .` kullanma; `.claude/` ve web sitesi HTML dosyası dışarıda kalsın. Commit mesajına `Co-Authored-By` veya "Generated with Claude Code" satırı ekleme.
