"""네이버에 우리 페이지가 몇 쪽이나 잡혔고 몇 위인지 재서 기록 (2026-12-25 사용자 결정 — 검색 노출 개선 효과 확인).

  python3 site/tools/rank_watch.py          # 매주 월요일 ⑦이 한 번 (약 20초, 공식 검색 API만)
기록: site/data/rank_watch.jsonl 한 줄 — {date, pages, found, by, kw:{검색어: 순위}, missing}
found = 페이지 제목을 그대로 검색했을 때 웹문서 30위 안에 그 주소가 나온 수. API 값이라 서치어드바이저 색인 수와 다를 수 있다(추세만 본다).
환경 변수 NAVER_CLIENT_ID·NAVER_CLIENT_SECRET (값은 출력하지 않음).
"""
import collections
import datetime as dt
import html
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

S = Path(__file__).resolve().parents[1]
LOG = S / "data/rank_watch.jsonl"
HEAD = ["줍줍 일정", "이번주 청약 일정", "줍줍 청약", "무순위 청약 일정", "청약 경쟁률", "로또 청약", "행복주택 모집 공고"]


def items(q, n):
    h = {"X-NCP-APIGW-API-KEY-ID": os.environ["NAVER_CLIENT_ID"], "X-NCP-APIGW-API-KEY": os.environ["NAVER_CLIENT_SECRET"]}
    for _ in range(3):
        r = requests.get("https://naverapihub.apigw.ntruss.com/search/v1/webkr", params={"query": q, "display": n}, headers=h, timeout=10)
        if r.status_code == 200:
            return [i["link"].rstrip("/") for i in r.json()["items"]]
    raise RuntimeError(f"검색 API {r.status_code}")


def main():
    if not os.environ.get("NAVER_CLIENT_ID"):
        sys.exit("네이버 검색 API 키가 환경에 없음 — 건너뜀")
    urls = []
    for f in sorted((S / "public").glob("sitemap-*.xml")):
        urls += re.findall(r"<loc>https://jupjupalarm\.com(/[^<]*)</loc>", f.read_text())
    title = lambda u: html.unescape(re.search(r"<title>(.*?)</title>", (S / "public" / u.lstrip("/") / "index.html").read_text(), re.S)[1])
    names = [json.loads(p.read_text())["name"] for p in sorted((S / "data/after").glob("*.json"))]
    pos = lambda q: next((i for i, l in enumerate(items(q, 50), 1) if "//jupjupalarm.com" in l), None)
    with ThreadPoolExecutor(6) as t:
        hit = dict(zip(urls, t.map(lambda u: f"https://jupjupalarm.com{u}".rstrip("/") in items(title(u), 30), urls)))
        kws = HEAD + [f"{n} 경쟁률" for n in names]
        kw = dict(zip(kws, t.map(pos, kws)))
    by = collections.defaultdict(lambda: [0, 0])
    for u, ok in hit.items():
        k = u.split("/")[1] or "홈"
        by[k][0] += ok
        by[k][1] += 1
    today = str((dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=9)).date())
    row = {"date": today, "pages": len(urls), "found": sum(hit.values()), "by": {k: f"{a}/{b}" for k, (a, b) in by.items()}, "kw": kw, "missing": [u for u, ok in hit.items() if not ok]}
    old = [json.loads(l) for l in LOG.read_text().splitlines()] if LOG.exists() else []
    old = [o for o in old if o["date"] != today]
    print(f"네이버에 잡힌 페이지 {row['found']}/{row['pages']}" + (f" (지난번 {old[-1]['date']} {old[-1]['found']}/{old[-1]['pages']})" if old else ""))
    print("순위:", {k: v for k, v in kw.items() if v} or "50위 안 없음")
    LOG.write_text("".join(json.dumps(o, ensure_ascii=False) + "\n" for o in old + [row]))


if __name__ == "__main__":
    main()
