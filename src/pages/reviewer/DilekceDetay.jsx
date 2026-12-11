import { useEffect, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import PanelLayout from '../../components/layout/PanelLayout'
import BelgelerBolumu from '../../components/ui/BelgelerBolumu'
import BolumBasligi from '../../components/ui/BolumBasligi'
import DurumEtiketi from '../../components/ui/DurumEtiketi'
import KararEtiketi from '../../components/ui/KararEtiketi'
import { HataKutusu, Yukleniyor } from '../../components/ui/YuklemeDurumu'
import { getMevcutKullanici } from '../../services/auth'
import { degerlendirme, getDilekceVeBelgeler, incelemeyeAl, uyarla } from '../../services/petition'
import { hataMesaji } from '../../utils/hata'
import { tarihFormatla } from '../../utils/tarih'
import { basligiDegistirerekYazdir } from '../../utils/yazdir'
import IntibakFormuPDF from './IntibakFormuPDF'

// ---------- Karar tanımları ----------
const KARARLAR = {
  uygun: {
    buton: '✓ Uygun',
    aktif: 'bg-emerald-600 border-emerald-600 text-white shadow-sm',
    pasif: 'bg-white border-emerald-300 text-emerald-700 hover:bg-emerald-50',
    kenar: 'border-l-emerald-500',
  },
  uygun_degil: {
    buton: '✗ Uygun Değil',
    aktif: 'bg-red-600 border-red-600 text-white shadow-sm',
    pasif: 'bg-white border-red-300 text-red-700 hover:bg-red-50',
    kenar: 'border-l-red-500',
  },
  ek_belge: {
    buton: '? Ek Belge',
    aktif: 'bg-amber-500 border-amber-500 text-white shadow-sm',
    pasif: 'bg-white border-amber-300 text-amber-700 hover:bg-amber-50',
    kenar: 'border-l-amber-500',
  },
}

const SINIFLAR = [1, 2, 3, 4]

const gerekceGerekli = (karar) => karar === 'uygun_degil' || karar === 'ek_belge'

// Kesinleştirme sonrası başvurunun alacağı durum
const sonucDurumu = ({ uygun, toplam }) => {
  if (uygun === toplam) return 'Onaylandı'
  if (uygun === 0) return 'Reddedildi'
  return 'Kısmen Onaylandı'
}

const baslangicKararlari = (dilekce) =>
  Object.fromEntries(
    (dilekce?.dersler ?? []).map((d) => {
      const kayitli = dilekce.degerlendirme?.dersler?.[d.id]
      return [d.id, { karar: kayitli?.karar ?? null, gerekce: kayitli?.gerekce ?? '' }]
    })
  )

// ---------- Küçük bileşenler ----------
function Bilgi({ etiket, children }) {
  return (
    <div className="min-w-0">
      <dt className="text-[11px] font-medium uppercase tracking-wide text-slate-500">{etiket}</dt>
      <dd className="text-sm font-semibold text-slate-800 mt-0.5">{children || '—'}</dd>
    </div>
  )
}

function OzetKutusu({ etiket, sayi, renk }) {
  return (
    <div className="bg-white rounded-xl border border-slate-200 shadow-sm px-4 py-3">
      <p className="text-xs font-medium text-slate-500">{etiket}</p>
      <p className={`text-2xl font-extrabold mt-1 ${renk}`}>{sayi}</p>
    </div>
  )
}

function GeriButonu() {
  const navigate = useNavigate()
  return (
    <button onClick={() => navigate('/hoca')}
      className="text-sm bg-white/10 hover:bg-white/20 border border-white/30 px-3 py-1.5 rounded-lg font-medium transition">
      ← Başvurulara Dön
    </button>
  )
}

// İncelemeye alınabilir: henüz kimse açmamış, arşivlenmemiş, değerlendirmesi kesinleşmemiş başvuru
const incelemeyeAlinabilir = (d) =>
  d.durum === 'Beklemede' && !d.arsivlendi && d.degerlendirme_durumu !== 'kesin'

// ---------- Sayfa ----------
// Dilekçe ve belgeleri API'den çeker. Başvuru "Beklemede" ise açılır açılmaz incelemeye alınır
// (PATCH /petitions/{id}/status). Ardından değerlendirme formu yüklenen veriyle başlatılır.
export default function DilekceDetay() {
  const { id } = useParams()
  const [veri, setVeri] = useState(null) // { dilekce, uyari }
  const [hata, setHata] = useState('')
  const [yenile, setYenile] = useState(0)

  useEffect(() => {
    let iptal = false
    const yukle = async () => {
      try {
        let d = await getDilekceVeBelgeler(id)
        let uyari = null
        if (incelemeyeAlinabilir(d)) {
          try {
            d = uyarla(await incelemeyeAl(d.id), d.belgeListesi)
          } catch (e) {
            // İncelemeye alınamasa da değerlendirme yapılabilir (ilk taslak kaydı durumu zaten İnceleniyor yapar)
            uyari = { tur: 'uyari', mesaj: `Başvuru incelemeye alınamadı: ${hataMesaji(e)}` }
          }
        }
        if (!iptal) {
          setVeri({ dilekce: d, uyari })
          setHata('')
        }
      } catch (e) {
        if (!iptal) setHata(hataMesaji(e, 'Başvuru yüklenemedi.'))
      }
    }
    yukle()
    return () => { iptal = true }
  }, [id, yenile])

  if (!veri) {
    return (
      <PanelLayout sayfaBasligi="Başvuru Değerlendirme" aksiyon={<GeriButonu />}>
        {hata
          ? <HataKutusu mesaj={hata} onTekrarDene={() => { setHata(''); setYenile((n) => n + 1) }} />
          : <Yukleniyor mesaj="Başvuru yükleniyor…" />}
      </PanelLayout>
    )
  }

  return <DegerlendirmeFormu key={veri.dilekce.id} baslangic={veri.dilekce} ilkBildirim={veri.uyari} />
}

function DegerlendirmeFormu({ baslangic, ilkBildirim }) {
  const kullanici = getMevcutKullanici()

  const [dilekce, setDilekce] = useState(baslangic)
  const [kararlar, setKararlar] = useState(() => baslangicKararlari(baslangic))
  const [sinif, setSinif] = useState(() => baslangic.degerlendirme?.sinif ?? null)
  const [gerekceDokunulan, setGerekceDokunulan] = useState({})
  const [onayAcik, setOnayAcik] = useState(false)
  const [bildirim, setBildirim] = useState(ilkBildirim) // { tur: 'basari' | 'uyari', mesaj }
  const [islemde, setIslemde] = useState(null) // 'taslak' | 'ek_bilgi' | 'kesinlestir'
  const iptalButonu = useRef(null)

  // Başarı bildirimi 4 sn, uyarı/hata 8 sn sonra kaybolur
  useEffect(() => {
    if (!bildirim) return
    const zamanlayici = setTimeout(() => setBildirim(null), bildirim.tur === 'basari' ? 4000 : 8000)
    return () => clearTimeout(zamanlayici)
  }, [bildirim])

  // Modal: odak İptal'de, Esc kapatır
  useEffect(() => {
    if (!onayAcik) return
    iptalButonu.current?.focus()
    const tus = (e) => e.key === 'Escape' && setOnayAcik(false)
    window.addEventListener('keydown', tus)
    return () => window.removeEventListener('keydown', tus)
  }, [onayAcik])

  // Arşivlenmiş veya kesinleşmiş başvuru değiştirilemez (backend 409 döner)
  const saltOkunur = dilekce.degerlendirme_durumu === 'kesin' || dilekce.arsivlendi
  const dersler = dilekce.dersler ?? []
  // Formdaki "Hazırlayan": değerlendiren öğretim elemanı. API yalnızca degerlendiren_id döner;
  // oturumdaki hoca değerlendirdiyse onun adı kullanılır.
  const hazirlayanAdi =
    !dilekce.degerlendiren_id || dilekce.degerlendiren_id === kullanici?.id ? kullanici?.ad_soyad ?? '' : ''

  const intibakFormunuYazdir = () =>
    basligiDegistirerekYazdir(`Intibak_Formu_${dilekce.ogrenci_no || dilekce.id}`)

  // ---------- Hesaplamalar ----------
  const sayilar = {
    toplam: dersler.length,
    uygun: dersler.filter((d) => kararlar[d.id]?.karar === 'uygun').length,
    uygunDegil: dersler.filter((d) => kararlar[d.id]?.karar === 'uygun_degil').length,
    ekBelge: dersler.filter((d) => kararlar[d.id]?.karar === 'ek_belge').length,
  }
  sayilar.bekleyen = sayilar.toplam - sayilar.uygun - sayilar.uygunDegil - sayilar.ekBelge

  const eksikGerekceler = dersler.filter((d) => {
    const k = kararlar[d.id]
    return gerekceGerekli(k?.karar) && !k.gerekce.trim()
  })
  // Backend kesinleştirmede iki zorunlu belgeyi de arar (yoksa 422 döner)
  const eksikBelge = !dilekce.belgeler?.transkript || !dilekce.belgeler?.hedef_ders_icerikleri
  const kesinlestirilebilir =
    sinif !== null && sayilar.bekleyen === 0 && eksikGerekceler.length === 0 && !eksikBelge
  const ekBilgiIstenebilir = sayilar.ekBelge > 0 && eksikGerekceler.length === 0

  const engelNedeni = [
    sinif === null && 'intibak sınıfı seçilmedi',
    eksikBelge && 'transkript veya KSÜ hedef ders paketi eksik',
    sayilar.bekleyen > 0 && `${sayilar.bekleyen} ders karar bekliyor`,
    eksikGerekceler.length > 0 && `${eksikGerekceler.length} gerekçe eksik`,
  ].filter(Boolean).join(' · ')

  // ---------- İşlemler ----------
  const kararSec = (dersId, karar) => {
    if (saltOkunur || islemde) return
    setKararlar((onceki) => ({
      ...onceki,
      // Aynı karara tekrar basılırsa seçim kaldırılır
      [dersId]: { ...onceki[dersId], karar: onceki[dersId].karar === karar ? null : karar },
    }))
  }

  const gerekceYaz = (dersId, gerekce) => {
    setKararlar((onceki) => ({ ...onceki, [dersId]: { ...onceki[dersId], gerekce } }))
  }

  // PUT /petitions/{id}/degerlendirme gövdesindeki dersler. ders_id olarak dersin backend id'si (d.id) kullanılır.
  // "Uygun" seçilen derslerin gerekçesi gönderilmez.
  const dersKararlari = () =>
    dersler.map((d) => {
      const k = kararlar[d.id] ?? { karar: null, gerekce: '' }
      return {
        ders_id: d.id,
        karar: k.karar,
        gerekce: gerekceGerekli(k.karar) ? k.gerekce.trim() || null : null,
      }
    })

  // Değerlendirmeyi backend'e gönderir; başarılıysa sayfadaki dilekçeyi yanıtla günceller.
  const gonder = async (islem, { hoca_notu = null, basariMesaji }) => {
    setIslemde(islem)
    try {
      const guncel = await degerlendirme(dilekce.id, {
        islem,
        intibak_sinifi: sinif,
        hoca_notu,
        dersler: dersKararlari(),
      })
      setDilekce(uyarla(guncel, dilekce.belgeListesi))
      setBildirim({ tur: 'basari', mesaj: basariMesaji })
      return true
    } catch (e) {
      setBildirim({ tur: 'uyari', mesaj: hataMesaji(e, 'Değerlendirme kaydedilemedi.') })
      return false
    } finally {
      setIslemde(null)
    }
  }

  const gerekceleriGoster = () =>
    setGerekceDokunulan(Object.fromEntries(dersler.map((d) => [d.id, true])))

  const taslakKaydet = () =>
    gonder('taslak', { basariMesaji: 'Taslak kaydedildi. Değerlendirmeye daha sonra devam edebilirsiniz.' })

  const ekBilgiIste = () => {
    if (!ekBilgiIstenebilir) {
      gerekceleriGoster()
      setBildirim({
        tur: 'uyari',
        mesaj: sayilar.ekBelge === 0
          ? 'Ek bilgi istemek için en az bir derste "Ek Belge" seçmelisiniz.'
          : 'Ek belge istenen derslerin gerekçelerini doldurun.',
      })
      return
    }
    const istenenler = dersler
      .filter((d) => kararlar[d.id]?.karar === 'ek_belge')
      .map((d) => `${d.kaynak_ders_kodu}: ${kararlar[d.id].gerekce.trim()}`)
      .join(' · ')
    gonder('ek_bilgi', {
      hoca_notu: `Ek belge/bilgi istenen dersler — ${istenenler}`,
      basariMesaji: `${sayilar.ekBelge} ders için öğrenciden ek bilgi istendi.`,
    })
  }

  const kesinlestir = async () => {
    const basarili = await gonder('kesinlestir', {
      hoca_notu: `${sayilar.toplam} dersten ${sayilar.uygun} tanesi uygun bulunmuştur. İntibak sınıfı: ${sinif}. Sınıf.`,
      basariMesaji: 'Değerlendirme kesinleştirildi.',
    })
    setOnayAcik(false)
    if (basarili) window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  // ---------- Görünüm ----------
  // IntibakFormuPDF, PanelLayout'un DIŞINDA olmalı: PanelLayout yazdırmada (no-print) gizlenir,
  // içindeki her şeyle birlikte.
  return (
    <>
    <PanelLayout sayfaBasligi="Başvuru Değerlendirme" aksiyon={<GeriButonu />}>
      <div className="pb-36 sm:pb-28">

        {saltOkunur && (
          <div className="flex items-start gap-3 bg-emerald-50 border border-emerald-200 text-emerald-900 rounded-xl px-4 py-3 mb-6">
            <span className="text-lg leading-none" aria-hidden="true">🔒</span>
            <div className="text-sm">
              <p className="font-semibold">Değerlendirme kesinleştirildi</p>
              <p className="text-emerald-800">
                {tarihFormatla(dilekce.degerlendirme.tarih)} tarihinde kesinleştirilen bu değerlendirme artık
                değiştirilemez.
              </p>
            </div>
          </div>
        )}

        {/* Üst bölüm: başvuru bilgileri */}
        <section className="bg-white rounded-2xl shadow-sm border border-slate-200 p-5 mb-8">
          <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
            <div>
              <h2 className="text-xl font-bold text-slate-800">{dilekce.ogrenci_ad}</h2>
              <p className="text-sm text-slate-500">{dilekce.ogrenci_no}</p>
            </div>
            <DurumEtiketi durum={dilekce.durum} />
          </div>
          <dl className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <Bilgi etiket="Geldiği Üniversite">{dilekce.geldigi_universite}</Bilgi>
            <Bilgi etiket="Geldiği Bölüm">{dilekce.geldigi_bolum}</Bilgi>
            <Bilgi etiket="Geliş Türü">{dilekce.gelis_turu}</Bilgi>
            <Bilgi etiket="Gönderim Tarihi">
              {tarihFormatla(dilekce.olusturma_tarihi)}
            </Bilgi>
          </dl>
          <div className="mt-4 pt-4 border-t border-slate-100">
            <BelgelerBolumu dilekce={dilekce} onYazdir={intibakFormunuYazdir} />
          </div>
          {dilekce.aciklama && (
            <p className="text-sm text-slate-600 mt-3">
              <span className="font-semibold text-slate-700">Öğrenci açıklaması:</span> {dilekce.aciklama}
            </p>
          )}
        </section>

        {/* İntibak edilecek sınıf */}
        <BolumBasligi
          no={1}
          baslik="İntibak Edilecek Sınıf"
          aciklama={saltOkunur ? undefined : 'Öğrencinin intibakının yapılacağı sınıfı seçin. Kesinleştirme için zorunludur.'}
        />
        <section className="bg-white rounded-2xl shadow-sm border border-slate-200 p-5 mb-8">
          {saltOkunur ? (
            <p className="text-sm text-slate-700">
              İntibak sınıfı:{' '}
              <span className="font-bold text-[#1a3a6b]">{sinif ? `${sinif}. Sınıf` : 'Belirtilmemiş'}</span>
            </p>
          ) : (
            <fieldset>
              <legend className="block text-sm font-medium text-slate-700 mb-3">
                Sınıf <span className="text-red-500">*</span>
              </legend>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                {SINIFLAR.map((s) => {
                  const secili = sinif === s
                  return (
                    <label key={s}
                      className={`flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg border text-sm font-semibold cursor-pointer transition focus-within:ring-2 focus-within:ring-[#1a3a6b]/40 ${
                        secili
                          ? 'bg-[#1a3a6b] border-[#1a3a6b] text-white shadow-sm'
                          : 'bg-white border-slate-300 text-slate-700 hover:border-[#1a3a6b] hover:text-[#1a3a6b]'
                      }`}>
                      <input type="radio" name="intibak-sinifi" value={s} checked={secili}
                        onChange={() => setSinif(s)} className="sr-only" />
                      {s}. Sınıf
                    </label>
                  )
                })}
              </div>
              {sinif === null && (
                <p className="text-xs text-slate-500 mt-2">Henüz sınıf seçilmedi.</p>
              )}
            </fieldset>
          )}
        </section>

        {/* Ders değerlendirme */}
        <BolumBasligi
          no={2}
          baslik="Ders Değerlendirme"
          aciklama={saltOkunur
            ? 'Kesinleştirilmiş ders kararları'
            : 'Her ders için karar verin. "Uygun Değil" ve "Ek Belge" kararlarında gerekçe zorunludur.'}
        />

        <div className="space-y-4 mb-8">
          {dersler.map((d, i) => {
            const k = kararlar[d.id] ?? { karar: null, gerekce: '' }
            const gerekceAcik = gerekceGerekli(k.karar)
            const gerekceHatali = gerekceAcik && !k.gerekce.trim() && gerekceDokunulan[d.id]
            const gerekceId = `gerekce-${d.id}`
            return (
              <article key={d.id}
                className={`bg-white rounded-2xl shadow-sm border border-slate-200 border-l-4 ${
                  KARARLAR[k.karar]?.kenar ?? 'border-l-slate-300'
                }`}>
                <div className="p-5">
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
                    <span className="text-sm font-bold text-[#1a3a6b]">{i + 1}. Ders</span>
                    <KararEtiketi karar={k.karar} />
                  </div>

                  {/* Önceki ders → KSÜ karşılığı */}
                  <div className="grid grid-cols-1 md:grid-cols-[1fr_auto_1fr] gap-3 items-stretch">
                    <div className="rounded-xl bg-slate-50 border border-slate-200 p-3">
                      <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 mb-1">
                        Önceki Üniversite
                      </p>
                      <p className="text-sm font-bold text-slate-800">{d.kaynak_ders_kodu}</p>
                      <p className="text-sm text-slate-700">{d.kaynak_ders_adi}</p>
                      <p className="text-xs text-slate-500 mt-1">
                        Not: <span className="font-bold text-slate-800">{d.kaynak_not}</span>
                      </p>
                    </div>
                    <div className="hidden md:flex items-center text-slate-400 text-xl" aria-hidden="true">→</div>
                    <div className="rounded-xl bg-[#1a3a6b]/5 border border-[#1a3a6b]/15 p-3">
                      <p className="text-[11px] font-semibold uppercase tracking-wide text-[#1a3a6b]/70 mb-1">
                        KSÜ Karşılığı
                      </p>
                      <p className="text-sm font-bold text-[#1a3a6b]">{d.hedef_ders_kodu}</p>
                      <p className="text-sm text-slate-700">{d.hedef_ders_adi}</p>
                    </div>
                  </div>

                  {/* Karar butonları */}
                  {!saltOkunur && (
                    <div className="flex flex-wrap gap-2 mt-4" role="group" aria-label={`${i + 1}. ders kararı`}>
                      {Object.entries(KARARLAR).map(([anahtar, tanim]) => {
                        const secili = k.karar === anahtar
                        return (
                          <button key={anahtar} type="button" aria-pressed={secili}
                            onClick={() => kararSec(d.id, anahtar)}
                            className={`px-4 py-1.5 rounded-lg text-sm font-semibold border transition ${
                              secili ? tanim.aktif : tanim.pasif
                            }`}>
                            {tanim.buton}
                          </button>
                        )
                      })}
                    </div>
                  )}

                  {/* Gerekçe */}
                  {gerekceAcik && (
                    <div className="mt-4">
                      <label htmlFor={gerekceId} className="block text-sm font-medium text-slate-700 mb-1">
                        {k.karar === 'ek_belge' ? 'İstenen belge / bilgi' : 'Gerekçe'}{' '}
                        {!saltOkunur && <span className="text-red-500">*</span>}
                      </label>
                      {saltOkunur ? (
                        <p className="text-sm text-slate-700 bg-slate-50 border border-slate-200 rounded-lg px-3 py-2">
                          {k.gerekce || '—'}
                        </p>
                      ) : (
                        <>
                          <textarea id={gerekceId} rows={2} value={k.gerekce}
                            onChange={(e) => gerekceYaz(d.id, e.target.value)}
                            onBlur={() => setGerekceDokunulan((o) => ({ ...o, [d.id]: true }))}
                            aria-invalid={gerekceHatali || undefined}
                            aria-describedby={gerekceHatali ? `${gerekceId}-hata` : undefined}
                            placeholder={k.karar === 'ek_belge'
                              ? 'ör. Dersin haftalık konu dağılımını içeren onaylı içerik belgesi'
                              : 'ör. Ders içerikleri %70 oranında örtüşmüyor'}
                            className={`w-full border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 ${
                              gerekceHatali
                                ? 'border-red-500 bg-red-50 focus:ring-red-300'
                                : 'border-slate-300 focus:ring-[#1a3a6b]/40 focus:border-[#1a3a6b]'
                            }`} />
                          {gerekceHatali && (
                            <p id={`${gerekceId}-hata`} className="text-xs text-red-600 mt-1" role="alert">
                              Bu karar için gerekçe yazmak zorunludur.
                            </p>
                          )}
                        </>
                      )}
                    </div>
                  )}
                </div>
              </article>
            )
          })}
        </div>

        {/* Alt özet */}
        <BolumBasligi no={3} baslik="Değerlendirme Özeti" />
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
          <OzetKutusu etiket="Toplam Ders" sayi={sayilar.toplam} renk="text-[#1a3a6b]" />
          <OzetKutusu etiket="Uygun" sayi={sayilar.uygun} renk="text-emerald-600" />
          <OzetKutusu etiket="Uygun Değil" sayi={sayilar.uygunDegil} renk="text-red-600" />
          <OzetKutusu etiket="Ek Belge" sayi={sayilar.ekBelge} renk="text-amber-600" />
          <OzetKutusu etiket="Karar Bekleyen" sayi={sayilar.bekleyen} renk="text-slate-500" />
        </div>
      </div>

      {/* Bildirim */}
      {bildirim && (
        <div role="status"
          className={`fixed left-1/2 -translate-x-1/2 bottom-32 sm:bottom-24 z-40 max-w-[calc(100%-2rem)] px-4 py-2.5 rounded-lg shadow-lg text-sm font-medium ${
            bildirim.tur === 'basari' ? 'bg-emerald-600 text-white' : 'bg-amber-500 text-white'
          }`}>
          {bildirim.mesaj}
        </div>
      )}

      {/* Alt sabit aksiyon barı */}
      <div className="fixed bottom-0 inset-x-0 z-30 bg-white/95 backdrop-blur border-t border-slate-200 shadow-[0_-4px_12px_rgba(0,0,0,0.06)]"
        style={{ paddingBottom: 'env(safe-area-inset-bottom, 0px)' }}>
        <div className="max-w-5xl mx-auto px-4 sm:px-6 py-3 flex flex-col sm:flex-row sm:items-center gap-3">
          <p className="text-xs text-slate-500 sm:mr-auto">
            {saltOkunur
              ? <span className="text-emerald-700 font-medium">Değerlendirme kesinleştirildi. İntibak formunu yazdırabilirsiniz.</span>
              : kesinlestirilebilir
                ? <span className="text-emerald-700 font-medium">Tüm derslere karar verildi. Değerlendirmeyi kesinleştirebilirsiniz.</span>
                : <>Kesinleştirmek için: <span className="font-semibold text-slate-700">{engelNedeni}</span></>}
          </p>
          <div className="flex flex-wrap gap-2">
            {!saltOkunur && (
              <>
                <button type="button" onClick={taslakKaydet} disabled={islemde !== null}
                  className="px-4 py-2 rounded-lg text-sm font-semibold bg-slate-100 text-slate-700 border border-slate-300 hover:bg-slate-200 transition disabled:opacity-50 disabled:cursor-wait">
                  {islemde === 'taslak' ? 'Kaydediliyor…' : 'Taslağı Kaydet'}
                </button>
                <button type="button" onClick={ekBilgiIste} disabled={islemde !== null}
                  className="px-4 py-2 rounded-lg text-sm font-semibold bg-amber-400 text-amber-950 hover:bg-amber-500 transition disabled:opacity-50 disabled:cursor-wait">
                  {islemde === 'ek_bilgi' ? 'Gönderiliyor…' : 'Öğrenciden Ek Bilgi İste'}
                </button>
                <button type="button" onClick={() => setOnayAcik(true)} disabled={!kesinlestirilebilir || islemde !== null}
                  className="px-4 py-2 rounded-lg text-sm font-semibold bg-[#1a3a6b] text-white shadow-sm hover:bg-[#15306b] transition disabled:opacity-40 disabled:cursor-not-allowed disabled:hover:bg-[#1a3a6b]">
                  Değerlendirmeyi Kesinleştir
                </button>
              </>
            )}
            <button type="button" onClick={intibakFormunuYazdir} disabled={!saltOkunur}
              title={saltOkunur ? undefined : 'Değerlendirme kesinleştirildikten sonra yazdırılabilir'}
              className="px-4 py-2 rounded-lg text-sm font-semibold bg-white text-[#1a3a6b] border border-[#1a3a6b] hover:bg-[#1a3a6b] hover:text-white transition disabled:opacity-40 disabled:cursor-not-allowed disabled:hover:bg-white disabled:hover:text-[#1a3a6b]">
              🖨 İntibak Formunu Yazdır
            </button>
          </div>
        </div>
      </div>

      {/* Kesinleştirme onay modalı */}
      {onayAcik && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 px-4"
          onClick={() => !islemde && setOnayAcik(false)}>
          <div role="dialog" aria-modal="true" aria-labelledby="kesin-baslik"
            onClick={(e) => e.stopPropagation()}
            className="bg-white rounded-2xl shadow-xl w-full max-w-md overflow-hidden">
            <div className="bg-linear-to-r from-[#1a3a6b] to-[#2f6bc0] text-white px-5 py-3">
              <h3 id="kesin-baslik" className="font-semibold">Değerlendirmeyi Kesinleştir</h3>
            </div>
            <div className="p-5 space-y-4">
              <p className="text-sm text-slate-700">
                <span className="font-semibold">{dilekce.ogrenci_ad}</span> adlı öğrencinin {sayilar.toplam} derslik
                başvurusu için kararlarınız:
              </p>
              <p className="flex justify-between text-sm bg-[#1a3a6b]/5 border border-[#1a3a6b]/15 rounded-lg px-3 py-2">
                <span className="text-[#1a3a6b]">İntibak edilecek sınıf</span>
                <span className="font-bold text-[#1a3a6b]">{sinif}. Sınıf</span>
              </p>
              <ul className="space-y-2 text-sm">
                <li className="flex justify-between bg-emerald-50 rounded-lg px-3 py-2">
                  <span className="text-emerald-800">✓ Uygun</span>
                  <span className="font-bold text-emerald-800">{sayilar.uygun} ders</span>
                </li>
                <li className="flex justify-between bg-red-50 rounded-lg px-3 py-2">
                  <span className="text-red-800">✗ Uygun Değil</span>
                  <span className="font-bold text-red-800">{sayilar.uygunDegil} ders</span>
                </li>
                <li className="flex justify-between bg-amber-50 rounded-lg px-3 py-2">
                  <span className="text-amber-800">? Ek Belge</span>
                  <span className="font-bold text-amber-800">{sayilar.ekBelge} ders</span>
                </li>
              </ul>
              <p className="text-sm text-slate-600">
                Başvuru durumu <span className="font-semibold">"{sonucDurumu(sayilar)}"</span> olarak güncellenecek.
                Kesinleştirdikten sonra değerlendirme <span className="font-semibold">değiştirilemez</span>.
              </p>
            </div>
            <div className="flex justify-end gap-3 px-5 pb-5">
              <button ref={iptalButonu} type="button" onClick={() => setOnayAcik(false)} disabled={islemde !== null}
                className="px-4 py-2 rounded-lg text-sm font-semibold text-slate-700 border border-slate-300 hover:bg-slate-100 transition disabled:opacity-50">
                İptal
              </button>
              <button type="button" onClick={kesinlestir} disabled={islemde !== null}
                className="bg-[#1a3a6b] text-white px-5 py-2 rounded-lg text-sm font-semibold hover:bg-[#15306b] transition disabled:opacity-60 disabled:cursor-wait">
                {islemde === 'kesinlestir' ? 'Kesinleştiriliyor…' : 'Onaylıyorum'}
              </button>
            </div>
          </div>
        </div>
      )}
    </PanelLayout>

    {/* Yazdırılabilir intibak formu (ekranda gizli, yalnızca yazdırmada görünür) */}
    {saltOkunur && <IntibakFormuPDF dilekce={dilekce} hazirlayan={hazirlayanAdi} />}
    </>
  )
}
