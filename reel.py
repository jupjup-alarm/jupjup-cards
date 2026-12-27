#!/usr/bin/env python3
"""줍줍알람 숏츠(릴스) 렌더러 — 모션그래픽 세로 영상 1080×1920 MP4.

사용법:
    python3 reel.py reels/specs/<slug>.json

결과:
    reels/<slug>/reel.mp4        (인스타 릴스 게시용, H.264 + 무음 AAC)
    reels/<slug>/cover.jpg       (훅 장면 정지 화면)
    reels/<slug>/<slug>.mp4, <slug>_thumb.jpg (같은 파일의 이름 붙은 사본 — manifest 주소는 이쪽)
    reels/<slug>/preview.jpg     (장면별 정지 화면 모음, 점검용)
    reels/<slug>/manifest.json   (공개 주소)

원고(JSON):
{
  "slug": "2026-10-25-seoripul-reel",
  "series": "임대알람",
  "scenes": [
    {"type": "hook", "dur": 3.5, "chips": ["임대알람"], "lines": ["서초에서", "월 {n}만원대"],
     "count": {"to": 36}, "sub": "청년예술인 SH 임대 잔여 6호", "face": "깜짝"},
    {"type": "points", "dur": 5.5, "eyebrow": "가격", "title": "얼마예요?",
     "rows": [["보증금", "2,807만~6,234만원"], ["월 임대료", "36만5,700~81만2,200원"]], "text": "선택"},
    {"type": "cta", "dur": 4, "lines": ["저장해두고", "일정 놓치지 마세요"], "highlight": "일정"}
  ]
}
- hook: lines 안의 {n} 자리에 0 → count.to 로 숫자가 올라감 (원고 숫자 그대로).
- points: rows 2~4개. 한 줄씩 차례로 들어옴.
- 배치: 핵심 내용은 화면 세로 가운데(피드 4:5 미리보기 영역 y≈285~1635)에 모은다. 위 300px(릴스 탭·계정명),
  아래 420px(캡션), 오른쪽 140px(좋아요·댓글 버튼, y 1000 아래)에는 글자·캐릭터를 두지 않는다.
  단, 이야기형 자막(.scap)·핵심어(.sword)는 영상 가로 가운데(x=540)에 맞춘다 (2026-11-10 사용자 결정).
"""
import base64
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from render import THEMES, FACES, BELL, esc, hl, rgba, photo_uri, unit  # noqa: E402
WARN = []
CUT_TIMES, POP_TIMES = [], []   # 템포형: 컷이 바뀌는 시각·튀어나오는 시각 (효과음용)

OWNER_REPO = "jupjup-alarm/jupjup-cards"
BRANCH = os.environ.get("CARDS_BRANCH", "main")
RAW_BASE = f"https://raw.githubusercontent.com/{OWNER_REPO}/{BRANCH}"
W, H, FPS = 1080, 1920, 30
NAVY = "#0F1E3D"


def font_face():
    out = []
    # 2026-11-03 사용자 결정: 릴스 글꼴 Pretendard (예전 Black Han Sans·Noto Sans KR)
    for fam, fn, extra in [("Pretendard Display", "Pretendard-Black.otf", "size-adjust:92%;"),
                           ("Pretendard", "Pretendard-Medium.otf", "font-weight:100 500;"),
                           ("Pretendard", "Pretendard-Bold.otf", "font-weight:600 700;"),
                           ("Pretendard", "Pretendard-ExtraBold.otf", "font-weight:800;"),
                           ("Pretendard", "Pretendard-Black.otf", "font-weight:900;")]:
        b64 = base64.b64encode((ROOT / "fonts" / fn).read_bytes()).decode()
        out.append(f"@font-face{{font-family:'{fam}';src:url(data:font/otf;base64,{b64});{extra}}}")
    return "\n".join(out)


def char_svg(face):
    name = FACES.get(face, "happy") if face != "closing" else "closing"
    return (ROOT / "templates" / f"char_{name}.svg").read_text()


def talk_svg(detail="#0F1E3D"):
    """입이 움직이는 종이 (내레이터). .mouth 타원의 크기를 JS가 음성 크기에 맞춰 바꾼다."""
    d = detail
    return f'''<svg viewBox="0 0 200 200" width="100%" height="100%">
  <circle cx="100" cy="34" r="10" fill="{d}"/>
  <path d="M54 110 Q38 96 40 80" fill="none" stroke="{d}" stroke-width="7" stroke-linecap="round"/>
  <path d="M146 110 Q162 96 160 80" fill="none" stroke="{d}" stroke-width="7" stroke-linecap="round"/>
  <path d="M100 40 C68 40 54 66 54 96 L54 132 L40 152 L160 152 L146 132 L146 96 C146 66 132 40 100 40 Z" fill="#FF5233"/>
  <rect x="36" y="146" width="128" height="14" rx="7" fill="{d}"/>
  <ellipse cx="84" cy="172" rx="12" ry="8" fill="{d}"/><ellipse cx="116" cy="172" rx="12" ry="8" fill="{d}"/>
  <ellipse class="eye" cx="84" cy="98" rx="6" ry="7" fill="#0F1E3D"/><ellipse class="eye" cx="116" cy="98" rx="6" ry="7" fill="#0F1E3D"/>
  <ellipse cx="70" cy="116" rx="7" ry="4" fill="#FFB4A3"/><ellipse cx="130" cy="116" rx="7" ry="4" fill="#FFB4A3"/>
  <ellipse class="mouth" cx="100" cy="120" rx="9" ry="2.5" fill="#0F1E3D"/>
</svg>'''


BREATH_END = re.compile(r"[,，.?!…]+[\"'”’)]*$")


UNIT_SYL = {"㎡": 4, "m²": 4, "%": 3, "~": 2, "km": 3, "㎞": 3}   # 읽을 때 소리 길이 (제곱미터·퍼센트·에서)


def _num_syl(n_str):
    """숫자를 한국어로 읽을 때 음절 수 (7441 → 칠천사백사십일 = 7)."""
    n_str = n_str.replace(",", "")
    if "." in n_str:
        a, b = n_str.split(".", 1)
        return _num_syl(a or "0") + 1 + len(b)
    if not n_str.isdigit():
        return len(n_str)
    n = int(n_str)
    if n == 0:
        return 1
    syl, grp = 0, 0
    while n:
        g, n = n % 10000, n // 10000
        if g:
            for p, d in enumerate(reversed(str(g).zfill(4))):   # p: 0 일, 1 십, 2 백, 3 천
                d = int(d)
                if d:
                    syl += (0 if (d == 1 and p > 0) else 1) + (1 if p > 0 else 0)
            if grp:
                syl += 1                                      # 만·억·조
        grp += 1
    return syl


def spoken_len(w):
    """단어를 소리 내 읽을 때의 길이(음절). 숫자·단위·영문은 쓴 글자보다 훨씬 길다 — 자막 싱크용 (2026-11-05)."""
    t, n = str(w), 0.0
    for u, k in UNIT_SYL.items():
        if u in t:
            n += k * t.count(u); t = t.replace(u, " ")
    for m in re.findall(r"\d[\d,]*(?:\.\d+)?", t):
        n += 1.25 * _num_syl(m)       # 숫자는 또박또박 읽어서 같은 음절이라도 더 김
    t = re.sub(r"\d[\d,]*(?:\.\d+)?", " ", t)
    n += sum(1 for c in t if "가" <= c <= "힣")
    n += 1.6 * sum(1 for c in t if c.isascii() and c.isalpha())
    return max(n, 0.5)


def _warp(spans, frac):
    """말소리 구간들(쉼 제외)을 이어 붙인 시간축에서 frac(0~1) 지점의 실제 시각."""
    tot = sum(b - a for a, b in spans) or 1e-6
    want, acc = frac * tot, 0.0
    for a, b in spans:
        if acc + (b - a) >= want:
            return a + (want - acc)
        acc += b - a
    return spans[-1][1]


def word_times(words, t0, dur, spans=None):
    """단어가 켜질 시각 (2026-11-05 다시 짬 — 화면·자막·내레이션 싱크).
    spans = 실제 음성의 말소리 구간들(쉼으로 나뉨, t0 기준 상대 초). 쉼마다 '어느 단어 사이에서 쉬었는지'를
    읽는 길이(숫자·단위는 읽는 소리 길이로)로 맞춰 찾고(문장부호 자리면 가산점, 잡음 쉼은 건너뜀),
    그 사이 단어들은 그 구간 말소리에 읽는 길이 비율로 펼친다."""
    n = len(words)
    if not n:
        return []
    sp = [x for x in (spans or []) if x[1] > x[0]] or [(0.0, dur)]
    wl = [spoken_len(w) for w in words]
    tot = sum(wl)
    cum = [0.0]
    for x in wl:
        cum.append(cum[-1] + x)
    c = [x / tot for x in cum]                       # 단어 j 앞 경계의 읽는 길이 비율
    speech = [b - a for a, b in sp]
    T = sum(speech) or 1e-6
    f = [sum(speech[:i + 1]) / T for i in range(len(sp) - 1)]   # 쉼 i 앞까지의 말소리 비율
    breath = {j for j in range(1, n) if BREATH_END.search(words[j - 1])}
    from functools import lru_cache

    @lru_cache(None)
    def best(i, jmin):
        if i == len(f):
            return 0.0, ()
        cost, path = best(i + 1, jmin)
        cost += 0.07                                  # 이 쉼은 말 사이 숨이 아님(잡음·단어 안 쉼)
        bc, bp = cost, path
        for j in range(max(1, jmin), n):
            d = abs(c[j] - f[i]) - (0.12 if j in breath else 0.0)   # 문장부호 자리에서 쉬는 게 보통
            if d > 0.35:
                continue
            cc, pp = best(i + 1, j + 1)
            if d + cc < bc:
                bc, bp = d + cc, ((i, j),) + pp
        return bc, bp

    _, pairs = best(0, 1)
    # 기준점: (단어 경계 j, 말소리 구간 시작 인덱스 k) — 처음과 끝 포함
    anchors = [(0, 0)] + [(j, i + 1) for i, j in pairs] + [(n, len(sp))]
    out = [0.0] * n
    for (ja, ka), (jb, kb) in zip(anchors, anchors[1:]):
        seg = sp[ka:kb] or [sp[min(ka, len(sp) - 1)]]
        part = wl[ja:jb]
        pt = sum(part) or 1e-6
        acc = 0.0
        for k in range(ja, jb):
            out[k] = t0 + _warp(seg, acc / pt)
            acc += wl[k]
    return out


def say_html(text, t0, dur, th, spans=None, fast=False, end=None):
    """내레이션에 맞춰 단어가 하나씩 켜지는 자막. 숫자가 든 단어는 강조색.
    쉼표·문장 끝 = 숨 쉬는 곳 → 실제 음성의 쉼 위치에 맞춰 다음 묶음이 켜진다.
    fast(2026-11-03 템포형): 지금 말하는 구절(숨 단위)만 크게 보여주고, 다음 구절이 나오면 바뀐다."""
    words = str(text or "").split()
    if not words:
        return ""
    times = word_times(words, t0, dur, spans)
    if fast:
        phrases, cur = [], []
        for w, at in zip(words, times):
            cur.append((w, at))
            if BREATH_END.search(w) or len(cur) >= 7:
                phrases.append(cur); cur = []
        if cur:
            phrases.append(cur)
        out = []
        for k, ph in enumerate(phrases):
            a = ph[0][1]
            b = phrases[k + 1][0][1] if k + 1 < len(phrases) else (end if end else t0 + dur + 0.6)
            ws = []
            brk = line_break([w for w, _ in ph], one_line=13)   # 두 줄이면 말이 끊기는 자리에서 (2026-11-05)
            for n_, (w, at) in enumerate(ph):
                num = any(c.isdigit() for c in w)
                cls = "w wn" if num else "w"
                style = f' style="--hl:{th["hl"]}"' if num else ""
                ws.append(("<br>" if n_ == brk else "") + f'<span class="{cls}" data-w="{at:.2f}"{style}>{unit(esc(shown(w)))}</span>')
            out.append(f'<div class="ph" data-a="{a:.2f}" data-b="{b:.2f}">{" ".join(ws)}</div>')
        return f'<div class="say fast">{"".join(out)}</div>'
    out = []
    for w, at in zip(words, times):
        num = any(c.isdigit() for c in w)
        cls = "w wn" if num else "w"
        style = f' style="--hl:{th["hl"]}"' if num else ""
        out.append(f'<span class="{cls}" data-w="{at:.2f}"{style}>{unit(esc(shown(w)))}</span>')
    return f'<div class="say">{" ".join(out)}</div>'


def bg_html(src, start, end, credit=None, pos=None, cuts=False):
    """풀화면 배경: 지도(maps/)는 단지 쪽으로 천천히 확대, 사진은 천천히 확대하며 옆으로 흐름.
    cuts(템포형): 사진을 약 1.8초마다 다른 구도(확대·위치)로 끊어 보여준다 — 한 장으로도 컷이 바뀌는 느낌."""
    uri = photo_uri(src)
    if src and not uri:
        WARN.append(f"배경 {src} 없음 → 색 배경으로 만듦")
    if not uri:
        return "", False
    is_map = str(src).startswith("maps/")
    credit = credit or ("© NAVER Corp." if is_map else "")
    motion = "zoom" if is_map else ("cuts" if cuts else "pan")
    if cuts:
        n = max(1, int((end - start) / 1.8))
        CUT_TIMES.extend(start + (end - start) * k / n for k in range(1, n))
    return (f'<img class="bgimg {motion}" data-s="{start:.3f}" data-e="{end:.3f}" src="{uri}" alt="" '
            f'style="object-position:{esc(pos or "center 45%")}">'
            f'<div class="bgshade"></div>'
            + (f'<div class="hcredit">{esc(credit)}</div>' if credit else "")), True


