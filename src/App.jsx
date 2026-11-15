import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import ProtectedRoute from './components/ProtectedRoute'
import Login from './pages/Login'
import OgrenciPanel from './pages/student/OgrenciPanel'
import HocaPanel from './pages/reviewer/HocaPanel'
import OgrenciIsleriPanel from './pages/admin/OgrenciIsleriPanel'
import DilekceForm from './pages/student/DilekceForm'
import DilekceDetay from './pages/reviewer/DilekceDetay'
import OgrenciDilekceDetay from './pages/student/DilekceDetay'
import IntibakBelgesiGoruntule from './pages/student/IntibakBelgesiGoruntule'
import DilekceDetayReadOnly from './pages/admin/DilekceDetayReadOnly'

const korumali = (rol, sayfa) => <ProtectedRoute rol={rol}>{sayfa}</ProtectedRoute>

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/giris" element={<Login />} />
        <Route path="/ogrenci" element={korumali('ogrenci', <OgrenciPanel />)} />
        <Route path="/ogrenci/yeni" element={korumali('ogrenci', <DilekceForm />)} />
        <Route path="/ogrenci/dilekce/:id" element={korumali('ogrenci', <OgrenciDilekceDetay />)} />
        <Route path="/ogrenci/intibak-belgesi/:id" element={korumali('ogrenci', <IntibakBelgesiGoruntule />)} />
        <Route path="/hoca" element={korumali('hoca', <HocaPanel />)} />
        <Route path="/hoca/dilekce/:id" element={korumali('hoca', <DilekceDetay />)} />
        <Route path="/ogrenci-isleri" element={korumali('ogrenci_isleri', <OgrenciIsleriPanel />)} />
        <Route path="/ogrenci-isleri/dilekce/:id" element={korumali('ogrenci_isleri', <DilekceDetayReadOnly />)} />
        <Route path="*" element={<Navigate to="/giris" />} />
      </Routes>
    </BrowserRouter>
  )
}

export default App
