// API hatasını kullanıcıya gösterilecek Türkçe mesaja çevirir.
//
// 401: interceptor oturumu kapatıp /giris'e yönlendirir (bkz. services/api.js).
// 403: yetki yok · 409: backend'in açıklaması · 422: alan hataları · 5xx: genel sunucu hatası.

// FastAPI 422 yanıtı: detail ya metindir ya da [{ loc: ['body', 'dersler', 0, 'kaynak_ders_kodu'], msg }] listesi
const alanHatalari = (detail) => {
  if (typeof detail === 'string') return detail
  if (!Array.isArray(detail)) return null
  return detail
    .map((h) => {
      const alan = (h.loc ?? []).filter((p) => p !== 'body').join(' › ')
      return alan ? `${alan}: ${h.msg}` : h.msg
    })
    .join(' · ')
}

export const hataMesaji = (error, varsayilan = 'Beklenmeyen bir hata oluştu.') => {
  if (!error?.response) {
    return 'Sunucuya ulaşılamadı. İnternet bağlantınızı ve sunucunun çalıştığını kontrol edin.'
  }
  const { status, data } = error.response
  const detail = data?.detail

  if (status === 401) return 'Oturumunuzun süresi doldu. Lütfen tekrar giriş yapın.'
  if (status === 403) return 'Bu işlem için yetkiniz yok.'
  if (status === 404) return (typeof detail === 'string' && detail) || 'Kayıt bulunamadı.'
  if (status === 409) return (typeof detail === 'string' && detail) || 'İşlem mevcut durumla çakışıyor.'
  if (status === 422) return alanHatalari(detail) || 'Gönderilen bilgiler geçersiz.'
  if (status >= 500) return 'Sunucu hatası, lütfen tekrar deneyin.'
  return (typeof detail === 'string' && detail) || varsayilan
}
