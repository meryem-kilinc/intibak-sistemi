import BelgeListesi from './BelgeListesi'
import { tarihFormatla } from '../../utils/tarih'

function AltBaslik({ ikon, children }) {
  return (
    <h3 className="flex items-center gap-2 text-sm font-bold text-[#1a3a6b] mb-3">
      <span aria-hidden="true">{ikon}</span>
      {children}
    </h3>
  )
}

// Başvuru belgeleri iki kısımda gösterilir:
//   1. Öğrencinin yüklediği belgeler (transkript, KSÜ hedef ders paketi, varsa kaynak paket) — indirilebilir
//   2. Komisyon değerlendirme belgesi (intibak formu) — yalnızca değerlendirme kesinleştiyse
//
// onYazdir: intibak formunu yazdırır. IntibakFormuPDF, sayfada PanelLayout'un DIŞINDA render
// edilmelidir; PanelLayout yazdırmada (no-print) gizlenir.
export default function BelgelerBolumu({ dilekce, onYazdir }) {
  const kesin = dilekce.degerlendirme_durumu === 'kesin'
  const sinif = dilekce.degerlendirme?.sinif

  return (
    <div className="space-y-6">
      <div>
        <AltBaslik ikon="📎">Öğrencinin Yüklediği Belgeler</AltBaslik>
        <BelgeListesi petitionId={dilekce.id} belgeler={dilekce.belgeListesi} />
      </div>

      {kesin && (
        <div>
          <AltBaslik ikon="🏛️">Komisyon Değerlendirme Belgesi</AltBaslik>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-2 bg-white rounded-2xl shadow-sm border border-slate-200 border-l-4 border-l-[#1a3a6b] px-5 py-3 text-sm">
            <span aria-hidden="true">📋</span>
            <span className="font-semibold text-slate-700 w-48">İntibak Formu</span>
            <span className="flex-1 min-w-0 text-slate-600">
              {sinif ? `${sinif}. sınıfa intibak` : 'Kesinleşmiş değerlendirme'}
              {dilekce.degerlendirme?.tarih && (
                <span className="text-xs text-slate-400 ml-2">{tarihFormatla(dilekce.degerlendirme.tarih)}</span>
              )}
            </span>
            <button type="button" onClick={onYazdir}
              className="text-xs font-semibold text-white bg-[#1a3a6b] border border-[#1a3a6b] px-3 py-1 rounded-lg hover:bg-[#15306b] transition">
              🖨 İntibak Formunu Yazdır
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
