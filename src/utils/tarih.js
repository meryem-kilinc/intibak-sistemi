// 'YYYY-MM-DD' veya ISO datetime ('YYYY-MM-DDTHH:MM:SS') → 'GG.AA.YYYY'
// Date nesnesine çevrilmez, saat dilimi kayması olmaz.
export const tarihFormatla = (deger) => {
  if (!deger) return ''
  const gun = String(deger).slice(0, 10)
  const [y, a, g] = gun.split('-')
  return g && a && y ? `${g}.${a}.${y}` : String(deger)
}

// Bugünün tarihi 'YYYY-MM-DD' biçiminde (yerel saate göre)
export const bugununTarihi = () => {
  const t = new Date()
  const iki = (n) => String(n).padStart(2, '0')
  return `${t.getFullYear()}-${iki(t.getMonth() + 1)}-${iki(t.getDate())}`
}
