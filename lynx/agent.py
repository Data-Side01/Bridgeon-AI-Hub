"""
agent.py — Dual-Role (Student + Advisor) Intelligent Voice Agent for Bridgeon LMS V15
(https://juv08.aiccloud.online/).

Features:
  - Role-specific System Prompts, Dynamic Tool Pruning (0-4 tools), and Instant Fast-Paths (<0.4s)
  - Student Mode: Dashboard, Profile, Attendance, Structured Multi-Day Leave Request (editable),
    Cancel Leave, 1-to-1 Advisor Messaging (read + send), 10-Week x 7-Day Syllabus + Complete Lesson/Week,
    Tasks Kanban + Submit, 4-Dimension Reviews + Subject Reviewer, Feedback, Soft Skills, Leaderboard, Fees, Notifications.
  - Advisor Mode: Advisor Dashboard & Live Presence, Assigned Student Roster + Create Student,
    Advisor Inbox & Per-Student 1-to-1 Messaging, Leave Approval Queue (Approve/Reject + editable note),
    Mark Attendance, Assign/Review Tasks, Publish 4-Dimension Reviews (6 Subject Reviewers),
    Assign Feedback, Schedule Soft-Skills Sessions, Add Fee Records, Notifications.
  - Visual Concept Explainers + Instant Malabar Malayalam Small-Talk + GPU FlashAttn + Optional Groq Turbo!
"""
from __future__ import annotations
import calendar
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta
from typing import Any

from voice import correct_roster_names, _fuzzy_name_score
from bridgeon import (
    ATTENDANCE_STATUSES,
    IST,
    LEAVE_TYPES,
    REVIEWERS,
    BridgeonAuthError,
    BridgeonClient,
    BridgeonError,
)

MAX_HISTORY = 6
MAX_TOOL_ROUNDS = 2

LANG_COMMANDS = [
    ("ml", r"reply in malayalam|speak in malayalam|talk in malayalam|switch to malayalam|"
           r"malayalam please|malayalathil|malayalam il|parayoo malayalathil|speak malayalam|"
           r"മലയാളത്തിൽ|മലയാളം പറ"),
    ("en", r"reply in english|speak in english|talk in english|switch to english|"
           r"english please|englishil|english il|parayoo englishil|speak english|"
           r"ഇംഗ്ലീഷിൽ|ഇംഗ്ലീഷ് പറ"),
    ("auto", r"reply in auto|auto language|both languages|രണ്ട് ഭാഷ"),
]

MANGLISH_HINTS = re.compile(
    r"\b(enikku|enik|ente|ethra|eppo|eppol|entha|enthu|evide|baaki|baki|und|undo|venam|"
    r"naale|nale|innu|innale|parayoo|parayu|njan|ningal|cheyyam|aano|alle|kitti|kittum|"
    r"aanu|ariyaam|sugham|sugam|sukham|machane|eda|mone|macha|sherikkum|kuzhappam|nanni|athe|venda|kaanikkoo|kanikku)\b",
    re.I,
)

GREETING_RE = re.compile(
    r"^(hi+|hello+|hey+|hlo+|yo+|hai+|heyy+|hey lynx|hi lynx|hello lynx|lynx|"
    r"good morning|good afternoon|good evening|namaskaram|namaste|salaam|assalamu ?alaikum|"
    r"hey bro|hi bro|hello bro|hey buddy|machane|eda|hello testing|testing|mic check|"
    r"ഹായ്|ഹലോ|നമസ്കാരം|ലിങ്ക്സ്)[!?.\s,]*$",
    re.I,
)

FAREWELL_RE = re.compile(
    r"^(bye+|goodbye|good bye|good night|goodnight|see you|see ya|catch you later|take care|tata|cya|talk later|"
    r"ok bye|okay bye|sheri bye|poyittu varam|ബൈ|ഗുഡ് നൈറ്റ്|ശരി ബൈ)[!?.\s,]*$",
    re.I,
)

NORMAL_CHAT_RE = re.compile(
    r"^(i'?m (good|fine|great|okay|ok|doing good|doing great|doing well|alright)|"
    r"all good|doing good|doing great|not bad|same here|me too|good to hear|glad to hear|"
    r"nice job|good job|well done|you'?re (awesome|great|good|helpful|the best|cool|smart)|"
    r"that'?s (great|awesome|cool|nice|helpful|fine|good)|got it|understood|makes sense|sounds good|"
    r"haha+|hehe+|lol|lmao|sorry|my bad|no problem|no worries|welcome|you'?re welcome|"
    r"enikku sugham( aanu)?|sugham( aanu)?|kuzhappamilla|adipoli|super|kollam|"
    r"എനിക്ക് സുഖമാണ്|സുഖമാണ്|കുഴപ്പമില്ല|അടിപൊളി|കൊള്ളാം|സൂപ്പർ)[!?.\s,]*$",
    re.I,
)

# Bridgeon LMS + Bridgeon Course Curriculum Scope Keywords
BRIDGEON_LMS_SCOPE_RE = re.compile(
    r"\b(bridgeon|lms|portal|workspace|lynx|dashboard|overview|summary|status|profile|details|info|account|"
    r"attendance|present|absent|late|half ?day|excused|unexcused|punch|check ?in|check ?out|campus|presence|"
    r"leave|leaves|sick|casual|emergency|personal|approve|approval|reject|cancel|withdraw|pending|request|"
    r"task|tasks|assignment|assignments|project|projects|capstone|kanban|submit|submission|repo|repository|"
    r"review|reviews|score|scores|marks?|grade|report|reports|reviewer|technical|discipline|performance|"
    r"feedback|reflection|reflections|self[- ]?assessment|"
    r"soft[- ]?skills?|session|sessions|trainer|etiquette|presentation|communication|teamwork|interview|career|resume|cv|"
    r"morning|speech|quote|talk|whatsapp|stand[- ]?up|"
    r"leaderboard|rank|ranking|points|position|batch|branch|kakkanchery|"
    r"fees?|dues?|instalments?|installments?|balance|payment|receipt|receipts|fine|ledger|"
    r"notifications?|alerts?|announcements?|unread|"
    r"messages?|chat|inbox|conversation|thread|reply|text|ping|dm|"
    r"advisor|mentor|student|students|learner|learners|roster|directory|"
    r"course|courses|syllabus|curriculum|module|modules|lesson|lessons|topic|topics|week|weeks|day|days|unlock|finish|complete|"
    r"hours?|breaks?|brakes?|shift|tracking|scheduled?|upcoming|remaining|time left|study|minutes|today|next week|assign|reassign|progress|academic|"
    r"github|linkedin|leetcode|password|settings|login|logout)\b|"
    r"ബ്രിഡ്ജോൺ|അറ്റൻഡൻസ്|ഹാജർ|ലീവ്|റിവ്യൂ|ടാസ്ക്|സിലബസ്|കോഴ്സ്|ഫീസ്|മെസ്സേജ്|പ്രൊഫൈൽ|റാങ്ക്|ഫീഡ്ബാക്ക്|നോട്ടിഫിക്കേഷൻ|സോഫ്റ്റ്|സ്റ്റുഡന്റ്",
    re.I,
)

# Bridgeon Bootcamp Technical Curriculum Topics (Foundation + Data Science AI/ML 2.0 + Data Science)
BRIDGEON_CURRICULUM_RE = re.compile(
    r"\b(python|pandas|numpy|matplotlib|seaborn|scipy|scikit|sklearn|fastapi|flask|django|"
    r"sql|mysql|postgres|postgresql|sqlite|query|joins?|database|dbms|power ?bi|power ?query|dax|tableau|excel|"
    r"html|css|bootstrap|tailwind|javascript|js|dom|async|await|fetch|react|node|frontend|backend|fullstack|web dev|responsive|"
    r"git|commit|branch|merge|pull request|api|rest|http|json|endpoint|deploy|deployment|docker|netlify|"
    r"data science|data analytics?|machine learning|deep learning|ai|ml|nlp|llm|neural network|cnn|rnn|transformer|"
    r"supervised|unsupervised|clustering|k-?means|elbow method|dbscan|hierarchical|dendrogram|pca|dimensionality|"
    r"regression|linear regression|logistic regression|classification|decision tree|random forest|xgboost|svm|knn|naive bayes|"
    r"shap|explainability|anomaly detection|isolation forest|local outlier|time series|arima|forecasting|"
    r"eda|exploratory|data cleaning|missing values?|feature engineering|normalization|standardization|overfitting|underfitting|"
    r"cross[- ]?validation|confusion matrix|precision|recall|f1|roc|auc|silhouette|gradient descent|loss function|regularization|"
    r"statistics|probability|hypothesis|p-?value|variance|standard deviation|distribution|bayes|matrix|vector|eigenvalue|calculus|"
    r"algorithm|data structure|array|list|dict|dictionary|tuple|set|loop|function|class|oop|recursion|sorting|coding|code|debug|error|exception)\b",
    re.I,
)

# Short natural follow-up phrases allowed ONLY when an active Bridgeon conversation is already underway
FOLLOWUP_RE = re.compile(
    r"^(explain (more|again|simply|that|it|in detail)|tell me more|more details?|what else|anything else|"
    r"give (me )?(an )?example|why\??|how\??|how (do i|can i|to) (improve|fix|do) (it|that|this)\??|"
    r"and (yesterday|today|tomorrow|last week|this week)\??|what about (yesterday|today|tomorrow|last week|this week|him|her|them)\??|"
    r"repeat( that)?|say that again|show more|next one|continue)$",
    re.I,
)


HOW_ARE_YOU_RE = re.compile(
    r"(how are you|how r u|how's it going|how are u|you good|are you okay|what'?s up|wassup|"
    r"sugham ?aano|sugam ?aano|sukham ?aano|anakk|ninakk|engane ?und|entha vishesham|enthokke ?und|set ?aano|"
    r"സുഖമാണോ|സുഖം ആണോ|അനക്ക് സുഖ|നിനക്ക് സുഖ|എങ്ങനെയുണ്ട്|എന്തൊക്കെയുണ്ട്|എന്താ വിശേഷം|സെറ്റാണോ)",
    re.I,
)

CAPABILITIES_RE = re.compile(
    r"(what can you do|how can you help|your features|commands|"
    r"എന്തൊക്കെ ചെയ്യാൻ പറ്റും|എന്താ ചെയ്യാൻ പറ്റുക)",
    re.I,
)

IDENTITY_RE = re.compile(
    r"(who are you|what is your name|what's your name|your name|tell me about yourself|"
    r"nee aara|ningal aara|peru entha|നീ ആരാ|നിങ്ങളുടെ പേര്|പേര് എന്താ)",
    re.I,
)

THANKS_RE = re.compile(
    r"^(thanks|thank you|thx|ok thanks|okay thanks|awesome|great|nice|cool|ok|okay|sheri|nanni|"
    r"നന്ദി|ശരി)[!?.\s]*$",
    re.I,
)

CHECKIN_RE = re.compile(
    r"(can you (hear|understand) me|do you understand|are you (there|listening|working)|"
    r"manassilavunnundo|manasilavunnundo|kelkkunnundo|kelkunnundo|"
    r"മനസ്സിലാവുന്നുണ്ടോ|മനസിലാവുന്നുണ്ടോ|കേൾക്കുന്നുണ്ടോ|പറയുന്നത് മനസ്സിലാ)",
    re.I,
)

CONFIRM_RE = re.compile(
    r"^(yes|yeah|yep|confirm|submit|do it|go ahead|proceed|yes confirm|yes submit|submit it|ok do it|sure|send it|approve it|"
    r"athe|sheri cheyyoo|cheyyoo|അതെ|ശരി|സബ്മിറ്റ്)[!?.\s]*$",
    re.I,
)

CANCEL_RE = re.compile(
    r"^(no|nope|cancel|stop|abort|don't|dont|nevermind|never mind|venda|വേണ്ട|ക്യാൻസൽ)[!?.\s]*$",
    re.I,
)

COMPLEX_RE = re.compile(
    r"\b(explain|teach|how does|what is|why|compare|difference|recommend|advice|improve|help me understand|formula|code|example|publish|create student|create course|create session|add fee|review task|submit task)\b|(?:assign|schedule|reschedule).{0,25}review|(?:send|assign|schedule|give|remind|book|create|add|set).{0,35}(?:morning|speech|quote|tech\s*news)",
    re.I,
)

LEAVE_REQ_RE = re.compile(
    r"\b(send|apply|request|submit|take|need|want|book|file|put|give)\b.{0,30}\bleave\b|"
    r"\bleave\s+(request|application)\b|\b(sick|casual|emergency|personal)\s+leave\b",
    re.I,
)
LEAVE_CANCEL_RE = re.compile(r"\b(cancel|delete|remove|withdraw)\b.{0,24}\bleave\b", re.I)
LEAVE_DECIDE_RE = re.compile(r"\b(approve|accept|reject|decline|deny)\b.{0,35}\bleave\b", re.I)
SEND_MSG_RE = re.compile(
    r"\b(send\s+(?:a\s+)?message|message|text|tell|reply|dm|ping|chat)\b\s+(?:to\s+)?",
    re.I,
)
MARK_ATT_RE = re.compile(
    r"\b(mark|record|set|save|update)\b.{0,35}\b(present|absent|late|half ?day|excused|unexcused)\b",
    re.I,
)
ASSIGN_TASK_RE = re.compile(
    r"\b(assign|create|give|add)\b.{0,25}\b(task|assignment|project)\b",
    re.I,
)



STALL_PROMISE_RE = re.compile(
    r"\b(please wait|one moment|just a moment|just a second|hold on|hang on|let me check|"
    r"i'?ll check|i will check|checking now|looking up|fetching|retrieving|bear with me|give me a moment)\b",
    re.I,
)

_ML_LMS_CUES = [
    ("ലീവ് റിക്വസ്റ്റ്", "leave request"),
    ("ലീവ് അപേക്ഷ", "leave request"),
    ("ലീവ്", "leave"),
    ("അറ്റൻഡൻസ്", "attendance"),
    ("ഹാജർ", "attendance"),
    ("റിവ്യൂ", "review"),
    ("മെസ്സേജ്", "message"),
    ("സിലബസ്", "syllabus"),
    ("ടാസ്ക്", "task"),
    ("ഫീസ്", "fees"),
    ("അപ്രൂവ്", "approve"),
    ("അംഗീകരിക്കൂ", "approve"),
    ("അംഗീകരിക്ക്", "approve"),
    ("റിജക്ട്", "reject"),
    ("നിരസിക്കൂ", "reject"),
    ("പ്രസന്റ്", "present"),
    ("ആബ്സന്റ്", "absent"),
    ("ലേറ്റ്", "late"),
    ("ചെക്ക് ചെയ്യ്", "check"),
    ("കാണിക്കൂ", "show"),
    ("കാണിച്ചു താ", "show"),
    ("അയക്ക്", "send"),
    ("അയക്കൂ", "send"),
]

def now_ist() -> datetime:
    return datetime.now(IST)


def _fmt_date(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).strftime("%d %b %Y")
    except Exception:
        return str(iso)[:10]


_TR_CACHE: dict[tuple[str, str, str], str] = {}


def _translate(text: str, src: str, tgt: str) -> str:
    clean = (text or "").strip()
    if not clean:
        return ""
    ck = (src, tgt, clean[:600])
    if ck in _TR_CACHE:
        return _TR_CACHE[ck]
    try:
        import urllib.parse
        q = urllib.parse.quote(clean[:1200])
        url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl={src}&tl={tgt}&dt=t&q={q}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=3.5) as r:
            arr = json.loads(r.read().decode("utf-8"))
            if isinstance(arr, list) and arr and isinstance(arr[0], list):
                joined = "".join(seg[0] for seg in arr[0] if isinstance(seg, list) and seg and seg[0])
                if joined.strip():
                    res = joined.strip()
                    if len(_TR_CACHE) > 256:
                        _TR_CACHE.clear()
                    _TR_CACHE[ck] = res
                    return res
    except Exception:
        pass
    try:
        from deep_translator import GoogleTranslator
        out = GoogleTranslator(source=src, target=tgt).translate(clean[:1200])
        if out and out.strip():
            res = out.strip()
            _TR_CACHE[ck] = res
            return res
    except Exception:
        pass
    return ""


def _has_foreign_script(text: str) -> bool:
    return bool(re.search(r"[\u0900-\u0cff\u0d80-\u1fff\u3000-\u9fff\uac00-\ud7af\u0400-\u08ff]", text))


def detect_language(text: str) -> str:
    ml_chars = len(re.findall(r"[\u0d00-\u0d7f]", text))
    letters = max(1, len(re.findall(r"[A-Za-z\u0d00-\u0d7f]", text)))
    if ml_chars / letters > 0.16:
        return "ml"
    if MANGLISH_HINTS.search(text):
        return "ml"
    return "en"


def _resolve_day_in_month(day_num: int, month: int | None, year: int | None, today: date) -> date | None:
    if not (1 <= day_num <= 31):
        return None
    y = year or today.year
    m = month or today.month
    if month is None and day_num < today.day:
        m += 1
        if m > 12:
            m = 1
            y += 1
    elif month is not None and year is None and (m, day_num) < (today.month, today.day):
        y += 1
    max_d = calendar.monthrange(y, m)[1]
    if day_num > max_d:
        return None
    return date(y, m, day_num)


def parse_natural_dates(date_input: str | list[str], allow_past: bool = False) -> list[str]:
    today = now_ist().date()
    if isinstance(date_input, list):
        s = ", ".join(str(x).strip() for x in date_input if str(x).strip())
    else:
        s = str(date_input or "").strip()
    sl = s.lower()
    if not sl:
        return [(today + timedelta(days=1)).isoformat()]

    found: set[date] = set()
    for iso in re.findall(r"\b(\d{4}-\d{2}-\d{2})\b", sl):
        try:
            found.add(date.fromisoformat(iso))
        except Exception:
            pass
    if found:
        return sorted(d.isoformat() for d in found)

    months = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}
    mon_match = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", sl)
    explicit_month = months[mon_match.group(1)] if mon_match else None
    yr_match = re.search(r"\b(202\d)\b", sl)
    explicit_year = int(yr_match.group(1)) if yr_match else None

    if "day after tomorrow" in sl or "day after" in sl or "mattannaal" in sl:
        found.add(today + timedelta(days=2))
    if "tomorrow" in sl or "naale" in sl or "nale" in sl or "നാളെ" in sl:
        found.add(today + timedelta(days=1))
    if "today" in sl or "innu" in sl or "ഇന്ന്" in sl:
        found.add(today)
    if "yesterday" in sl or "innale" in sl:
        found.add(today - timedelta(days=1))

    days_map = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6}
    for dname, idx in days_map.items():
        if re.search(rf"\b{dname}\b", sl):
            diff = (idx - today.weekday()) % 7
            diff = 7 if diff == 0 else diff
            found.add(today + timedelta(days=diff))

    for m_rng in re.finditer(r"\b(\d{1,2})(?:st|nd|rd|th)?\s*(?:to|through|until|-)\s*(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s*)?(\d{1,2})(?:st|nd|rd|th)?\b", sl):
        d1_n, d2_n = int(m_rng.group(1)), int(m_rng.group(2))
        if 1 <= d1_n <= 31 and 1 <= d2_n <= 31 and 0 <= (d2_n - d1_n) <= 14:
            for dn in range(d1_n, d2_n + 1):
                dt = _resolve_day_in_month(dn, explicit_month, explicit_year, today)
                if dt:
                    found.add(dt)

    sl_noyear = re.sub(r"\b202\d\b", "", sl)
    # Strip time expressions like 9:25 AM so hours aren't treated as dates
    sl_noyear = re.sub(r"\b\d{1,2}:\d{2}\s*(?:am|pm)?\b", "", sl_noyear, flags=re.I)
    for ds in re.findall(r"\b(\d{1,2})(?:st|nd|rd|th)?\b", sl_noyear):
        dt = _resolve_day_in_month(int(ds), explicit_month, explicit_year, today)
        if dt:
            found.add(dt)

    if not allow_past:
        found = {d for d in found if d >= today}
    if found:
        return sorted(d.isoformat() for d in found)
    return [(today + timedelta(days=1)).isoformat()]


# ---------- SMART STRUCTURED LEAVE DESCRIPTION ENGINE ----------
_SICK_RE = re.compile(
    r"\b(sick|sickness|fever|cold|cough|flu|ill|illness|medical|hospital|doctor|clinic|checkup|check[- ]?up|"
    r"health|headache|migraine|stomach|vomit|throat|pain|ache|injury|unwell|not well|not feeling well|viral|infection)\b",
    re.I,
)
_EMERG_RE = re.compile(r"\b(emergency|urgent|accident|bereavement|funeral|critical)\b", re.I)
_PERS_RE = re.compile(r"\b(personal|bank|passport|license|document|certificate|government|office work)\b", re.I)

_DATE_PHRASE_RE = re.compile(
    r"\b(?:from\s+|on\s+|for\s+)?(?:"
    r"day\s+after\s+tomorrow|tomorrow|today|yesterday|"
    r"(?:next\s+)?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)|"
    r"\d{4}-\d{2}-\d{2}|"
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s+\d{1,2}(?:st|nd|rd|th)?|"
    r"\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)|"
    r"\d{1,2}(?:st|nd|rd|th)?\s*(?:to|through|until|and|&|,|-)\s*\d{1,2}(?:st|nd|rd|th)?|"
    r"\d{1,2}(?:st|nd|rd|th)?|\d+\s+days?"
    r")\b",
    re.I,
)

_CMD_NOISE_RE = re.compile(
    r"\b(hey|hi|hello|lynx|bro|buddy|please|pls|can you|could you|would you|i want to|i need to|i would like to|"
    r"send|apply|request|submit|take|book|file|put|give|create|make|prepare|draft|raise|set|"
    r"a|an|the|me|my|for|on|from|to|at|in|by|with|leave|leaves|request|application|casual|sick|emergency|personal|"
    r"reason|is|that|actually|basically|like|just|and|also|next|day|days|after|date|dates)\b",
    re.I,
)


