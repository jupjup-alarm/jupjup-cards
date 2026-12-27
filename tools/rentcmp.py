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


# ---------- 요약 카드 (2026-12-24, 2026-12-26 공고문 캡처 대신 모든 편에)
MONEY = r"(?:(\d+)억\s*)?(?:(\d[\d,]*)만\s*)?(?:(\d[\d,]*)\s*)?원"
_day = lambda x: f"{int(x[5:7])}/{int(x[8:10])}({'월화수목금토일'[date.fromisoformat(x).weekday()]})"


def _won(g):
    e, m, w = (int((x or "0").replace(",", "")) for x in g)
    return e * 10**8 + m * 10**4 + w


def _json(rel, d=None):
    f = ROOT / rel
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else (d or {})


def _spoken(text):
    """대본의 금액 → [(원, 어림인지)] ('1억 9천만 원대' → 어림, '46만 5,330원' → 정확)."""
    t = re.sub(r"(\d)천(?=만)", r"\g<1>000", re.sub(r"(만)\s+(?=[\d원])", r"\1", text))
    return [(_won(m.groups()), "대" in t[m.end():m.end() + 1] or not m.group(3)) for m in re.finditer(MONEY, t) if any(m.groups())]


def _said(v, spoken):
    """화면에 쓸 금액 v가 대본에서 말한 금액인지 — '15만원대'면 15만~16만, '1억 9천만원대'면 1억 9천만~2억."""
    for s, rough in spoken:
        if s == v:
            return True
        if rough and s:
            step = 10 ** (len(str(s)) - len(str(s).rstrip("0")))
            if s <= v < s + max(step if step < s else 10 ** (len(str(s)) - 1), 1):
                return True
    return False


def _pick(vals, spoken, val=lambda x: x):
    """대본에서 말한 값 중 가장 싼 것, 없으면 가장 싼 것."""
    vals = sorted(vals, key=val)
    return next((v for v in vals if _said(val(v), spoken)), vals[0] if vals else None)


def _units(cands, text, must=False):
    """모집 수 — 대본이 말한 수와 다르면 쓰지 않는다 (금회 342호인데 대본은 344호 같은 경우). must면 대본에 있을 때만."""
    said = {int(x.replace(",", "")) for x in re.findall(r"([\d,]*\d)\s*(?:호|세대|명|채)", text)}
    cands = [c for c in cands if c]
    return next((c for c in cands if c in said), None if said or must else (cands or [None])[0])


def sale_prices(a, ah, price):
    """분양 타입별 (최고 분양가, 전용면적) — 사이트 공고 → 청약홈 → 청약조사 순."""
    ps = [(m["max"], re.sub(r"\D.*", "", m["type"])) for m in a.get("models") or [] if m.get("max")]
    ps = ps or [(_won(m.groups()[1:]), m.group(1)) for m in re.finditer(r"(?m)^0*(\d+)[^:\n]*:.*?최고\s*" + MONEY, ah.get("주택형별 공급·최고 분양가") or "")]
    ps = ps or [(_won(m.groups()[1:]), m.group(1)) for m in re.finditer(r"(?<![\d.,])(\d{2,3})(?:\.\d+)?(?:[A-Z]|㎡|형)[^·:]{0,14}?" + MONEY, price)]
    return [x for x in ps if x[0] >= 10**7]


