import { useNavigate, useParams } from 'react-router-dom'
import PanelLayout from '../../components/layout/PanelLayout'
import IntibakFormuPDF from '../reviewer/IntibakFormuPDF'
import { getMevcutKullanici } from '../../services/auth'
import { getIntibakBelgesi } from '../../services/petition'
import { mockUsers } from '../../data/mockData'

// Öğrencinin, komisyonun hazırladığı intibak formunu salt okunur görüntülediği sayfa.
// Yazdır butonu bilinçli olarak yok: resmi onaylı belge Öğrenci İşleri'nden alınır.

function GeriButonu() {
  const navigate = useNavigate()
  return (
    <button onClick={() => navigate(-1)}
      className="text-sm bg-white/10 hover:bg-white/20 border border-white/30 px-3 py-1.5 rounded-lg font-medium transition">
      ← Geri Dön
    </button>
  )
}

function BilgiKutusu({ renk, ikon, children }) {
  const renkler = {
    mavi: 'bg-sky-50 border-sky-200 text-sky-900',
    sari: 'bg-amber-50 border-amber-200 text-amber-900',
  }
  return (
    <div className={`flex items-start gap-3 border rounded-xl px-4 py-3 ${renkler[renk]}`}>
      <span className="text-lg leading-none" aria-hidden="true">{ikon}</span>
      <p className="text-sm leading-relaxed">{children}</p>
    </div>
  )
}

export default function IntibakBelgesiGoruntule() {
  const { id } = useParams()
  const kullanici = getMevcutKullanici()
  const dilekce = getIntibakBelgesi(id)

  const kendiBasvurusu = dilekce && kullanici && dilekce.ogrenci_id === kullanici.id
  const belgeHazir = kendiBasvurusu && dilekce.degerlendirme?.durum === 'kesin'
  const hazirlayan = dilekce
    ? Object.values(mockUsers).find((u) => u.id === dilekce.atanan_hoca_id)?.ad_soyad ?? ''
    : ''

  return (
    <PanelLayout sayfaBasligi="İntibak Belgesi" aksiyon={<GeriButonu />}>
      <div className="space-y-3 mb-6">
        <BilgiKutusu renk="mavi" ikon="ℹ️">
          Bu belge komisyon tarafından hazırlanan taslak intibak formudur. Resmi onaylı belge için Öğrenci
          İşleri Daire Başkanlığı'na başvurunuz.
        </BilgiKutusu>
        <BilgiKutusu renk="sari" ikon="⚠️">
          <span className="font-semibold">[DEMO]</span> Şu an mock veri gösterilmektedir. Backend
          entegrasyonunda bu sayfa{' '}
          <code className="text-xs bg-amber-100 px-1.5 py-0.5 rounded">GET /petitions/:id/intibak-belgesi</code>{' '}
          endpoint'inden PDF veya JSON olarak belgeyi çekecek ve gösterecektir.
        </BilgiKutusu>
      </div>

      {!kendiBasvurusu ? (
        <div className="bg-white rounded-2xl shadow-sm border border-slate-200 p-10 text-center text-slate-600">
          Başvuru bulunamadı.
        </div>
      ) : !belgeHazir ? (
        <div className="bg-white rounded-2xl shadow-sm border border-dashed border-slate-300 p-10 text-center text-slate-600">
          Bu başvurunun intibak belgesi henüz hazırlanmadı. Komisyon değerlendirmesi kesinleştiğinde burada
          görüntülenecektir.
        </div>
      ) : (
        // A4 kâğıdı dar ekranlarda yatay kaydırılır; sayfanın kendisi taşmaz
        <div className="overflow-x-auto rounded-2xl bg-slate-200/70 border border-slate-200 p-4 sm:p-6">
          <IntibakFormuPDF dilekce={dilekce} hazirlayan={hazirlayan} gorunum="ekran" />
        </div>
      )}
    </PanelLayout>
  )
}
