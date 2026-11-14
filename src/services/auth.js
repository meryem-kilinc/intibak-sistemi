import { mockUsers } from '../data/mockData'

export const login = (email, sifre) => {
  const kullanici = Object.values(mockUsers).find(
    (u) => u.email === email && u.sifre === sifre
  )

  if (kullanici) {
    localStorage.setItem('kullanici', JSON.stringify(kullanici))
    return { basarili: true, kullanici }
  }

  return { basarili: false, hata: 'E-posta veya şifre hatalı.' }
}

export const logout = () => {
  localStorage.removeItem('kullanici')
}

export const getMevcutKullanici = () => {
  const veri = localStorage.getItem('kullanici')
  return veri ? JSON.parse(veri) : null
}