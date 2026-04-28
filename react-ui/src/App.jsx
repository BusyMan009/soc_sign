import { BrowserRouter, Routes, Route } from 'react-router-dom';
import Navbar   from './components/Navbar';
import Landing  from './pages/Landing';
import Translator from './pages/Translator';
import Learning from './pages/Learning';
import Streaming from './pages/Streaming';

export default function App() {
  return (
    <BrowserRouter>
      <Navbar />
      <Routes>
        <Route path="/"           element={<Landing />} />
        <Route path="/translator" element={<Translator />} />
        <Route path="/learning"   element={<Learning />} />
        <Route path="/streaming"  element={<Streaming />} />
      </Routes>
    </BrowserRouter>
  );
}
