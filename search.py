"""
search.py
---------
Search engine for Arabic Sign Language:
  1. CACHE       (instant lookup for previously translated words)
  2. Exact match (wordAr + synonym + dash expansion + normalize)
  3. DeepSeek    (generates all word forms + variants)
  4. Embeddings  (searches against wordAr + synonym + description combined)
  5. DeepSeek    (final judge with full context)
"""

import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

import json
import os
import re
import requests
import numpy as np
from sentence_transformers import SentenceTransformer

# =========================
# CONFIG
# =========================
API_KEY      = "sk-440e263c2de24986b7a81a6593e629dc"
DEEPSEEK_URL = "https://api.deepseek.com/v1/chat/completions"
VIDEOS_DIR   = r"C:\Users\salem\Desktop\Sing_Lun\data\videos"
INDEX_FILE   = "embeddings_index.npz"
CACHE_FILE   = "word_cache.json"  # ملف الكاش الدائم
MODEL_NAME   = "intfloat/multilingual-e5-base"

os.environ["PATH"] += r";C:\Users\salem\Desktop\ffmpeg-8.1-essentials_build\bin"

# =========================
# CACHE SYSTEM - نظام الكاش
# =========================
_word_cache = {}  # {normalized_word: {"id": 123, "word": "كلمة"}}

def load_cache():
    """تحميل الكاش من الملف عند بداية البرنامج"""
    global _word_cache
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                _word_cache = json.load(f)
            print(f"✓ Cache loaded: {len(_word_cache)} words")
        except Exception as e:
            print(f"✗ Cache load error: {e}")
            _word_cache = {}
    else:
        print("✓ Cache file not found, starting fresh")
        _word_cache = {}

def save_cache():
    """حفظ الكاش في الملف"""
    try:
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(_word_cache, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"✗ Cache save error: {e}")

def add_to_cache(original_word: str, result_id: int, result_word: str):
    """إضافة كلمة للكاش مع الحفظ الفوري"""
    normalized = normalize(original_word)
    _word_cache[normalized] = {"id": result_id, "word": result_word}
    save_cache()  # حفظ فوري في الملف
    print(f"  💾 Cached: '{original_word}' → {result_word} (ID {result_id})")

def get_from_cache(word: str):
    """البحث في الكاش"""
    normalized = normalize(word)
    if normalized in _word_cache:
        cached = _word_cache[normalized]
        print(f"  ⚡ Cache hit: '{word}' → {cached['word']} (ID {cached['id']})")
        return cached
    return None

# =========================
# 1) Load Dataset
# =========================
with open("sshi_metadata_try1.json", "r", encoding="utf-8") as f:
    raw_data = json.load(f)

all_ids   = [item["id"] for item in raw_data]

word_to_id        = {item["wordAr"]: item["id"] for item in raw_data}
id_to_path        = {item["id"]: os.path.join(VIDEOS_DIR, item["video_filename"]) for item in raw_data}
id_to_word        = {item["id"]: item["wordAr"] for item in raw_data}
id_to_category    = {item["id"]: item.get("category", "") for item in raw_data}
id_to_synonym     = {item["id"]: (item.get("synonym") or "") for item in raw_data}
id_to_description = {item["id"]: (item.get("description") or "") for item in raw_data}

# Combined text for embeddings: wordAr + synonym + description
all_combined = []
for item in raw_data:
    word = item["wordAr"]
    syn  = (item.get("synonym") or "").strip()
    desc = (item.get("description") or "").strip()
    parts = [word]
    if syn:
        parts.append(syn)
    if desc:
        parts.append(desc[:200])
    all_combined.append(" | ".join(parts))

# --- Synonym map ---
synonym_to_id = {}
for item in raw_data:
    raw_syn = (item.get("synonym") or "").strip()
    if not raw_syn:
        continue
    # Split by comma or space
    if "," in raw_syn or "،" in raw_syn:
        parts = [s.strip() for s in raw_syn.replace("،", ",").split(",")]
    else:
        parts = raw_syn.split()
    for syn in parts:
        syn = syn.strip()
        if syn and len(syn) > 1 and syn not in synonym_to_id:
            synonym_to_id[syn] = item["id"]

