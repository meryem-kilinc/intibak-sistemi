import { Link, useNavigate, useParams } from 'react-router-dom'
import PanelLayout from '../../components/layout/PanelLayout'
import BolumBasligi from '../../components/ui/BolumBasligi'
import DurumEtiketi from '../../components/ui/DurumEtiketi'
import KararEtiketi from '../../components/ui/KararEtiketi'
import { getMevcutKullanici } from '../../services/auth'
import { getDilekce } from '../../services/dilekce'
import { tarihFormatla } from '../../utils/tarih'

// Öğrencinin kendi başvurusunu salt okunur görüntülediği sayfa.
//
// Hangi kararlar öğrenciye gösterilir?
// - Değerlendirme kesinleştiyse: tüm ders kararları, gerekçeler ve intibak sınıfı.
// - Öğretim elemanı ek bilgi istediyse: yalnızca "Ek Belge" istenen dersler ve gerekçeleri
//   (öğrencinin ne göndermesi gerektiğini bilmesi için).
// - Diğer durumlarda öğretim elemanının taslak kararları gösterilmez; tüm dersler "Karar Bekliyor".

function Bilgi({ etiket, children }) {
  return (
    <div className="min-w-0">
      <dt className="text-[11px] font-medium uppercase tracking-wide text-slate-500">{etiket}</dt>
      <dd className="text-sm font-semibold text-slate-800 mt-0.5">{children || '—'}</dd>
    </div>
  )
}

function GeriButonu() {
  const navigate = useNavigate()
  return (
    <button onClick={() => navigate('/ogrenci')}
      className="text-sm bg-white/10 hover:bg-white/20 border border-white/30 px-3 py-1.5 rounded-lg font-medium transition">
      ← Panele Dön
    </button>
  )
}

