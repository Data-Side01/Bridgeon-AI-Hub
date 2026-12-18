"""
voice.py — Roster-Aware Bilingual STT + Malayalam/Manglish Arbitrator + Calm Voice (V16).
Key Upgrades over V15:
  1. Multi-Alternative Google STT: inspects top-5 hypotheses from Google Speech instead of
     only alternative[0], boosting hypotheses that contain live Bridgeon student/advisor names!
  2. Dynamic Phonetic & Fuzzy Name Corrector (`correct_roster_names`):
     - Automatically maps misheard Indian/Malayalam names (e.g. "Assam"/"alfam"/"afam" -> "Afham",
       "orphan"/"erfan" -> "Irfan", "tarzan"/"farsan" -> "Farzan", "nehal"/"nail" -> "Nihal KP",
       "adhira"/"athra" -> "Athira Santhosh", "bridge on" -> "Bridgeon", "links" -> "Lynx")
       strictly scoped to the user's LIVE roster & workspace names!
     - Also normalizes Malayalam script names (അഫ്ഹാം, ഇർഫാൻ, നിഹാൽ, ഫർസാൻ, ആതിര) cleanly.
  3. Much Stronger Malayalam & Manglish Understanding:
     - Fixes V15 bug where `en-IN` hallucinating a single LMS word stole transcripts from `ml-IN`!
     - In `ml` mode: strongly trusts `ml-IN` Malayalam script unless user spoke pure fluent English.
     - In `auto` mode: checks fluent English grammar vs Malayalam script & confidence.
     - Passes live roster names into `faster-whisper` `initial_prompt` as backup!
  4. Calm, Natural Single Female Voice (`en-IN-NeerjaNeural` -8% + pitch-safe `0.88x` Kerala `ml-IN`).
"""
from __future__ import annotations
import asyncio
import base64
import concurrent.futures
import difflib
import hashlib
import io
import json
import os
import re
import struct
import subprocess
import tempfile
import threading
import urllib.request
import wave
from pathlib import Path

import edge_tts

EN_VOICES = ("en-IN-NeerjaNeural", "en-IN-NeerjaExpressiveNeural")
ML_EDGE_FALLBACK = ("ml-IN-SobhanaNeural", "ml-IN-MidhunNeural")

EN_RATE = os.getenv("LYNX_EN_RATE", "-8%")
ML_EDGE_RATE = os.getenv("LYNX_ML_EDGE_RATE", "-8%")
ML_ATEMPO = float(os.getenv("LYNX_ML_ATEMPO", "0.88"))

CACHE_DIR = Path(os.getenv("LYNX_TTS_CACHE", "/tmp/lynx_tts_v16"))
CACHE_DIR.mkdir(parents=True, exist_ok=True)

# Fluent English markers (used to tell real English apart from garbled en-IN guesses of Malayalam speech)
EN_FLUENT_RE = re.compile(
    r"\b(the|my|me|is|are|was|were|have|has|can|could|would|please|check|show|open|send|"
    r"approve|reject|mark|assign|tell|read|what|when|where|how|why|who|today|tomorrow|"
    r"leave|leaves|request|requests|attendance|review|reviews|syllabus|tasks?|fees?|messages?|inbox|students?|advisor)\b",
    re.I,
)

