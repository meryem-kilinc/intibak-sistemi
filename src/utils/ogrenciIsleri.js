// Öğrenci İşleri görünümündeki başvuru durumu.
//
// Arşivleme, başvurunun asıl `durum` alanını (Onaylandı / Kısmen Onaylandı / Reddedildi) DEĞİŞTİRMEZ;
// backend ayrı bir `arsivlendi` boolean'ı tutar. Bu yüzden arşiv bilgisi her zaman `arsivlendi`
// alanından okunur, `durum` alanından çıkarılmaz.
export const KOMISYON_TAMAMLANDI = 'Komisyon Değerlendirmesi Tamamlandı'
export const ARSIVLENDI = 'Arşivlendi'

export const komisyonTamamladi = (d) => d.degerlendirme_durumu === 'kesin'
export const arsivlendi = (d) => d.arsivlendi === true

export const ogrenciIsleriDurumu = (d) => {
  if (arsivlendi(d)) return ARSIVLENDI
  if (komisyonTamamladi(d)) return KOMISYON_TAMAMLANDI
  return d.durum
}
