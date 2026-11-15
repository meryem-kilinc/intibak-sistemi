import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import PanelLayout from '../../components/layout/PanelLayout'
import BolumBasligi from '../../components/ui/BolumBasligi'
import DurumEtiketi from '../../components/ui/DurumEtiketi'
import { HataKutusu, Yukleniyor } from '../../components/ui/YuklemeDurumu'
import { arsivle as arsivleApi, getTumDilekceleri } from '../../services/petition'
import { hataMesaji } from '../../utils/hata'
import { tarihFormatla } from '../../utils/tarih'
import {
  ARSIVLENDI,
  KOMISYON_TAMAMLANDI,
  arsivlendi,
  komisyonTamamladi,
  ogrenciIsleriDurumu,
} from '../../utils/ogrenciIsleri'

// Öğrenci İşleri Daire Başkanlığı paneli.
// Yalnızca görüntüleme ve arşivleme yapılır; akademik karar verilmez.

const devamEdiyor = (d) => !komisyonTamamladi(d) && !arsivlendi(d)

const filtreler = [
  { anahtar: 'tumu', etiket: 'Tümü', uygun: () => true },
  { anahtar: 'beklemede', etiket: 'Beklemede', uygun: (d) => devamEdiyor(d) && d.durum === 'Beklemede' },
  // Öğrenciden ek bilgi beklenen başvurular da incelemede sayılır
  { anahtar: 'inceleniyor', etiket: 'İnceleniyor', uygun: (d) => devamEdiyor(d) && d.durum !== 'Beklemede' },
  { anahtar: 'tamamlandi', etiket: 'Komisyon Tamamlandı', uygun: (d) => ogrenciIsleriDurumu(d) === KOMISYON_TAMAMLANDI },
  { anahtar: 'arsiv', etiket: 'Arşivlendi', uygun: arsivlendi },
]

const gonderimTarihi = (d) => d.olusturma_tarihi || ''

function OzetKart({ etiket, sayi, aciklama, ikon, renk }) {
  return (
    <div className="bg-white rounded-2xl shadow-sm border border-slate-200 p-4 flex items-start gap-3">
      <span className={`w-10 h-10 shrink-0 rounded-xl grid place-items-center text-lg ${renk}`} aria-hidden="true">
        {ikon}
      </span>
      <div className="min-w-0">
        <p className="text-xs font-medium text-slate-500">{etiket}</p>
        <p className="text-2xl font-extrabold text-slate-800 leading-tight">{sayi}</p>
        <p className="text-[11px] text-slate-400 mt-0.5">{aciklama}</p>
      </div>
    </div>
  )
}

function Bilgi({ etiket, children, className = '' }) {
  return (
    <div className={`min-w-0 ${className}`}>
      <dt className="text-[11px] font-medium uppercase tracking-wide text-slate-500">{etiket}</dt>
      <dd className="text-sm font-semibold text-slate-800 mt-0.5 truncate">{children || '—'}</dd>
    </div>
  )
}

