"""임대 공고 ↔ 주변 월세 비교 (2026-12-24) — 사이트(site/build.py)와 릴스가 같은 숫자를 쓰게 한 곳에.

보증금이 서로 달라 월세만 비교하면 틀린다(수원당수 A-5: 월 37만 vs 58만처럼 보여도 보증금이 8,800만 vs 3,000만).
→ 보증금을 연 4.5%로 월세에 더한 '환산 월세'로, 주변 단지(site/data/nearby/<key>.json, 국토부 실거래가)의 가운데값과 비교한다.

  python3 tools/rentcmp.py <key>     # 결과와 릴스 증거 카드(proof) JSON. 비교할 수 없거나 싸지 않으면 이유
"""
import json
import re
import statistics
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RATE = 0.045
PUBLIC = re.compile(r"LH|주공|임대|행복주택|청년주택|휴먼시아|천년나무")   # 공공임대 단지는 '주변 시세'가 아님
MIN_COMPS = 3        # 릴스에 쓰려면 비교 단지가 이만큼은 있어야
CHEAP = 90           # 주변의 이 % 이하일 때만 '싸다'·비교 막대


def eq(dep, mon):
    return (mon or 0) + (dep or 0) * RATE / 12


def private(comps):
    return [c for c in comps or [] if not PUBLIC.search(c.get("name") or "")]


def calc(d):
    """nearby JSON → {pct, mine, med, n, ours, months, scope} 또는 None."""
    ours = d.get("ours") or {}
    if d.get("kind") != "rent" or not ours.get("monthly") or ours.get("deposit") is None:
        return None
    es = sorted(eq(c.get("deposit"), c.get("monthly")) for c in private(d.get("comps")) if c.get("monthly"))
    if not es:
        return None
    med, mine = statistics.median(es), eq(ours["deposit"], ours["monthly"])
    return {"pct": round(mine * 100 / med), "mine": mine, "med": med, "n": len(es), "ours": ours,
            "months": d.get("months") or [], "scope": d.get("scope") or ""}


def man(v, step=1):
    m = round(v / 10000 / step) * step
    e, r = divmod(int(m), 10000)
    return (f"{e}억" if e else "") + (f"{r:,}만" if r or not e else "") + "원"


def won_k(v):
    """월세처럼 작은 금액은 천원까지, 버림 (126,190원 → '12만6천원' — 반올림하면 '12만원대' 제목과 어긋남)."""
    m, k = divmod(int(v) // 1000, 10)
    return f"{m}만" + (f"{k}천" if k else "") + "원"


def low(v):
    """금액 내림 (33,651,000원 → '3,365만원')."""
    e, r = divmod(int(v) // 10000, 10000)
    return (f"{e}억" if e else "") + (" " if e and r else "") + (f"{r:,}만" if r or not e else "") + "원"


def facts(key):
    """(가운데 장면 카드, 마지막 장면 카드) — 깨알 공고문 캡처 대신 읽히는 요약 (2026-12-24). 사이트 공고 자료가 없으면 (None, None)."""
    f, g = ROOT / "site/data/apt" / f"{key}.json", ROOT / "site/data/nearby" / f"{key}.json"
    if not f.exists():
        return None, None
    a = json.loads(f.read_text(encoding="utf-8"))
    o = (json.loads(g.read_text(encoding="utf-8")).get("ours") if g.exists() else None) or a.get("rent_summary") or {}
    if not o.get("monthly") or o.get("deposit") is None or not (a.get("rcpt") or [""])[0]:
        return None, None
    ms = a.get("rent_models") or []
    fr = "부터" if len({m.get("monthly") for m in ms}) > 1 else ""
    who = [x for x in re.sub(r"\s*[(（].*", "", a.get("target") or "").split("·") if x]
    size = min([m["excl"] for m in ms if m.get("excl")] or [0])
    wait = "예비입주자" in a["title"]
    dep, mon = ["보증금", low(o["deposit"]) + fr], ["월세", won_k(o["monthly"]) + fr]
    mid = [["대상", "·".join(who[:3]) + (" 등" if len(who) > 3 else "")]] if who else []
    mid += [dep] + ([["크기", f"{int(size)}㎡{'부터' if len({m.get('excl') for m in ms}) > 1 else ''}"]] if size else [])
    mid += [["모집", f"예비입주자 {a['units']:,}명" if wait else f"{a['units']:,}호"]] if a.get("units") else []
    day = lambda x: f"{int(x[5:7])}/{int(x[8:10])}({'월화수목금토일'[date.fromisoformat(x).weekday()]})"
    b, e = a["rcpt"][0], a["rcpt"][1] or a["rcpt"][0]
    src = f"{a.get('source_name') or '입주자모집공고'} {(a.get('notice_date') or '').replace('-', '.')}".strip()
    return ({"kind": "facts", "at": 0.2, "head": "이런 집이에요", "rows": mid, "src": src + " · 소득·자산 기준은 공고문 확인"},
            {"kind": "facts", "at": 0.1, "rows": [["접수", day(b) + (f"~{day(e)}" if e != b else " 하루")], mon, dep],
             "follow": "싼 임대 나오면 바로 알려드려요 · 팔로우", "src": "신청 전 공고문 원문 확인"})


def reel(key):
    """(proof 또는 None, 이유) — 릴스 1번 장면 비교 막대."""
    f = ROOT / "site/data/nearby" / f"{key}.json"
    if not f.exists():
        return None, "주변 실거래 자료 없음"
    r = calc(json.loads(f.read_text(encoding="utf-8")))
    if not r:
        return None, "월세형이 아니거나 보증금·월세를 못 읽음"
    if r["n"] < MIN_COMPS:
        return None, f"비교 단지 {r['n']}곳뿐"
    if r["pct"] > CHEAP:
        return None, f"보증금까지 합치면 주변의 {r['pct']}% — 싸다고 할 수 없음"
    o, mm = r["ours"], r["months"]
    span = f"{mm[0][:4]}.{mm[0][4:]}~{mm[-1][4:]}" if mm and mm[0][:4] == mm[-1][:4] else (f"{mm[0][:4]}.{mm[0][4:]}~{mm[-1][:4]}.{mm[-1][4:]}" if mm else "")
    gap = round(r["med"] / 10000) - round(r["mine"] / 10000)   # 화면의 두 숫자를 빼면 딱 맞게
    return {"kind": "compare", "badge": f"주변보다 월 {gap}만원 싸게", "at": 2.4, "head": "",
            "items": [{"label": "이 집 (보증금까지 월세로 치면)", "value": f"월 {man(r['mine'])}"},
                      {"label": f"{r['scope']} 비슷한 크기 {r['n']}곳 (추정)", "value": f"월 {man(r['med'])}"}],
            "src": f"국토부 실거래가 {span} · 보증금 연 4.5% 환산"}, f"주변의 약 {r['pct']}%"


if __name__ == "__main__":
    pf, why = reel(sys.argv[1])
    print(json.dumps({"why": why, "proof": pf}, ensure_ascii=False, indent=1))
