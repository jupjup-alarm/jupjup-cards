#!/usr/bin/env python3
"""글 자동 검수 (2026-12-25 사용자 결정 — 사람 대신 코드와 별도 AI가 검수).

① 근거 없는 금액: 글의 금액이 자료 값(분양가·실거래·공고문)이나 두 값의 차이로 나오지 않으면 표시
② 겹침: 다른 공고 글과 문장·제목·첫 문장·짜임(문단 수·소제목 모양)이 비슷하면 표시
③ 읽기: 숫자가 3개 넘게 든 문장, 떠넘기는 '확인하세요', 금지 표현
사용: python3 site/tools/check_text.py <key> …   (인자가 없으면 오늘 쓴 글 모두) · 틀림이 있으면 종료 코드 1
"""
import difflib, glob, itertools, json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import facts as F

MONEY = re.compile(r"(약 )?((?:\d+억(?:\s?\d천만|\s?[\d,]+만)?|(?<!\d)\d천만|[\d,]+만)\s?(?:[\d,]+천?)?원?)(대|쯤| 안팎| 가까이| 넘게)?")
BAN = ["무조건", "역대급", "강력 추천", "꼭 넣으세요", "오를 것", "대박", "독자가 보낸", "사연을 보내"]
split = lambda t: [] if t.startswith("## ") else [s.strip() for s in re.split(r"(?<=[.?!])\s", t) if s.strip()]
shape = lambda s: re.sub(r"[\d,.]+", "#", re.sub(r"\{[^}]*\}", "#", s))


def val(s):
    """'1억 5천만원'·'5억9,021만' → 만원"""
    s = re.sub(r"(\d)천만", lambda m: m.group(1) + "000만", s.replace(" ", "").replace("원", ""))
    m = re.match(r"(?:(\d+)억)?(?:([\d,]+)만)?", s)
    return int(m.group(1) or 0) * 10000 + int((m.group(2) or "0").replace(",", ""))


def near(x, b, loose):
    """글의 금액 x가 근거 b를 적은 것으로 볼 수 있나. '약·쯤'이면 적은 자릿수에서 반올림한 만큼만, '대'면 그 자리 안."""
    if not loose:
        return abs(x - b) <= 6
    u = 1
    while u < 10000 and x % (u * 10) == 0:
        u *= 10
    return x <= b < x + u if loose == "대" else abs(x - b) <= max(u / 2, 6) + (u / 2 if loose in (" 가까이", " 넘게") else 0)


def sources(k, d, X, text=""):
    """이 공고의 근거 금액. 실거래는 글에 이름이 나온 단지 것만 — 시군구 거래를 다 넣으면 아무 숫자나 통과한다 (2026-12-25)."""
    v = set()
    if k in X:
        v |= {t["price"] for t in F.types(X[k])}
        ts = F.types(X[k])
        v |= {round(c["price"]) for c in F.trades(d, F.dong_of(X[k]["공급위치"]), {t["area"] for t in ts})}
        for a in {t["area"] for t in ts}:
            v |= F.named(d, a, text)
    f = F.D / f"nearby/{k}.json"
    if f.exists():
        n = json.loads(f.read_text())
        v |= {round(c["price"] / 1e4) for c in n.get("comps", []) if c.get("price")}
        if n["stats"].get("top"):
            v.add(round((n["stats"]["top"].get("price") or 0) / 1e4))
    for r in d.get("rent_models") or []:
        v |= {round((r.get(q) or 0) / 1e4) for q in ("deposit", "monthly")}
    if f.exists() and json.loads(f.read_text()).get("kind") == "rent":
        v |= {round((c.get(q) or 0) / 1e4) for c in json.loads(f.read_text()).get("comps", []) for q in ("deposit", "monthly")}
    for t in (json.dumps(d.get("gap") or "", ensure_ascii=False),):
        v |= {val(m.group(2)) for m in MONEY.finditer(t)}
    f = F.D / f"notice_text/{k}.txt"
    if f.exists():
        t = f.read_text()
        v |= {round(int(x.replace(",", "")) / 10) for x in re.findall(r"(?<![\d,])\d{1,3},\d{3}(?![\d,])", t)}          # 천원
        v |= {round(int(x.replace(",", "")) / 1e4) for x in re.findall(r"(?<![\d,])\d{1,3}(?:,\d{3}){2,3}(?![\d,])", t)}  # 원
    return {x for x in v if x}


LAW = {20000, 40000, 60000, 150000, 250000}   # 주담대 한도·가격선 (가이드 dsr-ltv-dti)


