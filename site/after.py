"""분양 그 후 (/after/) — 2026-12-25 시안: 한 단지의 첫 분양부터 무순위·임의공급까지 모든 회차를 한 쪽에 잇는다.

원고: site/data/after/<slug>.json — {slug, name, match(단지명 찾는 글자), title, dek, card, answer, read:[[소제목,[문단…]]], related}
회차·세대수·경쟁률·가격은 코드가 청약홈 자료(applyhome.json · analysis/raw.json · apt_hist.json)에서 모은다 — 손으로 적지 않는다.
2026-12-25 사용자 승인으로 공개. 글(read)은 단지마다 다른 사실로 직접 쓴다 — 숫자만 바꾼 같은 문장으로 단지를 늘리지 않는다.
"""
import json, re
from pathlib import Path

from guides import og_article

D = Path(__file__).resolve().parent / "data"
sq = lambda s: re.sub(r"\s", "", str(s or ""))


def rounds(match):
    raw = json.loads((D / "analysis/raw.json").read_text())
    ah = json.loads((D / "applyhome.json").read_text())["rows"]
    got = {}
    for r in json.loads((D / "analysis/apt_hist.json").read_text()) + raw["apt"] + raw["remndr"]:
        if sq(match) in sq(r.get("HOUSE_NM")) and r.get("HOUSE_SECD_NM") != "불법행위 재공급":
            got.setdefault(r["HOUSE_MANAGE_NO"], {"no": r["HOUSE_MANAGE_NO"], "date": r["RCRIT_PBLANC_DE"], "units": int(r["TOT_SUPLY_HSHLDCO"]), "name": r["HOUSE_NM"],
                                                  "kind": "첫 분양" if r.get("HOUSE_SECD_NM") == "APT" else r.get("HOUSE_SECD_NM")})
    for x in ah:
        if sq(match) in sq(x["주택명"]) and "불법행위" not in x.get("원본(JSON)", ""):
            g = got.setdefault(x["주택관리번호"], {"no": x["주택관리번호"], "date": x["모집공고일"], "units": int(x["공급규모(세대)"]), "name": x["주택명"],
                                              "kind": "첫 분양" if x["구분"].startswith("APT") else x["구분"].split("·")[0]})
            m = re.search(r"평균 약\s*([\d.]+)대 1", x.get("경쟁률(청약홈 공식)") or "")
            if m:
                g["rate"] = float(m.group(1))
            p = re.findall(r"(?:최고|공급금액) (?:(\d+)억)?([\d,]*)만?원", x["주택형별 공급·최고 분양가"])
            if p:
                g["price"] = max(int(a or 0) * 10000 + int((b or "0").replace(",", "") or 0) for a, b in p)
    for g in got.values():   # 1순위 평균 경쟁률 = 1순위 접수 합 ÷ 일반공급 합
        s, q = {}, 0
        for r in raw["cmpet"].get(g["no"]) or []:
            if r["SUBSCRPT_RANK_CODE"] == 1:
                s[r["HOUSE_TY"]] = r["SUPLY_HSHLDCO"]
                q += int(r["REQ_CNT"]) if str(r["REQ_CNT"]).isdigit() else 0
        if s and sum(s.values()):
            g["rate"] = round(q / sum(s.values()), 1)
    out = sorted(got.values(), key=lambda g: g["date"])
    for g in out:
        m = re.search(r"\((\d+)차\)", g["name"])
        if g["kind"] == "첫 분양" and "취소분" in g["name"]:
            g["kind"] = "조합원 취소분"
        b = re.search(r"\b(A[ABC]?-?\d+)(?:BL|블록|\)|\b)", g["name"])   # 두 블록을 함께 다루는 단지는 블록 이름을 붙인다
        g["block"] = b.group(1) if b else ""
        g["label"] = g["kind"] + (f" {m.group(1)}차" if m else "")
    if len({g["block"] for g in out if g["block"]}) > 1:
        for g in out:
            g["label"] += f" {g['block']}" if g["block"] else ""
    else:
        for g in out:
            g["block"] = ""
    return out


def links():
    """공고번호 → 분양 그 후 주소 (공고 상세에서 연결)."""
    out = {}
    for p in sorted((D / "after").glob("*.json")):
        g = json.loads(p.read_text())
        out.update({r["no"]: f"/after/{g['slug']}/" for r in rounds(g["match"])})
    return out


