# ─────────────────────────────────────────────────────────────────────────────
#  Nexus Strategy — Smart Lead Concierge Backend v3
#  Fixed: all 30 identified bugs + hardened against input attacks
# ─────────────────────────────────────────────────────────────────────────────

from flask import Flask, request, jsonify
from flask_cors import CORS
import re, unicodedata, html, time
from collections import defaultdict

app = Flask(__name__)
CORS(app)

# ══════════════════════════════════════════════════════════════════════════════
#  RATE LIMITER  (fix #26 — no rate limiting)
# ══════════════════════════════════════════════════════════════════════════════

_rate_store = defaultdict(list)
RATE_LIMIT   = 30   # max requests
RATE_WINDOW  = 60   # per 60 seconds

def is_rate_limited(ip: str) -> bool:
    now  = time.time()
    hits = [t for t in _rate_store[ip] if now - t < RATE_WINDOW]
    _rate_store[ip] = hits
    if len(hits) >= RATE_LIMIT:
        return True
    _rate_store[ip].append(now)
    return False


# ══════════════════════════════════════════════════════════════════════════════
#  INPUT SANITIZATION  (fixes #16, #17, #18, #19, #20, #21, #22)
# ══════════════════════════════════════════════════════════════════════════════

MAX_INPUT_LEN = 300   # fix #16 — no length cap

def sanitize(text: str) -> str:
    """
    - Cap length
    - Strip HTML/script tags  (fix #17)
    - Normalize unicode fullwidth chars  (fix #18)
    - Collapse whitespace/newlines  (fix #19)
    - Strip emoji  (fix #22)
    - Escape remaining HTML entities
    """
    if not text:
        return ""
    # Cap
    text = text[:MAX_INPUT_LEN]
    # HTML entity escape — kills <script> etc  (fix #17)
    text = html.escape(text, quote=False)
    # Remove any residual HTML tags
    text = re.sub(r"<[^>]+>", "", text)
    # Normalize unicode fullwidth → ASCII  (fix #18)
    text = unicodedata.normalize("NFKC", text)
    text = text.encode("ascii", "ignore").decode("ascii")
    # Strip emoji (non-ASCII survived? gone now after encode/decode)
    # Collapse newlines → space  (fix #19)
    text = re.sub(r"[\r\n\t]+", " ", text)
    # Collapse multiple spaces
    text = re.sub(r" {2,}", " ", text).strip()
    return text


def normalize(text: str) -> str:
    """Lowercase + strip for matching."""
    return re.sub(r"\s+", " ", text.lower().strip())


# ══════════════════════════════════════════════════════════════════════════════
#  GIBBERISH + OFF-TOPIC GUARDS
# ══════════════════════════════════════════════════════════════════════════════

def is_gibberish(text: str) -> bool:
    t = text.strip()
    if len(t) < 2: return True
    alpha = sum(c.isalpha() for c in t)
    if alpha / max(len(t), 1) < 0.25: return True
    if re.fullmatch(r"(.)\1{4,}", t): return True
    return False

def is_off_topic(text: str) -> bool:
    t = normalize(text)
    patterns = [
        r"^(what|who|how|why|when|where|can you|do you|are you|tell me)\b",
        r"(your services|about you|what you do|how does this work|what is this)",
        r"(i don.?t (want|need|like)|not interested|wrong (place|bot|site))",
        r"^(hi|hello|hey|sup|yo|greetings|good (morning|afternoon|evening))$",
    ]
    return any(re.search(p, t) for p in patterns)


# ══════════════════════════════════════════════════════════════════════════════
#  NAME & COMPANY EXTRACTION
#  Fixes: #1 (apostrophe), #9 (&), #20 (ALL CAPS), #21 (Arabic prefix)
# ══════════════════════════════════════════════════════════════════════════════

NAME_DEFLECTORS = re.compile(
    r"^(just\s+call\s+me|call\s+me|you\s+can\s+call\s+me|my\s+friends?\s+call\s+me)\s+",
    re.IGNORECASE
)

# Company separators — words that split name from company
COMPANY_INTRO = r"(?:company'?s?\s+name\s+is|company\s+is|business\s+is|firm\s+is|org(?:anization)?'?s?\s+(?:name\s+is|is))"

def _clean_company(s: str) -> str:
    """Normalize ampersand, trim, title-case."""
    s = s.replace("&amp;", "&").strip()
    return _title(s)

