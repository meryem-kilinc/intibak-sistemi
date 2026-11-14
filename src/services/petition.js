// import axios from 'axios'
import { getDilekce } from './dilekce'

// Backend hazır olunca uncomment et:
// export const getIntibakBelgesi = async (id) => {
//   const res = await axios.get(`/petitions/${id}/intibak-belgesi`)
//   return res.data
// }

// Şu an mock:
// mockDilekçeler yerine getDilekce kullanılıyor: öğretim elemanının yaptığı değerlendirmeler
// localStorage'da tutuluyor ve getDilekce bunları mock veriyle birleştirerek döndürüyor.
// Doğrudan mockDilekçeler okunursa sonradan kesinleştirilen değerlendirmeler görünmez.
export const getIntibakBelgesi = (id) => {
  return getDilekce(parseInt(id)) ?? undefined
}