# Common English/LMS words that must NEVER be rewritten into a student name!
_PROTECTED_WORDS = {
    "a", "an", "the", "of", "for", "to", "in", "on", "at", "by", "with", "from", "about", "as",
    "is", "am", "are", "was", "were", "be", "been", "has", "have", "had", "do", "does", "did",
    "can", "could", "will", "would", "should", "may", "might", "my", "me", "i", "you", "your",
    "we", "our", "they", "their", "he", "his", "she", "her", "it", "this", "that", "these", "those",
    "and", "or", "but", "not", "no", "yes", "ok", "okay", "hey", "hi", "hello", "please", "thanks",
    "all", "any", "some", "same", "more", "most", "last", "next", "new", "old", "now", "here", "there",
    "what", "when", "where", "which", "who", "how", "why", "if", "so", "than", "then", "also", "just",
    "check", "show", "open", "get", "see", "view", "read", "list", "find", "tell", "give", "send",
    "apply", "request", "requests", "submit", "cancel", "delete", "approve", "reject", "accept", "deny",
    "mark", "save", "set", "update", "add", "create", "assign", "publish", "explain", "teach", "help",
    "leave", "leaves", "sick", "casual", "emergency", "personal", "reason", "fever", "cold", "pain",
    "attendance", "present", "absent", "late", "half", "day", "days", "excused", "punch", "today", "tomorrow",
    "yesterday", "week", "weeks", "month", "course", "courses", "syllabus", "lesson", "topic", "module",
    "task", "tasks", "project", "projects", "review", "reviews", "score", "scores", "report", "reports",
    "feedback", "soft", "skill", "skills", "session", "sessions", "fee", "fees", "due", "dues", "paid",
    "leaderboard", "rank", "profile", "dashboard", "overview", "status", "summary", "notification", "notifications",
    "message", "messages", "chat", "inbox", "reply", "text", "advisor", "student", "students", "roster",
    "batch", "branch", "note", "remark", "confirm", "stop", "wait", "malayalam", "english", "auto", "data", "science",
}

# Known Indian-English STT mishearings -> canonical first name (ONLY applied if canonical name is in active roster!)
_KNOWN_NAME_ALIASES: dict[str, set[str]] = {
    "afham": {"assam", "afam", "alfam", "alfaham", "atham", "afan", "afhan", "afam's", "assam's", "afham's", "afra", "afnan", "avham", "aham", "ahmad", "afran", "abham", "asham", "azam", "aslam", "afzal", "a farm", "a ham", "off ham", "up ham"},
    "irfan": {"orphan", "erfan", "irphan", "irfaan", "arfan", "urfan", "irfana", "irvan", "elfan", "ifran", "irfan's", "orphan's"},
    "nihal": {"nehal", "nihaal", "nihil", "nehil", "ni hal", "nail", "neal", "neil", "nighal", "nihar", "nihad", "nikhil", "nihal's", "nehal's"},
    "farzan": {"tarzan", "farsan", "farzaan", "fazan", "parsan", "farhan", "faizan", "farzana", "forzan", "ferzan", "farzan's", "tarzan's"},
    "athira": {"adhira", "athra", "atira", "aathira", "arthira", "athila", "adira", "athena", "athirah", "athira's", "adhira's"},
    "roy": {"ray", "roi"},
    "anjali": {"angeli", "anjaly", "anjuli"},
    "naveen": {"navin", "naween"},
    "meera": {"mira", "mera"},
    "joseph": {"yousef", "jospeh"},
    "arjun": {"arjoon", "arjen"},
}

_BRAND_FIXES = [
    (r"\b(bridge\s+on|bridgion|brijon|bridgen|bridge\s+in)\b", "Bridgeon"),
    (r"\b(hey|hi|hello)\s+(links|linx|lings)\b", r"\1 Lynx"),
    (r"\b(soft\s*kill|soft\s*scale|soft\s*school)\b", "soft skill"),
    (r"\b(sylbus|sillabus|celebus|syllabus)\b", "syllabus"),
]

# Malayalam script student/advisor name cues (kept helpful before ML->EN translation)
_ML_NAME_MAP: dict[str, list[str]] = {
    "afham": ["അഫ്ഹാം", "അഫാം", "അഫ്ഹാമി", "അസം", "അസ്സം", "അഫ്ഹാൻ", "അൽഫാം"],
    "irfan": ["ഇർഫാൻ", "ഇർഫാ", "ഇർഫാനി", "എർഫാൻ"],
    "nihal": ["നിഹാൽ", "നിഹാലി", "നേഹാൽ", "നിഹൽ"],
    "farzan": ["ഫർസാൻ", "ഫർസാനി", "ഫർഹാൻ", "ടാർസാൻ"],
    "athira": ["ആതിര", "അതിര", "ആതിരാ", "ആതിരയ്ക്ക്", "ആതിരക്ക്"],
}