def facts(key, name="", text="", site=True):
    """(가운데 장면 카드, 마지막 장면 카드) — 깨알 공고문 캡처 대신 보증금·월세·접수일을 크게.
    자료: 사이트 공고(apt) → 없으면 '청약조사'·'청약홈API' 시트 값 (새 공고는 릴스가 사이트 글보다 먼저라 apt가 없음 — 12/26 양원 편).
    text = 대본 전체: 여러 주택형 중 대본이 말한 금액을 고른다. site=False면 apt 없이. 쓸 숫자가 두 줄 미만이면 (None, None)."""
    a = _json(f"site/data/apt/{key}.json") if site else {}
    near = _json(f"site/data/nearby/{key}.json").get("ours") or {}
    if not name:
        name = next((n for n, v in _json("site/data/assets_map.json").items() if v.get("key") == key), "")
    row = next((r for r in _json("site/data/sheet/research.json", {"rows": []})["rows"] if name and r.get("단지명") == name), {})
    ah = next((r for r in _json("site/data/sheet/applyhome.json", {"rows": []})["rows"] if r.get("주택관리번호") == key), {})
    if not (a or row or ah):
        return None, None
    price, spoken = row.get("분양가/임대조건") or "", _spoken(text)
    title = f"{a.get('title') or ''} {row.get('단지명') or ''} {row.get('공급유형') or ''}"
    kind = f"{row.get('분류') or ''} {row.get('공급유형') or ''} {a.get('kind_label') or ''}"
    rent = a.get("kind") == "rental" or bool(a.get("rent_models") or a.get("rent_summary")) or (not ah and bool(re.search("임대|전세|행복주택", kind)))

    # 접수일
    b = (a.get("rcpt") or [""])[0] or row.get("접수 시작") or ah.get("접수 시작") or ""
    e = ((a.get("rcpt") or [""])[1:] or [""])[0] or row.get("접수 마감") or ah.get("접수 종료") or b
    iso = lambda x: bool(re.fullmatch(r"\d{4}-\d\d-\d\d", x or ""))
    if not iso(b) or not iso(e):
        return None, None
    when = ["접수", _day(b) + (f"~{_day(e)}" if e != b else " 하루")]

    n_sheet = re.match(r"[^\d(]{0,14}([\d,]+)\s*(?:호|세대|명)", row.get("공급세대") or "")
    n_sheet = int(n_sheet.group(1).replace(",", "")) if n_sheet else None
    units = _units([a.get("units"), n_sheet, int(ah["공급규모(세대)"]) if str(ah.get("공급규모(세대)") or "").isdigit() else None], text, must=not rent)
    mid, span = [], None
    if rent:
        ms = a.get("rent_models") or []
        so = a.get("rent_summary") or {}
        pairs = {(int(m["deposit"]), int(m["monthly"])) for m in (*ms, so) if m.get("deposit") is not None and m.get("monthly")}
        if not (ms or so.get("monthly")):
            pairs |= {(_won(m.groups()[:3]), _won(m.groups()[3:])) for m in re.finditer(MONEY + r"\s*(?:/\s*(?:월\s*임대료|월세|월)?|·\s*(?:월\s*임대료|월세|월))\s*" + MONEY, price)}
        if not pairs and near.get("deposit") is not None and near.get("monthly"):
            pairs = {(int(near["deposit"]), int(near["monthly"]))}
        monthlies = {m["monthly"] for m in ms if m.get("monthly")} | {p[1] for p in pairs}
        both = [p for p in pairs if _said(p[1], spoken)]
        p = _pick([x for x in both if _said(x[0], spoken)] or both or pairs, [], lambda x: x[1])
        fr = lambda v, all_: "부터" if v <= min(all_) and max(all_) > v else ""
        money = []
        if p:
            money = [["월세", won_k(p[1]) + fr(p[1], monthlies)], ["보증금", low(p[0]) + fr(p[0], {x[0] for x in pairs} | ({p[0] + 1} if len(monthlies) > 1 and len(pairs) == 1 else set()))]]
        else:
            free = bool(re.search(r"전세|월\s*임대료\s*없음", kind + title + price))
            deps = {so["deposit"]} if so.get("deposit") else set()
            deps |= {v for v in (_won(m.groups()) for m in re.finditer(MONEY, price)) if v >= 10**5} if free else set()   # '원' 글자만 잡힌 0은 빼기 (보증금 0만원부터)
            rate = re.search(r"(?:시세|시중\s*임대료|시중\s*전세금?)의\s*(?:약\s*)?(\d+(?:~\d+)?)\s*%", price)
            money = [["월세", "없음"]] if free and deps else [["임대료", f"시세의 {rate.group(1)}%"]] if rate else []
            if deps:
                d = _pick(deps, spoken)
                money.append(["보증금", low(d) + fr(d, deps)])
        who = [x for x in re.sub(r"\s*[(（].*", "", a.get("target") or "").split("·") if x]
        size = {m["excl"] for m in ms if m.get("excl")} or {float(x) for x in re.findall(r"전용\s*(\d+(?:\.\d+)?)", f"{row.get('공급세대') or ''} {price}")}
        wide = len(size) > 1 or bool(re.search(r"전용\s*[\d.]+\s*~", f"{row.get('공급세대') or ''}")) and not ms
        mid = [["대상", "·".join(who[:3]) + (" 등" if len(who) > 3 else "")]] if who else []
        mid += money[::-1][:1] + ([["크기", f"{int(min(size))}㎡{'부터' if wide else ''}"]] if size else [])
        mid += [["모집", f"예비입주자 {units:,}명" if "예비입주자" in title else f"{units:,}호"]] if units else []
        follow = "싼 임대 나오면 바로 알려드려요 · 팔로우"
        note = " · 소득·자산 기준은 공고문 확인"
    else:
        ps = sale_prices(a, ah, price)
        p = _pick(ps, spoken, lambda x: x[0])
        same = [x[0] for x in ps if p and x[1] == p[1]]
        span = [min(same), max(same)] if same and max(same) > min(same) else None   # 같은 면적인데 타입(84A·84B)마다 다르면 범위로 — 한 타입 값만 '최고 분양가'라고 쓰지 않는다 (2026-12-27 문래 카드)
        money = [[f"{p[1]}㎡ {'분양가' if span else a.get('price_label') or ('평균 분양가' if not ah and '평균 분양가' in price else '최고 분양가')}", f"{low(span[0])[:-1]}~{low(span[1])}" if span else low(p[0])]] if p else []
        live = re.search(r"(\d{4})년\s*(\d+)월", ah.get("입주 예정") or "") or re.search(r"입주(?:예정)?\s*(\d{4})년\s*(\d+)월", price)
        mid = list(money) + ([["모집", f"{units:,}세대"]] if units else []) + ([["입주", f"{live.group(1)}년 {int(live.group(2))}월"]] if live else [])
        money = money + ([["모집", f"{units:,}세대"]] if units else [])
        follow = "새 청약 나오면 바로 알려드려요 · 팔로우"
        note = ""
    if len(mid) < 2:
        mid = list(money)
    if not money:
        money = [x for x in mid if x[0] in ("모집", "크기")][:1]
    if not money:
        return None, None
    lh = next((r for r in _json("site/data/sheet/lh.json", {"rows": []})["rows"] if key == f"lh{r.get('공고ID')}"), {})
    d = (a.get("notice_date") or ah.get("모집공고일") or lh.get("공고일") or "").replace("-", ".")
    org = a.get("source_name") or ("청약홈" if ah else "LH 입주자모집공고" if key.startswith("lh") else "입주자모집공고")
    src = "언론 보도 기준" if not (a or ah) and re.search(r"기사 기준|보도", price) else f"{org} {d}".strip()
    return ({"kind": "facts", "at": 0.2, "head": "이런 집이에요", "rows": mid, "src": src + note} if len(mid) > 1 else None,
            {"kind": "facts", "at": 0.1, "rows": [when] + money[:2], "follow": follow, "src": "신청 전 공고문 원문 확인"})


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
