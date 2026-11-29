import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import PanelLayout from '../../components/layout/PanelLayout'
import { HataKutusu, Yukleniyor } from '../../components/ui/YuklemeDurumu'
import IntibakFormuPDF from '../reviewer/IntibakFormuPDF'
import { getDilekceVeBelgeler } from '../../services/petition'
import { hataMesaji } from '../../utils/hata'

// Öğrencinin, komisyonun hazırladığı intibak formunu salt okunur görüntülediği sayfa.
// Yazdır butonu bilinçli olarak yok: resmi onaylı belge Öğrenci İşleri'nden alınır.
// Veri GET /petitions/{id} ile çekilir; backend öğrencinin yalnızca kendi dilekçesini görmesine izin verir (403).

function GeriButonu() {
  const navigate = useNavigate()
  return (
    <button onClick={() => navigate(-1)}
      className="text-sm bg-white/10 hover:bg-white/20 border border-white/30 px-3 py-1.5 rounded-lg font-medium transition">
      ← Geri Dön
    </button>
  )
}

function BilgiKutusu({ ikon, children }) {
  return (
    <div className="flex items-start gap-3 border rounded-xl px-4 py-3 bg-sky-50 border-sky-200 text-sky-900">
      <span className="text-lg leading-none" aria-hidden="true">{ikon}</span>
      <p className="text-sm leading-relaxed">{children}</p>
    </div>
  )
}

export default function IntibakBelgesiGoruntule() {
  const { id } = useParams()
  const [dilekce, setDilekce] = useState(null)
  const [hata, setHata] = useState('')
  const [yenile, setYenile] = useState(0)

  useEffect(() => {
    let iptal = false
    getDilekceVeBelgeler(id)
      .then((d) => {
        if (iptal) return
        setDilekce(d)
        setHata('')
      })
      .catch((e) => !iptal && setHata(hataMesaji(e, 'Belge yüklenemedi.')))
    return () => { iptal = true }
  }, [id, yenile])

  const belgeHazir = dilekce?.degerlendirme_durumu === 'kesin'

  return (
    <PanelLayout sayfaBasligi="İntibak Belgesi" aksiyon={<GeriButonu />}>
      <div className="space-y-3 mb-6">
        <BilgiKutusu ikon="ℹ️">
          Bu belge komisyon tarafından hazırlanan taslak intibak formudur. Resmi onaylı belge için Öğrenci
          İşleri Daire Başkanlığı'na başvurunuz.
        </BilgiKutusu>
      </div>

      {hata ? (
        <HataKutusu mesaj={hata} onTekrarDene={() => { setHata(''); setYenile((n) => n + 1) }} />
      ) : !dilekce ? (
        <Yukleniyor mesaj="Belge yükleniyor…" />
      ) : !belgeHazir ? (
        <div className="bg-white rounded-2xl shadow-sm border border-dashed border-slate-300 p-10 text-center text-slate-600">
          Bu başvurunun intibak belgesi henüz hazırlanmadı. Komisyon değerlendirmesi kesinleştiğinde burada
          görüntülenecektir.
        </div>
      ) : (
        // A4 kâğıdı dar ekranlarda yatay kaydırılır; sayfanın kendisi taşmaz
        <div className="overflow-x-auto rounded-2xl bg-slate-200/70 border border-slate-200 p-4 sm:p-6">
          {/* Değerlendiren öğretim elemanının adı API yanıtında yok (yalnızca degerlendiren_id) */}
          <IntibakFormuPDF dilekce={dilekce} hazirlayan="" gorunum="ekran" />
        </div>
      )}
    </PanelLayout>
  )
}
