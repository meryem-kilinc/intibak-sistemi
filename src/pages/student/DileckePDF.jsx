// Yazdırılabilir intibak dilekçesi.
// Ekranda görünmez; yalnızca window.print() sırasında (@media print) görünür.
// Kullanım: <DileckePDF dilekce={secilenDilekce} />

import { tarihFormatla } from '../../utils/tarih'

// Not: @page kenar boşluğu daraltılınca bazı tarayıcılar üst/alt bilgiyi (tarih, URL, sayfa no) basmaz,
// ancak Chrome/Edge'de kesin çözüm yazdırma penceresinde "Üstbilgi ve altbilgi" seçeneğini kapatmaktır.
const stiller = `
  .dilekce-yazdir { display: none; }

  @page { size: A4; margin: 1cm; }

  @media print {
    @page { size: A4; margin: 1cm; }

    html, body { background: #fff !important; }
    .no-print { display: none !important; }

    .dilekce-yazdir {
      display: block;
      color: #000;
      font-family: 'Times New Roman', Times, serif;
      font-size: 12pt;
      line-height: 1.5;
      -webkit-print-color-adjust: exact;
      print-color-adjust: exact;
    }

    .dilekce-baslik { text-align: center; font-weight: bold; line-height: 1.6; margin-bottom: 28px; }

    .dilekce-paragraf { text-indent: 1.25cm; text-align: justify; margin-bottom: 28px; }

    /* Öğrenci bilgileri: sol kolon (kişisel bilgiler) + sağ kolon (tarih, imza) */
    .dilekce-kolonlar { display: flex; align-items: flex-start; gap: 1cm; margin-bottom: 12px; }
    .dilekce-kolonlar .sol { flex: 1 1 auto; min-width: 0; }
    .dilekce-kolonlar .sag { flex: 0 0 6.5cm; }

    .dilekce-bilgi { width: 100%; border-collapse: collapse; }
    .dilekce-bilgi td { padding: 3px 0; vertical-align: top; }
    .dilekce-bilgi .etiket { font-weight: bold; white-space: nowrap; padding-right: 8px; width: 1%; }
    /* Sol kolon ile alttaki kurum bilgilerinin değerleri aynı hizadan başlasın */
    .dilekce-bilgi.sol .etiket, .dilekce-kurum .etiket { width: 3.7cm; }

    /* İmza: etiket ve noktalı çizgi aynı satırda; satır yüksek tutulur ki imzaya yer kalsın */
    .dilekce-bilgi .imza-satiri td { height: 1.6cm; vertical-align: bottom; padding-bottom: 0; }
    .dilekce-bilgi .imza-cizgisi { border-bottom: 1.5px dotted #000; }

    .dilekce-kurum { margin-bottom: 28px; }

    .dilekce-ekler { break-inside: avoid; page-break-inside: avoid; }
    .dilekce-ekler ul { list-style: none; margin: 4px 0 0; padding-left: 0; }
    .dilekce-ekler li { padding: 2px 0; }
    .dilekce-ekler .yuklenmedi { font-style: italic; }

    /* table-layout: fixed → sütun genişlikleri <colgroup>'taki yüzdelere sabitlenir, içerik tabloyu genişletemez */
    .dilekce-tablo {
      width: 100%;
      max-width: 100%;
      table-layout: fixed;
      border-collapse: collapse;
      font-size: 10pt;
      margin-bottom: 28px;
    }
    .dilekce-tablo th, .dilekce-tablo td {
      border: 1px solid #000;
      padding: 4px 5px;
      text-align: left;
      vertical-align: top;
      overflow-wrap: anywhere; /* uzun kod/ad hücreye sığmazsa satır kaydırılır, taşmaz */
      word-break: break-word;
      hyphens: auto;
    }
    .dilekce-tablo th { background: #f0f0f0; font-weight: bold; text-align: center; vertical-align: middle; }
    .dilekce-tablo .grup th { background: #e0e0e0; }
    .dilekce-tablo .orta { text-align: center; }
    .dilekce-tablo tr { break-inside: avoid; page-break-inside: avoid; }
  }
`

// Eksik bilgi boş kalmasın, yazdırılan kâğıtta fark edilsin
const goster = (deger) => (deger && String(deger).trim()) || '—'