export default function DilekceDetay() {
  const { id } = useParams()
  const kullanici = getMevcutKullanici()
  const dilekce = getDilekce(id)

  if (!dilekce || !kullanici || dilekce.ogrenci_id !== kullanici.id) {
    return (
      <PanelLayout sayfaBasligi="Başvuru Detayı" aksiyon={<GeriButonu />}>
        <div className="bg-white rounded-2xl shadow-sm border border-slate-200 p-10 text-center text-slate-600">
          Başvuru bulunamadı.
        </div>
      </PanelLayout>
    )
  }

  const degerlendirme = dilekce.degerlendirme
  const kesin = degerlendirme?.durum === 'kesin'
  const ekBilgiIstendi = dilekce.durum === 'Ek Bilgi İstendi'

  const gorunurKarar = (dersId) => {
    const k = degerlendirme?.dersler?.[dersId]
    if (!k?.karar) return null
    if (kesin) return k
    if (ekBilgiIstendi && k.karar === 'ek_belge') return k
    return null
  }

  const dersler = dilekce.dersler ?? []
  const uygunSayisi = dersler.filter((d) => gorunurKarar(d.id)?.karar === 'uygun').length
  const sinif = kesin ? degerlendirme?.sinif : null

  return (
    <PanelLayout sayfaBasligi="Başvuru Detayı" aksiyon={<GeriButonu />}>

      {kesin && (
        <div role="status"
          className="flex flex-wrap items-center gap-3 bg-emerald-50 border border-emerald-200 text-emerald-900 rounded-xl px-4 py-3 mb-6">
          <span className="text-lg leading-none" aria-hidden="true">✓</span>
          <p className="text-sm font-semibold flex-1 min-w-[16rem]">
            Komisyon değerlendirmesi tamamlanmıştır. Detayları aşağıda inceleyebilirsiniz.
          </p>
          <Link to={`/ogrenci/intibak-belgesi/${dilekce.id}`}
            className="text-sm font-semibold bg-emerald-600 text-white px-4 py-1.5 rounded-lg hover:bg-emerald-700 transition">
            📄 İntibak Belgesini Görüntüle
          </Link>
        </div>
      )}

      {/* Başvuru bilgileri */}
      <section className="bg-white rounded-2xl shadow-sm border border-slate-200 p-5 mb-8">
        <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
          <div>
            <h2 className="text-lg font-bold text-slate-800">İntibak Başvurusu</h2>
            <p className="text-sm text-slate-500">{dilekce.ogrenci_ad} · {dilekce.ogrenci_no}</p>
          </div>
          <DurumEtiketi durum={dilekce.durum} />
        </div>
        <dl className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <Bilgi etiket="Geldiği Üniversite">{dilekce.geldigi_universite}</Bilgi>
          <Bilgi etiket="Geldiği Bölüm">{dilekce.geldigi_bolum}</Bilgi>
          <Bilgi etiket="Geliş Türü">{dilekce.gelis_turu}</Bilgi>
          <Bilgi etiket="Başvuru Tarihi">
            {tarihFormatla(dilekce.basvuru_tarihi || dilekce.olusturma_tarihi)}
          </Bilgi>
        </dl>

        {/* İntibak sınıfı: yalnızca değerlendirme kesinleşince */}
        {sinif && (
          <div className="mt-4 pt-4 border-t border-slate-100 flex flex-wrap items-center gap-3">
            <span className="text-sm text-slate-600">İntibak edilecek sınıf:</span>
            <span className="text-sm font-bold text-white bg-[#1a3a6b] px-3 py-1 rounded-lg">{sinif}. Sınıf</span>
          </div>
        )}
      </section>

      {/* Öğrenciden ek bilgi istendiyse dikkat çeken kutu */}
      {ekBilgiIstendi && (
        <div className="flex items-start gap-3 bg-amber-50 border border-amber-200 text-amber-900 rounded-xl px-4 py-3 mb-8">
          <span className="text-lg leading-none" aria-hidden="true">📎</span>
          <div className="text-sm">
            <p className="font-semibold">Öğretim elemanı sizden ek belge/bilgi istedi</p>
            <p className="text-amber-800 mt-0.5">
              Aşağıda "Ek Belge İstendi" olarak işaretlenen derslerin açıklamalarını inceleyin ve istenen
              belgeleri bölüm sekreterliğine iletin.
            </p>
          </div>
        </div>
      )}

      {/* Ders tablosu */}
      <BolumBasligi no={1} baslik="Dersler ve Komisyon Kararları" aciklama={`${dersler.length} ders için intibak talebi`} />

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
                // Her ders kendi <tbody>'sinde: gerekçe satırı dersin altında kalır, satır çizgisi gruplar arasında olur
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
                    <td className="px-4 py-3">
                      <KararEtiketi karar={k?.karar ?? null} />
                    </td>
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

      {/* Alt durum kutusu */}
      {kesin ? (
        <div className="flex items-start gap-3 bg-emerald-50 border border-emerald-200 text-emerald-900 rounded-xl px-4 py-3">
          <span className="text-lg leading-none" aria-hidden="true">✓</span>
          <div className="text-sm">
            <p className="font-semibold">Değerlendirme tamamlandı</p>
            <p className="text-emerald-800 mt-0.5">
              {tarihFormatla(degerlendirme.tarih)} tarihinde kesinleşen değerlendirmeye göre {dersler.length} dersten{' '}
              {uygunSayisi} tanesi uygun bulunmuştur.
            </p>
          </div>
        </div>
      ) : (
        <div className="flex items-start gap-3 bg-[#fbf6ea] border border-[#e8d9b5] text-[#6b5320] rounded-xl px-4 py-3">
          <span className="text-lg leading-none" aria-hidden="true">⏳</span>
          <div className="text-sm">
            <p className="font-semibold">Değerlendirme henüz tamamlanmadı</p>
            <p className="mt-0.5">
              Tüm komisyon kararları ve intibak edilecek sınıf, değerlendirme kesinleştiğinde bu sayfada
              görüntülenecektir.
            </p>
          </div>
        </div>
      )}
    </PanelLayout>
  )
}
