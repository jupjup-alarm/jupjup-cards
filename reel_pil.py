#!/usr/bin/env python3
"""브라우저 없이 이야기형 릴스 프레임 그리기 (Pillow) — 2026-12-12 시험.

reel.py가 만든 HTML(장면·컷·자막·핵심어·증거 카드의 시각표)을 그대로 읽어서, 크롬 대신 Pillow로
같은 자리·같은 움직임을 그린다. 컷 배정·자막 나누기·핵심어 시각·효과음·음성 합치기는 reel.py 그대로.

    REEL_ENGINE=pil python3 reel.py reels/specs/<slug>.json

지원: style "story" (hook·beat·points 등 예전 장면은 브라우저 필요).
"""
import base64
import io
import math
import os
import re
from html.parser import HTMLParser
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent
W, H, FPS = 1080, 1920, 30
FONT_FILES = {500: "Pretendard-Medium.otf", 700: "Pretendard-Bold.otf", 800: "Pretendard-ExtraBold.otf", 900: "Pretendard-Black.otf"}


# ── 글꼴·글자 ─────────────────────────────────────────────
_FC = {}


def font(weight, size):
    w = 500 if weight <= 500 else 700 if weight <= 700 else weight
    k = (w, round(size, 2))
    if k not in _FC:
        _FC[k] = ImageFont.truetype(str(ROOT / "fonts" / FONT_FILES[w]), size)
    return _FC[k]


def tlen(text, f, ls=0.0):
    return f.getlength(text) + ls * max(0, len(text) - 1) if text else 0.0


def baseline(f, line_h):
    """CSS 줄 상자(line-height) 안의 글자 기준선 위치."""
    asc, desc = f.getmetrics()
    return (line_h - (asc + desc)) / 2 + asc


def draw_text(d, x, y_base, text, f, fill, ls=0.0):
    if not ls:
        d.text((x, y_base), text, font=f, fill=fill, anchor="ls")
        return
    for ch in text:
        d.text((x, y_base), ch, font=f, fill=fill, anchor="ls")
        x += f.getlength(ch) + ls


def wrap(text, f, maxw):
    """keep-all 줄바꿈 (띄어쓰기에서만)."""
    out = []
    for para in text.split("\n"):
        cur = ""
        for w in para.split(" "):
            t = (cur + " " + w).strip()
            if cur and tlen(t, f) > maxw:
                out.append(cur)
                cur = w
            else:
                cur = t
        out.append(cur)
    return out


def color(s, default=(255, 255, 255, 255)):
    if not s:
        return default
    s = s.strip()
    m = re.match(r"#([0-9a-fA-F]{6})", s)
    if m:
        h = m.group(1)
        return (int(h[:2], 16), int(h[2:4], 16), int(h[4:], 16), 255)
    m = re.match(r"rgba?\(([^)]*)\)", s)
    if m:
        p = [x.strip() for x in m.group(1).split(",")]
        a = float(p[3]) if len(p) > 3 else 1
        return (int(p[0]), int(p[1]), int(p[2]), int(round(a * 255)))
    return default


def style_of(node, key):
    m = re.search(rf"(?:^|;)\s*{key}\s*:\s*([^;]+)", node.get("attrs", node).get("style", ""))
    return m.group(1).strip() if m else None


ease = lambda x: 1 - (1 - x) ** 3   # noqa: E731
cl = lambda x: max(0.0, min(1.0, x))   # noqa: E731


def back(x):
    c = 1.70158
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


