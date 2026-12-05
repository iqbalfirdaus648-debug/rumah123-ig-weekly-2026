"""Offline stand-in for an LLM so the whole pipeline (and the tests) run with no API key.

It is deliberately dumb and template-based: its job is to exercise the plumbing
(selection JSON, write JSON, validator, retry loop, rendering), not to write good copy.
"""
from __future__ import annotations

import json
import re
from datetime import date


def _between(text: str, start: str, end: str | None = None) -> str:
    i = text.find(start)
    if i == -1:
        return ""
    i += len(start)
    j = text.find(end, i) if end else -1
    return text[i:j] if j != -1 else text[i:]


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if len(s.strip()) > 20]


def respond(system: str, user: str) -> str:
    if "content editor for Rumah123" in system:
        return _select(system, user)
    if "automatic checker rejected it" in user or "automatic checker rejected it" in system:
        return _between(user, "YOUR PREVIOUS POST (JSON)\n", "\n\nReturn the corrected").strip()
    return _write(user)


def _select(system: str, user: str) -> str:
    k = int(re.search(r"Pick exactly (\d+)", system).group(1))
    items = json.loads(_between(user, "ITEMS:\n"))
    scored = sorted(items, key=lambda i: (len(re.findall(r"\d", i["text"])), len(i["text"])), reverse=True)
    picks = []
    for it in scored[:k]:
        low = it["text"].lower()
        status = "proposal" if any(w in low for w in ("digodok", "rencana", "usulan", "wacana")) else "final"
        facts = _sentences(it["text"])[:3] or [it["title"]]
        picks.append({
            "id": it["id"],
            "audience": "Pembeli rumah pertama usia 25-35",
            "angle": "Apa arti berita ini untuk rencana beli rumah kamu",
            "status": status,
            "key_facts": facts,
            "scores": {"impact": 3, "freshness": 4, "fact_richness": 3, "brand_safety": 5},
            "why": "Mock selection: most numeric detail.",
        })
    rejected = [{"id": i["id"], "reason": "mock: lower fact density"} for i in scored[k:]]
    return json.dumps({"picks": picks, "rejected": rejected})


def _write(user: str) -> str:
    story = json.loads(_between(user, "STORY:\n", "\n\nBRIEF:"))
    brief = json.loads(_between(user, "BRIEF:\n"))
    fact = brief["key_facts"][0] if brief["key_facts"] else story["title"]
    fact = fact if len(fact) < 220 else fact[:217].rsplit(" ", 1)[0] + "..."
    not_final = "Rencananya masih digodok, jadi belum final." if brief["status"] in ("planned", "proposal") else ""
    d = date.fromisoformat(story["published"]).strftime("%d/%m/%Y")
    caption = "\n\n".join(filter(None, [
        "Lagi nabung buat rumah, terus muncul berita ini 👀",
        f"Singkatnya: {fact} {not_final}".strip(),
        "✅ Cek apakah aturan ini berlaku buat kamu\n✅ Hitung ulang rencana anggaran\n✅ Tanya langsung ke bank atau pengembang",
        "Catatan: info bisa berubah, cek detail resminya sebelum mengambil keputusan.",
        "Kamu tim yang mana soal berita ini?\nA. Tim Gerak Cepat: langsung cari info, biar nggak ketinggalan momen.\n"
        "B. Tim Tunggu Jelas: pantau dulu, biar keputusannya lebih mantap.\n"
        "Jawab A atau B, ceritakan alasanmu di komentar 💬",
        "Kalau berguna, simpan buat pengingat, kirim ke teman yang lagi cari rumah, dan cek simulasi KPR di Rumah123 ✨",
        f"Sumber: {story['source']}, {d}",
    ]))
    return json.dumps({
        "hook": caption.splitlines()[0],
        "caption": caption,
        "hashtags": ["#Rumah123", "#KPR", "#BeliRumahPertama", "#BeritaProperti", "#TipsProperti"],
        "headline": "Berita properti minggu ini",
        "subheadline": "Apa artinya buat rencana beli rumah kamu?",
        "image_brief": "Warm flat illustration of a young couple reviewing house plans at a kitchen table, no text.",
        "alt_text": "Ilustrasi pasangan muda sedang melihat rencana rumah di meja dapur.",
        "facts_used": [fact],
    })
