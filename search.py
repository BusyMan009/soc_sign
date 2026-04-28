"""
search.py
---------
Three-layer search engine for Arabic Sign Language:
  1. Exact match  (normalize + strip ال + dash expansion)
  2. DeepSeek     (synonyms with category context)
  3. Embeddings   (fallback only)
  4. DeepSeek     (final judge with description + synonym context)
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
MODEL_NAME   = "intfloat/multilingual-e5-base"

os.environ["PATH"] += r";C:\Users\salem\Desktop\ffmpeg-8.1-essentials_build\bin"

# =========================
# 1) Load Dataset
# =========================
with open("sshi_metadata_try1.json", "r", encoding="utf-8") as f:
    raw_data = json.load(f)

all_words = [item["wordAr"] for item in raw_data]
all_ids   = [item["id"]     for item in raw_data]

word_to_id        = {item["wordAr"]: item["id"] for item in raw_data}
id_to_path        = {item["id"]: os.path.join(VIDEOS_DIR, item["video_filename"]) for item in raw_data}
id_to_word        = {item["id"]: item["wordAr"] for item in raw_data}
id_to_category    = {item["id"]: item.get("category", "") for item in raw_data}
id_to_synonym     = {item["id"]: (item.get("synonym") or "") for item in raw_data}
id_to_description = {item["id"]: (item.get("description") or "") for item in raw_data}

# --- Synonym map (comma or space separated) ---
synonym_to_id = {}
for item in raw_data:
    raw_syn = (item.get("synonym") or "").strip()
    if not raw_syn:
        continue
    parts = [s.strip() for s in raw_syn.replace("،", ",").split(",")]
    if len(parts) == 1:
        parts = raw_syn.split()
    for syn in parts:
        syn = syn.strip()
        if syn and syn not in synonym_to_id:
            synonym_to_id[syn] = item["id"]

# --- Dash-expansion map ---
# "الصحة - صحي - صحة" → each part maps to same ID
dash_to_id = {}
for item in raw_data:
    word = item["wordAr"]
    if " - " in word:
        for part in word.split(" - "):
            part = part.strip()
            if part and part not in dash_to_id:
                dash_to_id[part] = item["id"]

# --- Letters & numbers: direct lookup ---
LETTER_IDS  = {item["wordAr"]: item["id"] for item in raw_data
               if item.get("category") == "الحروف الأبجدية الإشارية"}
NUMBER_IDS  = {item["wordAr"]: item["id"] for item in raw_data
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

# Build normalized lookup tables once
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
# 3) Embeddings Index (lazy — only used as fallback)
# =========================
_emb_model = None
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
        if _embeddings.shape[0] != len(all_words):
            print("Index size mismatch — rebuilding...")
            _embeddings = None
    if _embeddings is None:
        print(f"Building embeddings index for {len(all_words)} words...")
        passage_words = [f"passage: {w}" for w in all_words]
        _embeddings = _emb_model.encode(passage_words, show_progress_bar=True, batch_size=64)
        np.savez(INDEX_FILE, embeddings=_embeddings)
        print("Index saved.")
    print("Embeddings ready.")

# =========================
# 4) Exact Search — 5 layers
# =========================
def exact_search(word: str):
    """Returns (id, matched_word) or (None, None)"""
    if not word or len(word) < 2:
        return None, None

    # 1. exact
    if word in word_to_id:
        return word_to_id[word], word

    # 2. after normalize
    nw = normalize(word)
    if nw in normalized_word_map:
        orig = normalized_word_map[nw]
        return word_to_id[orig], orig

    # 3. synonym exact
    if word in synonym_to_id:
        return synonym_to_id[word], word

    # 4. synonym after normalize
    if nw in normalized_synonym_map:
        syn = normalized_synonym_map[nw]
        return synonym_to_id[syn], syn

    # 5. dash-expansion
    if word in dash_to_id:
        cid = dash_to_id[word]
        return cid, id_to_word[cid]
    if nw in normalized_dash_map:
        orig = normalized_dash_map[nw]
        cid  = dash_to_id[orig]
        return cid, id_to_word[cid]

    return None, None

# =========================
# 5) Phrase-First Match (runs on RAW sentence before DeepSeek)
# =========================
def phrase_match_spans(sentence: str, max_n: int = 7):
    """
    Greedy longest-first n-gram match (size max_n..2).
    Returns dict {start_idx: (end_idx, id, word)}.
    """
    tokens = sentence.split()
    n      = len(tokens)
    locked = [False] * n
    matches = {}

    for size in range(min(n, max_n), 1, -1):
        for start in range(n - size + 1):
            end = start + size
            if any(locked[i] for i in range(start, end)):
                continue
            phrase = " ".join(tokens[start:end])
            cid, cword = exact_search(phrase)
            if cid:
                matches[start] = (end, cid, cword)
                for i in range(start, end):
                    locked[i] = True

    return matches

# =========================
# 6) Embedding Search (fallback only)
# =========================
def embedding_search(queries: list, top_k: int = 5):
    _load_embeddings()
    if not queries:
        return []

    best_per_id = {}
    for q in queries:
        if not q or len(q.strip()) < 2:
            continue
        qvec   = _emb_model.encode([f"query: {q}"])[0]
        # Ensure dimension match
        if qvec.shape[0] != _embeddings.shape[1]:
            print(f"  [embed] dimension mismatch {qvec.shape[0]} vs {_embeddings.shape[1]} — skipping")
            continue
        norms  = np.linalg.norm(_embeddings, axis=1) * np.linalg.norm(qvec)
        scores = np.dot(_embeddings, qvec) / (norms + 1e-9)
        top_i  = np.argsort(scores)[::-1][:top_k]
        for i in top_i:
            cid   = all_ids[i]
            score = float(scores[i])
            if cid not in best_per_id or best_per_id[cid][1] < score:
                best_per_id[cid] = (all_words[i], score)

    sorted_res = sorted(best_per_id.items(), key=lambda x: x[1][1], reverse=True)
    return [(cid, word, round(score, 4)) for cid, (word, score) in sorted_res[:top_k * 2]]

# =========================
# 7) DeepSeek — Synonyms with category hint
# =========================
# Category clusters to hint DeepSeek
CATEGORY_HINTS = {
    "باب الدين":               "ديني وإسلامي",
    "باب العلاقات الاجتماعية": "تحيات وعبارات اجتماعية",
    "الرياضة و الفنون":        "رياضة وفرق وأندية",
    "وطني":                    "سعودي ووطني وجغرافي",
    "الصحة والمرض":            "طبي وصحي",
    "مرور ونقل":               "سيارات ومرور",
    "الكلمات الشائعة":         "كلمات يومية شائعة",
    "اللغة العربية":           "لغة عربية وقواعد",
    "العلوم":                  "علمي وأكاديمي",
    "التربية الاسرية":         "أسري واجتماعي",
}

def deepseek_synonyms(sentence: str):
    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}
    prompt  = f"""You are an Arabic dialect-to-Fusha converter for a sign language dictionary.