# ── HTML 읽기 (reel.py가 만든 페이지) ─────────────────────────
class _Tree(HTMLParser):
    VOID = {"img", "br", "meta", "i"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = {"tag": "root", "attrs": {}, "kids": []}
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        n = {"tag": tag, "attrs": dict(attrs), "kids": []}
        n["cls"] = set((n["attrs"].get("class") or "").split())
        self.stack[-1]["kids"].append(n)
        if tag == "br":
            n["text"] = "\n"
        if tag not in ("img", "br", "meta"):
            self.stack.append(n)

    def handle_endtag(self, tag):
        for k in range(len(self.stack) - 1, 0, -1):
            if self.stack[k]["tag"] == tag:
                del self.stack[k:]
                return

    def handle_data(self, data):
        if self.stack[-1]["tag"] in ("style", "script"):
            return
        self.stack[-1]["kids"].append({"tag": "#text", "text": data, "kids": [], "cls": set(), "attrs": {}})


def walk(n):
    yield n
    for k in n["kids"]:
        yield from walk(k)


def find(n, cls):
    return [x for x in walk(n) if cls in x.get("cls", ())]


def text_of(n):
    if n["tag"] == "#text" or n["tag"] == "br":
        return n.get("text", "")
    return "".join(text_of(k) for k in n["kids"])


def clean(s):
    return re.sub(r"[ \t\r]+", " ", re.sub(r"\s*\n\s*", "\n", s)).strip()


def fnum(n, key, default=0.0):
    try:
        return float(n["attrs"].get(key))
    except (TypeError, ValueError):
        return default


_IMG = {}


def image_of(src):
    """data URI(또는 저장소 경로) → RGB 이미지 (한 번만 풂)."""
    if src not in _IMG:
        if src.startswith("data:"):
            raw = base64.b64decode(src.split(",", 1)[1])
            im = Image.open(io.BytesIO(raw))
        else:
            im = Image.open(ROOT / src)
        _IMG[src] = im.convert("RGB")
    return _IMG[src]


def parse(page):
    t = _Tree()
    t.feed(page)
    model = []
    for sec in find(t.root, "story"):
        if sec["tag"] != "section":
            continue
        m = {"s": fnum(sec, "data-s"), "e": fnum(sec, "data-e"), "hasproof": "hasproof" in sec["cls"],
             "shots": [], "creds": [], "dims": [], "caps": [], "sword": None, "proof": None, "disc": None}
        for n in sec["kids"]:
            c = n.get("cls", set())
            if "shot" in c:
                m["shots"].append({"a": fnum(n, "data-a"), "b": fnum(n, "data-b"), "ss": fnum(n, "data-ss"),
                                   "o": n["attrs"].get("data-o", "50% 50%"), "z": fnum(n, "data-z", 1), "dz": fnum(n, "data-dz"),
                                   "src": n["attrs"]["src"], "pos": style_of(n, "object-position") or "center 45%",
                                   "blur": "blurend" in c})
            elif "scred" in c:
                m["creds"].append({"a": fnum(n, "data-a"), "b": fnum(n, "data-b"), "text": clean(text_of(n))})
            elif "sdim" in c:
                m["dims"].append({"a": fnum(n, "data-a"), "b": fnum(n, "data-b")})
            elif "sword" in c:
                m["sword"] = {"in": fnum(n, "data-in"), "text": clean(text_of(n))}
            elif "scap" in c:
                for cap in n["kids"]:
                    if "cap" in cap.get("cls", ()):
                        m["caps"].append({"a": fnum(cap, "data-a"), "b": fnum(cap, "data-b"), "red": "red" in cap["cls"],
                                          "text": clean(text_of(cap))})
            elif "pf" in c:
                m["proof"] = proof_model(n)
            elif "sdisc" in c:
                m["disc"] = clean(text_of(n))
        model.append(m)
    return model


def proof_model(n):
    c = n["cls"]
    pf = {"in": fnum(n, "data-in"), "kind": "cmp" if "cmp" in c else "doc" if "doc" in c else "facts" if "facts" in c else "img"}
    src = [clean(text_of(x)) for x in find(n, "pfsrc")]
    pf["src"] = src[0] if src else ""
    if pf["kind"] == "cmp":
        pf["head"] = clean(text_of(find(n, "pfhead")[0]))
        pf["rows"] = []
        for r in find(n, "pfrow"):
            g = find(r, "grow")[0]
            v = find(r, "pfv")[0]
            pf["rows"].append({"label": clean(text_of(find(r, "pfl")[0])), "g": fnum(g, "data-g"), "w": fnum(g, "data-w"),
                               "bar": color(style_of(g, "background")), "value": clean(text_of(v)),
                               "vcol": color(style_of(v, "color"))})
    elif pf["kind"] == "facts":
        one = lambda x, k: clean(text_of(find(x, k)[0])) if find(x, k) else ""
        pf.update(head=one(n, "ffhead"), follow=one(n, "fffollow"), big="big" in c)
        pf["rows"] = [{"label": one(r, "ffl"), "value": one(r, "ffv"), "step": "step" in r["cls"],
                       "px": float(style_of(find(r, "ffv")[0], "font-size").replace("px", ""))} for r in find(n, "ffrow")]
    elif pf["kind"] == "doc":
        hd = find(n, "pfdochead")[0]
        tag = find(hd, "pfdoctag")[0]
        pf["tag"] = clean(text_of(tag))
        pf["head"] = clean(text_of(hd))[len(pf["tag"]):].strip()
        pf["lines"] = []
        for ln in find(n, "pfln"):
            bg = find(ln, "hlbg")[0]
            pf["lines"].append({"text": clean(text_of(find(ln, "tx")[0])), "mark": "mk" in ln["cls"],
                                "g": fnum(bg, "data-g"), "col": color(style_of(bg, "background"))})
    else:
        img = [x for x in walk(n) if x["tag"] == "img"]
        pf["img"] = img[0]["attrs"]["src"] if img else None
    return pf


# ── 그리기 부품 ───────────────────────────────────────────
def pos_frac(v):
    key = {"left": 0, "top": 0, "center": 50, "right": 100, "bottom": 100}
    out = []
    for p in v.split()[:2]:
        out.append(key[p] / 100 if p in key else float(p.rstrip("%")) / 100 if p.endswith("%") else 0.5)
    if len(out) == 1:
        out.append(0.5)
    return out


def shot_frame(sh, t):
    """object-fit:cover + scale(z+dz·ease(p)) translateY(-1.2p%) (transform-origin data-o)."""
    im = image_of(sh["src"])
    iw, ih = im.size
    sc = max(W / iw, H / ih)
    px, py = pos_frac(sh["pos"])
    offx, offy = (W - iw * sc) * px, (H - ih * sc) * py     # 화면 좌표 = 원본 * sc + off
    p = cl((t - sh["a"]) / max(0.5, sh["b"] - sh["a"]))
    S = sh["z"] + sh["dz"] * ease(p)
    ty = -0.012 * p * H
    ox, oy = pos_frac(sh["o"])
    ox, oy = ox * W, oy * H
    # 화면 (X,Y) → 요소 (x,y): x = (X-ox)/S + ox, y = (Y-oy)/S + oy - ty → 원본 = (x-off)/sc
    k = 1 / (S * sc)
    data = (k, 0, (ox - ox / S - offx) / sc, 0, k, (oy - oy / S - ty - offy) / sc)
    fr = im.transform((W, H), Image.AFFINE, data, resample=Image.BILINEAR)
    if sh["blur"]:
        q = cl((t - sh["ss"]) / 0.7)
        if q > 0:
            fr = fr.filter(ImageFilter.GaussianBlur(16 * q))
            fr = Image.eval(fr, lambda v, m=1 - 0.35 * q: int(v * m))
    return fr


def gradient(stops):
    ys = np.arange(H) / (H - 1)
    a = np.interp(ys, [s[0] for s in stops], [s[1] for s in stops])
    arr = np.zeros((H, W, 4), np.uint8)
    arr[..., 3] = (a * 255).round().astype(np.uint8)[:, None]
    return Image.fromarray(arr, "RGBA")


SHADE = None


def rrect(size, radius, fill, outline=None, width=0):
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius, fill=fill, outline=outline, width=width)
    return im