def beat_html(sc, th, start, end):
    """이야기 장면: 풀화면 배경 + 숫자(또는 핵심어) 하나 크게 + 내레이션 자막."""
    fast = sc.get("_fast")
    back, has_bg = bg_html(sc.get("bg"), start, end, sc.get("bg_credit"), sc.get("bg_pos"), cuts=fast)
    if not has_bg:
        back = f'<div class="blob" style="background:{th["spark"]}"></div>'
    ink = "#FFFFFF" if has_bg else (th.get("fg") or th["ink"])
    vs, vd = sc.get("_vs"), sc.get("_vd")
    if vs is None:
        vs, vd = start + 0.3, max(0.8, (end - start) - 0.9)
    eyebrow = (f'<div class="bchip in" data-in="{start + 0.1:.2f}" style="background:{th["chip_bg"]};color:{th["chip_fg"]}">'
               f'{esc(sc["eyebrow"])}</div>' if sc.get("eyebrow") else "")
    big = (f'<div class="big in pop" data-in="{start + 0.25:.2f}"><span class="pulse" data-p="{start + 0.7:.2f}" '
           f'style="display:inline-block">{hl(sc["big"], sc.get("highlight"), th["hl"])}</span></div>'
           if sc.get("big") else "")
    bsub = (f'<div class="bsub in" data-in="{start + 0.45:.2f}">{unit(esc(sc["big_sub"]))}</div>'
            if sc.get("big_sub") else "")
    proof = proof_html(sc.get("proof"), th, start, end) if fast else ""
    if proof:   # 증거 카드가 나오면 큰 숫자는 물러나고 카드가 그 자리를 채운다 (자막은 계속)
        pat = start + min(1.1, (end - start) * 0.3)
        eyebrow = eyebrow.replace('class="bchip in"', f'class="bchip in" data-out="{pat:.2f}"')
        big = big.replace('class="big in pop"', f'class="big in pop" data-out="{pat:.2f}"')
        bsub = bsub.replace('class="bsub in"', f'class="bsub in" data-out="{pat:.2f}"')
    if fast and sc.get("big"):
        POP_TIMES.append(start + 0.25)
    return f'''
<section class="scene beat{' onbg' if has_bg else ''}{' fastb' if fast else ''}" data-dark="1" data-s="{start:.3f}" data-e="{end:.3f}" style="background:{th['bg']};color:{ink}">
  {back}
  {proof}
  <div class="bbody">{eyebrow}{big}{bsub}{say_html(sc.get("say"), vs, vd, th, sc.get("_vspans"), fast=fast, end=end)}</div>
</section>'''


def num_of(v):
    """'13억원'·'3억9,050만원'·'56만5,050원' → 억 단위 숫자 (막대 길이용). 못 읽으면 None."""
    t = re.sub(r"^(월|연|약)+", "", str(v).replace(",", "").replace(" ", ""))    # '월 70만원' (2026-12-24)
    m = re.match(r"(?:(\d+(?:\.\d+)?)억)?(?:(\d+(?:\.\d+)?)천)?(?:(\d+(?:\.\d+)?)만)?(\d+)?원?", t)
    if not m or not any(m.groups()):
        return None
    eok, cheon, man, won = (float(x) if x else 0 for x in m.groups())
    return eok + cheon * 0.1 + man / 10000 + won / 1e8


def facts_px(label, value, big):
    """요약 카드 값 글자 크기 — 칸(880px)에 한 줄로 들어가는 가장 큰 크기 (두 렌더러가 같이 씀)."""
    from PIL import ImageFont
    f = lambda w, px: ImageFont.truetype(str(ROOT / "fonts" / w), px)
    top, lab = (50 if str(label).isdigit() else 80 if big else 62), 46 if big else 40
    room = 880 - 26 - (58 if str(label).isdigit() else f("Pretendard-Bold.otf", lab).getlength(str(label)))
    return max(34, min(top, int(room / (f("Pretendard-Black.otf", 100).getlength(str(value)) / 100))))


def proof_html(pf, th, start, end):
    """증거 카드 (2026-11-03): 말로만 하지 않고 근거를 화면에 띄운다. 장면 중간에 튀어나옴.
    kind compare = 비교 막대(이 집 vs 옆 단지 실거래), doc = 공고문 요약 메모(형광펜), image = 평면도·조감도·배치도."""
    if not pf:
        return ""
    at = start + (min(float(pf["at"]), (end - start) * 0.6) if pf.get("at") is not None else min(1.1, (end - start) * 0.3))
    POP_TIMES.append(at)
    kind = pf.get("kind")
    src = f'<div class="pfsrc">{esc(pf.get("src") or "")}</div>' if pf.get("src") else ""
    if engine() == "pil" and pf.get("badge"):   # 크롬 없는 판은 예전 비교 카드 모양으로
        pf = {**pf, "head": pf["badge"]}
        pf.pop("badge")
        src = f'<div class="pfsrc">{esc(pf.get("src") or "")}</div>' if pf.get("src") else ""
    if kind == "facts":   # 읽히는 요약 카드 (2026-12-24: 깨알 공고문 캡처 대신 숫자 2~4줄)
        its = (pf.get("rows") or [])[:4]
        big = len(its) <= 3 and not any(str(a).isdigit() for a, _ in its)      # 접수일·월세·보증금만이면 더 크게 (2026-12-26)
        rows = "".join(f'<div class="ffrow{" step" if str(a).isdigit() else ""}"><span class="ffl">{esc(a)}</span>'
                       f'<span class="ffv" style="font-size:{facts_px(a, b, big)}px">{unit(esc(b))}</span></div>' for a, b in its)
        head = f'<div class="ffhead">{esc(pf["head"])}</div>' if pf.get("head") else ""
        follow = f'<div class="fffollow">{esc(pf["follow"])}</div>' if pf.get("follow") else ""
        return f'<div class="pf facts{" big" if big else ""} in pop" data-in="{at:.2f}">{head}{rows}{src}{follow}</div>'
    if kind == "compare" and pf.get("badge"):   # 큰 비교 (2026-12-24: '주변보다 N만원 싸게' 편 5편 모두 3만 6천 회 이상)
        its = (pf.get("items") or [])[:2]
        ns = [it.get("n") if it.get("n") is not None else num_of(it.get("value")) for it in its]
        mx = max([x for x in ns if x] or [1])
        rows = "".join(
            f'<div class="bcrow{" me" if k == 0 else ""}"><div class="bcl">{esc(it.get("label"))}</div>'
            f'<div class="bcbar"><i class="grow" data-g="{at + (-5 if pf.get("still") else 0.1 + k * 0.3):.2f}" data-w="{max(16, 100 * (n or 0) / mx):.1f}"></i>'
            f'<b>{unit(esc(it.get("value")))}</b></div></div>' for k, (it, n) in enumerate(zip(its, ns)))
        return (f'<div class="pf bigcmp {"" if pf.get("still") else "in pop"}" data-in="{at:.2f}"><div class="bcbadge">{unit(esc(pf["badge"]))}</div>{rows}'
                f'<div class="pfsrc">{esc(pf.get("head") or "")}{" · " if pf.get("head") and pf.get("src") else ""}{esc(pf.get("src") or "")}</div></div>')
    if kind == "compare":
        items = pf.get("items") or []
        ns = [it.get("n") if it.get("n") is not None else num_of(it.get("value")) for it in items]
        mx = max([x for x in ns if x] or [1])
        rows = ""
        for k, (it, n) in enumerate(zip(items, ns)):
            w = 100 * (n or 0) / mx
            col = th["hl"] if k == 0 else "rgba(255,255,255,.55)"
            rows += (f'<div class="pfrow"><div class="pfl">{esc(it.get("label"))}</div>'
                     f'<div class="pfbar"><i class="grow" data-g="{at + 0.25 + k * 0.35:.2f}" data-w="{w:.1f}" style="background:{col}"></i></div>'
                     f'<div class="pfv" style="color:{col if k == 0 else "#fff"}">{unit(esc(it.get("value")))}</div></div>')
        body = f'<div class="pfhead">{esc(pf.get("head") or "비교해보면")}</div>{rows}{src}'
        cls = "pf cmp"
    elif kind == "doc":
        mark = pf.get("mark")
        lines = "".join(f'<div class="pfln{" mk" if mark is not None and k == int(mark) else ""}">'
                        f'<span class="hlbg" data-g="{at + 0.6:.2f}" style="background:{rgba(th["hl"], .55)}"></span>'
                        f'<span class="tx">{unit(esc(ln))}</span></div>'
                        for k, ln in enumerate(pf.get("lines") or []))
        body = (f'<div class="pfdochead"><span class="pfdoctag">공고문 요약</span>{esc(pf.get("head") or "")}</div>'
                f'{lines}{src}')
        cls = "pf doc"
    elif kind == "image":
        uri = photo_uri(pf.get("img"))
        if not uri:
            WARN.append(f"증거 이미지 {pf.get('img')} 없음 → 카드 뺌")
            return ""
        body = (f'<div class="pfimg"><img src="{uri}" alt=""></div>'
                f'<div class="pfsrc">{esc(pf.get("credit") or pf.get("src") or "")}</div>')
        cls = "pf img"
    else:
        WARN.append(f"알 수 없는 증거 카드: {kind}")
        return ""
    return f'<div class="{cls} in pop" data-in="{at:.2f}">{body}</div>'''


THUD_TIMES, HIT_TIMES = [], []   # 이야기형(story): 핵심어가 떨어질 때 '쿵', 질문 순간 '탁'
SHOT_LAST = [None]   # 바로 앞 컷 사진 (장면이 바뀌어도 같은 사진이 이어지지 않게)
SHOT_USE = {}   # 이야기형: 사진별 사용 횟수 (2026-11-10 "사진 하나를 여러 번 돌려씀" — 모자라면 다른 장면 사진으로, 3번 넘으면 경고)
STORY_CUTS = [("50% 45%", 1.06, 0.10), ("35% 55%", 1.16, 0.08), ("65% 40%", 1.12, 0.09), ("50% 60%", 1.22, 0.07), ("45% 35%", 1.09, 0.10)]


SPLIT_PUNCT = re.compile(r"[,，.?!…]$")
SPLIT_GOOD = re.compile(r"(?:은|는|이|가|을|를|에|에서|도|고|며|면|서|요|데|죠|로|으로|랑|하고|까지|부터|만)$")


GLUE_PREFIX = re.compile(r"^(월|연|약|총|최고|최저|최대|최장|매달|매월|오전|오후)$")
GLUE_UNIT = re.compile(r"(원|세대|채|명|건|호|대\s*1|평|층|개|곳|년|월|일)")
GLUE_NUM = re.compile(r"[\d만억천]$|^(한|두|세|네|다섯|여섯|일곱|여덟|아홉|열|스무)$")


def glued(prev, nxt):
    """두 단어 사이에서 절대 줄을 바꾸거나 자막을 끊지 않는 자리 (2026-11-14 사용자 결정 "월 / 56만원 줄바꿈은 무조건 붙여"):
    '월'·'연'·'약'·'최고' 같은 말 + 금액·숫자 ("월 56만원", "약 40퍼센트"), 숫자 + 단위 ("27 채", "아홉 세대")."""
    if re.search(r"\d월$", prev) and re.match(r"\d+일", nxt):   # 날짜 '11월 16일'
        return True
    if re.search(r"\d(억|만|천|시|에서)$", prev) and re.match(r"\d", nxt):   # '1억 2,400만', '46만 5,330원', '4시 10분', '30에서 40퍼센트' (2026-12-27)
        return True
    if re.search(r"\d개$", prev) and re.match(r"(구|시|군|동|단지|동네|지역)(에|를|가|에서|로|의|를)?$", nxt):   # '18개 구에서'
        return True
    if prev in ("안", "못", "꼭", "더", "딱", "새", "단") and nxt:   # '안 / 돌아왔습니다'처럼 끊지 않음 (2026-12-24)
        return True
    if GLUE_PREFIX.match(prev) and re.match(r"[\d한두세네다섯여섯일곱여덟아홉열스무]", nxt):
        return True
    return bool(GLUE_UNIT.match(nxt) and GLUE_NUM.search(prev))


# 뒤에 오는 말을 꾸미는 말 — 여기서 끊으면 '…빌려주는 / 임대'처럼 말이 잘린다 (2026-12-27)
MODIFIER = re.compile(r"(?:하|있|없|되|주|놓|짓|받|내|사|오|나|뽑|남|드)는$|(?:같|많|작|높|낮|넓|좋|받|남)은$|(?:[가-힣]인|[가-힣]한|할|될|던|큰|싼|이하|이상|의)$")
CAP_MAX = 30     # 자막 한 덩이(두 줄) 최대 글자 수


def cut_cost(prev, nxt):
    """두 단어 사이에서 끊을 때 어색한 정도 — 낮을수록 끊기 좋은 자리. 자막 덩이와 두 줄 나누기에 같이 쓴다."""
    if glued(prev, nxt):
        return 1000
    if SPLIT_PUNCT.search(prev):
        return -4.5
    if MODIFIER.search(prev):
        return 3
    return -1.5 if SPLIT_GOOD.search(prev) else 0


