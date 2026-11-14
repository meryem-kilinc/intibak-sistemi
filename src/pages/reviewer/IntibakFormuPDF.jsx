// İntibak formu (öğretim elemanı değerlendirmesi kesinleştikten sonra).
//
// gorunum="yazdir" (varsayılan): ekranda gizli, yalnızca window.print() sırasında (@media print) görünür.
// gorunum="ekran": sayfada A4 kâğıdı görünümünde, salt okunur olarak gösterilir.
//
// Kullanım: <IntibakFormuPDF dilekce={dilekce} hazirlayan="Dr. Mehmet Kaya" gorunum="ekran" />
import { tarihFormatla } from '../../utils/tarih'

// Biçim kuralları .intibak-formu ile sınırlı olduğu için iki görünümde de ortak kullanılır.
const stiller = `
  .intibak-formu.yazdir-modu { display: none; }

  .intibak-formu.ekran-modu {
    display: block;
    width: 210mm;
    min-height: 297mm;
    padding: 1cm;
    box-sizing: border-box;
    margin: 0 auto;
    background: #fff;
    box-shadow: 0 2px 14px rgba(15, 37, 71, 0.15);
  }

  @media print {
    @page { size: A4; margin: 1cm; }

    html, body { background: #fff !important; }
    .no-print { display: none !important; }

    .intibak-formu.yazdir-modu { display: block; }
  }

    .intibak-formu {
      color: #000;
      font-family: 'Times New Roman', Times, serif;
      font-size: 10.5pt;
      line-height: 1.35;
      -webkit-print-color-adjust: exact;
      print-color-adjust: exact;
    }

    /* Başlık + sol üst köşedeki belge numarası ("1") */
    .intibak-formu .ust { position: relative; margin-bottom: 14px; }
    .intibak-formu .belge-no { position: absolute; left: 0; top: -2px; font-size: 30pt; font-weight: bold; line-height: 1; }
    .intibak-formu .baslik { text-align: center; font-weight: bold; font-size: 12pt; line-height: 1.5; }

    .intibak-formu table { width: 100%; border-collapse: collapse; table-layout: fixed; }
    .intibak-formu th, .intibak-formu td {
      border: 1px solid #000;
      padding: 3px 5px;
      vertical-align: top;
      overflow-wrap: anywhere;
    }

    /* Üst bilgi: tek sütun liste (etiket | değer), iki blok halinde */
    .intibak-formu .ust-bilgi { margin-bottom: 8px; }
    .intibak-formu .ust-bilgi.son { margin-bottom: 14px; }
    .intibak-formu .ust-bilgi .etiket { font-weight: bold; background: #f2f2f2; }
    .intibak-formu .ust-bilgi td { height: 1.45em; }

    /* Ders tablosu: thead her sayfada tekrarlanır */
    .intibak-formu .dersler { font-size: 9pt; margin-bottom: 14px; }
    .intibak-formu .dersler thead { display: table-header-group; }
    .intibak-formu .dersler tr { break-inside: avoid; page-break-inside: avoid; }
    .intibak-formu .dersler th { background: #e6e6e6; font-weight: bold; text-align: center; vertical-align: middle; }
    .intibak-formu .dersler .ana-baslik th { background: #d4d4d4; }
    .intibak-formu .dersler .grup td { background: #f2f2f2; font-weight: bold; text-align: center; }
    .intibak-formu .dersler .orta { text-align: center; }
    .intibak-formu .dersler .ayrac { border-left: 2px solid #000; }

    /* Alt kısım */
    .intibak-formu .alt { display: flex; justify-content: space-between; align-items: flex-start; gap: 24px; margin-top: 8px; break-inside: avoid; }
    .intibak-formu .hazirlayan { text-align: center; min-width: 6cm; }
    .intibak-formu .imza-alani { height: 1.4cm; }
    .intibak-formu .toplam { font-weight: bold; margin-top: 14px; }
    .intibak-formu .demo-notu { margin-top: 18px; padding-top: 6px; border-top: 1px solid #999; font-size: 8pt; font-style: italic; color: #333; }
`