export default function OgrenciIsleriPanel() {
  const navigate = useNavigate()
  const [dilekceler, setDilekceler] = useState([])
  const [yukleniyor, setYukleniyor] = useState(true)
  const [hata, setHata] = useState('')
  const [yenile, setYenile] = useState(0)
  const [aktifFiltre, setAktifFiltre] = useState('tumu')
  const [arsivlenecek, setArsivlenecek] = useState(null)
  const [arsivleniyor, setArsivleniyor] = useState(false)
  const [arsivHatasi, setArsivHatasi] = useState('')
  const [bildirim, setBildirim] = useState(null)
  const iptalButonu = useRef(null)

  // Tüm başvurular tek seferde çekilir; filtreler (arşiv bayrağı dahil) istemcide uygulanır.
  useEffect(() => {
    let iptal = false
    getTumDilekceleri()
      .then((liste) => {
        if (iptal) return
        setDilekceler(liste)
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

  // Bildirim 4 sn sonra kaybolur
  useEffect(() => {
    if (!bildirim) return
    const zamanlayici = setTimeout(() => setBildirim(null), 4000)
    return () => clearTimeout(zamanlayici)
  }, [bildirim])

  // Modal: odak İptal'de, Esc kapatır
  useEffect(() => {
    if (!arsivlenecek) return
    iptalButonu.current?.focus()
    const tus = (e) => e.key === 'Escape' && !arsivleniyor && setArsivlenecek(null)
    window.addEventListener('keydown', tus)
    return () => window.removeEventListener('keydown', tus)
  }, [arsivlenecek, arsivleniyor])

  const tumu = [...dilekceler].sort((a, b) => gonderimTarihi(b).localeCompare(gonderimTarihi(a)))
  const filtre = filtreler.find((f) => f.anahtar === aktifFiltre)
  const gorunen = tumu.filter(filtre.uygun)

  const ozet = {
    toplam: tumu.length,
    incelemede: tumu.filter(devamEdiyor).length,
    tamamlanan: tumu.filter((d) => ogrenciIsleriDurumu(d) === KOMISYON_TAMAMLANDI).length,
    arsivlenen: tumu.filter(arsivlendi).length,
  }

  const arsivlemeyiAc = (d) => {
    setArsivHatasi('')
    setArsivlenecek(d)
  }

  const arsivle = async () => {
    setArsivleniyor(true)
    setArsivHatasi('')
    try {
      const guncel = await arsivleApi(arsivlenecek.id)
      setDilekceler((onceki) => onceki.map((d) => (d.id === guncel.id ? guncel : d)))
      setBildirim(`${arsivlenecek.ogrenci_ad} adlı öğrencinin başvurusu arşivlendi.`)
      setArsivlenecek(null)
    } catch (e) {
      setArsivHatasi(hataMesaji(e, 'Başvuru arşivlenemedi.'))
    } finally {
      setArsivleniyor(false)
    }
  }

  return (
    <PanelLayout sayfaBasligi="Öğrenci İşleri Paneli">
      {/* Özet kartları */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4 mb-8">
        <OzetKart etiket="Toplam Başvuru" sayi={ozet.toplam} aciklama="Sistemdeki tüm başvurular"
          ikon="📋" renk="bg-[#1a3a6b]/10" />
        <OzetKart etiket="İncelemede" sayi={ozet.incelemede} aciklama="Komisyon değerlendirmesi sürüyor"
          ikon="⏳" renk="bg-sky-100" />
        <OzetKart etiket="Tamamlanan" sayi={ozet.tamamlanan} aciklama="Arşivlenmeyi bekliyor"
          ikon="✓" renk="bg-indigo-100 text-indigo-700" />
        <OzetKart etiket="Arşivlenen" sayi={ozet.arsivlenen} aciklama="Arşive kaldırılan kayıtlar"
          ikon="🗄️" renk="bg-zinc-200" />
      </div>

      <BolumBasligi no={1} baslik="Tüm Başvurular" aciklama="Sisteme yapılan tüm intibak başvuruları" />

      {bildirim && (
        <div role="status"
          className="flex items-center gap-2 bg-emerald-50 border border-emerald-200 text-emerald-900 text-sm font-medium rounded-xl px-4 py-3 mb-5">
          <span aria-hidden="true">✓</span> {bildirim}
        </div>
      )}

      {/* Durum filtresi */}
      <div role="tablist" aria-label="Durum filtresi" className="flex flex-wrap gap-2 mb-5">
        {filtreler.map((f) => {
          const aktif = f.anahtar === aktifFiltre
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
                {tumu.filter(f.uygun).length}
              </span>
            </button>
          )
        })}
      </div>

      {/* Liste */}
      {yukleniyor ? (
        <Yukleniyor mesaj="Başvurular yükleniyor…" />
      ) : hata ? (
        <HataKutusu mesaj={hata} onTekrarDene={tekrarDene} />
      ) : gorunen.length === 0 ? (
        <div className="bg-white rounded-2xl shadow-sm border border-dashed border-slate-300 p-10 text-center text-slate-500">
          {tumu.length === 0 ? 'Henüz başvuru bulunmuyor.' : `"${filtre.etiket}" durumunda başvuru bulunmuyor.`}
        </div>
      ) : (
        <div className="space-y-4">
          {gorunen.map((d) => {
            const durum = ogrenciIsleriDurumu(d)
            return (
              <article key={d.id}
                className={`bg-white rounded-2xl shadow-sm hover:shadow-md border border-slate-200 transition-shadow ${
                  durum === ARSIVLENDI ? 'opacity-80' : ''
                }`}>
                <div className="p-5 flex flex-col md:flex-row md:items-center gap-4">
                  <div className="flex-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 mb-3">
                      <h3 className="font-bold text-slate-800 text-base">{d.ogrenci_ad}</h3>
                      <span className="text-sm text-slate-500">{d.ogrenci_no}</span>
                      <DurumEtiketi durum={durum} />
                    </div>
                    <dl className="grid grid-cols-2 sm:grid-cols-3 gap-4">
                      <Bilgi etiket="Geldiği Üniversite" className="col-span-2 sm:col-span-1">
                        {d.geldigi_universite}
                      </Bilgi>
                      <Bilgi etiket="Geldiği Bölüm">{d.geldigi_bolum}</Bilgi>
                      <Bilgi etiket="Geliş Türü">{d.gelis_turu}</Bilgi>
                      <Bilgi etiket="Gönderim Tarihi">{tarihFormatla(gonderimTarihi(d))}</Bilgi>
                      <Bilgi etiket="Son Güncelleme">{tarihFormatla(d.guncelleme_tarihi || gonderimTarihi(d))}</Bilgi>
                      {komisyonTamamladi(d) && <Bilgi etiket="Komisyon Sonucu">{d.durum}</Bilgi>}
                    </dl>
                  </div>

                  <div className="shrink-0 flex flex-row md:flex-col gap-2">
                    <button onClick={() => navigate(`/ogrenci-isleri/dilekce/${d.id}`)}
                      className="px-5 py-2 rounded-lg text-sm font-semibold bg-[#1a3a6b] text-white hover:bg-[#15306b] shadow-sm transition">
                      Detayı Gör
                    </button>
                    {durum === KOMISYON_TAMAMLANDI && (
                      <button onClick={() => arsivlemeyiAc(d)}
                        className="px-5 py-2 rounded-lg text-sm font-semibold bg-white border border-zinc-400 text-zinc-700 hover:bg-zinc-100 transition">
                        🗄️ Arşivle
                      </button>
                    )}
                  </div>
                </div>
              </article>
            )
          })}
        </div>
      )}

      {/* Yetki notu */}
      <p className="text-xs text-slate-400 leading-relaxed mt-10 pt-4 border-t border-slate-200">
        Öğrenci İşleri Daire Başkanlığı yalnızca görüntüleme ve arşivleme yetkisine sahiptir. Akademik kararlar
        Bölüm İntibak Komisyonu ve Birim Yönetim Kurulu tarafından verilir. OBS kaydı yetkili personel tarafından
        ayrıca gerçekleştirilir.
      </p>

      {/* Arşivleme onay modalı */}
      {arsivlenecek && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 grid place-items-center p-4"
          onClick={() => !arsivleniyor && setArsivlenecek(null)}>
          <div role="dialog" aria-modal="true" aria-labelledby="arsiv-baslik"
            onClick={(e) => e.stopPropagation()}
            className="bg-white rounded-2xl shadow-xl w-full max-w-md p-6">
            <h2 id="arsiv-baslik" className="text-lg font-bold text-slate-800 mb-2">Başvuruyu Arşivle</h2>
            <p className="text-sm text-slate-600 mb-1">
              <span className="font-semibold text-slate-800">{arsivlenecek.ogrenci_ad}</span> ({arsivlenecek.ogrenci_no})
            </p>
            <p className="text-sm text-slate-700 mb-6">
              Bu başvuruyu arşivlemek istediğinize emin misiniz? Bu işlem OBS kaydı anlamına gelmez.
            </p>
            {arsivHatasi && (
              <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg px-3 py-2 -mt-3 mb-5">
                {arsivHatasi}
              </p>
            )}
            <div className="flex justify-end gap-2">
              <button ref={iptalButonu} onClick={() => setArsivlenecek(null)} disabled={arsivleniyor}
                className="px-4 py-2 rounded-lg text-sm font-semibold border border-slate-300 text-slate-700 hover:bg-slate-50 transition disabled:opacity-50">
                İptal
              </button>
              <button onClick={arsivle} disabled={arsivleniyor}
                className="px-4 py-2 rounded-lg text-sm font-semibold bg-[#1a3a6b] text-white hover:bg-[#15306b] transition disabled:opacity-60 disabled:cursor-wait">
                {arsivleniyor ? 'Arşivleniyor…' : 'Evet, Arşivle'}
              </button>
            </div>
          </div>
        </div>
      )}
    </PanelLayout>
  )
}
