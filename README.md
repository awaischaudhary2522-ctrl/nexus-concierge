# Nexus Strategy — AI Lead Concierge v2

Premium lead qualification chatbot with smart NLP parsing, real-time scoring, and a luxury dark UI.

## What's new in v2
- Natural language name/company extraction (`"My name is X and my company is Y"`, `"I'm X from Y"`, `"just call me X"`, 7 patterns total)
- Smart budget parsing: `"ten grand"`, `"around 8 thousand"`, `"between 5k and 15k"`, `"roughly $20,000"`
- Expanded timeline detection: Q1–Q4, `"pretty soon"`, `"just browsing"`, `"down the road"`
- Location filler stripping: `"I'm based in Lahore"`, `"our office is in Berlin"`, `"operating out of Dubai"`
- Gibberish/empty input guard with re-ask logic
- Off-topic redirect with soft redirection back to flow
- Budget re-ask (one soft follow-up before accepting no-budget)
- Timeline re-ask (one clarification before defaulting to "later")
- Progress bar showing qualification steps
- SVG score gauge with animated fill
- Score breakdown bars (Budget/Timeline/Location)
- Step-aware input placeholder text
- Error banner for backend connection failures

## Scoring System

| Factor   | Max | Criteria |
|----------|-----|----------|
| Budget   | 4   | ≥$15k=4, ≥$10k=3, ≥$5k=2, <$5k=0, unknown=1 |
| Timeline | 3   | Immediate=3, 30–90 days=2, 6+ months=1 |
| Location | 3   | Covered TZ=3, Partial/Remote=2, Unknown=1 |
| **Total**| **10** | 8–10=High Priority, 5–7=Standard, <5=Not a Fit |

## Quick Start (Fedora)

```bash
# One command
bash start.sh

# Or manually:
# Terminal 1
cd backend && pip install -r requirements.txt --break-system-packages && python app.py

# Terminal 2
cd frontend && npm install && npm start
```

Open: `http://localhost:3000`

## Customization

**Calendly link** → `backend/app.py` line ~180, find `calendly.com/nexus-strategy/discovery-call`

**Brand name** → `frontend/src/App.js`, find `NEXUS` and `STRATEGY` in the logo component

**Scoring thresholds** → `backend/app.py` functions: `score_budget()`, `score_timeline()`, `score_location()`

**Add more cities** → `backend/app.py`, `COVERED_LOCATIONS` list

## API

| Method | Endpoint | Body |
|--------|----------|------|
| POST | /api/start | — |
| POST | /api/message | `{ step, user_input, session_data }` |
| GET | /api/health | — |
