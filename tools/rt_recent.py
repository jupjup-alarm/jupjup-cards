#!/usr/bin/env python3
"""최근 석 달 수도권 아파트 실거래 (2026-12-24) — 블로그 '아파트 이름' 글(cheongyak-note note/apt.py)용. 모델 없음.

  DATA_GO_KR_KEY=… python3 tools/rt_recent.py [--months 3]   (GitHub Actions: .github/workflows/rt-recent.yml, 주 1회)

→ data/rt_recent/trade.json.gz · rent.json.gz. 형식은 site/data/analysis/rt_*.json.gz 와 같고 "from"(첫 달)이 더 있다.
apt.py가 예전 자료(2025-01~2026-11)에서 이 달들을 빼고 새것으로 바꿔 쓴다. site/ 밖에 둬서 사이트는 다시 배포되지 않는다.
한 곳이라도 못 받으면 저장하지 않는다(거래가 빠진 채로 가운데값이 나오는 것을 막음).
"""
import datetime as dt
import gzip
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "site/tools"))
import analysis_rt as A  # noqa: E402


def main(a):
    n = int(a[a.index("--months") + 1]) if "--months" in a else 3
    k = A.key()
    today = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=9)).date()
    ms = []
    for i in range(n - 1, -1, -1):
        y, m = divmod(today.year * 12 + today.month - 1 - i, 12)
        ms.append(f"{y}{m + 1:02d}")
    lawd = {}
    for nm, c in dict(json.loads((A.SITE / "data/lawd.json").read_text(encoding="utf-8"))["codes"]).items():
        lawd.setdefault(c, nm.replace("화성특례시", "화성시"))
    lawd.update(A.OLD)
    out = ROOT / "data/rt_recent"
    out.mkdir(parents=True, exist_ok=True)
    for kind in ("trade", "rent"):
        jobs = [(c, nm, ym) for c, nm in lawd.items() for ym in ms]
        with ThreadPoolExecutor(4) as p:
            got = list(p.map(lambda j: A.rt(kind, j[0], j[2], k), jobs))
        bad = [j for j, (_, ok) in zip(jobs, got) if not ok]
        if bad:
            sys.exit(f"{kind}: {len(bad)}곳 실패 — 저장하지 않음 {bad[:5]}")
        seen, rows = set(), []
        for (c, nm, ym), (items, _) in zip(jobs, got):
            for it in items:
                if kind == "trade" and (it.get("cdealType") or "").strip() == "O":
                    continue
                day = int(f"{it.get('dealYear')}{int(it.get('dealMonth') or 0):02d}{int(it.get('dealDay') or 0):02d}")
                row = [nm, it.get("umdNm", ""), it.get("aptNm", ""), round(A.f(it.get("excluUseAr")), 2), day, int(A.f(it.get("buildYear"))), int(A.f(it.get("floor")))]
                row += ([int(A.f(it.get("dealAmount"))), 1 if "직거래" in (it.get("dealingGbn") or "") else 0] if kind == "trade"
                        else [int(A.f(it.get("deposit"))), int(A.f(it.get("monthlyRent"))), (it.get("contractType") or "")[:2]])
                sig = tuple(row[1:])
                if sig not in seen:
                    seen.add(sig)
                    rows.append(row)
        if len(rows) < 3000:
            sys.exit(f"{kind}: {len(rows)}건뿐 — 저장하지 않음")
        with gzip.open(out / f"{kind}.json.gz", "wt", encoding="utf-8") as g:
            json.dump({"fetched": today.isoformat(), "from": ms[0], "rows": rows}, g, ensure_ascii=False, separators=(",", ":"))
        print(kind, ms, len(rows), "건")


if __name__ == "__main__":
    main(sys.argv[1:])
