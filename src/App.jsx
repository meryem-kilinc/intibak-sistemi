import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import Login from './pages/Login'
import OgrenciPanel from './pages/student/OgrenciPanel'
import HocaPanel from './pages/reviewer/HocaPanel'
import OgrenciIsleriPanel from './pages/admin/OgrenciIsleriPanel'
import DilekceForm from './pages/student/DilekceForm'
import DilekceDetay from './pages/reviewer/DilekceDetay'
import OgrenciDilekceDetay from './pages/student/DilekceDetay'
import IntibakBelgesiGoruntule from './pages/student/IntibakBelgesiGoruntule'
import DilekceDetayReadOnly from './pages/admin/DilekceDetayReadOnly'

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/giris" element={<Login />} />
        <Route path="/ogrenci" element={<OgrenciPanel />} />
        <Route path="/ogrenci/yeni" element={<DilekceForm />} />
        <Route path="/ogrenci/dilekce/:id" element={<OgrenciDilekceDetay />} />
        <Route path="/ogrenci/intibak-belgesi/:id" element={<IntibakBelgesiGoruntule />} />
        <Route path="/hoca" element={<HocaPanel />} />
        <Route path="/hoca/dilekce/:id" element={<DilekceDetay />} />
        <Route path="/ogrenci-isleri" element={<OgrenciIsleriPanel />} />
        <Route path="/ogrenci-isleri/dilekce/:id" element={<DilekceDetayReadOnly />} />
        <Route path="*" element={<Navigate to="/giris" />} />
      </Routes>
    </BrowserRouter>
  )
}

export default App