import { useNavigate, useParams } from 'react-router-dom'
import PanelLayout from '../../components/layout/PanelLayout'
import BolumBasligi from '../../components/ui/BolumBasligi'
import DurumEtiketi from '../../components/ui/DurumEtiketi'
import KararEtiketi from '../../components/ui/KararEtiketi'
import { mockUsers } from '../../data/mockData'
import { getMevcutKullanici } from '../../services/auth'
import { getDilekce } from '../../services/dilekce'
import { tarihFormatla } from '../../utils/tarih'
import { komisyonTamamladi, ogrenciIsleriDurumu } from '../../utils/ogrenciIsleri'

// Öğrenci İşleri için başvurunun tamamen salt okunur görünümü (karar butonu, form alanı yok).
//
// Ders kararları yalnızca değerlendirme kesinleştiyse gösterilir; öğretim elemanının taslak kararları
// resmi değildir. Öğrenciden ek bilgi istendiyse yalnızca "Ek Belge" istenen dersler görünür.

function Bilgi({ etiket, children, className = '' }) {
  return (
    <div className={`min-w-0 ${className}`}>
      <dt className="text-[11px] font-medium uppercase tracking-wide text-slate-500">{etiket}</dt>
      <dd className="text-sm font-semibold text-slate-800 mt-0.5 break-words">{children || '—'}</dd>
    </div>
  )
}

function GeriButonu() {
  const navigate = useNavigate()
  return (
    <button onClick={() => navigate('/ogrenci-isleri')}
      className="text-sm bg-white/10 hover:bg-white/20 border border-white/30 px-3 py-1.5 rounded-lg font-medium transition">
      ← Panele Dön
    </button>
  )
}

const kisiAdi = (id) => Object.values(mockUsers).find((u) => u.id === id)?.ad_soyad