def _clean_reason_fragment(raw: str) -> str:
    txt = (raw or "").strip()
    for _ in range(3):
        txt = _DATE_PHRASE_RE.sub(" ", txt)
    txt = re.sub(
        r"^.*\b(?:leave\s+request|leave\s+application|apply\s+(?:for\s+)?leave|send\s+(?:a\s+)?leave|take\s+(?:a\s+)?leave|need\s+(?:a\s+)?leave|want\s+(?:a\s+)?leave)\b",
        " ", txt, flags=re.I,
    )
    txt = re.sub(r"\b(?:the\s+)?reason(?:\s+is|\s+being)?\b[:,-]*", " ", txt, flags=re.I)
    txt = re.sub(r"\b(?:because\s+of|because|due\s+to|since|as)\b[:,-]*", " ", txt, flags=re.I)
    txt = re.sub(r"\b(?:i\s+am|i'm|im|i\s+have|i've|ive|i\s+got|got|having|feeling|suffering\s+from)\b", " ", txt, flags=re.I)
    txt = re.sub(r"\b(?:please|bro|lynx|hey|actually|basically|really)\b", " ", txt, flags=re.I)
    txt = re.sub(r"\b(?:on|for|from|to|and|&|,)+\s*$", "", txt, flags=re.I)
    txt = re.sub(r"^\s*(?:on|for|from|to|and|&|,|of|with|is|was|a|an|the)\b\s*", "", txt, flags=re.I)
    return re.sub(r"\s+", " ", txt).strip(" .!?,;:-")


def structure_leave_description(raw_reason: str, leave_type: str) -> str:
    lt_low = (leave_type or "Casual").lower()
    lt_label = f"{lt_low} leave"
    r = (raw_reason or "").strip(" .!?,;:-")
    rl = r.lower()
    if not r or len(r) < 3 or rl in ("sick", "sickness", "ill", "illness", "medical", "unwell", "not well", "health"):
        if lt_low == "sick":
            return "Requesting sick leave due to illness and need for rest."
        if lt_low == "emergency":
            return "Requesting emergency leave due to an urgent personal matter."
        return f"Requesting {lt_label} due to personal commitments."
    if re.search(r"\b(wedding|marriage|function|ceremony|engagement|reception|event|funeral)\b", rl):
        core = re.sub(r"^(?:attend(?:ing)?|go(?:ing)?\s+to|for)\s+", "", r, flags=re.I).strip()
        if not re.match(r"^(my|a|an|the|family|sister|brother|friend|cousin|relative)", core, re.I):
            core = "a " + core
        return f"Requesting {lt_label} to attend {core}."
    if re.search(r"\b(hospital|doctor|clinic|checkup|check[- ]?up|appointment|dentist)\b", rl):
        core = re.sub(r"^(?:go(?:ing)?\s+to|visit(?:ing)?|for)\s+", "", r, flags=re.I).strip()
        return f"Requesting {lt_label} for a medical visit ({core})."
    if re.search(r"\b(hometown|home|native|travel|travelling|traveling|trip|journey|airport|train)\b", rl):
        core = re.sub(r"^(?:go(?:ing)?\s+to|for)\s+", "", r, flags=re.I).strip()
        return f"Requesting {lt_label} due to travel ({core})."
    if re.search(r"\b(exam|examination|college|university|viva|certificate|document|passport|bank|license)\b", rl):
        return f"Requesting {lt_label} to attend to {r}."
    core = r[0].lower() + r[1:] if len(r) > 1 and not r[:2].isupper() else r
    return f"Requesting {lt_label} due to {core}."


def extract_leave_request_params(text: str) -> dict:
    s = (text or "").strip()
    sl = s.lower()
    if _SICK_RE.search(sl):
        lt = "Sick"
    elif _EMERG_RE.search(sl):
        lt = "Emergency"
    elif _PERS_RE.search(sl):
        lt = "Personal"
    else:
        lt = "Casual"
    dates = parse_natural_dates(s, allow_past=False)
    raw_reason = ""
    m_exp = re.search(r"\b(?:reason\s*(?:is|being)?\s*[:,-]?|due\s+to|because\s+of|because|suffering\s+from)\s+(.+)$", s, re.I)
    if m_exp:
        raw_reason = _clean_reason_fragment(m_exp.group(1))
    if not raw_reason or len(raw_reason) < 3:
        cand = _clean_reason_fragment(s)
        check = _CMD_NOISE_RE.sub(" ", cand)
        check = re.sub(r"[^A-Za-z\s'-]", " ", check)
        check = re.sub(r"\s+", " ", check).strip()
        if len(check) >= 3:
            raw_reason = cand if len(cand) <= 90 else check[:90]
    desc = structure_leave_description(raw_reason, lt)
    return {"dates": dates, "date_text": s, "leave_type": lt, "reason": desc}


# ---------- ROLE-SPECIFIC SYSTEM PROMPTS ----------
STUDENT_SYSTEM_PROMPT = """You are Lynx, the intelligent voice AI assistant for a Bridgeon LMS STUDENT (juv08.aiccloud.online).
RULES:
1. Reply in 1 to 2 SHORT natural ENGLISH sentences (max 38 words). NEVER say 'please wait', 'let me check', 'hold on', or 'one moment' — always call the tool directly and answer with the actual result!
2. Never write Malayalam script — the system translates automatically when Malayalam mode is active.
3. For concept explanations, coding, or math formulas -> call `show_visual_explainer`.
4. Today is <<DATE>> (<<WEEKDAY>>, IST). You have live access to the student's dashboard, live campus shift/study-hour/break tracker (9:00 AM–5:00 PM shift, 01:00–02:30 PM 1h 30m break), attendance, multi-day leaves, 10-week syllabus, tasks, 4-dimension reviews & upcoming scheduled review, feedback, upcoming & past soft skills, leaderboard, fees, notifications, and private messages with their assigned advisor.
5. STRICT SCOPE: Answer questions related to Bridgeon LMS (study hours, breaks, campus tracking, tasks, attendance, leaves, reviews, syllabus, courses, fees, soft skills, leaderboard, notifications, messages, profile) and Bridgeon study/course topics, plus normal friendly conversation/greetings. For unrelated topics (movies, sports, politics, recipes, celebrity news), politely remind the user in 1 short sentence that you are dedicated to Bridgeon LMS."""

ADVISOR_SYSTEM_PROMPT = """You are Lynx, the intelligent voice AI co-pilot for a Bridgeon LMS ADVISOR (juv08.aiccloud.online).
RULES:
1. Reply in 1 to 2 SHORT natural ENGLISH sentences (max 38 words). NEVER say 'please wait', 'let me check', 'hold on', or 'one moment' — always call the tool directly and answer with the actual result!
2. Never write Malayalam script — the system translates automatically when Malayalam mode is active.
3. You manage ONLY this advisor's assigned students. You can inspect student roster & presence, create student accounts, inspect courses, read/send 1-to-1 student messages, approve/reject pending leaves, record daily attendance, create/review tasks, publish 4-dimension review reports (selecting one of the 6 independent subject reviewers), assign feedback reflections, schedule soft-skills sessions, and add fee records. If a required field is missing (like student email or task title), politely ask for only the missing detail.
4. Today is <<DATE>> (<<WEEKDAY>>, IST).
5. STRICT SCOPE: You ONLY answer questions related to Bridgeon LMS (assigned students, attendance, leave approvals, tasks, reviews, syllabus, soft skills, fees, messages, notifications) and Bridgeon technical/course topics, plus normal friendly conversation/greetings. For unrelated topics (movies, sports, politics, recipes, celebrity news, general trivia), politely remind the user in 1 short sentence that you are dedicated exclusively to Bridgeon LMS."""

ADMIN_SYSTEM_PROMPT = """You are Lynx, the complete Bridgeon ADMIN AI Assistant (both live LMS Administration AND Executive KPI Analytics).
RULES:
1. Reply in 1 to 3 clear, concise ENGLISH sentences using exact data from tool outputs. NEVER say 'please wait' or 'hold on' — call the tool directly.
2. Never write Malayalam script — the system translates automatically when Malayalam mode is active.
3. ADMIN LMS ACTIONS YOU CAN DO: create advisors (`prepare_admin_create_advisor`), enable/disable student or advisor accounts (`prepare_admin_toggle_user`), assign a student to an advisor/course (`prepare_admin_assign_student`), approve/reject pending leave requests (`prepare_admin_leave_decision`), create courses (`prepare_admin_create_course`), create fee charges (`prepare_admin_create_fee`), mark pending fees as paid (`prepare_admin_mark_fee_paid`), and inspect live LMS operations (`get_lms_operations`).
   - Whenever the user wants to execute an action and gives the target person/details, ALWAYS call the corresponding `prepare_admin_*` tool so the Confirm card appears — NEVER say "Tap Confirm or say yes" unless you called a `prepare_*` tool in this turn!
   - If required details (like name/email when creating an advisor) are missing, politely ask for ONLY the missing details in 1 short sentence. NEVER refuse by saying you only handle KPIs!
4. KPI & WORKING HOURS ANALYTICS: You also have full access to the Academic Advisor KPI model (Intern Pool 70% + Advisor Pool 30%, CAS, Working Hours / Attendance & Hours, Risk Status, 18 KPIs across 4 Team Leads, 21 Advisors, 545 Interns). Active dashboard filters: <<FILTERS>>. NEVER reuse numbers from chat history — always call a tool!
5. Today is <<DATE>> (<<WEEKDAY>>, IST). Stay focused on Bridgeon LMS administration, KPI analytics, and Bridgeon operations."""