def won(m):
    return (f"{m // 10000}억" + (f"{m % 10000:,}만원" if m % 10000 else "원")) if m else "—"


def cards():
    """홈·지역 페이지용 목록 — 최근 공고가 있는 단지부터."""
    global _C
    try:
        return _C
    except NameError:
        pass
    L = []
    for p in sorted((D / "after").glob("*.json")):
        g = json.loads(p.read_text())
        L.append({"url": f"/after/{g['slug']}/", "name": g["name"], "area": g["area"], "title": g["title"], "last": rounds(g["match"])[-1]["date"]})
    _C = sorted(L, key=lambda x: x["last"], reverse=True)
    return _C


def deals(match):
    """이 단지가 이미 지어졌으면 최근 1년 매매를 면적별로 — [(면적, 건수, 가운데값, 최저, 최고, 마지막 달)] (만원, 직거래 제외)."""
    import statistics as st, sys
    sys.path.insert(0, str(D.parent / "tools"))
    import facts as F
    norm = lambda s: re.sub(r"[^0-9A-Za-z가-힣]", "", re.sub(r"\(.*?\)", "", s or ""))
    global _BY   # 단지마다 거래 전체를 다시 훑지 않게 이름별로 한 번만 묶는다 (빌드 시간의 절반을 쓰던 것)
    if "_BY" not in globals():
        lo, raw_ = int(str(F.TODAY).replace("-", "")) - 10000, {}
        for r in F._load():
            if r[4] >= lo and not r[8]:
                raw_.setdefault(r[2], []).append(r)
        _BY = [(norm(n), v) for n, v in raw_.items()]
    k, g = norm(match), {}
    for n, v in _BY if len(k) >= 5 else []:
        if k in n:
            for r in v:
                g.setdefault(round(r[3]), []).append(r)
    return [(a, len(v), round(st.median(x[7] for x in v)), min(x[7] for x in v), max(x[7] for x in v), max(x[4] for x in v)) for a, v in sorted(g.items())]