def _title(s: str) -> str:
    skip = {"a","an","the","and","or","of","for","in","on","at","to","with","by"}
    words = s.strip().split()
    if not words: return s
    return " ".join(
        w.capitalize() if (i == 0 or w.lower() not in skip) else w.lower()
        for i, w in enumerate(words)
    )

def extract_name_company(raw: str) -> dict:
    # Strip I am / I'm prefix when no company separator follows
    t = NAME_DEFLECTORS.sub("", raw).strip()
    if re.match(r"^i(?:\s+am|'?m)\s+", t, re.IGNORECASE):
        if not re.search(r"\b(?:from|at|with|representing)\b", t, re.IGNORECASE):
            t = re.sub(r"^i(?:\s+am|'?m)\s+", "", t, flags=re.IGNORECASE).strip()

    n = normalize(t)
    result = {"name": None, "company": None}

    # Pattern 1: "my name is X and company('s) name is Y"  — fix #1 apostrophe
    m = re.search(
        r"(?:my\s+)?name\s+is\s+([a-z][a-z\s\-'\.]{1,40}?)"
        + r"(?:\s+and\s+)" + COMPANY_INTRO + r"(?:\s+(.+))?$", n)
    if m:
        result["name"]    = _title(m.group(1).strip())
        if m.group(2): result["company"] = _clean_company(m.group(2).strip())
        return result

    # Pattern 1b: direct "company('s) name is Y" anywhere in string
    m_comp = re.search(rf"{COMPANY_INTRO}\s+(.+)", n)
    m_name = re.search(r"(?:my\s+)?name\s+is\s+([a-z][a-z\s\-'\.]+?)(?:\s+and|\s*$)", n)
    if m_name and m_comp:
        result["name"]    = _title(m_name.group(1).strip())
        result["company"] = _clean_company(m_comp.group(1).strip())
        return result

    # Pattern 2: "I'm X from/at Y"
    m = re.search(r"i(?:'?m| am)\s+([a-z][a-z\s\-'\.]{1,30}?)\s+(?:from|at|with|representing)\s+(.+)", n)
    if m:
        result["name"]    = _title(m.group(1).strip())
        result["company"] = _clean_company(m.group(2).strip())
        return result

    # Pattern 3: reversed "company is Y, name is X"
    m = re.search(rf"{COMPANY_INTRO}\s+([a-z].+?)[,\s]+(?:my\s+)?name\s+is\s+([a-z].+)", n)
    if m:
        result["company"] = _clean_company(m.group(1).strip())
        result["name"]    = _title(m.group(2).strip())
        return result

    # Pattern 4: "X from/at Y" (no I'm)
    m = re.match(r"^([A-Za-z][A-Za-z\s\-'\.]{1,30}?)\s+(?:from|at|with)\s+(.+)$", t)
    if m:
        result["name"]    = _title(m.group(1).strip())
        result["company"] = _clean_company(m.group(2).strip())
        return result

    # Pattern 5: "name: X | company: Y"
    m_name = re.search(r"name\s*[:\-]\s*([A-Za-z][A-Za-z\s\-'\.]{1,30})", t, re.IGNORECASE)
    m_comp = re.search(r"(?:company|business|firm|org)\s*[:\-]\s*([A-Za-z].+)", t, re.IGNORECASE)
    if m_name:
        result["name"] = _title(m_name.group(1).strip())
        if m_comp: result["company"] = _clean_company(m_comp.group(1).strip())
        return result

    # Pattern 6: "X, Y" or "X - Y"
    m = re.match(r"^([A-Za-z][A-Za-z\s\-'\.]{1,30}?)\s*[,\-]\s*(.+)$", t)
    if m:
        result["name"]    = _title(m.group(1).strip())
        result["company"] = _clean_company(m.group(2).strip())
        return result

    # Pattern 7: bare name (1-3 alpha words)
    m = re.match(r"^([A-Za-z][A-Za-z\-'\.]+(?:\s+[A-Za-z][A-Za-z\-'\.]+){0,2})$", t)
    if m:
        result["name"] = _title(m.group(1).strip())
        return result

    # Fallback — first word-cluster as name
    words = re.findall(r"[A-Za-z][A-Za-z\-'\.]*", t)
    if words:
        result["name"] = _title(" ".join(words[:3]))
    return result


