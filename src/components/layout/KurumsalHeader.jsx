// Tüm sayfalarda ortak kullanılan kurumsal header (lacivert → mavi gradient).
//
// varyant="giris": giriş sayfası için büyük başlık + açıklama; altına kart bindirilmesi için ekstra boşluk.
// varyant="panel": paneller için kompakt; sağ üstte kullanıcı bilgisi ve Çıkış, altında sayfa başlığı.

export function KsuIkon({ boyut = 'md' }) {
  const boyutlar = {
    md: 'w-12 h-12 text-base rounded-xl',
    lg: 'w-14 h-14 text-lg rounded-2xl',
  }
  return (
    <div
      aria-hidden="true"
      className={`${boyutlar[boyut]} shrink-0 bg-[#0f2547] ring-1 ring-white/20 shadow-lg flex items-center justify-center`}>
      <span className="text-white font-extrabold tracking-wider">KSÜ</span>
    </div>
  )
}

function KurumBilgisi({ boyut }) {
  return (
    <div className="flex items-center gap-3 min-w-0">
      <KsuIkon boyut={boyut} />
      <div className="min-w-0">
        <p className="font-bold leading-tight text-sm sm:text-base">Kahramanmaraş Sütçü İmam Üniversitesi</p>
        <p className="text-xs sm:text-sm text-white/75 leading-snug mt-0.5">
          Mühendislik ve Mimarlık Fakültesi • Bilgisayar Mühendisliği Bölümü
        </p>
      </div>
    </div>
  )
}

export default function KurumsalHeader({ varyant = 'panel', sayfaBasligi, kullanici, rolEtiketi, onCikis, aksiyon }) {
  if (varyant === 'giris') {
    return (
      <header className="bg-linear-to-br from-[#1a3a6b] via-[#1f4a87] to-[#2f6bc0] text-white px-4 sm:px-6 pt-6 pb-32">
        <div className="max-w-5xl mx-auto">
          <KurumBilgisi boyut="lg" />
          <div className="mt-12 sm:mt-16 text-center">
            <h1 className="text-4xl sm:text-5xl font-extrabold tracking-wide">İNTİBAK SİSTEMİ</h1>
            <p className="mt-3 text-white/80 text-base sm:text-lg">Muafiyet ve İntibak Başvuru Sistemi</p>
          </div>
        </div>
      </header>
    )
  }

  return (
    <header className="no-print bg-linear-to-r from-[#1a3a6b] via-[#1f4a87] to-[#2f6bc0] text-white px-4 sm:px-6 pt-4 pb-6 shadow-md">
      <div className="max-w-5xl mx-auto">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <KurumBilgisi boyut="md" />

          {kullanici && (
            <div className="flex items-center gap-3 ml-auto">
              <div className="text-right leading-tight hidden sm:block">
                <p className="text-sm font-semibold">{kullanici.ad_soyad}</p>
                {rolEtiketi && <p className="text-xs text-white/70">{rolEtiketi}</p>}
              </div>
              <button onClick={onCikis}
                className="text-sm bg-white/10 hover:bg-white/20 border border-white/30 px-3 py-1.5 rounded-lg font-medium transition">
                Çıkış
              </button>
            </div>
          )}
        </div>

        <div className="mt-6 flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-white/70">İntibak Sistemi</p>
            <h1 className="text-2xl sm:text-3xl font-extrabold mt-1">{sayfaBasligi}</h1>
          </div>
          {aksiyon}
        </div>
      </div>
    </header>
  )
}