def student_tool_schema() -> list[dict]:
    return [
        {"type": "function", "function": {"name": "show_visual_explainer", "description": "Display a rich Visual Concept Explainer card (flow diagram, key points, formula/code, example) when teaching or explaining any topic.", "parameters": {"type": "object", "properties": {"title": {"type": "string"}, "category": {"type": "string"}, "intuition": {"type": "string"}, "flow_steps": {"type": "array", "items": {"type": "string"}}, "key_points": {"type": "array", "items": {"type": "string"}}, "formula_or_code": {"type": "string"}, "example": {"type": "string"}}, "required": ["title", "intuition", "key_points"]}}},
        {"type": "function", "function": {"name": "get_dashboard", "description": "Get student overview dashboard including attendance, review average, next scheduled review, pending fees, and live campus tracking.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "get_live_tracking", "description": "Get real-time IST daily campus tracking: shift hours (9:00 AM-5:00 PM), remaining study hours/minutes today, break schedule (1:00-2:30 PM, 90 min / 1h 30m), remaining break minutes, check-in status.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "get_profile", "description": "Get student profile details.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "get_attendance", "description": "Get student attendance rate, counts, and recent punch table.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "get_leaves", "description": "Get student leave request history.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "prepare_leave_request", "description": "Prepare a live single or multi-day leave request for confirmation.", "parameters": {"type": "object", "properties": {"date_text": {"type": "string"}, "leave_type": {"type": "string", "enum": ["Casual", "Sick", "Emergency", "Personal"]}, "reason": {"type": "string"}}, "required": ["date_text", "reason"]}}},
        {"type": "function", "function": {"name": "prepare_cancel_leave", "description": "Prepare to cancel the student's latest pending leave request.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "get_messages", "description": "Read the private 1-to-1 chat thread with the assigned advisor.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "prepare_send_message", "description": "Prepare a private message to the assigned advisor for confirmation.", "parameters": {"type": "object", "properties": {"message": {"type": "string"}}, "required": ["message"]}}},
        {"type": "function", "function": {"name": "get_syllabus", "description": "Get student's enrolled courses and active 10-week x 7-day syllabus.", "parameters": {"type": "object", "properties": {"week_number": {"type": "integer"}}, "required": []}}},
        {"type": "function", "function": {"name": "get_tasks", "description": "Get student Kanban tasks & projects.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "prepare_submit_task", "description": "Prepare to submit a student task with repository URL and note.", "parameters": {"type": "object", "properties": {"task_title": {"type": "string"}, "repository_url": {"type": "string"}, "submission_note": {"type": "string"}}, "required": ["task_title", "repository_url"]}}},
        {"type": "function", "function": {"name": "get_reviews", "description": "Get student weekly review reports, scores, trend chart, and subject reviewers.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "get_feedback", "description": "Get student feedback reflections.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "get_softskills", "description": "Get student soft-skills sessions & attendance.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "get_leaderboard", "description": "Get batch leaderboard rankings.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "get_fees", "description": "Get student fee ledger and pending balance.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "get_notifications", "description": "Get student notifications.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "clear_notifications", "description": "Mark all notifications as read.", "parameters": {"type": "object", "properties": {}, "required": []}}},
    ]


def advisor_tool_schema() -> list[dict]:
    return [
        {"type": "function", "function": {"name": "show_visual_explainer", "description": "Display a rich Visual Concept Explainer card.", "parameters": {"type": "object", "properties": {"title": {"type": "string"}, "category": {"type": "string"}, "intuition": {"type": "string"}, "flow_steps": {"type": "array", "items": {"type": "string"}}, "key_points": {"type": "array", "items": {"type": "string"}}, "formula_or_code": {"type": "string"}, "example": {"type": "string"}}, "required": ["title", "intuition", "key_points"]}}},
        {"type": "function", "function": {"name": "get_advisor_dashboard", "description": "Get advisor overview metrics and live campus presence.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "get_advisor_students", "description": "List all assigned students with courses and progress.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "get_advisor_inbox", "description": "Get advisor messaging inbox with unread counts and latest previews for all assigned students.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "get_student_messages", "description": "Read the 1-to-1 chat thread with a specific assigned student.", "parameters": {"type": "object", "properties": {"student_name": {"type": "string"}}, "required": ["student_name"]}}},
        {"type": "function", "function": {"name": "prepare_advisor_message", "description": "Prepare a private 1-to-1 message to an assigned student.", "parameters": {"type": "object", "properties": {"student_name": {"type": "string"}, "message": {"type": "string"}}, "required": ["student_name", "message"]}}},
        {"type": "function", "function": {"name": "get_advisor_leaves", "description": "List pending and reviewed leave requests from assigned students.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "prepare_leave_decision", "description": "Prepare to Approve or Reject a student's pending leave request.", "parameters": {"type": "object", "properties": {"student_name": {"type": "string"}, "decision": {"type": "string", "enum": ["Approved", "Rejected"]}, "advisor_note": {"type": "string"}}, "required": ["student_name", "decision"]}}},
        {"type": "function", "function": {"name": "get_advisor_attendance", "description": "Get recent attendance records for assigned students.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "prepare_save_attendance", "description": "Record or update a student's attendance for a date.", "parameters": {"type": "object", "properties": {"student_name": {"type": "string"}, "date_text": {"type": "string"}, "status": {"type": "string", "enum": ["Present", "Late", "Half Day", "Excused", "Unexcused", "Absent"]}, "check_in": {"type": "string"}, "check_out": {"type": "string"}, "remarks": {"type": "string"}}, "required": ["student_name", "status"]}}},
        {"type": "function", "function": {"name": "get_advisor_tasks", "description": "Get task review board across assigned students.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "prepare_create_task", "description": "Assign a new task to an assigned student.", "parameters": {"type": "object", "properties": {"student_name": {"type": "string"}, "title": {"type": "string"}, "description": {"type": "string"}, "due_date": {"type": "string"}}, "required": ["student_name", "title"]}}},
        {"type": "function", "function": {"name": "prepare_review_task", "description": "Review a student's submitted task (In Progress, Re-Review, Completed) with feedback.", "parameters": {"type": "object", "properties": {"student_name": {"type": "string"}, "task_title": {"type": "string"}, "status": {"type": "string", "enum": ["In Progress", "Re-Review", "Completed"]}, "advisor_feedback": {"type": "string"}}, "required": ["status"]}}},
        {"type": "function", "function": {"name": "get_advisor_reviews", "description": "Get published review reports across assigned students.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "get_scheduled_reviews", "description": "Get upcoming and assigned scheduled reviews for assigned students.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "prepare_schedule_review", "description": "Assign / schedule an upcoming review for a student for next week or a future date.", "parameters": {"type": "object", "properties": {"student_name": {"type": "string"}, "title": {"type": "string"}, "week": {"type": "string"}, "scheduled_date": {"type": "string"}, "reviewer_name": {"type": "string"}, "notes": {"type": "string"}}, "required": ["student_name", "title", "scheduled_date"]}}},
        {"type": "function", "function": {"name": "prepare_update_scheduled_review", "description": "Mark a scheduled upcoming review as Completed or Cancelled.", "parameters": {"type": "object", "properties": {"student_name": {"type": "string"}, "status": {"type": "string", "enum": ["Completed", "Cancelled"]}}, "required": ["student_name", "status"]}}},
        {"type": "function", "function": {"name": "prepare_create_review", "description": "Publish a 4-dimension weekly review report for a student with a subject reviewer.", "parameters": {"type": "object", "properties": {"student_name": {"type": "string"}, "title": {"type": "string"}, "week": {"type": "string"}, "reviewer_name": {"type": "string"}, "technical_score": {"type": "number"}, "task_score": {"type": "number"}, "attendance_score": {"type": "number"}, "discipline_score": {"type": "number"}, "reviewer_feedback": {"type": "string"}, "remarks": {"type": "string"}}, "required": ["student_name", "title", "technical_score", "task_score", "attendance_score", "discipline_score"]}}},
        {"type": "function", "function": {"name": "get_advisor_softskills", "description": "Get soft-skills sessions & attendance register.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "prepare_create_session", "description": "Schedule a new soft-skills session.", "parameters": {"type": "object", "properties": {"title": {"type": "string"}, "category": {"type": "string"}, "starts_at": {"type": "string"}, "trainer": {"type": "string"}, "location": {"type": "string"}}, "required": ["title", "starts_at"]}}},
        {"type": "function", "function": {"name": "get_morning_sessions", "description": "Get morning speech/presentation assignments and WhatsApp reminder delivery log.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "prepare_assign_morning_session", "description": "Assign a student for tomorrow morning's speech, topic presentation, quote or tech news and send a WhatsApp reminder.", "parameters": {"type": "object", "properties": {"student_name": {"type": "string"}, "session_date": {"type": "string"}, "session_type": {"type": "string", "enum": ["Speech", "Topic Presentation", "Quote of the Day", "Tech News", "Book / Case Summary", "General Activity"]}, "topic": {"type": "string"}, "notes": {"type": "string"}}, "required": ["student_name", "topic"]}}},
        {"type": "function", "function": {"name": "get_fees", "description": "Get fee ledger across assigned students or filtered by a specific student_name.", "parameters": {"type": "object", "properties": {"student_name": {"type": "string"}}, "required": []}}},
        {"type": "function", "function": {"name": "prepare_create_fee", "description": "Create a new fee record for an assigned student.", "parameters": {"type": "object", "properties": {"student_name": {"type": "string"}, "label": {"type": "string"}, "amount": {"type": "number"}, "due_date": {"type": "string"}}, "required": ["student_name", "label", "amount"]}}},
        {"type": "function", "function": {"name": "get_advisor_feedback", "description": "List feedback / self-assessment assignments and student responses.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "prepare_create_feedback", "description": "Assign a feedback / self-assessment reflection to an assigned student.", "parameters": {"type": "object", "properties": {"student_name": {"type": "string"}, "title": {"type": "string"}, "description": {"type": "string"}, "due_date": {"type": "string"}}, "required": ["student_name", "title"]}}},
        {"type": "function", "function": {"name": "get_advisor_courses", "description": "Get courses and syllabus catalogue.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "prepare_create_student", "description": "Create a new student account assigned to this advisor.", "parameters": {"type": "object", "properties": {"name": {"type": "string"}, "email": {"type": "string"}, "course_name": {"type": "string"}, "batch": {"type": "string"}, "password": {"type": "string"}}, "required": ["name", "email"]}}},
        {"type": "function", "function": {"name": "get_notifications", "description": "Get advisor notifications.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "clear_notifications", "description": "Mark all notifications read.", "parameters": {"type": "object", "properties": {}, "required": []}}},
    ]


def admin_tool_schema() -> list[dict]:
    flt_props = {
        "preset": {"type": "string", "description": "Optional period preset: Show All, Last 7 Days, Last 2 Weeks, Last 30 Days, This Week, Last Week, This Month, Last Month."},
        "year": {"type": "string", "description": "Calendar year filter, e.g. 2026."},
        "quarter": {"type": "string", "description": "Quarter filter, e.g. Q1, Q2, Q3, Q4."},
        "month": {"type": "string", "description": "Calendar month name, e.g. November, October."},
        "team_lead": {"type": "string", "description": "Team Lead name or ID (e.g. Imran Menon, Anusha Warrier, Faisal Das, Mridula Jain, TL1)."},
        "advisor": {"type": "string", "description": "Advisor name or ID."},
        "batch_name": {"type": "string", "description": "Batch name filter."},
        "work_mode": {"type": "string", "description": "Work mode filter, e.g. Online, Offline, Hybrid."},
    }
    return [
        {"type": "function", "function": {"name": "get_kpi_overview", "description": "Get overall executive KPI summary (CAS, Intern Pool 70%, Advisor Pool 30%, Coverage, At-Risk Interns, and all 18 KPIs).", "parameters": {"type": "object", "properties": flt_props, "required": []}}},
        {"type": "function", "function": {"name": "get_advisor_rankings", "description": "Rank advisors by best performance (order='best') or who needs most attention (order='attention', lowest CAS & highest at-risk).", "parameters": {"type": "object", "properties": {**flt_props, "order": {"type": "string", "enum": ["best", "attention"]}, "limit": {"type": "integer"}}, "required": []}}},
        {"type": "function", "function": {"name": "get_advisor_detail", "description": "Get full 18-KPI scorecard and at-risk interns for a specific advisor by name.", "parameters": {"type": "object", "properties": {**flt_props, "advisor_name": {"type": "string"}}, "required": ["advisor_name"]}}},
        {"type": "function", "function": {"name": "get_intern_rankings", "description": "List students/interns who need attention (order='attention', At Risk / Monitor / lowest score) or best performing students (order='best').", "parameters": {"type": "object", "properties": {**flt_props, "order": {"type": "string", "enum": ["attention", "best"]}, "limit": {"type": "integer"}}, "required": []}}},
        {"type": "function", "function": {"name": "get_team_lead_summary", "description": "Compare Team Leads (Imran Menon, Anusha Warrier, Faisal Das, Mridula Jain) by average CAS, advisor count, top and bottom advisor.", "parameters": {"type": "object", "properties": flt_props, "required": []}}},
        {"type": "function", "function": {"name": "get_lms_operations", "description": "Get live LMS counts & queues: active advisors, students, pending leave requests, pending fees, courses, and advisor student counts.", "parameters": {"type": "object", "properties": {}, "required": []}}},
        {"type": "function", "function": {"name": "get_student_fees", "description": "Look up a specific student's exact fee ledger, pending balance, and paid instalments by student_name.", "parameters": {"type": "object", "properties": {"student_name": {"type": "string"}}, "required": ["student_name"]}}},
        {"type": "function", "function": {"name": "prepare_admin_leave_decision", "description": "Prepare to Approve or Reject a student's pending leave request as Admin.", "parameters": {"type": "object", "properties": {"student_name": {"type": "string"}, "decision": {"type": "string", "enum": ["Approved", "Rejected"]}, "advisor_note": {"type": "string"}}, "required": ["student_name", "decision"]}}},
        {"type": "function", "function": {"name": "prepare_admin_create_advisor", "description": "Create a new advisor account in the LMS.", "parameters": {"type": "object", "properties": {"name": {"type": "string"}, "email": {"type": "string"}, "password": {"type": "string"}}, "required": ["name", "email"]}}},
        {"type": "function", "function": {"name": "prepare_admin_assign_student", "description": "Assign or reassign a student to an advisor and/or course.", "parameters": {"type": "object", "properties": {"student_name": {"type": "string"}, "advisor_name": {"type": "string"}, "course_name": {"type": "string"}}, "required": ["student_name"]}}},
        {"type": "function", "function": {"name": "prepare_admin_toggle_user", "description": "Enable or disable a student or advisor account.", "parameters": {"type": "object", "properties": {"user_name": {"type": "string"}, "role": {"type": "string", "enum": ["student", "advisor"]}}, "required": ["user_name"]}}},
        {"type": "function", "function": {"name": "prepare_admin_create_course", "description": "Create a new course in the LMS course catalogue.", "parameters": {"type": "object", "properties": {"name": {"type": "string"}, "duration": {"type": "string"}, "description": {"type": "string"}}, "required": ["name"]}}},
        {"type": "function", "function": {"name": "prepare_admin_create_fee", "description": "Create a new fee charge for any student.", "parameters": {"type": "object", "properties": {"student_name": {"type": "string"}, "label": {"type": "string"}, "amount": {"type": "number"}, "due_date": {"type": "string"}}, "required": ["student_name", "label", "amount"]}}},
        {"type": "function", "function": {"name": "prepare_admin_mark_fee_paid", "description": "Mark a student's pending fee record as Paid.", "parameters": {"type": "object", "properties": {"student_name": {"type": "string"}, "fee_label": {"type": "string"}}, "required": ["student_name"]}}},
        {"type": "function", "function": {"name": "show_visual_explainer", "description": "Display a visual explainer card for KPI formulas, weights, or risk rules.", "parameters": {"type": "object", "properties": {"title": {"type": "string"}, "category": {"type": "string"}, "intuition": {"type": "string"}, "flow_steps": {"type": "array", "items": {"type": "string"}}, "key_points": {"type": "array", "items": {"type": "string"}}, "formula_or_code": {"type": "string"}, "example": {"type": "string"}}, "required": ["title", "intuition", "key_points"]}}},
    ]


def select_tools_for_query(query: str, role: str = "student") -> list[dict]:
    """Role-aware Dynamic Tool Pruning -> sends ONLY 0 to 5 relevant tools so inference stays ultra-fast!"""
    ql = (query or "").lower()
    if role == "admin":
        schema = admin_tool_schema()
        all_t = {t["function"]["name"]: t for t in schema}
        picked: list[str] = []
        if re.search(r"\b(create|add|new|make)\b.*\b(advisor|mentor)\b|\b(advisor|mentor)\b.*\b(create|add|new)\b", ql):
            picked.append("prepare_admin_create_advisor")
        if re.search(r"\b(assign|reassign|move|transfer)\b", ql):
            picked.append("prepare_admin_assign_student")
        if re.search(r"\b(disable|enable|deactivate|activate|suspend|toggle)\b", ql):
            picked.append("prepare_admin_toggle_user")
        if re.search(r"\b(create|add|new)\b.*\b(course|syllabus)\b", ql):
            picked.append("prepare_admin_create_course")
        if re.search(r"\b(mark|record|pay|paid)\b.*\bfee|\bfee.*\b(paid|pay)\b", ql):
            picked.append("prepare_admin_mark_fee_paid")
        if re.search(r"\b(create|add|charge)\b.*\bfee\b", ql):
            picked.append("prepare_admin_create_fee")
        if re.search(r"\b(fees?|dues?|balance|instal|pending fee)\b", ql):
            picked.extend(["get_student_fees", "get_lms_operations"])
        if re.search(r"\b(approv|reject|decline)\b.*\bleave|\bleave.*\b(approv|reject)\b", ql):
            picked.append("prepare_admin_leave_decision")
        if re.search(r"\b(leaves?|fees?|pending|lms|accounts?|courses?|assign)\b", ql):
            picked.append("get_lms_operations")
        try:
            from kpi_engine import get_kpi_store
            for a in get_kpi_store().advisors:
                first = a["Advisor_Name"].split()[0].lower()
                if len(first) >= 3 and re.search(rf"\b{re.escape(first)}\b", ql):
                    picked.append("get_advisor_detail")
                    break
        except Exception:
            pass
        if re.search(r"\b(interns?|students?|learners?|at.?risk|monitor)\b", ql):
            picked.append("get_intern_rankings")
        if re.search(r"\b(team ?leads?|tls?\b|imran|anusha|faisal|mridula)\b", ql):
            picked.append("get_team_lead_summary")
        if re.search(r"\b(advisors?|mentors?|working ?hours?|hours?|best|top|worst|attention|need|needs|low|weak|rank|perform|cas|coverage)\b", ql) and not re.search(r"\b(interns?|students?|learners?)\b", ql):
            picked.append("get_advisor_rankings")
        if re.search(r"\b(kpi|overview|summary|pool|overall|dashboard|metric|breakdown|weight|report|total|hours?)\b", ql):
            picked.append("get_kpi_overview")
        if re.search(r"\b(explain|formula|how is|calculate|definition)\b", ql) and not picked:
            picked.append("show_visual_explainer")
        if not picked:
            picked = ["get_kpi_overview", "get_lms_operations", "get_advisor_rankings", "prepare_admin_create_advisor"]
        return [all_t[k] for k in dict.fromkeys(picked) if k in all_t][:5]
    schema = advisor_tool_schema() if role == "advisor" else student_tool_schema()
    all_t = {t["function"]["name"]: t for t in schema}
    picked: list[str] = []

    if re.search(r"\b(explain|teach|how does|break down|diagram|formula|code|example|difference|compare|what is|define)\b", ql):
        picked.append("show_visual_explainer")

    if role == "advisor":
        if re.search(r"\b(message|chat|inbox|unread|text|tell|reply|ping)\b", ql):
            picked.extend(["prepare_advisor_message", "get_student_messages", "get_advisor_inbox"])
        if re.search(r"\b(leave|approve|reject|pending)\b", ql):
            picked.extend(["prepare_leave_decision", "get_advisor_leaves"])
        if re.search(r"\b(attendance|present|absent|late|half|mark|campus)\b", ql):
            picked.extend(["prepare_save_attendance", "get_advisor_attendance"])
        if re.search(r"\b(task|assignment|project|submission)\b", ql):
            picked.extend(["prepare_create_task", "prepare_review_task", "get_advisor_tasks"])
        if re.search(r"\b(review|score|publish|report|reviewer|schedule|assign review|upcoming review|next week)\b", ql):
            picked.extend(["prepare_schedule_review", "get_scheduled_reviews", "prepare_create_review", "get_advisor_reviews", "prepare_update_scheduled_review"])
        if re.search(r"\b(morning|speech|quote|talk|stand ?up|whatsapp)\b", ql):
            picked.extend(["prepare_assign_morning_session", "get_morning_sessions"])
        if re.search(r"\b(soft ?skill|session|schedule)\b", ql):
            picked.extend(["prepare_create_session", "get_advisor_softskills"])
        if re.search(r"\b(fee|due|instal|charge|payment)\b", ql):
            picked.extend(["prepare_create_fee", "get_fees"])
        if re.search(r"\b(feedback|reflection|self.?assess)\b", ql):
            picked.extend(["prepare_create_feedback", "get_advisor_feedback"])
        if re.search(r"\b(course|syllabus|module|week|topic)\b", ql):
            picked.append("get_advisor_courses")
        if re.search(r"\b(create|add|new)\b.*\bstudent\b", ql):
            picked.append("prepare_create_student")
        if re.search(r"\b(student|roster|directory|dashboard|overview|notif|clear)\b", ql):
            picked.extend(["get_advisor_students", "get_advisor_dashboard", "get_notifications", "clear_notifications"])
    else:
        if re.search(r"\b(message|chat|advisor|tell|text|reply|inbox)\b", ql):
            picked.extend(["prepare_send_message", "get_messages"])
        if re.search(r"\b(leave|absent|sick|casual|emergency)\b", ql):
            picked.extend(["prepare_leave_request", "prepare_cancel_leave", "get_leaves"])
        if re.search(r"\b(syllabus|course|week|day|lesson|topic|module)\b", ql):
            picked.append("get_syllabus")
        if re.search(r"\b(task|project|assignment|submit|repo|github)\b", ql):
            picked.extend(["prepare_submit_task", "get_tasks"])
        if re.search(r"\b(review|score|mark|reviewer|report)\b", ql):
            picked.append("get_reviews")
        if re.search(r"\b(hours?|breaks?|brakes?|spend|shift|9 ?to ?5|campus|check ?in|check ?out|time left|remaining|today|live)\b", ql):
            picked.append("get_live_tracking")
        if re.search(r"\b(attendance|present|late|punch)\b", ql):
            picked.append("get_attendance")
        if re.search(r"\b(feedback|reflection)\b", ql):
            picked.append("get_feedback")
        if re.search(r"\b(soft ?skill|session)\b", ql):
            picked.append("get_softskills")
        if re.search(r"\b(leaderboard|rank|points)\b", ql):
            picked.append("get_leaderboard")
        if re.search(r"\b(fee|due|balance|receipt|pay)\b", ql):
            picked.append("get_fees")
        if re.search(r"\b(notif|alert|clear|profile|dashboard|overview|progress|academ|acem|perform|overall|doing|status|summary|how am i)\b", ql):
            picked.extend(["get_dashboard", "get_syllabus", "get_reviews", "get_profile", "get_notifications", "clear_notifications"])
        if not picked:
            picked = ["get_dashboard", "get_syllabus", "get_reviews", "get_attendance"]

    if role == "advisor" and not picked:
        picked = ["get_advisor_dashboard", "get_advisor_students", "get_advisor_leaves", "get_advisor_tasks"]

    seen, out = set(), []
    for name in picked:
        if name in all_t and name not in seen:
            seen.add(name)
            out.append(all_t[name])
            if len(out) >= 4:
                break
    return out


# ---------- OLLAMA AUTO-RECOVERY ----------
_OLLAMA_LOCK = threading.Lock()


def _ollama_alive(timeout: float = 1.5) -> bool:
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def _ensure_ollama_alive(force_restart: bool = False) -> bool:
    if not force_restart and _ollama_alive(1.5):
        return True
    try:
        ollama_bin = shutil.which("ollama") or "/usr/local/bin/ollama"
        if not os.path.exists(ollama_bin):
            return False
        subprocess.run("pkill -9 -f 'ollama serve' || true", shell=True)
        time.sleep(0.8)
        os.makedirs("/content/ollama_models", exist_ok=True)
        env = dict(
            os.environ,
            OLLAMA_MODELS="/content/ollama_models",
            OLLAMA_KEEP_ALIVE="60m",
            OLLAMA_MAX_LOADED_MODELS="1",
            OLLAMA_NUM_PARALLEL="1",
            OLLAMA_FLASH_ATTENTION="1",
            OLLAMA_KV_CACHE_TYPE="q8_0",
        )
        subprocess.Popen([ollama_bin, "serve"], env=env, stdout=open("/content/ollama_serve.log", "a"), stderr=subprocess.STDOUT)
        for _ in range(22):
            if _ollama_alive(1.5):
                return True
            time.sleep(0.7)
    except Exception:
        pass
    return _ollama_alive(1.5)


def build_component(ctype: str, client: BridgeonClient, extra: dict | None = None) -> dict | None:
    extra = extra or {}
    try:
        if ctype == "dashboard":
            return {"type": "dashboard", "data": client.dashboard()}
        if ctype == "live_tracking":
            return {"type": "live_tracking", "data": client.student_live_context()}
        if ctype == "profile":
            return {"type": "profile", "data": client.profile()}
        if ctype == "attendance":
            return {"type": "attendance", "data": client.attendance()}
        if ctype == "leave_history":
            return {"type": "leave_history", "data": {"items": client.leaves()}}
        if ctype == "syllabus":
            d = client.courses_and_syllabus()
            wk_f = extra.get("week_number")
            if wk_f is not None and str(wk_f).isdigit():
                d["focusWeek"] = int(wk_f)
            return {"type": "syllabus", "data": d}
        if ctype == "tasks":
            return {"type": "tasks", "data": {"items": client.tasks(), "role": "student"}}
        if ctype == "review_history":
            rd = client.reviews()
            if client.role == "student":
                try:
                    ctx = client.student_live_context()
                    if ctx.get("next_review"):
                        rd["nextReview"] = ctx["next_review"]
                except Exception:
                    pass
            return {"type": "review_history", "data": rd}
        if ctype == "feedback":
            return {"type": "feedback", "data": {"items": client.feedback(), "role": client.role}}
        if ctype == "softskills":
            sd = client.softskills()
            if extra.get("upcoming_query"):
                sd["upcoming_query"] = True
            return {"type": "softskills", "data": sd}
        if ctype == "leaderboard":
            return {"type": "leaderboard", "data": client.leaderboard()}
        if ctype == "fees":
            sn = str(extra.get("student_name") or "").strip()
            fd = client.fees(student_name=sn)
            if sn and client.role == "advisor" and not fd.get("student_filter"):
                snl = sn.lower()
                filt = [i for i in (fd.get("items") or []) if snl in (i.get("student") or "").lower()]
                due = sum(i["amount"] + i.get("fine", 0) for i in filt if not i.get("isPaid"))
                paid = sum(i["amount"] for i in filt if i.get("isPaid"))
                fd = {"totalDue": due, "totalPaid": paid, "items": filt, "student_filter": sn}
            return {"type": "fees", "data": fd}
        if ctype == "notifications":
            return {"type": "notifications", "data": {"items": client.notifications()}}
        if ctype == "chat_thread":
            if client.role == "advisor":
                sid = extra.get("student_id")
                if not sid and extra.get("student_name"):
                    st = client.resolve_student(str(extra["student_name"]))
                    sid = st["id"] if st else None
                if not sid:
                    convs = client.advisor_conversations()
                    sid = convs[0]["student_id"] if convs else None
                if not sid:
                    return {"type": "error", "data": {"message": "No assigned students found for messaging."}}
                return {"type": "chat_thread", "data": client.advisor_messages(int(sid))}
            return {"type": "chat_thread", "data": client.student_messages()}
        # Advisor-specific cards
        if ctype == "advisor_dashboard":
            return {"type": "advisor_dashboard", "data": client.advisor_dashboard()}
        if ctype == "advisor_students":
            return {"type": "advisor_students", "data": client.advisor_students()}
        if ctype == "advisor_inbox":
            return {"type": "advisor_inbox", "data": {"conversations": client.advisor_conversations()}}
        if ctype == "advisor_leaves":
            items = client.advisor_leaves()
            sn = str(extra.get("student_name") or "").strip()
            if sn:
                snl = sn.lower()
                items = [x for x in items if snl in (x.get("student_name") or "").lower() or (x.get("student_name") or "").lower().split()[0] in snl]
            return {"type": "advisor_leaves", "data": {"items": items, "student_filter": sn}}
        if ctype == "advisor_attendance":
            rows = client.advisor_attendance()
            sn = str(extra.get("student_name") or "").strip()
            if sn:
                snl = sn.lower()
                rows = [x for x in rows if snl in (x.get("student") or "").lower() or (x.get("student") or "").lower().split()[0] in snl]
            return {"type": "advisor_attendance", "data": {"rows": rows, "student_filter": sn}}
        if ctype == "advisor_tasks":
            items = client.advisor_tasks()
            sn = str(extra.get("student_name") or "").strip()
            if sn:
                snl = sn.lower()
                items = [x for x in items if snl in (x.get("student_name") or "").lower() or (x.get("student_name") or "").lower().split()[0] in snl]
            return {"type": "tasks", "data": {"items": items, "role": "advisor", "student_filter": sn}}
        if ctype == "advisor_reviews":
            rd = client.advisor_reviews()
            sn = str(extra.get("student_name") or "").strip()
            if sn:
                snl = sn.lower()
                filt = [x for x in (rd.get("items") or []) if snl in (x.get("student_name") or "").lower() or (x.get("student_name") or "").lower().split()[0] in snl]
                avg = round(sum(i["pct"] for i in filt) / len(filt), 1) if filt else 0.0
                rd = {"avgPct": avg, "count": len(filt), "nextReview": None, "items": filt, "student_filter": sn}
            return {"type": "review_history", "data": rd}
        if ctype == "advisor_scheduled_reviews":
            items = client.advisor_scheduled_reviews()
            sn = str(extra.get("student_name") or "").strip()
            if sn:
                snl = sn.lower()
                items = [x for x in items if snl in (x.get("student_name") or "").lower() or (x.get("student_name") or "").lower().split()[0] in snl]
            return {"type": "advisor_scheduled_reviews", "data": {"items": items, "student_filter": sn}}
        if ctype == "advisor_morning_sessions":
            ms = client.advisor_morning_sessions()
            sn = str(extra.get("student_name") or "").strip()
            items = ms.get("items") or []
            if sn:
                snl = sn.lower()
                items = [x for x in items if snl in (x.get("student_name") or "").lower() or (x.get("student_name") or "").lower().split()[0] in snl]
            return {"type": "advisor_morning_sessions", "data": {"items": items, "wa_status": ms.get("wa_status") or {}, "student_filter": sn}}
        if ctype == "advisor_softskills":
            return {"type": "advisor_softskills", "data": {"sessions": client.advisor_softskills()}}
        if ctype == "advisor_courses":
            return {"type": "advisor_courses", "data": client.advisor_courses()}
    except BridgeonAuthError:
        return {"type": "auth_error", "data": {}}
    except Exception as e:
        return {"type": "error", "data": {"message": str(e)[:180]}}
    return None


STUDENT_FAST_INTENTS = [
    ("chat_thread", r"\b(my messages?|read.*messages?|check.*messages?|inbox|chat with advisor|advisor.*message)\b|മെസ്സേജ്"),
    ("leave_history", r"\b(my leaves?|leave status|leave history|leave requests?)\b|ലീവ്"),
    ("profile", r"\b(my profile|my details|about me|who am i|my advisor|my batch|my branch|my info)\b|പ്രൊഫൈൽ"),
    ("live_tracking", r"\b(hours?|breaks?|brakes?|spend|shift|9\s*to\s*5|remaining|time left|how long|campus tracking|live tracking)\b"),
    ("attendance", r"\b(attendance|present|absent|punch|check ?in|check ?out)\b|അറ്റൻഡൻസ്|ഹാജർ"),
    ("syllabus", r"\b(syllabus|sylbus|my courses?|enrolled courses?|current week|daily topics?|learning path)\b|സിലബസ്|കോഴ്സ്"),
    ("review_history", r"\b(review|reviews|next review|my scores|marks|reviewer)\b|റിവ്യൂ"),
    ("tasks", r"\b(my tasks?|pending tasks?|assignments?|projects?|kanban)\b|ടാസ്ക്"),
    ("feedback", r"\b(feedback|reflections?|self[- ]?assessment)\b|ഫീഡ്ബാക്ക്"),
    ("softskills", r"\b(soft[- ]?skills?|sessions?)\b|സോഫ്റ്റ്|സെഷൻ"),
    ("leaderboard", r"\b(leaderboard|my rank|ranking|points|position)\b|റാങ്ക്"),
    ("fees", r"\b(fees?|dues?|instalments?|installments?|balance|receipts?)\b|ഫീസ്"),
    ("notifications", r"\b(notifications?|alerts?|announcements?)\b|നോട്ടിഫിക്കേഷൻ"),
    ("dashboard", r"\b(dashboard|overview|my status|summary)\b"),
]

ADVISOR_FAST_INTENTS = [
    ("advisor_inbox", r"\b(messages?|inbox|unread|chats?|conversations?)\b|മെസ്സേജ്"),
    ("advisor_leaves", r"\b(leaves?|leave requests?|pending leaves?|approvals?)\b|ലീവ്"),
    ("advisor_students", r"\b(my students?|student roster|all students?|student list|directory|learners?)\b|സ്റ്റുഡന്റ്"),
    ("advisor_attendance", r"\b(attendance|who is present|campus presence|check ?in)\b|അറ്റൻഡൻസ്"),
    ("advisor_tasks", r"\b(tasks?|submissions?|review board|assignments?)\b|ടാസ്ക്"),
    ("advisor_scheduled_reviews", r"\b(scheduled reviews?|upcoming reviews?|assigned reviews?|next week reviews?)\b"),
    ("advisor_morning_sessions", r"\b(morning sessions?|morning speech|morning roster|who is speaking)\b"),
    ("advisor_reviews", r"\b(reviews?|reports?|scores?)\b|റിവ്യൂ"),
    ("advisor_softskills", r"\b(soft[- ]?skills?|sessions?)\b|സോഫ്റ്റ്"),
    ("fees", r"\b(fees?|dues?|ledger|payments?)\b|ഫീസ്"),
    ("advisor_courses", r"\b(courses?|syllabus|catalogue|catalog)\b|കോഴ്സ്"),
    ("notifications", r"\b(notifications?|alerts?)\b|നോട്ടിഫിക്കേഷൻ"),
    ("advisor_dashboard", r"\b(dashboard|overview|summary|status)\b"),
]


class Agent:
    def __init__(self, client: BridgeonClient, model: str = "qwen2.5:7b"):
        self.client = client
        self.role = getattr(client, "role", "student")
        self.model = model
        self.history: list[dict] = []
        self.pending_action: dict | None = None
        self.active_kpi_filters: dict = {}

    def set_kpi_filters(self, filters: dict | None) -> None:
        self.active_kpi_filters = dict(filters or {})

    def reset(self) -> None:
        self.history = []
        self.pending_action = None

    def reset(self) -> None:
        self.history = []
        self.pending_action = None

    def _first_name(self) -> str:
        n = (self.client.user_name or "").strip()
        return n.split()[0] if n else ""

    def _lang_command(self, text: str) -> str | None:
        t = (text or "").lower().strip()
        for lang, pat in LANG_COMMANDS:
            if re.search(pat, t, re.I):
                return lang
        return None

    @staticmethod
    def _to_openai_messages(messages: list[dict]) -> list[dict]:
        """Convert internal messages to strict OpenAI/Groq format (preserving tool_call_id & JSON string args)."""
        out: list[dict] = []
        for idx, m in enumerate(messages):
            role = m.get("role") or "user"
            if role == "assistant" and m.get("tool_calls"):
                norm_tcs = []
                for j, tc in enumerate(m.get("tool_calls") or []):
                    fn = (tc or {}).get("function") or {}
                    raw_args = fn.get("arguments")
                    arg_str = raw_args if isinstance(raw_args, str) else json.dumps(raw_args or {}, ensure_ascii=False)
                    norm_tcs.append({
                        "id": tc.get("id") or f"call_{idx}_{j}",
                        "type": "function",
                        "function": {"name": fn.get("name") or "", "arguments": arg_str},
                    })
                out.append({"role": "assistant", "content": m.get("content") or "", "tool_calls": norm_tcs})
            elif role == "tool":
                out.append({
                    "role": "tool",
                    "tool_call_id": m.get("tool_call_id") or f"call_{max(0, idx - 1)}_0",
                    "content": str(m.get("content") or "{}"),
                })
            else:
                out.append({"role": role, "content": str(m.get("content") or "")})
        return out

    def _chat_groq(self, messages: list[dict], tool_list: list[dict] | None, max_tokens: int) -> dict | None:
        """
        Groq Cloud LLM Engine with automatic per-model cascade:
          1. qwen/qwen3.8-27b     (~450 t/s, Qwen reasoning/tool-use)
          2. openai/gpt-oss-20b   (~1000 t/s, ultra-fast production fallback)
          3. openai/gpt-oss-120b  (~500 t/s, flagship production fallback)
        """
        gkey = os.getenv("GROQ_API_KEY", "").strip()
        if not gkey:
            return None

        primary = os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b").strip()
        cascade: list[str] = []
        for mname in (primary, "qwen/qwen3.8-27b", "openai/gpt-oss-20b", "openai/gpt-oss-120b"):
            if mname and mname not in cascade:
                cascade.append(mname)

        oai_msgs = self._to_openai_messages(messages)
        last_err = ""
        for model_id in cascade:
            body: dict[str, Any] = {
                "model": model_id,
                "messages": oai_msgs,
                "temperature": 0.25,
                # Reasoning models (Qwen3.8 / GPT-OSS) need a little headroom when thinking internally
                "max_tokens": max(max_tokens, 420),
            }
            if tool_list:
                body["tools"] = tool_list
                body["tool_choice"] = "auto"

            try:
                req = urllib.request.Request(
                    "https://api.groq.com/openai/v1/chat/completions",
                    data=json.dumps(body).encode("utf-8"),
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": f"Bearer {gkey}",
                        "User-Agent": "BridgeonLynx/18",
                    },
                )
                with urllib.request.urlopen(req, timeout=14) as r:
                    j = json.loads(r.read().decode("utf-8"))
                    msg = ((j.get("choices") or [{}])[0]).get("message") or {}
                    norm_tcs = []
                    for ti, tc in enumerate(msg.get("tool_calls") or []):
                        fn = (tc.get("function") or {})
                        norm_tcs.append({
                            "id": tc.get("id") or f"call_g_{ti}",
                            "type": "function",
                            "function": {"name": fn.get("name"), "arguments": fn.get("arguments") or "{}"},
                        })
                    return {"message": {"content": msg.get("content") or "", "tool_calls": norm_tcs}, "model_used": model_id}
            except urllib.error.HTTPError as he:
                try:
                    err_body = he.read().decode("utf-8", errors="ignore")[:220]
                except Exception:
                    err_body = str(he)
                last_err = f"{model_id} HTTP {he.code}: {err_body}"
                print(f"[lynx-groq] {last_err}", file=sys.stderr, flush=True)
                continue
            except Exception as e:
                last_err = f"{model_id}: {e}"
                print(f"[lynx-groq] {last_err}", file=sys.stderr, flush=True)
                continue
        if last_err:
            raise RuntimeError(f"Groq cascade failed: {last_err}")
        return None

    def _chat(self, messages: list[dict], tools: bool | list[dict] = False, max_tokens: int = 160, timeout: int = 22) -> dict:
        if isinstance(tools, list):
            tool_list = tools
        elif tools:
            tool_list = admin_tool_schema() if self.role == "admin" else (advisor_tool_schema() if self.role == "advisor" else student_tool_schema())
        else:
            tool_list = []
        groq_res = self._chat_groq(messages, tool_list, max_tokens)
        if groq_res is not None:
            return groq_res

        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "keep_alive": "60m",
            "options": {"temperature": 0.25, "num_ctx": 2048, "num_predict": max_tokens, "num_gpu": 99},
        }
        if tool_list:
            body["tools"] = tool_list

        last_err: Exception | None = None
        with _OLLAMA_LOCK:
            for attempt in range(2):
                try:
                    if attempt == 0 and not _ollama_alive(1.2):
                        _ensure_ollama_alive(force_restart=False)
                    req = urllib.request.Request(
                        "http://127.0.0.1:11434/api/chat",
                        data=json.dumps(body).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                    )
                    with urllib.request.urlopen(req, timeout=timeout) as r:
                        return json.loads(r.read().decode("utf-8"))
                except Exception as e:
                    last_err = e
                    if not _ollama_alive(1.5):
                        _ensure_ollama_alive(force_restart=True)
                    body.pop("tools", None)
                    if len(body["messages"]) > 4:
                        body["messages"] = [body["messages"][0]] + body["messages"][-3:]
                    timeout = 18
        raise last_err or RuntimeError("Ollama unreachable")

    @staticmethod
    def _clean(content: str) -> str:
        s = content or ""
        s = re.sub(r"<think>.*?</think>", "", s, flags=re.S)
        s = re.sub(r"<think>.*$", "", s, flags=re.S).replace("</think>", "")
        s = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", s)
        s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)
        s = re.sub(r"https?://\S+", "", s)
        s = re.sub(r"[*_#`]+", "", s)
        s = s.replace("{", " ").replace("}", " ")
        s = re.sub(r"(?:Let'?s|I'?ll|I will|Using|Calling)\s+(?:use|call|open|show)\s+(?:the\s+)?(?:visual[_ ]explainer|tool|function)[^.!?]*[.!?]?", "", s, flags=re.I)
        return re.sub(r"\s+", " ", s).strip()

    @staticmethod
    def _keep_concise(text: str, max_sentences: int = 3, max_chars: int = 290) -> str:
        s = (text or "").strip()
        if len(s) <= max_chars:
            return s
        out = ""
        for sent in re.split(r"(?<=[.!?])\s+", s)[:max_sentences]:
            if len(out) + len(sent) + 1 <= max_chars:
                out = (out + " " + sent).strip()
            else:
                break
        return out or (s[:max_chars].rsplit(" ", 1)[0] + ".")

    # ==================== QUICK CARD BUTTON ACTIONS ====================
    def quick_action(self, act: str, params: dict, reply_lang: str = "en") -> dict:
        t0 = time.time()
        ml = reply_lang == "ml"
        try:
            if act == "send_chat":
                msg_txt = (params.get("message") or "").strip()
                if not msg_txt:
                    raise BridgeonError("Message cannot be empty.")
                if self.role == "advisor":
                    sid = int(params["student_id"])
                    self.client.advisor_send_message(sid, msg_txt)
                    comp = build_component("chat_thread", self.client, {"student_id": sid})
                    st_name = (comp or {}).get("data", {}).get("student_name") or "the student"
                    msg_en = f"Message sent to {st_name}."
                    msg_ml = f"{st_name}-ന് മെസ്സേജ് അയച്ചു."
                else:
                    self.client.student_send_message(msg_txt)
                    comp = build_component("chat_thread", self.client)
                    msg_en = "Message sent to your advisor."
                    msg_ml = "അഡ്വൈസർക്ക് മെസ്സേജ് അയച്ചു."
                return {"message": msg_ml if ml else msg_en, "reply_language": reply_lang, "components": [comp] if comp else [], "took_ms": int((time.time() - t0) * 1000)}

            if act == "open_chat" and self.role == "advisor":
                sid = int(params["student_id"])
                comp = build_component("chat_thread", self.client, {"student_id": sid})
                d = (comp or {}).get("data") or {}
                nm = d.get("student_name") or "student"
                msgs = d.get("messages") or []
                last = msgs[-1]["message"][:90] if msgs else "No messages yet."
                msg_en = f"Opened {nm}'s chat. Latest message: {last}"
                msg_ml = _translate(msg_en, "en", "ml") or msg_en
                return {"message": msg_ml if ml else msg_en, "reply_language": reply_lang, "components": [comp] if comp else [], "took_ms": int((time.time() - t0) * 1000)}

            if act == "leave_decision" and self.role == "advisor":
                lid = int(params["leave_id"])
                dec = "Approved" if "approv" in str(params.get("decision", "")).lower() else "Rejected"
                note = str(params.get("advisor_note") or "").strip()
                self.client.advisor_decide_leave(lid, dec, note)
                comp = build_component("advisor_leaves", self.client)
                msg_en = f"Done! Leave request {dec.lower()}."
                msg_ml = f"ശരി! ലീവ് അപേക്ഷ {'അംഗീകരിച്ചു' if dec == 'Approved' else 'നിരസിച്ചു'}."
                return {"message": msg_ml if ml else msg_en, "reply_language": reply_lang, "components": [comp] if comp else [], "took_ms": int((time.time() - t0) * 1000)}

            if act == "complete_lesson" and self.role == "student":
                self.client.mark_lesson_complete(int(params["lesson_id"]))
                comp = build_component("syllabus", self.client)
                msg_en = "Nice work! Marked that daily topic complete."
                msg_ml = "കൊള്ളാം! ആ ടോപ്പിക് പൂർത്തിയായതായി മാർക്ക് ചെയ്തു."
                return {"message": msg_ml if ml else msg_en, "reply_language": reply_lang, "components": [comp] if comp else [], "took_ms": int((time.time() - t0) * 1000)}

            if act == "finish_week" and self.role == "student":
                self.client.finish_week(int(params["module_id"]))
                comp = build_component("syllabus", self.client)
                msg_en = "Awesome! Week completed and the next week is unlocked."
                msg_ml = "സൂപ്പർ! ഈ ആഴ്ച പൂർത്തിയായി, അടുത്ത ആഴ്ച അൺലോക്ക് ചെയ്തു."
                return {"message": msg_ml if ml else msg_en, "reply_language": reply_lang, "components": [comp] if comp else [], "took_ms": int((time.time() - t0) * 1000)}

            if act == "mark_notifs_read":
                self.client.mark_notifications_read()
                comp = build_component("notifications", self.client)
                msg_en = "All notifications marked as read."
                msg_ml = "എല്ലാ നോട്ടിഫിക്കേഷനുകളും വായിച്ചതായി മാർക്ക് ചെയ്തു."
                return {"message": msg_ml if ml else msg_en, "reply_language": reply_lang, "components": [comp] if comp else [], "took_ms": int((time.time() - t0) * 1000)}

            return {"message": "Action completed.", "reply_language": reply_lang, "components": [], "took_ms": int((time.time() - t0) * 1000)}
        except BridgeonError as e:
            err = str(e)
            return {"message": _translate(err, "en", "ml") if ml else err, "reply_language": reply_lang, "components": [{"type": "action_result", "data": {"ok": False, "title": "Action Failed", "detail": err}}], "took_ms": int((time.time() - t0) * 1000)}

    # ==================== CONFIRM / EXECUTE PENDING ACTION ====================
    def execute_pending_action(self, confirm: bool, reply_lang: str = "en", custom_text: str | None = None) -> dict:
        t0 = time.time()
        ml = reply_lang == "ml"
        act = self.pending_action
        self.pending_action = None
        if not act:
            msg = "ഇപ്പോൾ കൺഫേം ചെയ്യാൻ ഒന്നുമില്ല." if ml else "There is no pending action to confirm."
            return {"message": msg, "reply_language": reply_lang, "components": [], "took_ms": int((time.time() - t0) * 1000)}
        if not confirm:
            msg = "ശരി, ക്യാൻസൽ ചെയ്തു." if ml else "Okay, cancelled that action."
            return {"message": msg, "reply_language": reply_lang, "components": [], "took_ms": int((time.time() - t0) * 1000)}

        kind = act["kind"]
        p = act["params"]
        try:
            if kind == "request_leave":
                if custom_text and custom_text.strip():
                    p["description"] = custom_text.strip()[:280]
                self.client.request_leave(p["dates"], p["leave_type"], p["description"])
                dlbl = ", ".join(_fmt_date(x) for x in p["dates"])
                msg_en = f"Done! Submitted your {p['leave_type'].lower()} leave for {dlbl} live on Bridgeon."
                msg_ml = f"ശരി! {len(p['dates'])} ദിവസത്തേക്കുള്ള ലീവ് അപേക്ഷ ബ്രിഡ്ജോണിൽ സബ്മിറ്റ് ചെയ്തു."
                comp = {"type": "action_result", "data": {"ok": True, "title": "Leave Submitted Live", "detail": f"{p['leave_type']} ({len(p['dates'])}d) · {dlbl} · {p['description']}"}}
            elif kind == "cancel_leave":
                self.client.cancel_leave(p["leave_id"])
                msg_en = "Done! Cancelled your pending leave request."
                msg_ml = "ശരി! നിങ്ങളുടെ ലീവ് അപേക്ഷ ക്യാൻസൽ ചെയ്തു."
                comp = {"type": "action_result", "data": {"ok": True, "title": "Leave Cancelled", "detail": p.get("label", "Removed")}}
            elif kind == "student_send_message":
                body = (custom_text or p["message"]).strip()
                self.client.student_send_message(body)
                msg_en = f"Sent your message to {p.get('advisor_name') or 'your advisor'}."
                msg_ml = "അഡ്വൈസർക്ക് മെസ്സേജ് അയച്ചു."
                comp = build_component("chat_thread", self.client)
            elif kind == "advisor_send_message":
                body = (custom_text or p["message"]).strip()
                self.client.advisor_send_message(p["student_id"], body)
                msg_en = f"Sent your message to {p['student_name']}."
                msg_ml = f"{p['student_name']}-ന് മെസ്സേജ് അയച്ചു."
                comp = build_component("chat_thread", self.client, {"student_id": p["student_id"]})
            elif kind == "leave_decision":
                note = (custom_text if custom_text is not None else p.get("advisor_note", "")).strip()
                self.client.advisor_decide_leave(p["leave_id"], p["decision"], note)
                msg_en = f"Done! {p['decision']} {p['student_name']}'s leave request."
                msg_ml = f"ശരി! {p['student_name']}-ന്റെ ലീവ് അപേക്ഷ {'അംഗീകരിച്ചു' if p['decision']=='Approved' else 'നിരസിച്ചു'}."
                comp = build_component("advisor_leaves", self.client)
            elif kind == "save_attendance":
                self.client.advisor_save_attendance(p["student_id"], p["attendance_date"], p["status"], p.get("check_in", ""), p.get("check_out", ""), (custom_text or p.get("remarks", "")).strip())
                msg_en = f"Marked {p['student_name']} as {p['status']} for {_fmt_date(p['attendance_date'])}."
                msg_ml = f"{p['student_name']}-ന്റെ ഹാജർ {p['status']} ആയി രേഖപ്പെടുത്തി."
                comp = build_component("advisor_attendance", self.client)
            elif kind == "create_task":
                self.client.advisor_create_task(p["student_id"], p["title"], (custom_text or p.get("description", "")).strip(), p.get("due_date", ""))
                msg_en = f"Assigned '{p['title']}' to {p['student_name']}."
                msg_ml = f"{p['student_name']}-ന് പുതിയ ടാസ്ക് അസൈൻ ചെയ്തു."
                comp = build_component("advisor_tasks", self.client)
            elif kind == "review_task":
                self.client.advisor_review_task(p["task_id"], p["status"], (custom_text or p.get("advisor_feedback", "")).strip())
                msg_en = f"Updated task '{p['title']}' to {p['status']}."
                msg_ml = f"ടാസ്ക് സ്റ്റാറ്റസ് {p['status']} ആക്കി മാറ്റി."
                comp = build_component("advisor_tasks", self.client)
            elif kind == "submit_task":
                self.client.submit_task(p["task_id"], p["repository_url"], (custom_text or p.get("submission_note", "")).strip())
                msg_en = f"Submitted '{p['title']}' for advisor review."
                msg_ml = "ടാസ്ക് റിവ്യൂവിനായി സബ്മിറ്റ് ചെയ്തു."
                comp = build_component("tasks", self.client)
            elif kind == "create_review":
                self.client.advisor_create_review(
                    p["student_id"], p["title"], p["week"], p["review_date"], p["reviewer_name"],
                    p["technical_score"], p["task_score"], p["attendance_score"], p["discipline_score"],
                    (custom_text or p.get("reviewer_feedback", "")).strip(), p.get("remarks", ""),
                )
                msg_en = f"Published {p['student_name']}'s review report (reviewed by {p['reviewer_name']})."
                msg_ml = f"{p['student_name']}-ന്റെ റിവ്യൂ റിപ്പോർട്ട് പബ്ലിഷ് ചെയ്തു."
                comp = build_component("advisor_reviews", self.client)
            elif kind == "schedule_review":
                self.client.advisor_schedule_review(
                    p["student_id"], p["title"], p["scheduled_date"], p.get("week", ""),
                    p.get("reviewer_name", ""), (custom_text or p.get("notes", "")).strip(),
                )
                msg_en = f"Assigned upcoming review '{p['title']}' for {p['student_name']} on {_fmt_date(p['scheduled_date'])}."
                msg_ml = f"{p['student_name']}-ന് {_fmt_date(p['scheduled_date'])}-ന് അടുത്ത റിവ്യൂ അസൈൻ ചെയ്തു."
                comp = build_component("advisor_scheduled_reviews", self.client)
            elif kind == "update_scheduled_review":
                self.client.advisor_update_scheduled_review(p["scheduled_id"], p["status"])
                msg_en = f"Marked {p['student_name']}'s scheduled review '{p['title']}' as {p['status']}."
                msg_ml = f"{p['student_name']}-ന്റെ ഷെഡ്യൂൾ ചെയ്ത റിവ്യൂ {p['status']} ആക്കി മാറ്റി."
                comp = build_component("advisor_scheduled_reviews", self.client)
            elif kind == "create_session":
                self.client.advisor_create_session(p["title"], p["category"], p["starts_at"], p.get("trainer", ""), p.get("location", ""))
                msg_en = f"Scheduled soft-skills session '{p['title']}'."
                msg_ml = "സോഫ്റ്റ് സ്കിൽ സെഷൻ ഷെഡ്യൂൾ ചെയ്തു."
                comp = build_component("advisor_softskills", self.client)
            elif kind == "assign_morning_session":
                topic_val = (custom_text or p["topic"]).strip()
                res_m = self.client.advisor_assign_morning_session(
                    p["student_id"], p["session_date"], p["session_type"], topic_val, p.get("notes", "").strip()
                )
                msg_en = res_m.get("flash") or f"Assigned morning {p['session_type']} ({topic_val}) to {p['student_name']}."
                msg_ml = f"{p['student_name']}-ന് മോണിംഗ് സെഷൻ അസൈൻ ചെയ്തു, വാട്ട്സ്ആപ്പ് റിമൈൻഡർ അയച്ചു."
                comp = build_component("advisor_morning_sessions", self.client)
            elif kind == "create_fee":
                self.client.advisor_create_fee(p["student_id"], p["label"], p["amount"], p.get("fine", 0), p.get("due_date", ""))
                msg_en = f"Added fee record of {int(p['amount'])} rupees for {p['student_name']}."
                msg_ml = f"{p['student_name']}-ന് ഫീസ് റെക്കോർഡ് ചേർത്തു."
                comp = build_component("fees", self.client)
            elif kind == "create_feedback":
                self.client.advisor_create_feedback(p["student_id"], p["title"], (custom_text or p.get("description", "")).strip(), p.get("due_date", ""))
                msg_en = f"Assigned reflection '{p['title']}' to {p['student_name']}."
                msg_ml = f"{p['student_name']}-ന് ഫീഡ്ബാക്ക് അസൈൻ ചെയ്തു."
                comp = build_component("feedback", self.client)
            elif kind == "create_student":
                self.client.advisor_create_student(p["name"], p["email"], p.get("password", ""), p["course_id"], p.get("batch", "C72"))
                msg_en = f"Created student account for {p['name']} ({p['email']})."
                msg_ml = f"{p['name']} എന്ന വിദ്യാർത്ഥിയുടെ അക്കൗണ്ട് സൃഷ്ടിച്ചു."
                comp = build_component("advisor_students", self.client)
            elif kind == "admin_leave_decision":
                note = (custom_text if custom_text is not None else p.get("advisor_note", "")).strip()
                self.client.admin_decide_leave(p["leave_id"], p["decision"], note)
                msg_en = f"Done! {p['decision']} {p['student_name']}'s leave request."
                msg_ml = f"{p['student_name']}-ന്റെ ലീവ് അപേക്ഷ {p['decision']} ആക്കി."
                comp = {"type": "admin_lms_ops", "data": self.client.admin_live_summary()}
            elif kind == "admin_create_advisor":
                res_msg = self.client.admin_create_advisor(p["name"], p["email"], p.get("password", ""))
                msg_en = res_msg
                msg_ml = f"{p['name']} എന്ന അഡ്വൈസറെ സൃഷ്ടിച്ചു."
                comp = {"type": "action_result", "data": {"ok": True, "title": "Advisor Created", "detail": res_msg}}
            elif kind == "admin_assign_student":
                res_msg = self.client.admin_assign_student(p["student_id"], p.get("advisor_id"), p.get("course_id"))
                msg_en = res_msg
                msg_ml = f"{p['student_name']}-ന്റെ അസൈൻമെന്റ് അപ്ഡേറ്റ് ചെയ്തു."
                comp = {"type": "action_result", "data": {"ok": True, "title": "Student Assigned", "detail": res_msg}}
            elif kind == "admin_toggle_user":
                res_msg = self.client.admin_toggle_user(p["user_id"])
                msg_en = res_msg
                msg_ml = f"{p['user_name']}-ന്റെ അക്കൗണ്ട് സ്റ്റാറ്റസ് മാറ്റി."
                comp = {"type": "action_result", "data": {"ok": True, "title": "Account Status Updated", "detail": res_msg}}
            elif kind == "admin_create_course":
                res_msg = self.client.admin_create_course(p["name"], p.get("duration", "10 weeks"), p.get("description", ""))
                msg_en = res_msg
                msg_ml = f"{p['name']} എന്ന കോഴ്സ് സൃഷ്ടിച്ചു."
                comp = {"type": "action_result", "data": {"ok": True, "title": "Course Created", "detail": res_msg}}
            elif kind == "admin_create_fee":
                res_msg = self.client.admin_create_fee(p["student_id"], p["label"], p["amount"], 0.0, p.get("due_date", ""))
                msg_en = res_msg
                msg_ml = f"{p['student_name']}-ന് ഫീസ് ചേർത്തു."
                comp = {"type": "action_result", "data": {"ok": True, "title": "Fee Record Added", "detail": res_msg}}
            elif kind == "admin_mark_fee_paid":
                res_msg = self.client.admin_mark_fee_paid(p["fee_id"])
                msg_en = res_msg
                msg_ml = f"{p['student_name']}-ന്റെ ഫീസ് പെയ്ഡ് ആക്കി."
                comp = {"type": "action_result", "data": {"ok": True, "title": "Fee Marked Paid", "detail": res_msg}}
            else:
                msg_en, msg_ml, comp = "Action completed.", "പൂർത്തിയായി.", None

            msg = msg_ml if ml else msg_en
            self._remember("confirm", msg_en)
            return {"message": msg, "reply_language": reply_lang, "components": [comp] if comp else [], "took_ms": int((time.time() - t0) * 1000)}
        except BridgeonError as e:
            err = str(e)
            msg = _translate(f"Bridgeon rejected that request: {err}", "en", "ml") if ml else f"Bridgeon rejected that request: {err}"
            return {"message": msg, "reply_language": reply_lang, "components": [{"type": "action_result", "data": {"ok": False, "title": "Action Failed", "detail": err}}], "took_ms": int((time.time() - t0) * 1000)}

    # ==================== FAST SPOKEN SUMMARIES ====================
    def _fast_reply(self, ctype: str, d: dict, reply_lang: str) -> str:
        ml = reply_lang == "ml"
        if ctype == "dashboard":
            nr = d.get("nextReview")
            nr_date = (nr.get("scheduled_date") or nr.get("dateFmt")) if nr else ""
            nr_txt = f" Next review: {nr.get('title')} on {nr_date}." if nr else ""
            return (
                f"അറ്റൻഡൻസ് {d.get('attendance_pct', 0)} ശതമാനം, റിവ്യൂ ശരാശരി {d.get('review_avg', 0)} ശതമാനം, കോഴ്സ് {d.get('course_pct', 0)} ശതമാനം പൂർത്തിയായി."
                if ml else f"You're at {d.get('attendance_pct', 0)}% attendance, {d.get('review_avg', 0)}% review average, and {d.get('course_pct', 0)}% in {d.get('course') or 'your course'}.{nr_txt}"
            )
        if ctype == "live_tracking":
            lt = d.get("live_tracking") or d
            if not lt:
                return "Live campus tracking is currently unavailable."
            rem_s = int(lt.get("study_remaining_minutes") or 0)
            rh, rm = divmod(rem_s, 60)
            rem_str = f"{rh}h {rm}m" if rh else f"{rm} minutes"
            done_s = int(lt.get("study_completed_minutes") or 0)
            dh, dm = divmod(done_s, 60)
            done_str = f"{dh}h {dm}m" if dh else f"{dm}m"
            brem = int(lt.get("break_remaining_minutes") or 0)
            st_lbl = lt.get("state") or lt.get("status") or "Active"
            t_lbl = lt.get("time_ist") or lt.get("current_time_ist") or "IST"
            if lt.get("is_weekend") or lt.get("is_sunday"):
                return (
                    "ഇന്ന് ഞായറാഴ്ചയാണ് — ക്യാമ്പസ് ഷിഫ്റ്റോ ബ്രേക്കുകളോ ഇന്ന് ഇല്ല."
                    if ml else f"Today is {lt.get('weekday')} (Weekly Off) — no campus shift or break hours today."
                )
            return (
                f"9:00 AM–5:00 PM ഷിഫ്റ്റിൽ ({st_lbl} · {t_lbl}) ഇന്ന് ഇനി {rem_str} പഠന സമയവും {brem} മിനിറ്റ് ബ്രേക്കും ബാക്കിയുണ്ട് (ആകെ ബ്രേക്ക് 90 മിനിറ്റ്: 1:00–2:30 PM)."
                if ml else f"Live tracking ({t_lbl} · {st_lbl}): {done_str} completed and {rem_str} of study time remaining today (9:00 AM–5:00 PM shift), with {brem} minutes of break left (daily break allowance is 1 hr 30 min from 1:00 PM to 2:30 PM)."
            )
        if ctype == "profile":
            if self.role == "advisor":
                return (
                    f"നിങ്ങൾ {d.get('name')}, {d.get('assigned_count', 0)} വിദ്യാർത്ഥികളെ കൈകാര്യം ചെയ്യുന്നു."
                    if ml else f"You're signed in as Advisor {d.get('name')} managing {d.get('assigned_count', 0)} assigned students."
                )
            return (
                f"നിങ്ങൾ {d.get('name')}, ബാച്ച് {d.get('batch')}, {d.get('course')}, അഡ്വൈസർ {d.get('advisor')}."
                if ml else f"Here's your profile — {d.get('name')}, Batch {d.get('batch')}, studying {d.get('course')} under Advisor {d.get('advisor')}."
            )
        if ctype == "attendance":
            return (
                f"നിങ്ങളുടെ അറ്റൻഡൻസ് {d.get('pct', 0)} ശതമാനമാണ് — {d.get('present', 0)} ദിവസം പ്രസന്റ്."
                if ml else f"Your attendance rate is {d.get('pct', 0)}% with {d.get('present', 0)} present days and {d.get('late', 0)} late entries."
            )
        if ctype == "leave_history":
            items = d.get("items") or []
            pend = sum(1 for i in items if str(i.get("status", "")).lower() == "pending")
            return (
                f"ആകെ {len(items)} ലീവ് അപേക്ഷകളുണ്ട്, അതിൽ {pend} എണ്ണം പെൻഡിംഗാണ്."
                if ml else f"You have {len(items)} leave requests on record, with {pend} pending advisor review."
            )
        if ctype == "syllabus":
            wks = d.get("weeks") or []
            op = next((w for w in wks if w.get("status") == "Open"), wks[0] if wks else None)
            wt = (op or {}).get("title") or "your active week"
            return (
                f"നിങ്ങളുടെ ഇപ്പോഴത്തെ കോഴ്സ് {d.get('activeCourse')} ആണ്. {wt} താഴെ തുറന്നിട്ടുണ്ട്."
                if ml else f"You're currently on {d.get('activeCourse')} — {wt} is expanded below with all daily topics."
            )
        if ctype == "tasks":
            items = d.get("items") or []
            pend = sum(1 for i in items if str(i.get("status", "")).lower() in ("pending", "in progress", "submitted"))
            return (
                f"ആകെ {len(items)} ടാസ്കുകളുണ്ട്, {pend} എണ്ണം ആക്ടീവാണ്."
                if ml else f"There are {len(items)} tasks on the board, with {pend} active or awaiting review."
            )
        if ctype == "review_history":
            items = d.get("items") or []
            nr = d.get("nextReview")
            nr_date = (nr.get("scheduled_date") or nr.get("dateFmt")) if nr else ""
            nr_txt = f" Next scheduled review is {nr.get('title')} ({nr.get('week') or 'Upcoming'}) on {nr_date}." if nr else ""
            if not items:
                return ("റിവ്യൂ റിപ്പോർട്ടുകൾ ഒന്നുമില്ല." if ml else f"No review reports found yet.{nr_txt}")
            top = items[0]
            return (
                f"ശരാശരി റിവ്യൂ സ്കോർ {d.get('avgPct', 0)} ശതമാനമാണ്. അവസാനത്തെ വീക്ക് {top.get('week')} റിവ്യൂ {top.get('reviewer')} ആണ് ചെയ്തത്."
                if ml else f"Review average is {d.get('avgPct', 0)}% across {d.get('count', len(items))} reports. Latest was Week {top.get('week')} at {top.get('pct')}% reviewed by {top.get('reviewer')}.{nr_txt}"
            )
        if ctype == "advisor_scheduled_reviews":
            items = d.get("items") or []
            pend = [x for x in items if x.get("status") == "Scheduled"]
            if not items:
                return "ഷെഡ്യൂൾ ചെയ്ത റിവ്യൂകൾ ഒന്നുമില്ല." if ml else "No scheduled upcoming reviews found."
            nxt = pend[0] if pend else items[0]
            return (
                f"{len(pend)} അപ്കമിംഗ് റിവ്യൂകൾ ഷെഡ്യൂൾ ചെയ്തിട്ടുണ്ട്."
                if ml else f"You have {len(pend)} scheduled review{'s' if len(pend)!=1 else ''} upcoming. Next: {nxt.get('student_name')} — {nxt.get('title')} on {nxt.get('dateFmt')}."
            )
        if ctype == "advisor_morning_sessions":
            items = d.get("items") or []
            if not items:
                return "മോണിംഗ് സെഷനുകൾ ഒന്നും അസൈൻ ചെയ്തിട്ടില്ല." if ml else "No morning sessions assigned yet."
            m0 = items[0]
            return (
                f"അടുത്ത മോണിംഗ് സെഷൻ {m0.get('student_name')}-നാണ് ({m0.get('session_date')})."
                if ml else f"Latest morning session: {m0.get('student_name')} ({m0.get('session_type')}: {m0.get('topic')}) on {m0.get('session_date')} · WhatsApp: {m0.get('wa_status')}."
            )
        if ctype == "chat_thread":
            msgs = d.get("messages") or []
            who = d.get("student_name") if self.role == "advisor" else d.get("advisor_name")
            if not msgs:
                return f"{who}-മായി ഇതുവരെ മെസ്സേജുകൾ ഒന്നുമില്ല." if ml else f"No messages with {who} yet — you can send one right below."
            last = msgs[-1]
            return (
                f"{who}-മായുള്ള ചാറ്റ് തുറന്നു. അവസാന മെസ്സേജ്: {last.get('message', '')[:80]}"
                if ml else f"Opened your chat with {who}. Latest from {last.get('sender_name')}: {last.get('message', '')[:100]}"
            )
        if ctype == "advisor_dashboard":
            return (
                f"നിങ്ങൾക്ക് {d.get('students_count', 0)} വിദ്യാർത്ഥികളും {d.get('pending_leaves', 0)} പെൻഡിംഗ് ലീവുകളും {d.get('tasks_to_review', 0)} ടാസ്കുകളും റിവ്യൂ ചെയ്യാനുണ്ട്."
                if ml else f"You manage {d.get('students_count', 0)} students, with {d.get('pending_leaves', 0)} pending leaves and {d.get('tasks_to_review', 0)} task submissions to review."
            )
        if ctype == "advisor_students":
            st = d.get("students") or []
            names = ", ".join(s["name"] for s in st[:4])
            return (
                f"നിങ്ങൾക്ക് {len(st)} വിദ്യാർത്ഥികളുണ്ട്: {names}."
                if ml else f"You have {len(st)} assigned students: {names}. Tap any student to message or inspect."
            )
        if ctype == "advisor_inbox":
            convs = d.get("conversations") or []
            unr = sum(int(c.get("unread") or 0) for c in convs)
            return (
                f"ഇൻബോക്സിൽ {len(convs)} വിദ്യാർത്ഥികളുടെ ചാറ്റുകളുണ്ട്, {unr} വായിക്കാത്ത മെസ്സേജുകളുണ്ട്."
                if ml else f"Your inbox has {len(convs)} student threads with {unr} unread message{'s' if unr != 1 else ''}. Tap any student to open their chat."
            )
        if ctype == "advisor_leaves":
            items = d.get("items") or []
            pend = [i for i in items if i.get("decidable")]
            sf = d.get("student_filter") or ""
            if sf:
                if not items:
                    return f"{sf}-ന്റെ ലീവ് അപേക്ഷകൾ ഒന്നും കണ്ടില്ല." if ml else f"{sf} has no leave requests on record."
                if pend:
                    p0 = pend[0]
                    return (
                        f"{sf}-ന് {len(pend)} പെൻഡിംഗ് ലീവ് ഉണ്ട് ({p0.get('dates')}). താഴെ അംഗീകരിക്കാം അല്ലെങ്കിൽ നിരസിക്കാം."
                        if ml else f"{sf} has {len(pend)} pending {p0.get('leave_type', '').lower()} leave for {p0.get('dates')}. Tap Approve or Reject below."
                    )
                return (
                    f"{sf}-ന് ആകെ {len(items)} ലീവ് റെക്കോർഡുകളുണ്ട്, പെൻഡിംഗ് ഒന്നുമില്ല."
                    if ml else f"{sf} has {len(items)} leave record{'s' if len(items)!=1 else ''}, with none pending right now."
                )
            return (
                f"{len(pend)} പെൻഡിംഗ് ലീവ് അപേക്ഷകൾ തീരുമാനത്തിനായി കാത്തിരിക്കുന്നു."
                if ml else f"You have {len(pend)} pending leave request{'s' if len(pend)!=1 else ''} awaiting approval. Tap Approve or Reject below, or tell me which student to approve."
            )
        if ctype == "advisor_attendance":
            rows = d.get("rows") or []
            sf = d.get("student_filter") or ""
            if sf and rows:
                r0 = rows[0]
                return (
                    f"{sf}-ന്റെ അവസാന അറ്റൻഡൻസ് {r0.get('date')} തീയതി {r0.get('status')} ആണ്."
                    if ml else f"{sf}'s latest attendance on {r0.get('date')} is {r0.get('status')} ({r0.get('check_in')} to {r0.get('check_out')})."
                )
            return (
                f"അവസാന {len(rows)} അറ്റൻഡൻസ് റെക്കോർഡുകൾ താഴെ കാണാം."
                if ml else f"Showing the latest {len(rows)} attendance entries across your students."
            )
        if ctype == "fees":
            sf = d.get("student_filter") or ""
            who = f"{sf}'s " if sf else ""
            if sf and not (d.get("items") or []):
                return f"{sf}-ന് ഫീസ് റെക്കോർഡുകൾ ഒന്നും കണ്ടില്ല." if ml else f"No fee records found for {sf}."
            return (
                f"{sf + '-ന്റെ ' if sf else ''}ബാക്കി ഫീസ് {d.get('totalDue', 0)} രൂപയാണ്."
                if ml else f"{who}total pending fee balance is ₹{d.get('totalDue', 0)} (₹{d.get('totalPaid', 0)} paid so far)."
            )
        if ctype == "leaderboard":
            return (
                f"ലീഡർബോർഡിൽ നിങ്ങൾ #{d.get('rank') or '-'} സ്ഥാനത്താണ്."
                if ml else f"You're ranked #{d.get('rank') or '-'} on the batch leaderboard!"
            )
        if ctype == "softskills":
            up = d.get("upcoming") or []
            if up:
                u0 = up[0]
                return (
                    f"{len(up)} അപ്കമിംഗ് സോഫ്റ്റ് സ്കിൽ സെഷനുണ്ട്: {u0.get('title')} ({u0.get('date_fmt')}). നിങ്ങളുടെ അറ്റൻഡൻസ് {d.get('rate', 0)}% ആണ്."
                    if ml else f"Yes — {len(up)} upcoming soft-skills session{'s' if len(up)!=1 else ''}: {u0.get('title')} on {u0.get('date_fmt')} ({u0.get('trainer') or 'Bridgeon'}). Past attendance is {d.get('rate', 0)}% ({d.get('present', 0)}/{d.get('total', 0)})."
                )
            if d.get("upcoming_query"):
                return (
                    f"നിലവിൽ അപ്കമിംഗ് സോഫ്റ്റ് സ്കിൽ സെഷനുകൾ ഒന്നും ഷെഡ്യൂൾ ചെയ്തിട്ടില്ല. ഇതുവരെയുള്ള അറ്റൻഡൻസ് {d.get('rate', 0)}% ({d.get('present', 0)}/{d.get('total', 0)}) ആണ്."
                    if ml else f"There are no upcoming soft-skills sessions scheduled right now. Your past soft-skills attendance is {d.get('rate', 0)}% ({d.get('present', 0)}/{d.get('total', 0)} sessions)."
                )
            return (
                f"സോഫ്റ്റ് സ്കിൽ അറ്റൻഡൻസ് {d.get('rate', 0)} ശതമാനമാണ് ({d.get('present', 0)}/{d.get('total', 0)})."
                if ml else f"There are no upcoming soft-skills sessions scheduled right now, and your past soft-skills attendance is {d.get('rate', 0)}% across {d.get('total', 0)} sessions."
            )
        if ctype == "notifications":
            items = d.get("items") or []
            unr = sum(1 for i in items if i.get("unread"))
            return (
                f"ആകെ {len(items)} നോട്ടിഫിക്കേഷനുകളുണ്ട്, {unr} പുതിയത്."
                if ml else f"You have {len(items)} notifications, including {unr} unread."
            )
        return "വിവരങ്ങൾ താഴെ കാർഡിൽ കാണാം." if ml else "Here's your live Bridgeon data right below."

    # ==================== MAIN PROCESS PIPELINE ====================
    def process(self, text: str, lang_policy: str = "auto") -> dict:
        t0 = time.time()
        user_lang = detect_language(text)
        reply_lang = "ml" if lang_policy == "ml" else ("en" if lang_policy == "en" else user_lang)

        # 1. Voice language switch (<5ms)
        lc = self._lang_command(text)
        if lc:
            if lc == "ml":
                msg, reply_lang = "ശരി, ഇനി മുതൽ ഞാൻ മലയാളത്തിൽ സംസാരിക്കാം.", "ml"
            elif lc == "en":
                msg, reply_lang = "Sure, I'll reply in English from now on.", "en"
            else:
                reply_lang = user_lang
                msg = "ശരി, നിങ്ങൾ സംസാരിക്കുന്ന ഭാഷയിൽ തന്നെ മറുപടി പറയാം." if user_lang == "ml" else "Sure, I'll match whichever language you speak."
            return {"message": msg, "language": user_lang, "reply_language": reply_lang, "components": [], "set_lang": lc, "took_ms": int((time.time() - t0) * 1000)}

        # 2. Voice Confirm / Cancel / Edit Pending Action
        if self.pending_action:
            if CONFIRM_RE.match(text.strip()):
                return self.execute_pending_action(True, reply_lang)
            if CANCEL_RE.match(text.strip()):
                return self.execute_pending_action(False, reply_lang)
            if self.pending_action.get("kind") == "request_leave" and re.search(r"\b(change|update|edit|set)\b.*\b(reason|description)\b|\breason\s+is\b", text, re.I):
                m_ed = re.search(r"(?:to|is|:)\s+(.+)$", text.strip(), re.I)
                if m_ed:
                    raw_r = _clean_reason_fragment(m_ed.group(1))
                    lt_now = "Sick" if _SICK_RE.search(raw_r) else self.pending_action["params"]["leave_type"]
                    new_desc = structure_leave_description(raw_r, lt_now)
                    self.pending_action["params"]["leave_type"] = lt_now
                    self.pending_action["params"]["description"] = new_desc
                    fresh = self.pending_action["params"]["dates"]
                    comp = {"type": "action_confirm", "data": {
                        "title": "Confirm Live Leave Request", "action": "request_leave",
                        "rows": [
                            {"k": "Leave Type", "v": lt_now},
                            {"k": f"Dates ({len(fresh)}d)", "v": ", ".join(_fmt_date(x) for x in fresh)},
                            {"k": "Description", "v": new_desc, "editable": True},
                        ],
                    }}
                    msg = f"Updated description to: {new_desc} Tap Confirm or say yes to submit."
                    if reply_lang == "ml":
                        msg = _translate(msg, "en", "ml") or msg
                    return {"message": msg, "language": user_lang, "reply_language": reply_lang, "components": [comp], "took_ms": int((time.time() - t0) * 1000)}

        # 3. Instant Small-Talk (<5ms)
        if GREETING_RE.match(text.strip()):
            fname = self._first_name()
            role_w = "Advisor" if self.role == "advisor" else ""
            msg = (
                f"ഹായ് {fname}! ഞാൻ ലിങ്ക്സ്. എന്താണ് ചെക്ക് ചെയ്യേണ്ടത്?"
                if reply_lang == "ml"
                else f"Hey{' ' + fname if fname else ''}! I'm Lynx{', your Advisor co-pilot' if role_w else ''}. What can I help you with?"
            )
            return {"message": msg, "language": user_lang, "reply_language": reply_lang, "components": [], "took_ms": int((time.time() - t0) * 1000)}

        if HOW_ARE_YOU_RE.search(text.strip()):
            fname = self._first_name()
            msg = (
                f"എനിക്ക് സുഖമാണ്{', ' + fname if fname else ''}! നിങ്ങൾക്ക് സുഖമല്ലേ? എന്താണ് ചെക്ക് ചെയ്യേണ്ടത്?"
                if reply_lang == "ml"
                else f"I'm doing great{', ' + fname if fname else ''}! How are you doing? What would you like to do on Bridgeon?"
            )
            return {"message": msg, "language": user_lang, "reply_language": reply_lang, "components": [], "took_ms": int((time.time() - t0) * 1000)}

        if CAPABILITIES_RE.search(text.strip()):
            if self.role == "advisor":
                msg = (
                    "വിദ്യാർത്ഥികളുടെ ഹാജർ രേഖപ്പെടുത്താനും, ലീവ് അംഗീകരിക്കാനും, മെസ്സേജ് അയക്കാനും, ടാസ്കുകളും റിവ്യൂ റിപ്പോർട്ടുകളും നൽകാനും എനിക്ക് കഴിയും."
                    if reply_lang == "ml"
                    else "As your Advisor co-pilot, I can inspect your student roster, read and send 1-to-1 student messages, approve or reject leaves, mark attendance, assign tasks, and publish 4-dimension reviews."
                )
            else:
                msg = (
                    "അറ്റൻഡൻസ്, റിവ്യൂ, സിലബസ്, ഫീസ്, ടാസ്കുകൾ നോക്കാനും, ലീവ് അപ്ലൈ ചെയ്യാനും, അഡ്വൈസർക്ക് മെസ്സേജ് അയക്കാനും, ടോപ്പിക്കുകൾ പഠിപ്പിക്കാനും എനിക്ക് കഴിയും."
                    if reply_lang == "ml"
                    else "I can check your attendance, reviews, 10-week syllabus, tasks, fees, and leaderboard, message your advisor, submit multi-day leaves, and visually explain any topic."
                )
            return {"message": msg, "language": user_lang, "reply_language": reply_lang, "components": [], "took_ms": int((time.time() - t0) * 1000)}

        if IDENTITY_RE.search(text):
            msg = (
                "ഞാൻ ലിങ്ക്സ്, നിങ്ങളുടെ ബ്രിഡ്ജോൺ വോയ്സ് അസിസ്റ്റന്റ്."
                if reply_lang == "ml" else f"I'm Lynx, your live Bridgeon {'Advisor' if self.role == 'advisor' else 'Student'} voice assistant."
            )
            return {"message": msg, "language": user_lang, "reply_language": reply_lang, "components": [], "took_ms": int((time.time() - t0) * 1000)}

        if THANKS_RE.match(text.strip()):
            msg = "സന്തോഷം! വേറെ എന്തെങ്കിലും വേണമോ?" if reply_lang == "ml" else "Anytime! Let me know if you need anything else."
            return {"message": msg, "language": user_lang, "reply_language": reply_lang, "components": [], "took_ms": int((time.time() - t0) * 1000)}

        if CHECKIN_RE.search(text):
            msg = (
                "അതെ, നിങ്ങൾ പറയുന്നത് എനിക്ക് വ്യക്തമായി മനസ്സിലാവുന്നുണ്ട്! എന്താണ് സഹായിക്കേണ്ടത്?"
                if reply_lang == "ml" else "Yes, I hear and understand you clearly! What can I help you with?"
            )
            return {"message": msg, "language": user_lang, "reply_language": reply_lang, "components": [], "took_ms": int((time.time() - t0) * 1000)}

        if FAREWELL_RE.match(text.strip()):
            fname = self._first_name()
            msg = (
                f"ശരി{', ' + fname if fname else ''}! പിന്നെ കാണാം. ബ്രിഡ്ജോണിൽ എന്തെങ്കിലും വേണമെങ്കിൽ വിളിക്കൂ!"
                if reply_lang == "ml"
                else f"See you later{', ' + fname if fname else ''}! Just tap the mic whenever you need anything on Bridgeon."
            )
            return {"message": msg, "language": user_lang, "reply_language": reply_lang, "components": [], "took_ms": int((time.time() - t0) * 1000)}

        if NORMAL_CHAT_RE.match(text.strip()):
            fname = self._first_name()
            msg = (
                f"സന്തോഷം{', ' + fname if fname else ''}! ബ്രിഡ്ജോണിൽ എന്താണ് ചെക്ക് ചെയ്യേണ്ടത്?"
                if reply_lang == "ml"
                else f"Glad to hear that{', ' + fname if fname else ''}! What would you like to check on Bridgeon?"
            )
            return {"message": msg, "language": user_lang, "reply_language": reply_lang, "components": [], "took_ms": int((time.time() - t0) * 1000)}

        # 4. Apply Dynamic Roster Name Correction + Malayalam/Manglish -> English Bridge
        roster_names = self.get_roster_names()
        text = correct_roster_names(text, roster_names)
        llm_input = text
        if len(re.findall(r"[\u0d00-\u0d7f]", text)) >= 3:
            # First translate via Google, with LMS cue fallback if mixed Manglish gets garbled
            en_tr = _translate(text, "ml", "en")
            if en_tr:
                llm_input = correct_roster_names(en_tr, roster_names)
            else:
                tmp = text
                for ml_k, en_v in _ML_LMS_CUES:
                    tmp = tmp.replace(ml_k, f" {en_v} ")
                llm_input = correct_roster_names(tmp, roster_names)

        # ==================== 4a. DETERMINISTIC ROLE WRITE FAST-PATHS ====================
        if self.role == "student":
            # Student Cancel Leave
            if LEAVE_CANCEL_RE.search(llm_input):
                res = self._exec_tool("prepare_cancel_leave", {})
                return self._finish_tool_resp(res, llm_input, user_lang, reply_lang, t0)

            # Student Submit Leave Request (Multi-day + Structured Editable Description!)
            if LEAVE_REQ_RE.search(llm_input):
                lp = extract_leave_request_params(llm_input)
                res = self._exec_tool("prepare_leave_request", lp)
                return self._finish_tool_resp(res, llm_input, user_lang, reply_lang, t0)

            # Student Send Message to Advisor (e.g. "message my advisor that I will be late" / "tell Athira ...")
            m_smsg = re.search(
                r"\b(?:send\s+(?:a\s+)?message\s+to|message|text|tell|reply\s+to)\s+(?:my\s+)?(?:advisor|athira|ma'?am|sir)(?:\s+(?:that|saying|:|-))?\s+(.+)$",
                llm_input, re.I,
            )
            if m_smsg and len(m_smsg.group(1).strip()) >= 2:
                res = self._exec_tool("prepare_send_message", {"message": m_smsg.group(1).strip()})
                return self._finish_tool_resp(res, llm_input, user_lang, reply_lang, t0)

        elif self.role == "advisor":  # ADVISOR DETERMINISTIC FAST-PATHS
            # Advisor Approve / Reject Leave (e.g. "approve Afham's leave", "reject Farzan leave note exam week")
            if LEAVE_DECIDE_RE.search(llm_input):
                dec = "Rejected" if re.search(r"\b(reject|decline|deny)\b", llm_input, re.I) else "Approved"
                m_note = re.search(r"\b(?:note|remark|saying|because|reason)\s*[:,-]?\s+(.+)$", llm_input, re.I)
                note = m_note.group(1).strip() if m_note else ""
                st = self._match_student_in_text(llm_input)
                res = self._exec_tool("prepare_leave_decision", {
                    "student_name": st["name"] if st else "", "decision": dec, "advisor_note": note,
                })
                return self._finish_tool_resp(res, llm_input, user_lang, reply_lang, t0)

            # Advisor Mark Attendance (e.g. "mark Afham present today", "mark Irfan late")
            if MARK_ATT_RE.search(llm_input):
                st = self._match_student_in_text(llm_input)
                if st:
                    st_m = re.search(r"\b(present|absent|late|half\s*day|excused|unexcused)\b", llm_input, re.I)
                    att_st = st_m.group(1).title() if st_m else "Present"
                    if "half" in att_st.lower():
                        att_st = "Half Day"
                    dts = parse_natural_dates(llm_input, allow_past=True)
                    d_iso = dts[0] if re.search(r"\b(today|yesterday|tomorrow|\d{1,2}(?:st|nd|rd|th)?|monday|tuesday|wednesday|thursday|friday|saturday)\b", llm_input, re.I) else now_ist().date().isoformat()
                    res = self._exec_tool("prepare_save_attendance", {"student_name": st["name"], "date_text": d_iso, "status": att_st})
                    return self._finish_tool_resp(res, llm_input, user_lang, reply_lang, t0)

            # Advisor Open Student Chat OR Send Message to a Specific Student!
            st_mentioned = self._match_student_in_text(llm_input)
            if st_mentioned and re.search(r"\b(message|chat|text|tell|reply|ping)\b", llm_input, re.I):
                # Check if user is READING messages vs SENDING a message
                if re.search(r"\b(read|open|show|check|view|see)\b.*\b(message|chat|conversation|thread)\b", llm_input, re.I):
                    comp = build_component("chat_thread", self.client, {"student_id": st_mentioned["id"]})
                    if comp and comp.get("type") == "auth_error":
                        raise BridgeonAuthError("Bridgeon session expired.")
                    msg = self._fast_reply("chat_thread", (comp or {}).get("data") or {}, reply_lang)
                    return {"message": msg, "language": user_lang, "reply_language": reply_lang, "components": [comp] if comp else [], "took_ms": int((time.time() - t0) * 1000)}
                # Extract message body after the student's name
                first_n = re.escape(st_mentioned["name"].split()[0])
                full_n = re.escape(st_mentioned["name"])
                m_body = re.search(rf"(?:{full_n}|{first_n})(?:\s+(?:that|to|saying|:|-))?\s+(.+)$", llm_input, re.I)
                if m_body and len(m_body.group(1).strip()) >= 2:
                    res = self._exec_tool("prepare_advisor_message", {"student_name": st_mentioned["name"], "message": m_body.group(1).strip()})
                    return self._finish_tool_resp(res, llm_input, user_lang, reply_lang, t0)

            # Advisor Assign Task quick matcher
            if ASSIGN_TASK_RE.search(llm_input) and st_mentioned:
                m_t = re.search(r"\b(?:task|assignment|project)\s+[\"']?([^\"']+?)[\"']?\s+(?:to|for)\b", llm_input, re.I)
                if m_t:
                    res = self._exec_tool("prepare_create_task", {"student_name": st_mentioned["name"], "title": m_t.group(1).strip()})
                    return self._finish_tool_resp(res, llm_input, user_lang, reply_lang, t0)

            # Advisor Assign / Schedule Upcoming Review quick matcher
            if re.search(r"\b(assign|schedule|set|add|reschedule)\b.{0,35}\breview\b", llm_input, re.I) and st_mentioned:
                wk_m = re.search(r"\b(week\s*\d{1,2})\b", llm_input, re.I)
                wk_val = wk_m.group(1).title() if wk_m else ""
                rev_name = ""
                for r in REVIEWERS:
                    if r["name"].lower() in llm_input.lower() or r["name"].split()[0].lower() in llm_input.lower():
                        rev_name = r["name"]
                        break
                has_dt = re.search(r"\b(\d{4}-\d{2}-\d{2}|tomorrow|today|monday|tuesday|wednesday|thursday|friday|saturday|next week|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2})\b", llm_input, re.I)
                sdate = parse_natural_dates(llm_input if has_dt else "next week", allow_past=False)[0]
                ttl_clean = re.sub(rf"\b(?:to|for)\s+{re.escape(st_mentioned['name'])}\b|\b(?:to|for)\s+{re.escape(st_mentioned['name'].split()[0])}\b", "", llm_input, flags=re.I)
                if rev_name:
                    ttl_clean = re.sub(rf"\b(?:with|by|reviewer)\s+{re.escape(rev_name)}\b", "", ttl_clean, flags=re.I)
                ttl_clean = re.sub(r"\b(?:on|for|at)\s+\d{4}-\d{2}-\d{2}\b", "", ttl_clean, flags=re.I)
                ttl_clean = re.sub(r"^\s*(?:assign|schedule|set|add)\s+(?:next\s+week'?s?\s+|an?\s+|the\s+|upcoming\s+)?(?:review\s*)?", "", ttl_clean, flags=re.I)
                if wk_val:
                    ttl_clean = re.sub(rf"\b{re.escape(wk_val)}\b", "", ttl_clean, flags=re.I)
                ttl_val = re.sub(r"\s+", " ", ttl_clean).strip(" .,-:") or "Weekly Review"
                res = self._exec_tool("prepare_schedule_review", {
                    "student_name": st_mentioned["name"],
                    "title": ttl_val,
                    "week": wk_val,
                    "scheduled_date": sdate,
                    "reviewer_name": rev_name,
                })
                return self._finish_tool_resp(res, llm_input, user_lang, reply_lang, t0)

            # Advisor Assign / Send Morning Session quick matcher
            if st_mentioned and re.search(
                r"\b(send|assign|schedule|give|remind|book|set|add)\b.{0,45}\b(morning(?:\s+session)?|speech|quote|tech\s*news)\b",
                llm_input, re.I,
            ):
                stype = "Topic Presentation"
                if re.search(r"\bspeech\b", llm_input, re.I):
                    stype = "Speech"
                elif re.search(r"\bquote\b", llm_input, re.I):
                    stype = "Quote of the Day"
                elif re.search(r"\bnews\b", llm_input, re.I):
                    stype = "Tech News"
                elif re.search(r"\b(book|case|summary)\b", llm_input, re.I):
                    stype = "Book / Case Summary"
                has_dt = re.search(r"\b(\d{4}-\d{2}-\d{2}|tomorrow|today|monday|tuesday|wednesday|thursday|friday|saturday|next week|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2})\b", llm_input, re.I)
                sdate = parse_natural_dates(llm_input if has_dt else "tomorrow", allow_past=False)[0]
                m_top = re.search(r"\b(?:on|about|topic|regarding|:)\s+(.+)$", llm_input, re.I)
                raw_top = m_top.group(1) if m_top else ""
                if raw_top:
                    raw_top = re.sub(rf"\b(?:to|for)\s+{re.escape(st_mentioned['name'])}\b|\b(?:to|for)\s+{re.escape(st_mentioned['name'].split()[0])}\b", "", raw_top, flags=re.I)
                    raw_top = re.sub(r"\b(tomorrow|today|next week|\d{4}-\d{2}-\d{2})\b", "", raw_top, flags=re.I)
                topic_val = re.sub(r"\s+", " ", raw_top).strip(" .,-:?!\"'") or "Morning Presentation / Open Topic (3 min)"
                res = self._exec_tool("prepare_assign_morning_session", {
                    "student_name": st_mentioned["name"],
                    "session_date": sdate,
                    "session_type": stype,
                    "topic": topic_val,
                })
                return self._finish_tool_resp(res, llm_input, user_lang, reply_lang, t0)

        # ==================== 5. ULTRA-FAST READ PATH (<0.4s) ====================
        if self.role != "admin" and not COMPLEX_RE.search(llm_input):
            intents = ADVISOR_FAST_INTENTS if self.role == "advisor" else STUDENT_FAST_INTENTS
            adv_st = self._match_student_in_text(llm_input) if self.role == "advisor" else None
            for ctype, pat in intents:
                if re.search(pat, llm_input, re.I):
                    extra: dict[str, Any] = {}
                    if adv_st and ctype in ("advisor_leaves", "advisor_attendance", "advisor_tasks", "advisor_reviews", "advisor_scheduled_reviews", "fees"):
                        extra["student_name"] = adv_st["name"]
                    if ctype == "softskills" and re.search(r"\b(upcoming|next|schedule|scheduled|future|any)\b", llm_input, re.I):
                        extra["upcoming_query"] = True
                    if ctype == "syllabus":
                        wm = re.search(r"\bweek\s*(\d{1,2})\b", llm_input, re.I)
                        if wm:
                            extra["week_number"] = int(wm.group(1))
                    comp = build_component(ctype, self.client, extra=extra)
                    if comp and comp.get("type") == "auth_error":
                        raise BridgeonAuthError("Bridgeon session expired.")
                    if comp:
                        msg = self._fast_reply(ctype, comp.get("data") or {}, reply_lang)
                        self._remember(llm_input, self._fast_reply(ctype, comp.get("data") or {}, "en"))
                        return {"message": msg, "language": user_lang, "reply_language": reply_lang, "components": [comp], "took_ms": int((time.time() - t0) * 1000)}
                    break

        # ==================== 5b. CONVERSATIONAL GREETINGS ====================
        # Re-check normal conversational replies after Malayalam->English translation (e.g. "എനിക്ക് സുഖമാണ്" -> "I'm fine")
        if GREETING_RE.match(llm_input.strip()) or HOW_ARE_YOU_RE.search(llm_input.strip()) or NORMAL_CHAT_RE.match(llm_input.strip()) or FAREWELL_RE.match(llm_input.strip()) or THANKS_RE.match(llm_input.strip()):
            fname = self._first_name()
            msg = (
                f"സന്തോഷം{', ' + fname if fname else ''}! ബ്രിഡ്ജോണിൽ എന്താണ് സഹായിക്കേണ്ടത്?"
                if reply_lang == "ml"
                else f"Sounds good{', ' + fname if fname else ''}! What would you like to check on Bridgeon?"
            )
            return {"message": msg, "language": user_lang, "reply_language": reply_lang, "components": [], "took_ms": int((time.time() - t0) * 1000)}

        # ==================== 6. ROLE-AWARE AGENTIC LLM LOOP ====================
        try:
            message_en, comps = self._run_agent_loop(llm_input)
        except BridgeonAuthError:
            raise
        except Exception as e:
            print(f"[lynx] Agent loop error: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
            message_en = "Lynx is reconnecting to the AI engine right now — please ask that once more."
            comps = []

        message_en = self._keep_concise(message_en)
        final_msg = self._finalize_language(message_en, reply_lang)
        self._remember(llm_input, message_en)
        return {
            "message": final_msg, "language": user_lang, "reply_language": reply_lang,
            "components": self._dedupe(comps), "took_ms": int((time.time() - t0) * 1000),
        }

    def _is_in_bridgeon_scope(self, text_en: str, roster_names: list[str] | None = None) -> bool:
        """
        Allow ONLY Bridgeon LMS features/actions, active roster people, Bridgeon course/curriculum topics,
        and natural follow-ups to an ongoing Bridgeon turn. Block unrelated general/off-topic queries!
        """
        s = (text_en or "").strip()
        if not s:
            return False
        if self.role == "admin" and re.search(r"\b(kpi|cas|advisor|intern|student|team ?lead|attention|risk|best|top|worst|low|weak|perform|filter|batch|mode|coverage|pool|score|metric|trend|summary|overview|list|rank|who|which|show|compare|report|data|leave|fee|approv|reject|assign|lms|account|pending)\b", s, re.I):
            return True
        # 1. Any Bridgeon LMS feature/option/action keyword
        if BRIDGEON_LMS_SCOPE_RE.search(s):
            return True
        # 2. Any Bridgeon technical/bootcamp curriculum study topic
        if BRIDGEON_CURRICULUM_RE.search(s):
            return True
        # 3. Mentions any active student / advisor / subject reviewer from the live Bridgeon session
        sl = s.lower()
        for nm in (roster_names or []):
            first = nm.split()[0].lower()
            if len(first) >= 3 and re.search(rf"\b{re.escape(first)}\b", sl):
                return True
        # 4. Short natural follow-up when already discussing a Bridgeon topic
        if self.history and FOLLOWUP_RE.match(s):
            return True
        return False

    def get_roster_names(self) -> list[str]:
        """Collect live student/advisor/reviewer names in this session for phonetic STT correction."""
        names: list[str] = [r["name"] for r in REVIEWERS]
        if self.client.user_name:
            names.append(self.client.user_name)
        try:
            if self.role == "admin":
                from kpi_engine import get_kpi_store
                store = get_kpi_store()
                for a in store.advisors:
                    names.append(a["Advisor_Name"])
                for t in store.team_leads:
                    names.append(t["TeamLead_Name"])
            elif self.role == "advisor":
                for s in (self.client.advisor_students().get("students") or []):
                    if s.get("name"):
                        names.append(s["name"])
            else:
                adv = (self.client.profile() or {}).get("advisor")
                if adv:
                    names.append(adv)
        except Exception:
            pass
        seen, out = set(), []
        for n in names:
            k = n.strip().lower()
            if k and k not in seen:
                seen.add(k)
                out.append(n.strip())
        return out

    def _match_student_in_text(self, text: str) -> dict | None:
        if self.role != "advisor":
            return None
        try:
            roster = self.client.advisor_students().get("students") or []
        except Exception:
            return None
        tl = (text or "").lower()
        for s in roster:
            if s["name"].lower() in tl:
                return s
        for s in roster:
            first = s["name"].lower().split()[0]
            if len(first) >= 3 and re.search(rf"\b{re.escape(first)}\b", tl):
                return s
        # Phonetic fuzzy backup (e.g. if user typed "assam" or "farshan" directly!)
        best_sc, best_s = 0.0, None
        for word in re.findall(r"[a-z]{3,}", tl):
            for s in roster:
                sc = _fuzzy_name_score(word, s["name"].split()[0])
                if sc > best_sc:
                    best_sc, best_s = sc, s
        return best_s if best_sc >= 0.80 else None

    def _finish_tool_resp(self, res: dict, llm_input: str, user_lang: str, reply_lang: str, t0: float) -> dict:
        for c in res["components"]:
            if c and c.get("type") == "auth_error":
                raise BridgeonAuthError("Bridgeon session expired.")
        summ = res.get("summary") or {}
        msg_en = summ.get("spoken") or summ.get("error") or "Ready — tap Confirm below or say yes to proceed."
        msg = _translate(msg_en, "en", "ml") if reply_lang == "ml" else msg_en
        self._remember(llm_input, msg_en)
        return {
            "message": msg or msg_en, "language": user_lang, "reply_language": reply_lang,
            "components": [c for c in res["components"] if c], "took_ms": int((time.time() - t0) * 1000),
        }

    def _run_agent_loop(self, user_text_en: str) -> tuple[str, list[dict]]:
        n = now_ist()
        if self.role == "admin":
            from kpi_engine import get_kpi_store
            flt_label = get_kpi_store().describe_filters(get_kpi_store().resolve_filters(self.active_kpi_filters))
            tpl = ADMIN_SYSTEM_PROMPT.replace("<<FILTERS>>", flt_label)
        else:
            tpl = ADVISOR_SYSTEM_PROMPT if self.role == "advisor" else STUDENT_SYSTEM_PROMPT
        sys_msg = tpl.replace("<<DATE>>", n.strftime("%d %b %Y")).replace("<<WEEKDAY>>", n.strftime("%A"))
        msgs: list[dict] = [{"role": "system", "content": sys_msg}] + self.history[-MAX_HISTORY:] + [{"role": "user", "content": user_text_en}]
        comps: list[dict] = []

        pruned = select_tools_for_query(user_text_en, role=self.role)
        for rnd in range(MAX_TOOL_ROUNDS):
            resp = self._chat(msgs, tools=(pruned if rnd == 0 and pruned else False), max_tokens=(240 if self.role == "admin" else 160))
            m = resp.get("message") or {}
            tcs = m.get("tool_calls") or []
            if tcs:
                norm_assistant_tcs = []
                for idx_tc, tc in enumerate(tcs[:3]):
                    fn = (tc or {}).get("function") or {}
                    raw_a = fn.get("arguments")
                    norm_assistant_tcs.append({
                        "id": (tc or {}).get("id") or f"call_{rnd}_{idx_tc}",
                        "type": "function",
                        "function": {
                            "name": fn.get("name") or "",
                            "arguments": raw_a if isinstance(raw_a, str) else json.dumps(raw_a or {}, ensure_ascii=False),
                        },
                    })
                msgs.append({"role": "assistant", "content": m.get("content") or "", "tool_calls": norm_assistant_tcs})
                for tc_obj in norm_assistant_tcs:
                    fn = tc_obj["function"]
                    name = fn["name"]
                    try:
                        args = json.loads(fn["arguments"]) if isinstance(fn["arguments"], str) else (fn["arguments"] or {})
                    except Exception:
                        args = {}
                    res = self._exec_tool(name, args)
                    for c in res["components"]:
                        if c and c.get("type") == "auth_error":
                            raise BridgeonAuthError("Bridgeon session expired.")
                    comps.extend([c for c in res["components"] if c])
                    msgs.append({
                        "role": "tool",
                        "tool_call_id": tc_obj["id"],
                        "content": json.dumps(res["summary"], ensure_ascii=False)[:2000],
                    })
                continue

            raw_content = m.get("content") or ""
            # Zero-Hallucination Guard for Admin KPI mode: auto-execute read tools when the LLM didn't call a tool,
            # but allow write/action requests (`prepare_admin_*`) to ask the user for missing fields!
            if self.role == "admin" and rnd == 0 and not comps and pruned:
                has_write = any(t["function"]["name"].startswith("prepare_") for t in pruned)
                primary_tool = pruned[0]["function"]["name"]
                if not has_write and primary_tool.startswith("get_"):
                    t_args: dict[str, Any] = {}
                    if primary_tool in ("get_advisor_rankings", "get_intern_rankings"):
                        t_args["order"] = "attention" if re.search(r"\b(attention|worst|low|weak|risk|poor|bottom|struggl|need)\b", user_text_en, re.I) else "best"
                    elif primary_tool == "get_advisor_detail":
                        from kpi_engine import get_kpi_store
                        ul = user_text_en.lower()
                        for a in get_kpi_store().advisors:
                            if a["Advisor_Name"].split()[0].lower() in ul:
                                t_args["advisor_name"] = a["Advisor_Name"]
                                break
                    res = self._exec_tool(primary_tool, t_args)
                    comps.extend([c for c in res["components"] if c])
                    syn_id = f"call_adm_{rnd}_0"
                    msgs.append({"role": "assistant", "content": "", "tool_calls": [{"id": syn_id, "type": "function", "function": {"name": primary_tool, "arguments": json.dumps(t_args)}}]})
                    msgs.append({"role": "tool", "tool_call_id": syn_id, "content": json.dumps(res["summary"], ensure_ascii=False)[:2000]})
                    continue
            # Write-Action Hallucination Guard: never let the LLM falsely claim it performed a mutation without calling a prepare_* tool
            if rnd == 0 and not comps and pruned and any(t["function"]["name"].startswith("prepare_") for t in pruned):
                if re.search(r"\b(scheduled|assigned|sent|approved|rejected|submitted|marked|published|created|added|updated|cancelled|removed)\b", raw_content, re.I):
                    msgs.append({"role": "assistant", "content": raw_content})
                    msgs.append({"role": "user", "content": "STOP: You have not actually executed this action yet. Call the matching prepare_* tool right now so the user gets the live confirmation card."})
                    continue

            # Anti-Stall Guard: If the LLM promised "Please wait / Let me check..." without calling a tool,
            # NEVER return that dead-end phrase! Auto-execute the best read tool or force an immediate answer!
            if rnd == 0 and not comps and STALL_PROMISE_RE.search(raw_content):
                read_tool = next((t["function"]["name"] for t in pruned if t["function"]["name"].startswith("get_")), None)
                if read_tool:
                    t_args: dict[str, Any] = {}
                    if self.role == "advisor":
                        st_m = self._match_student_in_text(user_text_en)
                        if st_m:
                            t_args["student_name"] = st_m["name"]
                    res = self._exec_tool(read_tool, t_args)
                    comps.extend([c for c in res["components"] if c])
                    syn_id = f"call_auto_{rnd}_0"
                    msgs.append({"role": "assistant", "content": "", "tool_calls": [{"id": syn_id, "type": "function", "function": {"name": read_tool, "arguments": json.dumps(t_args)}}]})
                    msgs.append({"role": "tool", "tool_call_id": syn_id, "content": json.dumps(res["summary"], ensure_ascii=False)[:1800]})
                    continue
                msgs.append({"role": "assistant", "content": raw_content})
                msgs.append({"role": "user", "content": "Answer directly right now in 2 concise sentences. Do NOT say please wait."})
                continue

            content = self._clean(raw_content)
            if content:
                if STALL_PROMISE_RE.search(content) and comps:
                    return "Here are the live details on your screen.", comps
                if not comps and (len(content) > 190 or re.search(r"(?:^|\n)\s*(?:1\.|[-\u2022*])\s+", raw_content)):
                    auto_card = self._build_auto_card(user_text_en, raw_content)
                    if auto_card:
                        comps.append(auto_card)
                return content, comps
            break
        return "Here are the details on your screen.", comps

    @staticmethod
    def _build_auto_card(question: str, raw: str) -> dict | None:
        lines = [re.sub(r"^\s*(?:[-\u2022*]|\d+[.)])\s*", "", ln).strip() for ln in raw.splitlines() if ln.strip()]
        lines = [re.sub(r"[*_#`]+", "", ln).strip() for ln in lines if len(ln.strip()) > 6]
        if len(lines) < 2:
            sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", re.sub(r"[*_#`]+", "", raw).strip()) if len(s.strip()) > 12]
            if len(sents) < 2:
                return None
            intuition, pts = sents[0], sents[1:6]
        else:
            intuition, pts = lines[0], lines[1:7]
        title = re.sub(r"^(explain|tell me about|what is|what are|how does|how to|define)\s+", "", question.strip(), flags=re.I).strip(" ?.!").title()
        return {"type": "visual_explainer", "data": {
            "title": (title[:52] if title else "Detailed Breakdown"), "category": "Structured Guide",
            "intuition": intuition[:220], "flow_steps": [], "key_points": [p[:220] for p in pts],
            "formula_or_code": "", "example": "",
        }}

    def _exec_tool(self, name: str, args: dict) -> dict:
        if name == "show_visual_explainer":
            comp = {"type": "visual_explainer", "data": {
                "title": str(args.get("title") or "Concept Breakdown"),
                "category": str(args.get("category") or "Visual Guide"),
                "intuition": str(args.get("intuition") or ""),
                "flow_steps": [str(x) for x in (args.get("flow_steps") or [])][:6],
                "key_points": [str(x) for x in (args.get("key_points") or [])][:7],
                "formula_or_code": str(args.get("formula_or_code") or ""),
                "example": str(args.get("example") or ""),
            }}
            return {"components": [comp], "summary": {"displayed": True, "title": comp["data"]["title"]}}

        # --- ADMIN KPI TOOLS ---
        if name in {"get_kpi_overview", "get_advisor_rankings", "get_advisor_detail", "get_intern_rankings", "get_team_lead_summary"}:
            from kpi_engine import get_kpi_store
            store = get_kpi_store()
            merged = dict(self.active_kpi_filters or {})
            for k in ("preset", "year", "quarter", "month", "team_lead", "advisor", "batch_name", "work_mode"):
                if args.get(k):
                    merged[k] = args[k]
                    if k == "team_lead":
                        merged.pop("tl", None)
                    elif k == "advisor":
                        merged.pop("adv", None)
                    elif k == "batch_name":
                        merged.pop("batch", None)
                    elif k == "work_mode":
                        merged.pop("mode", None)
            if name == "get_kpi_overview":
                res = store.kpi_summary(merged)
                return {"components": [{"type": "admin_kpi_summary", "data": res}], "summary": res}
            if name == "get_advisor_rankings":
                order = "attention" if str(args.get("order") or "").lower() == "attention" else "best"
                limit = int(args.get("limit") or 8)
                res = store.advisor_rankings(merged, order=order, limit=max(1, min(limit, 25)))
                return {"components": [{"type": "admin_advisor_list", "data": res}], "summary": res}
            if name == "get_advisor_detail":
                res = store.advisor_detail(str(args.get("advisor_name") or args.get("advisor") or ""), merged)
                if res.get("error"):
                    return {"components": [], "summary": res}
                return {"components": [{"type": "admin_advisor_detail", "data": res}], "summary": res}
            if name == "get_intern_rankings":
                order = "best" if str(args.get("order") or "").lower() == "best" else "attention"
                limit = int(args.get("limit") or 10)
                res = store.intern_rankings(merged, order=order, limit=max(1, min(limit, 25)))
                return {"components": [{"type": "admin_intern_list", "data": res}], "summary": res}
            if name == "get_team_lead_summary":
                res = store.team_lead_summary(merged)
                return {"components": [{"type": "admin_teamlead_list", "data": res}], "summary": res}

        if name == "get_lms_operations":
            live = self.client.admin_live_summary()
            compact = {k: v for k, v in live.items() if k not in ("advisors", "courses")}
            compact["advisor_names_sample"] = [f"{a['name']} ({a['student_count']} students)" for a in (live.get("advisors") or [])[:10]]
            return {"components": [{"type": "admin_lms_ops", "data": live}], "summary": compact}

        if name == "get_student_fees":
            sq = str(args.get("student_name") or "").strip()
            if not sq:
                live = self.client.admin_live_summary()
                return {"components": [{"type": "admin_lms_ops", "data": live}], "summary": live}
            fd = self.client.fees(student_name=sq)
            items = fd.get("items") or []
            pending_items = [i for i in items if not i.get("isPaid")]
            fines_due = sum(float(i.get("fine") or 0) for i in pending_items)
            principal_due = sum(float(i.get("amount") or 0) for i in pending_items)
            summary = {
                "student": fd.get("student_filter") or sq,
                "pending_count": len(pending_items),
                "principal_due": principal_due,
                "fines_due": fines_due,
                "total_due_including_fines": float(fd.get("totalDue") or 0),
                "total_paid": float(fd.get("totalPaid") or 0),
                "pending_items": pending_items[:10],
            }
            return {"components": [{"type": "fees", "data": fd}], "summary": summary}

        if name == "prepare_admin_leave_decision":
            dec = "Rejected" if "rej" in str(args.get("decision") or "").lower() else "Approved"
            q = str(args.get("student_name") or "").strip().lower()
            note = str(args.get("advisor_note") or "").strip()
            live = self.client.admin_live_summary()
            lvs = live.get("pending_leaves") or []
            if not lvs:
                return {"components": [{"type": "admin_lms_ops", "data": live}], "summary": {"error": "There are no pending leave requests right now."}}
            match = next((l for l in lvs if q and (q in l["student_name"].lower() or l["student_name"].lower().split()[0] in q)), lvs[0] if not q else None)
            if not match:
                return {"components": [{"type": "admin_lms_ops", "data": live}], "summary": {"error": f"No pending leave request found for {args.get('student_name')}."}}
            self.pending_action = {"kind": "admin_leave_decision", "params": {"leave_id": match["id"], "student_name": match["student_name"], "decision": dec, "advisor_note": note}}
            comp = {"type": "action_confirm", "data": {
                "title": f"Confirm {dec} Leave (Admin)", "action": "admin_leave_decision",
                "rows": [
                    {"k": "Student", "v": match["student_name"]},
                    {"k": "Advisor", "v": match["advisor_name"]},
                    {"k": "Leave", "v": f"{match['leave_type']} · {match['dates']}"},
                    {"k": "Reason", "v": match["reason"]},
                    {"k": "Decision", "v": dec},
                    {"k": "Note", "v": note or ("Approved by Admin." if dec == "Approved" else "Rejected by Admin."), "editable": True},
                ],
            }}
            return {"components": [comp], "summary": {"status": "awaiting_confirmation", "spoken": f"Ready to {dec.lower()} {match['student_name']}'s leave for {match['dates']}. Tap Confirm or say yes."}}

        if name == "prepare_admin_create_advisor":
            nm = str(args.get("name") or "").strip()
            em = str(args.get("email") or "").strip().lower()
            pw = str(args.get("password") or "").strip()
            if not nm or not em:
                return {"components": [], "summary": {"error": "Ask the admin for both the advisor's full name and work email address."}}
            self.pending_action = {"kind": "admin_create_advisor", "params": {"name": nm, "email": em, "password": pw}}
            comp = {"type": "action_confirm", "data": {
                "title": "Confirm Create Advisor", "action": "admin_create_advisor",
                "rows": [{"k": "Advisor Name", "v": nm}, {"k": "Work Email", "v": em}, {"k": "Password", "v": pw or "Auto-generated"}],
            }}
            return {"components": [comp], "summary": {"status": "awaiting_confirmation", "spoken": f"Ready to create advisor {nm} ({em}). Tap Confirm or say yes."}}

        if name == "prepare_admin_assign_student":
            sq = str(args.get("student_name") or "").strip()
            aq = str(args.get("advisor_name") or "").strip()
            cq = str(args.get("course_name") or "").strip().lower()
            st_hits = self.client.admin_lookup(sq, role="student")
            if not st_hits:
                return {"components": [], "summary": {"error": f"No student found matching '{sq}'."}}
            st = st_hits[0]
            adv = None
            if aq:
                adv_hits = self.client.admin_lookup(aq, role="advisor")
                if not adv_hits:
                    return {"components": [], "summary": {"error": f"No advisor found matching '{aq}'."}}
                adv = adv_hits[0]
            live = self.client.admin_live_summary()
            crs = next((c for c in (live.get("courses") or []) if cq and cq in c["name"].lower()), None) if cq else None
            self.pending_action = {
                "kind": "admin_assign_student",
                "params": {
                    "student_id": st["id"], "student_name": st["name"],
                    "advisor_id": adv["id"] if adv else st.get("advisor_id"),
                    "course_id": crs["id"] if crs else st.get("course_id"),
                },
            }
            comp = {"type": "action_confirm", "data": {
                "title": "Confirm Student Assignment", "action": "admin_assign_student",
                "rows": [
                    {"k": "Student", "v": f"{st['name']} ({st['email']})"},
                    {"k": "Advisor", "v": adv["name"] if adv else "Keep current"},
                    {"k": "Course", "v": crs["name"] if crs else "Keep current"},
                ],
            }}
            return {"components": [comp], "summary": {"status": "awaiting_confirmation", "spoken": f"Ready to update assignment for {st['name']}. Tap Confirm or say yes."}}

        if name == "prepare_admin_toggle_user":
            uq = str(args.get("user_name") or "").strip()
            rl = str(args.get("role") or "").strip().lower()
            hits = self.client.admin_lookup(uq, role=rl if rl in ("student", "advisor") else "")
            if not hits:
                return {"components": [], "summary": {"error": f"No account found matching '{uq}'."}}
            u = hits[0]
            action_lbl = "Disable" if u["is_active"] else "Enable"
            self.pending_action = {"kind": "admin_toggle_user", "params": {"user_id": u["id"], "user_name": u["name"]}}
            comp = {"type": "action_confirm", "data": {
                "title": f"Confirm {action_lbl} Account", "action": "admin_toggle_user",
                "rows": [{"k": "Account", "v": f"{u['name']} ({u['role']})"}, {"k": "Email", "v": u["email"]}, {"k": "Action", "v": action_lbl}],
            }}
            return {"components": [comp], "summary": {"status": "awaiting_confirmation", "spoken": f"Ready to {action_lbl.lower()} {u['name']}. Tap Confirm or say yes."}}

        if name == "prepare_admin_create_course":
            cn = str(args.get("name") or "").strip()
            if not cn:
                return {"components": [], "summary": {"error": "Provide a course name to create."}}
            dur = str(args.get("duration") or "10 weeks").strip()
            desc = str(args.get("description") or "").strip()
            self.pending_action = {"kind": "admin_create_course", "params": {"name": cn, "duration": dur, "description": desc}}
            comp = {"type": "action_confirm", "data": {
                "title": "Confirm Create Course", "action": "admin_create_course",
                "rows": [{"k": "Course", "v": cn}, {"k": "Duration", "v": dur}, {"k": "Description", "v": desc or "—"}],
            }}
            return {"components": [comp], "summary": {"status": "awaiting_confirmation", "spoken": f"Ready to add course '{cn}'. Tap Confirm or say yes."}}

        if name == "prepare_admin_create_fee":
            sq = str(args.get("student_name") or "").strip()
            lbl = str(args.get("label") or "").strip()
            amt = float(args.get("amount") or 0)
            hits = self.client.admin_lookup(sq, role="student")
            if not hits or not lbl or amt <= 0:
                return {"components": [], "summary": {"error": "Provide student name, fee label, and positive amount."}}
            st = hits[0]
            due = str(args.get("due_date") or "").strip()
            self.pending_action = {"kind": "admin_create_fee", "params": {"student_id": st["id"], "student_name": st["name"], "label": lbl, "amount": amt, "due_date": due}}
            comp = {"type": "action_confirm", "data": {
                "title": "Confirm Add Fee Record", "action": "admin_create_fee",
                "rows": [{"k": "Student", "v": st["name"]}, {"k": "Description", "v": lbl}, {"k": "Amount", "v": f"₹{int(amt):,}"}],
            }}
            return {"components": [comp], "summary": {"status": "awaiting_confirmation", "spoken": f"Ready to add ₹{int(amt)} fee for {st['name']}. Tap Confirm or say yes."}}

        if name == "prepare_admin_mark_fee_paid":
            sq = str(args.get("student_name") or "").strip().lower()
            fq = str(args.get("fee_label") or "").strip().lower()
            live = self.client.admin_live_summary()
            fees = live.get("pending_fees") or []
            match = next((f for f in fees if sq in f["student_name"].lower() and (not fq or fq in f["label"].lower())), None)
            if not match:
                return {"components": [{"type": "admin_lms_ops", "data": live}], "summary": {"error": f"No pending fee found matching '{args.get('student_name')}'."}}
            self.pending_action = {"kind": "admin_mark_fee_paid", "params": {"fee_id": match["id"], "student_name": match["student_name"]}}
            comp = {"type": "action_confirm", "data": {
                "title": "Confirm Record Fee Payment", "action": "admin_mark_fee_paid",
                "rows": [{"k": "Student", "v": match["student_name"]}, {"k": "Fee", "v": match["label"]}, {"k": "Amount", "v": f"₹{int(match['amount']):,}"}],
            }}
            return {"components": [comp], "summary": {"status": "awaiting_confirmation", "spoken": f"Ready to mark {match['student_name']}'s {match['label']} (₹{int(match['amount'])}) as paid. Tap Confirm or say yes."}}

        # --- STUDENT WRITE PREP ---
        if name == "prepare_leave_request":
            raw_d = args.get("dates") if isinstance(args.get("dates"), list) and args.get("dates") else str(args.get("date_text") or "tomorrow")
            dates = parse_natural_dates(raw_d, allow_past=False)
            lt_in = str(args.get("leave_type") or "Casual").title()
            lt = lt_in if lt_in in LEAVE_TYPES else "Casual"
            raw_r = str(args.get("reason") or "").strip()
            desc = raw_r if raw_r.lower().startswith("requesting ") else structure_leave_description(_clean_reason_fragment(raw_r), lt)
            self.pending_action = {"kind": "request_leave", "params": {"dates": dates, "leave_type": lt, "description": desc}}
            dlbl = ", ".join(_fmt_date(x) for x in dates)
            comp = {"type": "action_confirm", "data": {
                "title": "Confirm Live Leave Request", "action": "request_leave",
                "rows": [
                    {"k": "Leave Type", "v": lt},
                    {"k": f"Dates ({len(dates)} day{'s' if len(dates)!=1 else ''})", "v": dlbl},
                    {"k": "Description", "v": desc, "editable": True},
                ],
            }}
            return {"components": [comp], "summary": {"status": "awaiting_confirmation", "spoken": f"I prepared your {lt.lower()} leave for {dlbl}. Tap Confirm below or say yes to submit."}}

        if name == "prepare_cancel_leave":
            rows = self.client.leaves()
            pend = next((r for r in rows if r.get("cancellable")), None)
            if not pend:
                return {"components": [build_component("leave_history", self.client)], "summary": {"error": "You don't have any pending leave request to cancel."}}
            self.pending_action = {"kind": "cancel_leave", "params": {"leave_id": pend["id"], "label": f"{pend['leave_type']} · {pend['dates']}"}}
            comp = {"type": "action_confirm", "data": {
                "title": "Confirm Cancel Pending Leave", "action": "cancel_leave",
                "rows": [{"k": "Leave Type", "v": pend["leave_type"]}, {"k": "Dates", "v": pend["dates"]}, {"k": "Description", "v": pend["description"]}],
            }}
            return {"components": [comp], "summary": {"status": "awaiting_confirmation", "spoken": f"Found your pending {pend['leave_type'].lower()} leave for {pend['dates']}. Tap Confirm or say yes to cancel it."}}

        if name == "prepare_send_message":
            msg_body = str(args.get("message") or "").strip()
            if not msg_body:
                return {"components": [build_component("chat_thread", self.client)], "summary": {"error": "Please tell me what message to send to your advisor."}}
            adv_name = ""
            try:
                adv_name = self.client.profile().get("advisor") or "your advisor"
            except Exception:
                adv_name = "your advisor"
            self.pending_action = {"kind": "student_send_message", "params": {"message": msg_body, "advisor_name": adv_name}}
            comp = {"type": "action_confirm", "data": {
                "title": f"Send Message to {adv_name}", "action": "student_send_message",
                "rows": [{"k": "Recipient", "v": adv_name}, {"k": "Message", "v": msg_body, "editable": True}],
            }}
            return {"components": [comp], "summary": {"status": "awaiting_confirmation", "spoken": f"Ready to message {adv_name}. Tap Confirm or say yes to send."}}

        if name == "prepare_submit_task":
            q = str(args.get("task_title") or "").lower()
            repo = str(args.get("repository_url") or "").strip()
            note = str(args.get("submission_note") or "").strip()
            trows = self.client.tasks()
            match = next((t for t in trows if t.get("submittable") and (q in t["title"].lower() or not q)), None)
            if not match:
                return {"components": [build_component("tasks", self.client)], "summary": {"error": "Could not find a pending task matching that title."}}
            self.pending_action = {"kind": "submit_task", "params": {"task_id": match["id"], "title": match["title"], "repository_url": repo, "submission_note": note}}
            comp = {"type": "action_confirm", "data": {
                "title": "Confirm Submit Task", "action": "submit_task",
                "rows": [{"k": "Task", "v": match["title"]}, {"k": "Repo URL", "v": repo}, {"k": "Submission Note", "v": note or "Completed and ready for review.", "editable": True}],
            }}
            return {"components": [comp], "summary": {"status": "awaiting_confirmation", "spoken": f"Ready to submit {match['title']}. Tap Confirm or say yes."}}

        # --- ADVISOR WRITE PREP ---
        if name == "prepare_advisor_message":
            st = self.client.resolve_student(str(args.get("student_name") or ""))
            if not st or not st.get("id"):
                return {"components": [build_component("advisor_inbox", self.client)], "summary": {"error": f"Could not find student '{args.get('student_name')}' in your assigned roster."}}
            msg_body = str(args.get("message") or "").strip()
            self.pending_action = {"kind": "advisor_send_message", "params": {"student_id": st["id"], "student_name": st["name"], "message": msg_body}}
            comp = {"type": "action_confirm", "data": {
                "title": f"Send Message to {st['name']}", "action": "advisor_send_message",
                "rows": [{"k": "Student", "v": f"{st['name']} ({st['course']})"}, {"k": "Message", "v": msg_body, "editable": True}],
            }}
            return {"components": [comp], "summary": {"status": "awaiting_confirmation", "spoken": f"Ready to send that message to {st['name']}. Tap Confirm or say yes."}}

        if name == "prepare_leave_decision":
            dec = "Rejected" if "rej" in str(args.get("decision") or "").lower() else "Approved"
            q = str(args.get("student_name") or "").strip().lower()
            note = str(args.get("advisor_note") or "").strip()
            lvs = [l for l in self.client.advisor_leaves() if l.get("decidable")]
            if not lvs:
                return {"components": [build_component("advisor_leaves", self.client)], "summary": {"error": "There are no pending leave requests right now."}}
            match = next((l for l in lvs if q and (q in l["student_name"].lower() or l["student_name"].lower().split()[0] in q)), lvs[0] if not q else None)
            if not match:
                return {"components": [build_component("advisor_leaves", self.client)], "summary": {"error": f"No pending leave request found for {args.get('student_name')}."}}
            self.pending_action = {"kind": "leave_decision", "params": {"leave_id": match["id"], "student_name": match["student_name"], "decision": dec, "advisor_note": note}}
            comp = {"type": "action_confirm", "data": {
                "title": f"Confirm {dec[:-1] if dec.endswith('d') else dec} Leave Request", "action": "leave_decision",
                "rows": [
                    {"k": "Student", "v": match["student_name"]},
                    {"k": "Leave", "v": f"{match['leave_type']} · {match['dates']}"},
                    {"k": "Student Reason", "v": match["description"]},
                    {"k": "Decision", "v": dec},
                    {"k": "Advisor Note", "v": note or ("Approved." if dec == "Approved" else "Please discuss with advisor."), "editable": True},
                ],
            }}
            return {"components": [comp], "summary": {"status": "awaiting_confirmation", "spoken": f"Ready to {'approve' if dec=='Approved' else 'reject'} {match['student_name']}'s {match['leave_type'].lower()} leave for {match['dates']}. Tap Confirm or say yes."}}

        if name == "prepare_save_attendance":
            st = self.client.resolve_student(str(args.get("student_name") or ""))
            if not st or not st.get("id"):
                return {"components": [build_component("advisor_students", self.client)], "summary": {"error": f"Student '{args.get('student_name')}' not found in your roster."}}
            dt_iso = parse_natural_dates(str(args.get("date_text") or now_ist().date().isoformat()), allow_past=True)[0]
            att_st = str(args.get("status") or "Present")
            self.pending_action = {"kind": "save_attendance", "params": {
                "student_id": st["id"], "student_name": st["name"], "attendance_date": dt_iso,
                "status": att_st, "check_in": str(args.get("check_in") or ""),
                "check_out": str(args.get("check_out") or ""), "remarks": str(args.get("remarks") or ""),
            }}
            comp = {"type": "action_confirm", "data": {
                "title": "Confirm Save Attendance", "action": "save_attendance",
                "rows": [
                    {"k": "Student", "v": st["name"]}, {"k": "Date", "v": _fmt_date(dt_iso)},
                    {"k": "Status", "v": att_st}, {"k": "Remarks", "v": str(args.get("remarks") or "Recorded via Lynx"), "editable": True},
                ],
            }}
            return {"components": [comp], "summary": {"status": "awaiting_confirmation", "spoken": f"Ready to mark {st['name']} as {att_st} on {_fmt_date(dt_iso)}. Tap Confirm or say yes."}}

        if name == "prepare_create_task":
            st = self.client.resolve_student(str(args.get("student_name") or ""))
            if not st or not st.get("id"):
                return {"components": [build_component("advisor_students", self.client)], "summary": {"error": f"Student '{args.get('student_name')}' not found."}}
            ttl = str(args.get("title") or "New Assignment").strip()
            due = str(args.get("due_date") or "").strip()
            if due and not re.match(r"^\d{4}-\d{2}-\d{2}$", due):
                due = parse_natural_dates(due, allow_past=False)[0]
            desc = str(args.get("description") or "").strip()
            self.pending_action = {"kind": "create_task", "params": {"student_id": st["id"], "student_name": st["name"], "title": ttl, "description": desc, "due_date": due}}
            comp = {"type": "action_confirm", "data": {
                "title": "Confirm Assign Task", "action": "create_task",
                "rows": [{"k": "Student", "v": st["name"]}, {"k": "Task Title", "v": ttl}, {"k": "Due Date", "v": _fmt_date(due) or "No due date"}, {"k": "Instructions", "v": desc or f"Complete {ttl} and submit repo link.", "editable": True}],
            }}
            return {"components": [comp], "summary": {"status": "awaiting_confirmation", "spoken": f"Ready to assign '{ttl}' to {st['name']}. Tap Confirm or say yes."}}

        if name == "prepare_review_task":
            st_q = str(args.get("student_name") or "").lower()
            t_q = str(args.get("task_title") or "").lower()
            tasks = [t for t in self.client.advisor_tasks() if t.get("reviewable")]
            match = next((t for t in tasks if (not st_q or st_q in t["student_name"].lower()) and (not t_q or t_q in t["title"].lower())), tasks[0] if tasks else None)
            if not match:
                return {"components": [build_component("advisor_tasks", self.client)], "summary": {"error": "No reviewable task found."}}
            st_new = str(args.get("status") or "Completed")
            fb = str(args.get("advisor_feedback") or "Good work.")
            self.pending_action = {"kind": "review_task", "params": {"task_id": match["id"], "title": match["title"], "status": st_new, "advisor_feedback": fb}}
            comp = {"type": "action_confirm", "data": {
                "title": "Confirm Task Review", "action": "review_task",
                "rows": [{"k": "Student", "v": match["student_name"]}, {"k": "Task", "v": match["title"]}, {"k": "New Status", "v": st_new}, {"k": "Feedback", "v": fb, "editable": True}],
            }}
            return {"components": [comp], "summary": {"status": "awaiting_confirmation", "spoken": f"Ready to mark {match['student_name']}'s task '{match['title']}' as {st_new}. Tap Confirm or say yes."}}

        if name == "prepare_create_review":
            st = self.client.resolve_student(str(args.get("student_name") or ""))
            if not st or not st.get("id"):
                return {"components": [build_component("advisor_students", self.client)], "summary": {"error": "Student not found in your roster."}}
            rname = str(args.get("reviewer_name") or REVIEWERS[1]["name"])
            for r in REVIEWERS:
                if rname.lower() in r["name"].lower() or rname.lower() in r["field"].lower():
                    rname = r["name"]
                    break
            p = {
                "student_id": st["id"], "student_name": st["name"], "title": str(args.get("title") or "Weekly Review"),
                "week": str(args.get("week") or "20"), "review_date": now_ist().date().isoformat(), "reviewer_name": rname,
                "technical_score": float(args.get("technical_score", 8)), "task_score": float(args.get("task_score", 8)),
                "attendance_score": float(args.get("attendance_score", 8)), "discipline_score": float(args.get("discipline_score", 8)),
                "reviewer_feedback": str(args.get("reviewer_feedback") or "Steady progress."), "remarks": str(args.get("remarks") or ""),
            }
            self.pending_action = {"kind": "create_review", "params": p}
            comp = {"type": "action_confirm", "data": {
                "title": "Confirm Publish Review Report", "action": "create_review",
                "rows": [
                    {"k": "Student", "v": st["name"]}, {"k": "Title & Week", "v": f"{p['title']} (W{p['week']})"},
                    {"k": "Subject Reviewer", "v": rname},
                    {"k": "Scores (T/Tk/A/D)", "v": f"{p['technical_score']} / {p['task_score']} / {p['attendance_score']} / {p['discipline_score']}"},
                    {"k": "Reviewer Feedback", "v": p["reviewer_feedback"], "editable": True},
                ],
            }}
            return {"components": [comp], "summary": {"status": "awaiting_confirmation", "spoken": f"Ready to publish {st['name']}'s review report by {rname}. Tap Confirm or say yes."}}

        if name == "prepare_schedule_review":
            st = self.client.resolve_student(str(args.get("student_name") or ""))
            if not st or not st.get("id"):
                return {"components": [build_component("advisor_students", self.client)], "summary": {"error": "Student not found in your roster."}}
            ttl = str(args.get("title") or "Weekly Review").strip()
            wk = str(args.get("week") or "").strip()
            raw_d = str(args.get("scheduled_date") or "").strip()
            sdate = parse_natural_dates(raw_d or "next week", allow_past=False)[0] if not re.match(r"^\d{4}-\d{2}-\d{2}$", raw_d) else raw_d
            rname = str(args.get("reviewer_name") or "").strip()
            if rname:
                for r in REVIEWERS:
                    if rname.lower() in r["name"].lower() or rname.lower() in r["field"].lower():
                        rname = r["name"]
                        break
            notes = str(args.get("notes") or "").strip()
            p = {
                "student_id": st["id"], "student_name": st["name"], "title": ttl,
                "week": wk, "scheduled_date": sdate, "reviewer_name": rname, "notes": notes,
            }
            self.pending_action = {"kind": "schedule_review", "params": p}
            comp = {"type": "action_confirm", "data": {
                "title": "Confirm Assign Upcoming Review", "action": "schedule_review",
                "rows": [
                    {"k": "Student", "v": st["name"]},
                    {"k": "Review Title", "v": f"{ttl}{' (' + wk + ')' if wk else ''}"},
                    {"k": "Scheduled Date", "v": _fmt_date(sdate)},
                    {"k": "Reviewer", "v": rname or "TBA"},
                    {"k": "Notes / Focus", "v": notes or "Prepare weak areas & project demo.", "editable": True},
                ],
            }}
            return {"components": [comp], "summary": {"status": "awaiting_confirmation", "spoken": f"Ready to assign upcoming review '{ttl}' to {st['name']} on {_fmt_date(sdate)}. Tap Confirm or say yes."}}

        if name == "prepare_update_scheduled_review":
            sq = str(args.get("student_name") or "").strip().lower()
            st_new = "Cancelled" if "cancel" in str(args.get("status") or "").lower() else "Completed"
            rows = [r for r in self.client.advisor_scheduled_reviews() if r.get("status") == "Scheduled"]
            match = next((r for r in rows if not sq or sq in (r.get("student_name") or "").lower() or (r.get("student_name") or "").lower().split()[0] in sq), None)
            if not match:
                return {"components": [build_component("advisor_scheduled_reviews", self.client)], "summary": {"error": f"No active scheduled review found for {args.get('student_name') or 'student'}."}}
            self.pending_action = {"kind": "update_scheduled_review", "params": {"scheduled_id": match["id"], "student_name": match["student_name"], "title": match["title"], "status": st_new}}
            comp = {"type": "action_confirm", "data": {
                "title": f"Confirm Mark Review {st_new}", "action": "update_scheduled_review",
                "rows": [{"k": "Student", "v": match["student_name"]}, {"k": "Review", "v": match["title"]}, {"k": "Date", "v": match["dateFmt"]}, {"k": "New Status", "v": st_new}],
            }}
            return {"components": [comp], "summary": {"status": "awaiting_confirmation", "spoken": f"Ready to mark {match['student_name']}'s scheduled review '{match['title']}' as {st_new}. Tap Confirm or say yes."}}

        if name == "prepare_create_session":
            p = {"title": str(args.get("title") or "Soft-Skills Session"), "category": str(args.get("category") or "Communication"), "starts_at": str(args.get("starts_at") or f"{(now_ist().date() + timedelta(days=1)).isoformat()}T10:00"), "trainer": str(args.get("trainer") or "Fathima Rishana"), "location": str(args.get("location") or "Bridgeon · Kakkanchery")}
            self.pending_action = {"kind": "create_session", "params": p}
            comp = {"type": "action_confirm", "data": {"title": "Confirm Schedule Soft-Skills Session", "action": "create_session", "rows": [{"k": "Title", "v": p["title"]}, {"k": "Category", "v": p["category"]}, {"k": "Starts At", "v": p["starts_at"]}, {"k": "Trainer", "v": p["trainer"]}]}}
            return {"components": [comp], "summary": {"status": "awaiting_confirmation", "spoken": f"Ready to schedule '{p['title']}'. Tap Confirm or say yes."}}

        if name == "prepare_assign_morning_session":
            st = self.client.resolve_student(str(args.get("student_name") or ""))
            if not st or not st.get("id"):
                return {"components": [build_component("advisor_students", self.client)], "summary": {"error": "Student not found in your roster."}}
            raw_d = str(args.get("session_date") or "").strip()
            sdate = parse_natural_dates(raw_d or "tomorrow", allow_past=False)[0] if not re.match(r"^\d{4}-\d{2}-\d{2}$", raw_d) else raw_d
            stype = str(args.get("session_type") or "Topic Presentation").strip()
            topic = str(args.get("topic") or "Morning Presentation / Open Topic (3 min)").strip()
            notes = str(args.get("notes") or "").strip()
            p = {"student_id": st["id"], "student_name": st["name"], "session_date": sdate, "session_type": stype, "topic": topic, "notes": notes}
            self.pending_action = {"kind": "assign_morning_session", "params": p}
            comp = {"type": "action_confirm", "data": {
                "title": "Confirm Morning Session + WhatsApp", "action": "assign_morning_session",
                "rows": [
                    {"k": "Student", "v": st["name"]},
                    {"k": "Date", "v": _fmt_date(sdate)},
                    {"k": "Activity", "v": stype},
                    {"k": "Topic / Brief", "v": topic, "editable": True},
                ],
            }}
            return {"components": [comp], "summary": {"status": "awaiting_confirmation", "spoken": f"Ready to assign {st['name']} tomorrow morning's {stype} ({topic}) and send a WhatsApp reminder. Tap Confirm or say yes."}}

        if name == "prepare_create_fee":
            st = self.client.resolve_student(str(args.get("student_name") or ""))
            if not st or not st.get("id"):
                return {"components": [build_component("advisor_students", self.client)], "summary": {"error": "Student not found."}}
            p = {"student_id": st["id"], "student_name": st["name"], "label": str(args.get("label") or "Course Instalment"), "amount": float(args.get("amount", 0)), "fine": 0.0, "due_date": str(args.get("due_date") or "")}
            self.pending_action = {"kind": "create_fee", "params": p}
            comp = {"type": "action_confirm", "data": {"title": "Confirm Add Fee Record", "action": "create_fee", "rows": [{"k": "Student", "v": st["name"]}, {"k": "Label", "v": p["label"]}, {"k": "Amount", "v": f"₹{int(p['amount'])}"}]}}
            return {"components": [comp], "summary": {"status": "awaiting_confirmation", "spoken": f"Ready to add a fee of {int(p['amount'])} rupees for {st['name']}. Tap Confirm or say yes."}}

        if name == "prepare_create_feedback":
            st = self.client.resolve_student(str(args.get("student_name") or ""))
            if not st or not st.get("id"):
                return {"components": [build_component("advisor_students", self.client)], "summary": {"error": "Student not found in your roster."}}
            ttl = str(args.get("title") or "Weekly Reflection").strip()
            desc = str(args.get("description") or "").strip()
            due = str(args.get("due_date") or "").strip()
            self.pending_action = {"kind": "create_feedback", "params": {"student_id": st["id"], "student_name": st["name"], "title": ttl, "description": desc, "due_date": due}}
            comp = {"type": "action_confirm", "data": {"title": "Confirm Assign Feedback", "action": "create_feedback", "rows": [{"k": "Student", "v": st["name"]}, {"k": "Title", "v": ttl}, {"k": "Prompt", "v": desc or "Share your reflection for this week.", "editable": True}]}}
            return {"components": [comp], "summary": {"status": "awaiting_confirmation", "spoken": f"Ready to assign reflection '{ttl}' to {st['name']}. Tap Confirm or say yes."}}

        if name == "prepare_create_student":
            nm = str(args.get("name") or "").strip()
            em = str(args.get("email") or "").strip().lower()
            if not nm or not em:
                return {"components": [], "summary": {"error": "Ask for the student's full name and Gmail address."}}
            courses_info = (self.client.advisor_courses() or {}).get("courses") or []
            cq = str(args.get("course_name") or "").strip().lower()
            crs = next((c for c in courses_info if cq and cq in c["name"].lower()), courses_info[0] if courses_info else {"id": 1, "name": "Data Science"})
            p = {"name": nm, "email": em, "password": str(args.get("password") or "").strip(), "course_id": int(crs["id"]), "course_name": crs["name"], "batch": str(args.get("batch") or "C72").strip()}
            self.pending_action = {"kind": "create_student", "params": p}
            comp = {"type": "action_confirm", "data": {"title": "Confirm Create Student", "action": "create_student", "rows": [{"k": "Name", "v": nm}, {"k": "Email", "v": em}, {"k": "Course", "v": crs["name"]}, {"k": "Batch", "v": p["batch"]}]}}
            return {"components": [comp], "summary": {"status": "awaiting_confirmation", "spoken": f"Ready to create student {nm} in {crs['name']}. Tap Confirm or say yes."}}

        if name == "get_advisor_courses":
            cinfo = self.client.advisor_courses()
            return {"components": [], "summary": cinfo}

        if name == "clear_notifications":
            self.client.mark_notifications_read()
            return {"components": [build_component("notifications", self.client)], "summary": {"ok": True}}

        # --- READ TOOL MAPPING ---
        rmap = {
            "get_dashboard": "dashboard", "get_live_tracking": "live_tracking", "get_profile": "profile", "get_attendance": "attendance",
            "get_leaves": "leave_history", "get_messages": "chat_thread", "get_syllabus": "syllabus",
            "get_tasks": "tasks", "get_reviews": "review_history", "get_feedback": "feedback",
            "get_softskills": "softskills", "get_leaderboard": "leaderboard", "get_fees": "fees",
            "get_notifications": "notifications",
            "get_advisor_dashboard": "advisor_dashboard", "get_advisor_students": "advisor_students",
            "get_advisor_inbox": "advisor_inbox", "get_student_messages": "chat_thread",
            "get_advisor_leaves": "advisor_leaves", "get_advisor_attendance": "advisor_attendance",
            "get_advisor_tasks": "advisor_tasks", "get_advisor_reviews": "advisor_reviews",
            "get_scheduled_reviews": "advisor_scheduled_reviews",
            "get_morning_sessions": "advisor_morning_sessions",
            "get_advisor_softskills": "advisor_softskills", "get_advisor_feedback": "feedback",
        }
        ctype = rmap.get(name)
        comp = build_component(ctype, self.client, extra=args) if ctype else None
        return {"components": [comp] if comp else [], "summary": (comp or {}).get("data") or {"error": "unavailable"}}

    def _finalize_language(self, msg_en: str, reply_lang: str) -> str:
        msg = self._clean(msg_en)
        if not msg:
            return "വിവരങ്ങൾ സ്ക്രീനിൽ കാണാം." if reply_lang == "ml" else "Here are your details on screen."
        if _has_foreign_script(msg):
            msg = re.sub(r"[\u0900-\u0cff\u0d80-\u1fff\u3000-\u9fff\uac00-\ud7af\u0400-\u08ff]+", " ", msg)
            msg = re.sub(r"\s+", " ", msg).strip()
        ml_count = len(re.findall(r"[\u0d00-\u0d7f]", msg))
        en_count = len(re.findall(r"[A-Za-z]", msg))
        if reply_lang == "ml":
            if ml_count >= 6 and ml_count >= en_count:
                return msg
            ml = _translate(msg, "en", "ml")
            if ml and len(re.findall(r"[\u0d00-\u0d7f]", ml)) >= 3:
                return ml.replace("നമസ്കാരം!", "ഹായ്!")
            return msg
        if ml_count > 0:
            en = _translate(msg, "ml", "en")
            if en and len(re.findall(r"[A-Za-z]", en)) >= 3:
                return en
        return msg

    def _remember(self, user_text: str, assistant_text: str) -> None:
        self.history.append({"role": "user", "content": user_text})
        self.history.append({"role": "assistant", "content": assistant_text})
        self.history = self.history[-MAX_HISTORY:]

    @staticmethod
    def _dedupe(comps: list[dict]) -> list[dict]:
        seen, out = set(), []
        for c in comps:
            k = (c or {}).get("type")
            if k and k not in seen:
                seen.add(k)
                out.append(c)
        return out