_CAP = {}


def caption_layer(text, red):
    """가운데 자막 상자: 52px 800, 줄높이 1.32, 안쪽 12/26, 둥근 14, 최대 폭 870."""
    k = (text, red)
    if k not in _CAP:
        f = font(800, 52)
        lh = 52 * 1.32
        lines = []
        for ln in text.split("\n"):
            lines += wrap(ln, f, 870 - 52)
        w = int(math.ceil(max(tlen(x, f) for x in lines))) + 52
        h = int(round(len(lines) * lh + 24))
        im = rrect((w, h), 14, (0, 0, 0, 209 if red else 158))
        d = ImageDraw.Draw(im)
        for i, ln in enumerate(lines):
            x = (w - tlen(ln, f)) / 2
            draw_text(d, x, 12 + i * lh + baseline(f, lh), ln, f, (255, 74, 61, 255) if red else (255, 255, 255, 255))
        _CAP[k] = im
    return _CAP[k]


_CRED = {}


def credit_layer(text):
    if text not in _CRED:
        f = font(700, 24)
        lh = 24 * 1.2
        lines = wrap(text, f, 700 - 24)
        w = int(math.ceil(max(tlen(x, f) for x in lines))) + 24
        h = int(round(len(lines) * lh + 8))
        im = rrect((w, h), 8, (0, 0, 0, 115))
        d = ImageDraw.Draw(im)
        for i, ln in enumerate(lines):
            draw_text(d, w - 12 - tlen(ln, f), 4 + i * lh + baseline(f, lh), ln, f, (255, 255, 255, 255))
        _CRED[text] = im
    return _CRED[text]