def build(E, write, common, today):
    out = []
    for p in sorted((D / "after").glob("*.json")):
        g = json.loads(p.read_text())
        rs = rounds(g["match"])
        first, last = rs[0], rs[-1]
        near = lambda a, b: abs((__import__("datetime").date.fromisoformat(a["date"]) - __import__("datetime").date.fromisoformat(b["date"])).days) <= 10
        n1, n2 = (sum(r["units"] for r in rs if r is x or (x["block"] and r["block"] and r["block"] != x["block"] and near(r, x))) for x in (first, last))   # 같은 때 나온 다른 블록은 합친다
        g["url"], g["sec"], g["more_h"], g["tag"] = f"/after/{g['slug']}/", "분양 그 후", "다른 단지의 분양 그 후", g["area"]
        g["stat"] = {"big": f"{n1:,}→{n2:,}세대", "label": f"첫 분양 {first['date'][:7].replace('-', '.')} → 최근 공고 {last['date'][:7].replace('-', '.')} · 공고 {len(rs)}번 확인", "mini": f"{n2:,}세대", "short": f"처음 {n1:,}"}
        g["basis"] = f"청약홈 공고 {len(rs)}건"
        mx = max(r["units"] for r in rs)
        bars, table = [{"h": "공고마다 몇 세대가 나왔나", "paras": [], "bars": [{"label": f"{r['date'][2:4]}.{int(r['date'][5:7])} " + (re.search(r"\d+차", r["label"]) or [("분양" if r["kind"] == "첫 분양" else "취소분" if r["kind"] == "조합원 취소분" else "1차")])[0] + (f" {r['block']}" if r["block"] else ""), "value": r["units"], "text": f"{r['units']}세대", "pct": max(2, round(r["units"] / mx * 100))} for r in rs],
                          "note": "막대는 그때 공고에 나온 세대수예요. 앞 회차에서 계약된 수를 뜻하지는 않아요."},
                         {"h": f"{g['name']} 공고 기록", "paras": [], "table": {"cap": "모집공고일 순서 · 경쟁률은 청약홈 자료로 계산한 평균, —는 자료 없음", "head": ["공고", "세대", "평균 경쟁률", "최고 분양가"],
                          "rows": [[{"t": r["label"], "sub": r["date"].replace("-", "."), "u": f"/apt/{r['no']}/" if (D / f"apt/{r['no']}.json").exists() else ""}, f"{r['units']}", f"{r['rate']:g}대 1" if r.get("rate") else "—", won(r.get("price"))] for r in rs]}}]
        dl, deal = deals(g["match"]), None
        if dl:
            deal = ({"h": f"{g['name']}, 지금 얼마에 팔리나", "paras": [], "table": {"cap": "최근 1년 이 단지 매매 · 국토교통부 실거래가, 직거래 제외", "head": ["전용면적", "가운데값", "최저~최고", "건수"],
                                  "rows": [[{"t": f"{a}㎡", "sub": f"마지막 {str(m)[:4]}.{str(m)[4:6]}"}, won(mid), f"{won(lo)}~{won(hi)}" if lo != hi else won(lo), f"{c}건"] for a, c, mid, lo, hi, m in dl]}})
        # 짜임은 단지마다 다르게: layout에 글 절(0,1,2…)과 bars·table·deals 자리를 적는다. 없으면 글 → 표 → 글. 회차가 3번 이하면 막대는 표와 같은 말이라 뺀다.
        parts = {"table": table, "deals": deal, "bars": bars if len(rs) > 3 else None}
        parts.update({i: {"h": h, "paras": ps} for i, (h, ps) in enumerate(g["read"])})
        order = list(g.get("layout") or [0, "bars", 1, "table", "deals"])
        order += [k for k in [*range(len(g["read"])), "table", "deals"] if k not in order]
        g["sections"] = [parts[k] for k in order if parts.get(k)]
        g["method_h"] = "이렇게 모았어요"
        g["method"] = ["청약홈에 올라온 첫 분양·무순위·임의공급 공고를 단지 이름으로 찾아 공고일 순서로 이었어요.", "평균 경쟁률은 접수 건수를 공급 세대수로 나눈 값이에요. 첫 분양은 1순위만 계산했어요.", "불법행위로 다시 공급된 집은 성격이 달라 뺐어요."]
        g["caveat"] = "같은 세대가 여러 번 나왔는지, 왜 계약되지 않았는지는 청약홈 자료에 나오지 않아요. 새 공고가 나오면 이 기록에 이어서 붙여요."
        g.setdefault("published", "2026-12-25")
        g["updated"] = max(g["published"], last["date"])
        g["nos"] = [r["no"] for r in rs]
        out.append(g)
    if not out:
        return []
    out.sort(key=lambda g: g["updated"] + g["slug"], reverse=True)
    def others(g):   # 같은 지역부터, 목록에서 바로 다음 단지들 — 모든 단지가 고르게 링크를 받는다
        i = out.index(g)
        ring = out[i + 1:] + out[:i]
        return [x for x in ring if x["area"] == g["area"]][:3] + [x for x in ring if x["area"] != g["area"]]
    for g in out:
        title = f"{g['title']} · 줍줍알람"
        h = E.get_template("analysis.html").render(g=g, more=others(g)[:4], **common, page_url=g["url"], title=title, desc=g["dek"], og=og_article(g, "분양 그 후"),
                                                   crumb=[("홈", "/"), ("분양 그 후", "/after/"), (g["name"], "")], nav="analysis")
        write(g["url"], h, title, g["dek"], "page", g["updated"])
    title = "분양 그 후 — 청약 뒤 몇 세대가 다시 나왔나 · 줍줍알람"
    desc = "첫 분양 경쟁률부터 무순위·임의공급까지, 한 단지의 공고를 끝까지 이어서 기록해요."
    base = common.get("BASE", "https://jupjupalarm.com")
    ld = [{"@type": "BlogPosting", "headline": g["title"], "url": base + g["url"], "datePublished": g["published"], "dateModified": g.get("updated") or g["published"]} for g in out]
    h = E.get_template("analysis_index.html").render(posts=out, blog_ld=ld, idx_h="분양 그 후",
        idx_p="경쟁률이 높았던 단지도 다시 나와요. 첫 분양부터 무순위·임의공급까지 한 단지의 공고를 이어서 기록해요.",
        **common, page_url="/after/", title=title, desc=desc, og="/og-default.jpg", crumb=[("홈", "/"), ("분양 그 후", "")], nav="analysis")
    write("/after/", h, title, desc, "list", max(g["updated"] for g in out))
    return out
