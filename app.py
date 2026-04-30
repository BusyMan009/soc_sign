"""
app.py
------
Flask web server — connects search.py + whisper + ffmpeg to the UI.
Run: python app.py
Open: http://localhost:5000
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

from flask import Flask, request, jsonify, send_file, render_template, Response, stream_with_context
import os
import json
import tempfile
import shutil
import subprocess
import whisper
import sounddevice as sd
import scipy.io.wavfile as wav

from search import translate_sentence, translate_sentence_streaming, id_to_path

# =========================
# CONFIG
# =========================
os.environ["PATH"] += r";C:\Users\salem\Desktop\ffmpeg-8.1-essentials_build\bin"
FFMPEG         = r"C:\Users\salem\Desktop\ffmpeg-8.1-essentials_build\bin\ffmpeg.exe"
OUTPUT_VIDEO   = "output.mp4"
RECORD_SECONDS = 5
SAMPLE_RATE    = 16000

app = Flask(__name__)

# =========================
# Load Whisper
# =========================
print("Loading Whisper model...")
whisper_model = whisper.load_model("small")
print("Whisper ready.")

# =========================
# Merge Videos (للحالات اللي تحتاج دمج)
# =========================
def merge_videos(ids):
    video_paths = []
    for vid_id in ids:
        path = id_to_path.get(vid_id)
        if path and os.path.exists(path):
            video_paths.append(path)
        else:
            print(f"  Warning: video not found for id {vid_id}")

    if not video_paths:
        return None

    if len(video_paths) == 1:
        shutil.copy(video_paths[0], OUTPUT_VIDEO)
        return OUTPUT_VIDEO

    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt",
                                     delete=False, encoding="utf-8") as f:
        for path in video_paths:
            f.write(f"file '{path}'\n")
        concat_file = f.name

    try:
        cmd = [FFMPEG, "-y", "-f", "concat", "-safe", "0",
               "-i", concat_file, "-c", "copy", OUTPUT_VIDEO]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            print("ffmpeg error:", result.stderr[-300:])
            return None
        return OUTPUT_VIDEO
    finally:
        os.unlink(concat_file)

# =========================
# Routes
# =========================
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/translator")
def translator():
    return render_template("translator.html", active="translator")

@app.route("/learning")
def learning():
    return render_template("learning.html", active="learning")

@app.route("/streaming")
def streaming():
    return render_template("streaming.html", active="streaming")

@app.route("/chat", methods=["POST"])
def chat():
    body = request.get_json()
    text = (body.get("text") or "").strip()
    if not text:
        return jsonify({"error": "empty input"}), 400

    results, not_found = translate_sentence(text)

    if not results:
        return jsonify({"error": "no matches found", "not_found": not_found}), 404

    ids     = [r["id"]   for r in results]
    matched = [r["word"] for r in results]

    # ✅ بدل الدمج، نرسل قائمة URLs للفيديوهات
    video_urls = []
    for vid_id in ids:
        video_urls.append(f"/video/{vid_id}")

    return jsonify({
        "matched":    matched,
        "ids":        ids,
        "not_found":  not_found,
        "video_urls": video_urls,  # ✅ قائمة الفيديوهات
        "video_url":  video_urls[0] if video_urls else None  # للتوافق مع الكود القديم
    })

@app.route("/voice", methods=["POST"])
def voice():
    print("Recording...")
    audio = sd.rec(int(RECORD_SECONDS * SAMPLE_RATE),
                   samplerate=SAMPLE_RATE, channels=1, dtype="int16")
    sd.wait()

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        wav.write(tmp.name, SAMPLE_RATE, audio)
        tmp_path = tmp.name

    try:
        result = whisper_model.transcribe(tmp_path, language="ar")
        return jsonify({"text": result["text"].strip()})
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        os.unlink(tmp_path)

@app.route("/video")
def video():
    """Route القديم - للتوافق"""
    if not os.path.exists(OUTPUT_VIDEO):
        return jsonify({"error": "no video"}), 404
    return send_file(OUTPUT_VIDEO, mimetype="video/mp4")

@app.route("/video/<int:video_id>")
def get_video(video_id):
    path = id_to_path.get(video_id)
    if not path or not os.path.exists(path):
        return jsonify({"error": f"video not found for id {video_id}"}), 404
    return send_file(path, mimetype="video/mp4")

@app.route("/metadata")
def metadata():
    with open("sshi_metadata_try1.json", "r", encoding="utf-8") as f:
        return jsonify(json.load(f))

@app.route("/chat_stream", methods=["POST"])
def chat_stream():
    body = request.get_json()
    text = (body.get("text") or "").strip()
    if not text:
        return jsonify({"error": "empty input"}), 400

    def generate():
        try:
            for event in translate_sentence_streaming(text):
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )

if __name__ == "__main__":
    app.run(debug=False, port=5000)