def cap_chunks(words, maxw=8):
    """숨 한 번에 읽는 말이 길 때 자막 덩이로 나눈다. 글자 수가 찰 때마다 자르지 않고, 덩이 수가 가장 적으면서
    말이 자연스럽게 끊기는 자리를 전체에서 고른다 (2026-12-27: '월 46만 / 5,330원이래요'로 잘리던 문제)."""
    size = lambda a, b: sum(len(w) for w in words[a:b]) + b - a - 1
    n = len(words)
    if size(0, n) <= 26 and n <= maxw or n < 2:
        return [words]
    best = [(0.0, 0)] + [(1e9, 0)] * n                 # best[b] = (0~b를 나눈 최소 비용, 마지막 덩이 시작)
    for b in range(1, n + 1):
        for a in range(b):
            ln = size(a, b)
            c = best[a][0] + 12 + max(0, ln - CAP_MAX) * 50 + max(0, ln - 26) * 1.5 + max(0, 8 - ln) * 1.5 + abs(ln - 18) * .2
            if a:
                c += 2 * cut_cost(words[a - 1], words[a])
            if c < best[b][0]:
                best[b] = (c, a)
    out, b = [], n
    while b:
        a = best[b][1]
        out.insert(0, words[a:b])
        b = a
    return out


def own_caps(text, caps):
    """원고가 직접 정한 자막 나누기(caps: ["첫 덩이", "둘째 덩이", …]) 검사. 반환: (단어 묶음 또는 None, 문제).
    글자가 대본과 다르거나, 두 줄을 넘거나, 금액 중간에서 끊으면 쓰지 않는다."""
    words, norm = str(text or "").split(), lambda t: re.sub(r"[\s,，]", "", str(t))
    groups, i = [], 0
    for c in caps:
        got = []
        while i < len(words) and len(norm("".join(got))) < len(norm(c)):
            got.append(words[i]); i += 1
        if not got or norm("".join(got)) != norm(c):
            return None, f"'{c}'가 대본과 다름"
        if len(shown(" ".join(got))) > CAP_MAX:
            return None, f"'{c}'가 {CAP_MAX}자를 넘음"
        if groups and glued(groups[-1][-1], got[0]):
            return None, f"'{groups[-1][-1]} / {got[0]}'는 붙여야 함"
        groups.append(got)
    if i < len(words):
        return None, f"'{' '.join(words[i:])}'가 빠짐"
    return groups, ""


def shown(text):
    """화면에 보이는 자막: 대본의 쉼표는 목소리가 숨 쉬는 표시일 뿐이라 지운다 (2026-12-25 사용자 지적). 9,500만 같은 숫자 쉼표는 남긴다."""
    return re.sub(r"\s*,(?!\d)", "", str(text))


def line_break(words, one_line=15):
    """자막 두 줄 나누기 (2026-11-05 사용자 결정 — 모든 자막): 한 줄에 다 들어가면 그대로,
    넘치면 두 줄 길이가 비슷하면서 말이 끊기는 자리(쉼표·조사 뒤)에서 나눈다. 반환: 둘째 줄이 시작하는 단어 번호 또는 None."""
    lens = [len(w) for w in words]
    total = sum(lens) + len(words) - 1
    if total <= one_line or len(words) < 2:
        return None
    best, bk = None, None
    for k in range(1, len(words)):
        left = sum(lens[:k]) + k - 1
        right = total - left - 1
        cost = (abs(left - right) + cut_cost(words[k - 1], words[k])      # '월 56만원'·숫자와 단위는 무조건 한 줄에
                + (6 if min(left, right) <= 3 else 0) + (4 if max(left, right) > 17 else 0))
        if best is None or cost < best:
            best, bk = cost, k
    return bk if best < 900 else None                  # 나눌 자리가 모두 붙여야 하는 자리면 한 줄로


def phrases_of(text, t0, dur, spans=None, end=None, maxw=8, caps=None):
    """내레이션을 숨 단위 구절로 나누고 각 구절이 화면에 머무는 시간 [(a, b, [(단어, 켜지는 시각)…])].
    caps = 원고가 직접 정한 나누기 (own_caps 검사를 통과할 때만)."""
    words = str(text or "").split()
    if not words:
        return []
    times = word_times(words, t0, dur, spans)
    groups = None
    if caps:
        groups, why = own_caps(text, caps)
        if why:
            WARN.append(f"자막 나누기(caps) 안 씀: {why} → 자동으로 나눔")
    if not groups:
        groups, cur = [], []
        for w in words:
            cur.append(w)
            if BREATH_END.search(w):
                groups += cap_chunks(cur, maxw); cur = []
        if cur:
            groups += cap_chunks(cur, maxw)
    it = iter(zip(words, times))
    out = [[next(it) for _ in g] for g in groups]
    res = []
    for k, ph in enumerate(out):
        a = ph[0][1]
        b = out[k + 1][0][1] if k + 1 < len(out) else (end if end else t0 + dur + 0.6)
        res.append((a, b, ph))
    return res


CLIPS = []      # 움직이는 컷(place3d 등 mp4) — 렌더할 때 프레임으로 풀어 시각에 맞춰 끼운다 (2026-12-26)


def clip_id(path):
    if not path or engine() == "pil" or not (ROOT / path).exists():
        return None                 # 크롬 없는 세션은 멈춘 그림(img)으로
    if path not in CLIPS:
        CLIPS.append(path)
    return CLIPS.index(path)


CLIP_JS = """async (t)=>{for(const el of document.querySelectorAll('.clip')){if(el.style.visibility!=='visible')continue;
 const a=+el.dataset.a,b=+el.dataset.b,n=CLIP_N[+el.dataset.clip],sp=Math.min(1,(n/30)/Math.max(.1,b-a));
 const k=Math.max(0,Math.min(n-1,Math.floor((t-a)*30*sp))),u=`http://clip.local/${el.dataset.clip}/${k}.jpg`;
 if(el.dataset.u!==u){el.dataset.u=u;el.src=u;await el.decode();}}}"""


def story_html(sc, th, start, end, first_shot=None):
    """이야기형 장면 (2026-11-05 사용자 결정 — 분양통식): 한 구절 = 한 컷.
    풀화면 사진이 구절마다 끊겨 바뀌고(앞으로 걸어 들어가는 움직임), 화면 가운데 작은 자막 상자에 지금 말하는 구절,
    장면 핵심어(word) 하나를 화면 아래쪽에 바닥에 세운 듯 크게. dim=true(질문·반전 순간)는 화면을 어둡게 + 빨간 자막.
    type "end"는 마지막 장면: 배경이 흐려지고 자막만 (첫 컷과 같은 사진이면 다시 보기로 자연스럽게 이어짐)."""
    shots = [x if isinstance(x, dict) else {"img": x} for x in (sc.get("shots") or [])]
    if not shots and sc.get("bg"):
        shots = [{"img": sc["bg"], "pos": sc.get("bg_pos"), "credit": sc.get("bg_credit")}]
    if sc["type"] == "end" and not shots and first_shot:
        shots = [first_shot]
    shots = [x for x in shots if photo_uri(x.get("img")) or WARN.append(f"컷 사진 {x.get('img')} 없음 → 뺌")]
    vs, vd = sc.get("_vs"), sc.get("_vd")
    if vs is None:
        vs, vd = start + 0.1, max(0.8, (end - start) - 0.4)
    phs = phrases_of(sc.get("say"), vs, vd, sc.get("_vspans"), end=end, caps=sc.get("caps"))
    segs = [(start if k == 0 else a, end if k == len(phs) - 1 else b) for k, (a, b, _) in enumerate(phs)] or [(start, end)]
    cuts = []                        # 사진 컷: 구절마다 + 구절이 길면 약 2.2초마다 더 끊음
    for a, b in segs:
        n = max(1, round((b - a) / 2.2))
        cuts += [(a + (b - a) * j / n, a + (b - a) * (j + 1) / n) for j in range(n)]
    if len(shots) == 1 and sc["type"] != "end" and clip_id(shots[0].get("clip")) is not None:
        cuts = [(start, end)]        # 움직이는 컷 하나뿐인 장면은 끊지 않고 이어서
    cutted = [f"{a[-1][0]} / {b[0][0]}" for (_, _, a), (_, _, b) in zip(phs, phs[1:]) if not BREATH_END.search(a[-1][0])]
    if cutted and not sc.get("caps"):
        WARN.append(f"자막 확인: 장면 {sc.get('_i', 0) + 1} 숨 없이 나눈 곳 '{', '.join(cutted)}' — 어색하면 그 장면에 caps로 직접 나눌 것")
    dim = bool(sc.get("dim"))
    dim_k = [k for k, (_, _, ph) in enumerate(phs) if ph[-1][0].rstrip("\"'”’)").endswith("?")] or [0]   # 어둡게: 질문 구절(없으면 첫 구절)만
    blur = sc["type"] == "end"
    back = ""
    if shots:
        pool = [x for x in (sc.get("_pool") or []) if photo_uri(x.get("img"))]
        prev = SHOT_LAST[0]
        if not blur and len(shots) > 1 and shots[0].get("img") == prev:
            shots = shots[1:] + shots[:1]
        for k, (a, b) in enumerate(cuts):
            if blur or k < len(shots):
                sh = shots[k % len(shots)]
            else:   # 컷이 사진보다 많으면 같은 사진을 돌리지 말고, 편 전체에서 덜 쓴 사진(다른 장면 것 포함)을 쓴다
                cand = [x for x in shots + pool if x.get("img") != prev] or shots
                sh = min(cand, key=lambda x: (SHOT_USE.get(x.get("img"), 0), 0 if x in shots else 1))
            if not blur:
                SHOT_USE[sh.get("img")] = SHOT_USE.get(sh.get("img"), 0) + 1
            prev = sh.get("img")
            org, z0, dz = STORY_CUTS[(k + sc.get("_i", 0)) % len(STORY_CUTS)]
            if sh.get("fit") == "contain":   # 평면도는 잘리지 않게 전체가 보이도록
                org, z0, dz = "50% 80%", 1.0, 0.02
            cid = None if blur else clip_id(sh.get("clip"))
            if cid is not None:              # 움직이는 컷: 카메라가 이미 움직이므로 확대하지 않음
                org, z0, dz = "50% 50%", 1.0, 0.0
            cred = sh.get("credit") or ("© NAVER Corp." if str(sh.get("img")).startswith("maps/") else "")
            back += (f'<img class="shot seg{" blurend" if blur else ""}{" clip" if cid is not None else ""}" data-clip="{cid if cid is not None else ""}" data-a="{a:.3f}" data-b="{b:.3f}" data-ss="{start:.3f}" data-o="{org}" data-z="{z0}" data-dz="{dz}" '
                     f'src="{photo_uri(sh.get("img"))}" alt="" style="object-position:{esc(sh.get("pos") or ("center 82%" if sh.get("fit") == "contain" else "center 45%"))}{";object-fit:contain;background:#fff" if sh.get("fit") == "contain" else ""}">'
                     + (f'<div class="scred seg" data-a="{a:.3f}" data-b="{b:.3f}">{esc(cred)}</div>' if cred else ""))
        SHOT_LAST[0] = prev
    else:
        back = f'<div class="blob" style="background:{th["spark"]}"></div>'
    def cap_text(ph):
        ws = [w for w, _ in ph]
        k = line_break(ws)
        if k is None:
            return unit(esc(shown(" ".join(ws))))
        return unit(esc(shown(" ".join(ws[:k])))) + "<br>" + unit(esc(shown(" ".join(ws[k:]))))
    caps = "".join(f'<div class="cap seg{" red" if dim and k in dim_k else ""}" data-a="{(start if k == 0 else a):.3f}" data-b="{(end if k == len(phs) - 1 else b):.3f}">'
                   f'<span>{cap_text(ph)}</span></div>'
                   for k, (a, b, ph) in enumerate(phs))
    dims = "".join(f'<div class="sdim seg" data-a="{segs[k][0]:.3f}" data-b="{segs[k][1]:.3f}"></div>' for k in dim_k if dim and k < len(segs))
    word = ""
    both = bool(sc.get("word") and (sc.get("proof") or {}).get("badge") and (sc.get("proof") or {}).get("at") is not None)   # 핵심어 → 비교 카드로 바뀜
    if sc.get("title") and engine() != "pil":
        both = False                 # 큰 훅 2줄이 이미 있으면 핵심어는 띄우지 않음
    elif sc.get("word") and (not sc.get("proof") or both):
        wat = start + float(sc.get("word_at", 0.15))
        key = re.sub(r"\s", "", str(sc["word"]))
        digits = re.sub(r"\D", "", key)
        NATIVE = [("다섯", "5"), ("여섯", "6"), ("일곱", "7"), ("여덟", "8"), ("아홉", "9"), ("한", "1"), ("두", "2"), ("세", "3"), ("네", "4"), ("열", "10")]
        def dig(w):   # '아홉' → 9 처럼 우리말 수도 숫자로 (핵심어 '9세대' ↔ 대본 '아홉 세대')
            d = re.sub(r"\D", "", w)
            if not d:
                d = next((v for k, v in NATIVE if w.startswith(k) and (len(w) == len(k) or k in ("다섯", "여섯", "일곱", "여덟", "아홉"))), "")
            return d
        for a, b, ph in phs:   # 핵심어는 내레이션이 그 말을 할 때 떨어진다 (숫자가 같거나 글자가 들어 있는 첫 단어)
            hit = next((at for w, at in ph if (digits and dig(w) and (digits in dig(w) or dig(w) in digits))
                        or (not digits and key[:2] in w)), None)
            if hit is not None and "word_at" not in sc:
                wat = max(start + 0.05, hit - 0.1)
                break
        THUD_TIMES.append(wat)
        out = f' data-out="{start + float(sc["proof"]["at"]):.2f}"' if both else ""
        word = f'<div class="sword" data-in="{wat:.2f}"{out}><span>{unit(esc(sc["word"]))}</span></div>'
    if dim:
        HIT_TIMES.extend(segs[k][0] + 0.02 for k in dim_k if k < len(segs))
    proof = proof_html(sc.get("proof"), th, start, end) if sc.get("proof") else ""
    title = ""
    if sc.get("title") and engine() != "pil":   # 첫 프레임부터 보이는 큰 훅 2줄 → 비교 카드가 나오면 물러남 (2026-12-24)
        tout = start + min(float((sc.get("proof") or {}).get("at") or 99), (end - start) * (0.6 if sc.get("proof") else 1))
        title = (f'<div class="stitle seg" data-a="{start:.3f}" data-b="{tout:.3f}">'
                 + "".join(f"<div>{unit(esc(x))}</div>" for x in sc["title"][:2]) + "</div>")
    tail = ('<div class="sdisc">정보 제공 목적 · 신청 전 입주자모집공고 원문 확인</div>' if blur else "")
    cls = "scene story" + (" sdimmed" if dim else "") + (" hasproof" if proof else "") + (" send" if blur else "")
    if not proof and any("photos/place3d/" in str(x.get("img", "") if isinstance(x, dict) else x) for x in sc.get("shots") or []):
        cls += " p3d"
    return f'''
<section class="{cls}" data-dark="1" data-s="{start:.3f}" data-e="{end:.3f}" style="background:#0B0F1A">
  {back}
  <div class="sshade"></div>
  {dims}
  {proof}
  {word}
  {title}
  <div class="scap">{caps}</div>
  {tail}
</section>'''


