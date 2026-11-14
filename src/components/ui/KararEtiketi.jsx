// Ders bazında komisyon kararı için renkli pill etiketi
// karar: 'uygun' | 'uygun_degil' | 'ek_belge' | null (Karar Bekliyor)
const KARAR_ETIKETLERI = {
  uygun: { etiket: 'Uygun', renk: 'bg-emerald-50 text-emerald-800 ring-emerald-300' },
  uygun_degil: { etiket: 'Uygun Değil', renk: 'bg-red-50 text-red-800 ring-red-300' },
  ek_belge: { etiket: 'Ek Belge İstendi', renk: 'bg-amber-50 text-amber-800 ring-amber-300' },
}

export default function KararEtiketi({ karar }) {
  const tanim = KARAR_ETIKETLERI[karar]
  return (
    <span className={`inline-flex items-center whitespace-nowrap text-xs font-semibold px-3 py-1 rounded-full ring-1 ring-inset ${
      tanim ? tanim.renk : 'bg-slate-100 text-slate-600 ring-slate-300'
    }`}>
      {tanim ? tanim.etiket : 'Karar Bekliyor'}
    </span>
  )
}
