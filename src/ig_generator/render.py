"""Turn generated posts into reviewable files: a Markdown preview, JSON, and 1080x1350 feed cards."""
from __future__ import annotations

import json
from pathlib import Path

FONT_DIRS = ["/usr/share/fonts/truetype/dejavu", "/Library/Fonts", "C:/Windows/Fonts"]

PALETTE = [  # (gradient top, gradient bottom, neon accent) - one per post so a week's grid looks varied
    ("#050B1F", "#0B2A4A", "#22D3EE"),   # navy -> deep blue, cyan neon
    ("#12061F", "#3A0F4F", "#F472B6"),   # dark violet -> purple, magenta neon
    ("#04140F", "#0B3B2E", "#A3E635"),   # near-black -> deep green, lime neon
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


def _rgb(hex_color: str, alpha: int | None = None):
    c = tuple(int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    return c if alpha is None else c + (alpha,)


def render_card(post: dict, story: dict, path: Path, idx: int = 0) -> bool:
    """Poster-style feed card with a drawn house + city skyline background. Returns False if Pillow is missing."""
    try:
        import random
        from PIL import Image, ImageDraw, ImageFilter
    except ImportError:
        return False
    W, H = 1080, 1350
    top, bottom, accent = PALETTE[idx % len(PALETTE)]
    acc = _rgb(accent)
    m = 90
    rnd = random.Random(idx + 7)

    def layer():
        return Image.new("RGBA", (W, H), (0, 0, 0, 0))

    # 1) gradient background + neon glow blobs
    mask = Image.linear_gradient("L").resize((W, H))
    img = Image.composite(Image.new("RGB", (W, H), _rgb(bottom)), Image.new("RGB", (W, H), _rgb(top)), mask).convert("RGBA")
    blobs = layer()
    bd = ImageDraw.Draw(blobs)
    bd.ellipse([W - 560, -300, W + 260, 520], fill=_rgb(accent, 110))
    bd.ellipse([-300, 780, 560, 1500], fill=_rgb(accent, 60))
    img = Image.alpha_composite(img, blobs.filter(ImageFilter.GaussianBlur(150)))

    # 2) city skyline (dim, behind everything)
    ground = 1150
    sky, wins = layer(), layer()
    sd, wd = ImageDraw.Draw(sky), ImageDraw.Draw(wins)
    x = -20
    while x < W:
        bw = rnd.randint(70, 130)
        bh = rnd.randint(170, 430)
        sd.rectangle([x, ground - bh, x + bw, ground], fill=_rgb(top, 150), outline=_rgb(accent, 60), width=2)
        for wy in range(ground - bh + 20, ground - 20, 34):
            for wx in range(x + 14, x + bw - 18, 26):
                if rnd.random() < 0.32:
                    wd.rectangle([wx, wy, wx + 10, wy + 16], fill=_rgb(accent, 170))
        x += bw + rnd.randint(6, 20)
    img = Image.alpha_composite(img, sky)
    img = Image.alpha_composite(img, wins.filter(ImageFilter.GaussianBlur(6)))
    img = Image.alpha_composite(img, wins)

    # 3) main house, bottom right, with neon outline + glow
    cx, bw_, bh_, rh = W - 330, 470, 175, 135
    L, R, T, B = cx - bw_ // 2, cx + bw_ // 2, ground - bh_, ground
    apex = (cx, T - rh)
    roof = [(L - 40, T), apex, (R + 40, T)]
    house, glow = layer(), layer()
    hd, gd = ImageDraw.Draw(house), ImageDraw.Draw(glow)
    hd.rectangle([R - 120, T - rh + 40, R - 80, T - 30], fill=_rgb(top, 255), outline=acc, width=4)   # chimney
    hd.rectangle([L, T, R, B], fill=_rgb(top, 245))
    hd.polygon(roof, fill=_rgb(top, 245))
    for dr in (gd, hd):
        dr.line(roof + [roof[0]], fill=_rgb(accent, 255), width=6, joint="curve")
        dr.rectangle([L, T, R, B], outline=_rgb(accent, 255), width=5)
    warm = (255, 226, 150, 255)
    hd.rectangle([cx - 38, B - 105, cx + 38, B], fill=warm)                      # door
    for wx0 in (L + 40, R - 130):
        hd.rectangle([wx0, T + 35, wx0 + 90, T + 105], fill=warm)                # windows
        hd.line([wx0 + 45, T + 35, wx0 + 45, T + 105], fill=_rgb(top), width=4)
        hd.line([wx0, T + 70, wx0 + 90, T + 70], fill=_rgb(top), width=4)
    hd.ellipse([cx - 10, T - 70, cx + 10, T - 50], fill=warm)                    # attic light
    img = Image.alpha_composite(img, glow.filter(ImageFilter.GaussianBlur(14)))
    img = Image.alpha_composite(img, house)

    # 4) ground line + faint grid
    g = layer()
    gd3 = ImageDraw.Draw(g)
    gd3.rectangle([0, ground, W, H], fill=_rgb(top, 235))
    for gx in range(0, W, 60):
        gd3.line([gx, 0, gx, H], fill=(255, 255, 255, 10), width=1)
    for gy in range(0, H, 60):
        gd3.line([0, gy, W, gy], fill=(255, 255, 255, 10), width=1)
    gd3.line([0, ground, W, ground], fill=_rgb(accent, 230), width=3)
    img = Image.alpha_composite(img, g)
    d = ImageDraw.Draw(img)

    # 5) label pill (top-left) and logo (top-right)
    pf = _font(True, 28)
    bulan = ["JAN", "FEB", "MAR", "APR", "MEI", "JUN", "JUL", "AGU", "SEP", "OKT", "NOV", "DES"]
    y_, mo, dd = story["published"].split("-")
    label = f"INFO PROPERTI  ·  {int(dd)} {bulan[int(mo) - 1]} {y_}"
    pw = d.textlength(label, font=pf)
    d.rounded_rectangle([m, m, m + pw + 56, m + 56], radius=28, outline=acc, width=3, fill=_rgb(top))
    d.text((m + 28, m + 12), label, font=pf, fill=acc)
    lf = _font(True, 36)
    lw = d.textlength("Rumah123", font=lf)
    lx = W - m - lw
    d.text((lx, m + 8), "Rumah123", font=lf, fill="#FFFFFF")
    ix = lx - 52   # tiny house icon
    d.polygon([(ix, m + 26), (ix + 20, m + 8), (ix + 40, m + 26)], outline=acc, width=4)
    d.rectangle([ix + 7, m + 26, ix + 33, m + 48], outline=acc, width=4)

    # 6) headline (glow + sharp), rule, subheadline
    max_w = W - 2 * m
    for size in (100, 92, 84, 76, 68):
        hfont = _font(True, size)
        hl = _wrap(d, post["headline"], hfont, max_w)
        if len(hl) <= 3:
            break
    lh = int(size * 1.16)
    sfont = _font(False, 42)
    sl = _wrap(d, post["subheadline"], sfont, max_w - 40)[:3]
    y0 = 215
    glow2 = layer()
    g2 = ImageDraw.Draw(glow2)
    y = y0
    for line in hl:
        g2.text((m, y), line, font=hfont, fill=_rgb(accent, 140))
        y += lh
    img = Image.alpha_composite(img, glow2.filter(ImageFilter.GaussianBlur(14)))
    d = ImageDraw.Draw(img)
    y = y0
    for line in hl:
        d.text((m, y), line, font=hfont, fill="#FFFFFF")
        y += lh
    y += 14
    d.rectangle([m, y, m + 160, y + 10], fill=acc)
    y += 38
    for line in sl:
        d.text((m, y), line, font=sfont, fill="#E3EEF8")
        y += 56

    # 7) footer
    d.text((m, ground + 48), "Rumah123", font=_font(True, 40), fill="#FFFFFF")
    d.text((m, ground + 100), "Info properti terkini setiap minggu", font=_font(False, 24), fill="#9FB3C8")
    src = f"Sumber: {story['source']}"
    sf = _font(False, 28)
    w = d.textlength(src, font=sf)
    d.text((W - m - w, ground + 56), src, font=sf, fill="#9FB3C8")
    path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(path, optimize=True)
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
