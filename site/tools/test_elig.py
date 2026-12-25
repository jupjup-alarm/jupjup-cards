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
print("맞음", ok, "· 틀림", len(bad))
print("\n".join(bad))
sys.exit(1 if bad else 0)
