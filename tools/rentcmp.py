"""임대 공고 ↔ 주변 월세 비교 (2026-12-24) — 사이트(site/build.py)와 릴스가 같은 숫자를 쓰게 한 곳에.

보증금이 서로 달라 월세만 비교하면 틀린다(수원당수 A-5: 월 37만 vs 58만처럼 보여도 보증금이 8,800만 vs 3,000만).
→ 보증금을 연 4.5%로 월세에 더한 '환산 월세'로, 주변 단지(site/data/nearby/<key>.json, 국토부 실거래가)의 가운데값과 비교한다.

  python3 tools/rentcmp.py <key>     # 결과와 릴스 증거 카드(proof) JSON. 비교할 수 없거나 싸지 않으면 이유
"""
import json
import re
import statistics
import sys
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
    return {"kind": "compare", "head": "보증금까지 월세로 바꿔 비교 (추정)",
            "items": [{"label": f"이 집 (보증금 {man(o['deposit'])} + 월 {won_k(o['monthly'])})", "value": f"월 {man(r['mine'])}"},
                      {"label": f"{r['scope']} 비슷한 크기 {r['n']}곳 가운데값", "value": f"월 {man(r['med'])}"}],
            "src": f"국토부 실거래가 {span} · 보증금 연 4.5% 환산"}, f"주변의 약 {r['pct']}%"


if __name__ == "__main__":
    pf, why = reel(sys.argv[1])
    print(json.dumps({"why": why, "proof": pf}, ensure_ascii=False, indent=1))
