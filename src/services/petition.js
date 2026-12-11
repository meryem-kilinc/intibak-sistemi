import api from './api'

// ---------- Sabitler ----------
// Backend GelisTuruEnum değerleri. Formda label gösterilir, API'ye value gönderilir.
export const GELIS_TURLERI = [
  { label: 'Yatay Geçiş', value: 'yatay_gecis' },
  { label: 'Dikey Geçiş', value: 'dikey_gecis' },
  { label: 'Erasmus', value: 'erasmus' },
  { label: 'Uluslararası', value: 'uluslararasi' },
]

export const gelisTuruEtiketi = (deger) =>
  GELIS_TURLERI.find((t) => t.value === deger)?.label ?? deger ?? ''

// Öğrencinin belge yükleyebildiği durumlar (backend: BELGE_YUKLENEBILIR_DURUMLAR)
export const BELGE_YUKLENEBILIR_DURUMLAR = ['Beklemede', 'Ek Bilgi İstendi']

export const belgeYuklenebilir = (d) =>
  Boolean(d) &&
  BELGE_YUKLENEBILIR_DURUMLAR.includes(d.durum) &&
  !d.arsivlendi &&
  d.degerlendirme_durumu !== 'kesin'

// ---------- Yanıt uyarlayıcı ----------
// API yanıtını (PetitionResponse) sayfaların ve PDF bileşenlerinin kullandığı biçime çevirir.
// Backend alanları olduğu gibi korunur; yalnızca türetilmiş alanlar eklenir:
//   ogrenci_ad / ogrenci_no / bolum   ← ogrenci nesnesi
//   gelis_turu (etiket)               ← gelis_turu_kodu (enum değeri)
//   degerlendirme { durum, sinif, tarih, dersler: { [ders_id]: { karar, gerekce } } }
//   belgeler { transkript, hedef_ders_icerikleri, ders_icerikleri } (dosya adları; GET /documents ile ayrıca çekilir)
//   transkript + hedef_ders_icerikleri zorunlu; ders_icerikleri isteğe bağlı (kaynak paket)
//
// NOT: telefon, adres ve basvuru_tarihi backend şemasında YOK. Formda gösterilir ama API'ye
// gönderilmez; bu yüzden API'den gelen dilekçelerde bu alanlar boştur.
export const uyarla = (p, belgeListesi = null) => {
  if (!p) return null
  const belgeAdi = (tur) => belgeListesi?.find((b) => b.tur === tur)?.dosya_adi ?? null
  // Zaten uyarlanmış bir nesne tekrar verilirse (ör. belge listesi eklemek için) kod korunur.
  const gelisTuruKodu = p.gelis_turu_kodu ?? p.gelis_turu
  return {
    ...p,
    gelis_turu_kodu: gelisTuruKodu,
    gelis_turu: gelisTuruEtiketi(gelisTuruKodu),
    ogrenci_ad: p.ogrenci?.ad_soyad ?? '',
    ogrenci_no: p.ogrenci?.ogrenci_no ?? '',
    bolum: p.ogrenci?.bolum ?? '',
    arsivlendi: p.arsivlendi === true,
    degerlendirme: {
      durum: p.degerlendirme_durumu ?? null,
      sinif: p.intibak_sinifi ?? null,
      tarih: p.degerlendirme_tarihi ?? null,
      dersler: Object.fromEntries(
        (p.dersler ?? []).map((d) => [d.id, { karar: d.karar ?? null, gerekce: d.gerekce ?? '' }])
      ),
    },
    belgeListesi: belgeListesi ?? [],
    belgeler: {
      transkript: belgeAdi('transkript'),
      hedef_ders_icerikleri: belgeAdi('hedef_ders_icerikleri'),
      ders_icerikleri: belgeAdi('ders_icerikleri'),
    },
  }
}

// ---------- Dilekçeler ----------

// Öğrenci: kendi dilekçeleri
export const getMineDilekceleri = async () => {
  const res = await api.get('/petitions/mine')
  return res.data.map((p) => uyarla(p))
}

