// Numaralı bölüm başlığı: ① Başvurularım
export default function BolumBasligi({ no, baslik, aciklama, aksiyon }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
      <div className="flex items-center gap-3">
        <span className="w-8 h-8 shrink-0 rounded-full bg-[#1a3a6b] text-white text-sm font-bold flex items-center justify-center shadow-sm">
          {no}
        </span>
        <div>
          <h2 className="text-lg font-bold text-[#1a3a6b] leading-tight">{baslik}</h2>
          {aciklama && <p className="text-sm text-slate-500">{aciklama}</p>}
        </div>
      </div>
      {aksiyon}
    </div>
  )
}
