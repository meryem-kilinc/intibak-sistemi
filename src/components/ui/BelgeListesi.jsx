import { useState } from 'react'
import { belgeyiKaydet, belgeyiYukle } from '../../services/petition'
import { hataMesaji } from '../../utils/hata'
import { tarihFormatla } from '../../utils/tarih'

const BELGE_TURLERI = [
  { tur: 'transkript', baslik: 'Onaylı Transkript', zorunlu: true },
  { tur: 'hedef_ders_icerikleri', baslik: 'KSÜ Hedef Ders Paketi', zorunlu: true },
  { tur: 'ders_icerikleri', baslik: 'Kaynak Üniversite Ders Paketi (İsteğe Bağlı)', zorunlu: false },
]

// Dilekçenin belgelerini listeler, indirmeyi ve (yuklenebilir ise) yüklemeyi/değiştirmeyi sağlar.
// belgeler: GET /petitions/{id}/documents yanıtı
// yuklenebilir: yalnızca öğrenci ve dilekçe "Beklemede" / "Ek Bilgi İstendi" durumundaysa true
export default function BelgeListesi({ petitionId, belgeler, yuklenebilir = false, onYuklendi }) {
  const [islemde, setIslemde] = useState(null) // tur veya belge id
  const [hata, setHata] = useState('')

  const indir = async (belge) => {
    setHata('')
    setIslemde(belge.id)
    try {
      await belgeyiKaydet(belge)
    } catch (e) {
      setHata(hataMesaji(e, 'Belge indirilemedi.'))
    } finally {
      setIslemde(null)
    }
  }

  const yukle = async (tur, e) => {
    const dosya = e.target.files?.[0]
    e.target.value = ''
    if (!dosya) return
    setHata('')
    setIslemde(tur)
    try {
      await belgeyiYukle(petitionId, tur, dosya)
      await onYuklendi?.()
    } catch (err) {
      setHata(hataMesaji(err, 'Belge yüklenemedi.'))
    } finally {
      setIslemde(null)
    }
  }

  return (
    <div>
      <ul className="bg-white rounded-2xl shadow-sm border border-slate-200 divide-y divide-slate-100">
        {BELGE_TURLERI.map(({ tur, baslik, zorunlu }) => {
          const belge = belgeler?.find((b) => b.tur === tur)
          return (
            <li key={tur} className="flex flex-wrap items-center gap-x-3 gap-y-2 px-5 py-3 text-sm">
              <span aria-hidden="true">📄</span>
              <span className="font-semibold text-slate-700 w-48">{baslik}</span>
              <span className={`flex-1 min-w-0 ${belge ? 'text-slate-600 break-all' : zorunlu ? 'text-red-700' : 'text-slate-400'}`}>
                {belge ? (
                  <>
                    {belge.dosya_adi}
                    <span className="text-xs text-slate-400 ml-2">{tarihFormatla(belge.yuklenme_tarihi)}</span>
                  </>
                ) : zorunlu ? 'Yüklenmedi' : 'İsteğe bağlı — yüklenmedi'}
              </span>
              <span className="flex gap-2">
                {belge && (
                  <button type="button" onClick={() => indir(belge)} disabled={islemde !== null}
                    className="text-xs font-semibold text-[#1a3a6b] border border-[#1a3a6b] px-3 py-1 rounded-lg hover:bg-[#1a3a6b] hover:text-white transition disabled:opacity-50">
                    {islemde === belge.id ? 'İndiriliyor…' : 'İndir'}
                  </button>
                )}
                {yuklenebilir && (
                  <label className={`text-xs font-semibold px-3 py-1 rounded-lg border transition focus-within:ring-2 focus-within:ring-[#1a3a6b]/40 ${
                    islemde !== null
                      ? 'opacity-50 cursor-wait border-slate-300 text-slate-500'
                      : 'cursor-pointer border-slate-300 text-slate-700 hover:bg-slate-100'
                  }`}>
                    {islemde === tur ? 'Yükleniyor…' : belge ? 'Değiştir' : 'Yükle'}
                    <input type="file" accept=".pdf,application/pdf" className="sr-only"
                      disabled={islemde !== null} onChange={(e) => yukle(tur, e)}
                      aria-label={`${baslik} ${belge ? 'değiştir' : 'yükle'}`} />
                  </label>
                )}
              </span>
            </li>
          )
        })}
      </ul>
      {hata && (
        <p role="alert" className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg px-3 py-2 mt-3">
          {hata}
        </p>
      )}
    </div>
  )
}