def bell(size, col):
    """BELL 아이콘 (viewBox 24, 선 2.2) — 4배로 그려 줄임."""
    s = 4
    k = size * s / 24
    im = Image.new("RGBA", (size * s, size * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = max(1, int(round(2.2 * k)))
    pts = [(6, 16), (6, 11)]
    pts += [(12 - 6 * math.cos(a), 11 - 6 * math.sin(a)) for a in np.linspace(0, math.pi, 24)]
    pts += [(18, 16), (20, 18), (4, 18), (6, 16)]
    d.line([(x * k, y * k) for x, y in pts], fill=col, width=lw, joint="curve")
    arc = [(12 - 2 * math.cos(a), 20 + 2 * math.sin(a)) for a in np.linspace(0, math.pi, 16)]
    d.line([(x * k, y * k) for x, y in arc], fill=col, width=lw, joint="curve")
    for x, y in [pts[0], pts[-2], arc[0], arc[-1]]:
        d.ellipse((x * k - lw / 2, y * k - lw / 2, x * k + lw / 2, y * k + lw / 2), fill=col)
    return im.resize((size, size), Image.LANCZOS)


_BRAND = {}


def brand_layer(dark, accent):
    if dark not in _BRAND:
        f = font(900, 30)
        tw = int(math.ceil(tlen("줍줍알람", f)))
        h = 40
        im = Image.new("RGBA", (40 + 12 + tw + 4, h), (0, 0, 0, 0))
        im.alpha_composite(bell(40, accent), (0, 0))
        d = ImageDraw.Draw(im)
        lh = 30 * 1.2
        draw_text(d, 52, (h - lh) / 2 + baseline(f, lh), "줍줍알람", f, (255, 255, 255, 255) if dark else (15, 30, 61, 255))
        _BRAND[dark] = im
    return _BRAND[dark]


# ── 핵심어 (바닥에 세운 큰 글자, rotateX 26°, 원근 1100px) ──
_WORD = {}
WORD_SHADOWS = [((0, 12), "#99a0aa"), ((0, 9), "#aeb4bd"), ((0, 6), "#c3c8cf"), ((0, 3), "#d9dde3")]


def word_tile(text):
    if text in _WORD:
        return _WORD[text]
    fs = 240.0
    while True:   # FIT: 한 줄 폭 1000px 안
        f = font(900, fs * 0.92)          # 'Pretendard Display' size-adjust 92%
        fu = font(900, fs * 0.82)         # ㎡ (.unit 0.82em, 자간 0)
        parts = re.split(r"(㎡)", text)
        wsum = sum(tlen(p, fu) if p == "㎡" else tlen(p, f, -4) for p in parts if p) + (-4 * (len([p for p in parts if p]) - 1))
        if wsum <= 1000 or fs < 60:
            break
        fs *= 0.95
    m = 60
    tw, th = int(math.ceil(wsum)), int(round(fs))
    tile = Image.new("RGBA", (tw + 2 * m, th + 2 * m), (0, 0, 0, 0))
    base_y = m + baseline(f, fs)

    def paint(d, dx, dy, col):
        x = m + dx
        for p in parts:
            if not p:
                continue
            if p == "㎡":
                draw_text(d, x, base_y + dy, p, fu, col)
                x += tlen(p, fu) - 4
            else:
                draw_text(d, x, base_y + dy, p, f, col, -4)
                x += tlen(p, f, -4) - 4

    sh = Image.new("RGBA", tile.size, (0, 0, 0, 0))
    paint(ImageDraw.Draw(sh), 0, 22, (0, 0, 0, 140))
    tile.alpha_composite(sh.filter(ImageFilter.GaussianBlur(13)))
    d = ImageDraw.Draw(tile)
    for (dx, dy), c in WORD_SHADOWS:
        paint(d, dx, dy, color(c))
    paint(d, 0, 0, (255, 255, 255, 255))
    _WORD[text] = (tile, tw, th, m)
    return _WORD[text]


def persp_coeffs(src, dst):
    """출력 좌표 → 입력 좌표 PERSPECTIVE 계수 (dst 점이 src 점으로 가게)."""
    A, B = [], []
    for (x, y), (u, v) in zip(dst, src):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); B.append(u)
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y]); B.append(v)
    return np.linalg.solve(np.array(A, float), np.array(B, float)).tolist()