The dictionary contains Modern Standard Arabic (Fusha) — both single words AND multi-word phrases.
Your job: convert every word in the input to its best Fusha equivalents.

RULES:
1. Translate ALL words — do NOT skip any word including question words, time words, prepositions that carry meaning (على، في، من if they have a standalone sign).
2. For each word give up to 7 Fusha equivalents ordered: closest first, furthest last.
3. Output individual words only per entry (no multi-word in the fusha list).
4. NAMES (person/place/brand with no Arabic meaning): mark is_name=true and split into individual letters.
5. Numbers: keep as digits in fusha list e.g. {{"original":"ثلاثة","fusha":["3","ثلاثة","ثلث"]}}.
6. Return ONLY valid JSON, no explanation.

Format:
{{
  "words": [
    {{"original": "word", "fusha": ["f1","f2","f3","f4","f5","f6","f7"]}},
    {{"original": "name", "is_name": true, "letters": ["ن","ا","م","ه"]}}
  ]
}}

Sentence: {sentence}"""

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
        if syn and syn.lower() != "null":
            block += f"\n     synonyms:    {syn[:150]}"
        if desc and desc.lower() != "null":
            block += f"\n     description: {desc[:200]}"
        blocks.append(block)
    options = "\n".join(blocks)

    prompt = f"""You are a sign language dictionary selector.

