"""특가반장 인스타 캐러셀 (4:5, 숙소마다 4장): python3 banjang/ig_carousel.py banjang/ig/week1.json
1장 훅 사진 · 2장 사진 두 장 · 3장 사진 + 한마디 · 4장 사진 + 지역·가격·번호 → banjang/ig/<숙소ID>/1-4.jpg
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parent
W, H, HALF = 1080, 1350, 675
INK, CREAM, POINT, SUB = "#2b2320", "#fff7ef", "#ff5a3c", "#8a7a70"


def font(size, weight="Black"):
    return ImageFont.truetype(str(ROOT.parent / "fonts" / f"Pretendard-{weight}.otf"), size)


def fit(text, size, width, weight="Black"):
    while font(size, weight).getlength(text) > width:
        size -= 2
    return font(size, weight)


def photo(stay, n, size, x=0.5, y=0.5):
    im = ImageOps.exif_transpose(Image.open(ROOT / "stay" / stay / f"{n}.jpg")).convert("RGB")
    return ImageOps.fit(im, size, Image.LANCZOS, centering=(x, y))


def cover(s):
    im = photo(s["id"], s["cover"], (W, H), s["x"])
    shade = Image.new("L", (1, H))
    shade.putdata([int(215 * max(0, (y - 620) / (H - 620)) ** 0.8) for y in range(H)])
    top = s.get("top")   # 사진 아래쪽이 주인공이면 글자를 위로
    if top:
        shade = ImageOps.flip(shade)
    im.paste("#120b08", (0, 0), shade.resize((W, H)))
    d = ImageDraw.Draw(im)
    a, b = s["hook"]
    f = min(fit(a, 128, W - 140), fit(b, 128, W - 140), key=lambda f: f.size)
    step = int(f.size * 1.2)
    base = 130 + 2 * step if top else H - 130
    d.text((70, base - step), a, font=f, fill="white", anchor="ls")
    d.text((70, base), b, font=f, fill="#ffd84a", anchor="ls")
    d.text((70, 110 if top else H - 62), "@sale_banjang", font=font(32, "SemiBold"), fill="#e9dfd8", anchor="ls")
    return im


def pair(s):
    im = Image.new("RGB", (W, H), "white")
    for i, n in enumerate(s["pair"]):
        im.paste(photo(s["id"], n, (W, HALF - 3)), (0, i * (HALF + 3)))
    return im


def panel(s, n):
    im = Image.new("RGB", (W, H), CREAM)
    im.paste(photo(s["id"], n, (W, HALF)), (0, 0))
    return im, ImageDraw.Draw(im)


def talk(s):
    im, d = panel(s, s["talk_photo"])
    f = min((fit(t, 84, W - 140) for t in s["talk"]), key=lambda f: f.size)
    y = HALF + 337 - (len(s["talk"]) - 1) * f.size * 0.65
    for t in s["talk"]:
        d.text((W / 2, y), t, font=f, fill=INK, anchor="mm")
        y += f.size * 1.3
    return im


def info(s):
    im, d = panel(s, s["last_photo"])
    d.text((70, HALF + 118), s["region"], font=font(44, "Bold"), fill=SUB, anchor="ls")
    d.text((70, HALF + 236), s["price"], font=fit(s["price"], 104, W - 140), fill=INK, anchor="ls")
    d.text((70, HALF + 308), s["note"], font=fit(s["note"], 42, W - 140, "SemiBold"), fill=SUB, anchor="ls")
    d.rounded_rectangle((70, HALF + 400, W - 70, HALF + 560), 40, fill=POINT)
    d.text((W / 2, HALF + 480), f"프로필 링크에서 {s['n']}번", font=font(64), fill="white", anchor="mm")
    return im


for s in json.loads(Path(sys.argv[1]).read_text()):
    out = ROOT / "ig" / s["id"]
    out.mkdir(parents=True, exist_ok=True)
    for i, make in enumerate((cover, pair, talk, info), 1):
        make(s).save(out / f"{i}.jpg", quality=92)
    print(s["n"], s["id"], "4장")
