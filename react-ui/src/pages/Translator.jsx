import { useState, useRef, useEffect } from 'react';
import './Translator.css';

const FLASK = '';

function now() {
  return new Date().toLocaleTimeString('ar', { hour: '2-digit', minute: '2-digit' });
}

export default function Translator() {
  const [messages, setMessages]       = useState([]);
  const [input, setInput]             = useState('');
  const [loading, setLoading]         = useState(false);
  const [recording, setRecording]     = useState(false);
  const [videoQueue, setVideoQueue]   = useState([]);
  const [currentIndex, setCurrentIndex] = useState(0); // ✅ index الفيديو الحالي
  const [videoEnded, setVideoEnded]   = useState(false); // ✅ هل الفيديو خلص؟
  const chatRef     = useRef(null);
  const inputRef    = useRef(null);
  const textareaRef = useRef(null);
  const videoRef    = useRef(null);

  useEffect(() => {
    if (chatRef.current) chatRef.current.scrollTop = chatRef.current.scrollHeight;
  }, [messages, loading]);

  // ✅ Preload الفيديو التالي في الخلفية
  useEffect(() => {
    if (videoQueue.length > currentIndex + 1) {
      const nextVideo = videoQueue[currentIndex + 1];
      // تحميل مسبق للفيديو التالي
      const preloadLink = document.createElement('link');
      preloadLink.rel = 'preload';
      preloadLink.as = 'video';
      preloadLink.href = `${nextVideo.url}?v=${nextVideo.id}`;
      document.head.appendChild(preloadLink);
      
      return () => {
        document.head.removeChild(preloadLink);
      };
    }
  }, [currentIndex, videoQueue]);

  // ✅ لما يجي فيديو جديد والفيديو الحالي خلص، شغّل الجديد
  useEffect(() => {
    if (videoEnded && currentIndex < videoQueue.length - 1) {
      const nextIndex = currentIndex + 1;
      const nextVideo = videoQueue[nextIndex];
      
      if (videoRef.current && nextVideo) {
        // ✅ إعادة تعيين flag
        videoRef.current.switchingStarted = false;
        
        // ✅ نغير الـ src مباشرة بدون إعادة تحميل العنصر
        videoRef.current.src = `${nextVideo.url}?v=${nextVideo.id}`;
        videoRef.current.load();
        
        // ✅ نبدأ التشغيل فوراً بدون انتظار
        const playPromise = videoRef.current.play();
        if (playPromise !== undefined) {
          playPromise.catch(err => console.log('Play error:', err));
        }
      }
      
      setCurrentIndex(nextIndex);
      setVideoEnded(false);
    }
  }, [videoQueue, videoEnded, currentIndex]);

  // ✅ لما يجي أول فيديو، ابدأ من الصفر
  useEffect(() => {
    if (videoQueue.length > 0 && currentIndex === 0 && !videoEnded) {
      // أول فيديو جاهز
    }
  }, [videoQueue.length]);

  function autoResize(e) {
    e.target.style.height = 'auto';
    e.target.style.height = Math.min(e.target.scrollHeight, 120) + 'px';
  }

  async function send() {
    const text = input.trim();
    if (!text || loading) return;

    setInput('');
    if (textareaRef.current) textareaRef.current.style.height = 'auto';
    setLoading(true);

    // ✅ إعادة تعيين الـ queue والـ index
    setVideoQueue([]);
    setCurrentIndex(0);
    setVideoEnded(false);

    setMessages(prev => [...prev, { role: 'user', text, time: now(), id: Date.now() }]);

    const botMsgId = Date.now() + 1;
    setMessages(prev => [...prev, {
      role: 'bot', matched: [], notFound: [], videoUrls: [],
      time: now(), id: botMsgId, streaming: true
    }]);

    try {
      const response = await fetch(`${FLASK}/chat_stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text }),
      });

      const reader  = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          if (!line.trim() || !line.startsWith('data: ')) continue;
          const data = JSON.parse(line.substring(6));

          if (data.type === 'word') {
            setMessages(prev => prev.map(msg =>
              msg.id === botMsgId
                ? { ...msg, matched: [...msg.matched, data.word], videoUrls: [...msg.videoUrls, data.video_url] }
                : msg
            ));
            setVideoQueue(prev => [...prev, {
              url: data.video_url,
              word: data.word,
              id: `${data.id}-${Date.now()}`
            }]);

          } else if (data.type === 'not_found') {
            setMessages(prev => prev.map(msg =>
              msg.id === botMsgId
                ? { ...msg, notFound: [...msg.notFound, data.word] }
                : msg
            ));

          } else if (data.type === 'done') {
            setMessages(prev => prev.map(msg =>
              msg.id === botMsgId ? { ...msg, streaming: false } : msg
            ));
            break;

          } else if (data.type === 'error') {
            setMessages(prev => prev.map(msg =>
              msg.id === botMsgId
                ? { role: 'bot', error: data.message, time: now(), id: botMsgId }
                : msg
            ));
            break;
          }
        }
      }

    } catch {
      setMessages(prev => prev.map(msg =>
        msg.id === botMsgId
          ? { role: 'bot', error: 'تعذر الاتصال بالسيرفر', time: now(), id: botMsgId }
          : msg
      ));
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

  // ✅ لما يخلص الفيديو، وقّفه على آخر frame (ما نحذفه)
  function handleVideoEnded() {
    setVideoEnded(true);
  }

  // ✅ تتبع الوقت - نبدأ الفيديو التالي قبل النهاية بـ 150ms
  function handleTimeUpdate(e) {
    const video = e.target;
    if (!video.duration || videoEnded) return;
    
    const timeRemaining = video.duration - video.currentTime;
    
    // لو باقي 150ms والفيديو التالي جاهز
    if (timeRemaining < 0.15 && timeRemaining > 0 && currentIndex < videoQueue.length - 1) {
      // نبدأ التحضير للفيديو التالي
      if (!video.switchingStarted) {
        video.switchingStarted = true;
        setVideoEnded(true);
      }
    }
  }

  function playMessageVideos(videoUrls) {
    setVideoQueue(videoUrls.map((url, idx) => ({
      url,
      word: `كلمة ${idx + 1}`,
      id: `replay-${idx}-${Date.now()}`
    })));
    setCurrentIndex(0);
    setVideoEnded(false);
  }

  const currentVideo    = videoQueue[currentIndex];
  const currentVideoUrl = currentVideo ? `${currentVideo.url}?v=${currentVideo.id}` : null;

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
                    {msg.streaming && (
                      <div className="tr-streaming-badge">⚡ جاري الترجمة...</div>
                    )}
                    {msg.matched && msg.matched.length > 0 && (
                      <>
                        <div className="tr-result-label">الكلمات المترجمة</div>
                        <div className="tr-tags">
                          {msg.matched.map((w, i) => (
                            <span key={`${w}-${i}`} className="tag">{w}</span>
                          ))}
                        </div>
                      </>
                    )}
                    {msg.notFound && msg.notFound.length > 0 && (
                      <>
                        <div className="tr-miss-label">لم يُوجد لها مقابل</div>
                        <div className="tr-tags">
                          {msg.notFound.map((w, i) => (
                            <span key={`${w}-${i}`} className="tag miss">{w}</span>
                          ))}
                        </div>
                      </>
                    )}
                    {msg.videoUrls && msg.videoUrls.length > 0 && !msg.streaming && (
                      <button
                        className="tr-play-btn"
                        onClick={() => playMessageVideos(msg.videoUrls)}
                      >
                        ▶ إعادة التشغيل ({msg.videoUrls.length} مقطع)
                      </button>
                    )}
                  </div>
                )}
                <div className="tr-time">{msg.time}</div>
              </div>
              {msg.role === 'user' && <div className="tr-avatar tr-avatar--user">أ</div>}
            </div>
          ))}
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
          {videoQueue.length > 0 && (
            <span className="tr-video-badge">
              <span className="badge-dot" style={{ background: videoEnded ? 'orange' : 'var(--success)' }} />
              {currentIndex + 1} / {videoQueue.length}
              {videoEnded && ' (في الانتظار...)'}
            </span>
          )}
        </div>
        <div className="tr-video-body">
          {currentVideoUrl ? (
            <video
              ref={videoRef}
              src={currentVideoUrl}
              autoPlay
              controls
              controlsList="nodownload nofullscreen noremoteplayback" 
              disablePictureInPicture
              playsInline
              className="tr-video"
              onEnded={handleVideoEnded}
              onTimeUpdate={handleTimeUpdate}
              style={{ background: '#000' }}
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