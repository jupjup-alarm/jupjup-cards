"""스레드 첫 글에 붙일 그림 (2026-12-26 사용자 결정 '글·시간·그림 모두 시험') — 모델·크롬 없음, Pillow만.

  python3 tools/threads_img.py "<단지명>"     # cards/threads/<key>.jpg 를 만들고 경로를 찍는다. 못 만들면 이유

고르는 순서
  1) cards/threads/sets.json 에 그 단지명이 있으면 이미 만든 캐러셀 장들 (사진 넘기기)
  2) 숫자 카드 1장: 검수된(ok: true) 조감도·전경이 있으면 위에 사진, 아래에 접수일·월세·보증금(분양은 분양가·모집).
     주변보다 10% 넘게 싼 임대는 비교 막대도. 숫자는 릴스 요약 카드와 같은 rentcmp.facts·reel (손으로 적지 않는다)
공고문 캡처·지도 캡처·위성사진은 쓰지 않는다. 매일 부르는 곳: jupjup-runner runner/threadimg.py
"""
import json
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rentcmp  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
W, PHOTO_H, PAD = 1080, 600, 64
NAVY, GRAY, LINE, RED, PALE = (15, 30, 61), (91, 100, 114), (228, 232, 238), (255, 82, 51), (190, 198, 210)
FONTS = {500: "Pretendard-Medium.otf", 700: "Pretendard-Bold.otf", 900: "Pretendard-Black.otf"}


def font(weight, size):
    return ImageFont.truetype(str(Path(__file__).resolve().parent.parent / "fonts" / FONTS[weight]), size)


def fit(text, weight, size, maxw, least=26):
    """한 줄에 들어갈 때까지 글자를 줄인다."""
    while size > least and font(weight, size).getlength(text) > maxw:
        size -= 2
    return font(weight, size)


def wrap(text, f, maxw, lines=2):
    """띄어쓰기에서만 줄을 바꾸고, 넘치면 끝을 … 으로."""
    out = [""]
    for w in text.split():
        t = (out[-1] + " " + w).strip()
        if out[-1] and f.getlength(t) > maxw:
            out.append(w)
        else:
            out[-1] = t
    if len(out) > lines:
        out = out[:lines]
        out[-1] += "…"
    return out


def short(name):
    """플랜 단지명에서 접수일·괄호 설명을 뗀 이름."""
    n = re.sub(r"\s*[(（][^()（）]*[)）]?\s*", " ", re.sub(r"^\[[^\]]*\]\s*", "", name))
    n = re.sub(r"\s*·?\s*\d+/\d+(?:\s*~\s*\d+(?:/\d+)?)?\s*(?:접수)?.*$", "", n)
    return re.sub(r"\s+", " ", re.sub(r"\s*(?:예비)?입주자\s*모집(?:공고)?", "", n)).strip(" ·")


def photo(key):
    """사람 눈(⓪ 검수)을 거친 가로 조감도·전경 한 장 → (경로, 출처) 또는 None."""
    f = ROOT / "photos/site" / key / "index.json"
    if not f.exists():
        return None
    ims = [i for i in json.loads(f.read_text(encoding="utf-8")).get("images", [])
           if i.get("ok") is True and i.get("photo") and i.get("cat") in ("birdseye", "overview", "commons")
           and i.get("w", 0) >= 800 and i.get("w", 0) >= i.get("h", 1) and (ROOT / i["file"]).exists()]
    ims.sort(key=lambda i: (("birdseye", "overview", "commons").index(i["cat"]), -i["w"]))
    if not ims:
        return None
    i = ims[0]
    return i["file"], i.get("credit") or ("이미지: LH 공고 단지정보 · 실제와 다를 수 있음" if key.startswith("lh")
                                          else "이미지: 분양 홈페이지 · 실제와 다를 수 있음")


def amounts(text):
    """글에 나온 금액(원)들. '37만2천원'도 읽는다."""
    t = re.sub(r"(\d)만\s*(\d)천\s*원", r"\g<1>만\g<2>000원", text)
    return {rentcmp._won(m.groups()) for m in re.finditer(rentcmp.MONEY, t) if any(m.groups())}


