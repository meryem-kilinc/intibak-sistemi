import { mockDilekçeler } from '../data/mockData'

// Backend hazır olana kadar dilekçeler localStorage'da tutulur.
// Böylece yeni sekmede açılan sayfalar (ör. PDF görünümü) yeni eklenen dilekçeleri de görebilir.
const ANAHTAR = 'dilekceler'

export const getDilekceler = () => {
  try {
    const veri = localStorage.getItem(ANAHTAR)
    if (!veri) return mockDilekçeler
    const kayitli = JSON.parse(veri)
    // - localStorage'daki eski mock kopyalarında sonradan eklenen alanlar (ör. telefon, belgeler)
    //   eksik olabilir; bunlar güncel mock verisiyle tamamlanır.
    // - mockData'ya sonradan eklenen dilekçeler de listeye katılır.
    const mocklar = mockDilekçeler.map((m) => {
      const k = kayitli.find((d) => d.id === m.id)
      return k ? { ...m, ...k } : m
    })
    const yeniler = kayitli.filter((d) => !mockDilekçeler.some((m) => m.id === d.id))
    return [...mocklar, ...yeniler]
  } catch {
    return mockDilekçeler
  }
}

export const getDilekce = (id) =>
  getDilekceler().find((d) => String(d.id) === String(id)) ?? null

export const dilekceEkle = (dilekce) => {
  localStorage.setItem(ANAHTAR, JSON.stringify([...getDilekceler(), dilekce]))
}

// Bir dilekçenin alanlarını günceller ve güncel halini döndürür.
export const dilekceGuncelle = (id, degisiklikler) => {
  const liste = getDilekceler().map((d) =>
    String(d.id) === String(id) ? { ...d, ...degisiklikler } : d
  )
  localStorage.setItem(ANAHTAR, JSON.stringify(liste))
  return liste.find((d) => String(d.id) === String(id)) ?? null
}
