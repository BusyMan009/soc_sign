import Footer from '../components/Footer';

const LEVELS = [
  { icon: '🌱', title: 'المستوى الأول', desc: 'الحروف الأبجدية والأرقام الأساسية في لغة الإشارة.', words: 38, progress: 0 },
  { icon: '✋', title: 'المستوى الثاني', desc: 'الكلمات اليومية الشائعة والتعبيرات الأساسية.', words: 150, progress: 0 },
  { icon: '💬', title: 'المستوى الثالث', desc: 'جمل كاملة ومحادثات بسيطة في الحياة اليومية.', words: 300, progress: 0 },
  { icon: '🏥', title: 'المستوى الرابع', desc: 'المفردات الطبية والتعليمية المتخصصة.', words: 500, progress: 0 },
  { icon: '💼', title: 'المستوى الخامس', desc: 'لغة الإشارة في بيئة العمل والمجال المهني.', words: 700, progress: 0 },
  { icon: '🎓', title: 'المستوى السادس', desc: 'إتقان شامل وقدرة على التواصل الكامل.', words: 1000, progress: 0 },
];

export default function Learning() {
  return (
    <div className="page">
      <div className="learning-header">
        <h1>منصة <span style={{ color: 'var(--accent)' }}>التعلّم</span></h1>
        <p>تعلم لغة الإشارة العربية خطوة بخطوة من خلال مستويات منظمة ومحتوى تفاعلي.</p>
      </div>

      <div className="level-grid">
        {LEVELS.map((l, i) => (
          <div key={l.title} className="level-card">
            <div className="level-badge">{i + 1}</div>
            <div className="card">
              <span className="card-icon">{l.icon}</span>
              <h3>{l.title}</h3>
              <p>{l.desc}</p>
              <div className="level-meta">
                <span>{l.words} إشارة</span>
                <span className="progress-label">{l.progress}%</span>
              </div>
              <div className="progress-bar">
                <div className="progress-fill" style={{ width: `${l.progress}%` }} />
              </div>
            </div>
          </div>
        ))}
      </div>

      <Footer />
    </div>
  );
}
