// 'YYYY-MM-DD' → 'GG.AA.YYYY' (Date nesnesine çevrilmez, saat dilimi kayması olmaz)
export const tarihFormatla = (deger) => {
  if (!deger) return ''
  const [y, a, g] = deger.split('-')
  return g && a && y ? `${g}.${a}.${y}` : deger
}

// Bugünün tarihi 'YYYY-MM-DD' biçiminde (yerel saate göre)
export const bugununTarihi = () => {
  const t = new Date()
  const iki = (n) => String(n).padStart(2, '0')
  return `${t.getFullYear()}-${iki(t.getMonth() + 1)}-${iki(t.getDate())}`
}
