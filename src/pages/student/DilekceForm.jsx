import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getMevcutKullanici } from '../../services/auth'
import { belgeyiYukle, createDilekce, GELIS_TURLERI } from '../../services/petition'
import { hataMesaji } from '../../utils/hata'
import PanelLayout from '../../components/layout/PanelLayout'

// Backend GelisTuruEnum değerleri: formda label gösterilir, API'ye value gönderilir.
const gelisTurleri = GELIS_TURLERI

const harfNotlari = ['AA', 'BA', 'BB', 'CB', 'CC', 'DC', 'DD', 'FD', 'FF', 'G']

const bosDers = () => ({
  id: Date.now() + Math.random(),
  kaynak_ders_kodu: '',
  kaynak_ders_adi: '',
  kaynak_not: '',
  hedef_ders_kodu: '',
  hedef_ders_adi: '',
})

const belgeTurleri = [
  { anahtar: 'transkript', baslik: 'Onaylı Transkript', aciklama: 'Geldiğiniz üniversiteden alınmış, ıslak imzalı veya e-imzalı transkript.', zorunlu: true },
  { anahtar: 'hedef_ders_icerikleri', baslik: 'KSÜ Hedef Ders Paketi', aciklama: 'KSÜ Bilgisayar Mühendisliği bölümünün ders paketini yükleyin.', zorunlu: true },
  { anahtar: 'ders_icerikleri', baslik: 'Kaynak Üniversite Ders Paketi (İsteğe Bağlı)', aciklama: 'İsteğe bağlı. Yüklerseniz ders içerikleri de karşılaştırılır.', zorunlu: false },
]

// ---------- Doğrulama kuralları ----------
// Her fonksiyon hata mesajı ya da (geçerliyse) null döndürür.
// \p{L}: Türkçe dahil tüm harfler (ç, ğ, ı, İ, ö, ş, ü ...)

// Ders kodu: boş olamaz, en az 2 karakter (biçim kontrolü yok; üniversiteler farklı biçimler kullanıyor)
const dersKoduHatasi = (deger, etiket = 'Ders kodu') => {
  const t = deger.trim()
  if (!t) return `${etiket} zorunludur.`
  if (t.length < 2) return `${etiket} en az 2 karakter olmalıdır.`
  return null
}

// Ders adı: en az 3 karakter; harf, boşluk, tire, parantez; rakam olabilir ama başta olamaz (ör. Fizik 2)
const dersAdiHatasi = (deger, etiket = 'Ders adı') => {
  const t = deger.trim()
  if (!t) return `${etiket} zorunludur.`
  if (/^[0-9]/.test(t)) return `${etiket} rakamla başlayamaz.`
  if (!/^[\p{L}0-9\s()-]+$/u.test(t)) return `${etiket} yalnızca harf, boşluk, tire ve parantez içerebilir.`
  if (t.length < 3) return `${etiket} en az 3 karakter olmalıdır.`
  return null
}

const notHatasi = (deger) => (deger ? null : 'Lütfen listeden bir not seçin.')

// Ders satırı alanları, ekrandaki sırayla (ilk hatalı alana kaydırmak için sıra önemli)
const dersAlanlari = [
  ['kaynak_ders_kodu', (v) => dersKoduHatasi(v)],
  ['kaynak_ders_adi', (v) => dersAdiHatasi(v)],
  ['kaynak_not', notHatasi],
  ['hedef_ders_kodu', (v) => dersKoduHatasi(v, 'KSÜ ders kodu')],
  ['hedef_ders_adi', (v) => dersAdiHatasi(v, 'KSÜ ders adı')],
]

// Üniversite adı: en az 5 karakter; harf, boşluk, tire
const universiteHatasi = (deger) => {
  const t = deger.trim()
  if (!t) return 'Üniversite adı zorunludur.'
  if (!/^[\p{L}\s-]+$/u.test(t)) return 'Üniversite adı yalnızca harf, boşluk ve tire içerebilir.'
  if (t.length < 5) return 'Üniversite adı en az 5 karakter olmalıdır.'
  return null
}

