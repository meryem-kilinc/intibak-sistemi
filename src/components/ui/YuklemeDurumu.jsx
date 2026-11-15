// API çağrıları sırasında gösterilen ortak "yükleniyor" ve "hata" kutuları.

export function Yukleniyor({ mesaj = 'Yükleniyor…' }) {
  return (
    <div role="status" aria-live="polite"
      className="bg-white rounded-2xl shadow-sm border border-slate-200 p-10 flex items-center justify-center gap-3 text-slate-500">
      <span className="w-5 h-5 rounded-full border-2 border-slate-300 border-t-[#1a3a6b] animate-spin" aria-hidden="true" />
      {mesaj}
    </div>
  )
}

export function HataKutusu({ mesaj, onTekrarDene }) {
  return (
    <div role="alert"
      className="bg-red-50 border border-red-200 text-red-800 rounded-2xl p-6 text-center">
      <p className="text-sm font-medium">{mesaj}</p>
      {onTekrarDene && (
        <button onClick={onTekrarDene}
          className="mt-3 text-sm font-semibold text-red-800 border border-red-300 bg-white px-4 py-1.5 rounded-lg hover:bg-red-100 transition">
          Tekrar Dene
        </button>
      )}
    </div>
  )
}