# --- Dash-expansion map ---
dash_to_id = {}
for item in raw_data:
    word = item["wordAr"]
    if " - " in word:
        for part in word.split(" - "):
            part = part.strip()
            if part and part not in dash_to_id:
                dash_to_id[part] = item["id"]

# --- Letters & numbers ---
LETTER_IDS = {item["wordAr"]: item["id"] for item in raw_data
              if item.get("category") == "الحروف الأبجدية الإشارية"}
NUMBER_IDS = {item["wordAr"]: item["id"] for item in raw_data
              if item.get("category") == "الأرقام الإشارية"}

# =========================
# 2) Normalization
# =========================
def normalize(text: str) -> str:
    text = text.strip()
    if text.startswith("ال") and len(text) > 3:
        text = text[2:]
    text = text.replace("أ","ا").replace("إ","ا").replace("آ","ا").replace("ٱ","ا")
    text = text.replace("ة","ه").replace("ى","ي").replace("ئ","ي")
    text = re.sub(r'[\u064B-\u065F]', '', text)
    text = text.replace("ـ","")
    return text.strip()

# Build normalized lookup tables
normalized_word_map = {}
for w in word_to_id:
    n = normalize(w)
    if n not in normalized_word_map:
        normalized_word_map[n] = w

normalized_synonym_map = {}
for s in synonym_to_id:
    n = normalize(s)
    if n not in normalized_synonym_map:
        normalized_synonym_map[n] = s

normalized_dash_map = {}
for d in dash_to_id:
    n = normalize(d)
    if n not in normalized_dash_map:
        normalized_dash_map[n] = d

# =========================
# 3) Embeddings Index
# =========================
_emb_model  = None
_embeddings = None

def _load_embeddings():
    global _emb_model, _embeddings
    if _emb_model is not None:
        return
    print("Loading embedding model...")
    _emb_model = SentenceTransformer(MODEL_NAME)

    if os.path.exists(INDEX_FILE):
        print("Loading saved embeddings index...")
        saved = np.load(INDEX_FILE, allow_pickle=True)
        _embeddings = saved["embeddings"]
        # Validate size and dimension
        if _embeddings.shape[0] != len(all_combined):
            print(f"Index size mismatch ({_embeddings.shape[0]} vs {len(all_combined)}) — rebuilding...")
            _embeddings = None

    if _embeddings is None:
        print(f"Building embeddings index for {len(all_combined)} entries...")
        print("  Using: wordAr + synonym + description")
        passages = [f"passage: {c}" for c in all_combined]
        _embeddings = _emb_model.encode(passages, show_progress_bar=True, batch_size=64)
        np.savez(INDEX_FILE, embeddings=_embeddings)
        print("Index saved.")

    print(f"Embeddings ready. Shape: {_embeddings.shape}")

# =========================
# 4) Exact Search
# =========================
def exact_search(word: str):
    if not word or len(word) < 2:
        return None, None

    # 1. exact wordAr
    if word in word_to_id:
        return word_to_id[word], word

    # 2. normalized wordAr
    nw = normalize(word)
    if nw in normalized_word_map:
        orig = normalized_word_map[nw]
        return word_to_id[orig], orig

    # 3. exact synonym
    if word in synonym_to_id:
        return synonym_to_id[word], word

    # 4. normalized synonym
    if nw in normalized_synonym_map:
        syn = normalized_synonym_map[nw]
        return synonym_to_id[syn], syn

    # 5. dash expansion
    if word in dash_to_id:
        cid = dash_to_id[word]
        return cid, id_to_word[cid]
    if nw in normalized_dash_map:
        orig = normalized_dash_map[nw]
        cid  = dash_to_id[orig]
        return cid, id_to_word[cid]

    return None, None

# =========================
# 5) Phrase-First Match
# =========================
def phrase_match_spans(sentence: str, max_n: int = 7):
    tokens  = sentence.split()
    n       = len(tokens)
    locked  = [False] * n
    matches = {}

    for size in range(min(n, max_n), 1, -1):
        for start in range(n - size + 1):
            end = start + size
            if any(locked[i] for i in range(start, end)):
                continue
            phrase = " ".join(tokens[start:end])
            
            # تحقق من الكاش أولاً
            cached = get_from_cache(phrase)
            if cached:
                matches[start] = (end, cached["id"], cached["word"])
                for i in range(start, end):
                    locked[i] = True
                continue
            
            # إذا مو موجود في الكاش، استخدم البحث العادي
            cid, cword = exact_search(phrase)
            if cid:
                matches[start] = (end, cid, cword)
                for i in range(start, end):
                    locked[i] = True

    return matches