// Bölüm adı: en az 3 karakter; harf, boşluk, tire, parantez
const bolumHatasi = (deger) => {
  const t = deger.trim()
  if (!t) return 'Bölüm adı zorunludur.'
  if (!/^[\p{L}\s()-]+$/u.test(t)) return 'Bölüm adı yalnızca harf, boşluk, tire ve parantez içerebilir.'
  if (t.length < 3) return 'Bölüm adı en az 3 karakter olmalıdır.'
  return null
}

const adresHatasi = (deger) => {
  const t = deger.trim()
  if (!t) return 'Adres zorunludur.'
  if (t.length < 10) return 'Adres en az 10 karakter olmalıdır.'
  return null
}

const dersAlanId = (dersId, alan) => `ders-${dersId}-${alan}`

const dosyaBoyutu = (bayt) =>
  bayt < 1024 * 1024 ? `${(bayt / 1024).toFixed(0)} KB` : `${(bayt / (1024 * 1024)).toFixed(1)} MB`

// Yerel saate göre YYYY-MM-DD (toISOString UTC kullandığı için gece yarısı civarında bir gün kayabilir)
const bugununTarihi = () => {
  const t = new Date()
  const iki = (n) => String(n).padStart(2, '0')
  return `${t.getFullYear()}-${iki(t.getMonth() + 1)}-${iki(t.getDate())}`
}

// Tarih: geçerli bir tarih olmalı, bugün veya öncesi (YYYY-MM-DD metinleri sözlük sırasıyla karşılaştırılabilir)
const tarihHatasi = (deger) => {
  if (!deger) return 'Başvuru tarihi zorunludur.'
  if (!/^\d{4}-\d{2}-\d{2}$/.test(deger)) return 'Geçerli bir tarih seçin.'
  if (deger > bugununTarihi()) return 'Başvuru tarihi ileri bir tarih olamaz.'
  return null
}

// Telefon: rakam, boşluk ve tire; +90 veya 0 ile başlayabilir.
// +90 kısmı hariç 10 rakam (5321234567) ya da 0 ile başlayan 11 rakam (05321234567) olmalı.
const telefonHatasi = (deger) => {
  const t = deger.trim()
  if (!t) return 'Telefon numarası zorunludur.'
  if (!/^(\+90)?[0-9\s-]+$/.test(t)) {
    return t.includes('+')
      ? '+ yalnızca başta, +90 olarak kullanılabilir.'
      : 'Yalnızca rakam, boşluk ve tire kullanılabilir.'
  }

  const rakamlar = t.replace(/^\+90/, '').replace(/\D/g, '')
  const gecerli = rakamlar.length === 10 ? rakamlar[0] !== '0' : rakamlar.length === 11 && rakamlar[0] === '0'
  if (!gecerli) return 'Telefon numarası 10 rakam ya da 0 ile başlayan 11 rakam olmalıdır (ör. 0532 123 45 67).'
  return null
}

const inputClass = (hatali) =>
  `w-full border rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 ${
    hatali
      ? 'border-red-500 bg-red-50 focus:ring-red-300 focus:border-red-500'
      : 'border-gray-300 focus:ring-[#1a3a6b]/40 focus:border-[#1a3a6b]'
  }`

function HataMesaji({ id, mesaj }) {
  if (!mesaj) return null
  return (
    <p id={`${id}-hata`} className="text-xs text-red-600 mt-1" role="alert">
      {mesaj}
    </p>
  )
}

function Etiket({ htmlFor, children, zorunlu = true }) {
  return (
    <label htmlFor={htmlFor} className="block text-sm text-gray-600 mb-1">
      {children} {zorunlu && <span className="text-red-500">*</span>}
    </label>
  )
}

