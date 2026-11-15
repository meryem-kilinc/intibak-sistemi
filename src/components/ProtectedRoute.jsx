import { Navigate } from 'react-router-dom'
import { getMevcutKullanici, getToken } from '../services/auth'

// Oturum (kullanici + access_token) yoksa veya kullanıcının rolü bu sayfaya uygun değilse /giris'e yönlendirir.
// rol: tek bir rol ('ogrenci') ya da rol listesi (['hoca', 'ogrenci_isleri']).
export default function ProtectedRoute({ rol, children }) {
  const kullanici = getMevcutKullanici()
  const token = getToken()

  if (!kullanici || !token) return <Navigate to="/giris" replace />

  const izinliRoller = rol ? (Array.isArray(rol) ? rol : [rol]) : null
  if (izinliRoller && !izinliRoller.includes(kullanici.rol)) return <Navigate to="/giris" replace />

  return children
}
