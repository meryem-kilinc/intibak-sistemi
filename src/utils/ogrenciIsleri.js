// Öğrenci İşleri görünümündeki başvuru durumu.
//
// Arşivleme, başvurunun asıl `durum` alanını (Onaylandı / Kısmen Onaylandı / Reddedildi) DEĞİŞTİRMEZ;
// ayrı bir `arsiv` alanı ({ tarih, arsivleyen }) eklenir. Böylece öğrenci ve öğretim elemanı
// komisyon sonucunu görmeye devam eder, Öğrenci İşleri ise kaydı "Arşivlendi" olarak görür.
export const KOMISYON_TAMAMLANDI = 'Komisyon Değerlendirmesi Tamamlandı'
export const ARSIVLENDI = 'Arşivlendi'

export const komisyonTamamladi = (d) => d.degerlendirme?.durum === 'kesin'
export const arsivlendi = (d) => Boolean(d.arsiv?.tarih)

export const ogrenciIsleriDurumu = (d) => {
  if (arsivlendi(d)) return ARSIVLENDI
  if (komisyonTamamladi(d)) return KOMISYON_TAMAMLANDI
  return d.durum
}
