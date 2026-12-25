"""IndexNow — 새로 열렸거나 본문이 바뀐 검색 대상 페이지만 네이버·빙·얀덱스에 알림.

2026-12-25 다시 만듦. 예전 판은 (1) 배포가 끝나기 전에 보내 새 공고가 404일 때 알렸고(오늘 79분 먼저), (2) 머리글 날짜만 바뀐 페이지와
noindex 페이지까지 하루 413개씩 보냈고, (3) 새 푸시가 겹치면 앞 실행이 취소돼 주소가 사라졌다.
이제 저장소가 아니라 **지금 열려 있는 사이트의 사이트맵**을 본다: 사이트맵에 있으면 이미 배포됐고 검색 대상이다. 지난번에 알린 lastmod와 달라진 것만 보낸다.

  python3 site/tools/indexnow.py --state <상태.json> [--wait 분] [--dry]
--wait: 이번 커밋의 사이트맵이 라이브에 올라올 때까지 기다리는 최대 시간. 넘으면 지금 열린 것까지만 보내고, 나머지는 다음 실행(30분마다)이 보낸다.
"""
import json
import re
import sys
import time
from pathlib import Path

import requests

BASE, HOST = "https://jupjupalarm.com", "jupjupalarm.com"
ROOT = Path(__file__).resolve().parents[2]
ENDPOINTS = {"naver": "https://searchadvisor.naver.com/indexnow", "bing": "https://api.indexnow.org/indexnow", "yandex": "https://yandex.com/indexnow"}
LOC = re.compile(r"<loc>(.*?)</loc>(?:<lastmod>(.*?)</lastmod>)?")


def get(url):
    r = requests.get(url, timeout=30, headers={"Cache-Control": "no-cache", "User-Agent": "jupjupalarm-indexnow"})
    r.raise_for_status()
    return r.text


def live():
    """라이브 사이트맵 → {주소: lastmod}"""
    out = {}
    for sm, _ in LOC.findall(get(f"{BASE}/sitemap.xml")):
        out.update(LOC.findall(get(sm)))
    return out


def committed():
    out = {}
    for f in (ROOT / "site/public").glob("sitemap-*.xml"):
        out.update(LOC.findall(f.read_text(encoding="utf-8")))
    return out


def todo(now, sent):
    """(보낼 주소, 사라진 주소) — 사라진 것은 noindex·삭제라 한 번만 알려 준다."""
    return sorted(u for u, m in now.items() if sent.get(u) != m), sorted(set(sent) - set(now))


def keys():
    """키 파일(여러 개면 모두) — 빙이 11월부터 옛 키를 403으로 거절해 새 키를 더했다. 엔진마다 통하는 키를 쓴다."""
    ks = [p.stem for p in (ROOT / "site/static").glob("*.txt") if re.fullmatch(r"[0-9a-f]{32}", p.stem) and p.read_text().strip() == p.stem]
    ok = []
    for k in ks:
        try:
            if get(f"{BASE}/{k}.txt").strip() == k:
                ok.append(k)
        except requests.RequestException:
            pass
    return ok


def send(ep, urls, ks):
    for k in ks:
        try:
            r = requests.post(ep, json={"host": HOST, "key": k, "keyLocation": f"{BASE}/{k}.txt", "urlList": urls}, timeout=30,
                              headers={"Content-Type": "application/json; charset=utf-8"})
        except requests.RequestException as e:
            print("   연결 실패", type(e).__name__)
            continue
        print("  ", ep, r.status_code, "키", k[:4], r.text[:90].replace("\n", " ") if r.status_code >= 300 else "")
        if r.status_code in (200, 202):
            return True
    return False


def main(a):
    opt = lambda f, d=None: a[a.index(f) + 1] if f in a else d
    if not opt("--state"):
        sys.exit(__doc__)
    sf = Path(opt("--state"))
    state = json.loads(sf.read_text()) if sf.exists() else {}
    end = time.time() + 60 * float(opt("--wait", 0))
    want = committed() if "--wait" in a else {}
    now = live()
    while want and now != want and time.time() < end:
        time.sleep(45)
        now = live()
    if want:
        print("배포 확인:", "이번 커밋이 열림" if now == want else "아직 이전 배포 — 열린 것까지만 보냄")
    if not now:
        sys.exit("사이트맵이 비어 있음 — 보내지 않음")
    ks, bad = keys(), []
    for name, ep in ENDPOINTS.items():
        sent = state.get(name, {})
        new, gone = todo(now, sent)
        urls = new + gone
        print(f"{name}: 새로·바뀐 {len(new)} · 빠진 {len(gone)}")
        for u in urls[:8]:
            print("    ", u[len(BASE):])
        if not urls or "--dry" in a:
            continue
        if send(ep, urls[:10000], ks):
            state[name] = now
        else:
            bad.append(name)
    if "--dry" not in a:
        sf.parent.mkdir(parents=True, exist_ok=True)
        sf.write_text(json.dumps(state))
    if bad:
        print("::warning::거절됨(다음 실행에서 다시):", ", ".join(bad))
    if "naver" in bad:
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