# ══════════════════════════════════════════════════════════════════════════════
#  BUDGET EXTRACTION
#  Fixes: #2 ($ at end), #5 (comma+dollars), #6 (word+dollars), #7 (USD suffix),
#         #12 ($1 edge), #14 (billion sanity), #30 (minimum threshold)
# ══════════════════════════════════════════════════════════════════════════════

NO_BUDGET_PHRASES = [
    r"no budget", r"don.?t have", r"not sure", r"unsure", r"haven.?t decided",
    r"\btbd\b", r"to be determined", r"flexible", r"open to discuss",
    r"\bdepends\b", r"not decided", r"\bunknown\b", r"\bn/?a\b",
    r"no idea", r"haven.?t thought", r"not there yet", r"none yet",
]

NUM_WORDS = {
    "zero":0,"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,
    "seven":7,"eight":8,"nine":9,"ten":10,"eleven":11,"twelve":12,
    "thirteen":13,"fourteen":14,"fifteen":15,"sixteen":16,"seventeen":17,
    "eighteen":18,"nineteen":19,"twenty":20,"twenty five":25,"thirty":30,
    "forty":40,"fifty":50,"sixty":60,"seventy":70,"eighty":80,"ninety":90,
}

MULTIPLIERS = {
    "k":1_000,"thousand":1_000,"m":1_000_000,"million":1_000_000,
    "billion":1_000_000_000,"b":1_000_000_000,
}

# Sanity caps — fix #14
MAX_BUDGET     = 50_000_000   # $50M hard cap
MIN_MEANINGFUL = 100          # fix #30 — anything under $100 is noise

def _apply_mult(val: float, suffix: str) -> float:
    return val * MULTIPLIERS.get((suffix or "").lower().strip(), 1)

def _words_to_number(text: str):
    """Convert written numbers + multipliers. 'ten grand' → 10000."""
    t = text.lower().strip()
    t = re.sub(r"\bgrand\b", "thousand", t)
    t = re.sub(r"\bbucks?\b|\busd\b|\bus dollars?\b|\bdollars?\b", "", t)
    t = re.sub(r"\baround\b|\babout\b|\broughly\b|\bapprox\w*\b|\bi guess\b|\bguess\b", "", t).strip()
    for word, val in sorted(NUM_WORDS.items(), key=lambda x: -len(x[0])):
        m = re.search(rf"\b{re.escape(word)}\b\s*(thousand|million|billion|k\b|m\b|b\b)?", t)
        if m:
            mult = (m.group(1) or "").lower()
            return _apply_mult(val, mult) if mult else float(val)
    return None

def extract_budget(text: str) -> dict:
    n  = normalize(text)
    raw = text.strip()

    for pat in NO_BUDGET_PHRASES:
        if re.search(pat, n):
            return {"amount": None, "raw": raw, "has_budget": False}

    # Strip noise — fix #2 ($ at end), #5 (dollars suffix), #7 (USD)
    cleaned = re.sub(r"[$,]", "", n)
    cleaned = re.sub(
        r"\b(around|about|roughly|approximately|approx|i guess|guess|my budget is|budget is|"
        r"we have|we.?ve got|looking at|looking to spend|willing to spend)\b", "", cleaned)
    cleaned = re.sub(r"\b(usd|us dollars?|dollars?|bucks?)\b", "", cleaned).strip()

    # ── Range: "5k to 15k", "between 5k and 15k" ─────────────────────────
    rm = re.search(
        r"(\d+(?:\.\d+)?)\s*(k|m|b|thousand|million|billion)?\s*"
        r"(?:to|and|-|–)\s*"
        r"(\d+(?:\.\d+)?)\s*(k|m|b|thousand|million|billion)?",
        cleaned)
    if rm:
        lo = _apply_mult(float(rm.group(1)), rm.group(2) or "")
        hi = _apply_mult(float(rm.group(3)), rm.group(4) or "")
        mid = int((lo + hi) / 2)
        mid = min(mid, MAX_BUDGET)
        return {"amount": mid, "raw": raw, "has_budget": mid >= MIN_MEANINGFUL}

    # ── Single numeric: "10k", "20000", "1.5m" ───────────────────────────
    nm = re.search(r"(\d+(?:\.\d+)?)\s*(k|m|b|thousand|million|billion)?", cleaned)
    if nm:
        val = _apply_mult(float(nm.group(1)), nm.group(2) or "")
        val = min(val, MAX_BUDGET)
        if val >= MIN_MEANINGFUL:
            return {"amount": int(val), "raw": raw, "has_budget": True}
        # Sub-$100 — treat as no real budget  (fix #12, #30)
        return {"amount": int(val), "raw": raw, "has_budget": False}

    # ── Written number fallback: "ten grand", "fifteen thousand" ─────────
    wv = _words_to_number(n)
    if wv is not None and wv >= MIN_MEANINGFUL:
        return {"amount": int(min(wv, MAX_BUDGET)), "raw": raw, "has_budget": True}

    return {"amount": None, "raw": raw, "has_budget": False}


