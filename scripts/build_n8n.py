"""Assemble n8n/rumah123_weekly_ig_generator.json from prompts/*.md and n8n/code/*.js.

Why a build step: the prompts live in ONE place (prompts/). Hand-copying them into
n8n Code nodes is how the Python and n8n versions drift apart.

    python scripts/build_n8n.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CODE = ROOT / "n8n" / "code"
MODEL = "gemini-3.5-flash"
GEMINI_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"


def js(name: str) -> str:
    consts = "\n".join(
        f"const {var} = {json.dumps((ROOT / 'prompts' / f).read_text(encoding='utf-8'), ensure_ascii=False)};"
        for var, f in [("SELECT_PROMPT", "select_news.md"), ("WRITE_PROMPT", "write_post.md"), ("FIX_PROMPT", "fix_post.md")]
    )
    return f"{(CODE / 'lib.js').read_text()}\n{consts}\n\n{(CODE / name).read_text()}"


def code(name, title, pos, each=False):
    p = {"jsCode": js(name)}
    if each:
        p["mode"] = "runOnceForEachItem"
    return {"parameters": p, "name": title, "type": "n8n-nodes-base.code", "typeVersion": 2, "position": pos}


def gemini(title, pos):
    return {
        "parameters": {
            "method": "POST", "url": GEMINI_URL,
            "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
            "sendBody": True, "specifyBody": "json", "jsonBody": "={{ JSON.stringify($json.body) }}",
            "options": {"timeout": 90000},
        },
        "name": title, "type": "n8n-nodes-base.httpRequest", "typeVersion": 4.2, "position": pos,
        "retryOnFail": True, "maxTries": 3, "waitBetweenTries": 5000,
        "credentials": {"httpHeaderAuth": {"id": "REPLACE_ME", "name": "Gemini API key (header x-goog-api-key)"}},
    }


def rss(title, url, pos):
    return {"parameters": {"url": url, "options": {}}, "name": title, "type": "n8n-nodes-base.rssFeedRead",
            "typeVersion": 1.1, "position": pos, "onError": "continueRegularOutput"}


FEEDS = [
    ("RSS: Google News (KPR/properti)", "https://news.google.com/rss/search?q=(KPR+OR+properti+OR+%22rumah+subsidi%22+OR+perumahan)+when:7d&hl=id&gl=ID&ceid=ID:id"),
    ("RSS: Google News (harga/pasar)", "https://news.google.com/rss/search?q=(%22harga+rumah%22+OR+apartemen+OR+%22pasar+properti%22+OR+BPHTB)+when:7d&hl=id&gl=ID&ceid=ID:id"),
    ("RSS: ANTARA Ekonomi", "https://www.antaranews.com/rss/ekonomi-bisnis.xml"),
]

nodes = [
    {"parameters": {"rule": {"interval": [{"field": "weeks", "triggerAtDay": [1], "triggerAtHour": 8, "triggerAtMinute": 0}]}},
     "name": "Every Monday 08:00 WIB", "type": "n8n-nodes-base.scheduleTrigger", "typeVersion": 1.2, "position": [0, 300]},
    *[rss(t, u, [240, 140 + i * 160]) for i, (t, u) in enumerate(FEEDS)],
    {"parameters": {"numberInputs": 3}, "name": "Merge feeds", "type": "n8n-nodes-base.merge", "typeVersion": 3, "position": [480, 300]},
    code("filter.js", "Filter, dedupe & build selection prompt", [700, 300]),
    gemini("Gemini: pick 3 stories", [920, 300]),
    code("parse_picks.js", "Parse picks & build write prompts", [1140, 300]),
    gemini("Gemini: write post", [1360, 300]),
    code("validate.js", "Validate post", [1580, 300], each=True),
    {"parameters": {"conditions": {"options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict"},
                                   "conditions": [{"id": "valid-check", "leftValue": "={{ $json.valid }}", "rightValue": True,
                                                   "operator": {"type": "boolean", "operation": "true", "singleValue": True}}],
                                   "combinator": "and"}, "options": {}},
     "name": "Passed checks?", "type": "n8n-nodes-base.if", "typeVersion": 2, "position": [1800, 300]},
    gemini("Gemini: fix post", [2020, 440]),
    code("revalidate.js", "Re-validate", [2240, 440], each=True),
    {"parameters": {}, "name": "Merge results", "type": "n8n-nodes-base.merge", "typeVersion": 3, "position": [2460, 300]},
    code("to_row.js", "Format calendar row", [2680, 300], each=True),
    {"parameters": {"operation": "append",
                    "documentId": {"__rl": True, "mode": "id", "value": "REPLACE_WITH_GOOGLE_SHEET_ID"},
                    "sheetName": {"__rl": True, "mode": "name", "value": "Content Calendar"},
                    "columns": {"mappingMode": "autoMapInputData", "value": {}, "matchingColumns": [], "schema": []},
                    "options": {}},
     "name": "Append to content calendar", "type": "n8n-nodes-base.googleSheets", "typeVersion": 4.5, "position": [2900, 300],
     "credentials": {"googleSheetsOAuth2Api": {"id": "REPLACE_ME", "name": "Google Sheets"}}},
    {"parameters": {"content": (
        "## Rumah123 Weekly IG Post Generator\n"
        "Same logic as the Python version in this repo (src/ig_generator). Prompts are injected from prompts/*.md by scripts/build_n8n.py.\n\n"
        "1. 3 RSS feeds -> filter (keywords, blocklist, 7-day window, dedupe)\n"
        "2. Gemini picks 3 stories + extracts key facts (temp 0.2)\n"
        "3. Gemini writes each post (temp 0.8)\n"
        "4. Code validator: every number must exist in the source, word/hashtag limits, banned phrases, 'not final' labelling\n"
        "5. Failed? one repair round with the exact problems -> re-validate\n"
        "6. Append to Google Sheet as 'Ready for review' / 'Needs human review'. A human approves before posting.\n\n"
        "Setup: create a Header Auth credential (name x-goog-api-key, value = your Gemini key) and a Google Sheets credential, set the Sheet ID."),
        "height": 420, "width": 520},
     "name": "README", "type": "n8n-nodes-base.stickyNote", "typeVersion": 1, "position": [0, -320]},
]

for i, n in enumerate(nodes):
    n["id"] = f"node-{i:02d}"


def link(a, b, out=0, inp=0):
    conns.setdefault(a, {"main": []})
    while len(conns[a]["main"]) <= out:
        conns[a]["main"].append([])
    conns[a]["main"][out].append({"node": b, "type": "main", "index": inp})


conns: dict = {}
for i, (t, _) in enumerate(FEEDS):
    link("Every Monday 08:00 WIB", t)
    link(t, "Merge feeds", inp=i)
link("Merge feeds", "Filter, dedupe & build selection prompt")
link("Filter, dedupe & build selection prompt", "Gemini: pick 3 stories")
link("Gemini: pick 3 stories", "Parse picks & build write prompts")
link("Parse picks & build write prompts", "Gemini: write post")
link("Gemini: write post", "Validate post")
link("Validate post", "Passed checks?")
link("Passed checks?", "Merge results", out=0, inp=0)
link("Passed checks?", "Gemini: fix post", out=1)
link("Gemini: fix post", "Re-validate")
link("Re-validate", "Merge results", inp=1)
link("Merge results", "Format calendar row")
link("Format calendar row", "Append to content calendar")

wf = {"name": "Rumah123 Weekly IG Post Generator", "nodes": nodes, "connections": conns, "active": False,
      "settings": {"executionOrder": "v1", "timezone": "Asia/Jakarta"}, "pinData": {}, "meta": {"templateCredsSetupCompleted": False}}

out = ROOT / "n8n" / "rumah123_weekly_ig_generator.json"
out.write_text(json.dumps(wf, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"wrote {out.relative_to(ROOT)} ({len(nodes)} nodes)")
