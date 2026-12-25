#!/usr/bin/env python3
"""법령 계산(site/elig.py)이 공고문에서 옮긴 실제 값과 맞는지 — 어긋나면 종료 코드 1."""
import json, re, sys
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SITE))
import elig

X = {x["주택관리번호"]: x for x in json.loads((SITE / "data/applyhome.json").read_text())["rows"]}
ok, bad = {}, []
yr = lambda s: ("없음" if re.search(r"없음|없어요", s) and not re.search(r"\d+년", s) else (re.search(r"(\d+)\s*(년|개월)", s) or [""])[0].replace(" ", ""))
for k, x in X.items():
    p = SITE / f"data/apt/{k}.json"
    f = elig.flags(x)
    if not f or not p.exists() or not (SITE / f"data/notice_text/{k}.txt").exists():
        continue
    d = json.loads(p.read_text()); v = elig.rules(f, d["region"].get("sigungu"))
    for r in d["eligibility"]:
        t = str(r[1])
        if "공고문 기준 적용" in t:
            continue
        parts = []
        if r[0].startswith("재당첨"):
            parts.append(("재당첨", yr(t)))
        if r[0].startswith("전매"):
            parts.append(("전매", yr(t.split("거주")[0])))
        if r[0].startswith("거주의무") or "거주의무 없음" in t:
            parts.append(("거주의무", "없음" if "없음" in t else yr(t)))
        if r[0].startswith("청약통장") and re.search(r"가입", t):
            m = re.search(r"가입 ?(기간 ?)?(\d+)\s*(년|개월)", t)
            if m and "1순위" in t:
                parts.append(("통장", {"12개월": "1년", "24개월": "2년"}.get(m.group(2) + m.group(3), m.group(2) + m.group(3))))
        for name, real in parts:
            mine = v.get(name)
            if not mine or not real:
                continue
            good = real in mine.replace("최대 ", "") if name != "거주의무" else (mine == "없음") == (real == "없음") or "까지" in mine
            if name == "전매" and "~" in mine:
                good = real in ("6개월", "1년")
            ok[name] = ok.get(name, 0) + good
            if not good:
                bad.append(f"{k} {x['주택명'][:20]} {name}: 계산 {mine} / 공고문 {real} ({t[:50]})")
n = 0
for k, x in X.items():                       # 공고문 첫 장 표를 읽은 값 ↔ 법령 계산
    p = SITE / f"data/notice_text/{k}.txt"
    f = elig.flags(x)
    if not p.exists() or not (SITE / f"data/apt/{k}.json").exists():
        continue
    r = elig.notice(p.read_text()); n += bool(r)
    if not f or not f["metro"] or not r.get("재당첨"):
        continue
    v = elig.rules(f, json.loads((SITE / f"data/apt/{k}.json").read_text())["region"].get("sigungu"))
    if not v:
        continue
    a, b = v["재당첨"], r["재당첨"].replace(" ", "")
    ok["표·재당첨"] = ok.get("표·재당첨", 0) + (a == b)
    if a != b:
        bad.append(f"{k} {x['주택명'][:20]} 재당첨: 계산 {a} / 공고문 표 {b}")
    y = yr(r["전매"]); g = y in v["전매"].replace("최대 ", "") or ("~" in v["전매"] and y in ("6개월", "1년")) or "소유권" in r["전매"]
    ok["표·전매"] = ok.get("표·전매", 0) + g
    if not g:
        bad.append(f"{k} {x['주택명'][:20]} 전매: 계산 {v['전매']} / 공고문 표 {r['전매']}")
    g = (v["거주의무"] == "없음") == (r["거주의무"] == "없음") or "까지" in v["거주의무"]
    ok["표·거주의무"] = ok.get("표·거주의무", 0) + g
    if not g:
        bad.append(f"{k} {x['주택명'][:20]} 거주의무: 계산 {v['거주의무']} / 공고문 표 {r['거주의무']}")
import re as _re
nz = lambda s: _re.sub(r"\(.*?\)|\s|무순위|임의공급|잔여세대|\d+차", "", s or "")
for k, x in X.items():                       # 무순위: 첫 분양의 규제 정보로 계산한 값 ↔ 공고문 표
    p = SITE / f"data/notice_text/{k}.txt"
    if elig.flags(x) or not p.exists():
        continue
    fr = [y for y in X.values() if nz(y["주택명"]) == nz(x["주택명"]) and elig.flags(y)]
    r = elig.notice(p.read_text())
    if not fr or not r.get("재당첨"):
        continue
    got = elig.fill([["재당첨 제한", "공고문 기준 적용"], ["전매 제한", "공고문 기준 적용"], ["거주의무", "공고문 기준 적용"]], x, x["공급위치"].split()[1], fr[0])
    for name, g, real in zip(("재당첨", "전매", "거주의무"), got, (r["재당첨"], r["전매"], r["거주의무"])):
        good = real in g[1] or ("~" in g[1] and real in ("6개월", "1년")) or (name == "거주의무" and "까지" in g[1])
        ok["무순위·" + name] = ok.get("무순위·" + name, 0) + good
        if not good:
            bad.append(f"{k} {x['주택명'][:20]} 무순위 {name}: 계산 {g[1]} / 공고문 {real}")
print("공고문 표를 읽은 공고", n)
print("맞음", ok, "· 틀림", len(bad))
print("\n".join(bad))
sys.exit(1 if bad else 0)