def word_draw(frame, text, s):
    tile, tw, th, m = word_tile(text)
    sx0 = 30 + (1020 - tw) / 2          # 글자 상자 왼쪽 (가운데 정렬)
    top = 1080.0
    Ox, Oy = sx0 + tw / 2, top + th     # transform-origin: center bottom
    POx, POy, D = 540.0, top + th / 2, 1100.0
    th_r = math.radians(26)

    def proj(u, v):   # 타일 좌표 → 화면
        x, y = (sx0 - m + u) - Ox, (top - m + v) - Oy
        x, y = x * s, y * s
        y2, z = y * math.cos(th_r), y * math.sin(th_r)
        X, Y = Ox + x, Oy + y2
        k = D / (D - z)
        return POx + (X - POx) * k, POy + (Y - POy) * k

    src = [(0, 0), (tile.width, 0), (tile.width, tile.height), (0, tile.height)]
    dst = [proj(u, v) for u, v in src]
    x0, y0 = int(math.floor(min(p[0] for p in dst))), int(math.floor(min(p[1] for p in dst)))
    x1, y1 = int(math.ceil(max(p[0] for p in dst))), int(math.ceil(max(p[1] for p in dst)))
    co = persp_coeffs(src, [(x - x0, y - y0) for x, y in dst])
    out = tile.transform((x1 - x0, y1 - y0), Image.PERSPECTIVE, co, resample=Image.BICUBIC)
    frame.alpha_composite(out, (x0, y0)) if x0 >= 0 and y0 >= 0 else paste_clip(frame, out, x0, y0)


def paste_clip(frame, im, x, y):
    cx0, cy0 = max(0, -x), max(0, -y)
    cx1, cy1 = min(im.width, W - x), min(im.height, H - y)
    if cx1 > cx0 and cy1 > cy0:
        frame.alpha_composite(im.crop((cx0, cy0, cx1, cy1)), (x + cx0, y + cy0))


# ── 증거 카드 ────────────────────────────────────────────
PF_W = 960