// Değer yoksa boş bırakılır (elle doldurulabilsin)
const bos = (deger) => (deger === undefined || deger === null || deger === '' ? '' : deger)

// Derslerde dönem bilgisi (ör. sinif: 1, donem: 'Güz') varsa "1. Sınıf Güz" gruplarına ayrılır;
// yoksa tüm dersler tek grupta gösterilir.
// Gruplar sınıfa, sonra döneme göre sıralanır (Güz → Bahar → Yaz); dönemsiz dersler en sonda.
const DONEM_SIRASI = { 'Güz': 1, 'Bahar': 2, 'Yaz': 3 }

const grupla = (dersler) => {
  const gruplar = new Map()
  dersler.forEach((d) => {
    const donemli = d.sinif && d.donem
    const ad = donemli ? `${d.sinif}. Sınıf ${d.donem}` : 'Muaf Olunan Dersler'
    const sira = donemli ? Number(d.sinif) * 10 + (DONEM_SIRASI[d.donem] ?? 9) : Infinity
    if (!gruplar.has(ad)) gruplar.set(ad, { sira, dersler: [] })
    gruplar.get(ad).dersler.push(d)
  })
  return [...gruplar.entries()]
    .sort(([, a], [, b]) => a.sira - b.sira)
    .map(([ad, { dersler }]) => [ad, dersler])
}