def check(k, X, others):
    d = json.loads((F.D / f"apt/{k}.json").read_text()); a = d.get("analysis") or {}
    texts = [("한마디", d.get("take", ""))] + [("분석", p) for p in a.get("paras", [])] + [("항목", " ".join(p)) for p in a.get("points", [])] + [("FAQ", q[1]) for q in d.get("faq", [])]
    bad, warn, src = [], [], sources(k, d, X, " ".join(t for _, t in texts) + " ".join(a.get("basis", [])))
    if isinstance(a.get("basis"), str) or isinstance(a.get("paras"), str):   # 글자마다 '·'가 찍혀 나옴 (2026-12-25)
        bad.append("analysis의 basis·paras는 목록이어야 해요 (지금은 글 한 줄)")
    own = {t["price"] for t in F.types(X[k])} if k in X else set()
    nf = F.D / f"notice_text/{k}.txt"
    if own and nf.exists():   # 층별 공급금액(원 단위)도 이 집의 값
        own |= {round(int(x.replace(",", "")) / 1e4) for x in re.findall(r"(?<![\d,])\d{1,3}(?:,\d{3}){2,3}(?![\d,])", nf.read_text()) if min(own) * .8 <= int(x.replace(",", "")) / 1e4 <= max(own)}
    base = src | LAW
    for w, t in texts:
        for s in split(t):
            if len(MONEY.findall(s)):
                for m in MONEY.finditer(s):
                    x, loose = val(m.group(2)), m.group(3) or m.group(1) or ""
                    ok = lambda b: near(x, b, loose)
                    if "기사 기준" in s or "보도" in s or x < 300 or any(ok(b) for b in base) or any(ok(abs(p - b)) for p in own for b in base):
                        continue
                    if any(ok(p * r) for p in own for r in (.05, .1, .2, .3, .6)):
                        continue
                    if k not in X and any(ok(abs(p - b)) for p in base for b in base):
                        continue
                    (bad if k in X else warn).append(f"{w}: 금액 {m.group(0).strip()} 근거를 못 찾음 — {s[:60]}")
            plain = re.sub(r"\{[^}]*\}|\d{4}년( \d+월)?|\d+㎡|\b\d{2,3}[A-Z]+", "", s)
            if len(re.findall(r"\d[\d,.]*(?:억\s?[\d,]*만?)?", plain)) >= 4:
                warn.append(f"{w}: 숫자가 많은 문장 — {s[:60]}")
            for b in BAN:
                if b in s:
                    bad.append(f"{w}: 금지 표현 '{b}'")
    if sum(t.count("확인하세요") for _, t in texts) > 2:
        warn.append("'확인하세요'가 3번 넘음 — 답을 찾아 적거나 어디에 무엇을 물을지 쓰기")
    mine = [shape(s) for w, t in texts for s in split(t) if len(shape(s)) > 26]
    dup = {}
    for o, (oh, os_, op) in others.items():
        if o == k:
            continue
        for s in mine:
            if s in os_:
                dup.setdefault(s, []).append(o)
        if a.get("h") and oh and difflib.SequenceMatcher(None, shape(a["h"]), shape(oh)).ratio() > .72:
            warn.append(f"{o}와 제목이 비슷함: {oh}")
        for p in a.get("points", []):
            if p[0] in op:
                warn.append(f"항목 제목 '{p[0]}' 이 {o}에도 있음"); break
    for s, o in sorted(dup.items(), key=lambda v: -len(v[1])):
        warn.append(f"같은 문장이 {len(o)}곳에 더 있음: {s[:56]}")
    return bad, warn


def main():
    X = F.rows(); others = {}
    today = str(F.TODAY); keys = sys.argv[1:]
    for f in glob.glob(str(F.D / "apt/*.json")):
        d = json.loads(Path(f).read_text()); a = d.get("analysis") or {}
        t = [d.get("take", "")] + a.get("paras", []) + [q[1] for q in d.get("faq", [])]
        others[d["key"]] = (a.get("h"), {shape(s) for x in t for s in split(x) if len(shape(s)) > 26}, {p[0] for p in a.get("points", [])})
        if not sys.argv[1:] and a.get("made") == today:
            keys.append(d["key"])
    n = 0
    for k in sorted(keys):
        bad, warn = check(k, X, others); n += len(bad)
        print(f"\n■ {k} {'틀림 ' + str(len(bad)) if bad else '금액 근거 ✔' if k in X else '임대 — 금액은 일부만 대조, 별도 검수 필요'} · 고칠 곳 {len(warn)}")
        for b in bad:
            print("  ✗", b)
        for w in warn[:8]:
            print("  -", w)
    sys.exit(1 if n else 0)


if __name__ == "__main__":
    main()
