"""Turn generated posts into reviewable files: a Markdown preview, JSON, and 1080x1350 feed cards."""
from __future__ import annotations

import json
from pathlib import Path

FONT_DIRS = ["/usr/share/fonts/truetype/dejavu", "/Library/Fonts", "C:/Windows/Fonts"]

PALETTE = [  # (background, accent) - one per post so a week's grid looks varied
    ("#12263A", "#F26B5B"),
    ("#F6EFE6", "#D9483B"),
    ("#0F5257", "#F4B942"),
]


def _font(bold: bool, size: int):
    from PIL import ImageFont
    names = ["DejaVuSans-Bold.ttf", "Arial Bold.ttf", "arialbd.ttf"] if bold else ["DejaVuSans.ttf", "Arial.ttf", "arial.ttf"]
    for d in FONT_DIRS:
        for n in names:
            p = Path(d) / n
            if p.exists():
                return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()


def _wrap(d, text: str, font, max_w: int) -> list[str]:
    """Greedy wrap by rendered pixel width; keeps "Rp 20" together."""
    lines, cur = [], ""
    for w in text.replace("Rp ", "Rp\u00a0").split(" "):
        trial = f"{cur} {w}".strip()
        if cur and d.textlength(trial, font=font) > max_w:
            lines.append(cur)
            cur = w
        else:
            cur = trial
    return lines + ([cur] if cur else [])


def _is_dark(hex_color: str) -> bool:
    r, g, b = (int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    return (0.299 * r + 0.587 * g + 0.114 * b) < 140


def render_card(post: dict, story: dict, path: Path, idx: int = 0) -> bool:
    """Text-first feed card. Returns False if Pillow isn't installed (cards are optional)."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return False
    W, H = 1080, 1350
    bg, accent = PALETTE[idx % len(PALETTE)]
    fg = "#FFFFFF" if _is_dark(bg) else "#1B1B1B"
    muted = "#C9D3DD" if _is_dark(bg) else "#5A5A5A"
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    m = 90

    pf = _font(True, 28)
    bulan = ["JAN", "FEB", "MAR", "APR", "MEI", "JUN", "JUL", "AGU", "SEP", "OKT", "NOV", "DES"]
    y_, mo, dd = story["published"].split("-")
    label = f"INFO PROPERTI  ·  {int(dd)} {bulan[int(mo) - 1]} {y_}"
    pw = d.textlength(label, font=pf)
    d.rounded_rectangle([m, m, m + pw + 56, m + 56], radius=28, fill=accent)
    d.text((m + 28, m + 12), label, font=pf, fill="#FFFFFF" if _is_dark(accent) else "#1B1B1B")

    # lay out headline + rule + subheadline, then centre that block vertically
    max_w = W - 2 * m
    for size in (104, 96, 88, 80, 72):          # shrink the headline until it fits in 3 lines
        hfont = _font(True, size)
        hl = _wrap(d, post["headline"], hfont, max_w)
        if len(hl) <= 3:
            break
    lh = int(size * 1.18)
    sfont = _font(False, 46)
    sl = _wrap(d, post["subheadline"], sfont, max_w)
    block_h = len(hl) * lh + 20 + 12 + 50 + len(sl) * 62
    y = max(220, (H - block_h) // 2 - 40)
    for line in hl:
        d.text((m, y), line, font=hfont, fill=fg)
        y += lh
    y += 20
    d.rectangle([m, y, m + 140, y + 12], fill=accent)
    y += 62
    for line in sl:
        d.text((m, y), line, font=sfont, fill=fg)
        y += 62

    d.line([m, H - 200, W - m, H - 200], fill=muted, width=2)
    d.text((m, H - 165), "Rumah123", font=_font(True, 44), fill=fg)
    src = f"Sumber: {story['source']}"
    sf = _font(False, 28)
    w = d.textlength(src, font=sf)
    d.text((W - m - w, H - 152), src, font=sf, fill=muted)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, optimize=True)
    return True


def write_outputs(out_dir: Path, results: list[dict], meta: dict) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    md = [f"# Rumah123 weekly IG posts — {meta['week']}", ""]
    md.append(f"Generated {meta['generated_at']} · provider `{meta['provider']}` · model `{meta['model']}` · "
              f"{meta['candidates']} candidate stories → {len(results)} posts · {meta['llm_calls']} LLM calls")
    md.append("")
    if meta.get("note"):
        md += [f"> **Note:** {meta['note']}", ""]
    for i, r in enumerate(results, 1):
        post, story, pick = r["post"], r["story"], r["pick"]
        card = out_dir / f"post-{i}.png"
        has_card = render_card(post, story, card, i - 1)
        md += [f"## Post {i}: {post['headline']}", ""]
        if has_card:
            md += [f"![post {i} card](post-{i}.png)", ""]
        status = "✅ passed validator" if r["valid"] else "⚠️ NEEDS HUMAN REVIEW: " + "; ".join(r["problems"])
        md += [
            f"**Audience:** {pick['audience']}  ",
            f"**Angle:** {pick['angle']}  ",
            f"**Story:** [{story['title']}]({story['link']}) ({story['source']}, {story['published']})  ",
            f"**Checks:** {status} after {r['attempts']} attempt(s)",
            "",
            "**Caption**",
            "",
            "```text",
            post["caption"],
            "",
            " ".join(post["hashtags"]),
            "```",
            "",
            f"**Image brief:** {post['image_brief']}  ",
            f"**Alt text:** {post['alt_text']}",
            "",
        ]
    (out_dir / "README.md").write_text("\n".join(md), encoding="utf-8")
    (out_dir / "posts.json").write_text(json.dumps({"meta": meta, "posts": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_dir / "README.md"
