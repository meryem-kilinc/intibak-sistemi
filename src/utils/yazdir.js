// window.print() öncesi sekme başlığını değiştirir: "PDF olarak kaydet" seçildiğinde
// bu başlık dosya adı olarak önerilir. Yazdırma bitince eski başlık geri yüklenir.
export const basligiDegistirerekYazdir = (baslik) => {
  const eskiBaslik = document.title
  document.title = baslik
  window.addEventListener('afterprint', () => { document.title = eskiBaslik }, { once: true })
  window.print()
}
