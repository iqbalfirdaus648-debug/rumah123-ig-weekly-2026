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

    # 2) realistic-ish scene: layered skyline (depth + haze), shaded faces, lit windows
    ground = 1150
    base = _rgb(bottom)

    def mix(a, b, t):
        return tuple(int(a[i] * (1 - t) + b[i] * t) for i in range(3))

    def nt(c):                      # night tint: pull every colour toward the scene's dark base
        return mix(c, base, 0.28)

    def grad(w, h, c1, c2):
        w, h = max(w, 1), max(h, 1)
        m = Image.linear_gradient("L").resize((w, h))
        return Image.composite(Image.new("RGB", (w, h), c2), Image.new("RGB", (w, h), c1), m)

    def pgrad(target, box, c1, c2, poly=None):
        x0, y0, x1, y1 = [int(v) for v in box]
        w, h = x1 - x0, y1 - y0
        if w <= 0 or h <= 0:
            return
        mask = Image.new("L", (w, h), 0)
        md = ImageDraw.Draw(mask)
        if poly:
            md.polygon([(int(px - x0), int(py - y0)) for px, py in poly], fill=255)
        else:
            md.rectangle([0, 0, w, h], fill=255)
        target.paste(grad(w, h, c1, c2), (x0, y0), mask)

    haze = tuple(min(255, int(base[i] * 1.5 + acc[i] * 0.12)) for i in range(3))
    ft0 = tuple(min(255, int(base[i] * 1.05 + acc[i] * 0.06)) for i in range(3))
    fb0 = tuple(int(base[i] * 0.6) for i in range(3))
    sky = layer()
    for depth, (hmin, hmax, hz, wmin, wmax) in enumerate([(200, 370, 0.55, 90, 150), (170, 330, 0.25, 80, 140), (150, 300, 0.0, 70, 130)]):
        tl, wl = layer(), layer()
        td, wdw = ImageDraw.Draw(tl), ImageDraw.Draw(wl)
        x = -rnd.randint(0, 60)
        while x < W:
            bw = rnd.randint(wmin, wmax)
            bh = rnd.randint(hmin, hmax)
            ft, fb = mix(ft0, haze, hz), mix(fb0, haze, hz)
            ty = ground - bh
            pgrad(tl, [x, ty, x + bw, ground], ft, fb)
            pgrad(tl, [x + int(bw * 0.8), ty, x + bw, ground], mix(ft, (0, 0, 0), 0.35), mix(fb, (0, 0, 0), 0.35))
            td.rectangle([x, ty, x + 2, ground], fill=mix(ft, acc, 0.45))
            td.rectangle([x, ty, x + bw, ty + 2], fill=mix(ft, acc, 0.35))
            for wy in range(ty + 22, ground - 26, 32):
                for wx in range(x + 12, x + int(bw * 0.78) - 14, 24):
                    r = rnd.random()
                    if r < 0.30:
                        col = (255, 214, 140) if r < 0.22 else ((205, 232, 255) if r < 0.31 else acc)
                        wdw.rectangle([wx, wy, wx + 11, wy + 17], fill=col + (int(235 - 90 * hz),))
                    else:
                        td.rectangle([wx, wy, wx + 11, wy + 17], fill=mix(ft, (0, 0, 0), 0.28))
            q = rnd.random()
            if q < 0.3:
                td.rectangle([x + bw // 4, ty - 16, x + bw // 4 + 32, ty], fill=mix(ft, (0, 0, 0), 0.3))
            elif q < 0.42:
                td.line([x + bw // 2, ty - 46, x + bw // 2, ty], fill=mix(ft, (0, 0, 0), 0.3), width=3)
                wdw.ellipse([x + bw // 2 - 4, ty - 52, x + bw // 2 + 4, ty - 44], fill=(255, 90, 90, 255))
            x += bw + rnd.randint(4, 16)
        if depth == 0:
            tl = tl.filter(ImageFilter.GaussianBlur(1.6))
        sky = Image.alpha_composite(sky, tl)
        sky = Image.alpha_composite(sky, wl.filter(ImageFilter.GaussianBlur(5)))
        sky = Image.alpha_composite(sky, wl)
    img = Image.alpha_composite(img, sky)

    # 3) house: shaded walls, tiled roof, glowing windows, wooden door, garden
    hs, fx, gl = layer(), layer(), layer()
    hd, gld, fxd = ImageDraw.Draw(hs), ImageDraw.Draw(gl), ImageDraw.Draw(fx)
    WARM1, WARM2 = (255, 238, 178), (222, 150, 84)
    TRIM = nt((236, 232, 222))

    def flush():
        hs.alpha_composite(fx)
        fx.paste((0, 0, 0, 0), (0, 0, W, H))

    def wall(L, T, R, B, c1, c2, siding=True):
        pgrad(hs, [L, T, R, B], nt(c1), nt(c2))
        if siding:
            for yy in range(T + 14, B, 16):
                fxd.line([L, yy, R, yy], fill=(0, 0, 0, 28), width=1)
                fxd.line([L, yy + 1, R, yy + 1], fill=(255, 255, 255, 14), width=1)
        for i in range(34):
            fxd.line([R - i, T, R - i, B], fill=(0, 0, 0, int(80 * (1 - i / 34))))
        flush()
        pgrad(hs, [L - 4, B - 30, R + 4, B], (112, 110, 114), (60, 58, 64))

    def eave(L, R, T):
        for i in range(5):
            fxd.rectangle([L, T + i * 4, R, T + i * 4 + 4], fill=(0, 0, 0, 125 - i * 24))
        flush()

    def roof(pts, left, right, ay, T, c1, c2):
        pgrad(hs, [min(p[0] for p in pts), ay, max(p[0] for p in pts), T], nt(c1), nt(c2), pts)
        y = ay + 14
        while y < T:
            f = (T - y) / (T - ay)
            xl = left[0] + (left[1] - left[0]) * f
            xr = right[0] + (right[1] - right[0]) * f
            fxd.line([xl, y, xr, y], fill=(0, 0, 0, 80), width=2)
            fxd.line([xl, y + 2, xr, y + 2], fill=(255, 255, 255, 24), width=1)
            y += 15
        flush()
        for dr in (gld,):
            dr.line(pts, fill=_rgb(accent, 230), width=4, joint="curve")
        hd.line(pts, fill=_rgb(accent, 255), width=2, joint="curve")

    def window(x0, y0, w, h, rows=2, cols=2):
        hd.rectangle([x0 - 6, y0 - 6, x0 + w + 6, y0 + h + 6], fill=TRIM)
        pgrad(hs, [x0, y0, x0 + w, y0 + h], WARM1, WARM2)
        pgrad(hs, [x0, y0, x0 + w // 4, y0 + h], (205, 134, 82), (150, 86, 56))
        pgrad(hs, [x0 + w - w // 4, y0, x0 + w, y0 + h], (205, 134, 82), (150, 86, 56))
        for i in range(1, cols):
            xx = x0 + w * i // cols
            hd.line([xx, y0, xx, y0 + h], fill=TRIM, width=4)
        for j in range(1, rows):
            yy = y0 + h * j // rows
            hd.line([x0, yy, x0 + w, yy], fill=TRIM, width=4)
        fxd.polygon([(x0 + w * 0.55, y0), (x0 + w * 0.8, y0), (x0 + w * 0.45, y0 + h), (x0 + w * 0.2, y0 + h)], fill=(255, 255, 255, 38))
        flush()
        hd.rectangle([x0 - 11, y0 + h + 6, x0 + w + 11, y0 + h + 14], fill=nt((215, 210, 200)))
        gld.rectangle([x0 - 16, y0 - 16, x0 + w + 16, y0 + h + 16], fill=(255, 200, 120, 190))

    def door(x0, y0, w, h):
        hd.rectangle([x0 - 8, y0 - 8, x0 + w + 8, y0 + h], fill=TRIM)
        pgrad(hs, [x0, y0, x0 + w, y0 + h], (134, 86, 54), (80, 48, 32))
        for a, b in ((0.08, 0.42), (0.52, 0.92)):
            hd.rectangle([x0 + w * 0.16, y0 + h * a, x0 + w * 0.84, y0 + h * b], outline=(58, 34, 22), width=3)
        hd.ellipse([x0 + w - 15, y0 + h // 2, x0 + w - 7, y0 + h // 2 + 8], fill=(235, 200, 110))
        lx = x0 + w + 30
        hd.rectangle([lx - 5, y0 + 6, lx + 5, y0 + 28], fill=(40, 36, 40))
        hd.ellipse([lx - 7, y0 + 22, lx + 7, y0 + 38], fill=(255, 236, 170))
        gld.ellipse([lx - 46, y0 - 14, lx + 46, y0 + 74], fill=(255, 210, 130, 190))
        for i in range(3):          # steps down to the ground
            hd.rectangle([x0 - 14 - 14 * i, y0 + h + 10 * i, x0 + w + 14 + 14 * i, y0 + h + 10 * (i + 1)],
                         fill=(150 - 14 * i, 148 - 14 * i, 152 - 14 * i))

    def bush(cx, by, r):
        for dx, dy, rr, c in ((-0.6, 0, 0.7, (24, 64, 46)), (0.6, 0, 0.7, (26, 70, 50)), (0, -0.35, 0.8, (34, 84, 58))):
            hd.ellipse([cx + dx * r - rr * r, by + dy * r - rr * r * 0.9, cx + dx * r + rr * r, by + dy * r + rr * r * 0.6], fill=nt(c))
        fxd.ellipse([cx - r * 0.5, by - r * 1.0, cx + r * 0.3, by - r * 0.55], fill=_rgb(accent, 70))
        flush()

    def tree(cx, by, th, cr):
        pgrad(hs, [cx - 9, by - th, cx + 9, by], (96, 66, 44), (54, 36, 26))
        for dx, dy, rr, c in ((0, -th - cr * 0.2, cr, (28, 76, 52)), (-cr * 0.6, -th + cr * 0.1, cr * 0.75, (24, 66, 46)),
                              (cr * 0.6, -th + cr * 0.1, cr * 0.75, (30, 82, 56)), (0, -th - cr * 0.7, cr * 0.7, (40, 96, 64))):
            hd.ellipse([cx + dx - rr, by + dy - rr, cx + dx + rr, by + dy + rr], fill=nt(c))
        fxd.ellipse([cx - cr * 0.9, by - th - cr * 1.6, cx + cr * 0.2, by - th - cr * 0.6], fill=_rgb(accent, 45))
        flush()

    variant = idx % 3
    if variant == 0:      # classic gable house, brick chimney
        cx, bw_, bh_, rh = W - 330, 470, 175, 135
        L, R, T, B = cx - bw_ // 2, cx + bw_ // 2, ground - bh_, ground
        ax, ay, ov = cx, T - rh, 40
        kx = cx + 120
        ys = ay + (kx - cx) / (R + ov - cx) * rh
        pgrad(hs, [kx - 24, ys - 80, kx + 24, ys + 30], nt((150, 70, 56)), nt((100, 46, 40)))
        for yy in range(int(ys) - 74, int(ys) + 26, 10):
            fxd.line([kx - 24, yy, kx + 24, yy], fill=(0, 0, 0, 70), width=1)
        flush()
        hd.rectangle([kx - 30, ys - 90, kx + 30, ys - 78], fill=nt((190, 186, 180)))
        wall(L, T, R, B, (232, 220, 196), (150, 138, 126))
        pts = [(L - ov, T), (ax, ay), (R + ov, T)]
        roof(pts + [pts[0]][:0], (L - ov, ax), (R + ov, ax), ay, T, (158, 80, 60), (98, 46, 42))
        eave(L, R, T)
        window(L + 42, T + 34, 90, 70)
        window(R - 132, T + 34, 90, 70)
        door(cx - 36, T + 70, 72, 75)
        bush(L - 10, ground - 6, 44)
        bush(R + 10, ground - 6, 44)
        tree(L - 120, ground - 4, 150, 62)
    elif variant == 1:    # two-storey house with hip roof, street lamp
        cx, bw_, bh_, rh = 350, 400, 240, 100
        L, R, T, B = cx - bw_ // 2, cx + bw_ // 2, ground - bh_, ground
        wall(L, T, R, B, (206, 214, 222), (126, 134, 146))
        pts = [(L - 30, T), (L + 70, T - rh), (R - 70, T - rh), (R + 30, T)]
        roof(pts, (L - 30, L + 70), (R + 30, R - 70), T - rh, T, (96, 108, 126), (56, 64, 80))
        eave(L, R, T)
        for dr in (fxd,):
            dr.line([L, T + 112, R, T + 112], fill=(0, 0, 0, 90), width=4)
        flush()
        window(L + 48, T + 26, 84, 62)
        window(R - 132, T + 26, 84, 62)
        window(L + 36, T + 136, 84, 62)
        window(R - 120, T + 136, 84, 62)
        door(cx - 30, T + 146, 60, 64)
        bush(L - 8, ground - 6, 40)
        bush(R + 8, ground - 6, 40)
        px = R + 95
        hd.rectangle([px - 4, ground - 210, px + 4, ground], fill=(44, 44, 52))
        hd.ellipse([px - 11, ground - 224, px + 11, ground - 202], fill=(255, 236, 170))
        gld.ellipse([px - 80, ground - 290, px + 80, ground - 140], fill=(255, 214, 140, 150))
    else:                 # modern flat-roof house: concrete, glass wall, timber cladding
        cx = W - 360
        L, R, T, B = cx - 230, cx + 230, ground - 200, ground
        wall(L, T, R, B, (240, 240, 236), (150, 152, 158), siding=False)
        ux0, ux1, uy = cx - 230, cx - 40, T - 95
        pgrad(hs, [ux0, uy, ux1, T], nt((70, 74, 82)), nt((40, 42, 50)))
        for yy in range(uy + 10, T, 12):
            fxd.line([ux0, yy, ux1, yy], fill=(150, 104, 66, 170), width=3)
        flush()
        pgrad(hs, [ux0 + 40, uy + 24, ux1 - 40, uy + 72], WARM1, WARM2)
        gld.rectangle([ux0 + 24, uy + 8, ux1 - 24, uy + 88], fill=(255, 200, 120, 190))
        pgrad(hs, [L - 28, T - 12, R + 28, T], (58, 60, 68), (30, 32, 38))
        hd.line([L - 28, T - 12, R + 28, T - 12], fill=_rgb(accent, 255), width=2)
        gld.line([L - 28, T - 12, R + 28, T - 12], fill=_rgb(accent, 230), width=4)
        gx0, gx1, gy0, gy1 = cx - 205, cx + 30, T + 36, B - 36
        hd.rectangle([gx0 - 6, gy0 - 6, gx1 + 6, gy1 + 6], fill=nt((52, 54, 60)))
        pgrad(hs, [gx0, gy0, gx1, gy1], WARM1, WARM2)
        for lx in (gx0 + 55, gx0 + 117, gx0 + 180):
            hd.ellipse([lx - 7, gy0 + 6, lx + 7, gy0 + 16], fill=(255, 252, 230))
        for mx in (gx0 + (gx1 - gx0) // 3, gx0 + 2 * (gx1 - gx0) // 3):
            hd.line([mx, gy0, mx, gy1], fill=nt((52, 54, 60)), width=5)
        fxd.polygon([(gx0 + 120, gy0), (gx0 + 170, gy0), (gx0 + 90, gy1), (gx0 + 40, gy1)], fill=(255, 255, 255, 34))
        flush()
        gld.rectangle([gx0 - 20, gy0 - 20, gx1 + 20, gy1 + 20], fill=(255, 200, 120, 190))
        pgrad(hs, [cx + 70, B - 150, cx + 140, B - 30], (134, 86, 54), (80, 48, 32))
        hd.rectangle([cx + 126, B - 96, cx + 132, B - 70], fill=(235, 200, 110))
        for i in range(3):
            hd.rectangle([cx + 60 - 10 * i, B - 30 + 10 * i, cx + 150 + 10 * i, B - 20 + 10 * i], fill=(150 - 14 * i, 148 - 14 * i, 152 - 14 * i))
        tree(R + 70, ground - 4, 130, 54)
        bush(L - 6, ground - 6, 38)
        for fxp in range(L - 120, L - 20, 22):
            pgrad(hs, [fxp, ground - 74, fxp + 14, ground], nt((150, 104, 66)), nt((96, 64, 40)))
    img = Image.alpha_composite(img, gl.filter(ImageFilter.GaussianBlur(20)))
    img = Image.alpha_composite(img, hs)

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


COLOR_NAMES = ["biru cyan", "ungu magenta", "hijau lime"]
HOUSE_NAMES = ["rumah atap pelana dengan cerobong", "rumah dua lantai dengan lampu jalan", "rumah modern atap datar berdinding kaca"]


def card_alt_text(post: dict, story: dict, idx: int = 0) -> str:
    """Accurate alt text for the rendered card (the model's own alt_text describes a photo that is not used)."""
    sub = post["subheadline"].strip().rstrip(".")
    return (f"Kartu info properti Rumah123 bernuansa {COLOR_NAMES[idx % 3]} dengan judul \"{post['headline']}\". "
            f"{sub}. Latar berupa ilustrasi {HOUSE_NAMES[idx % 3]} di antara gedung-gedung kota pada malam hari. "
            f"Sumber: {story['source']}.")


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
        r["card_alt_text"] = card_alt_text(post, story, i - 1)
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
            f"**Alt text (kartu yang dirender):** {card_alt_text(post, story, i - 1)}  ",
            f"**Image brief (dari model, tidak dipakai kartu):** {post['image_brief']}  ",
            f"**Alt text (dari model, untuk foto):** {post['alt_text']}",
            "",
        ]
    (out_dir / "README.md").write_text("\n".join(md), encoding="utf-8")
    (out_dir / "posts.json").write_text(json.dumps({"meta": meta, "posts": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_dir / "README.md"