def scene_html(sc, th, idx, start, end):
    t = sc["type"]
    a = f'data-s="{start:.3f}" data-e="{end:.3f}"'
    if t == "hook":
        chips = "".join(
            f'<span class="chip" '
            f'style="background:{th["chip_bg"] if i == 0 else "transparent"};color:{th["chip_fg"] if i == 0 else th["ink"]};'
            f'border:3px solid {th["outline"]}">{esc(c)}</span>'
            for i, c in enumerate(sc.get("chips", [])))
        lines = ""
        acc = sc.get("accent_line", 2 if sc.get("basis") else None)  # 주비서식(2026-11-02): 그 줄 전체 강조색
        for i, ln in enumerate(sc["lines"]):
            txt = esc(ln)
            if "{n}" in txt:
                txt = txt.replace("{n}", f'<span class="num pulse" data-p="{start + 0.35:.2f}" '
                                          f'style="display:inline-block;color:{th["hl"]}">{esc(sc["count"]["to"])}</span>')
                txt = f'<span style="color:{th["hl"]}">{txt}</span>'
            elif acc and i + 1 == int(acc):
                txt = f'<span style="color:{th["hl"]}">{txt}</span>'
            lines += f'<div class="hline punch" data-p="{start:.2f}">{unit(txt)}</div>'
        src = sc.get("photo") or sc.get("bg")
        uri = photo_uri(src)
        if src and not uri:
            WARN.append(f"사진 {src} 없음 → 사진 없이 만듦")
        if uri:
            bg = th["bg"]
            grad = (f"linear-gradient(180deg,{rgba(bg, .45)} 0%,{rgba(bg, .1)} 22%,{rgba(bg, .2)} 36%,"
                    f"{rgba(bg, .86)} 50%,{bg} 62%,{bg} 100%)")
            is_map = str(src).startswith("maps/")
            credit = sc.get("photo_credit") or sc.get("bg_credit") or ("© NAVER Corp." if is_map else "")
            back = (f'<img class="hph {"zoom" if is_map else "kb"}" data-s="{start:.3f}" data-e="{end:.3f}" src="{uri}" alt="" '
                    f'style="object-position:{esc(sc.get("photo_pos") or sc.get("bg_pos") or "center 40%")}">'
                    f'<div class="hshade" style="background:{grad}"></div>'
                    + (f'<div class="hcredit">{esc(credit)}</div>' if credit else ""))
            cls = "scene hook photo"
        else:
            back = f'<div class="blob" style="background:{th["spark"]}"></div>'
            cls = "scene hook"
        return f'''
<section class="{cls}" data-dark="1" {a} style="background:{th['bg']}">
  {back}
  <div class="chips">{chips}</div>
  {f'<div class="hbasis" style="color:{th["sub"] if not uri else "#FFFFFF"}">{esc(sc["basis"])}</div>' if sc.get("basis") else ''}
  <div class="hlines" style="color:{th['ink'] if th.get('fg') is None else th['fg']}">{lines}</div>
  <div class="hsub in" data-in="{start + 0.25:.2f}" style="color:{th['sub']}">{esc(sc.get('sub'))}</div>
  <div class="char bounce in" data-in="{start + 0.15:.2f}">{char_svg(sc.get('face', '깜짝'))}</div>
</section>'''
    if t == "beat":
        return beat_html(sc, th, start, end)
    if t in ("story", "end"):
        return story_html(sc, th, start, end, sc.get("_first_shot"))
    if t == "points":
        rows = "".join(
            f'<div class="row in" data-in="{start + 0.55 + i * 0.35:.2f}" style="background:{th["tint"]}">'
            f'<div class="rl" style="color:{th["accent"]}">{esc(r[0])}</div>'
            f'<div class="rv">{esc(r[1])}</div></div>'
            for i, r in enumerate(sc["rows"]))
        text = (f'<div class="ptext in" data-in="{start + 0.55 + len(sc["rows"]) * 0.35 + 0.2:.2f}">{esc(sc["text"])}</div>'
                if sc.get("text") else "")
        return f'''
<section class="scene points" {a}>
  <div class="eyebrow in" data-in="{start + 0.1:.2f}" style="color:{th['accent']}">{esc(sc.get('eyebrow'))}</div>
  <div class="ptitle in" data-in="{start + 0.2:.2f}">{unit(esc(sc.get('title')))}</div>
  <div class="rows">{rows}</div>
  {text}
</section>'''
    if t == "plan":
        uri = photo_uri(sc.get("image"))
        if not uri:
            WARN.append(f"평면도 {sc.get('image')} 없음")
        meta = " · ".join(f'<span style="color:{th["accent"]}">{esc(r[0])}</span> {unit(esc(r[1]))}'
                          for r in (sc.get("rows") or [])[:2])
        img = f'<img src="{uri}" alt="">' if uri else ''
        return f'''
<section class="scene points plan" {a}>
  <div class="eyebrow in" data-in="{start + 0.1:.2f}" style="color:{th['accent']}">{esc(sc.get('eyebrow') or '평면도')}</div>
  <div class="ptitle in" data-in="{start + 0.2:.2f}">{unit(esc(sc.get('title')))}</div>
  <div class="planbox in pop" data-in="{start + 0.35:.2f}">{img}</div>
  <div class="pmeta in" data-in="{start + 0.7:.2f}">{meta}</div>
  <div class="pcred">{esc(sc.get('credit') or '이미지: 사업주체 제공 평면도 · 실제와 다를 수 있음')}</div>
</section>'''
    if t == "cta":
        lines = "".join(f'<div class="cline in pop" data-in="{start + 0.25 + i * 0.2:.2f}">{hl(ln, sc.get("highlight"), th["accent"])}</div>'
                        for i, ln in enumerate(sc["lines"]))
        return f'''
<section class="scene cta" {a} style="background:{th['soft']}">
  <div class="cchar bounce in" data-in="{start + 0.05:.2f}">{talk_svg() if sc.get('_voiced') else char_svg('closing')}</div>
  <div class="clines">{lines}</div>
  {f'<div class="cask in" data-in="{start + 0.7:.2f}" style="color:{th["accent"]}">{esc(sc["ask"])}</div>' if sc.get("ask") else ""}
  <div class="btns in" data-in="{start + 0.9:.2f}">
    <span class="btn" style="background:{th['btn']}">팔로우하고 알림 받기</span>
  </div>
  <div class="disc in" data-in="{start + 1.1:.2f}">정보 제공 목적이며 투자 권유가 아닙니다.<br>신청 전 입주자모집공고 원문을 꼭 확인하세요.</div>
</section>'''
    raise ValueError(f"알 수 없는 장면: {t}")


