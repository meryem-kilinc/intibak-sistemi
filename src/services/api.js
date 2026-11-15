import axios from 'axios'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000',
  headers: { 'Content-Type': 'application/json' },
})

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

api.interceptors.response.use(
  (response) => response,
  (error) => {
    // Giriş isteğindeki 401 "e-posta/şifre hatalı" demektir; oturum düşürülüp sayfa yenilenirse
    // kullanıcı hata mesajını göremez. Bu yüzden yalnızca diğer isteklerde oturum kapatılır.
    const girisIstegi = error.config?.url?.includes('/auth/login')
    if (error.response?.status === 401 && !girisIstegi) {
      localStorage.removeItem('access_token')
      localStorage.removeItem('kullanici')
      if (window.location.pathname !== '/giris') {
        window.location.href = '/giris'
      }
    }
    return Promise.reject(error)
  }
)

export default api
