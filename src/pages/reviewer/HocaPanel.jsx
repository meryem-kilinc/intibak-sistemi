import { useState } from 'react'
import { flushSync } from 'react-dom'
import { useNavigate } from 'react-router-dom'
import IntibakFormuPDF from './IntibakFormuPDF'
import { mockUsers } from '../../data/mockData'
import { basligiDegistirerekYazdir } from '../../utils/yazdir'
import PanelLayout from '../../components/layout/PanelLayout'
import BolumBasligi from '../../components/ui/BolumBasligi'
import DurumEtiketi from '../../components/ui/DurumEtiketi'
import { getMevcutKullanici } from '../../services/auth'
import { getDilekceler } from '../../services/dilekce'
import { tarihFormatla } from '../../utils/tarih'

// "İnceleniyor" = değerlendirmesi süren (öğrenciden ek bilgi beklenenler dahil)
// "Tamamlanan"  = değerlendirmesi kesinleşmiş başvurular
const filtreler = [
  { anahtar: 'tumu', etiket: 'Tümü', uygun: () => true },
  { anahtar: 'beklemede', etiket: 'Beklemede', uygun: (d) => d.durum === 'Beklemede' },
  { anahtar: 'inceleniyor', etiket: 'İnceleniyor', uygun: (d) => ['İnceleniyor', 'Ek Bilgi İstendi'].includes(d.durum) },
  { anahtar: 'tamamlanan', etiket: 'Tamamlanan', uygun: (d) => ['Onaylandı', 'Kısmen Onaylandı', 'Reddedildi'].includes(d.durum) },
]

const gonderimTarihi = (d) => d.basvuru_tarihi || d.olusturma_tarihi || ''

// Onaylı belge (intibak formu) yalnızca değerlendirmesi kesinleşmiş ve en az bir dersi onaylanmış başvurularda var
const onayliBelgeVar = (d) =>
  d.degerlendirme?.durum === 'kesin' && ['Onaylandı', 'Kısmen Onaylandı'].includes(d.durum)

const hocaAdi = (id) => Object.values(mockUsers).find((u) => u.id === id)?.ad_soyad ?? ''

function Bilgi({ etiket, children, className = '' }) {
  return (
    <div className={`min-w-0 ${className}`}>
      <dt className="text-[11px] font-medium uppercase tracking-wide text-slate-500">{etiket}</dt>
      <dd className="text-sm font-semibold text-slate-800 mt-0.5 truncate">{children}</dd>
    </div>
  )
}

export default function HocaPanel() {
  const kullanici = getMevcutKullanici()
  const navigate = useNavigate()
  const [aktifFiltre, setAktifFiltre] = useState('tumu')
  const [yazdirilacak, setYazdirilacak] = useState(null)

  const onayliBelgeyiGoster = (dilekce) => {
    // flushSync: form DOM'a hemen yazılsın ki print() doğru başvuruyu bassın
    flushSync(() => setYazdirilacak(dilekce))
    basligiDegistirerekYazdir(`Intibak_Formu_${dilekce.ogrenci_no ?? dilekce.id}`)
  }

  // Yalnızca bu öğretim elemanına atanmış başvurular, en yeni en üstte
  const atananlar = getDilekceler()
    .filter((d) => kullanici && d.atanan_hoca_id === kullanici.id)
    .sort((a, b) => gonderimTarihi(b).localeCompare(gonderimTarihi(a)))

  const filtre = filtreler.find((f) => f.anahtar === aktifFiltre)
  const gorunen = atananlar.filter(filtre.uygun)

  // IntibakFormuPDF, PanelLayout'un DIŞINDA olmalı (PanelLayout yazdırmada gizlenir)
  return (
    <>
    <PanelLayout sayfaBasligi="Öğretim Elemanı Paneli">
      <BolumBasligi
        no={1}
        baslik="Bana Atanan Başvurular"
        aciklama="Değerlendirmeniz için size atanan intibak başvuruları"
      />

      {/* Durum filtresi */}
      <div role="tablist" aria-label="Durum filtresi" className="flex flex-wrap gap-2 mb-5">
        {filtreler.map((f) => {
          const aktif = f.anahtar === aktifFiltre
          const sayi = atananlar.filter(f.uygun).length
          return (
            <button key={f.anahtar} role="tab" aria-selected={aktif}
              onClick={() => setAktifFiltre(f.anahtar)}
              className={`inline-flex items-center gap-2 px-4 py-1.5 rounded-full text-sm font-semibold border transition ${
                aktif
                  ? 'bg-[#1a3a6b] border-[#1a3a6b] text-white shadow-sm'
                  : 'bg-white border-slate-300 text-slate-600 hover:border-[#1a3a6b] hover:text-[#1a3a6b]'
              }`}>
              {f.etiket}
              <span className={`text-xs px-1.5 min-w-5 text-center rounded-full ${
                aktif ? 'bg-white/20' : 'bg-slate-100 text-slate-500'
              }`}>
                {sayi}
              </span>
            </button>
          )
        })}
      </div>

      {/* Liste */}
      {gorunen.length === 0 ? (
        <div className="bg-white rounded-2xl shadow-sm border border-dashed border-slate-300 p-10 text-center text-slate-500">
          {atananlar.length === 0
            ? 'Henüz atanmış başvuru bulunmuyor.'
            : `"${filtre.etiket}" durumunda başvuru bulunmuyor.`}
        </div>
      ) : (
        <div className="space-y-4">
          {gorunen.map((d) => (
            <article key={d.id}
              className="bg-white rounded-2xl shadow-sm hover:shadow-md border border-slate-200 transition-shadow">
              <div className="p-5 flex flex-col md:flex-row md:items-center gap-4">
                <div className="flex-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 mb-3">
                    <h3 className="font-bold text-slate-800 text-base">{d.ogrenci_ad}</h3>
                    <span className="text-sm text-slate-500">{d.ogrenci_no}</span>
                    <DurumEtiketi durum={d.durum} />
                    {onayliBelgeVar(d) && (
                      <button onClick={() => onayliBelgeyiGoster(d)}
                        className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-800 bg-emerald-50 border border-emerald-300 px-3 py-1 rounded-full hover:bg-emerald-100 transition">
                        📄 Onaylı Belgeyi Gör
                      </button>
                    )}
                  </div>
                  <dl className="grid grid-cols-2 sm:grid-cols-3 gap-4">
                    <Bilgi etiket="Geldiği Üniversite" className="col-span-2 sm:col-span-1">
                      {d.geldigi_universite}
                    </Bilgi>
                    <Bilgi etiket="Ders Sayısı">{d.dersler.length} ders</Bilgi>
                    <Bilgi etiket="Gönderim Tarihi">{tarihFormatla(gonderimTarihi(d)) || '—'}</Bilgi>
                  </dl>
                </div>

                <button
                  onClick={() => navigate(`/hoca/dilekce/${d.id}`)}
                  className="shrink-0 px-5 py-2 rounded-lg text-sm font-semibold bg-[#1a3a6b] text-white hover:bg-[#15306b] shadow-sm transition">
                  İncele
                </button>
              </div>
            </article>
          ))}
        </div>
      )}
    </PanelLayout>

    {yazdirilacak && (
      <IntibakFormuPDF dilekce={yazdirilacak} hazirlayan={hocaAdi(yazdirilacak.atanan_hoca_id)} />
    )}
    </>
  )
}
