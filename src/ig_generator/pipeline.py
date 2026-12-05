"""fetch -> select (LLM) -> write (LLM) -> validate (code) -> fix (LLM, max 2) -> render."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from . import config, fetch, render
from .llm import LLM
from .validate import validate, numbers_not_in_source

MAX_FIX_ROUNDS = 2


def load_prompt(name: str) -> str:
    return (config.PROMPTS_DIR / name).read_text(encoding="utf-8")


def select_stories(llm: LLM, items: list[fetch.NewsItem], k: int, log=print) -> list[dict]:
    system = load_prompt("select_news.md").replace("{k}", str(k))
    payload = [{**i.to_dict(), "text": i.text[:1200]} for i in items]
    for i in payload:
        i.pop("link")
    res = llm.json(system, "ITEMS:\n" + json.dumps(payload, ensure_ascii=False), temperature=0.2)
    by_id = {i.id: i for i in items}
    picks = []
    for p in res.get("picks", []):
        story = by_id.get(p.get("id"))
        if not story:
            log(f"  ! selector returned unknown id {p.get('id')}, skipped")
            continue
        # Guard: key facts must be grounded too, otherwise the writer inherits a hallucination.
        bad = [f for f in p.get("key_facts", []) if numbers_not_in_source(f, story.title + "\n" + story.text)]
        if bad:
            log(f"  ! dropped {len(bad)} ungrounded key fact(s) for {story.id}")
            p["key_facts"] = [f for f in p["key_facts"] if f not in bad]
        picks.append({"pick": p, "story": story.to_dict()})
    for r in res.get("rejected", [])[:8]:
        log(f"  rejected {r.get('id')}: {r.get('reason')}")
    return picks[:k]


def write_post(llm: LLM, story: dict, pick: dict, log=print) -> dict:
    system = load_prompt("write_post.md")
    brief = {k: pick.get(k) for k in ("audience", "angle", "status", "key_facts")}
    story_in = {k: story[k] for k in ("title", "source", "published", "text")}
    user = "STORY:\n" + json.dumps(story_in, ensure_ascii=False) + "\n\nBRIEF:\n" + json.dumps(brief, ensure_ascii=False)
    post = llm.json(system, user)
    status = pick.get("status", "final")
    problems = validate(post, story, status)
    history = [{"attempt": 1, "problems": problems}]
    attempt = 1
    while problems and attempt <= MAX_FIX_ROUNDS:
        attempt += 1
        log(f"    attempt {attempt - 1} failed {len(problems)} check(s): {problems[0][:90]}...")
        fix_user = (load_prompt("fix_post.md")
                    .replace("{problems}", "\n".join(f"- {p}" for p in problems))
                    .replace("{story}", json.dumps(story_in, ensure_ascii=False))
                    .replace("{previous}", json.dumps(post, ensure_ascii=False)))
        post = llm.json(system, fix_user, temperature=0.3)
        problems = validate(post, story, status)
        history.append({"attempt": attempt, "problems": problems})
    return {"post": post, "story": story, "pick": pick, "valid": not problems,
            "problems": problems, "attempts": attempt, "history": history}


def run(provider: str = "gemini", k: int = 3, days: int = 7, local_feeds: list[Path] | None = None,
        out_root: Path = config.OUTPUTS_DIR, remember: bool = True, fulltext: bool = True,
        now: datetime | None = None, log=print) -> Path:
    now = now or datetime.now(timezone.utc)
    iso = now.isocalendar()
    week = f"{iso.year}-W{iso.week:02d}"
    llm = LLM(provider)
    log(f"[1/4] Fetching news (last {days} days)")
    seen = fetch.load_seen() if remember else set()
    items = fetch.collect(local_files=local_feeds, days=days, now=now, seen=seen, fulltext=fulltext, log=log)
    if not items:
        raise SystemExit("No relevant news found. Check feeds / network.")

    log(f"[2/4] Selecting {k} stories with {provider}:{llm.model}")
    picks = select_stories(llm, items, k, log)

    log("[3/4] Writing + validating posts")
    results = []
    for n, p in enumerate(picks, 1):
        log(f"  post {n}: {p['story']['title'][:70]}")
        r = write_post(llm, p["story"], p["pick"], log)
        log(f"    -> {'OK' if r['valid'] else 'NEEDS REVIEW'} after {r['attempts']} attempt(s)")
        results.append(r)

    log("[4/4] Rendering outputs")
    meta = {"week": week, "generated_at": now.strftime("%Y-%m-%d %H:%M UTC"), "provider": provider,
            "model": llm.model, "note": llm.note, "candidates": len(items), "llm_calls": llm.calls}
    out_dir = out_root / (week if provider not in ("mock", "replay") else f"{week}-{provider}")
    path = render.write_outputs(out_dir, results, meta)
    if remember and provider not in ("mock", "replay"):
        fetch.save_seen(seen | {r["story"]["id"] for r in results})
    log(f"Done -> {path}")
    return path
