import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { login } from '../services/auth'
import KurumsalHeader from '../components/layout/KurumsalHeader'

const rolSayfalari = {
  ogrenci: '/ogrenci',
  hoca: '/hoca',
  ogrenci_isleri: '/ogrenci-isleri',
}

const demoHesaplar = [
  { rol: 'ogrenci', etiket: 'Öğrenci', email: 'ogrenci@ksu.edu.tr', sifre: '123456' },
  { rol: 'hoca', etiket: 'Öğretim Elemanı', email: 'hoca@ksu.edu.tr', sifre: '123456' },
  { rol: 'ogrenci_isleri', etiket: 'Öğrenci İşleri', email: 'oidb@ksu.edu.tr', sifre: '123456' },
]

const inputClass =
  'w-full border border-gray-300 rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-[#1a3a6b]/40 focus:border-[#1a3a6b] transition'

export default function Login() {
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [sifre, setSifre] = useState('')
  const [hata, setHata] = useState('')
  const [yukleniyor, setYukleniyor] = useState(false)

  const girisYap = async (eposta, parola) => {
    setHata('')
    setYukleniyor(true)
    const sonuc = await login(eposta, parola)
    setYukleniyor(false)
    if (sonuc.basarili) {
      navigate(rolSayfalari[sonuc.kullanici.rol] ?? '/giris')
    } else {
      setHata(sonuc.hata)
    }
  }

  const handleGiris = (e) => {
    e.preventDefault()
    girisYap(email, sifre)
  }

  return (
    <div className="min-h-screen bg-[#f0f4f8] flex flex-col">

      <KurumsalHeader varyant="giris" />

      {/* Giriş Kartı (header'ın üzerine taşar) */}
      <main className="flex-1 px-4 -mt-20 pb-10">
        <div className="bg-white rounded-2xl shadow-xl border border-gray-200 w-full max-w-md mx-auto p-6 sm:p-8">

          <h2 className="text-lg font-bold text-gray-800">Giriş Yap</h2>
          <p className="text-sm text-gray-500 mt-1 mb-5">Sisteme erişmek için kurum bilgilerinizi girin.</p>

          {/* Yetkili giriş uyarı kutusu (bej) */}
          <div className="flex gap-3 bg-[#fbf6ea] border border-[#e8d9b5] text-[#6b5320] rounded-lg px-4 py-3 mb-6">
            <svg className="w-5 h-5 shrink-0 mt-0.5 text-[#b08a3e]" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
              <path fillRule="evenodd" d="M8.485 2.495c.673-1.167 2.357-1.167 3.03 0l6.28 10.875c.673 1.167-.17 2.625-1.516 2.625H3.72c-1.347 0-2.189-1.458-1.515-2.625L8.485 2.495zM10 5a.75.75 0 01.75.75v3.5a.75.75 0 01-1.5 0v-3.5A.75.75 0 0110 5zm0 9a1 1 0 100-2 1 1 0 000 2z" clipRule="evenodd" />
            </svg>
            <div>
              <p className="text-sm font-semibold">Yetkili giriş</p>
              <p className="text-xs leading-relaxed mt-0.5">
                Öğrenciler kendi başvurularını, öğretim elemanları atanmış dilekçeleri, öğrenci işleri
                tüm başvuruları görüntüleyebilir.
              </p>
            </div>
          </div>

          {/* Form */}
          <form onSubmit={handleGiris} className="space-y-4">
            <div>
              <label htmlFor="email" className="block text-sm font-medium text-gray-700 mb-1">
                E-posta / Öğrenci Numarası
              </label>
              <input
                id="email"
                type="text"
                autoComplete="username"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className={inputClass}
                placeholder="ornek@ksu.edu.tr"
                required
              />
            </div>

            <div>
              <label htmlFor="sifre" className="block text-sm font-medium text-gray-700 mb-1">
                Şifre
              </label>
              <input
                id="sifre"
                type="password"
                autoComplete="current-password"
                value={sifre}
                onChange={(e) => setSifre(e.target.value)}
                className={inputClass}
                placeholder="••••••"
                required
              />
            </div>

            {hata && (
              <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg px-3 py-2" role="alert">
                {hata}
              </p>
            )}

            <button
              type="submit" disabled={yukleniyor}
              className="w-full bg-[#1a3a6b] text-white py-2.5 rounded-lg font-semibold hover:bg-[#15306b] focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-[#1a3a6b] transition disabled:opacity-60 disabled:cursor-wait">
              {yukleniyor ? 'Giriş yapılıyor…' : 'Giriş Yap'}
            </button>
          </form>

          {/* Demo Girişler */}
          <div className="mt-6 pt-5 border-t border-gray-200">
            <p className="text-xs text-gray-400 text-center mb-3 uppercase tracking-wider">Demo Girişi</p>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              {demoHesaplar.map(({ rol, etiket, email: e, sifre: s }) => (
                <button key={rol} type="button" disabled={yukleniyor} onClick={() => girisYap(e, s)}
                  className="text-xs font-medium border border-gray-300 text-gray-700 py-2 rounded-lg hover:border-[#1a3a6b] hover:text-[#1a3a6b] hover:bg-[#1a3a6b]/5 transition">
                  {etiket}
                </button>
              ))}
            </div>
          </div>
        </div>

        <p className="text-center text-xs text-gray-400 mt-6">
          © {new Date().getFullYear()} KSÜ Bilgisayar Mühendisliği Bölümü
        </p>
      </main>
    </div>
  )
}