export default function IntibakFormuPDF({ dilekce, hazirlayan, gorunum = 'yazdir' }) {
  if (!dilekce) return null

  const degerlendirme = dilekce.degerlendirme ?? {}
  const uygunDersler = (dilekce.dersler ?? []).filter(
    (d) => degerlendirme.dersler?.[d.id]?.karar === 'uygun'
  )
  const tarih = tarihFormatla(degerlendirme.tarih)
  const basvuruTarihi = tarihFormatla(dilekce.basvuru_tarihi || dilekce.olusturma_tarihi)
  // Müfredat yılı: başvurunun yapıldığı yıl (ayrı bir müfredat bilgisi tutulmuyor)
  const mufredatYili = (dilekce.basvuru_tarihi || dilekce.olusturma_tarihi || '').slice(0, 4)

  let siraNo = 0

  return (
    <div className={`intibak-formu ${gorunum === 'ekran' ? 'ekran-modu' : 'yazdir-modu'}`} lang="tr">
      <style>{stiller}</style>

      <div className="ust">
        <div className="belge-no">1</div>
        <div className="baslik">
          T.C.<br />
          KAHRAMANMARAŞ SÜTÇÜ İMAM ÜNİVERSİTESİ<br />
          FAKÜLTE/YÜKSEKOKUL/MESLEK YÜKSEKOKULU
        </div>
      </div>

      {/* Üst bilgi: tek sütun liste — önce öğrenci bilgileri (7 satır), altında kayıt bilgileri (3 satır) */}
      {[
        {
          sinif: 'ust-bilgi',
          satirlar: [
            ['Adı-Soyadı', dilekce.ogrenci_ad],
            ['Öğrenci numarası', dilekce.ogrenci_no],
            ['Bölüm/Program', 'Bilgisayar Mühendisliği'],
            ['Tabi Olacağı Müfredat', `${mufredatYili} Bilgisayar Mühendisliği Lisans Müfredatı`],
            ['Hazırlık Durumu', '-'],
            ['İntibak Edeceği Sınıf', degerlendirme.sinif ? `${degerlendirme.sinif}. Sınıf` : ''],
            ['Danışman Hocası', ''],
          ],
        },
        {
          sinif: 'ust-bilgi son',
          satirlar: [
            ['Geldiği Üniversitedeki Kayıt Yılı', bos(dilekce.onceki_kayit_yili)],
            ['Kayıt Nedeni (ÖSS, DGS, Yatay Geçiş Vs)', bos(dilekce.gelis_turu)],
            ['Yönt. Kur. Toplantı Tarihi ve Sayısı', ''],
          ],
        },
      ].map(({ sinif, satirlar }) => (
        <table key={sinif} className={sinif}>
          <colgroup>
            <col style={{ width: '38%' }} />
            <col style={{ width: '62%' }} />
          </colgroup>
          <tbody>
            {satirlar.map(([etiket, deger]) => (
              <tr key={etiket}>
                <td className="etiket">{etiket}</td>
                <td>{deger}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ))}

      {/* Ders tablosu */}
      <table className="dersler">
        {/* Toplam %100 — sol %42, sağ %58 */}
        <colgroup>
          <col style={{ width: '5%' }} />
          <col style={{ width: '10%' }} />
          <col style={{ width: '21%' }} />
          <col style={{ width: '6%' }} />
          <col style={{ width: '10%' }} />
          <col style={{ width: '22%' }} />
          <col style={{ width: '6%' }} />
          <col style={{ width: '6%' }} />
          <col style={{ width: '7%' }} />
          <col style={{ width: '7%' }} />
        </colgroup>
        <thead>
          <tr className="ana-baslik">
            <th colSpan={4}>DAHA ÖNCE EĞİTİM GÖRDÜĞÜ ÜNİVERSİTEDEKİ NOTLARI</th>
            <th colSpan={6} className="ayrac">MUAF OLMASI GEREKEN DERSLER</th>
          </tr>
          <tr>
            <th>Sıra No</th>
            <th>Ders Kodu</th>
            <th>Transkriptteki Ders Adı</th>
            <th>Notu</th>
            <th className="ayrac">Ders Kodu</th>
            <th>Müfredat Ders Adı</th>
            <th>Z/S</th>
            <th>Krd</th>
            <th>AKTS</th>
            <th>Notu</th>
          </tr>
        </thead>
        {grupla(uygunDersler).map(([grupAdi, dersler]) => (
          <tbody key={grupAdi}>
            <tr className="grup">
              <td colSpan={10}>{grupAdi}</td>
            </tr>
            {dersler.map((d) => (
              <tr key={d.id}>
                <td className="orta">{++siraNo}</td>
                <td className="orta">{d.kaynak_ders_kodu}</td>
                <td>{d.kaynak_ders_adi}</td>
                <td className="orta">{d.kaynak_not}</td>
                <td className="orta ayrac">{d.hedef_ders_kodu}</td>
                <td>{d.hedef_ders_adi}</td>
                <td className="orta">{bos(d.zorunlu_secmeli)}</td>
                <td className="orta">{bos(d.kredi)}</td>
                <td className="orta">{bos(d.akts)}</td>
                {/* Muaf olunan derse önceki üniversitedeki not aktarılır */}
                <td className="orta">{d.kaynak_not}</td>
              </tr>
            ))}
          </tbody>
        ))}
        {uygunDersler.length === 0 && (
          <tbody>
            <tr>
              <td colSpan={10} className="orta">Muafiyet verilen ders bulunmamaktadır.</td>
            </tr>
          </tbody>
        )}
      </table>

      {/* Alt kısım */}
      <div className="alt">
        <div>
          <strong>EK 1:</strong> Transkript ( ..... Sayfa) ({dilekce.geldigi_universite}) {basvuruTarihi}
        </div>
        <div className="hazirlayan">
          <div><strong>Hazırlayan</strong></div>
          <div>{hazirlayan}</div>
          <div className="imza-alani">İmza</div>
          <div>{tarih}</div>
        </div>
      </div>

      <p className="toplam">Toplam Muaf Olduğu Ders Sayısı: {uygunDersler.length} Ders</p>

      <p className="demo-notu">
        [DEMO] Bu belge prototip amaçlıdır, resmi belge değildir. Resmi intibak belgesi yetkili makamca düzenlenir.
      </p>
    </div>
  )
}
