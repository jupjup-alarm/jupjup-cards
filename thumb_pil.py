"""thumb.py의 브라우저 없는 판 (2026-12-12) — 같은 원고(dict)를 Pillow로 그린다.

크롬이 없는 백업 세션에서 쓴다. thumb.make()가 브라우저를 못 찾으면 자동으로 이쪽을 부른다.
배치·크기·색은 thumb.py의 HTML/CSS 값을 그대로 옮겼다 (가운데 정렬 상자, 큰 글자 2줄, 둘째 줄 노랑).
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

import reel_pil as rp

ROOT = Path(__file__).resolve().parent
W, H = 1080, 1920
EMOJI = Path("/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf")
YELLOW = (255, 212, 59, 255)


def _segs(text, size):
    """㎡은 0.8em (thumb.py .u)."""
    out, cur = [], ""
    for ch in text:
        if ch == "㎡":
            if cur:
                out.append((cur, rp.font(900, size)))
                cur = ""
            out.append((ch, rp.font(900, size * 0.8)))
        else:
            cur += ch
    if cur:
        out.append((cur, rp.font(900, size)))
    return out


def _width(segs, ls):
    n = sum(len(t) for t, _ in segs)
    return sum(f.getlength(t) for t, f in segs) + ls * max(0, n - 1)


def _draw_segs(d, x, yb, segs, fill, ls):
    for t, f in segs:
        for ch in t:
            d.text((x, yb), ch, font=f, fill=fill, anchor="ls")
            x += f.getlength(ch) + ls


def _emoji(ch, size):
    try:
        f = ImageFont.truetype(str(EMOJI), 109)
        im = Image.new("RGBA", (140, 140), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((70, 70), ch, font=f, embedded_color=True, anchor="mm")
        bb = im.getbbox()
        im = im.crop(bb) if bb else im
        k = size / im.height
        return im.resize((max(1, round(im.width * k)), size), Image.LANCZOS)
    except Exception:
        return rp.bell(size, (255, 255, 255, 255))


def render(d):
    # 사진 (object-fit:cover + object-position, saturate 1.15 · contrast 1.05)
    im = Image.open(ROOT / d["photo"]).convert("RGB")
    sc = max(W / im.width, H / im.height)
    nw, nh = round(im.width * sc), round(im.height * sc)
    px, py = rp.pos_frac(d.get("photo_pos") or "center 45%")
    im = im.resize((nw, nh), Image.LANCZOS)
    x0, y0 = round((nw - W) * px), round((nh - H) * py)
    im = im.crop((x0, y0, x0 + W, y0 + H))
    im = ImageEnhance.Contrast(ImageEnhance.Color(im).enhance(1.15)).enhance(1.05)
    frame = im.convert("RGBA")
    # 그늘
    frame.alpha_composite(rp.gradient([(0, .55), (.18, .05), (.30, .15), (.44, .72), (.66, .78), (.82, .25), (1, .55)]))
    dr = ImageDraw.Draw(frame)

    # 맨 위 "🔔 줍줍알람" (800 40px, 자간 2px, 가운데)
    fb = rp.font(800, 40)
    lh = sum(fb.getmetrics())
    em = _emoji("🔔", 40)
    parts = [(" ", (255, 255, 255, 242)), ("줍줍", YELLOW), ("알람", (255, 255, 255, 242))]
    tw = em.width + 2 + sum(rp.tlen(t, fb, 2) + 2 for t, _ in parts) - 2
    x = (W - tw) / 2
    yb = 120 + rp.baseline(fb, lh)
    frame.alpha_composite(em, (round(x), round(120 + (lh - em.height) / 2)))
    x += em.width + 2
    for t, c in parts:
        rp.draw_text(dr, x, yb, t, fb, c, 2)
        x += rp.tlen(t, fb, 2) + 2

    # 가운데 상자: 칩·띠 / 근거 / 큰 줄 2개 (gap 26)
    l1, l2 = (list(d.get("lines") or []) + ["", ""])[:2]
    fc = rp.font(900, 44)
    chip_h = sum(fc.getmetrics()) + 20
    basis = d.get("basis") or ""
    bs = 46
    while rp.tlen(basis, rp.font(700, bs)) > 960 and bs > 30:
        bs -= 4
    fbs = rp.font(700, bs)
    big = []
    for text, size, col in ((l1, 190, (255, 255, 255, 255)), (l2, 200, YELLOW)):
        # 브라우저판 결과물 실측(11/27·12/1 썸네일)과 크기를 맞추려고 880px 기준 — 크롬은 같은 글자를 약 9% 넓게 잰다
        while _width(_segs(text, size), -6) > 880 and size > 30:
            size -= 4
        big.append((text, size, col))
    rows = [chip_h, round(bs * 1.3) if basis else 0] + [round(s * 1.1) for _, s, _ in big]
    total = sum(rows) + 26 * (len(rows) - 1)
    y = (H - total) / 2

    # 칩·띠
    tags = [(d.get("chip") or "", (255, 255, 255, 255), (17, 17, 17, 255))]
    if d.get("badge"):
        tags.append((d["badge"], (255, 59, 48, 255), (255, 255, 255, 255)))
    ws = [rp.tlen(t, fc) + 52 for t, _, _ in tags]
    x = (W - (sum(ws) + 16 * (len(ws) - 1))) / 2
    for (t, bg, fg), w in zip(tags, ws):
        frame.alpha_composite(rp.rrect((round(w), chip_h), 14, bg), (round(x), round(y)))
        rp.draw_text(dr, x + 26, y + 10 + rp.baseline(fc, chip_h - 20), t, fc, fg)
        x += w + 16
    y += chip_h + 26
    # 근거
    if basis:
        rp.draw_text(dr, (W - rp.tlen(basis, fbs)) / 2, y + rp.baseline(fbs, rows[1]), basis, fbs, (255, 255, 255, 235))
    y += rows[1] + 26
    # 큰 줄 (그림자: 0 6px 0 rgba(0,0,0,.55), 0 0 40px rgba(0,0,0,.6))
    for (text, size, col), rh in zip(big, rows[2:]):
        segs = _segs(text, size)
        tw = _width(segs, -6)
        x = (W - tw) / 2
        yb = y + rp.baseline(rp.font(900, size), rh)
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        _draw_segs(ImageDraw.Draw(glow), x, yb, segs, (0, 0, 0, 153), -6)
        frame.alpha_composite(glow.filter(ImageFilter.GaussianBlur(20)))
        hard = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        _draw_segs(ImageDraw.Draw(hard), x, yb + 6, segs, (0, 0, 0, 140), -6)
        frame.alpha_composite(hard)
        _draw_segs(dr, x, yb, segs, col, -6)
        y += rh + 26

    # 출처
    if d.get("credit"):
        fcr = rp.font(500, 28)
        lh = sum(fcr.getmetrics())
        rp.draw_text(dr, (W - rp.tlen(d["credit"], fcr)) / 2, H - 90 - lh + rp.baseline(fcr, lh), d["credit"], fcr, (255, 255, 255, 204))
    return frame.convert("RGB")


def make(items):
    outs = []
    for d in items:
        out = ROOT / "reels" / d["slug"]
        out.mkdir(parents=True, exist_ok=True)
        f = out / f"{d['slug']}_thumb.jpg"
        render(d).save(f, quality=90)
        outs.append(f)
    return outs