# ══════════════════════════════════════════════════════════════════════════════
#  TIMELINE EXTRACTION
#  Fixes: #3 (any N days/weeks), numeric day/week ranges
# ══════════════════════════════════════════════════════════════════════════════

TIMELINE_IMMEDIATE = [
    r"\bimmediately\b", r"\basap\b", r"\bright\s+away\b", r"\bright\s+now\b",
    r"\bnow\b", r"\btoday\b", r"\bthis\s+week\b", r"\burgent(ly)?\b",
    r"as\s+soon\s+as\s+possible", r"start\s+(?:right\s+)?now",
    r"kick\s+off\s+(?:now|immediately|today)", r"\byesterday\b",
]

# Fix #3 — match ANY numeric day/week count, not just 30/60/90
TIMELINE_SOON_PATTERNS = [
    # "within the next N days/weeks" where N <= 90
    r"within\s+(?:the\s+)?next\s+(\d+)\s+(days?|weeks?)",
    r"in\s+(\d+)\s+(days?|weeks?)",
    r"(\d+)\s*(days?|weeks?)\s+(?:from now|time|away)",
    # Named soon patterns
    r"next\s+(?:few\s+)?(?:week|month)s?",
    r"this\s+(?:month|quarter)",
    r"\bq[1-4]\b",
    r"next\s+quarter",
    r"planning\s+(?:for\s+)?(?:this|next)\s+(?:month|quarter)",
    r"end\s+of\s+(?:the\s+)?month",
    r"coming\s+months?",
    r"couple\s+(?:of\s+)?(?:weeks?|months?)",
    r"few\s+months?",
    r"short\s+(?:term|notice)",
    r"pretty\s+soon", r"very\s+soon",
    r"30\s*[-–to]*\s*90\s+days?",
]

TIMELINE_LATER = [
    r"6\s*\+?\s*months?", r"half\s+a\s+year", r"next\s+year",
    r"\beventually\b", r"no\s+(?:rush|hurry)", r"\bexploring\b",
    r"just\s+(?:looking|browsing|researching|checking)",
    r"not\s+(?:yet|sure|ready)", r"\bsomeday\b",
    r"down\s+the\s+(?:road|line)", r"long.?term",
    r"when\s+(?:we|i)\s+(?:are|am|get)\s+ready",
    r"(\d+)\s*\+?\s*months?",  # "6+ months", "8 months"
]

def _numeric_timeline(text: str):
    """
    Extract numeric day/week counts and classify.
    'within the next 15 days' → soon
    'in 2 weeks' → soon
    'in 6 months' → later
    """
    n = normalize(text)

    # Months — anything ≥ 3 months = later
    m = re.search(r"(\d+)\s*\+?\s*months?", n)
    if m:
        months = int(m.group(1))
        return "later" if months >= 3 else "soon"

    # Days
    m = re.search(r"(?:within\s+(?:the\s+)?next\s+|in\s+|next\s+)(\d+)\s+days?", n)
    if m:
        days = int(m.group(1))
        if days <= 7:   return "immediate"
        if days <= 90:  return "soon"
        return "later"

    # Weeks
    m = re.search(r"(?:within\s+(?:the\s+)?next\s+|in\s+|next\s+)(\d+)\s+weeks?", n)
    if m:
        weeks = int(m.group(1))
        if weeks <= 1:   return "immediate"
        if weeks <= 12:  return "soon"
        return "later"

    return None

