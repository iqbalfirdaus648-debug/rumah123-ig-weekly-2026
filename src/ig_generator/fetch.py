"""Fetch property news from RSS feeds, clean, filter and de-duplicate it.

Stdlib only, so the pipeline runs anywhere (GitHub Actions, laptop, n8n Execute Command).
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path

from . import config

UA = "Mozilla/5.0 (compatible; Rumah123-IG-Generator/1.0; +https://github.com/)"


@dataclass
class NewsItem:
    id: str
    title: str
    source: str
    published: str          # ISO date (YYYY-MM-DD)
    link: str
    text: str               # summary, or full article text if we could fetch it

    def to_dict(self) -> dict:
        return asdict(self)


# ---------- helpers ----------

class _TextExtractor(HTMLParser):
    """Collects text from <p> tags only - good enough for most Indonesian news sites."""

    def __init__(self) -> None:
        super().__init__()
        self._in_p = 0
        self._skip = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "figure", "aside"):
            self._skip += 1
        elif tag == "p":
            self._in_p += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "figure", "aside") and self._skip:
            self._skip -= 1
        elif tag == "p" and self._in_p:
            self._in_p -= 1
            self.parts.append("\n")

    def handle_data(self, data):
        if self._in_p and not self._skip:
            self.parts.append(data)


def strip_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def norm_title(title: str) -> str:
    """Normalise for de-duplication: lowercase, drop ' - Source' suffix and punctuation."""
    t = title.lower()
    t = re.sub(r"\s[-|–]\s[^-|–]+$", "", t)      # Google News appends " - detikcom"
    t = re.sub(r"[^a-z0-9 ]", "", t)
    return re.sub(r"\s+", " ", t).strip()


def _http_get(url: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _parse_date(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        d = parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


# ---------- parsing ----------

def parse_feed(xml_bytes: bytes, feed_url: str = "") -> list[NewsItem]:
    """Parse RSS 2.0 (and Google News flavour). Returns unfiltered items."""
    root = ET.fromstring(xml_bytes)
    items: list[NewsItem] = []
    channel_title = (root.findtext("channel/title") or "").strip()
    for it in root.iter("item"):
        title = strip_html(it.findtext("title") or "")
        link = (it.findtext("link") or "").strip()
        src_el = it.find("source")
        source = (src_el.text or "").strip() if src_el is not None else ""
        if not source and " - " in title:                   # Google News: "Judul - detikcom"
            source = title.rsplit(" - ", 1)[1].strip()
        if not source:
            source = channel_title or feed_url
        if " - " in title and title.rsplit(" - ", 1)[1].strip() == source:
            title = title.rsplit(" - ", 1)[0].strip()
        published = _parse_date(it.findtext("pubDate"))
        summary = strip_html(it.findtext("description") or "")
        # Google News descriptions repeat the title + source; drop that noise.
        if summary.startswith(title):
            summary = summary[len(title):].strip(" -–")
        if summary.endswith(source):
            summary = summary[: -len(source)].strip(" -–")
        if not title or not link:
            continue
        items.append(NewsItem(
            id=hashlib.sha1(norm_title(title).encode()).hexdigest()[:10],
            title=title,
            source=source,
            published=(published or datetime.now(timezone.utc)).date().isoformat(),
            link=link,
            text=summary or title,
        ))
    return items


def relevant(item: NewsItem) -> bool:
    blob = f"{item.title} {item.text}".lower()
    if any(b in blob for b in config.BLOCKLIST):
        return False
    return any(k in blob for k in config.KEYWORDS)


def fetch_fulltext(link: str) -> str:
    """Best effort. Google News links are JS redirect wrappers, so skip them."""
    if "news.google.com" in link:
        return ""
    try:
        raw = _http_get(link, timeout=15).decode("utf-8", errors="ignore")
    except Exception:
        return ""
    p = _TextExtractor()
    try:
        p.feed(raw)
    except Exception:
        return ""
    text = re.sub(r"[ \t]+", " ", "".join(p.parts))
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    return text[: config.FULLTEXT_CHARS]


# ---------- seen-story memory (no repeats across weeks) ----------

def load_seen(path: Path = config.SEEN_FILE) -> set[str]:
    try:
        return set(json.loads(path.read_text()))
    except (FileNotFoundError, json.JSONDecodeError):
        return set()


def save_seen(ids: set[str], path: Path = config.SEEN_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(sorted(ids), indent=0))


# ---------- main entry ----------

def collect(
    feeds: list[str] | None = None,
    local_files: list[Path] | None = None,
    days: int = 7,
    now: datetime | None = None,
    seen: set[str] | None = None,
    fulltext: bool = True,
    log=print,
) -> list[NewsItem]:
    """Fetch → parse → filter (keywords, blocklist, date window, already-used) → de-dupe."""
    now = now or datetime.now(timezone.utc)
    seen = seen or set()
    raw: list[NewsItem] = []

    for f in local_files or []:
        raw += parse_feed(Path(f).read_bytes(), str(f))
    for url in ([] if local_files else (feeds or config.FEEDS)):
        try:
            got = parse_feed(_http_get(url), url)
            log(f"  feed ok   {len(got):>3} items  {url[:80]}")
            raw += got
        except Exception as e:                       # one broken feed must not kill the run
            log(f"  feed FAIL {type(e).__name__}: {url[:80]}")

    cutoff = (now - timedelta(days=days)).date().isoformat()
    out, keys = [], set()
    for it in raw:
        k = norm_title(it.title)
        if k in keys or it.id in seen:
            continue
        if it.published < cutoff or not relevant(it):
            continue
        keys.add(k)
        out.append(it)

    out.sort(key=lambda i: i.published, reverse=True)
    out = out[: config.MAX_CANDIDATES]

    if fulltext:
        for it in out:
            body = fetch_fulltext(it.link)
            if len(body) > len(it.text):
                it.text = body
    log(f"  {len(raw)} raw items -> {len(out)} candidates after filter/dedupe")
    return out