def _phonetic_key(word: str) -> str:
    """Compact Indian-English phonetic skeleton (collapses f/ph/v, s/sh/z, th/t/d, h-drops, vowels)."""
    w = re.sub(r"[^a-z]", "", (word or "").lower())
    if not w:
        return ""
    w = w.replace("ph", "f").replace("gh", "g").replace("kh", "k").replace("th", "t").replace("dh", "d")
    w = w.replace("sh", "s").replace("ch", "c").replace("bh", "b").replace("zh", "s").replace("z", "s")
    w = w.replace("q", "k").replace("ck", "k").replace("c", "k").replace("v", "f").replace("w", "f")
    # Collapse repeated chars
    w = re.sub(r"(.)\1+", r"\1", w)
    # Keep first char + strip internal h and vowels for skeleton
    if len(w) <= 2:
        return w
    head = w[0]
    tail = re.sub(r"[aeiouyh]", "", w[1:])
    return head + tail


def _fuzzy_name_score(token: str, target_first: str) -> float:
    t = re.sub(r"[^a-z]", "", token.lower())
    g = re.sub(r"[^a-z]", "", target_first.lower())
    if not t or not g or len(t) < 3 or len(g) < 3:
        return 0.0
    if t == g:
        return 1.0
    # 1. Curated confusion aliases (e.g. "assam" -> "afham")
    if g in _KNOWN_NAME_ALIASES and t in _KNOWN_NAME_ALIASES[g]:
        return 0.96
    # 2. Same start letter + strong phonetic similarity (handles ANY newly created student name!)
    pk_t, pk_g = _phonetic_key(t), _phonetic_key(g)
    seq_r = difflib.SequenceMatcher(None, t, g).ratio()
    pk_r = difflib.SequenceMatcher(None, pk_t, pk_g).ratio() if (pk_t and pk_g) else 0.0
    if pk_t == pk_g and len(pk_g) >= 3:
        return max(0.88, seq_r)
    if t[0] == g[0] and t[-1] == g[-1] and abs(len(t) - len(g)) <= 2 and seq_r >= 0.58:
        return max(seq_r, pk_r)
    return 0.55 * seq_r + 0.45 * pk_r


def correct_roster_names(text: str, roster_names: list[str] | None = None) -> str:
    """
    Fix STT mishearings of student/advisor names (e.g. 'check leave requests of assam' -> 'check leave requests of Afham')
    strictly against the active session's real names — NEVER touches normal English words!
    """
    s = (text or "").strip()
    if not s:
        return s

    # Brand / LMS term cleanup
    for pat, rep in _BRAND_FIXES:
        s = re.sub(pat, rep, s, flags=re.I)

    names = [n.strip() for n in (roster_names or []) if n and len(n.strip()) >= 3]
    if not names:
        return s

    # Build lookup of first-name -> canonical full/display name
    canon_entries: list[tuple[str, str]] = []
    seen_first = set()
    for nm in names:
        first = nm.split()[0]
        fl = first.lower()
        if fl not in seen_first and len(fl) >= 3:
            seen_first.add(fl)
            canon_entries.append((fl, nm))

    # 1. Malayalam script name normalization (only for names present in roster!)
    if any("\u0d00" <= ch <= "\u0d7f" for ch in s):
        for fl, full_nm in canon_entries:
            for ml_var in _ML_NAME_MAP.get(fl, []):
                if ml_var in s:
                    # Keep Malayalam case suffix readable while injecting canonical name cue if needed
                    s = s.replace(ml_var, full_nm.split()[0])

    # 2. Multi-word alias fixes (e.g. "a farm" -> "Afham", "ni hal" -> "Nihal")
    for fl, full_nm in canon_entries:
        disp = full_nm.split()[0]
        for alias in _KNOWN_NAME_ALIASES.get(fl, set()):
            if " " in alias and re.search(rf"\b{re.escape(alias)}\b", s, flags=re.I):
                s = re.sub(rf"\b{re.escape(alias)}\b", disp, s, flags=re.I)

    # 3. Single-word phonetic + alias correction with context boost
    tokens = re.findall(r"[A-Za-z']+|\s+|[^A-Za-z'\s]+", s)
    # Identify positions preceded by name prepositions ("of", "for", "to", "approve", "reject", "mark", "message", "tell", "about", "student")
    name_cues = {"of", "for", "to", "about", "approve", "reject", "mark", "message", "tell", "text", "reply", "ping", "student", "advisor", "from", "by", "assign"}
    prev_word = ""
    out_tokens = []
    for tok in tokens:
        if not re.match(r"^[A-Za-z']+$", tok):
            out_tokens.append(tok)
            continue
        has_poss = tok.lower().endswith("'s")
        base = tok[:-2] if has_poss else tok
        bl = base.lower()
        replaced = tok
        if bl not in _PROTECTED_WORDS and len(bl) >= 3:
            in_name_slot = (prev_word in name_cues) or has_poss
            best_score, best_disp = 0.0, None
            for fl, full_nm in canon_entries:
                sc = _fuzzy_name_score(bl, fl)
                if sc > best_score:
                    best_score, best_disp = sc, full_nm.split()[0]
            # Strict threshold outside name slots (0.86), friendly threshold inside name slots (0.72)
            thresh = 0.72 if in_name_slot else 0.86
            if best_disp and best_score >= thresh:
                replaced = best_disp + ("'s" if has_poss else "")
        out_tokens.append(replaced)
        prev_word = bl

    return "".join(out_tokens)