def extract_timeline(text: str) -> dict:
    n   = normalize(text)
    raw = text.strip()

    # Numeric extraction first — most precise  (fix #3)
    numeric = _numeric_timeline(text)
    if numeric:
        return {"tier": numeric, "raw": raw}

    for pat in TIMELINE_IMMEDIATE:
        if re.search(pat, n): return {"tier": "immediate", "raw": raw}

    for pat in TIMELINE_SOON_PATTERNS:
        if re.search(pat, n): return {"tier": "soon", "raw": raw}

    for pat in TIMELINE_LATER:
        if re.search(pat, n): return {"tier": "later", "raw": raw}

    return {"tier": "unknown", "raw": raw}


# ══════════════════════════════════════════════════════════════════════════════
#  LOCATION EXTRACTION
#  Fixes: #4 (Middle East gaps), #8 (number before location), #10 (remote+city),
#         location place name cleaned of "In " prefix
# ══════════════════════════════════════════════════════════════════════════════

COVERED_LOCATIONS = [
    # North America
    "united states","usa","us","canada","mexico",
    # Europe
    "united kingdom","uk","england","scotland","wales","ireland","germany",
    "france","netherlands","spain","italy","sweden","norway","denmark",
    "finland","switzerland","austria","belgium","portugal","poland",
    "czech republic","czechia","hungary","romania","greece",
    # Oceania
    "australia","new zealand",
    # Middle East — fix #4
    "uae","united arab emirates","dubai","abu dhabi","saudi arabia",
    "riyadh","jeddah","mecca","medina","qatar","doha","kuwait",
    "bahrain","oman","muscat","jordan","amman","lebanon","beirut",
    "israel","tel aviv","jerusalem",
    # Asia
    "singapore","india","pakistan","japan","south korea","hong kong","taiwan",
    # Africa
    "south africa","cape town","johannesburg","nigeria","lagos","kenya","nairobi",
    # Major cities
    "new york","los angeles","chicago","houston","dallas","miami","seattle",
    "san francisco","boston","washington","atlanta","phoenix","denver",
    "london","paris","berlin","amsterdam","madrid","rome","barcelona",
    "zurich","geneva","vienna","brussels","stockholm","oslo","copenhagen",
    "toronto","vancouver","montreal","sydney","melbourne","brisbane","auckland",
    "karachi","lahore","islamabad","mumbai","delhi","bangalore","hyderabad",
    "chennai","kolkata","seoul","tokyo","osaka","shanghai","beijing",
    "dublin","edinburgh","manchester","birmingham","glasgow",
]

PARTIAL_LOCATIONS = [
    "asia","southeast asia","latin america","south america","brazil",
    "argentina","colombia","chile","peru","africa","eastern europe",
    "russia","china","vietnam","thailand","indonesia","philippines",
    "nigeria","kenya","egypt","turkey","ukraine","bangladesh",
    "sri lanka","myanmar","cambodia","malaysia","morocco","ghana",
    "ethiopia","tanzania","senegal","ivory coast",
]

REMOTE_PATTERNS = [
    r"\bremote\b", r"fully\s+remote", r"online\s+only",
    r"\banywhere\b", r"no\s+(fixed\s+)?location",
    r"don.?t\s+have\s+(?:an?\s+)?office",
    r"work\s+from\s+(?:home|anywhere)", r"distributed\s+team",
    r"work\s+from\s+home", r"\bwfh\b", r"no\s+specific\s+location",
    r"location\s+doesn.?t\s+matter", r"doesn.?t\s+matter\s+where",
]

# Fix #10 — "remote BUT in X" — remote keyword but city specified after
REMOTE_BUT_CITY = re.compile(
    r"remote\b.+?\b(?:in|based in|from|at)\s+([A-Za-z][A-Za-z\s,]+)",
    re.IGNORECASE
)