def differs(rows, text):
    """카드의 접수일(시작 또는 마감)·금액이 글에도 있는지 → 다른 것 한 줄, 다 맞으면 '' (2026-12-27 사용자 "다음부터 잘못되지 않도록")."""
    got = amounts(text)
    for lab, val in rows:
        if lab == "접수":
            if not any(re.search(rf"(?<![\d/]){m}(?:/|월\s*){d}(?!\d)", text) for m, d in re.findall(r"(\d+)/(\d+)", val)):
                return f"{lab} {val}"
        elif "원" in val:
            unit = 1000 if lab == "월세" else 10000
            ends = amounts(re.sub(r"만~", "만원~", re.sub(r"억~", "억원~", val)))
            if not any(e // unit == g // unit for e in ends for g in got):   # 범위(타입별 분양가)는 한쪽 끝이 글에 있으면 됨
                return f"{lab} {val}"
    return ""


def card(name, key, text=""):
    """숫자 카드 한 장 (RGB) 또는 (None, 이유). text = 스레드 글: 여러 면적 중 글이 말한 금액을 고르고, 글과 다르면 만들지 않는다."""
    mid, last = rentcmp.facts(key, name, text)
    if not last:
        return None, "접수일이나 금액을 못 읽음"
    rows = [list(r) for r in last["rows"]]
    bad = differs(rows, text) if text else ""
    if bad:
        return None, f"글과 숫자가 다름: {bad}"
    rows += [r for r in (mid or {}).get("rows", []) if r[0] in ("모집", "크기", "입주") and r[0] not in {x[0] for x in rows}][:1]
    cmp_, _ = rentcmp.reel(key)
    ours = rentcmp._json(f"site/data/nearby/{key}.json").get("ours") or {}
    if cmp_ and not any(r[0] == "월세" and r[1].startswith(rentcmp.won_k(ours["monthly"])) for r in rows):
        cmp_ = None                      # 비교에 쓴 월세가 카드의 월세와 다른 주택형이면 비교를 뺀다
    pic = photo(key)
    im = Image.new("RGB", (W, 2200), "white")
    d = ImageDraw.Draw(im)
    y = 0
    if pic:
        src = ImageOps.exif_transpose(Image.open(ROOT / pic[0])).convert("RGB")
        im.paste(ImageOps.fit(src, (W, PHOTO_H), Image.LANCZOS), (0, 0))
        fc = fit(pic[1], 500, 24, W - 60, 16)
        tw = fc.getlength(pic[1])
        d.rectangle((W - tw - 28, PHOTO_H - 42, W, PHOTO_H), fill=(20, 24, 32))
        d.text((W - 14, PHOTO_H - 21), pic[1], font=fc, fill="white", anchor="rm")
        y = PHOTO_H
    y += 52
    ft = font(900, 52)
    for ln in wrap(short(name), ft, W - 2 * PAD):
        d.text((PAD, y), ln, font=ft, fill=NAVY, anchor="lt")
        y += 66
    y += 12
    srcs = []
    if cmp_:
        d.text((PAD, y), cmp_["badge"], font=fit(cmp_["badge"], 900, 66, W - 2 * PAD), fill=RED, anchor="lt")
        y += 92
        won = [int(re.sub(r"\D", "", i["value"].replace("억", ""))) if "억" not in i["value"] else 0 for i in cmp_["items"]]
        for i, v, col in zip(cmp_["items"], won, (RED, PALE)):
            d.text((PAD, y), i["label"].replace(" (추정)", ""), font=font(700, 32), fill=GRAY, anchor="lt")
            y += 44
            full = W - 2 * PAD - 260
            bw = max(40, int(full * v / max(won))) if max(won) else full
            d.rounded_rectangle((PAD, y, PAD + bw, y + 46), 12, fill=col)
            d.text((PAD + bw + 20, y + 23), i["value"], font=font(900, 44), fill=NAVY, anchor="lm")
            y += 70
        srcs.append(cmp_["src"])
        y += 8
    for lab, val in rows:
        d.rectangle((PAD, y, W - PAD, y + 2), fill=LINE)
        fl = font(700, 38)
        d.text((PAD, y + 48), lab, font=fl, fill=GRAY, anchor="lm")
        d.text((W - PAD, y + 48), val, font=fit(val, 900, 56, W - 2 * PAD - fl.getlength(lab) - 40), fill=NAVY, anchor="rm")
        y += 96
    y += 8
    srcs.insert(0, (mid or {}).get("src") or "신청 전 공고문 원문 확인")
    for s in srcs:
        d.text((PAD, y), s, font=fit(s, 500, 25, W - 2 * PAD, 18), fill=GRAY, anchor="lt")
        y += 36
    y += 20
    d.rectangle((0, y, W, y + 76), fill=NAVY)
    d.text((W / 2, y + 38), "줍줍알람", font=font(900, 34), fill="white", anchor="mm")
    return im.crop((0, 0, W, y + 76)), ("사진+" if pic else "") + ("비교+" if cmp_ else "") + "숫자"


def make(name, key="", text=""):
    """→ ([저장소 안 경로…], 설명). 못 만들면 ([], 이유)."""
    sets = ROOT / "cards/threads/sets.json"
    got = json.loads(sets.read_text(encoding="utf-8")).get(name) if sets.exists() else None
    if got:
        files = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / got).glob("[0-9][0-9].jpg"))
        if files:
            return files[:20], f"캐러셀 {len(files[:20])}장"
    if not key:
        amap = json.loads((ROOT / "site/data/assets_map.json").read_text(encoding="utf-8"))
        key = (amap.get(name) or {}).get("key", "")
        if key and sum(v.get("key") == key for v in amap.values()) > 1:
            return [], "공고 하나에 단지가 여럿이라 숫자가 섞일 수 있음"
    if not re.fullmatch(r"[\w-]+", key or ""):
        return [], "단지 자료 없음"
    im, why = card(name, key, text)
    if im is None:
        return [], why
    out = ROOT / "cards/threads" / f"{key}.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, quality=88)
    return [out.relative_to(ROOT).as_posix()], why


if __name__ == "__main__":
    files, why = make(sys.argv[1])
    print("\n".join(files) or "그림 없음", "|", why)
    sys.exit(0 if files else 1)
