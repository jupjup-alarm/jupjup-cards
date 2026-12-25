"""분양 그 후 (/after/) — 2026-12-25 시안: 한 단지의 첫 분양부터 무순위·임의공급까지 모든 회차를 한 쪽에 잇는다.

원고: site/data/after/<slug>.json — {slug, name, match(단지명 찾는 글자), title, dek, card, answer, read:[[소제목,[문단…]]], related}
회차·세대수·경쟁률·가격은 코드가 청약홈 자료(applyhome.json · analysis/raw.json · apt_hist.json)에서 모은다 — 손으로 적지 않는다.
2026-12-25 사용자 승인으로 공개. 글(read)은 단지마다 다른 사실로 직접 쓴다 — 숫자만 바꾼 같은 문장으로 단지를 늘리지 않는다.
"""
import json, re
from pathlib import Path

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
            p = re.findall(r"최고 (?:(\d+)억)?([\d,]*)만?원", x["주택형별 공급·최고 분양가"])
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
        g["label"] = g["kind"] + (f" {m.group(1)}차" if m else "")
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


def build(E, write, common, today):
    out = []
    for p in sorted((D / "after").glob("*.json")):
        g = json.loads(p.read_text())
        rs = rounds(g["match"])
        first, last = rs[0], rs[-1]
        g["url"], g["sec"], g["more_h"], g["tag"] = f"/after/{g['slug']}/", "분양 그 후", "다른 단지의 분양 그 후", g["area"]
        g["stat"] = {"big": f"{first['units']}→{last['units']}세대", "label": f"첫 분양 {first['date'][:7].replace('-', '.')} → 최근 공고 {last['date'][:7].replace('-', '.')} · 공고 {len(rs)}번 확인", "mini": f"{last['units']}세대", "short": f"처음 {first['units']}"}
        g["basis"] = f"청약홈 공고 {len(rs)}건"
        mx = max(r["units"] for r in rs)
        g["sections"] = [{"h": "공고마다 몇 세대가 나왔나", "paras": [], "bars": [{"label": f"{r['date'][2:4]}.{int(r['date'][5:7])} " + (re.search(r"\d+차", r["label"]) or [("분양" if r["kind"] == "첫 분양" else "1차")])[0], "value": r["units"], "text": f"{r['units']}세대", "pct": max(2, round(r["units"] / mx * 100))} for r in rs],
                          "note": "막대는 그때 공고에 나온 세대수예요. 앞 회차에서 계약된 수를 뜻하지는 않아요."},
                         {"h": "회차별 기록", "paras": [], "table": {"cap": "모집공고일 순서 · 경쟁률은 청약홈 자료로 계산한 평균, —는 자료 없음", "head": ["공고", "세대", "평균 경쟁률", "최고 분양가"],
                          "rows": [[{"t": r["label"], "sub": r["date"].replace("-", ".")}, f"{r['units']}", f"{r['rate']:g}대 1" if r.get("rate") else "—", won(r.get("price"))] for r in rs]}}]
        g["sections"] += [{"h": h, "paras": ps} for h, ps in g["read"]]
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
    for g in out:
        title = f"{g['title']} · 줍줍알람"
        h = E.get_template("analysis.html").render(g=g, more=[x for x in out if x is not g][:4], **common, page_url=g["url"], title=title, desc=g["dek"], og="/og-default.jpg",
                                                   crumb=[("홈", "/"), ("분양 그 후", "/after/"), (g["name"], "")], nav="analysis")
        write(g["url"], h, title, g["dek"], "page", g["updated"])
    title = "분양 그 후 — 청약 뒤 몇 세대가 다시 나왔나 · 줍줍알람"
    desc = "첫 분양 경쟁률부터 무순위·임의공급까지, 한 단지의 공고를 끝까지 이어서 기록해요."
    base = common.get("BASE", "https://jupjupalarm.com")
    ld = [{"@type": "BlogPosting", "headline": g["title"], "url": base + g["url"], "datePublished": g["published"]} for g in out]
    h = E.get_template("analysis_index.html").render(posts=out, blog_ld=ld, idx_h="분양 그 후",
        idx_p="경쟁률이 높았던 단지도 다시 나와요. 첫 분양부터 무순위·임의공급까지 한 단지의 공고를 이어서 기록해요.",
        **common, page_url="/after/", title=title, desc=desc, og="/og-default.jpg", crumb=[("홈", "/"), ("분양 그 후", "")], nav="analysis")
    write("/after/", h, title, desc, "list", max(g["updated"] for g in out))
    return out