def facts_card(pf):
    """읽히는 요약 카드 (2026-12-26: 크롬 판 .pf.facts와 같은 모양 — 왼쪽 이름, 오른쪽 큰 숫자, 아래 팔로우 띠)."""
    px, y = 40, 34
    navy, gray = (15, 30, 61, 255), (91, 100, 114, 255)
    fh, fl, fs, ff = font(900, 44), font(700, 46 if pf["big"] else 40), font(500, 26), font(900, 42)
    card = rrect((PF_W, 900), 30, (255, 255, 255, 255))
    d = ImageDraw.Draw(card)
    if pf["head"]:
        draw_text(d, px, y + baseline(fh, 53), pf["head"], fh, navy)
        y += 53 + 14
    for r in pf["rows"]:
        fv = font(900, r["px"])
        h = max(r["px"] * 1.12, 58 if r["step"] else 52)
        d.rectangle((px, y, PF_W - px, y + 2), fill=(238, 241, 245, 255))
        base = y + 18 + baseline(fv, h)
        if r["step"]:
            d.ellipse((px, y + 18, px + 58, y + 76), fill=(255, 82, 51, 255))
            d.text((px + 29, y + 47), r["label"], font=font(900, 36), fill="white", anchor="mm")
            draw_text(d, px + 84, base, r["value"], fv, navy)
        else:
            draw_text(d, px, base, r["label"], fl, gray)
            draw_text(d, PF_W - px - tlen(r["value"], fv), base, r["value"], fv, navy)
        y += 18 + h + 15
    if pf["src"]:
        y += 10
        for rw in wrap(pf["src"], fs, PF_W - 2 * px):
            draw_text(d, px, y + baseline(fs, 31), rw, fs, gray)
            y += 31
    if pf["follow"]:
        y = int(y + 18)
        d.rectangle((0, y, PF_W, y + 94), fill=(255, 82, 51, 255))
        d.text((PF_W / 2, y + 47), pf["follow"], font=ff, fill="white", anchor="mm")
        y += 94
    else:
        y += 34
    out = Image.new("RGBA", (PF_W, int(math.ceil(y))), (0, 0, 0, 0))
    out.paste(card.crop((0, 0) + out.size), (0, 0), rrect(out.size, 30, (255, 255, 255, 255)))
    return out