export default function DileckePDF({ dilekce }) {
  if (!dilekce) return null

  const tarih = tarihFormatla(dilekce.basvuru_tarihi || dilekce.olusturma_tarihi)
  const belgeler = dilekce.belgeler ?? {}
  const ekler = [
    { no: 1, baslik: 'Onaylı Transkript', dosya: belgeler.transkript },
    { no: 2, baslik: 'KSÜ Hedef Ders Paketi', dosya: belgeler.hedef_ders_icerikleri },
    ...(belgeler.ders_icerikleri
      ? [{ no: 3, baslik: 'Kaynak Üniversite Ders Paketi', dosya: belgeler.ders_icerikleri }]
      : []),
  ]

  return (
    <div className="dilekce-yazdir" lang="tr">
      <style>{stiller}</style>

      <div className="dilekce-baslik">
        T.C.<br />
        KAHRAMANMARAŞ SÜTÇÜ İMAM ÜNİVERSİTESİ<br />
        MÜHENDİSLİK VE MİMARLIK FAKÜLTESİ<br />
        BİLGİSAYAR MÜHENDİSLİĞİ BÖLÜM BAŞKANLIĞI'NA
      </div>

      <p className="dilekce-paragraf">
        Bölümünüz <strong>{dilekce.ogrenci_no}</strong> numaralı öğrencisiyim. Daha önce okumuş
        olduğum lisans/önlisans programında almış olduğum ve aşağıda listesi verilen derslerin
        karşılarında verilen bölüm dersleri ile intibakının yapılmasını istiyorum. Daha önce almış
        olduğum derslere ait onaylı transkript ve KSÜ hedef ders paketi ektedir. Gereğini arz ederim.
      </p>

      <div className="dilekce-kolonlar">
        {/* Sol kolon */}
        <table className="dilekce-bilgi sol">
          <tbody>
            <tr>
              <td className="etiket">Adı Soyadı:</td>
              <td>{goster(dilekce.ogrenci_ad)}</td>
            </tr>
            <tr>
              <td className="etiket">Öğrenci No:</td>
              <td>{goster(dilekce.ogrenci_no)}</td>
            </tr>
            <tr>
              <td className="etiket">Telefon:</td>
              <td>{goster(dilekce.telefon)}</td>
            </tr>
            <tr>
              <td className="etiket">Adresi:</td>
              <td>{goster(dilekce.adres)}</td>
            </tr>
          </tbody>
        </table>

        {/* Sağ kolon */}
        <table className="dilekce-bilgi sag">
          <tbody>
            <tr>
              <td className="etiket">Tarih:</td>
              <td>{goster(tarih)}</td>
            </tr>
            <tr className="imza-satiri">
              <td className="etiket">İmza:</td>
              <td className="imza-cizgisi"></td>
            </tr>
          </tbody>
        </table>
      </div>

      <table className="dilekce-bilgi dilekce-kurum">
        <tbody>
          <tr>
            <td className="etiket">Geldiği Üniversite:</td>
            <td>{goster(dilekce.geldigi_universite)}</td>
          </tr>
          <tr>
            <td className="etiket">Geldiği Bölüm:</td>
            <td>{goster(dilekce.geldigi_bolum)}</td>
          </tr>
        </tbody>
      </table>

      <table className="dilekce-tablo">
        {/* Toplam %100: kod %14 · ad %28 · not %8 (her iki taraf için) */}
        <colgroup>
          <col style={{ width: '14%' }} />
          <col style={{ width: '28%' }} />
          <col style={{ width: '8%' }} />
          <col style={{ width: '14%' }} />
          <col style={{ width: '28%' }} />
          <col style={{ width: '8%' }} />
        </colgroup>
        <thead>
          <tr className="grup">
            <th colSpan={3}>Önceki Üniversitede Alınan Ders</th>
            <th colSpan={3}>KSÜ'deki Karşılığı</th>
          </tr>
          <tr>
            <th>Önceki Ders Kodu</th>
            <th>Ders Adı</th>
            <th>Notu</th>
            <th>KSÜ Ders Kodu</th>
            <th>KSÜ Ders Adı</th>
            <th>KSÜ Notu</th>
          </tr>
        </thead>
        <tbody>
          {(dilekce.dersler ?? []).map((d, i) => (
            <tr key={d.id ?? i}>
              <td className="orta">{goster(d.kaynak_ders_kodu)}</td>
              <td>{goster(d.kaynak_ders_adi)}</td>
              <td className="orta">{goster(d.kaynak_not)}</td>
              <td className="orta">{goster(d.hedef_ders_kodu)}</td>
              <td>{goster(d.hedef_ders_adi)}</td>
              {/* KSÜ notu intibak sonucunda bölüm tarafından belirlenir; öğrenci dilekçesinde boş bırakılır. */}
              <td className="orta"></td>
            </tr>
          ))}
        </tbody>
      </table>

      <div className="dilekce-ekler">
        <strong>EKLER:</strong>
        <ul>
          {ekler.map(({ no, baslik, dosya }) => (
            <li key={no}>
              Ek-{no}: {baslik} –{' '}
              {dosya ? dosya : <span className="yuklenmedi">Henüz yüklenmedi</span>}
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