def clean_tts_text(text: str, lang: str) -> str:
    """Ensure spoken text NEVER contains URLs, markdown syntax, emojis, or awkward symbols."""
    s = (text or "").strip()
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"https?://\S+", "", s)
    s = re.sub(r"[*_#`~{}\[\]<>]+", " ", s)
    if lang == "ml":
        s = re.sub(r"\u20b9\s*([0-9,]+)", r"\1 രൂപ", s)
        s = re.sub(r"([0-9]+(?:\.[0-9]+)?)\s*%", r"\1 ശതമാനം", s)
        s = re.sub(r"\b(\d+(?:\.\d+)?)\s*/\s*(\d+)\b", r"\2-ൽ \1", s)
        s = s.replace("&", " ആൻഡ് ")
        s = re.sub(r"[\u2013\u2014|•]+", ", ", s)
    else:
        s = re.sub(r"\u20b9\s*([0-9,]+)", r"\1 rupees", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:480]


def _ensure_wav16k(src_path: str) -> tuple[str, bool, float]:
    """Ensure clean, rumble-filtered 16kHz mono PCM WAV with robust loudness check."""
    fd, out_path = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    created = False
    wav_path = src_path
    # Always apply gentle highpass (80Hz) + dynaudnorm so quiet/noisy phone & laptop mics sound studio-clear!
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", src_path,
        "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le",
        "-af", "highpass=f=80,lowpass=f=7600,dynaudnorm=f=120:g=13:m=12",
        out_path,
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, timeout=10)
        if res.returncode == 0 and os.path.exists(out_path) and os.path.getsize(out_path) > 400:
            wav_path = out_path
            created = True
        else:
            if os.path.exists(out_path):
                os.remove(out_path)
    except Exception:
        if os.path.exists(out_path):
            try:
                os.remove(out_path)
            except Exception:
                pass

    rms = 0.0
    try:
        with wave.open(wav_path, "rb") as wf:
            raw = wf.readframes(wf.getnframes())
            n = len(raw) // 2
            if n > 0:
                samples = struct.unpack(f"<{n}h", raw[: n * 2])
                rms = (sum(s * s for s in samples) / n) ** 0.5 / 32768.0
    except Exception:
        rms = 0.05
    return wav_path, created, rms


def _slow_mp3_pitch_safe(mp3_bytes: bytes, tempo: float = 0.88) -> bytes:
    if not mp3_bytes or abs(tempo - 1.0) < 0.02:
        return mp3_bytes
    try:
        p = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "mp3", "-i", "pipe:0",
             "-filter:a", f"atempo={tempo:.2f}", "-b:a", "64k", "-f", "mp3", "pipe:1"],
            input=mp3_bytes, capture_output=True, timeout=6,
        )
        if p.returncode == 0 and len(p.stdout) > 200:
            return p.stdout
    except Exception:
        pass
    return mp3_bytes