// Hoca ve öğrenci işleri: tüm dilekçeler, isteğe bağlı durum filtresi
export const getTumDilekceleri = async (durum = null) => {
  const params = durum ? { durum } : {}
  const res = await api.get('/petitions/', { params })
  return res.data.map((p) => uyarla(p))
}

// Dilekçe detayı (belgeler ayrıca GET /petitions/{id}/documents ile çekilir)
export const getDilekce = async (id) => {
  const res = await api.get(`/petitions/${id}`)
  return uyarla(res.data)
}

// Dilekçe detayı + belge listesi
export const getDilekceVeBelgeler = async (id) => {
  const [dilekceRes, belgeler] = await Promise.all([api.get(`/petitions/${id}`), getBelgeler(id)])
  return uyarla(dilekceRes.data, belgeler)
}

// Yeni dilekçe oluştur (telefon, adres, basvuru_tarihi backend şemasında YOK, gönderilmez)
export const createDilekce = async ({ geldigi_universite, geldigi_bolum, gelis_turu, aciklama, dersler }) => {
  const res = await api.post('/petitions/', {
    geldigi_universite,
    geldigi_bolum,
    gelis_turu,
    aciklama: aciklama || null,
    dersler: dersler.map((d) => ({
      kaynak_ders_kodu: d.kaynak_ders_kodu,
      kaynak_ders_adi: d.kaynak_ders_adi,
      kaynak_akts: d.kaynak_akts ? Number(d.kaynak_akts) : null,
      kaynak_not: d.kaynak_not || null,
      hedef_ders_kodu: d.hedef_ders_kodu,
      hedef_ders_adi: d.hedef_ders_adi,
    })),
  })
  return uyarla(res.data)
}

// Hoca: incelemeye al (yalnızca İnceleniyor durumuna geçiş)
export const incelemeyeAl = async (id, hoca_notu = null) => {
  const res = await api.patch(`/petitions/${id}/status`, {
    durum: 'İnceleniyor',
    hoca_notu,
  })
  return uyarla(res.data)
}

// Hoca: değerlendirme (islem: 'taslak' | 'ek_bilgi' | 'kesinlestir')
// dersler: [{ ders_id, karar: 'uygun' | 'uygun_degil' | 'ek_belge' | null, gerekce }]
export const degerlendirme = async (id, { islem, intibak_sinifi, hoca_notu, dersler }) => {
  const res = await api.put(`/petitions/${id}/degerlendirme`, {
    islem,
    intibak_sinifi: intibak_sinifi ? Number(intibak_sinifi) : null,
    hoca_notu: hoca_notu || null,
    dersler: dersler || [],
  })
  return uyarla(res.data)
}

// Öğrenci işleri: arşivle
export const arsivle = async (id) => {
  const res = await api.post(`/petitions/${id}/arsiv`)
  return uyarla(res.data)
}

// ---------- Belgeler ----------

// Belge listesi: [{ id, petition_id, tur: 'transkript' | 'hedef_ders_icerikleri' | 'ders_icerikleri', dosya_adi, yuklenme_tarihi, indirme_url }]
export const getBelgeler = async (id) => {
  const res = await api.get(`/petitions/${id}/documents`)
  return res.data
}

// Belge yükle (multipart). tur: 'transkript' | 'hedef_ders_icerikleri' | 'ders_icerikleri'
export const belgeyiYukle = async (petitionId, tur, dosya) => {
  const formData = new FormData()
  formData.append('tur', tur)
  formData.append('dosya', dosya)
  const res = await api.post(`/petitions/${petitionId}/documents`, formData, {
    headers: { 'Content-Type': undefined }, // boundary'yi tarayıcı belirlesin
  })
  return res.data
}

// Belge indir (Blob döner)
export const belgeIndir = async (petitionId, documentId) => {
  const res = await api.get(`/petitions/${petitionId}/documents/${documentId}/download`, {
    responseType: 'blob',
  })
  return res.data
}

// Belgeyi indirip tarayıcıda kaydettirir
export const belgeyiKaydet = async (belge) => {
  const blob = await belgeIndir(belge.petition_id, belge.id)
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = belge.dosya_adi
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
