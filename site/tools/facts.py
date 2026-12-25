#!/usr/bin/env python3
"""이 공고에서 특이한 사실을 찾는다 (2026-12-25 사용자 결정 — 사람 손 없이 돌아가되 글은 공고마다 새로).

⚠️ 글 틀이 아니다. 어떤 사실을 앞세우고 어떤 순서·길이로 쓸지는 공고마다 새로 정한다 (사용자 결정: 템플릿 금지).
숫자가 두드러진 순서로 사실과 근거만 보여 준다. 여기 없는 사실(공고문 문구, 단지 사정)이 더 특이하면 그것을 쓴다.

사용: python3 site/tools/facts.py <key> …   ·   --todo = 접수 중·예정인데 분석이 없는 공고
      --recent = 최근 글 8편의 제목·첫 문장 (비슷하게 시작하지 않으려고 쓰기 전에 본다)
"""
import collections, datetime as dt, glob, gzip, json, re, statistics as st, sys
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SITE))
D = SITE / "data"
TODAY = (dt.datetime.now(dt.timezone(dt.timedelta(hours=9)))).date()

def rows():
    return {x["주택관리번호"]: x for x in json.loads((D / "applyhome.json").read_text())["rows"]}


def man(s):
    m = re.match(r"(?:(\d+)억)?\s*(?:([\d,]+)만)?", s or "")
    return int(m.group(1) or 0) * 10000 + int((m.group(2) or "0").replace(",", "")) if m else 0


def won(m):
    m = int(round(m)); s = f"{m // 10000}억" if m >= 10000 else ""
    return (s + (f"{m % 10000:,}만원" if m % 10000 else "원")) if s else f"{m:,}만원"


def types(x):
    out = []
    for ln in (x.get("주택형별 공급·최고 분양가") or "").split("\n"):
        m = re.match(r"\s*(\d+)(\w*):\s*(.*?)세대, (?:최고|공급금액) (.+)", ln)
        if m:
            g, s = re.search(r"일반 (\d+)", m.group(3)), re.search(r"특공 (\d+)", m.group(3))
            out.append({"t": m.group(1) + m.group(2), "area": int(m.group(1)), "gen": int(g.group(1)) if g else 0, "sp": int(s.group(1)) if s else 0, "price": man(m.group(4))})
    return out


_T = None


SIDO = {"서울특별시": "서울", "경기도": "경기", "인천광역시": "인천", "부산광역시": "부산", "대구광역시": "대구", "광주광역시": "광주", "대전광역시": "대전", "울산광역시": "울산"}
AREA_NM = {"서울": "서울", "경기": "경기", "인천": "인천"}


def here(d, text):
    """주소·시군구 이름이 이 공고와 같은 시·도 + 시·군·구인가 (서구↔달서구, 인천 중구↔대전 중구를 섞지 않게)."""
    for a, b in SIDO.items():
        text = text.replace(a, b)
    w = text.replace("특례시", "시").split()
    sg = (d["region"].get("sigungu") or "").replace("특례시", "시").split()
    return bool(sg) and bool(w) and w[0] == d["region"]["sido"] and sg[0] in w[:4]


def dong_of(addr):
    m = re.search(r"(?<![가-힣0-9])([가-힣]+\d*(?:동(?:\d*가)?|리|읍|면))(?=[\s,)(·]|$)", re.sub(r"\S*[시군구](?=\s)", "", addr))
    L = re.findall(r"(?<![가-힣0-9])([가-힣]+\d*(?:동(?:\d*가)?|가|리))(?=[\s,)(·]|$)", addr)
    return L[0] if L else (m.group(1) if m else "")


def _rt(kind):
    """전체 실거래에 매주 새로 받는 최근 석 달(data/rt_recent)을 겹쳐 쓴다 (2026-12-25 — 한 달 묵은 자료만 보던 것)."""
    d = json.load(gzip.open(D / f"analysis/rt_{kind}.json.gz"))
    f = D.parents[1] / f"data/rt_recent/{kind}.json.gz"
    if f.exists():
        n = json.load(gzip.open(f))
        if n["fetched"] > d["fetched"] and int(n["from"]) <= int(d["fetched"].replace("-", "")[:6]):   # 빈 달이 없을 때만
            return [r for r in d["rows"] if r[4] < int(n["from"]) * 100] + n["rows"]
    return d["rows"]