CSS = """
*{margin:0;padding:0;box-sizing:border-box}
html,body{word-break:keep-all;width:1080px;height:1920px;overflow:hidden;background:#fff;font-family:'Pretendard',sans-serif;color:#0F1E3D}
.scene{position:absolute;inset:0;opacity:0;padding:440px 84px 520px;display:flex;flex-direction:column;overflow:hidden}
.brand{position:absolute;left:84px;top:300px;display:flex;align-items:center;gap:12px;font-weight:900;font-size:34px;z-index:5}
.bar{position:absolute;left:84px;right:84px;top:370px;height:8px;border-radius:4px;background:rgba(15,30,61,.12);z-index:5;overflow:hidden}
.bar i{display:block;height:100%;width:0}
.hook{justify-content:center;padding-bottom:560px}
.blob{position:absolute;width:900px;height:900px;border-radius:50%;right:-380px;top:180px;opacity:.13}
.chips{display:flex;gap:16px;margin-bottom:40px}
.chip{font-weight:900;font-size:40px;padding:10px 26px;border-radius:14px}
.hlines{font-family:'Pretendard Display';font-size:190px;line-height:1.08;letter-spacing:-2px}
.hline{white-space:nowrap}
.hbasis{font-size:44px;font-weight:700;line-height:1.35;margin:-12px 0 28px;word-break:keep-all;position:relative;max-width:850px}
.hook.photo .hbasis{text-shadow:0 2px 12px rgba(0,0,0,.45)}
.hsub{font-size:52px;font-weight:700;margin-top:44px;line-height:1.4;white-space:pre-line}
.char{position:absolute;right:170px;bottom:420px;width:320px;height:320px}
.unit{font-family:'Pretendard',sans-serif;font-weight:900;font-size:.82em;letter-spacing:0}
.hph{position:absolute;left:0;top:0;width:1080px;height:1250px;object-fit:cover;transform-origin:center 40%}
.hshade{position:absolute;inset:0}
.hcredit{position:absolute;right:84px;top:400px;font-size:26px;font-weight:500;color:rgba(255,255,255,.85);
 text-shadow:0 1px 6px rgba(0,0,0,.6);max-width:760px;text-align:right}
.hook.photo{justify-content:flex-end}
.hook.photo .char{display:none}
.hook.photo .chips,.hook.photo .hlines,.hook.photo .hsub{position:relative}
.hook.photo .hlines{font-size:170px;text-shadow:0 4px 24px rgba(0,0,0,.25)}
.points{justify-content:center}
.planbox{flex-shrink:0;height:640px;border-radius:32px;border:3px solid #E3E7ED;background:#fff;display:flex;align-items:center;justify-content:center;padding:24px;margin-bottom:24px;overflow:hidden}
.plan .ptitle{font-size:92px;margin-bottom:24px}
.pmeta{font-size:42px;font-weight:800;line-height:1.35}
.planbox img{max-width:100%;max-height:100%;object-fit:contain}
.pcred{font-size:26px;color:#5B6472;margin-top:18px}
.voiced .plan .planbox{height:520px}
.voiced .plan .ptitle{font-size:88px}
.eyebrow{font-size:50px;font-weight:900;margin-bottom:18px}
.ptitle{white-space:pre-line;font-family:'Pretendard Display';font-size:124px;line-height:1.12;margin-bottom:56px;letter-spacing:-1px}
.rows{display:flex;flex-direction:column;gap:26px}
.row{border-radius:32px;padding:44px 46px;display:flex;align-items:center;gap:30px}
.rl{flex:0 0 230px;font-size:44px;font-weight:900}
.rv{font-size:58px;font-weight:800;line-height:1.3;white-space:pre-line}
.ptext{white-space:pre-line;margin-top:48px;font-size:46px;font-weight:600;color:#5B6472;line-height:1.45}
.cta{align-items:center;justify-content:center;text-align:center;padding-top:420px;padding-bottom:460px}
.cchar{width:380px;height:380px;margin-bottom:30px}
.cline{font-family:'Pretendard Display';font-size:100px;line-height:1.15}
.btns{margin-top:56px}
.btn{display:inline-block;color:#fff;font-weight:900;font-size:46px;padding:26px 54px;border-radius:999px}
.disc{margin-top:48px;font-size:30px;color:#5B6472;line-height:1.5}
.in{opacity:0}
.narrator{position:absolute;left:60px;bottom:430px;width:210px;height:210px;z-index:6;opacity:0}
.voiced .hook .char{display:none}
.voiced .hook{padding-bottom:640px}
.voiced .points{padding-bottom:660px}
.voiced .ptitle{font-size:108px;margin-bottom:36px}
.voiced .rows{gap:20px}
.voiced .row{padding:32px 40px}
.voiced .rv{font-size:52px}
.voiced .ptext{font-size:42px;margin-top:32px}
.beat{padding:0}
.bgimg{position:absolute;left:0;top:0;width:1080px;height:1920px;object-fit:cover;transform-origin:center 45%}
.bgshade{position:absolute;inset:0;background:linear-gradient(180deg,rgba(8,14,30,.55) 0%,rgba(8,14,30,.05) 17%,rgba(8,14,30,.08) 27%,rgba(8,14,30,.78) 39%,rgba(8,14,30,.92) 50%,rgba(8,14,30,.95) 100%)}
.bgimg.zoom{height:1300px;transform-origin:center center}
.bbody{position:absolute;left:84px;right:84px;bottom:670px;display:flex;flex-direction:column;align-items:flex-start}
.bchip{font-weight:900;font-size:44px;padding:10px 28px;border-radius:14px;margin-bottom:26px}
.big{font-family:'Pretendard Display';font-size:176px;line-height:1.05;letter-spacing:-2px;white-space:pre;transform-origin:left center}
.onbg .big{text-shadow:0 6px 30px rgba(0,0,0,.45)}
.bsub{font-size:50px;font-weight:800;margin-top:18px;opacity:.9;white-space:pre-line;line-height:1.3}
.say{margin-top:44px;font-size:54px;font-weight:800;line-height:1.42;max-width:912px}
.say .w{opacity:.32;transition:none}
.say .w.on{opacity:1}
.say .wn.on{color:var(--hl)}
.cask{margin-top:34px;font-size:54px;font-weight:900}
.voiced .beat .bbody{bottom:680px}
/* ── 템포형 (tempo: fast, 2026-11-03) ── */
.tbar{position:absolute;left:54px;right:54px;top:300px;z-index:8;background:rgba(10,12,20,.86);border-radius:22px;
 padding:16px 26px;font-family:'Pretendard Display';font-size:62px;line-height:1.12;color:#fff;text-align:center;letter-spacing:-1px}
.tbl{white-space:nowrap;overflow:hidden}
.tb .brand,.tb .bar{top:-200px}
.tb .hook{padding-top:560px}
.tb .hcredit{top:470px}
.fast .beat .bbody{bottom:440px}
.fast .say.fast{margin-top:30px;min-height:190px;max-width:912px}
.say.fast .ph{display:none;font-size:66px;font-weight:900;line-height:1.3;text-shadow:0 3px 14px rgba(0,0,0,.55)}
.say.fast .ph.on{display:block}
.say.fast .w{opacity:.45}
.say.fast .w.on{opacity:1}
.fast .big{font-size:186px}
.pf{position:absolute;left:70px;right:70px;top:500px;z-index:4;border-radius:30px;padding:30px 34px;box-shadow:0 18px 50px rgba(0,0,0,.45)}
.pf.cmp{background:rgba(10,14,28,.92);color:#fff}
.pfhead{font-size:40px;font-weight:900;margin-bottom:20px;opacity:.9}
.pfrow{display:grid;grid-template-columns:1fr;gap:6px;margin-bottom:18px}
.pfl{font-size:36px;font-weight:700;opacity:.85}
.pfbar{height:44px;border-radius:12px;background:rgba(255,255,255,.1);overflow:hidden}
.pfbar i{display:block;height:100%;width:0;border-radius:12px}
.pfv{font-family:'Pretendard Display';font-size:64px;line-height:1.05}
.pfsrc{font-size:26px;font-weight:500;opacity:.7;margin-top:10px}
.pf.doc{background:#FFFDF6;color:#1B2230;border:2px solid #E6DFC8}
.pfdochead{font-size:38px;font-weight:900;margin-bottom:16px;display:flex;align-items:center;gap:14px}
.pfdoctag{font-size:28px;font-weight:900;color:#fff;background:#1B2230;border-radius:10px;padding:6px 14px}
.pfln{position:relative;font-size:46px;font-weight:800;line-height:1.5;padding:2px 6px}
.pfln .hlbg{position:absolute;left:0;top:18%;height:64%;width:0;border-radius:8px;z-index:0}
.pfln .tx{position:relative;z-index:1}
.pf.doc .pfsrc{color:#5B6472;opacity:1}
.pf.img{background:#fff;color:#1B2230;padding:20px}
.pfimg{height:470px;display:flex;align-items:center;justify-content:center;overflow:hidden;border-radius:18px;background:#F3F5F8}
.pfimg img{max-width:100%;max-height:100%;object-fit:contain}
.pf.img .pfsrc{color:#5B6472;opacity:1}
.fast .narrator{left:auto;right:60px;bottom:auto;top:470px;width:170px;height:170px}
.tb .narrator{top:520px}
/* ── 이야기형 (style: story, 2026-11-05 — 분양통식: 한 구절 = 한 컷, 핵심어 하나, 가운데 작은 자막) ── */
.story{padding:0;background:#0B0F1A}
.shot{position:absolute;left:0;top:0;width:1080px;height:1920px;object-fit:cover;visibility:hidden}
.sshade{position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,.35) 0%,rgba(0,0,0,0) 22%,rgba(0,0,0,0) 55%,rgba(0,0,0,.45) 100%)}
.sdim{position:absolute;inset:0;background:rgba(0,0,0,.62);visibility:hidden}
.scred{position:absolute;right:60px;top:330px;font-size:24px;font-weight:600;color:#fff;background:rgba(0,0,0,.45);padding:4px 12px;border-radius:8px;max-width:700px;text-align:right;visibility:hidden}
.scap{position:absolute;left:60px;right:60px;top:860px;text-align:center}  /* 2026-11-10: 영상 가로 가운데 (좋아요 버튼 피하던 오른쪽 여백 제거) */
.cap{visibility:hidden;position:absolute;left:0;right:0;top:0}
.cap>span{display:inline-block;background:rgba(0,0,0,.62);color:#fff;font-size:52px;font-weight:800;line-height:1.32;padding:12px 26px;border-radius:14px;max-width:870px}
.cap .unit{background:none;padding:0;border-radius:0;font-size:1em;display:inline}
.cap.red>span{color:#FF4A3D;background:rgba(0,0,0,.82)}
.sword{position:absolute;left:30px;right:30px;top:1080px;text-align:center;perspective:1100px;opacity:0}
.sword span{display:inline-block;font-family:'Pretendard Display';font-size:240px;line-height:1;color:#fff;letter-spacing:-4px;white-space:nowrap;
 transform:rotateX(26deg);transform-origin:center bottom;
 text-shadow:0 3px 0 #d9dde3,0 6px 0 #c3c8cf,0 9px 0 #aeb4bd,0 12px 0 #99a0aa,0 22px 26px rgba(0,0,0,.55)}
.story .pf{top:330px;left:60px;right:60px}
.story .pfimg{height:470px}
.story.p3d .scap{top:1330px}  /* 2026-12-26: 3D 동네 화면은 가운데에 단지·역 이름이 있어 자막을 아래로 */
.story.p3d .scred{font-size:22px;max-width:760px;white-space:nowrap}
.story.hasproof .scap{top:960px}  /* 2026-11-16: 증거 카드(330~약 890px)와 자막이 겹쳐 카드 있는 장면만 자막을 카드 아래로 */
.pf.facts{background:#fff;color:#0F1E3D;padding:34px 40px}
.ffhead{font-size:44px;font-weight:900;margin-bottom:14px}
.ffrow{display:flex;justify-content:space-between;align-items:baseline;gap:24px;padding:15px 0;border-top:3px solid #EEF1F5}
.ffl{font-size:40px;font-weight:700;color:#5B6472;white-space:nowrap}
.ffv{font-family:'Pretendard Display';font-size:62px;line-height:1.12;text-align:right;white-space:nowrap}
.facts.big .ffl{font-size:46px}  /* 2026-12-26: 접수일·월세·보증금만 있는 카드는 더 크게 */
.ffrow.step{justify-content:flex-start;gap:26px;align-items:center}
.ffrow.step .ffl{background:#FF5233;color:#fff;width:58px;height:58px;line-height:58px;border-radius:50%;text-align:center;font-weight:900;font-size:36px;flex:none}
.ffrow.step .ffv{text-align:left}
.facts .pfsrc{color:#5B6472;opacity:1}
.fffollow{margin:18px -40px -34px;padding:22px 40px;background:#FF5233;color:#fff;font-size:42px;font-weight:900;text-align:center;border-radius:0 0 30px 30px}
.pf.bigcmp{background:rgba(10,14,28,.93);color:#fff;padding:34px 38px}
.bcbadge{font-family:'Pretendard Display';font-size:84px;line-height:1.1;color:#FFE14D;margin-bottom:22px;white-space:nowrap}
.bcl{font-size:38px;font-weight:700;opacity:.92;margin-bottom:8px}
.bcrow{margin-bottom:20px}
.bcbar{position:relative;height:92px;border-radius:16px;background:rgba(255,255,255,.12);overflow:hidden}
.bcbar i{position:absolute;left:0;top:0;height:100%;width:0;border-radius:16px;background:#8E98A8}
.bcrow.me .bcbar i{background:#19C37D}
.bcbar b{position:absolute;left:24px;top:0;line-height:92px;font-family:'Pretendard Display';font-size:62px;white-space:nowrap}
.stitle{position:absolute;left:0;right:0;top:300px;padding:70px 40px 60px;visibility:hidden;text-align:center;z-index:3;font-family:'Pretendard Display';font-size:124px;line-height:1.16;letter-spacing:-3px;color:#fff;text-shadow:0 4px 18px rgba(0,0,0,.55);background:linear-gradient(180deg,rgba(10,14,28,0),rgba(10,14,28,.82) 16%,rgba(10,14,28,.82) 84%,rgba(10,14,28,0))}
.stitle div{white-space:nowrap}
.stitle div:nth-child(2){color:#FFE14D}
.story-mode .brand{top:270px}
.story-mode .scred{top:276px}
.story .pf.bigcmp,.story .pf.facts{top:340px}
.sdisc{position:absolute;left:0;right:0;top:1420px;text-align:center;font-size:26px;color:rgba(255,255,255,.75)}
.story-mode .bar{display:none}
.story-mode .brand{font-size:30px}
.story-mode .narrator{display:none}
"""