def extract_location(text: str) -> dict:
    n   = normalize(text)
    raw = text.strip()

    # Fix #10: "remote but I am in Dubai" — extract the city, ignore remote
    m = REMOTE_BUT_CITY.search(raw)
    if m:
        city_text = m.group(1).strip()
        # Run location logic on just the city part
        return extract_location(city_text)

    # Fix #8 — strip leading numbers ("a team of 5 based in London")
    n_clean = re.sub(r"\b(?:a\s+)?(?:team|company|group|office)\s+of\s+\d+\s+", "", n)

    # Strip filler prefixes
    n_clean = re.sub(
        r"(?:i(?:'?m| am)|we(?:'?re| are))\s*"
        r"(?:based|located|situated|working|operating|calling)?\s*"
        r"(?:in|from|at|out\s+of|near|around)?\s*", "", n_clean).strip()
    n_clean = re.sub(
        r"our\s+(?:office|team|company|business|hq|headquarters)\s+"
        r"(?:is\s+)?(?:in|based\s+in|located\s+in)?\s*", "", n_clean).strip()
    # Strip bare leading "in " prefix — fix location showing "In Mecca"
    n_clean = re.sub(r"^in\s+", "", n_clean).strip()

    if not n_clean:
        n_clean = n

    # Remote check (only if no city override)
    for pat in REMOTE_PATTERNS:
        if re.search(pat, n_clean):
            return {"coverage": "remote", "place": "Remote", "raw": raw}

    # Covered
    for loc in COVERED_LOCATIONS:
        if re.search(rf"\b{re.escape(loc)}\b", n_clean):
            return {"coverage": "covered", "place": _title(loc), "raw": raw}

    # Partial
    for loc in PARTIAL_LOCATIONS:
        if re.search(rf"\b{re.escape(loc)}\b", n_clean):
            return {"coverage": "partial", "place": _title(loc), "raw": raw}

    # Unknown city — extract clean name, give partial credit
    # Remove commas-separated country suffix if unrecognized
    city_match = re.match(r"^([A-Za-z][A-Za-z\s\-]+?)(?:,.*)?$", n_clean.strip())
    if city_match and len(city_match.group(1).strip()) > 1:
        return {"coverage": "partial", "place": _title(city_match.group(1).strip()), "raw": raw}

    return {"coverage": "unknown", "place": raw, "raw": raw}


# ══════════════════════════════════════════════════════════════════════════════
#  SCORING ENGINE
#  Fixes: #11 (score manipulation), #13 (flexible=1), #27 (remote=2),
#         #28 (unknown budget), #29 (anywhere=2)
# ══════════════════════════════════════════════════════════════════════════════

def score_budget(b: dict) -> int:
    # fix #13 — flexible/unknown after re-ask = 0, not 1
    if not b["has_budget"]:
        return 0
    amt = b["amount"] or 0
    if amt >= 15_000: return 4
    if amt >= 10_000: return 3
    if amt >= 5_000:  return 2
    return 1   # has a budget but under $5k — keep them in pipeline, score 1

def score_timeline(t: dict) -> int:
    return {"immediate": 3, "soon": 2, "later": 1, "unknown": 0}[t["tier"]]
    # fix #11 — unknown = 0 now, not 1 — can't game score by being vague

def score_location(l: dict) -> int:
    # fix #27, #29 — remote/anywhere = 1, not 2
    return {"covered": 3, "partial": 2, "remote": 1, "unknown": 0}[l["coverage"]]

def compute_final(budget: dict, timeline: dict, location: dict) -> dict:
    b = score_budget(budget)
    t = score_timeline(timeline)
    l = score_location(location)
    total = b + t + l  # max = 10

    if total >= 8:
        status = "High Priority"
        action = (
            "You're a high priority for us — our Lead Strategist is ready to connect.\n\n"
            "Book your discovery call here: "
            "[Schedule a Call](https://calendly.com/nexus-strategy/discovery-call)"
        )
    elif total >= 5:
        status = "Standard"
        action = (
            "Thanks for sharing that! I've logged your details and our team will "
            "reach out within **24 hours** to discuss next steps."
        )
    else:
        status = "Not a Fit"
        action = (
            "Thanks for the info. Based on what you've shared, we might not be the best fit "
            "for this specific project right now — but our blog has plenty of free resources:\n\n"
            "[Visit our Blog](https://nexusstrategy.io/blog)"
        )

    return {
        "budget_score": b, "timeline_score": t, "location_score": l,
        "total": total, "status": status, "action": action,
    }


# ══════════════════════════════════════════════════════════════════════════════
#  SESSION VALIDATION  (fixes #23, #24, #25)
# ══════════════════════════════════════════════════════════════════════════════

ALLOWED_SESSION_KEYS = {
    "name", "company",
    "budget_raw", "budget_amount", "budget_has", "budget_reasked",
    "timeline_tier", "timeline_raw", "timeline_reasked",
    "location_coverage", "location_place", "location_raw",
}

