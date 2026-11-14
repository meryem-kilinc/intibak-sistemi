import { useNavigate } from 'react-router-dom'
import { getMevcutKullanici, logout } from '../../services/auth'
import KurumsalHeader from './KurumsalHeader'

const rolEtiketleri = {
  ogrenci: 'Öğrenci',
  hoca: 'Öğretim Elemanı',
  ogrenci_isleri: 'Öğrenci İşleri',
}

// Panellerin ortak iskeleti: gradient header + #f0f4f8 arka plan + ortalanmış içerik.
// className="no-print": yazdırma sırasında (ör. dilekçe PDF'i) panel gizlenir.
export default function PanelLayout({ sayfaBasligi, aksiyon, children }) {
  const kullanici = getMevcutKullanici()
  const navigate = useNavigate()

  const handleCikis = () => {
    logout()
    navigate('/giris')
  }

  return (
    <div className="no-print min-h-screen bg-[#f0f4f8]">
      <KurumsalHeader
        sayfaBasligi={sayfaBasligi}
        kullanici={kullanici}
        rolEtiketi={rolEtiketleri[kullanici?.rol]}
        onCikis={handleCikis}
        aksiyon={aksiyon}
      />
      <main className="max-w-5xl mx-auto px-4 sm:px-6 py-8">{children}</main>
    </div>
  )
}