JS = """
const ease=x=>1-Math.pow(1-x,3);
const back=x=>{const c=1.70158,c3=c+1;return 1+c3*Math.pow(x-1,3)+c*Math.pow(x-1,2)};
const cl=x=>Math.max(0,Math.min(1,x));
const TOTAL=__TOTAL__;
function fmt(n){return Math.round(n).toLocaleString('ko-KR')}
window.renderAt=function(t){
  document.querySelectorAll('.scene').forEach(s=>{
    const a=+s.dataset.s,e=+s.dataset.e;
    if(s.classList.contains('story')){const on=t>=a&&(t<e||e>=TOTAL-0.01);s.style.opacity=on?1:0;s.style.visibility=on?'visible':'hidden';s.style.transform='none';return;}
    const o=(a<=0.001?1:cl((t-a)/0.3))*(e>=TOTAL-0.01?1:cl((e-t)/0.3));
    s.style.opacity=o; s.style.visibility=o>0?'visible':'hidden';
    const z=1+0.03*cl((t-a)/(e-a)); s.style.transform='scale('+z+')';
  });
  document.querySelectorAll('.in').forEach(el=>{
    const p=cl((t-(+el.dataset.in))/0.45);
    const k=el.classList.contains('pop')?back(p):ease(p);
    const out=el.dataset.out?cl((t-(+el.dataset.out))/0.25):0;
    el.style.opacity=ease(p)*(1-out);
    if(el.dataset.out){el.style.display=out>=1?'none':'';}
    el.style.transform=el.classList.contains('pop')?'translateY('+((1-k)*80)+'px) scale('+(0.85+0.15*k)+')':'translateY('+((1-k)*60)+'px)';
  });
  document.querySelectorAll('.kb').forEach(el=>{
    const a=+el.dataset.s,e=+el.dataset.e; el.style.transform='scale('+(1.0+0.10*cl((t-a)/(e-a)))+')';
  });
  document.querySelectorAll('.zoom').forEach(el=>{
    const a=+el.dataset.s,e=+el.dataset.e; el.style.transform='scale('+(1.0+0.55*ease(cl((t-a)/(e-a))))+')';
  });
  document.querySelectorAll('.pan').forEach(el=>{
    const a=+el.dataset.s,e=+el.dataset.e,p=cl((t-a)/(e-a));
    el.style.transform='scale('+(1.14+0.06*p)+') translateX('+((p-0.5)*-5)+'%)';
  });
  document.querySelectorAll('.say .w').forEach(el=>{el.classList.toggle('on', t>=+el.dataset.w)});
  document.querySelectorAll('.say.fast .ph').forEach(el=>{el.classList.toggle('on', t>=+el.dataset.a-0.05 && t<+el.dataset.b-0.05)});
  document.querySelectorAll('.say.fast').forEach(sy=>{ if(![...sy.children].some(c=>c.classList.contains('on'))&&sy.children.length){
    const ch=[...sy.children]; const first=ch[0]; if(t<+first.dataset.a) first.classList.add('on'); else ch[ch.length-1].classList.add('on'); }});
  const CUTS=[[1.12,'50% 45%',0],[1.38,'30% 40%',-2],[1.26,'70% 55%',2],[1.55,'50% 35%',0],[1.2,'40% 60%',-1.5]];
  document.querySelectorAll('.cuts').forEach(el=>{
    const a=+el.dataset.s,e=+el.dataset.e,n=Math.max(1,Math.floor((e-a)/1.8)),seg=(e-a)/n;
    const k=Math.max(0,Math.min(n-1,Math.floor((t-a)/seg))),q=cl((t-a-k*seg)/seg),c=CUTS[k%CUTS.length];
    el.style.transformOrigin=c[1]; el.style.transform='scale('+(c[0]+0.05*q)+') translateX('+(c[2]*q)+'%)';
  });
  document.querySelectorAll('.seg').forEach(el=>{const a=+el.dataset.a,b=+el.dataset.b; el.style.visibility=(t>=a-0.001&&t<b)?'visible':'hidden';});
  document.querySelectorAll('.shot').forEach(el=>{const a=+el.dataset.a,b=+el.dataset.b,p=cl((t-a)/Math.max(0.5,b-a));
    el.style.transformOrigin=el.dataset.o; el.style.transform='scale('+((+el.dataset.z)+(+el.dataset.dz)*ease(p))+') translateY('+(-1.2*p)+'%)';
    if(el.classList.contains('blurend')){const q=cl((t-(+el.dataset.ss))/0.7); el.style.filter='blur('+(16*q)+'px) brightness('+(1-0.35*q)+')';}});
  document.querySelectorAll('.sword').forEach(el=>{const q=cl((t-(+el.dataset.in))/0.28);
    el.style.opacity=(q>0&&!(el.dataset.out&&t>=+el.dataset.out))?1:0; el.firstElementChild.style.transform='rotateX(26deg) scale('+(1.6-0.6*back(q))+')';});
  document.querySelectorAll('.grow').forEach(el=>{el.style.width=(+el.dataset.w*ease(cl((t-(+el.dataset.g))/0.7)))+'%'});
  document.querySelectorAll('.pfln.mk .hlbg').forEach(el=>{el.style.width=(100*ease(cl((t-(+el.dataset.g))/0.5)))+'%'});
  document.querySelectorAll('.punch').forEach(el=>{
    const k=ease(cl((t-(+el.dataset.p))/0.25)); el.style.transform='scale('+(1.05-0.05*k)+')'; el.style.transformOrigin='left center';
  });
  document.querySelectorAll('.pulse').forEach(el=>{
    const q=cl((t-(+el.dataset.p))/0.45); el.style.transform='scale('+(1+0.18*Math.sin(Math.PI*q))+')';
  });
  document.querySelectorAll('.bounce').forEach(el=>{
    const p=cl((t-(+el.dataset.in))/0.45);
    if(p>=1){el.style.transform='translateY('+(Math.sin((t-(+el.dataset.in))*4)*12)+'px) rotate('+(Math.sin((t-(+el.dataset.in))*2.6)*4)+'deg)';}
  });
  document.querySelectorAll('[data-count]').forEach(el=>{
    const p=cl((t-(+el.dataset.cs))/(+el.dataset.cd));
    el.textContent=fmt((+el.dataset.count)*ease(p));
  });
  let dark=false;document.querySelectorAll('.scene').forEach(s=>{if(s.dataset.dark&&t>=+s.dataset.s&&t<+s.dataset.e-0.15)dark=true});
  document.querySelector('.brand').style.color=dark?'#FFFFFF':'#0F1E3D';
  document.querySelector('.bar').style.background=dark?'rgba(255,255,255,.2)':'rgba(15,30,61,.12)';
  document.querySelector('.bar i').style.width=(100*cl(t/TOTAL))+'%';
  const nar=document.querySelector('.narrator');
  if(nar){
    const ctaS=+(document.querySelector('.cta')||{dataset:{s:1e9}}).dataset.s;
    let pfOn=0; document.querySelectorAll('.pf').forEach(p=>{const sc=p.closest('.scene'); if(t>=+p.dataset.in-0.2&&t<+sc.dataset.e) pfOn=1;});
    nar.style.opacity=cl((t-0.4)/0.4)*cl((ctaS-t)/0.3)*(1-pfOn);
    nar.style.transform='translateY('+(Math.sin(t*3.2)*8)+'px) rotate('+(Math.sin(t*2.1)*3)+'deg)';
    nar.querySelectorAll('rect,circle,path,ellipse:not(.eye):not(.mouth)').forEach(x=>{
      if(x.getAttribute('fill')!=='#FF5233'&&!x.getAttribute('fill')?.startsWith('#FFB4')){
        if(x.getAttribute('fill')&&x.getAttribute('fill')!=='none')x.setAttribute('fill',dark?'#FFFFFF':'#0F1E3D');
        if(x.getAttribute('stroke'))x.setAttribute('stroke',dark?'#FFFFFF':'#0F1E3D');}});
  }
  const v=MOUTH.length?(MOUTH[Math.min(MOUTH.length-1,Math.round(t*30))]||0):0;
  document.querySelectorAll('.mouth').forEach(m=>{m.setAttribute('ry',(2.5+12*v).toFixed(2));m.setAttribute('rx',(9+4*v).toFixed(2))});
  const blink=(t%3.7)<0.12;
  document.querySelectorAll('.eye').forEach(e=>e.setAttribute('ry',blink?'1':'7'));
};
"""


LEAD, TAIL = 0.35, 0.5   # (음성 없을 때) 장면 시작 후 말하기까지, 말 끝난 뒤 다음 장면까지 (초)
FIRST_LEAD = 0.05        # 첫 장면(훅)은 바로 말하기 시작 — 1초 안에 훅이 들리게
# 2026-11-03 사용자 "대사가 쉬는 부분이 많다": 음성 앞뒤 무음을 잘라 붙이고, 장면 사이 숨은 0.12+0.25초만.
V_LEAD, V_TAIL, V_LAST_TAIL = 0.12, 0.25, 1.1


def lead(i):
    return FIRST_LEAD if i == 0 else V_LEAD


def speech_spans(path, min_pause=0.15, noise="-38dB"):
    """음성 파일에서 말소리 구간들 [(시작, 끝)…] (앞뒤 무음 제외, 문장 안 쉼으로 나뉨)."""
    total = audio_len(path)
    log = subprocess.run(["ffmpeg", "-v", "info", "-i", str(path), "-af", f"silencedetect=n={noise}:d={min_pause}",
                          "-f", "null", "-"], capture_output=True, text=True).stderr
    sil, s0 = [], None
    for line in log.splitlines():
        m = re.search(r"silence_start: ([\d.]+)", line)
        if m:
            s0 = float(m.group(1))
        m = re.search(r"silence_end: ([\d.]+)", line)
        if m and s0 is not None:
            sil.append((s0, float(m.group(1)))); s0 = None
    if s0 is not None:
        sil.append((s0, total))
    spans, pos = [], 0.0
    for a, b in sil:
        if a - pos > 0.05:
            spans.append((pos, a))
        pos = b
    if total - pos > 0.05:
        spans.append((pos, total))
    # 0.12초 미만 조각은 말이 아니라 잡음(숨·끝 잡음) — 옆 구간에 붙임 (2026-11-05 자막이 끝 잡음에 맞춰지던 문제)
    clean = []
    for a, b in spans:
        if b - a < 0.12:
            if clean and a - clean[-1][1] < 0.35:
                clean[-1] = (clean[-1][0], b)
            continue
        clean.append((a, b))
    return clean or spans


def breath_marks(text):
    """대본에서 숨 쉬는 곳(쉼표·문장 끝) 수 = 기대하는 말소리 구간 수 - 1."""
    words = str(text or "").split()
    n = sum(1 for w in words[:-1] if BREATH_END.search(w))
    return n + 1 if words else 0


def audio_len(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def _speed(f, speed, tmp):
    if f and f.exists() and abs(speed - 1.0) > 0.01:   # 말 빠르기 조정 (음높이 유지)
        tmp.mkdir(parents=True, exist_ok=True)
        g = tmp / f.name
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(f), "-filter:a", f"atempo={speed}", str(g)], check=True)
        return g
    return f


def voice_segments(spec):
    """장면별 음성 조각 {file, s0, s1, spans}. spans는 s0 기준 상대 초.
    - voices/<id>/full.mp3가 있으면(2026-11-03, 대본 전체를 한 번에 읽힌 것 — 장면 사이도 말이 이어짐)
      장면 수 - 1개의 가장 긴 쉼을 장면 경계로 써서 잘라 쓴다.
    - 없으면 장면별 01.mp3… 의 앞뒤 무음을 잘라 쓴다."""
    n = len(spec["scenes"])
    v = str(spec.get("voice") or "").split(" ")[0].strip()
    if not v:
        return [None] * n
    d = ROOT / v
    speed = float(spec.get("voice_speed", 1.0))
    tmp = ROOT / "reels" / spec["slug"] / "_voice"
    full = _speed(d / "full.mp3", speed, tmp)
    if full and full.exists() and n > 1:
        sp = speech_spans(full, min_pause=0.12)
        gaps = sorted(range(len(sp) - 1), key=lambda j: sp[j + 1][0] - sp[j][1], reverse=True)[:n - 1]
        if len(sp) >= n and len(gaps) == n - 1:
            cut = sorted(gaps)
            groups, k0 = [], 0
            for g in cut + [len(sp) - 1]:
                groups.append(sp[k0:g + 1]); k0 = g + 1
            out = []
            for grp in groups:
                a, b = grp[0][0], grp[-1][1]
                out.append({"file": full, "s0": max(0.0, a - 0.03), "s1": b + 0.06,
                            "spans": [(x - a, y - a) for x, y in grp]})
            # 2026-11-11: 가장 긴 쉼이 장면 경계가 아닐 때가 있음(지축 B-1 — 질문 장면에 다음 장면 첫 문장이 붙어
            # 자막이 8초 동안 질문만 보임). 장면별 파일(01.mp3…) 말 길이와 견줘 크게 다르면 장면별 파일을 쓴다.
            ref = []
            for i in range(n):
                f = _speed(d / f"{i + 1:02d}.mp3", speed, tmp)
                sp1 = speech_spans(f, min_pause=0.1) if f and f.exists() else []
                ref.append(sp1[-1][1] - sp1[0][0] if sp1 else None)
            bad = [i + 1 for i, (o, r) in enumerate(zip(out, ref))
                   if r and abs((o["s1"] - o["s0"]) - r) > max(0.8, 0.35 * r)]
            if not bad:
                return out
            WARN.append(f"full.mp3 장면 경계가 장면별 음성과 어긋남(장면 {bad}) → 장면별 파일 사용")
        else:
            WARN.append(f"한 번에 읽은 음성(full.mp3)에서 장면 경계 {n - 1}곳을 못 찾음 → 장면별 파일 사용")
    out = []
    for i in range(n):
        f = _speed(d / f"{i + 1:02d}.mp3", speed, tmp)
        if not (f and f.exists()):
            out.append(None)
            continue
        sp = speech_spans(f, min_pause=0.1) or [(0.0, audio_len(f))]   # 짧은 숨(0.1초)도 자막 기준점으로
        a, b = sp[0][0], sp[-1][1]
        out.append({"file": f, "s0": max(0.0, a - 0.03), "s1": b + 0.06, "spans": [(x - a, y - a) for x, y in sp]})
    return out


def timeline(spec):
    """장면별 (시작, 길이, 음성 조각). 음성이 있으면 말 길이에 딱 맞춘다 (빈 시간 없이)."""
    segs = voice_segments(spec)
    voiced = any(segs)
    t, out = 0.0, []
    last = len(spec["scenes"]) - 1
    for i, (sc, g) in enumerate(zip(spec["scenes"], segs)):
        if g:
            d = lead(i) + (g["s1"] - g["s0"]) + (V_LAST_TAIL if i == last else V_TAIL)
        elif voiced:
            d = float(sc.get("dur", 2.5))
        else:
            d = float(sc.get("dur", 5))
        out.append((t, d, g))
        t += d
    return out, t


def envelope(tl, total):
    """음성 크기 → 프레임별 입 벌림(0~1)."""
    import numpy as np
    n = int(round(total * FPS))
    env = np.zeros(n)
    sr, hop = 16000, 16000 // FPS
    for i, (start, _, g) in enumerate(tl):
        if not g:
            continue
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{g['s0']:.3f}", "-to", f"{g['s1']:.3f}", "-i", str(g["file"]),
                              "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"], capture_output=True, check=True).stdout
        a = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768
        k = len(a) // hop
        rms = np.sqrt((a[:k * hop].reshape(k, hop) ** 2).mean(axis=1))
        off = int(round((start + lead(i)) * FPS))
        env[off:off + k] = rms[: max(0, min(k, n - off))]
    if env.max() > 0:
        env = env / (np.percentile(env[env > 0], 90) + 1e-6)
    env = np.clip(env, 0, 1)
    env[env < 0.12] = 0
    sm = env.copy()
    for i in range(1, n):          # 닫힐 때는 천천히
        sm[i] = max(env[i], sm[i - 1] * 0.55)
    return [round(float(x), 3) for x in sm]