def _load():
    global _T
    if _T is None:
        _T = _rt("trade")
    return _T


def trades(d, dong, areas, months=6, tol=7):
    """같은 시군구·동의 비슷한 면적 → 단지·면적별 최근 여섯 달 가운데값(만원). 직거래는 뺀다."""
    last = max(r[4] for r in _load()); lo = int((dt.date(last // 10000, last // 100 % 100, 1) - dt.timedelta(days=30 * months)).strftime("%Y%m%d"))
    g = {}
    for r in _T:
        if r[1] == dong and r[4] >= lo and not r[8] and any(abs(r[3] - a) <= tol for a in areas) and here(d, r[0]):
            g.setdefault((r[2], round(r[3])), []).append(r)
    return sorted(({"name": k[0], "area": k[1], "date": f"{str(min(x[4] for x in v))[:4]}.{str(min(x[4] for x in v))[4:6]}~{str(max(x[4] for x in v))[4:6]}월", "built": v[0][5],
                    "price": st.median(x[7] for x in v), "n": len(v), "lo": min(x[7] for x in v), "hi": max(x[7] for x in v)} for k, v in g.items()), key=lambda c: -c["built"])


def trades_all(d, area, months=8, tol=7):
    """검수용: 같은 시군구 비슷한 면적의 최근 거래 금액 전체(만원)."""
    lo = int((TODAY - dt.timedelta(days=30 * months)).strftime("%Y%m%d"))
    return {r[7] for r in _load() if r[4] >= lo and abs(r[3] - area) <= tol and here(d, r[0])}


def medians(d, area, months=6, tol=7):
    """검수용: 같은 시군구 단지·면적별 최근 여섯 달 가운데값(직거래 제외, 만원)."""
    lo, g = int((TODAY - dt.timedelta(days=30 * months + 5)).strftime("%Y%m%d")), {}
    for r in _load():
        if r[4] >= lo and not r[8] and abs(r[3] - area) <= tol and here(d, r[0]):
            g.setdefault((r[2], round(r[3])), []).append(r[7])
    return {st.median(v) for v in g.values()}


def named(d, area, text, months=13, tol=7):
    """검수용: 글에 이름이 나온 단지의 거래 금액과 최근 여섯 달·한 해 가운데값(만원)."""
    sq = lambda s: re.sub(r"[^0-9A-Za-z가-힣]", "", re.sub(r"\\(.*?\\)", "", s or ""))
    T, g, v = sq(text), {}, set()
    lo = int((TODAY - dt.timedelta(days=30 * months)).strftime("%Y%m%d")); half = int((TODAY - dt.timedelta(days=185)).strftime("%Y%m%d"))
    for r in _load():
        if r[4] >= lo and abs(r[3] - area) <= tol and here(d, r[0]):
            g.setdefault((r[2], round(r[3])), []).append(r)
    for (n, _), rs in g.items():
        if len(sq(n)) >= 2 and sq(n) in T:
            v |= {r[7] for r in rs}
            for sub in ([r for r in rs if not r[8]], [r for r in rs if not r[8] and r[4] >= half], rs):
                if sub:
                    v.add(round(st.median(r[7] for r in sub)))
    if "전세" in text or "월세" in text or "보증금" in text:
        global _R
        _R = _R or _rt("rent")
        v |= {r[q] for r in _R if r[4] >= lo and abs(r[3] - area) <= tol and here(d, r[0]) and len(sq(r[2])) >= 2 and (sq(r[2]) in T or sq(re.sub(r"\\(.*?\\)", "", d.get("complex") or d["title"]))[:7] in sq(r[2])) for q in (7, 8)}
    return v


def signals(k, x, d):
    S, facts = [], {}
    ts = types(x)
    add = lambda name, score, why: S.append([name, score, why])
    if not ts:
        return S, facts
    date = lambda s: dt.date.fromisoformat(s[:10]) if s else None
    top = max(ts, key=lambda t: t["gen"] + t["sp"])
    gen, sp = sum(t["gen"] for t in ts), sum(t["sp"] for t in ts)
    units = gen + sp
    # 가격 비교 (rt_trade: 만원)
    dong = dong_of(x["공급위치"]); sgg = d["region"].get("sigungu") or ""
    comps = trades(d, dong, {t_["area"] for t_ in ts})
    facts["비교"] = comps[:10]
    # 이미 지은 단지면 그 단지 자체의 거래가 옆 단지보다 먼저다 (2026-12-25 영등포자이 취소분에서 놓쳤던 것)
    sq = lambda s: re.sub(r"[^0-9A-Za-z가-힣]", "", re.sub(r"\(.*?\)", "", s or ""))
    me = sq(d.get("complex") or x["주택명"])
    mine = sorted((r for r in _load() if len(me) >= 4 and me in sq(r[2]) and not r[8] and here(d, r[0])), key=lambda r: r[4])
    for size in sorted({round(t_["area"]) for t_ in ts}):
        m = [r for r in mine if abs(r[3] - size) <= 2 and r[4] >= int((TODAY - dt.timedelta(days=365)).strftime("%Y%m%d"))]
        if m:
            mid = st.median(r[7] for r in m); near_t = [t_ for t_ in ts if abs(t_["area"] - size) <= 2]
            add("같은단지", 97, f"{size}㎡ 분양가 {' · '.join(t_['t'] + ' ' + won(t_['price']) for t_ in near_t)} ↔ 이 단지 실거래 가운데값 {won(mid)} (1년 {len(m)}건, {won(min(r[7] for r in m))}~{won(max(r[7] for r in m))}, 마지막 {str(m[-1][4])[:4]}.{str(m[-1][4])[4:6]}) → 최고가끼리 {won(abs(max(t_['price'] for t_ in near_t) - max(r[7] for r in m)))} {'높음' if max(t_['price'] for t_ in near_t) > max(r[7] for r in m) else '낮음'}")
    comps = [c for c in comps if abs(c["area"] - top["area"]) <= 7 and me not in sq(c["name"])]
    new = [c for c in comps if c["built"] >= TODAY.year - 12 and c["n"] >= 2] or [c for c in comps if c["n"] >= 2][:2]
    if new:
        ref = sorted(new, key=lambda c: (-c["n"]))[0]
        per = lambda p, a: p / a
        diff = top["price"] - ref["price"]; pct = per(top["price"], top["area"]) / per(ref["price"], ref["area"]) - 1
        why = f"{top['t']} 최고 {won(top['price'])} ↔ {ref['name']} {ref['area']:.0f}㎡({ref['built']}년) 가운데값 {won(ref['price'])}({ref['date']} {ref['n']}건) → {won(abs(diff))} {'높음' if diff > 0 else '낮음'}, 1㎡로는 {pct:+.0%}"
        add("비싼값" if pct > .1 else "싼값" if pct < -.1 else "비슷한값", min(95, 45 + abs(pct) * 110) if abs(pct) > .1 else 35, why)
    ann, con = date(x["당첨자 발표"]), date((x["계약"] or "").split(" ~ ")[0])
    mv = re.match(r"(\d{4})년 (\d+)월", x.get("입주 예정") or "")
    if con and mv:
        mon = (int(mv.group(1)) - con.year) * 12 + int(mv.group(2)) - con.month
        if mon <= 14:
            add("현금", 88 - max(0, mon) * 2, f"계약 {con} → 입주 예정 {x['입주 예정']} ({max(0, mon)}개월), {top['t']} 최고 {won(top['price'])}")
        if mon >= 40:
            add("긴기다림", 40 + min(25, mon - 40), f"계약 {con} → 입주 예정 {x['입주 예정']} ({mon}개월)")
    if ann and con and (con - ann).days <= 5:
        add("급한계약", 72 - (con - ann).days * 4, f"발표 {ann} → 계약 {con} ({(con - ann).days}일)")
    P = [t["price"] for t in ts]
    for line, lim in ((250000, "2억원"), (150000, "4억원")):
        if d["region"]["sido"] in ("서울", "경기", "인천") and min(P) <= line < max(P) or min(P) > 250000 and line == 250000:
            add("대출선", 78 if line == 250000 else 66, f"{won(line)}을 넘으면 주담대 한도 {lim}(수도권·규제지역, 가이드 dsr-ltv-dti) · 최저 {won(min(P))} ~ 최고 {won(max(P))}")
            break
    if units <= 6:
        add("몇채뿐", 74, f"모두 {units}세대: " + ", ".join(f"{t['t']} {'특공' if t['sp'] else '일반'} {t['gen'] + t['sp']}세대 {won(t['price'])}" for t in ts))
    if units > 20 and sp / units >= .5:
        add("특공많음", 38 + sp / units * 40, f"특별공급 {sp} · 일반공급 {gen} (특공 {sp / units:.0%}), 특공 접수 {x.get('특별공급 접수') or '공고문 확인'}")
    q = [(t["price"] / t["area"], t) for t in ts]
    a, b = min(q, key=lambda v: v[0]), max(q, key=lambda v: v[0])
    if len(ts) >= 3 and b[0] / a[0] >= 1.1:
        add("타입차", 48 + min(25, (b[0] / a[0] - 1) * 80), f"1㎡값이 {a[1]['t']} {a[0]:.0f}만원 ~ {b[1]['t']} {b[0]:.0f}만원 ({b[0] / a[0] - 1:+.0%})")
    try:
        import after
        rs = [r for r in after.rounds(d.get("complex") or x["주택명"]) if r["date"] <= x["모집공고일"]]
        if len(rs) >= 2 and rs[0]["kind"] == "첫 분양" and rs[0]["units"] > units:
            add("재등장", 70 + min(25, units / rs[0]["units"] * 40), " → ".join(f"{r['date'][:7]} {r['units']}세대" + (f"({r['rate']:g}대 1)" if r.get("rate") else "") for r in rs))
    except Exception as e:
        facts["재등장 확인 실패"] = str(e)
    near = []
    for y in rows().values():
        c = re.search(r"평균 약 ([\d.]+)대 1", y.get("경쟁률(청약홈 공식)") or "")
        if c and here(d, y["공급위치"]) and y["주택관리번호"] != k and y["접수 종료"] >= str(TODAY - dt.timedelta(days=75)):
            near.append((y["접수 종료"], y["주택명"], y["구분"], float(c.group(1))))
    if near:
        near.sort(reverse=True); facts["동네 결과"] = near[:5]
        v = near[0][3]
        add("동네수요", 58 if v < 1 or v > 15 else 40, " · ".join(f"{n[1]}({n[2]}) {n[3]:g}대 1" for n in near[:3]))
    return S, facts


def _ym(back):
    d = dt.date(int(_last[:4]), int(_last[4:6]), 15) - dt.timedelta(days=30 * back)
    return int(d.strftime("%Y%m00"))


_R, _last = None, ""


def area(d, x, size):
    """지역 재료: 시세 흐름·전세가율·거래량·아파트 나이·앞으로 입주 물량 (국토부 실거래·청약홈 공고, 저장소 자료)."""
    global _R, _last
    _load()
    sg = (d["region"].get("sigungu") or "").split()
    addr = (x or {}).get("공급위치") or d.get("address") or ""
    dong = dong_of(addr)
    if not sg:
        return []
    name = d["region"]["sido"] + " " + " ".join(sg); out = []
    A = [r for r in _T if here(d, r[0])]
    if not A:
        return []
    _last = str(max(r[4] for r in A))
    if int(_last[6:]) < 28:   # 신고 기한이 30일 — 달 중간에 받은 자료면 그 달과 앞 달이 덜 차 있어 두 달을 뺀다
        p = dt.date(int(_last[:4]), int(_last[4:6]), 1) - dt.timedelta(days=1); _last = p.strftime("%Y%m%d")
    now, end = _ym(3), _ym(0)   # 마지막 달은 신고가 덜 들어와 뺀 석 달
    y1, y1e = now - 10000, end - 10000
    for lab, S in ((f"{sg[-1]} {dong}", [r for r in A if r[1] == dong]), (name, A)):
        a, b = {}, {}
        for r in S:
            if 40 <= r[3] <= 90:
                (a if now <= r[4] < end else b if y1 <= r[4] < y1e else {}).setdefault((r[2], round(r[3] / 5)), []).append(r[7] / r[3])
        k = [st.median(a[c]) / st.median(b[c]) - 1 for c in a if c in b]
        if len(k) >= 5:
            out.append(f"시세 흐름 — {lab}: 최근 석 달과 1년 전에 모두 거래된 단지·면적 {len(k)}묶음의 가운데값 {st.median(k):+.1%} ({now // 100 % 100}~{end // 100 % 100 - 1 or 12}월)"); 
            if lab != name and len(k) >= 12:
                continue
    n1, n0 = sum(now <= r[4] < end for r in A), sum(y1 <= r[4] < y1e for r in A)
    if n0 >= 30:
        out.append(f"거래량 — {name}: 최근 석 달 {n1}건, 1년 전 같은 때 {n0}건 ({n1 / n0 - 1:+.0%})")
    D_ = {r[2]: r[5] for r in A if r[1] == dong and r[5]}
    if len(D_) >= 4:
        ys = sorted(D_.values()); out.append(f"아파트 나이 — {dong} 거래 단지 {len(ys)}곳의 준공 가운데값 {ys[len(ys) // 2]}년, 2020년 이후 준공 {sum(y >= 2020 for y in ys)}곳")
    if _R is None:
        _R = _rt("rent")
    half = _ym(5); tr, je = {}, {}
    for r in A:
        if r[4] >= half and abs(r[3] - size) <= 8 and (r[1] == dong or not dong):
            tr.setdefault((r[2], round(r[3])), []).append(r[7])
    for r in _R:
        if r[4] >= half and r[1] == dong and not r[8] and here(d, r[0]) and abs(r[3] - size) <= 8:
            je.setdefault((r[2], round(r[3])), []).append(r[7])
    q = [st.median(je[c]) / st.median(tr[c]) for c in tr if c in je]
    if len(q) >= 3:
        out.append(f"전세가율 — {dong} {size}㎡ 안팎 {len(q)}곳 가운데값 {st.median(q):.0%} (매매가 대비 전세 보증금, 최근 6개월)")
    H = {r["HOUSE_MANAGE_NO"]: r for r in json.loads((D / "analysis/apt_hist.json").read_text())}
    s = collections.Counter(); big = []
    for r in H.values():
        ym = str(r.get("MVN_PREARNGE_YM") or "")
        if here(d, r.get("HSSPLY_ADRES") or "") and ym >= TODAY.strftime("%Y%m"):
            s[ym[:4]] += int(r["TOT_SUPLY_HSHLDCO"]); big.append((int(r["TOT_SUPLY_HSHLDCO"]), r["HOUSE_NM"], ym))
    if s:
        out.append(f"앞으로 입주 — {sg[0]}: " + ", ".join(f"{y}년 {n:,}세대" for y, n in sorted(s.items())) + " (2022년 이후 청약홈 분양 공고의 입주 예정) · 큰 곳: " + ", ".join(f"{n} {u:,}세대({m[:4]}.{m[4:]})" for u, n, m in sorted(big, reverse=True)[:3]))
    return out


def rental(d):
    """임대 재료: 누구에게 몇 집, 보증금·월세의 균형, 주변 월세, 대기자, 사는 기간."""
    out, rm = [], d.get("rent_models") or []
    eq = lambda r: (r.get("monthly") or 0) + (r.get("deposit") or 0) * .045 / 12
    if rm:
        t = {}
        for r in rm:
            t.setdefault(re.sub(r"^.*· ", "", r.get("target") or "-"), []).append(r)
        out.append("계층별 — " + ", ".join(f"{k} {len({x['type'] for x in v})}타입" for k, v in list(t.items())[:7]))
        a, b = min(rm, key=eq), max(rm, key=eq)
        for lab, r in (("가장 가벼운 집", a), ("가장 무거운 집", b)):
            out.append(f"{lab} — {r['type']} ({r.get('target', '')}) 보증금 {won(r['deposit'] / 1e4)} · 월 {r.get('monthly') or 0:,}원 → 보증금까지 월세로 치면 {eq(r) / 1e4:.0f}만원")
        big = max(rm, key=lambda r: r.get("units") or 0)
        out.append(f"가장 많이 뽑는 타입 — {big['type']} {big.get('units')}명 / 한 자리 타입 {len({r['type'] for r in rm if r.get('units') == 1})}개 / 전체 타입 {len({r['type'] for r in rm})}개")
    try:
        sys.path.insert(0, str(SITE.parent / "tools"))
        import rentcmp
        c = rentcmp.calc(json.loads((D / f"nearby/{d['key']}.json").read_text()))
        if c:
            out.append(f"주변 월세 — {c['scope']} 비슷한 크기 {c['n']}곳의 {c['pct']}% (보증금 연 4.5% 환산, 우리 {c['mine'] / 1e4:.0f}만 / 주변 {c['med'] / 1e4:.0f}만)")
    except Exception:
        pass
    if d.get("lease"):
        out.append(f"사는 기간 — {d['lease']}")
    f = D / f"notice_text/{d['key']}.txt"
    if f.exists():
        T = f.read_text()
        for w in ("대기자", "공가", "주거약자용", "최장", "할증", "전환보증금", "우선공급"):
            ls = [re.sub(r"\s+", " ", l).strip() for l in T.split("\n") if w in l]
            if ls:
                out.append(f"공고문 '{w}' {len(ls)}줄 — 예: {min(ls, key=lambda l: abs(len(l) - 70))[:110]}")
    return out


def recent(n=8):
    L = []
    for f in glob.glob(str(D / "apt/*.json")):
        d = json.loads(Path(f).read_text()); a = d.get("analysis")
        if a and a.get("paras"):
            L.append((a.get("made", ""), d["key"], a["h"], re.split(r"(?<=[.?])\s", a["paras"][0])[0]))
    for m, k, h, s in sorted(L, reverse=True)[:n]:
        print(f"  {m} {k} | {h} | {s}")


def main():
    X, args = rows(), sys.argv[1:]
    if "--recent" in args:
        return recent()
    keys = [a for a in args if not a.startswith("-")]
    if "--todo" in args:
        for f in sorted(glob.glob(str(D / "apt/*.json"))):
            d = json.loads(Path(f).read_text())
            if d["key"] in X and X[d["key"]]["접수 종료"] >= str(TODAY) and not d.get("analysis"):
                keys.append(d["key"])
    for k in keys:
        d = json.loads((D / f"apt/{k}.json").read_text())
        S, facts = signals(k, X[k], d) if k in X else ([], {})
        print(f"\n■ {k} {d['title']}")
        if not S:
            print("  숫자로 두드러진 것 없음(임대·자료 부족) — 공고문에서 이 공고에만 있는 내용을 찾을 것")
        for s in sorted(S, key=lambda s: -s[1]):
            print(f"  [{s[1]:.0f}] {s[0]}: {s[2]}")
        size = max(types(X[k]), key=lambda t: t["gen"] + t["sp"])["area"] if k in X and types(X[k]) else 59
        for l in area(d, X.get(k), size) + (rental(d) if d["kind"] == "rental" else []):
            print("  ·", l)
        if facts.get("동네 결과"):
            print("  · 최근 동네 결과 —", ", ".join(f"{n[1]} {n[3]:g}대 1({n[0][5:]})" for n in facts["동네 결과"]))
        for c in facts.get("비교", [])[:8]:
            print(f"    · {c['name']} {c['area']}㎡ {c['built']}년 가운데값 {won(c['price'])} ({c['date']} {c['n']}건, {won(c['lo'])}~{won(c['hi'])})")


if __name__ == "__main__":
    main()