# =========================
# 6) Embedding Search
# =========================
def embedding_search(queries: list, top_k: int = 7):
    _load_embeddings()
    if not queries:
        return []

    best_per_id = {}

    for q in queries:
        if not q or len(q.strip()) < 2:
            continue
        qvec = _emb_model.encode([f"query: {q}"])[0]

        if qvec.shape[0] != _embeddings.shape[1]:
            print(f"  [embed] dimension mismatch — skipping")
            continue

        norms  = np.linalg.norm(_embeddings, axis=1) * np.linalg.norm(qvec)
        scores = np.dot(_embeddings, qvec) / (norms + 1e-9)
        top_i  = np.argsort(scores)[::-1][:top_k]

        for i in top_i:
            cid   = all_ids[i]
            score = float(scores[i])
            if cid not in best_per_id or best_per_id[cid][1] < score:
                best_per_id[cid] = (id_to_word[cid], score)

    sorted_res = sorted(best_per_id.items(), key=lambda x: x[1][1], reverse=True)
    return [(cid, word, round(score, 4)) for cid, (word, score) in sorted_res[:top_k * 2]]

# =========================
# 7) DeepSeek — Word Forms Generator
# =========================
def deepseek_synonyms(sentence: str):
    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}

    prompt = f"""أنت محرك بحث لقاموس فيديو لغة الإشارة السعودية.

القاموس يحتوي على كلمات عامية وفصحى مختلطة.
مهمتك: لكل كلمة في الجملة، أعطني قائمة مرشحين للبحث.

الترتيب المطلوب لكل كلمة:
1. الكلمة كما هي في الجملة
2. كل أشكالها الممكنة (مع ضمائر، بدون ضمائر، مفرد، جمع، مذكر، مؤنث)
3. المرادفات العامية السعودية الشائعة
4. المرادفات الفصحى أخيراً

أمثلة على أسلوب القاموس:
- "اخوي" → ["اخوي", "أخي", "اخي", "إخوة", "اخو", "أخ", "أخوة"]
- "امي" → ["امي", "أمي", "أم", "والدة", "ماما"]
- "دكتور" → ["دكتور", "طبيب", "حكيم"]
- "بكرة" → ["بكرة", "غدا", "غداً", "غد", "الغد"]
- "شغل" → ["شغل", "عمل", "وظيفة"]
- "بروح" → ["بروح", "أروح", "أذهب", "ذهاب", "يذهب"]

قواعد:
- لا تحذف أي كلمة من الجملة
- أعطِ حتى 7 مرشحين لكل كلمة
- الأرقام: أضف الرقم بالشكل العددي "3"
- الأسماء الأعلام: is_name=true وقسّمها لحروف
- أرجع JSON فقط بدون أي شرح

الصيغة:
{{
  "words": [
    {{"original": "كلمة", "fusha": ["م1","م2","م3","م4","م5","م6","م7"]}},
    {{"original": "اسم", "is_name": true, "letters": ["ح","ر","ف"]}}
  ]
}}

الجملة: {sentence}"""

    payload = {"model": "deepseek-chat",
               "messages": [{"role": "user", "content": prompt}],
               "temperature": 0.1}
    try:
        res     = requests.post(DEEPSEEK_URL, headers=headers, json=payload, timeout=15)
        content = res.json()["choices"][0]["message"]["content"].strip()
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
            content = content.strip()
        return json.loads(content)["words"]
    except Exception as e:
        print(f"  [DeepSeek synonyms error] {e}")
        return []