def proof_card(pf, t, hl_rgb=None):
    """카드 한 장 (RGBA). 막대·형광펜은 시각 t 기준."""
    pad_x, pad_y = 34, 30
    inner = PF_W - 2 * pad_x
    kind = pf["kind"]
    if kind == "facts":
        return facts_card(pf)
    ops = []           # (y, 그리기 함수) — 높이를 먼저 잰 뒤 그림
    y = pad_y
    if kind == "img":
        pad_x = pad_y = 20
        inner = PF_W - 40
        y = 20
    if kind == "cmp":
        bg = (10, 14, 28, 235)
        f = font(900, 40)
        lh = 40 * 1.2
        ops.append(lambda d, im, y=y: draw_text(d, pad_x, y + baseline(f, lh), pf["head"], f, (255, 255, 255, 230)))
        y += lh + 20
        for r in pf["rows"]:
            fl = font(700, 36)
            llh = 36 * 1.2
            ops.append(lambda d, im, y=y, r=r: draw_text(d, pad_x, y + baseline(fl, llh), r["label"], fl, (255, 255, 255, 217)))
            y += llh + 6
            frac = r["w"] / 100 * ease(cl((t - r["g"]) / 0.7))

            def bar(d, im, y=y, frac=frac, r=r):
                im.alpha_composite(rrect((inner, 44), 12, (255, 255, 255, 26)), (pad_x, int(y)))
                bw = int(round(inner * frac))
                if bw > 1:
                    full = rrect((max(bw, 24), 44), 12, r["bar"])
                    im.alpha_composite(full.crop((0, 0, bw, 44)), (pad_x, int(y)))
            ops.append(bar)
            y += 44 + 6
            fv = font(900, 64 * 0.92)
            vlh = 64 * 1.05
            ops.append(lambda d, im, y=y, r=r: draw_text(d, pad_x, y + baseline(fv, vlh), r["value"], fv, r["vcol"]))
            y += vlh + 18
        src_col = (255, 255, 255, 179)
        y -= 18
    elif kind == "doc":
        bg = (255, 253, 246, 255)
        ft, fh = font(900, 28), font(900, 38)
        tag_w = int(tlen(pf["tag"], ft)) + 28
        tag_h = int(28 * 1.2 + 12)
        head_h = max(tag_h, 38 * 1.2)

        def head(d, im, y=y):
            ty = y + (head_h - tag_h) / 2
            im.alpha_composite(rrect((tag_w, tag_h), 10, (27, 34, 48, 255)), (pad_x, int(ty)))
            draw_text(d, pad_x + 14, ty + 6 + baseline(ft, 28 * 1.2), pf["tag"], ft, (255, 255, 255, 255))
            draw_text(d, pad_x + tag_w + 14, y + (head_h - 38 * 1.2) / 2 + baseline(fh, 38 * 1.2), pf["head"], fh, (27, 34, 48, 255))
        ops.append(head)
        y += head_h + 16
        fl = font(800, 46)
        lh = 46 * 1.5
        for ln in pf["lines"]:
            rows = wrap(ln["text"], fl, inner - 12)
            bh = len(rows) * lh + 4
            if ln["mark"]:
                frac = ease(cl((t - ln["g"]) / 0.5))

                def mark(d, im, y=y, bh=bh, frac=frac, ln=ln):
                    bw = int(round(inner * frac))
                    if bw > 1:
                        hb = rrect((max(bw, 16), int(bh * 0.64)), 8, ln["col"])
                        im.alpha_composite(hb.crop((0, 0, bw, hb.height)), (pad_x, int(y + bh * 0.18)))
                ops.append(mark)
            for i, rw in enumerate(rows):
                ops.append(lambda d, im, y=y + 2 + i * lh, rw=rw: draw_text(d, pad_x + 6, y + baseline(fl, lh), rw, fl, (27, 34, 48, 255)))
            y += bh
        src_col = (91, 100, 114, 255)
    else:
        bg = (255, 255, 255, 255)
        box_h = 470

        def pic(d, im, y=y):
            box = rrect((inner, box_h), 18, (243, 245, 248, 255))
            if pf.get("img"):
                p = image_of(pf["img"])
                k = min(1.0, inner / p.width, box_h / p.height)   # max-width/height 100% (키우지 않음)
                pw, ph = max(1, int(p.width * k)), max(1, int(p.height * k))
                box.paste(p.resize((pw, ph), Image.LANCZOS), ((inner - pw) // 2, (box_h - ph) // 2))
                mask = rrect((inner, box_h), 18, (255, 255, 255, 255)).getchannel("A")
                box.putalpha(mask)
            im.alpha_composite(box, (pad_x, int(y)))
        ops.append(pic)
        y += box_h
        src_col = (91, 100, 114, 255)
    if pf.get("src"):
        fs_ = font(500, 26)
        slh = 26 * 1.2
        y += 10
        for i, rw in enumerate(wrap(pf["src"], fs_, inner)):
            ops.append(lambda d, im, y=y + i * slh, rw=rw: draw_text(d, pad_x, y + baseline(fs_, slh), rw, fs_, src_col))
            y += slh
    y += pad_y
    hgt = int(math.ceil(y))
    card = rrect((PF_W, hgt), 30, bg, outline=(230, 223, 200, 255) if kind == "doc" else None, width=2 if kind == "doc" else 0)
    d = ImageDraw.Draw(card)
    for op in ops:
        op(d, card)
    return card


_SHADOW = {}


def proof_draw(frame, pf, t):
    p = cl((t - pf["in"]) / 0.45)
    if p <= 0:
        return
    k = back(p)
    op = ease(p)
    done = t >= pf["in"] + 2.0
    key = id(pf)
    if done and key in _SHADOW and "final" in _SHADOW[key]:
        card = _SHADOW[key]["final"]
    else:
        card = proof_card(pf, t)
        if done:
            _SHADOW.setdefault(key, {})["final"] = card
    if "sh" not in _SHADOW.setdefault(key, {}) or _SHADOW[key]["sh"][0] != card.size:
        m = 80
        sh = Image.new("RGBA", (card.width + 2 * m, card.height + 2 * m), (0, 0, 0, 0))
        sh.alpha_composite(rrect(card.size, 30, (0, 0, 0, 115)), (m, m + 18))
        _SHADOW[key]["sh"] = (card.size, sh.filter(ImageFilter.GaussianBlur(25)), m)
    _, sh, m = _SHADOW[key]["sh"]
    layer = Image.new("RGBA", sh.size, (0, 0, 0, 0))
    layer.alpha_composite(sh)
    layer.alpha_composite(card, (m, m))
    sc = 0.85 + 0.15 * k
    if abs(sc - 1) > 1e-3:
        nw, nh = max(1, int(round(layer.width * sc))), max(1, int(round(layer.height * sc)))
        layer2 = layer.resize((nw, nh), Image.BILINEAR)
    else:
        layer2 = layer
    if op < 0.999:
        a = layer2.getchannel("A").point(lambda v, o=op: int(v * o))
        layer2.putalpha(a)
    cx, cy = 60 + card.width / 2, 330 + card.height / 2 + (1 - k) * 80
    paste_clip(frame, layer2, int(round(cx - layer2.width / 2)), int(round(cy - layer2.height / 2)))


# ── 한 프레임 ────────────────────────────────────────────
MODEL, TOTAL, ACCENT = [], 0.0, (224, 64, 31, 255)


def render(t):
    global SHADE
    if SHADE is None:
        SHADE = gradient([(0, .35), (.22, 0), (.55, 0), (1, .45)])
    frame = Image.new("RGBA", (W, H), (11, 15, 26, 255))
    sec = next((m for m in MODEL if m["s"] <= t and (t < m["e"] or m["e"] >= TOTAL - 0.01)), None)
    if sec:
        vis = lambda x: x["a"] - 0.001 <= t < x["b"]   # noqa: E731
        for sh in sec["shots"]:
            if vis(sh):
                frame.paste(shot_frame(sh, t), (0, 0))
        frame.alpha_composite(SHADE)
        for dm in sec["dims"]:
            if vis(dm):
                frame.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, 158)))
        for cr in sec["creds"]:
            if vis(cr) and cr["text"]:
                lay = credit_layer(cr["text"])
                frame.alpha_composite(lay, (1020 - lay.width, 330))
        if sec["proof"]:
            proof_draw(frame, sec["proof"], t)
        if sec["sword"] and t >= sec["sword"]["in"]:
            q = cl((t - sec["sword"]["in"]) / 0.28)
            if q > 0:
                word_draw(frame, sec["sword"]["text"], 1.6 - 0.6 * back(q))
        top = 960 if sec["hasproof"] else 860
        for cp in sec["caps"]:
            if vis(cp) and cp["text"]:
                lay = caption_layer(cp["text"], cp["red"])
                frame.alpha_composite(lay, (60 + (960 - lay.width) // 2, top))
        if sec["disc"]:
            f = font(500, 26)
            ImageDraw.Draw(frame).text((540, 1420 + baseline(f, 26 * 1.2)), sec["disc"], font=f,
                                       fill=(255, 255, 255, 191), anchor="ms")
    dark = any(m["s"] <= t < m["e"] - 0.15 for m in MODEL)
    frame.alpha_composite(brand_layer(dark, ACCENT), (84, 300))
    return frame.convert("RGB")


def _write(job):
    f, t, path, q = job
    render(t).save(path, quality=q)
    return f


def capture(page, total, n, frames_dir, still_times, out_dir, accent="#E0401F"):
    """reel.py의 크롬 캡처 자리를 대신함: 프레임 jpg 0~n-1 + 장면별 정지 화면 경로 목록."""
    global MODEL, TOTAL, ACCENT
    MODEL, TOTAL, ACCENT = parse(page), total, color(accent)
    if not MODEL:
        raise SystemExit("브라우저 없는 렌더(REEL_ENGINE=pil)는 이야기형(style: story) 장면만 그려요")
    jobs = [(f, f / FPS, str(Path(frames_dir) / f"{f:05d}.jpg"), 92) for f in range(n)]
    stills = []
    for i, s in enumerate(still_times):
        fp = Path(out_dir) / f"_still{i}.jpg"
        jobs.append((-1 - i, s, str(fp), 90))
        stills.append(fp)
    procs = int(os.environ.get("REEL_PROCS") or max(1, (os.cpu_count() or 2)))
    if procs > 1:
        import multiprocessing as mp
        with mp.get_context("fork").Pool(procs) as pool:
            for _ in pool.imap_unordered(_write, jobs, chunksize=8):
                pass
    else:
        for j in jobs:
            _write(j)
    return stills