def build(spec):
    th = dict(THEMES.get(spec.get("series", "줍줍알람"), THEMES["줍줍알람"]))
    tl, total = timeline(spec)
    voiced = any(f for _, _, f in tl)
    fast = spec.get("tempo") == "fast"
    story = spec.get("style") == "story"
    CUT_TIMES.clear(); POP_TIMES.clear(); THUD_TIMES.clear(); HIT_TIMES.clear(); SHOT_USE.clear(); SHOT_LAST[0] = None
    scenes = []
    story_pool = []
    if story:   # 편 전체 사진 묶음 = 장면 shots + 원고 맨 위 "pool"(④가 더 넣을 수 있는 단지 그림)
        seen = set()
        for x in [y for s in spec["scenes"] for y in (s.get("shots") or [])] + list(spec.get("pool") or []):
            x = x if isinstance(x, dict) else {"img": x}
            if x.get("img") and x["img"] not in seen:
                seen.add(x["img"])
                story_pool.append(x)
    s0 = spec["scenes"][0] if spec["scenes"] else {}
    first_shot = ((s0.get("shots") or [None])[0]) if story else None
    if isinstance(first_shot, str):
        first_shot = {"img": first_shot}
    for i, (sc, (t, d, f)) in enumerate(zip(spec["scenes"], tl)):
        sc = dict(sc, _voiced=voiced, _fast=fast, _i=i, _first_shot=first_shot, _pool=story_pool)
        if (fast or story) and i:
            CUT_TIMES.append(t)
        if sc["type"] == "beat" and not sc.get("bg") and spec.get("bg"):
            sc["bg"] = spec["bg"]                      # 장면에 배경이 없으면 원고 전체 배경(단지 사진·지도)
            sc.setdefault("bg_credit", spec.get("bg_credit"))
        if sc.get("bg") == "none":
            sc["bg"] = None
        if f:                                          # 자막 단어가 켜지는 시간 = 이 장면 음성 구간
            sc["_vs"], sc["_vd"] = t + lead(i), f["s1"] - f["s0"]
            if sc.get("say"):                          # 호흡 검사: 대본의 숨 표시 vs 실제 쉼
                spans, want = list(f["spans"]), breath_marks(sc["say"])
                extra = []
                if len(spans) > want > 0:              # 대본에 없는 쉼이 있으면: 읽는 길이로 봐서 대본 숨 자리에 가장 가까운 쉼들만 남김
                    import itertools
                    words = sc["say"].split()
                    grp_len, cur = [], 0.0
                    for w in words:
                        cur += spoken_len(w)
                        if BREATH_END.search(w):
                            grp_len.append(cur); cur = 0.0
                    if cur:
                        grp_len.append(cur)
                    tot_l = sum(grp_len) or 1
                    want_fr = [sum(grp_len[:k + 1]) / tot_l for k in range(len(grp_len) - 1)]
                    speech = [(b - a) for a, b in spans]
                    tot_t = sum(speech) or 1
                    gap_fr = [sum(speech[:j + 1]) / tot_t for j in range(len(spans) - 1)]
                    best = min(itertools.combinations(range(len(spans) - 1), want - 1),
                               key=lambda c: sum(abs(gap_fr[j] - w) for j, w in zip(c, want_fr))
                               - 0.05 * sum(spans[j + 1][0] - spans[j][1] for j in c))
                    keep, merged, a0 = set(best), [], spans[0][0]
                    for j in range(len(spans)):
                        if j == len(spans) - 1 or j in keep:
                            merged.append((a0, spans[j][1]))
                            if j + 1 < len(spans):
                                a0 = spans[j + 1][0]
                        else:
                            extra.append(spans[j + 1][0] - spans[j][1])
                    spans = merged
                sc["_vspans"] = list(f["spans"])    # 실제 쉼 그대로 → word_times가 단어 경계에 맞춰 정렬 (2026-11-05)
                if len(spans) < want:
                    WARN.append(f"호흡: 장면 {i + 1} 쉼표에서 안 쉼 (대본 숨 {want - 1}곳 / 실제 {len(spans) - 1}곳) "
                                f"→ 자막은 읽는 길이로 맞춤")
                elif extra and max(extra) > 0.25:
                    WARN.append(f"호흡: 장면 {i + 1} 대본에 없는 곳에서 {max(extra):.2f}초 쉼 (③ 대본 쉼표 위치 확인)")
        scenes.append(scene_html(sc, th, i, t, t + d))
    if story and SHOT_USE:   # 2026-11-10 사진 돌려쓰기 점검
        many = sorted(((n, k) for k, n in SHOT_USE.items() if n > 3), reverse=True)
        WARN.append(f"사진: 컷 {sum(SHOT_USE.values())}개 · 서로 다른 사진 {len(SHOT_USE)}장")
        for n, k in many:
            WARN.append(f"사진 반복: {Path(str(k)).name} {n}번 — 단지 그림을 shots·pool에 더 넣을 것")
        mood = {k: n for k, n in SHOT_USE.items() if "photos/mood/" in str(k)}
        if mood:   # 2026-11-13 고덕 편: 외국 붉은 벽돌 건물 분위기 사진이 20프레임 중 8프레임 — 이 단지로 오해됨
            WARN.append(f"분위기 사진: {sum(mood.values())}컷 ({', '.join(Path(str(k)).name for k in mood)}) — "
                        "단지와 상관없는 사진. shots·pool에서 빼고 단지 그림(조감도·평면·배치·지도)으로 바꿔 다시 렌더")
    mouth = envelope(tl, total) if voiced else []
    narrator = f'<div class="narrator">{talk_svg()}</div>' if voiced and not story else ""
    tbar = ""
    if spec.get("title_bar"):   # 템포형: 영상 내내 맨 위에 고정되는 제목 (2026-11-03, 주비서·양집사·베리스식)
        tl_ = str(spec["title_bar"]).split("\n")[:2]
        tbar = ('<div class="tbar">' + "".join(
            '<div class="tbl"' + (' style="color:' + th["hl"] + '"' if k == len(tl_) - 1 and len(tl_) > 1 else "") + f'>{unit(esc(x))}</div>'
            for k, x in enumerate(tl_)) + '</div>')
    if story:
        tbar = ""   # 이야기형은 맨 위 고정 제목 없음 (답을 미리 보여주지 않게)
    body_cls = " ".join(c for c in ("voiced" if voiced else "", "fast" if fast else "", "tb" if tbar else "",
                                    "story-mode" if story else "") if c)
    page = f"""<!doctype html><html><head><meta charset="utf-8"><style>{font_face()}{CSS}</style></head><body class="{body_cls}">
<div class="brand">{BELL.format(s=40, c=th['accent'])}<span>줍줍알람</span></div>
<div class="bar"><i style="background:{th['accent']}"></i></div>
{tbar}
{''.join(scenes)}
{narrator}
<script>const MOUTH={json.dumps(mouth)};{JS.replace('__TOTAL__', f'{total:.3f}')}</script></body></html>"""
    return page, total, tl


FIT_JS = """
() => {
  // 아래 말하는 캐릭터(왼쪽 아래, y≈1270~)·캡션 자리(아래 420px)와 겹치지 않게: 내용 맨 아래가 1250px을 넘으면 글자 크기를 6%씩 줄임 (최대 5번)
  // 훅 자막은 한 줄씩 끊기지 않게: 가장 긴 줄이 폭(912px)에 들어올 때까지 훅 글자 전체를 같이 줄임
  document.querySelectorAll('.hlines').forEach(h => {
    const max = 1080 - 84 * 2;
    let fs = parseFloat(getComputedStyle(h).fontSize), n = 0;
    while ([...h.querySelectorAll('.hline')].some(l => l.scrollWidth > max) && n < 40) { fs *= 0.96; h.style.fontSize = fs + 'px'; n++; }
  });
  const voiced = document.body.classList.contains('voiced');
  const fast = document.body.classList.contains('fast');
  document.querySelectorAll('.tbl').forEach(l => { let n = 0;   // 맨 위 고정 제목은 줄마다 한 줄로
    while (l.scrollWidth > l.clientWidth + 1 && n < 30) { l.style.fontSize = (parseFloat(getComputedStyle(l).fontSize) * 0.95) + 'px'; n++; } });
  document.querySelectorAll('.scene').forEach(s => {
    const LIMIT = (fast && s.classList.contains('beat')) ? 1500 : ((voiced && !s.classList.contains('cta')) ? 1250 : 1480);  // 마무리 장면엔 말하는 캐릭터가 없음
    const vis = s.style.opacity, vv = s.style.visibility;
    s.style.opacity = 1; s.style.visibility = 'visible';
    s.querySelectorAll('.in').forEach(e => { e.dataset.o = e.style.opacity; e.style.opacity = 1; });
    const bottom = () => Math.max(...[...s.children].filter(k => !['blob','char','hph','hshade','hcredit','bgimg','bgshade','pf'].some(c => k.classList.contains(c)))
                                       .map(k => k.getBoundingClientRect().bottom));
    let k = 0;
    // 이야기 장면: 큰 숫자가 한 줄을 넘지 않게, 묶음 맨 위가 상단 가림 영역(420px)에 닿지 않게
    s.querySelectorAll('.big').forEach(b => { let n = 0;
      while (b.scrollWidth > 912 && n < 30) { b.style.fontSize = (parseFloat(getComputedStyle(b).fontSize) * 0.95) + 'px'; n++; } });
    s.querySelectorAll('.stitle div,.bcbadge').forEach(b => { let n = 0;
      while (b.scrollWidth > b.clientWidth + 1 && n < 30) { b.style.fontSize = (parseFloat(getComputedStyle(b).fontSize) * 0.95) + 'px'; n++; } });
    s.querySelectorAll('.sword span').forEach(b => { let n = 0;   // 핵심어는 한 줄로
      while (b.scrollWidth > 1000 && n < 30) { b.style.fontSize = (parseFloat(getComputedStyle(b).fontSize) * 0.95) + 'px'; n++; } });
    const pf = s.querySelector('.pf');
    if (pf) { let n = 0;   // 증거 카드(큰 숫자가 물러난 뒤 자리)가 아래 자막과 겹치면 카드 그림 높이 → 카드 글자 순으로 줄임
      const sy = s.querySelector('.say');
      const top = () => sy ? sy.getBoundingClientRect().top : 1500;
      while (pf.getBoundingClientRect().bottom + 30 > top() && n < 16) {
        const im = pf.querySelector('.pfimg');
        if (im && parseFloat(getComputedStyle(im).height) > 280) im.style.height = (parseFloat(getComputedStyle(im).height) * 0.9) + 'px';
        else pf.querySelectorAll('.pfhead,.pfl,.pfv,.pfln,.pfdochead,.pfsrc').forEach(e => { e.style.fontSize = (parseFloat(getComputedStyle(e).fontSize) * 0.94) + 'px'; });
        n++; }
    }
    s.querySelectorAll('.bbody').forEach(b => { let n = 0;
      while (b.getBoundingClientRect().top < (fast ? 470 : 430) && n < 12) {
        b.querySelectorAll('.big,.say,.bsub').forEach(e => { e.style.fontSize = (parseFloat(getComputedStyle(e).fontSize) * 0.94) + 'px'; }); n++; } });
    while (bottom() > LIMIT && k < 5) {
      s.querySelectorAll('.ptitle,.rv,.rl,.ptext,.hlines,.hsub,.cline,.eyebrow,.cask').forEach(e => {
        e.style.fontSize = (parseFloat(getComputedStyle(e).fontSize) * 0.94) + 'px'; });
      s.querySelectorAll('.planbox').forEach(e => { e.style.height = (parseFloat(getComputedStyle(e).height) * 0.9) + 'px'; });
      s.querySelectorAll('.row').forEach(e => { const cs = getComputedStyle(e);
        e.style.paddingTop = e.style.paddingBottom = (parseFloat(cs.paddingTop) * 0.85) + 'px'; });
      k++;
    }
    s.querySelectorAll('.in').forEach(e => { e.style.opacity = e.dataset.o || ''; });
    s.style.opacity = vis; s.style.visibility = vv;
  });
}
"""


def sfx_files():
    """효과음 2개를 직접 만든다 (외부 음원 없음 — 저작권 걱정 없음). 목소리보다 훨씬 작게."""
    d = Path(os.environ.get("TMPDIR", "/tmp")) / "jupjup_sfx2"   # 2026-11-05 소리 바꿈 → 새 폴더(예전 캐시 안 씀)
    d.mkdir(exist_ok=True)
    spec = {"whoosh": "anoisesrc=d=0.32:c=pink:a=0.6,highpass=f=700,lowpass=f=5000,afade=t=in:d=0.12,afade=t=out:st=0.14:d=0.18,volume=0.22",
            "pop": "sine=f=1250:d=0.09,afade=t=out:st=0.01:d=0.08,volume=0.28",
            # 2026-11-05 사용자 "핵심어·질문 순간 내레이션이 깨진다": 말 위에 겹치는 소리라 작고 짧게, 말소리 대역(300Hz~)을 비켜 감
            "thud": "sine=f=95:d=0.16,afade=t=out:st=0.01:d=0.15,volume=0.32",
            "hit": "anoisesrc=d=0.22:c=brown:a=0.6,lowpass=f=180,afade=t=out:st=0.01:d=0.21,volume=0.22"}
    out = {}
    for k, f in spec.items():
        p = d / f"{k}.wav"
        if not p.exists():
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f, "-ar", "44100", "-ac", "2", str(p)], check=True)
        out[k] = p
    return out


def require_voice(spec):
    """릴스는 내레이션 필수 (2026-11-05 사용자 결정 "릴스는 음성이 필수야" — 11/4·11/5 무음 릴스 4편 사고).
    voice 없음·음성 파일 없음·장면 수와 음성 조각 수가 다르면 만들지 않고 멈춘다.
    예외(효과음만 쓰는 시험 등)는 REEL_ALLOW_SILENT=1."""
    if os.environ.get("REEL_ALLOW_SILENT") == "1":
        return
    n = len(spec["scenes"])
    v = str(spec.get("voice") or "").split(" ")[0].strip()
    if not v:
        sys.exit("내레이션 없음: 원고에 voice가 없어요 — 릴스는 음성 필수 ('오늘의 발행 플랜' AA열 voices/<id>/가 생길 때까지 기다렸다가 만드세요)")
    d = ROOT / v
    parts = sorted(d.glob("[0-9][0-9].mp3")) if d.exists() else []
    if not parts:
        sys.exit(f"내레이션 없음: {v} 에 음성 파일이 없어요 (git pull --rebase origin main 후 다시)")
    if len(parts) != n:
        sys.exit(f"내레이션 어긋남: 장면 {n}개 ≠ 음성 조각 {len(parts)}개 ({v}) — 장면을 Z열 대본 블록 수에 맞추세요")