# =========================
# 8) DeepSeek — Final Judge
# =========================
def deepseek_judge(original_word: str, sentence: str, candidates: list):
    if not candidates:
        return None

    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}

    blocks = []
    for c in candidates:
        syn  = (id_to_synonym.get(c["id"]) or "").strip()
        desc = (id_to_description.get(c["id"]) or "").strip()
        cat  = (id_to_category.get(c["id"]) or "").strip()
        block = f"  ID {c['id']}: {c['word']}  [source:{c['source']}] [category:{cat}]"
        if syn:
            block += f"\n     synonyms:    {syn[:150]}"
        if desc:
            block += f"\n     description: {desc[:200]}"
        blocks.append(block)

    prompt = f"""أنت محكّم لقاموس لغة الإشارة السعودية.

الجملة الكاملة: "{sentence}"
الكلمة المطلوب ترجمتها: "{original_word}"

المرشحون من القاموس (مع الفئة والمرادفات والوصف):
{chr(10).join(blocks)}

المهمة:
- اختر ID واحد فقط هو الأنسب للكلمة "{original_word}" في سياق الجملة
- استخدم الوصف والمرادفات للتحقق من المعنى الصحيح
- ارفض أي مرشح وصفه لا يتطابق مع معنى الكلمة
- أرجع JSON فقط

الصيغة: {{"best_id": <رقم>}}"""

    payload = {"model": "deepseek-chat",
               "messages": [{"role": "user", "content": prompt}],
               "temperature": 0.0}
    try:
        res     = requests.post(DEEPSEEK_URL, headers=headers, json=payload, timeout=15)
        content = res.json()["choices"][0]["message"]["content"].strip()
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
            content = content.strip()
        return json.loads(content)["best_id"]
    except Exception as e:
        print(f"  [DeepSeek judge error] {e}")
        return None

# =========================
# 9) Per-Word Pipeline (WITH CACHE)
# =========================
def search_word(original_word: str, fusha_candidates: list, sentence: str):
    # ✅ Layer 0: تحقق من الكاش أولاً
    cached = get_from_cache(original_word)
    if cached:
        return cached
    
    collected = {}

    def add(cid, cword, source):
        if cid and cid not in collected:
            collected[cid] = {"id": cid, "word": cword, "source": source}

    # Layer 1: Exact match on all candidates + original
    all_candidates = list(dict.fromkeys([original_word] + fusha_candidates))
    for f in all_candidates:
        cid, cword = exact_search(f)
        if cid:
            add(cid, cword, "exact")

    # Layer 2: Embeddings — always run, adds more candidates
    embed_queries = list(dict.fromkeys(
        [original_word, normalize(original_word)] + fusha_candidates
    ))
    for cid, cword, score in embedding_search(embed_queries, top_k=7):
        add(cid, cword, f"embed:{score:.3f}")

    if not collected:
        return None

    candidates_list = list(collected.values())

    # Single candidate → return directly + save to cache
    if len(candidates_list) == 1:
        result = {"id": candidates_list[0]["id"], "word": candidates_list[0]["word"]}
        add_to_cache(original_word, result["id"], result["word"])
        return result

    # Layer 3: DeepSeek Judge
    print(f"    → Judge '{original_word}': {[c['word'] for c in candidates_list[:8]]}")
    best_id = deepseek_judge(original_word, sentence, candidates_list)

    if best_id and best_id in collected:
        result = {"id": best_id, "word": collected[best_id]["word"]}
        add_to_cache(original_word, result["id"], result["word"])
        return result

    # Fallback: exact first, then embed + save to cache
    exact_hits = [c for c in candidates_list if "exact" in c["source"]]
    if exact_hits:
        result = {"id": exact_hits[0]["id"], "word": exact_hits[0]["word"]}
        add_to_cache(original_word, result["id"], result["word"])
        return result
    
    result = {"id": candidates_list[0]["id"], "word": candidates_list[0]["word"]}
    add_to_cache(original_word, result["id"], result["word"])
    return result

