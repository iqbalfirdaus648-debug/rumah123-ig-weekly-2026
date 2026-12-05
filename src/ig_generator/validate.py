"""Deterministic checks on a generated post.

The LLM is told the rules in the prompt; this module *enforces* them, because a
model that says it checked its numbers has not necessarily checked its numbers.
Each problem string is written so it can be pasted straight back into the fix prompt.
"""
from __future__ import annotations

import re
from datetime import date

from . import config

# Digits glued to letters are names, not figures ("Rumah123", "BBTN2026"), so skip them.
NUM_RE = re.compile(r"(?<![A-Za-z0-9])\d+(?:[.,]\d+)*(?![A-Za-z0-9])")
RP_RE = re.compile(r"\bRp\.?(?=\d)", re.I)  # "Rp30,02" -> "Rp 30,02" so the figure is still checked
EMOJI_RE = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF\U00002B00-\U00002BFF]"
)
# Whole-word match: a plain substring test let "akan" hide inside words like "dekat kantor"/"makan".
NOT_FINAL_RE = re.compile(
    r"\b(rencana\w*|digodok|menggodok|belum final|usulan|wacana|dibahas|pembahasan|akan|masih disusun|belum berlaku)\b",
    re.I,
)


def words(text: str) -> int:
    return len(re.findall(r"[\w#@%/.,'-]+", text))


def _num_variants(n: str) -> set[str]:
    """'1,31' == '1.31'; '217.291' == '217,291' == '217291'."""
    bare = n.replace(".", "").replace(",", "")
    return {n, n.replace(",", "."), n.replace(".", ","), bare}


def numbers_not_in_source(text: str, source: str) -> list[str]:
    text, source = RP_RE.sub("Rp ", text), RP_RE.sub("Rp ", source)
    src_nums: set[str] = set()
    for n in NUM_RE.findall(source):
        src_nums |= _num_variants(n)
    missing = []
    for n in NUM_RE.findall(text):
        if not (_num_variants(n) & src_nums):
            missing.append(n)
    return sorted(set(missing))


def split_caption(caption: str) -> tuple[str, str]:
    """Return (body_without_source_line, source_line)."""
    lines = caption.strip().splitlines()
    src = [l for l in lines if l.strip().startswith("Sumber:")]
    body = "\n".join(l for l in lines if not l.strip().startswith("Sumber:"))
    return body, (src[-1].strip() if src else "")


def validate(post: dict, story: dict, status: str = "final") -> list[str]:
    problems: list[str] = []
    caption = post.get("caption", "") or ""
    hashtags = post.get("hashtags", []) or []
    hook = (post.get("hook") or caption.strip().splitlines()[0] if caption.strip() else "").strip()
    body, source_line = split_caption(caption)
    low = caption.lower()

    # --- structure ---
    if not caption.strip():
        return ["Caption is empty."]
    if caption.strip().splitlines()[0].strip() != hook:
        problems.append("The `hook` field must be exactly the first line of the caption.")
    if words(hook) > config.HOOK_MAX_WORDS:
        problems.append(f"Hook has {words(hook)} words; max is {config.HOOK_MAX_WORDS}.")
    n_words = words(body)
    if n_words > config.MAX_WORDS:
        problems.append(f"Caption has {n_words} words (excluding hashtags and source line); max is {config.MAX_WORDS}. Shorten it.")
    for m in config.REQUIRED_MARKERS:
        if m.lower() not in low:
            problems.append(f'Missing required element "{m}".')
    if not re.search(r"^\s*A\.", caption, re.M) or not re.search(r"^\s*B\.", caption, re.M):
        problems.append('Comment trigger must have one line starting "A." and one starting "B.".')
    if "\n\n" not in caption:
        problems.append("Sections must be separated by blank lines.")
    if "#" in caption:
        problems.append("Hashtags must be in the `hashtags` list, not inside the caption.")

    # --- CTA length ---
    cta = next((l for l in caption.splitlines() if l.strip().lower().startswith("kalau berguna")), "")
    if cta and words(cta) > 25:
        problems.append(f"CTA has {words(cta)} words; max is 25.")

    # --- banned language ---
    for b in config.BANNED_PHRASES:
        if b in low:
            problems.append(f'Banned phrase used: "{b}".')

    # --- emoji discipline ---
    if len(EMOJI_RE.findall(hook)) > 2:
        problems.append("Hook has more than 2 emoji.")
    if len(EMOJI_RE.findall(caption)) > 12:
        problems.append("Too many emoji overall (max 12).")

    # --- hashtags ---
    if not (config.HASHTAG_MIN <= len(hashtags) <= config.HASHTAG_MAX):
        problems.append(f"Use {config.HASHTAG_MIN}-{config.HASHTAG_MAX} hashtags (got {len(hashtags)}).")
    if config.REQUIRED_HASHTAG not in hashtags:
        problems.append(f"Hashtags must include {config.REQUIRED_HASHTAG}.")
    bad = [h for h in hashtags if not re.fullmatch(r"#[A-Za-z0-9_]+", h)]
    if bad:
        problems.append(f"Invalid hashtags (no spaces/punctuation): {bad}.")
    if len({h.lower() for h in hashtags}) != len(hashtags):
        problems.append("Duplicate hashtags.")

    # --- facts: every number must come from the story ---
    source_text = f"{story.get('title', '')}\n{story.get('text', '')}"
    for field in ("caption", "headline", "subheadline"):
        txt = post.get(field, "") or ""
        if field == "caption":
            txt = body
        missing = numbers_not_in_source(txt, source_text)
        if missing:
            problems.append(
                f"{field}: these numbers do not appear in the story text: {missing}. "
                "Remove them or use the exact figure from the story."
            )

    # --- source line ---
    if source_line:
        try:
            d = date.fromisoformat(story["published"])
            expected = d.strftime("%d/%m/%Y")
            if expected not in source_line:
                problems.append(f'Source line must contain the published date "{expected}".')
        except (KeyError, ValueError):
            pass
        if story.get("source") and story["source"].lower().split()[0] not in source_line.lower():
            problems.append(f'Source line must name the outlet "{story["source"]}".')

    # --- not-final news must be labelled as such ---
    if status in ("planned", "proposal") and not NOT_FINAL_RE.search(caption):
        problems.append(
            "This story is not final yet (planned/proposal). Say so clearly, e.g. "
            '"masih digodok" or "rencananya".'
        )

    # --- image fields ---
    if words(post.get("headline", "")) > 7:
        problems.append("headline must be max 7 words.")
    if words(post.get("subheadline", "")) > 12:
        problems.append("subheadline must be max 12 words.")
    for f in ("headline", "subheadline", "image_brief", "alt_text"):
        if not post.get(f):
            problems.append(f"Missing field `{f}`.")

    return problems
