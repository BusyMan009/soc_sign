import { Link } from 'react-router-dom';
import Footer from '../components/Footer';

const FEATURES = [
  { icon: '🧠', title: 'ذكاء اصطناعي متقدم', desc: 'نماذج لغوية متخصصة بالعربية الفصحى واللهجات المحلية.' },
  { icon: '⚡', title: 'ترجمة فورية', desc: 'تحويل النص أو الصوت إلى فيديو إشارة في ثوانٍ معدودة.' },
  { icon: '📚', title: 'قاموس شامل', desc: 'أكثر من 7800 إشارة موثقة بالفيديو عالي الجودة.' },
  { icon: '🎤', title: 'إدخال صوتي', desc: 'تحدث بالعربية مباشرة وسيتم التعرف على كلامك وترجمته.' },
];

export default function Landing() {
  return (
    <div className="page">
      <section className="hero">
        <div className="hero-geo">
          <svg viewBox="0 0 800 800" fill="none" xmlns="http://www.w3.org/2000/svg">
            <polygon points="400,50 750,250 750,550 400,750 50,550 50,250" stroke="#c2a378" strokeWidth="1" fill="none"/>
            <polygon points="400,120 680,280 680,520 400,680 120,520 120,280" stroke="#c2a378" strokeWidth="0.5" fill="none"/>
            <circle cx="400" cy="400" r="200" stroke="#c2a378" strokeWidth="0.5" fill="none"/>
            <circle cx="400" cy="400" r="300" stroke="#c2a378" strokeWidth="0.5" fill="none"/>
            <line x1="400" y1="50" x2="400" y2="750" stroke="#c2a378" strokeWidth="0.3"/>
            <line x1="50" y1="400" x2="750" y2="400" stroke="#c2a378" strokeWidth="0.3"/>
          </svg>
        </div>
        <div className="hero-content">
          <div className="hero-badge">
            <div className="badge-dot" />
            منصة لغة الإشارة العربية
          </div>
          <span className="hero-icon">🤟</span>
          <h1 className="hero-title">
            ترجم العربية إلى<br />
            <span className="gold">لغة الإشارة</span>
          </h1>
          <p className="hero-sub">
            منصة ذكية تحوّل النصوص والأصوات العربية إلى فيديوهات لغة الإشارة فورياً،
            لجسر الهوة بين المجتمع الصامت والعالم من حوله.
          </p>
          <div className="hero-actions">
            <Link to="/translator" className="btn-primary lg">ابدأ الترجمة</Link>
            <Link to="/learning"   className="btn-ghost lg">تعلم الإشارة</Link>
          </div>
        </div>
      </section>

      <div className="divider" />

      <section className="features">
        <div className="section-header">
          <p className="section-label">المميزات</p>
          <h2 className="section-title">كل ما تحتاجه في مكان واحد</h2>
        </div>
        <div className="features-grid">
          {FEATURES.map(f => (
            <div key={f.title} className="card feature-card">
              <div className="feature-icon">{f.icon}</div>
              <h3>{f.title}</h3>
              <p>{f.desc}</p>
            </div>
          ))}
        </div>
      </section>

      <Footer />
    </div>
  );
}