def upscale_spec(spec):
    """저해상도 풀화면 그림 → Real-ESRGAN x4plus 확대본으로 바꿔 끼움 (2026-11-20 사용자 결정, tools/upscale.py).
    대상: story shots·원고 pool·hook photo·beat bg·원고 맨 위 bg 중 짧은 변 1080px 미만 (지도·위성사진·proof 카드 제외).
    확대본 <이름>-x4.jpg 는 원본 옆에 저장(있으면 재사용) — photos 와 함께 커밋. torch가 없거나 실패하면 원본 그대로 + warnings."""
    if os.environ.get("REEL_NO_UPSCALE") == "1":
        return
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        import upscale
    except Exception as e:
        WARN.append(f"확대 못 함: tools/upscale.py 불러오기 실패 ({e})")
        return
    import render_env
    cache, done, fail, ready = {}, [], [], []

    def torch_ok():      # 확대할 그림이 있을 때만, 한 번만 확인(없으면 설치)
        if not ready:
            ready.append(render_env.torch_ready())
        return ready[0]

    def fix(v):
        if not isinstance(v, str) or not v or v == "none":
            return v
        if v not in cache:
            try:
                if not upscale.needs(v):
                    cache[v] = v
                elif not torch_ok():
                    cache[v] = v
                    fail.append(f"{Path(v).name}(torch 없음)")
                else:
                    cache[v] = upscale.upscale(v)
                    done.append(Path(v).name)
            except Exception as e:
                cache[v] = v
                fail.append(f"{Path(v).name}({str(e)[:60]})")
        return cache[v]

    def fix_shot(x):
        if isinstance(x, dict):
            x["img"] = fix(x.get("img"))
            return x
        return fix(x)

    spec["pool"] = [fix_shot(x) for x in (spec.get("pool") or [])]
    if "bg" in spec:
        spec["bg"] = fix(spec["bg"])
    for sc in spec.get("scenes", []):
        if sc.get("shots"):
            sc["shots"] = [fix_shot(x) for x in sc["shots"]]
        for k in ("photo", "bg"):
            if k in sc:
                sc[k] = fix(sc[k])
    if done:
        WARN.append(f"확대(Real-ESRGAN x4): {len(done)}장 — {', '.join(done[:8])}{' …' if len(done) > 8 else ''}")
    if fail:
        WARN.append(f"확대 못 함: {', '.join(fail[:6])}")


def engine():
    """REEL_ENGINE=pil|browser. 비어 있으면 크롬(Playwright)이 있으면 browser, 없으면 pil."""
    e = os.environ.get("REEL_ENGINE", "").strip().lower()
    if e in ("pil", "browser"):
        return e
    sys.path.insert(0, str(ROOT / "tools"))
    import render_env
    return "browser" if render_env.chrome() else "pil"


def main(path):
    spec = json.loads(Path(path).read_text())
    slug = spec["slug"]
    require_voice(spec)
    sys.path.insert(0, str(ROOT / "tools"))
    import reel_from_plan
    diff = reel_from_plan.check_spec(spec)      # 시트 원고와 한 글자라도 다르면 멈춤 (2026-12-24)
    if diff:
        sys.exit("원고와 다름 — 렌더하지 않음:\n - " + "\n - ".join(diff))
    if diff is None:
        WARN.append("원고 대조 안 함: reel_from_plan.py make로 만든 원고가 아님")
    if os.environ.get("REEL_KEEP_NOTICE") != "1":      # 예전 편을 그대로 다시 만들 때만 1
        WARN.extend(reel_from_plan.no_captures(spec))
    upscale_spec(spec)
    out = ROOT / "reels" / slug
    frames = out / "_frames"
    if frames.exists():
        shutil.rmtree(frames)
    frames.mkdir(parents=True)
    page, total, tl = build(spec)
    if os.environ.get("REEL_ALLOW_SILENT") != "1" and not all(g for _, _, g in tl):
        miss = [str(i + 1) for i, (_, _, g) in enumerate(tl) if not g]
        sys.exit(f"내레이션 빠짐: 장면 {', '.join(miss)}에 음성이 없어요 ({spec.get('voice')})")
    (out / "reel.html").write_text(page)  # 작업용 (저장소에 올리지 않음)

    n = int(round(total * FPS))
    stills = []
    starts = []
    acc = 0.0
    for t0, d, _ in tl:
        starts.append(t0 + (1.0 if t0 == 0 else min(d - 0.3, 2.6)))
    if engine() == "pil":   # 2026-12-12: 크롬 없는 세션(백업)용 — Pillow로 같은 시각표를 그림 (이야기형만)
        import reel_pil
        th = THEMES.get(spec.get("series", "줍줍알람"), THEMES["줍줍알람"])
        stills = reel_pil.capture(page, total, n, frames, starts, out, th["accent"])
        WARN.append("렌더: 브라우저 없이(Pillow)")
    else:
      from playwright.sync_api import sync_playwright
      sys.path.insert(0, str(ROOT / "tools"))
      import render_env
      exe = render_env.chrome() or None    # with 밖에서 (Playwright는 겹쳐 열 수 없음)
      with sync_playwright() as p:
          b = p.chromium.launch(executable_path=exe)
          pg = b.new_page(viewport={"width": W, "height": H})
          cdir = Path(tempfile.mkdtemp(prefix="clip-"))
          for k, c in enumerate(CLIPS):
              (cdir / str(k)).mkdir()
              subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(ROOT / c), "-vf", f"fps=30,scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}",
                              "-q:v", "2", "-start_number", "0", str(cdir / str(k) / "%d.jpg")], check=True)
          if CLIPS:
              pg.route("http://clip.local/**", lambda rt: rt.fulfill(path=str(cdir / rt.request.url.split("clip.local/")[1])))
          pg.set_content(page)
          pg.evaluate(f"window.CLIP_N={[len(list((cdir / str(k)).iterdir())) for k in range(len(CLIPS))]}")
          pg.evaluate("document.fonts.ready")
          pg.wait_for_timeout(300)
          pg.evaluate(FIT_JS)   # 내용이 아래 캐릭터·캡션 자리까지 내려가면 글자를 조금씩 줄임
          for f in range(n):
              pg.evaluate(f"renderAt({f / FPS:.4f})")
              if CLIPS:
                  pg.evaluate(CLIP_JS, f / FPS)
              pg.screenshot(path=str(frames / f"{f:05d}.jpg"), type="jpeg", quality=92)
          for i, s in enumerate(starts):
              pg.evaluate(f"renderAt({s:.3f})")
              if CLIPS:
                  pg.evaluate(CLIP_JS, s)
              fp = out / f"_still{i}.jpg"
              pg.screenshot(path=str(fp), type="jpeg", quality=90)
              stills.append(fp)
          b.close()

    mp4 = out / "reel.mp4"
    voices = [(t0 + lead(i), g["file"], g["s0"], g["s1"]) for i, (t0, _, g) in enumerate(tl) if g]
    story = spec.get("style") == "story"
    if story and spec.get("sfx", True):   # 이야기형: 장면 바뀔 때 휙, 핵심어 쿵, 질문 순간 탁
        sfx = sfx_files()
        voices += [(round(x, 3), sfx["whoosh"], None, None) for x in sorted(set(round(c, 2) for c in CUT_TIMES)) if 0.2 < x < total - 0.3]
        voices += [(round(x, 3), sfx["thud"], None, None) for x in sorted(set(round(c, 2) for c in THUD_TIMES)) if x < total - 0.3]
        voices += [(round(x, 3), sfx["hit"], None, None) for x in sorted(set(round(c, 2) for c in HIT_TIMES)) if x < total - 0.3]
        voices += [(round(x, 3), sfx["pop"], None, None) for x in sorted(set(round(c, 2) for c in POP_TIMES)) if x < total - 0.3]
    if spec.get("tempo") == "fast" and spec.get("sfx", True) and not story:   # 템포형 효과음: 컷마다 휙, 숫자·카드가 튀어나올 때 톡
        sfx = sfx_files()
        voices += [(round(x, 3), sfx["whoosh"], None, None) for x in sorted(set(round(c, 2) for c in CUT_TIMES)) if 0.2 < x < total - 0.3]
        voices += [(round(x, 3), sfx["pop"], None, None) for x in sorted(set(round(c, 2) for c in POP_TIMES)) if 0.2 < x < total - 0.3]
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", str(frames / "%05d.jpg"),
           "-f", "lavfi", "-t", f"{total:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]
    for _, f, _a, _b in voices:
        cmd += ["-i", str(f)]
    bgm = spec.get("bgm", "music/beat-one.mp3" if story else None)   # 배경음악 (music/ — CC0, 2026-11-05)
    bgm_f = ROOT / bgm if bgm else None
    if bgm and not bgm_f.exists():
        WARN.append(f"배경음악 {bgm} 없음 → 음악 없이"); bgm_f = None
    if bgm_f:
        cmd += ["-stream_loop", "-1", "-i", str(bgm_f)]
    bgv = float(spec.get("bgm_volume", 0.13))
    if voices or bgm_f:
        def trim(a, b):
            return f"atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS," if a is not None else ""
        fl = "".join(f"[{k + 2}:a]{trim(a, b)}aformat=sample_rates=44100:channel_layouts=stereo,adelay={int(t0 * 1000)}:all=1[v{k}];"
                     for k, (t0, _f, a, b) in enumerate(voices))
        if bgm_f:
            fl += (f"[{len(voices) + 2}:a]atrim=0:{total:.3f},asetpts=PTS-STARTPTS,aformat=sample_rates=44100:channel_layouts=stereo,"
                   f"afade=t=in:d=0.25,afade=t=out:st={max(0.0, total - 1.2):.3f}:d=1.2,volume={bgv}[bgm];")
        mix = "[1:a]" + "".join(f"[v{k}]" for k in range(len(voices))) + ("[bgm]" if bgm_f else "")
        fl += mix + f"amix=inputs={len(voices) + 1 + (1 if bgm_f else 0)}:normalize=0:duration=first,loudnorm=I=-15:TP=-1.5:LRA=11,aresample=44100,atrim=0:{total:.3f}[aout]"
        cmd += ["-filter_complex", fl, "-map", "0:v", "-map", "[aout]"]
    else:
        cmd += ["-map", "0:v", "-map", "1:a"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS),
            "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(mp4)]
    subprocess.run(cmd, check=True)
    shutil.rmtree(frames)
    shutil.rmtree(out / "_voice", ignore_errors=True)

    from PIL import Image
    shutil.copy(stills[0], out / "cover.jpg")
    ims = [Image.open(s) for s in stills]
    tw = 360
    th_ = int(H * tw / W)
    sheet = Image.new("RGB", (tw * len(ims) + 20 * (len(ims) + 1), th_ + 40), "#DDDDDD")
    for i, im in enumerate(ims):
        sheet.paste(im.resize((tw, th_)), (20 + i * (tw + 20), 20))
    sheet.save(out / "preview.jpg", quality=88)
    for s in stills:
        s.unlink()

    # 내려받아도 구분되게 slug 이름 사본 (git은 같은 내용을 한 번만 저장 — 용량 그대로, 2026-11-02 유튜브 업로드용)
    shutil.copy(mp4, out / f"{slug}.mp4")
    shutil.copy(out / "cover.jpg", out / f"{slug}_thumb.jpg")
    try:  # 유튜브·인스타 표지용 큰 글자 썸네일 (thumb.py) — 사진이 없으면 첫 프레임 사본 그대로
        import thumb
        td = thumb.from_reel_spec(spec)
        if td:
            thumb.make([td])
    except Exception as e:
        WARN.append(f"썸네일 실패: {e}")
    base = f"{RAW_BASE}/reels/{slug}"
    narr = sum(g["s1"] - g["s0"] for _, _, g in tl if g)
    try:   # 내레이션 크기 확인 — 너무 작으면 사실상 무음
        vd = subprocess.run(["ffmpeg", "-i", str(mp4), "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr
        mean_db = float(re.search(r"mean_volume:\s*(-?[\d.]+)", vd).group(1))
    except Exception:  # noqa: BLE001
        mean_db = None
    if os.environ.get("REEL_ALLOW_SILENT") != "1" and (narr < 3 or (mean_db is not None and mean_db < -32)):
        sys.exit(f"내레이션 확인 실패: 말 {narr:.1f}초 · 평균 음량 {mean_db}dB — 무음에 가까워요")
    manifest = {"slug": slug, "duration": round(total, 2), "voiced": narr >= 3, "narration_s": round(narr, 1),
                "mean_db": mean_db, "voice": spec.get("voice"), "video": f"{base}/{slug}.mp4",
                "cover": f"{base}/{slug}_thumb.jpg", "size_mb": round(mp4.stat().st_size / 1e6, 2), "warnings": WARN}
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
    print(json.dumps(manifest, ensure_ascii=False))


if __name__ == "__main__":
    for a in sys.argv[1:]:
        main(a)