export default function DilekceForm() {
  // Ad soyad ve öğrenci no, girişte backend'den alınan oturum bilgisinden okunur.
  const kullanici = getMevcutKullanici()
  const navigate = useNavigate()

  // NOT: telefon, adres ve basvuru_tarihi backend şemasında (PetitionCreate) YOK.
  // Formda gösterilir ve doğrulanır ama API'ye gönderilmez.
  const [form, setForm] = useState({
    telefon: '',
    adres: '',
    basvuru_tarihi: bugununTarihi(),
    geldigi_universite: '',
    geldigi_bolum: '',
    gelis_turu: '',
    aciklama: '',
  })
  const [dersler, setDersler] = useState([bosDers()])
  const [belgeler, setBelgeler] = useState({ transkript: null, hedef_ders_icerikleri: null, ders_icerikleri: null })
  const [beyan, setBeyan] = useState(false)
  const [gonderimDenendi, setGonderimDenendi] = useState(false)
  // Kullanıcının yazdığı veya terk ettiği alanlar: { [alanId]: true }
  const [dokunulan, setDokunulan] = useState({})
  // Şu an yazılmakta olan alanlar: { [alanId]: true }. Bu alanların hatası alandan çıkılana kadar gizlenir.
  const [yaziliyor, setYaziliyor] = useState({})
  const [onayAcik, setOnayAcik] = useState(false)
  const [gonderiliyor, setGonderiliyor] = useState(false)
  const [sunucuHatasi, setSunucuHatasi] = useState('')
  const hayirButonu = useRef(null)

  // Tüm alanları kontrol eder. Anahtarlar ilgili alanın DOM id'sidir ve ekrandaki sırayla eklenir.
  const dogrula = () => {
    const h = {}

    // Ekran sırasıyla: telefon, tarih, adres, üniversite, bölüm, geliş türü
    const alanKurallari = [
      ['telefon', telefonHatasi],
      ['basvuru_tarihi', tarihHatasi],
      ['adres', adresHatasi],
      ['geldigi_universite', universiteHatasi],
      ['geldigi_bolum', bolumHatasi],
      ['gelis_turu', (v) => (v ? null : 'Lütfen geliş türünü seçin.')],
    ]
    alanKurallari.forEach(([alan, kural]) => {
      const mesaj = kural(form[alan])
      if (mesaj) h[alan] = mesaj
    })

    if (dersler.length === 0) h.dersler = 'En az bir ders eklemelisiniz.'
    dersler.forEach((d) => {
      dersAlanlari.forEach(([alan, kural]) => {
        const mesaj = kural(d[alan])
        if (mesaj) h[dersAlanId(d.id, alan)] = mesaj
      })
    })

    belgeTurleri.forEach(({ anahtar, baslik, zorunlu }) => {
      if (zorunlu && !belgeler[anahtar]) h[`belge-${anahtar}`] = `${baslik} yüklenmesi zorunludur.`
    })

    if (!beyan) h.beyan = 'Devam etmek için beyanı onaylamalısınız.'

    return h
  }

  // Hata gösterme kuralı:
  // - Yazı alanlarında yazarken hata gösterilmez; alandan çıkınca (onBlur) gösterilir.
  // - Seçim alanları (açılır liste, onay kutusu, belge) seçim yapılınca hemen kontrol edilir.
  // - Hiç dokunulmamış alanların hataları ancak Gönder'e basıldığında gösterilir.
  const tumHatalar = dogrula()
  const hatalar = Object.fromEntries(
    Object.entries(tumHatalar).filter(([id]) => (gonderimDenendi || dokunulan[id]) && !yaziliyor[id])
  )
  const hataSayisi = Object.keys(tumHatalar).length

  const dokun = (id) => setDokunulan((onceki) => (onceki[id] ? onceki : { ...onceki, [id]: true }))
  const yaziyor = (id) => setYaziliyor((onceki) => (onceki[id] ? onceki : { ...onceki, [id]: true }))

  useEffect(() => {
    if (!onayAcik) return
    hayirButonu.current?.focus()
    const tusDinle = (e) => e.key === 'Escape' && !gonderiliyor && setOnayAcik(false)
    window.addEventListener('keydown', tusDinle)
    return () => window.removeEventListener('keydown', tusDinle)
  }, [onayAcik, gonderiliyor])

  // Seçilen dosya burada tutulur; dilekçe oluşturulduktan sonra POST /petitions/{id}/documents ile yüklenir.
  const handleDosyaSec = (anahtar, e) => {
    const dosya = e.target.files?.[0]
    if (!dosya) return
    setBelgeler({ ...belgeler, [anahtar]: { ad: dosya.name, boyut: dosya.size, dosya } })
    dokun(`belge-${anahtar}`)
    e.target.value = ''
  }

  const dosyaKaldir = (anahtar) => {
    setBelgeler({ ...belgeler, [anahtar]: null })
    dokun(`belge-${anahtar}`)
  }

  const handleFormChange = (e) => {
    setForm({ ...form, [e.target.name]: e.target.value })
    if (e.target.tagName === 'SELECT') dokun(e.target.name)
    else yaziyor(e.target.name)
  }

  // İzin verilmeyen karakterler yazılırken engellenir.
  const handleTelefonChange = (e) => {
    setForm({ ...form, telefon: e.target.value.replace(/[^0-9+\s-]/g, '') })
    yaziyor('telefon')
  }

  const handleDersChange = (id, alan, deger) => {
    setDersler(dersler.map((d) => (d.id === id ? { ...d, [alan]: deger } : d)))
    const alanId = dersAlanId(id, alan)
    if (alan === 'kaynak_not') dokun(alanId) // açılır liste
    else yaziyor(alanId)
  }

  const handleBeyanChange = (e) => {
    setBeyan(e.target.checked)
    dokun('beyan')
  }

  const dersEkle = () => setDersler([...dersler, bosDers()])

  const dersSil = (id) => {
    if (dersler.length === 1) return
    setDersler(dersler.filter((d) => d.id !== id))
  }

  const handleSubmit = (e) => {
    e.preventDefault()
    setGonderimDenendi(true)
    setYaziliyor({}) // Enter ile gönderimde alandan çıkılmamış olabilir; tüm hatalar görünsün.

    const ilkHata = Object.keys(tumHatalar)[0]
    if (ilkHata) {
      const el = document.getElementById(ilkHata)
      el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
      el?.focus({ preventScroll: true })
      return
    }

    setSunucuHatasi('')
    setOnayAcik(true)
  }

  // 1) POST /petitions/ ile dilekçe oluşturulur (telefon, adres, basvuru_tarihi gönderilmez).
  // 2) Dönen id ile seçilen belgeler (iki zorunlu, varsa kaynak paket) POST /petitions/{id}/documents'a yüklenir (dilekçe "Beklemede" durumundadır).
  const dilekceyiGonder = async () => {
    if (gonderiliyor) return
    setGonderiliyor(true)
    setSunucuHatasi('')

    let yeni
    try {
      yeni = await createDilekce({
        geldigi_universite: form.geldigi_universite.trim(),
        geldigi_bolum: form.geldigi_bolum.trim(),
        gelis_turu: form.gelis_turu,
        aciklama: form.aciklama.trim(),
        dersler: dersler.map((d) => ({
          kaynak_ders_kodu: d.kaynak_ders_kodu.trim(),
          kaynak_ders_adi: d.kaynak_ders_adi.trim(),
          kaynak_not: d.kaynak_not,
          hedef_ders_kodu: d.hedef_ders_kodu.trim(),
          hedef_ders_adi: d.hedef_ders_adi.trim(),
        })),
      })
    } catch (error) {
      setSunucuHatasi(hataMesaji(error, 'Dilekçe gönderilemedi.'))
      setGonderiliyor(false)
      return
    }

    const yuklenemeyenler = []
    for (const { anahtar, baslik } of belgeTurleri) {
      if (!belgeler[anahtar]) continue // isteğe bağlı belge seçilmediyse yüklenmez
      try {
        await belgeyiYukle(yeni.id, anahtar, belgeler[anahtar].dosya)
      } catch (error) {
        yuklenemeyenler.push(`${baslik}: ${hataMesaji(error, 'yüklenemedi')}`)
      }
    }

    if (yuklenemeyenler.length > 0) {
      // Dilekçe oluştu ama bazı belgeler yüklenemedi: öğrenci detay sayfasından tekrar yükleyebilir.
      navigate(`/ogrenci/dilekce/${yeni.id}`, {
        state: { uyari: `Dilekçeniz oluşturuldu ancak bazı belgeler yüklenemedi. Lütfen aşağıdan tekrar yükleyin. (${yuklenemeyenler.join(' · ')})` },
      })
      return
    }

    navigate('/ogrenci')
  }

  // Bir alanın id, onBlur (alandan çıkınca doğrula) ve erişilebilirlik özniteliklerini üretir.
  const hataProps = (id) => ({
    id,
    onBlur: () => {
      dokun(id)
      setYaziliyor((onceki) => {
        if (!onceki[id]) return onceki
        const kalan = { ...onceki }
        delete kalan[id]
        return kalan
      })
    },
    'aria-invalid': hatalar[id] ? true : undefined,
    'aria-describedby': hatalar[id] ? `${id}-hata` : undefined,
  })

  return (
    <PanelLayout
      sayfaBasligi="Yeni İntibak Dilekçesi"
      aksiyon={
        <button
          onClick={() => navigate('/ogrenci')}
          className="text-sm bg-white/10 hover:bg-white/20 border border-white/30 px-3 py-1.5 rounded-lg font-medium transition">
          ← Panele Dön
        </button>
      }>

      <form onSubmit={handleSubmit} noValidate className="max-w-4xl mx-auto space-y-6">

        {/* Öğrenci Bilgileri */}
        <div className="bg-white rounded-xl p-4 border border-gray-200">
          <h2 className="font-semibold text-gray-700 mb-3">Öğrenci Bilgileri</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {[
              ['Ad Soyad', kullanici?.ad_soyad],
              ['Öğrenci Numarası', kullanici?.ogrenci_no],
            ].map(([etiket, deger]) => (
              <div key={etiket}>
                <label className="block text-sm text-gray-600 mb-1">{etiket}</label>
                <input value={deger ?? '—'} readOnly tabIndex={-1}
                  className="w-full border border-gray-200 bg-gray-50 rounded-lg px-3 py-2 text-sm text-gray-700 cursor-not-allowed" />
              </div>
            ))}
            <div>
              <Etiket htmlFor="telefon">Telefon Numarası</Etiket>
              <input {...hataProps('telefon')} name="telefon" type="tel" inputMode="tel"
                value={form.telefon} onChange={handleTelefonChange}
                placeholder="0532 123 45 67" className={inputClass(hatalar.telefon)} />
              <HataMesaji id="telefon" mesaj={hatalar.telefon} />
            </div>
            <div>
              <Etiket htmlFor="basvuru_tarihi">Başvuru Tarihi</Etiket>
              <input {...hataProps('basvuru_tarihi')} name="basvuru_tarihi" type="date" max={bugununTarihi()}
                value={form.basvuru_tarihi} onChange={handleFormChange}
                className={inputClass(hatalar.basvuru_tarihi)} />
              <HataMesaji id="basvuru_tarihi" mesaj={hatalar.basvuru_tarihi} />
            </div>
            <div className="sm:col-span-2">
              <Etiket htmlFor="adres">Adres</Etiket>
              <textarea {...hataProps('adres')} name="adres" rows={2}
                value={form.adres} onChange={handleFormChange}
                placeholder="Mahalle, cadde/sokak, bina no, daire no, ilçe / il"
                className={inputClass(hatalar.adres)} />
              <HataMesaji id="adres" mesaj={hatalar.adres} />
            </div>
          </div>
          <p className="text-xs text-gray-400 mt-3">
            Ad soyad ve öğrenci numarası sistemdeki kaydınızdan otomatik olarak alınmıştır.
          </p>
          <p className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2 mt-2">
            Not: Telefon, adres ve başvuru tarihi şu an sunucuya kaydedilmemektedir; yalnızca form üzerinde
            gösterilir. Başvuru tarihi olarak dilekçenin sisteme gönderildiği tarih esas alınır.
          </p>
        </div>

        {/* Geldiği Kurum */}
        <div className="bg-white rounded-xl p-4 border border-gray-200">
          <h2 className="font-semibold text-gray-700 mb-3">Geldiği Kurum</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <Etiket htmlFor="geldigi_universite">Üniversite</Etiket>
              <input {...hataProps('geldigi_universite')} name="geldigi_universite"
                value={form.geldigi_universite} onChange={handleFormChange}
                placeholder="ör. Fırat Üniversitesi" className={inputClass(hatalar.geldigi_universite)} />
              <HataMesaji id="geldigi_universite" mesaj={hatalar.geldigi_universite} />
            </div>
            <div>
              <Etiket htmlFor="geldigi_bolum">Bölüm</Etiket>
              <input {...hataProps('geldigi_bolum')} name="geldigi_bolum"
                value={form.geldigi_bolum} onChange={handleFormChange}
                placeholder="ör. Bilgisayar Mühendisliği" className={inputClass(hatalar.geldigi_bolum)} />
              <HataMesaji id="geldigi_bolum" mesaj={hatalar.geldigi_bolum} />
            </div>
            <div className="md:col-span-2">
              <Etiket htmlFor="gelis_turu">Geliş Türü</Etiket>
              <select {...hataProps('gelis_turu')} name="gelis_turu"
                value={form.gelis_turu} onChange={handleFormChange} className={inputClass(hatalar.gelis_turu)}>
                <option value="">Seçiniz</option>
                {gelisTurleri.map((t) => (
                  <option key={t.value} value={t.value}>{t.label}</option>
                ))}
              </select>
              <HataMesaji id="gelis_turu" mesaj={hatalar.gelis_turu} />
            </div>
          </div>
        </div>

        {/* Dersler */}
        <div id="dersler" tabIndex={-1} className="bg-white rounded-xl p-4 border border-gray-200 focus:outline-none">
          <div className="flex justify-between items-center mb-1">
            <h2 className="font-semibold text-gray-700">
              Muafiyet İstenen Dersler <span className="text-red-500">*</span>
            </h2>
            <button type="button" onClick={dersEkle}
              className="text-sm text-[#1a3a6b] font-medium hover:underline">
              + Ders Ekle
            </button>
          </div>
          <p className="text-xs text-gray-500 mb-3">En az bir ders eklemelisiniz. Tüm alanlar zorunludur.</p>
          <HataMesaji id="dersler" mesaj={hatalar.dersler} />

          <div className="space-y-4">
            {dersler.map((d, i) => {
              const alan = (ad) => {
                const id = dersAlanId(d.id, ad)
                return {
                  ...hataProps(id),
                  value: d[ad],
                  onChange: (e) => handleDersChange(d.id, ad, e.target.value),
                  className: inputClass(hatalar[id]),
                }
              }
              const mesaj = (ad) => {
                const id = dersAlanId(d.id, ad)
                return <HataMesaji id={id} mesaj={hatalar[id]} />
              }
              const satirHatali = dersAlanlari.some(([ad]) => hatalar[dersAlanId(d.id, ad)])

              return (
                <div key={d.id}
                  className={`border rounded-lg p-3 ${satirHatali ? 'border-red-300' : 'border-gray-200'}`}>
                  <div className="flex justify-between items-center mb-2">
                    <span className="text-sm font-medium text-gray-600">{i + 1}. Ders</span>
                    {dersler.length > 1 && (
                      <button type="button" onClick={() => dersSil(d.id)}
                        className="text-xs text-red-600 hover:underline">
                        Kaldır
                      </button>
                    )}
                  </div>

                  <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">Daha önce alınan ders</p>
                  <div className="grid grid-cols-2 md:grid-cols-12 gap-2 mb-3 items-start">
                    <div className="md:col-span-2">
                      <input {...alan('kaynak_ders_kodu')} placeholder="Kod" aria-label={`${i + 1}. ders kaynak ders kodu`} />
                      {mesaj('kaynak_ders_kodu')}
                    </div>
                    <div className="col-span-2 md:col-span-8">
                      <input {...alan('kaynak_ders_adi')} placeholder="Ders adı" aria-label={`${i + 1}. ders kaynak ders adı`} />
                      {mesaj('kaynak_ders_adi')}
                    </div>
                    <div className="md:col-span-2">
                      <select {...alan('kaynak_not')} aria-label={`${i + 1}. ders notu`}>
                        <option value="">Not</option>
                        {harfNotlari.map((n) => (
                          <option key={n} value={n}>{n}</option>
                        ))}
                      </select>
                      {mesaj('kaynak_not')}
                    </div>
                  </div>

                  <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">KSÜ'deki karşılığı</p>
                  <div className="grid grid-cols-2 md:grid-cols-12 gap-2 items-start">
                    <div className="md:col-span-2">
                      <input {...alan('hedef_ders_kodu')} placeholder="Kod" aria-label={`${i + 1}. ders KSÜ ders kodu`} />
                      {mesaj('hedef_ders_kodu')}
                    </div>
                    <div className="md:col-span-10">
                      <input {...alan('hedef_ders_adi')} placeholder="Ders adı" aria-label={`${i + 1}. ders KSÜ ders adı`} />
                      {mesaj('hedef_ders_adi')}
                    </div>
                  </div>
                </div>
              )
            })}
          </div>
        </div>

        {/* Açıklama */}
        <div className="bg-white rounded-xl p-4 border border-gray-200">
          <label htmlFor="aciklama" className="block font-semibold text-gray-700 mb-3">Açıklama</label>
          <textarea id="aciklama" name="aciklama" value={form.aciklama} onChange={handleFormChange} rows={3}
            placeholder="ör. Aşağıdaki derslerden muaf olmak istiyorum."
            className={inputClass(false)} />
        </div>

        {/* Belge Yükleme */}
        <div className="bg-white rounded-xl p-4 border border-gray-200">
          <h2 className="font-semibold text-gray-700 mb-1">Belgeler</h2>
          <p className="text-xs text-gray-500 mb-3">Yalnızca PDF yükleyiniz; her belge türünden tek dosya yüklenir. Birden fazla dersin içeriğini tek PDF'te birleştiriniz. Transkript ve KSÜ hedef ders paketi zorunludur; kaynak üniversite ders paketi isteğe bağlıdır.</p>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {belgeTurleri.map(({ anahtar, baslik, aciklama, zorunlu }) => {
              const dosya = belgeler[anahtar]
              const id = `belge-${anahtar}`
              const hata = hatalar[id]
              return (
                <div key={anahtar}>
                  <p className="text-sm font-medium text-gray-700">
                    {baslik} {zorunlu && <span className="text-red-500">*</span>}
                  </p>
                  <p className="text-xs text-gray-500 mb-2">{aciklama}</p>

                  {dosya ? (
                    <div className="flex items-center justify-between gap-3 border border-[#1a3a6b]/30 bg-[#1a3a6b]/5 rounded-lg px-3 py-3">
                      <div className="min-w-0">
                        <p className="text-sm font-medium text-[#1a3a6b] truncate">📄 {dosya.ad}</p>
                        <p className="text-xs text-gray-500">{dosyaBoyutu(dosya.boyut)} · Gönderimde yüklenecek</p>
                      </div>
                      <button type="button" onClick={() => dosyaKaldir(anahtar)}
                        className="text-xs text-red-600 hover:underline shrink-0">
                        Kaldır
                      </button>
                    </div>
                  ) : (
                    <label
                      className={`flex flex-col items-center justify-center border-2 border-dashed rounded-lg px-3 py-5 cursor-pointer transition focus-within:ring-2 focus-within:ring-[#1a3a6b]/40 ${
                        hata
                          ? 'border-red-400 bg-red-50 hover:bg-red-100'
                          : 'border-gray-300 hover:border-[#1a3a6b] hover:bg-[#1a3a6b]/5'
                      }`}>
                      <span className={`text-sm font-medium ${hata ? 'text-red-700' : 'text-[#1a3a6b]'}`}>
                        {hata ? '⚠ Belge yüklenmedi' : 'Dosya Seç'}
                      </span>
                      <span className="text-xs text-gray-400 mt-1">Dosya seçmek için tıklayın</span>
                      <input {...hataProps(id)} type="file" accept=".pdf,application/pdf" className="sr-only"
                        onChange={(e) => handleDosyaSec(anahtar, e)} />
                    </label>
                  )}
                  <HataMesaji id={id} mesaj={hata} />
                </div>
              )
            })}
          </div>
        </div>

        {/* Beyan */}
        <div className={`bg-white rounded-xl p-4 border ${hatalar.beyan ? 'border-red-300' : 'border-gray-200'}`}>
          <label htmlFor="beyan" className="flex items-start gap-3 cursor-pointer">
            <input {...hataProps('beyan')} type="checkbox" checked={beyan}
              onChange={handleBeyanChange}
              className="mt-0.5 h-4 w-4 accent-[#1a3a6b] cursor-pointer" />
            <span className="text-sm text-gray-700">
              Bilgilerimin doğru olduğunu beyan ederim. <span className="text-red-500">*</span>
            </span>
          </label>
          <HataMesaji id="beyan" mesaj={hatalar.beyan} />
        </div>

        {gonderimDenendi && hataSayisi > 0 && (
          <div className="bg-red-50 border border-red-200 text-red-700 text-sm rounded-lg px-4 py-3">
            Formda {hataSayisi} hata var. Lütfen kırmızı ile işaretlenen alanları düzeltin.
          </div>
        )}

        <div className="flex justify-end gap-3">
          <button type="button" onClick={() => navigate('/ogrenci')}
            className="px-4 py-2 rounded-lg text-sm font-medium text-gray-600 hover:bg-gray-200 transition">
            İptal
          </button>
          <button type="submit"
            className="bg-[#1a3a6b] text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-[#15306b] transition">
            Dilekçeyi Gönder
          </button>
        </div>

      </form>

      {/* Son Onay Modalı */}
      {onayAcik && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 px-4"
          onClick={() => !gonderiliyor && setOnayAcik(false)}>
          <div role="dialog" aria-modal="true" aria-labelledby="onay-baslik" aria-describedby="onay-aciklama"
            onClick={(e) => e.stopPropagation()}
            className="bg-white rounded-xl shadow-xl w-full max-w-md overflow-hidden">
            <div className="bg-[#1a3a6b] text-white px-5 py-3">
              <h3 id="onay-baslik" className="font-semibold">Dilekçe Gönderimi</h3>
            </div>
            <div className="p-5">
              <p id="onay-aciklama" className="text-gray-800 font-medium">
                Dilekçenizi göndermek istediğinize emin misiniz?
              </p>
              <p className="text-sm text-gray-500 mt-2">
                {dersler.length} ders için intibak talebi gönderilecek. Gönderdikten sonra dilekçe
                değerlendirmeye alınır.
              </p>
              {sunucuHatasi && (
                <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg px-3 py-2 mt-3">
                  {sunucuHatasi}
                </p>
              )}
            </div>
            <div className="flex justify-end gap-3 px-5 pb-5">
              <button ref={hayirButonu} type="button" onClick={() => setOnayAcik(false)} disabled={gonderiliyor}
                className="px-4 py-2 rounded-lg text-sm font-medium text-gray-700 border border-gray-300 hover:bg-gray-100 transition disabled:opacity-50">
                Hayır
              </button>
              <button type="button" onClick={dilekceyiGonder} disabled={gonderiliyor}
                className="bg-[#1a3a6b] text-white px-5 py-2 rounded-lg text-sm font-medium hover:bg-[#15306b] transition disabled:opacity-60 disabled:cursor-wait">
                {gonderiliyor ? 'Gönderiliyor…' : sunucuHatasi ? 'Tekrar Dene' : 'Evet, Gönder'}
              </button>
            </div>
          </div>
        </div>
      )}
    </PanelLayout>
  )
}