# =========================
# 10) Full Sentence Pipeline
# =========================
def translate_sentence(sentence: str):
    print(f"\nTranslating: '{sentence}'")

    tokens    = sentence.split()
    n         = len(tokens)
    phrase_at = phrase_match_spans(sentence)

    results    = []
    not_found  = []
    gap_tokens = []

    def flush_gap():
        if not gap_tokens:
            return
        gap_str      = " ".join(gap_tokens)
        word_entries = deepseek_synonyms(gap_str)

        for entry in word_entries:
            original = entry.get("original", "")

            # ✅ تحقق من الكاش قبل أي شيء
            cached = get_from_cache(original)
            if cached:
                results.append(cached)
                continue

            # Names → fingerspell
            if entry.get("is_name"):
                letters = entry.get("letters", [])
                print(f"  '{original}' → fingerspell: {letters}")
                for letter in letters:
                    cid = LETTER_IDS.get(letter)
                    if not cid:
                        cid, _ = exact_search(letter)
                    if cid:
                        results.append({"id": cid, "word": id_to_word.get(cid, letter)})
                    else:
                        print(f"    ✗ letter '{letter}' not found")
                continue

            candidates = entry.get("fusha", [])

            # Numbers → direct lookup
            for c in candidates:
                if c in NUMBER_IDS:
                    print(f"  '{original}' → number: {c}")
                    result = {"id": NUMBER_IDS[c], "word": c}
                    results.append(result)
                    add_to_cache(original, result["id"], result["word"])
                    break
            else:
                print(f"  '{original}' → candidates: {candidates}")
                result = search_word(original, candidates, sentence)
                if result:
                    print(f"    ✓ {result['word']} (ID {result['id']})")
                    results.append(result)
                else:
                    print(f"    ✗ no match")
                    not_found.append(original)

        gap_tokens.clear()

    i = 0
    while i < n:
        if i in phrase_at:
            flush_gap()
            end, cid, cword = phrase_at[i]
            print(f"  ✓ phrase: '{cword}' (ID {cid})")
            results.append({"id": cid, "word": cword})
            i = end
        else:
            gap_tokens.append(tokens[i])
            i += 1
    flush_gap()

    return results, not_found

# =========================
# 11) Streaming Pipeline
# =========================
def _process_gap_streaming(gap_tokens: list, sentence: str):
    """Generator: yields events for each word in a gap batch."""
    gap_str      = " ".join(gap_tokens)
    word_entries = deepseek_synonyms(gap_str)

    for entry in word_entries:
        original   = entry.get("original", "")
        candidates = entry.get("fusha", [])
        label      = candidates[0] if candidates else original

        cached = get_from_cache(original)
        if cached:
            yield {"type": "word", "id": cached["id"], "word": cached["word"],
                   "label": original, "candidates": candidates,
                   "video_url": f"/video/{cached['id']}"}
            continue

        if entry.get("is_name"):
            for letter in entry.get("letters", []):
                cid = LETTER_IDS.get(letter)
                if not cid:
                    cid, _ = exact_search(letter)
                if cid:
                    yield {"type": "word", "id": cid,
                           "word": id_to_word.get(cid, letter),
                           "label": letter, "candidates": [],
                           "video_url": f"/video/{cid}"}
            continue

        found_number = False
        for c in candidates:
            if c in NUMBER_IDS:
                rid = NUMBER_IDS[c]
                add_to_cache(original, rid, c)
                yield {"type": "word", "id": rid, "word": c, "label": c,
                       "candidates": candidates, "video_url": f"/video/{rid}"}
                found_number = True
                break

        if not found_number:
            result = search_word(original, candidates, sentence)
            if result:
                yield {"type": "word", "id": result["id"], "word": result["word"],
                       "label": label, "candidates": candidates,
                       "video_url": f"/video/{result['id']}"}
            else:
                yield {"type": "not_found", "word": original}


def translate_sentence_streaming(sentence: str):
    """Generator: yields SSE-ready dicts as each word is translated."""
    print(f"\n[Stream] Translating: '{sentence}'")

    tokens    = sentence.split()
    n         = len(tokens)
    phrase_at = phrase_match_spans(sentence)
    gap_buf   = []

    i = 0
    while i < n:
        if i in phrase_at:
            if gap_buf:
                yield from _process_gap_streaming(gap_buf, sentence)
                gap_buf = []
            end, cid, cword = phrase_at[i]
            print(f"  ✓ phrase stream: '{cword}' (ID {cid})")
            yield {"type": "word", "id": cid, "word": cword, "label": cword, "candidates": [cword], "video_url": f"/video/{cid}"}
            i = end
        else:
            gap_buf.append(tokens[i])
            i += 1

    if gap_buf:
        yield from _process_gap_streaming(gap_buf, sentence)

    yield {"type": "done"}


# =========================
# تحميل الكاش عند بداية البرنامج
# =========================
load_cache()