export default function DilekceDetayReadOnly() {
  const { id } = useParams()
  const kullanici = getMevcutKullanici()
  const dilekce = getDilekce(id)

  const uyari = (
    <div role="note"
      className="flex items-center gap-3 bg-slate-100 border border-slate-300 text-slate-700 rounded-xl px-4 py-3 mb-6">
      <span className="text-lg leading-none" aria-hidden="true">🔒</span>
      <p className="text-sm font-semibold">Bu sayfa salt okunurdur. Akademik değerlendirme yetkisi bulunmamaktadır.</p>
    </div>
  )

  if (kullanici?.rol !== 'ogrenci_isleri' || !dilekce) {
    return (
      <PanelLayout sayfaBasligi="Başvuru Detayı" aksiyon={<GeriButonu />}>
        <div className="bg-white rounded-2xl shadow-sm border border-slate-200 p-10 text-center text-slate-600">
          {kullanici?.rol !== 'ogrenci_isleri'
            ? 'Bu sayfayı görüntüleme yetkiniz bulunmamaktadır.'
            : 'Başvuru bulunamadı.'}
        </div>
      </PanelLayout>
    )
  }

  const degerlendirme = dilekce.degerlendirme
  const kesin = komisyonTamamladi(dilekce)
  const ekBilgiIstendi = !kesin && dilekce.durum === 'Ek Bilgi İstendi'
  const dersler = dilekce.dersler ?? []

  const gorunurKarar = (dersId) => {
    const k = degerlendirme?.dersler?.[dersId]
    if (!k?.karar) return null
    if (kesin) return k
    if (ekBilgiIstendi && k.karar === 'ek_belge') return k
    return null
  }

  const uygunSayisi = dersler.filter((d) => gorunurKarar(d.id)?.karar === 'uygun').length
  const belgeler = [
    ['Onaylı Transkript', dilekce.belgeler?.transkript],
    ['Onaylı Ders İçerikleri', dilekce.belgeler?.ders_icerikleri],
  ]

  return (
    <PanelLayout sayfaBasligi="Başvuru Detayı" aksiyon={<GeriButonu />}>
      {uyari}

      {/* Öğrenci ve başvuru bilgileri */}
      <section className="bg-white rounded-2xl shadow-sm border border-slate-200 p-5 mb-8">
        <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
          <div>
            <h2 className="text-xl font-bold text-slate-800">{dilekce.ogrenci_ad}</h2>
            <p className="text-sm text-slate-500">{dilekce.ogrenci_no}</p>
          </div>
          <DurumEtiketi durum={ogrenciIsleriDurumu(dilekce)} />
        </div>
        <dl className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <Bilgi etiket="Geldiği Üniversite">{dilekce.geldigi_universite}</Bilgi>
          <Bilgi etiket="Geldiği Bölüm">{dilekce.geldigi_bolum}</Bilgi>
          <Bilgi etiket="Geliş Türü">{dilekce.gelis_turu}</Bilgi>
          <Bilgi etiket="Önceki Kayıt Yılı">{dilekce.onceki_kayit_yili}</Bilgi>
          <Bilgi etiket="Telefon">{dilekce.telefon}</Bilgi>
          <Bilgi etiket="Adres" className="sm:col-span-2 lg:col-span-3">{dilekce.adres}</Bilgi>
          <Bilgi etiket="Gönderim Tarihi">
            {tarihFormatla(dilekce.basvuru_tarihi || dilekce.olusturma_tarihi)}
          </Bilgi>
          <Bilgi etiket="Son Güncelleme">{tarihFormatla(dilekce.guncelleme_tarihi)}</Bilgi>
          <Bilgi etiket="Atanan Öğretim Elemanı">
            {kisiAdi(dilekce.atanan_hoca_id) ?? 'Henüz atanmadı'}
          </Bilgi>
          {kesin && <Bilgi etiket="Komisyon Sonucu">{dilekce.durum}</Bilgi>}
        </dl>
        {dilekce.aciklama && (
          <p className="text-sm text-slate-600 mt-4 pt-4 border-t border-slate-100">
            <span className="font-semibold text-slate-700">Öğrenci açıklaması:</span> {dilekce.aciklama}
          </p>
        )}
        {kesin && degerlendirme?.sinif && (
          <div className="mt-4 pt-4 border-t border-slate-100 flex flex-wrap items-center gap-3">
            <span className="text-sm text-slate-600">İntibak edilecek sınıf:</span>
            <span className="text-sm font-bold text-white bg-[#1a3a6b] px-3 py-1 rounded-lg">
              {degerlendirme.sinif}. Sınıf
            </span>
          </div>
        )}
        {dilekce.arsiv?.tarih && (
          <p className="text-sm text-zinc-700 bg-zinc-100 border border-zinc-200 rounded-lg px-3 py-2 mt-4">
            🗄️ {tarihFormatla(dilekce.arsiv.tarih)} tarihinde
            {dilekce.arsiv.arsivleyen ? ` ${dilekce.arsiv.arsivleyen} tarafından` : ''} arşivlendi.
          </p>
        )}
      </section>

      {/* Belgeler */}
      <BolumBasligi no={1} baslik="Belgeler" aciklama="Öğrencinin başvuruya eklediği belgeler" />
      <ul className="bg-white rounded-2xl shadow-sm border border-slate-200 divide-y divide-slate-100 mb-8">
        {belgeler.map(([etiket, dosya]) => (
          <li key={etiket} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-5 py-3 text-sm">
            <span aria-hidden="true">📄</span>
            <span className="font-semibold text-slate-700 w-48">{etiket}</span>
            <span className={dosya ? 'text-slate-600 break-all' : 'text-red-700'}>{dosya || 'Yüklenmedi'}</span>
          </li>
        ))}
      </ul>

      {/* Ders kararları */}
      <BolumBasligi no={2} baslik="Dersler ve Komisyon Kararları"
        aciklama={`${dersler.length} ders için intibak talebi`} />
      <div className="bg-white rounded-2xl shadow-sm border border-slate-200 overflow-hidden mb-8">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-sm">
            <thead className="bg-[#1a3a6b]/5 text-[#1a3a6b] text-xs uppercase tracking-wide">
              <tr>
                <th className="text-left px-4 py-3 w-8">#</th>
                <th className="text-left px-4 py-3">Önceki Üniversite</th>
                <th className="text-center px-4 py-3 w-16">Not</th>
                <th className="text-left px-4 py-3">KSÜ Karşılığı</th>
                <th className="text-left px-4 py-3 w-40">Komisyon Kararı</th>
              </tr>
            </thead>
            {dersler.map((d, i) => {
              const k = gorunurKarar(d.id)
              const gerekceVar = (k?.karar === 'uygun_degil' || k?.karar === 'ek_belge') && k.gerekce
              return (
                <tbody key={d.id} className="border-t border-slate-100">
                  <tr className="align-top">
                    <td className="px-4 py-3 text-slate-400 font-semibold">{i + 1}</td>
                    <td className="px-4 py-3">
                      <p className="font-semibold text-slate-800">{d.kaynak_ders_kodu}</p>
                      <p className="text-slate-600">{d.kaynak_ders_adi}</p>
                    </td>
                    <td className="px-4 py-3 text-center font-bold text-slate-800">{d.kaynak_not}</td>
                    <td className="px-4 py-3">
                      <p className="font-semibold text-[#1a3a6b]">{d.hedef_ders_kodu}</p>
                      <p className="text-slate-600">{d.hedef_ders_adi}</p>
                    </td>
                    <td className="px-4 py-3"><KararEtiketi karar={k?.karar ?? null} /></td>
                  </tr>
                  {gerekceVar && (
                    <tr>
                      <td></td>
                      <td colSpan={4} className="px-4 pb-3">
                        <p className={`text-sm rounded-lg px-3 py-2 border ${
                          k.karar === 'ek_belge'
                            ? 'bg-amber-50 border-amber-200 text-amber-900'
                            : 'bg-red-50 border-red-200 text-red-900'
                        }`}>
                          <span className="font-semibold">
                            {k.karar === 'ek_belge' ? 'İstenen belge / bilgi: ' : 'Gerekçe: '}
                          </span>
                          {k.gerekce}
                        </p>
                      </td>
                    </tr>
                  )}
                </tbody>
              )
            })}
          </table>
        </div>
      </div>

      {/* Özet */}
      {kesin ? (
        <div className="bg-emerald-50 border border-emerald-200 text-emerald-900 rounded-xl px-4 py-3 text-sm">
          <p className="font-semibold">Komisyon değerlendirmesi tamamlandı</p>
          <p className="text-emerald-800 mt-0.5">
            {tarihFormatla(degerlendirme.tarih)} tarihinde kesinleşen değerlendirmeye göre {dersler.length} dersten{' '}
            {uygunSayisi} tanesi uygun bulunmuştur.
          </p>
        </div>
      ) : (
        <div className="bg-[#fbf6ea] border border-[#e8d9b5] text-[#6b5320] rounded-xl px-4 py-3 text-sm">
          <p className="font-semibold">Komisyon değerlendirmesi henüz tamamlanmadı</p>
          <p className="mt-0.5">Ders kararları, değerlendirme kesinleştiğinde bu sayfada görüntülenecektir.</p>
        </div>
      )}
    </PanelLayout>
  )
}
