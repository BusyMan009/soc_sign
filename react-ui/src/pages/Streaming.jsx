import { useState } from 'react';
import Footer from '../components/Footer';

export default function Streaming() {
  const [active, setActive] = useState(false);

  return (
    <div className="page">
      <div className="streaming-header">
        <h1>البث <span style={{ color: 'var(--accent)' }}>المباشر</span></h1>
        <p>ترجمة فورية للكلام المباشر إلى لغة الإشارة أثناء البث.</p>
      </div>

      <div className="streaming-layout">
        <div>
          <div className="stream-video-box">
            <div className="stream-placeholder">
              <span className="stream-icon">📡</span>
              <span>في انتظار بدء البث</span>
            </div>
          </div>
          <div className="stream-controls">
            <button
              className={`btn-primary${active ? '' : ''}`}
              id="streamToggle"
              style={active ? { background: 'var(--danger)' } : {}}
              onClick={() => setActive(v => !v)}
            >
              {active ? '⏹ إيقاف البث' : '▶ بدء البث'}
            </button>
          </div>
        </div>

        <div className="stream-transcript-panel">
          <div className="transcript-header">
            <span>النص المترجم</span>
            <div className={`transcript-live${active ? ' on' : ''}`}>
              <div className="badge-dot" />
              {active ? 'مباشر' : 'متوقف'}
            </div>
          </div>
          <div className="transcript-feed">
            <div className="transcript-empty">
              <span className="te-icon">📝</span>
              ابدأ البث لتظهر هنا الجمل المترجمة
            </div>
          </div>
        </div>
      </div>

      <Footer />
    </div>
  );
}