def validate_session(session: dict) -> dict:
    """
    Strip any injected keys from session.  (fix #25)
    Only allow known keys with correct types.
    """
    clean = {}
    for k, v in session.items():
        if k not in ALLOWED_SESSION_KEYS:
            continue  # drop unknown keys
        # Type enforcement
        if k in ("budget_amount",) and not isinstance(v, (int, float, type(None))):
            continue
        if k in ("budget_has", "budget_reasked", "timeline_reasked") and not isinstance(v, bool):
            continue
        if isinstance(v, str) and len(v) > 500:
            v = v[:500]  # cap string values
        clean[k] = v
    return clean

VALID_STEPS = {"name_company", "budget", "timeline", "location"}

def validate_step_sequence(step: str, session: dict) -> bool:
    """
    Prevent skipping steps.  (fix #24)
    Each step requires the previous one to be completed.
    """
    if step == "name_company":
        return True
    if step == "budget":
        return bool(session.get("name"))
    if step == "timeline":
        return bool(session.get("name")) and "budget_raw" in session
    if step == "location":
        return bool(session.get("name")) and "budget_raw" in session and "timeline_tier" in session
    return False


# ══════════════════════════════════════════════════════════════════════════════
#  CONVERSATION STATE MACHINE
# ══════════════════════════════════════════════════════════════════════════════

REASKING = {
    "name_company": (
        "I didn't quite catch that — could you share your **name** and **company**?\n\n"
        "For example: _\"Jane Smith, Acme Corp\"_ or _\"My name is John and company is TechBase\"_"
    ),
    "budget": (
        "Could you give me a rough budget figure? Even a ballpark works.\n\n"
        "For example: _\"around $10k\"_, _\"$5k–$15k\"_, or _\"roughly $20,000\"_"
    ),
    "timeline": (
        "When are you looking to get started?\n\n"
        "For example: _\"immediately\"_, _\"within 15 days\"_, _\"next month\"_, or _\"6+ months\"_"
    ),
    "location": (
        "Where is your team or business based? A city or country works fine.\n\n"
        "For example: _\"Riyadh, Saudi Arabia\"_ or _\"London, UK\"_"
    ),
}

OFF_TOPIC_MSG = (
    "I can definitely help with that once we finish these **3 quick setup questions**! "
    "Let's keep going — "
)

