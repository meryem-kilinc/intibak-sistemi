import api from './api'
import { hataMesaji } from '../utils/hata'

export const login = async (email, sifre) => {
  try {
    const res = await api.post('/auth/login', { email, sifre })
    const data = res.data
    const kullanici = {
      id: data.id,
      ad_soyad: data.ad_soyad,
      email: data.email,
      rol: data.rol,
      ogrenci_no: data.ogrenci_no,
      bolum: data.bolum,
      donem: data.donem,
    }
    localStorage.setItem('access_token', data.access_token)
    localStorage.setItem('kullanici', JSON.stringify(kullanici))
    return { basarili: true, kullanici }
  } catch (error) {
    const mesaj = error.response?.status === 401
      ? error.response?.data?.detail || 'E-posta veya şifre hatalı.'
      : hataMesaji(error, 'Giriş başarısız.')
    return { basarili: false, hata: mesaj }
  }
}

export const logout = () => {
  localStorage.removeItem('access_token')
  localStorage.removeItem('kullanici')
}

export const getMevcutKullanici = () => {
  try {
    const veri = localStorage.getItem('kullanici')
    return veri ? JSON.parse(veri) : null
  } catch {
    return null
  }
}

export const getToken = () => localStorage.getItem('access_token')

export const getMe = async () => {
  try {
    const res = await api.get('/auth/me')
    return res.data
  } catch {
    return null
  }
}
