import { useState, useRef, useEffect } from 'react';
import './Translator.css';

const FLASK = '';

function now() {
  return new Date().toLocaleTimeString('ar', { hour: '2-digit', minute: '2-digit' });
}

export default function Translator() {
  const [messages, setMessages]   = useState([]);
  const [input, setInput]         = useState('');
  const [loading, setLoading]     = useState(false);
  const [recording, setRecording] = useState(false);
  const [activeVideos, setActiveVideos] = useState([]);
  const [currentVideoIndex, setCurrentVideoIndex] = useState(0);
  const [videoTs, setVideoTs] = useState(0);
  const chatRef  = useRef(null);
  const inputRef = useRef(null);
  const textareaRef = useRef(null);
  const videoRef = useRef(null); // ✅ reference للفيديو

  useEffect(() => {
    if (chatRef.current) chatRef.current.scrollTop = chatRef.current.scrollHeight;
  }, [messages, loading]);

  function autoResize(e) {
    e.target.style.height = 'auto';
    e.target.style.height = Math.min(e.target.scrollHeight, 120) + 'px';
  }

  async function send() {
    const text = input.trim();
    if (!text || loading) return;

    setInput('');
    if (textareaRef.current) { textareaRef.current.style.height = 'auto'; }
    setLoading(true);

    const userMsg = { role: 'user', text, time: now(), id: Date.now() };
    setMessages(prev => [...prev, userMsg]);

    try {
      const res  = await fetch(`${FLASK}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text }),
      });
      const data = await res.json();

      if (!res.ok) {
        setMessages(prev => [...prev, { role: 'bot', error: data.error || 'حدث خطأ', time: now(), id: Date.now() }]);
      } else {
        const botMsg = { 
          role: 'bot', 
          matched: data.matched, 
          notFound: data.not_found || [], 
          videoUrls: data.video_urls || [], // ✅ قائمة الفيديوهات
          time: now(), 
          id: Date.now() 
        };
        setMessages(prev => [...prev, botMsg]);
        
        // ✅ تشغيل الفيديوهات
        if (data.video_urls && data.video_urls.length > 0) {
          setActiveVideos(data.video_urls);
          setCurrentVideoIndex(0);
          setVideoTs(Date.now());
        }
      }
    } catch {
      setMessages(prev => [...prev, { role: 'bot', error: 'تعذر الاتصال بالسيرفر', time: now(), id: Date.now() }]);
    }

    setLoading(false);
    inputRef.current?.focus();
  }

  async function handleVoice() {
    if (recording) return;
    setRecording(true);
    try {
      const res  = await fetch(`${FLASK}/voice`, { method: 'POST' });
      const data = await res.json();
      if (data.text) {
        setInput(data.text);
        inputRef.current?.focus();
      } else {
        setMessages(prev => [...prev, { role: 'bot', error: 'لم يُتعرف على الصوت', time: now(), id: Date.now() }]);
      }
    } catch {
      setMessages(prev => [...prev, { role: 'bot', error: 'خطأ في التسجيل', time: now(), id: Date.now() }]);
    }
    setRecording(false);
  }

  // ✅ لما يخلص الفيديو، شغّل اللي بعده
  function handleVideoEnded() {
    if (currentVideoIndex < activeVideos.length - 1) {
      setCurrentVideoIndex(prev => prev + 1);
    }
  }

  // ✅ عرض فيديوهات رسالة معينة
  function playMessageVideos(videoUrls) {
    setActiveVideos(videoUrls);
    setCurrentVideoIndex(0);
  }

  return (
    <div className="tr-layout">

      {/* ── Chat panel ── */}
      <div className="tr-chat-panel">
        <div className="tr-messages" ref={chatRef}>
          {messages.length === 0 && !loading && (
            <div className="tr-empty">
              <span className="tr-empty-icon">🤟</span>
              <p>اكتب جملة أو استخدم الميكروفون<br />وسيتم تحويلها إلى فيديو لغة إشارة فوراً</p>
            </div>
          )}

          {messages.map(msg => (
            <div key={msg.id} className={`tr-msg tr-msg--${msg.role}`}>
              {msg.role === 'bot' && <div className="tr-avatar">🤟</div>}
              <div className="tr-bubble-wrap">
                {msg.role === 'user' ? (
                  <div className="tr-bubble tr-bubble--user">{msg.text}</div>
                ) : msg.error ? (
                  <div className="tr-bubble tr-bubble--error">⚠️ {msg.error}</div>
                ) : (
                  <div className="tr-bubble tr-bubble--bot">
                    <div className="tr-result-label">الكلمات المترجمة</div>
                    <div className="tr-tags">
                      {msg.matched?.map(w => <span key={w} className="tag">{w}</span>)}
                    </div>
                    {msg.notFound?.length > 0 && (
                      <>
                        <div className="tr-miss-label">لم يُوجد لها مقابل</div>
                        <div className="tr-tags">
                          {msg.notFound.map(w => <span key={w} className="tag miss">{w}</span>)}
                        </div>
                      </>
                    )}
                    {msg.videoUrls && msg.videoUrls.length > 0 && (
                      <button
                        className="tr-play-btn"
                        onClick={() => playMessageVideos(msg.videoUrls)}
                      >
                        ▶ عرض الفيديو ({msg.videoUrls.length} مقطع)
                      </button>
                    )}
                  </div>
                )}
                <div className="tr-time">{msg.time}</div>
              </div>
              {msg.role === 'user' && <div className="tr-avatar tr-avatar--user">أ</div>}
            </div>
          ))}

          {loading && (
            <div className="tr-msg tr-msg--bot">
              <div className="tr-avatar">🤟</div>
              <div className="tr-bubble tr-bubble--bot tr-typing">
                <span className="dot" /><span className="dot" /><span className="dot" />
              </div>
            </div>
          )}
        </div>

        {/* ── Input bar ── */}
        <div className="tr-bar">
          <button
            className={`tr-icon-btn${recording ? ' tr-icon-btn--rec' : ''}`}
            onClick={handleVoice}
            disabled={recording}
            title="تسجيل صوتي"
          >
            {recording ? '⏹' : '🎤'}
          </button>
          <textarea
            ref={el => { textareaRef.current = el; inputRef.current = el; }}
            className="tr-input"
            placeholder="اكتب رسالتك هنا..."
            rows={1}
            value={input}
            onChange={e => setInput(e.target.value)}
            onInput={autoResize}
            onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); } }}
            disabled={loading}
          />
          <button
            className="tr-send-btn"
            onClick={send}
            disabled={loading || !input.trim()}
            title="إرسال"
          >
            ➤
          </button>
        </div>
      </div>

      {/* ── Video panel ── */}
      <div className="tr-video-panel">
        <div className="tr-video-header">
          <span className="tr-video-title">الفيديو</span>
          {activeVideos.length > 0 && (
            <span className="tr-video-badge">
              <span className="badge-dot" style={{ background: 'var(--success)' }} />
              {currentVideoIndex + 1} / {activeVideos.length}
            </span>
          )}
        </div>
        <div className="tr-video-body">
          {activeVideos.length > 0 ? (
            <video
              ref={videoRef}
              key={activeVideos[currentVideoIndex]} // ✅ يعيد تحميل الفيديو عند التغيير
              src={`${activeVideos[currentVideoIndex]}?t=${videoTs}`}
              autoPlay
              controls
              playsInline
              className="tr-video"
              onEnded={handleVideoEnded} // ✅ لما يخلص، شغّل اللي بعده
            />
          ) : (
            <div className="tr-video-placeholder">
              <span className="tr-video-placeholder-icon">🎬</span>
              <p>سيظهر الفيديو هنا بعد الترجمة</p>
            </div>
          )}
        </div>
      </div>

    </div>
  );
}