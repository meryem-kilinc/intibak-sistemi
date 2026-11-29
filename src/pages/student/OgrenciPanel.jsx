import { useEffect, useState } from 'react'
import { flushSync } from 'react-dom'
import { useNavigate } from 'react-router-dom'
import DileckePDF from './DileckePDF'
import PanelLayout from '../../components/layout/PanelLayout'
import BolumBasligi from '../../components/ui/BolumBasligi'
import DurumEtiketi from '../../components/ui/DurumEtiketi'
import { HataKutusu, Yukleniyor } from '../../components/ui/YuklemeDurumu'
import { getMevcutKullanici } from '../../services/auth'
import { getBelgeler, getMineDilekceleri, uyarla } from '../../services/petition'
import { hataMesaji } from '../../utils/hata'
import { tarihFormatla } from '../../utils/tarih'
import { basligiDegistirerekYazdir } from '../../utils/yazdir'

export default function OgrenciPanel() {
  const kullanici = getMevcutKullanici()
  const navigate = useNavigate()
  const [yazdirilacak, setYazdirilacak] = useState(null)
  const [benimDilekçeler, setBenimDilekceler] = useState([])
  const [yukleniyor, setYukleniyor] = useState(true)
  const [hata, setHata] = useState('')
  const [yenile, setYenile] = useState(0)

  useEffect(() => {
    let iptal = false
    getMineDilekceleri()
      .then((liste) => {
        if (iptal) return
        setBenimDilekceler(liste)
        setHata('')
      })
      .catch((e) => !iptal && setHata(hataMesaji(e, 'Başvurular yüklenemedi.')))
      .finally(() => !iptal && setYukleniyor(false))
    return () => { iptal = true }
  }, [yenile])

  const tekrarDene = () => {
    setYukleniyor(true)
    setYenile((n) => n + 1)
  }

  const pdfIndir = async (dilekce) => {
    // Dilekçe PDF'inde belge adları da yer alır; belgeler dilekçe yanıtında olmadığı için ayrıca çekilir.
    let yazdirilacakDilekce = dilekce
    try {
      yazdirilacakDilekce = uyarla(dilekce, await getBelgeler(dilekce.id))
    } catch {
      // Belge listesi alınamazsa dilekçe belge adları olmadan yazdırılır.
    }
    // flushSync: dilekçe DOM'a hemen yazılsın ki print() doğru içeriği bassın.
    flushSync(() => setYazdirilacak(yazdirilacakDilekce))
    basligiDegistirerekYazdir(`Intibak_Dilekcesi_${dilekce.ogrenci_no || dilekce.id}`)
  }

  return (
    <>
      {/* PanelLayout "no-print": yazdırmada panel gizlenir, yalnızca dilekçe basılır. */}
      <PanelLayout sayfaBasligi="Öğrenci Paneli">

        {/* Öğrenci Bilgileri */}
        <div className="bg-white rounded-2xl shadow-sm border border-slate-200 p-5 mb-8">
          <dl className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-sm">
            {[
              ['Ad Soyad', kullanici?.ad_soyad],
              ['Öğrenci No', kullanici?.ogrenci_no],
              ['Bölüm', kullanici?.bolum],
              ['Dönem', kullanici?.donem],
            ].map(([etiket, deger]) => (
              <div key={etiket}>
                <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">{etiket}</dt>
                <dd className="font-semibold text-slate-800 mt-0.5">{deger ?? '—'}</dd>
              </div>
            ))}
          </dl>
        </div>

        {/* 1 · Başvurularım */}
        <BolumBasligi
          no={1}
          baslik="Başvurularım"
          aciklama="Oluşturduğunuz intibak dilekçeleri ve güncel durumları"
          aksiyon={
            <button
              onClick={() => navigate('/ogrenci/yeni')}
              className="bg-[#1a3a6b] text-white px-4 py-2 rounded-lg text-sm font-semibold shadow-sm hover:bg-[#15306b] transition">
              + Yeni Dilekçe
            </button>
          }
        />

        {yukleniyor ? (
          <Yukleniyor mesaj="Başvurularınız yükleniyor…" />
        ) : hata ? (
          <HataKutusu mesaj={hata} onTekrarDene={tekrarDene} />
        ) : benimDilekçeler.length === 0 ? (
          <div className="bg-white rounded-2xl shadow-sm border border-dashed border-slate-300 p-10 text-center">
            <p className="text-slate-500">Henüz dilekçe oluşturmadınız.</p>
            <button onClick={() => navigate('/ogrenci/yeni')}
              className="mt-3 text-sm font-semibold text-[#1a3a6b] hover:underline">
              İlk dilekçenizi oluşturun →
            </button>
          </div>
        ) : (
          <div className="space-y-4">
            {benimDilekçeler.map((d) => (
              <article key={d.id}
                className="bg-white rounded-2xl shadow-sm hover:shadow-md border border-slate-200 p-5 transition-shadow">
                <div className="flex flex-col sm:flex-row sm:justify-between sm:items-start gap-4">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2 mb-1">
                      <DurumEtiketi durum={d.durum} />
                      {d.degerlendirme_durumu === 'kesin' && ['Onaylandı', 'Kısmen Onaylandı'].includes(d.durum) && (
                        <button onClick={() => navigate(`/ogrenci/dilekce/${d.id}`)}
                          className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-800 bg-emerald-50 border border-emerald-300 px-3 py-1 rounded-full hover:bg-emerald-100 transition">
                          📄 Onaylı Belgeyi Gör
                        </button>
                      )}
                      <span className="text-xs text-slate-400">
                        {tarihFormatla(d.basvuru_tarihi || d.olusturma_tarihi)}
                      </span>
                    </div>
                    <h3 className="font-bold text-slate-800 text-base">
                      {d.geldigi_universite} — {d.geldigi_bolum}
                    </h3>
                    <p className="text-sm text-slate-500 mt-1">
                      {d.gelis_turu} · {d.dersler.length} ders
                    </p>
                    {d.hoca_notu && (
                      <p className="text-sm text-[#1a3a6b] bg-[#1a3a6b]/5 border border-[#1a3a6b]/15 rounded-lg px-3 py-2 mt-3">
                        <span className="font-semibold">Öğretim elemanı notu:</span> {d.hoca_notu}
                      </p>
                    )}
                  </div>

                  <div className="flex flex-col items-start sm:items-end gap-1.5 shrink-0">
                    <div className="flex flex-wrap gap-2">
                      <button onClick={() => navigate(`/ogrenci/dilekce/${d.id}`)}
                        className="text-sm font-semibold bg-[#1a3a6b] text-white px-4 py-1.5 rounded-lg shadow-sm hover:bg-[#15306b] transition">
                        Detayı Gör
                      </button>
                      <button onClick={() => pdfIndir(d)}
                        className="text-sm font-semibold text-[#1a3a6b] border border-[#1a3a6b] px-4 py-1.5 rounded-lg hover:bg-[#1a3a6b] hover:text-white transition">
                        PDF İndir
                      </button>
                    </div>
                    <p className="text-[11px] leading-snug text-slate-500 sm:text-right max-w-[13rem]">
                      ⓘ Yazdır penceresinde "Üstbilgi ve altbilgi" seçeneğini kapatın.
                    </p>
                  </div>
                </div>
              </article>
            ))}
          </div>
        )}
      </PanelLayout>

      <DileckePDF dilekce={yazdirilacak} />
    </>
  )
}