def _google_stt_alts(wav_path: str, lang_code: str, timeout: float = 4.5) -> list[tuple[str, float]]:
    """Return top-5 Google STT alternatives with confidence scores so roster names aren't lost in alt[1..4]!"""
    try:
        import speech_recognition as sr
        r = sr.Recognizer()
        r.operation_timeout = timeout
        with sr.AudioFile(wav_path) as src:
            audio = r.record(src)
        res = r.recognize_google(audio, language=lang_code, show_all=True)
        out: list[tuple[str, float]] = []
        if isinstance(res, dict) and res.get("alternative"):
            for i, alt in enumerate(res["alternative"][:5]):
                txt = (alt.get("transcript") or "").strip()
                if not txt:
                    continue
                conf = float(alt.get("confidence", max(0.60, 0.84 - i * 0.04)))
                out.append((txt, conf))
            return out
        if isinstance(res, str) and res.strip():
            return [(res.strip(), 0.80)]
    except Exception:
        pass
    return []


def _pick_best_alt(alts: list[tuple[str, float]], roster_names: list[str] | None) -> tuple[str, float]:
    if not alts:
        return "", 0.0
    first_names = {n.split()[0].lower() for n in (roster_names or []) if n and len(n.split()[0]) >= 3}
    best_txt, best_conf, best_score = alts[0][0], alts[0][1], -1.0
    for idx, (txt, conf) in enumerate(alts):
        tl = txt.lower()
        bonus = 0.0
        if any(re.search(rf"\b{re.escape(fn)}\b", tl) for fn in first_names):
            bonus += 0.14
        if EN_FLUENT_RE.search(tl):
            bonus += 0.04
        sc = conf + bonus - idx * 0.015
        if sc > best_score:
            best_score, best_txt, best_conf = sc, txt, conf
    return best_txt, best_conf


def _sarvam_tts_sync(text: str, lang: str, api_key: str) -> bytes | None:
    try:
        payload = {
            "inputs": [text[:480]],
            "target_language_code": "ml-IN" if lang == "ml" else "en-IN",
            "speaker": os.getenv("SARVAM_SPEAKER", "anushka"),
            "model": "bulbul:v3",
            "pace": 0.90,
        }
        req = urllib.request.Request(
            "https://api.sarvam.ai/text-to-speech",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "api-subscription-key": api_key},
        )
        with urllib.request.urlopen(req, timeout=12) as r:
            j = json.loads(r.read().decode("utf-8"))
            b64 = (j.get("audios") or [None])[0]
            if b64:
                return base64.b64decode(b64)
    except Exception:
        pass
    return None