Full sentence: "{sentence}"
Word to translate: "{original_word}"

Candidates (with category, synonyms, and description of what the sign means):
{options}

Rules:
- Pick the single best ID for "{original_word}" in context of the full sentence.
- USE THE DESCRIPTION and CATEGORY to verify the true meaning.
- REJECT candidates whose description does not match "{original_word}".
- Prefer exact/direct matches over long phrases unless the phrase truly fits.
- Return ONLY valid JSON.

Format: {{"best_id": <number>}}"""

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
# 9) Per-Word Pipeline
# =========================
def search_word(original_word: str, fusha_candidates: list, sentence: str):
    """
    Layer 1: exact match on all candidates
    Layer 2: embeddings (fallback if no exact match)
    Layer 3: DeepSeek judge (if multiple candidates)
    """
    collected = {}  # id → {"id", "word", "source"}

    def add(cid, cword, source):
        if cid and cid not in collected:
            collected[cid] = {"id": cid, "word": cword, "source": source}

    # ── Layer 1: Exact match ────────────────────────────────────
    for f in fusha_candidates:
        cid, cword = exact_search(f)
        if cid:
            add(cid, cword, "exact")

    # Also try exact on original word itself
    cid, cword = exact_search(original_word)
    if cid:
        add(cid, cword, "exact-original")

    # ── Layer 2: Embeddings — only if no exact match found ──────
    if not collected:
        original_clean = normalize(original_word)
        embed_queries  = list(dict.fromkeys(
            [original_word, original_clean] + fusha_candidates
        ))
        for cid, cword, score in embedding_search(embed_queries, top_k=5):
            add(cid, cword, f"embed:{score:.3f}")

    if not collected:
        return None

    candidates_list = list(collected.values())

    # Single candidate → return directly
    if len(candidates_list) == 1:
        return {"id": candidates_list[0]["id"], "word": candidates_list[0]["word"]}

    # ── Layer 3: DeepSeek Judge ─────────────────────────────────
    print(f"    → Judge '{original_word}': {[c['word'] for c in candidates_list[:8]]}")
    best_id = deepseek_judge(original_word, sentence, candidates_list)

    if best_id and best_id in collected:
        return {"id": best_id, "word": collected[best_id]["word"]}

    # Fallback: prefer exact, then first embed
    exact_hits = [c for c in candidates_list if "exact" in c["source"]]
    if exact_hits:
        return {"id": exact_hits[0]["id"], "word": exact_hits[0]["word"]}
    return {"id": candidates_list[0]["id"], "word": candidates_list[0]["word"]}

# =========================
# 10) Full Sentence Pipeline
# =========================
def translate_sentence(sentence: str):
    """
    Returns ([{"id", "word"}, ...], [not_found_words])

    Order:
      1. Phrase-first match on raw sentence (catches "السلام عليكم", "كيف حالك" etc.)
      2. Remaining gaps → DeepSeek splits → per-word pipeline
    """
    print(f"\nTranslating: '{sentence}'")

    tokens    = sentence.split()
    n         = len(tokens)
    phrase_at = phrase_match_spans(sentence)

    results   = []
    not_found = []
    gap_tokens = []

    def flush_gap():
        if not gap_tokens:
            return
        gap_str      = " ".join(gap_tokens)
        word_entries = deepseek_synonyms(gap_str)

        for entry in word_entries:
            original = entry.get("original", "")

            # ── Names → fingerspell ──────────────────────────
            if entry.get("is_name"):
                letters = entry.get("letters", [])
                print(f"  '{original}' → fingerspell: {letters}")
                for letter in letters:
                    # Try letter directly
                    cid = LETTER_IDS.get(letter)
                    if not cid:
                        cid, _ = exact_search(letter)
                    if cid:
                        results.append({"id": cid, "word": id_to_word.get(cid, letter)})
                    else:
                        print(f"    ✗ letter '{letter}' not found")
                continue

            # ── Numbers → direct lookup ──────────────────────
            candidates = entry.get("fusha", [])
            for c in candidates:
                if c in NUMBER_IDS:
                    print(f"  '{original}' → number: {c}")
                    results.append({"id": NUMBER_IDS[c], "word": c})
                    break
            else:
                # ── Normal word pipeline ─────────────────────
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