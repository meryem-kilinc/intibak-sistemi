// Dilekçe durumu için renkli pill etiketi
const renkler = {
  'Beklemede': { kutu: 'bg-slate-100 text-slate-700 ring-slate-300', nokta: 'bg-slate-500' },
  'İnceleniyor': { kutu: 'bg-sky-50 text-sky-800 ring-sky-300', nokta: 'bg-sky-500' },
  'Ek Bilgi İstendi': { kutu: 'bg-amber-50 text-amber-800 ring-amber-300', nokta: 'bg-amber-500' },
  'Onaylandı': { kutu: 'bg-emerald-50 text-emerald-800 ring-emerald-300', nokta: 'bg-emerald-500' },
  'Kısmen Onaylandı': { kutu: 'bg-teal-50 text-teal-800 ring-teal-300', nokta: 'bg-teal-500' },
  'Reddedildi': { kutu: 'bg-red-50 text-red-800 ring-red-300', nokta: 'bg-red-500' },
  // Öğrenci İşleri görünümü
  'Komisyon Değerlendirmesi Tamamlandı': { kutu: 'bg-indigo-50 text-indigo-800 ring-indigo-300', nokta: 'bg-indigo-500' },
  'Arşivlendi': { kutu: 'bg-zinc-200 text-zinc-700 ring-zinc-400', nokta: 'bg-zinc-500' },
}

export default function DurumEtiketi({ durum }) {
  const renk = renkler[durum] ?? renkler['Beklemede']
  return (
    <span className={`inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1 rounded-full ring-1 ring-inset ${renk.kutu}`}>
      <span className={`w-1.5 h-1.5 rounded-full ${renk.nokta}`} aria-hidden="true" />
      {durum}
    </span>
  )
}