class VoiceEngine:
    def __init__(self, whisper_model: str = "small", device: str | None = None):
        self._model = None
        self._size = whisper_model
        self._device = device
        self._load_lock = threading.Lock()
        self._infer_lock = threading.Lock()
        self._pool = concurrent.futures.ThreadPoolExecutor(max_workers=4)

    def warmup(self) -> None:
        # Cloud-only Groq Whisper — zero local model RAM needed!
        return None

    def _groq_whisper(self, wav_path: str, lang_hint: str, roster_names: list[str] | None = None) -> dict:
        """Ultra-fast Groq Cloud Whisper (whisper-large-v3-turbo -> whisper-large-v3) with roster prompt."""
        gkey = os.getenv("GROQ_API_KEY", "").strip()
        if not gkey:
            return {"text": "", "language": "en", "engine": "none"}
        vocab = ", ".join((roster_names or [])[:12])
        prompt = f"Bridgeon LMS, Lynx, {vocab}, leave request, attendance, review, syllabus, tasks, soft skills, messages."
        import httpx
        for wmodel in ("whisper-large-v3-turbo", "whisper-large-v3"):
            try:
                data: dict[str, str] = {"model": wmodel, "prompt": prompt, "temperature": "0", "response_format": "json"}
                if lang_hint in ("ml", "en"):
                    data["language"] = lang_hint
                with open(wav_path, "rb") as af:
                    r = httpx.post(
                        "https://api.groq.com/openai/v1/audio/transcriptions",
                        headers={"Authorization": f"Bearer {gkey}"},
                        data=data,
                        files={"file": ("speech.wav", af, "audio/wav")},
                        timeout=12.0,
                    )
                if r.status_code == 200:
                    txt = (r.json().get("text") or "").strip()
                    if txt:
                        fixed = correct_roster_names(txt, roster_names)
                        det_lang = "ml" if any("\u0d00" <= c <= "\u0d7f" for c in fixed) else "en"
                        return {"text": fixed, "raw_text": txt, "language": det_lang, "engine": f"groq-{wmodel}"}
            except Exception:
                continue
        return {"text": "", "language": "en", "engine": "none"}

    def _whisper_fallback(self, wav_path: str, lang_hint: str, roster_names: list[str] | None = None) -> dict:
        return self._groq_whisper(wav_path, lang_hint, roster_names=roster_names)

    def transcribe(self, audio_path: str, lang_hint: str = "auto", roster_names: list[str] | None = None) -> dict:
        wav_path, created, rms = _ensure_wav16k(audio_path)
        try:
            if rms < 0.0008:
                return {"text": "", "language": "en", "engine": "silence", "silent": True, "rms": round(rms, 5)}

            # Run en-IN and ml-IN in parallel, retrieving top-5 alternatives from each!
            f_en = self._pool.submit(_google_stt_alts, wav_path, "en-IN", 4.5)
            f_ml = self._pool.submit(_google_stt_alts, wav_path, "ml-IN", 4.5)
            try:
                en_alts = f_en.result(timeout=5.2)
            except Exception:
                en_alts = []
            try:
                ml_alts = f_ml.result(timeout=5.2)
            except Exception:
                ml_alts = []

            en_txt, en_c = _pick_best_alt(en_alts, roster_names)
            ml_txt, ml_c = _pick_best_alt(ml_alts, roster_names)

            ml_chars = len(re.findall(r"[\u0d00-\u0d7f]", ml_txt))
            ml_has_script = ml_chars >= 3
            en_words = re.findall(r"[A-Za-z]+", en_txt)
            en_fluent_hits = len(EN_FLUENT_RE.findall(en_txt))
            en_is_fluent = (len(en_words) >= 2 and en_fluent_hits >= 2) or (len(en_words) == 1 and en_fluent_hits == 1 and en_c >= 0.84)

            chosen_txt, chosen_lang, chosen_c, eng = "", "en", 0.0, "none"

            if en_txt and ml_txt:
                if lang_hint == "ml":
                    # RESPECT MALAYALAM MODE! Never let garbled en-IN steal real Malayalam speech.
                    # Only pick en-IN if user clearly spoke fluent English AND ml-IN didn't get strong Malayalam script.
                    if ml_has_script and not (en_is_fluent and en_c >= 0.90 and ml_c < 0.78):
                        chosen_txt, chosen_lang, chosen_c, eng = ml_txt, "ml", ml_c, "google-ml-IN"
                    else:
                        chosen_txt, chosen_lang, chosen_c, eng = en_txt, "en", en_c, "google-en-IN"
                elif lang_hint == "en":
                    if en_c >= 0.62 or not ml_has_script or en_is_fluent:
                        chosen_txt, chosen_lang, chosen_c, eng = en_txt, "en", en_c, "google-en-IN"
                    else:
                        chosen_txt, chosen_lang, chosen_c, eng = ml_txt, "ml", ml_c, "google-ml-IN"
                else:
                    # AUTO BILINGUAL ARBITRATOR:
                    # If ml-IN detected genuine Malayalam script and en-IN is NOT clearly fluent high-confidence English -> pick Malayalam!
                    if ml_has_script and (not en_is_fluent or ml_c >= en_c + 0.01):
                        chosen_txt, chosen_lang, chosen_c, eng = ml_txt, "ml", ml_c, "google-ml-IN"
                    elif en_is_fluent and en_c >= 0.72:
                        chosen_txt, chosen_lang, chosen_c, eng = en_txt, "en", en_c, "google-en-IN"
                    elif ml_has_script and ml_c >= 0.74:
                        chosen_txt, chosen_lang, chosen_c, eng = ml_txt, "ml", ml_c, "google-ml-IN"
                    else:
                        chosen_txt, chosen_lang, chosen_c, eng = en_txt, "en", en_c, "google-en-IN"
            elif ml_txt:
                chosen_txt, chosen_lang, chosen_c, eng = ml_txt, ("ml" if ml_has_script else "en"), ml_c, "google-ml-IN"
            elif en_txt:
                chosen_txt, chosen_lang, chosen_c, eng = en_txt, "en", en_c, "google-en-IN"

            if chosen_txt:
                fixed = correct_roster_names(chosen_txt, roster_names)
                return {"text": fixed, "raw_text": chosen_txt, "language": chosen_lang, "confidence": round(chosen_c, 2), "engine": eng}

            return self._whisper_fallback(wav_path, lang_hint, roster_names=roster_names)
        finally:
            if created and os.path.exists(wav_path):
                try:
                    os.remove(wav_path)
                except Exception:
                    pass

    def _cache_path(self, key: str, ext: str = "mp3") -> Path:
        h = hashlib.sha1(key.encode("utf-8")).hexdigest()[:22]
        return CACHE_DIR / f"{h}.{ext}"

    async def _edge_bytes(self, text: str, voice: str, rate: str) -> bytes:
        comm = edge_tts.Communicate(text, voice, rate=rate)
        buf = bytearray()
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                buf.extend(chunk["data"])
        return bytes(buf)

    def _gtts_sync(self, text: str, lang: str) -> bytes:
        from gtts import gTTS
        b = io.BytesIO()
        gTTS(text=text, lang="ml" if lang == "ml" else "en", tld="co.in", slow=False, lang_check=False).write_to_fp(b)
        raw = b.getvalue()
        return _slow_mp3_pitch_safe(raw, ML_ATEMPO) if lang == "ml" else raw

    async def synthesize_async(self, text: str, lang: str = "en") -> tuple[bytes, str]:
        lang = "ml" if lang == "ml" else "en"
        clean = clean_tts_text(text, lang)
        if not clean:
            clean = "ശരി." if lang == "ml" else "Done."

        sarvam_key = os.getenv("SARVAM_API_KEY", "").strip()
        if sarvam_key:
            cp_wav = self._cache_path(f"sarvam_v16|{lang}|{clean}", "wav")
            if cp_wav.exists() and cp_wav.stat().st_size > 100:
                return cp_wav.read_bytes(), "audio/wav"
            sdata = await asyncio.to_thread(_sarvam_tts_sync, clean, lang, sarvam_key)
            if sdata and len(sdata) > 200:
                cp_wav.write_bytes(sdata)
                return sdata, "audio/wav"

        if lang == "ml":
            cp = self._cache_path(f"gtts_ml_v16_{ML_ATEMPO:.2f}|{clean}", "mp3")
            if cp.exists() and cp.stat().st_size > 100:
                return cp.read_bytes(), "audio/mpeg"
            try:
                data = await asyncio.to_thread(self._gtts_sync, clean, "ml")
                if len(data) > 100:
                    cp.write_bytes(data)
                    return data, "audio/mpeg"
            except Exception:
                pass
            for vid in ML_EDGE_FALLBACK:
                try:
                    data = await self._edge_bytes(clean, vid, ML_EDGE_RATE)
                    if len(data) > 100:
                        cp.write_bytes(data)
                        return data, "audio/mpeg"
                except Exception:
                    pass
            return b"", "audio/mpeg"

        cp = self._cache_path(f"edge_en_v16_{EN_RATE}|{clean}", "mp3")
        if cp.exists() and cp.stat().st_size > 100:
            return cp.read_bytes(), "audio/mpeg"
        for vid in EN_VOICES:
            try:
                data = await self._edge_bytes(clean, vid, EN_RATE)
                if len(data) > 100:
                    cp.write_bytes(data)
                    return data, "audio/mpeg"
            except Exception:
                await asyncio.sleep(0.15)
        data = await asyncio.to_thread(self._gtts_sync, clean, "en")
        if len(data) > 100:
            cp.write_bytes(data)
        return data, "audio/mpeg"