def build_bot_response(step: str, session: dict, user_input: str = None) -> dict:

    if step == "intro":
        return {
            "message": (
                "Hi! 👋 I'm the Digital Assistant for **Nexus Strategy**.\n\n"
                "I'll help connect you with the right person on our team — "
                "it only takes a minute.\n\n"
                "To start: **what's your name and company?**"
            ),
            "next_step": "name_company",
            "session_data": session,
        }

    if step not in VALID_STEPS:
        return {"message": "Something went wrong. Let's start over.", "next_step": "intro", "session_data": {}}

    # Fix #24 — step sequence enforcement
    if not validate_step_sequence(step, session):
        return {
            "message": "Let's go in order! **What's your name and company?**",
            "next_step": "name_company",
            "session_data": {},
        }

    if not user_input or is_gibberish(user_input):
        return {"message": REASKING[step], "next_step": step, "session_data": session}

    if step != "name_company" and is_off_topic(user_input):
        return {"message": OFF_TOPIC_MSG + REASKING[step], "next_step": step, "session_data": session}

    # ── name_company ─────────────────────────────────────────────────────────
    if step == "name_company":
        ext     = extract_name_company(user_input)
        name    = ext.get("name")
        company = ext.get("company")
        if not name or len(name.strip()) < 2:
            return {"message": REASKING["name_company"], "next_step": "name_company", "session_data": session}
        session["name"]    = name
        session["company"] = company if company else "Not provided"
        greeting = f"Great to meet you, **{name}**"
        if company:
            greeting += f" from **{company}**"
        return {
            "message": (
                f"{greeting}! 👋\n\n"
                "To make sure we're a fit — **do you have a budget range in mind?**\n\n"
                "_(Standard projects typically start at $5,000.)_"
            ),
            "next_step": "budget",
            "session_data": session,
        }

    # ── budget ───────────────────────────────────────────────────────────────
    if step == "budget":
        budget = extract_budget(user_input)
        session["budget_raw"]    = budget["raw"]
        session["budget_amount"] = budget["amount"]
        session["budget_has"]    = budget["has_budget"]

        if not budget["has_budget"]:
            if session.get("budget_reasked"):
                session.update({"budget_raw": "No budget specified", "budget_amount": 0, "budget_has": False})
            else:
                session["budget_reasked"] = True
                return {
                    "message": (
                        "No worries! Just to double-check — any rough range, even flexible?\n\n"
                        "_If truly none yet, just say **'none'** and we'll move on._"
                    ),
                    "next_step": "budget",
                    "session_data": session,
                }

        return {
            "message": "Perfect. **Are you looking to start this immediately, or within the next 30–90 days?**",
            "next_step": "timeline",
            "session_data": session,
        }

    # ── timeline ─────────────────────────────────────────────────────────────
    if step == "timeline":
        timeline = extract_timeline(user_input)
        session["timeline_tier"] = timeline["tier"]
        session["timeline_raw"]  = timeline["raw"]

        if timeline["tier"] == "unknown":
            if session.get("timeline_reasked"):
                session["timeline_tier"] = "unknown"  # keep as unknown = 0 score
            else:
                session["timeline_reasked"] = True
                return {
                    "message": (
                        "Could you be a bit more specific?\n\n"
                        "For example: _\"immediately\"_, _\"within 15 days\"_, "
                        "_\"next quarter\"_, or _\"6+ months\"_."
                    ),
                    "next_step": "timeline",
                    "session_data": session,
                }

        return {
            "message": (
                "Almost done! **Where are you or your team located?**\n\n"
                "_(City or country — we want to confirm timezone coverage.)_"
            ),
            "next_step": "location",
            "session_data": session,
        }

    # ── location → score ─────────────────────────────────────────────────────
    if step == "location":
        location = extract_location(user_input)
        session["location_coverage"] = location["coverage"]
        session["location_place"]    = location["place"]
        session["location_raw"]      = location["raw"]

        budget_dict = {
            "amount":     session.get("budget_amount"),
            "has_budget": session.get("budget_has", False),
            "raw":        session.get("budget_raw", ""),
        }
        timeline_dict = {
            "tier": session.get("timeline_tier", "unknown"),
            "raw":  session.get("timeline_raw", ""),
        }
        location_dict = {
            "coverage": location["coverage"],
            "place":    location["place"],
            "raw":      location["raw"],
        }

        result = compute_final(budget_dict, timeline_dict, location_dict)

        lead_summary = {
            "lead_name": session.get("name", ""),
            "company":   session.get("company", ""),
            "budget":    session.get("budget_raw", ""),
            "timeline":  session.get("timeline_raw", ""),
            "location":  location["place"],
            "score":     result["total"],
            "status":    result["status"],
            "score_breakdown": {
                "budget":   result["budget_score"],
                "timeline": result["timeline_score"],
                "location": result["location_score"],
            },
        }

        return {
            "message":      f"Thanks for sharing all that! Here's where we stand:\n\n{result['action']}",
            "next_step":    "result",
            "session_data": session,
            "score":        result["total"],
            "status":       result["status"],
            "lead_summary": lead_summary,
        }

    return {"message": "Unexpected error.", "next_step": "intro", "session_data": {}}


# ══════════════════════════════════════════════════════════════════════════════
#  FLASK ENDPOINTS
# ══════════════════════════════════════════════════════════════════════════════

@app.route("/api/start", methods=["POST"])
def start():
    return jsonify(build_bot_response("intro", {}))


@app.route("/api/message", methods=["POST"])
def message():
    # Rate limit  (fix #26)
    ip = request.headers.get("X-Forwarded-For", request.remote_addr)
    if is_rate_limited(ip):
        return jsonify({"error": "Too many requests. Please slow down."}), 429

    body = request.get_json(silent=True)
    if not body:
        return jsonify({"error": "Invalid JSON"}), 400

    step       = str(body.get("step", "")).strip()
    user_input = sanitize(str(body.get("user_input", "")))  # full sanitization
    session    = body.get("session_data", {})

    if not isinstance(session, dict):
        session = {}

    # Fix #25 — strip injected session keys
    session = validate_session(session)

    return jsonify(build_bot_response(step, session, user_input))


@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "service": "Nexus Concierge API v3"})


if __name__ == "__main__":
    app.run(debug=True, port=5000)
