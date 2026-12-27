"""열려 있는 jupjupalarm.com의 SEO 자동 점검 (2026-12-27 사용자 결정 — 매일 가볍게, 매주 월요일 전체).

  python3 site/tools/seo_check.py            # 매일: 사이트맵의 모든 쪽 + 안쪽 링크·그림 (약 1분)
  python3 site/tools/seo_check.py --weekly   # 매주: 위 + 깃허브 도구 5개 점수 (약 5분)
  --state <폴더>   지난 결과 두는 곳 (기본 /mnt/project-files/seo-watch, 저장소에 두지 않음 — 커밋할 때마다 사이트가 다시 배포되므로)

끝 줄은 JSON 한 줄: {"alert": 알릴 일이 있나, "new": 새 문제, "still": 지난번부터 있던 문제, "fixed": 없어진 문제, …}. alert가 false면 사용자에게 알리지 않는다.
구글 색인 수는 이 도구로 볼 수 없다(서치콘솔에서만).
"""
import argparse
import collections
import datetime as dt
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests

BASE = "https://jupjupalarm.com"
ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path.home() / ".cache/seo-tools"
NPM = ["lighthouse@13.9.1", "@seomator/seo-audit@8.1.0", "linkinator@8.1.0"]   # 버전 고정 — 점수 기준이 바뀌면 비교가 안 된다
PIP = ["geo-optimizer-skill==4.34.1", "pyseoanalyzer==2025.4.3"]
DROP = {"lighthouse_perf": 15}   # 지난주보다 이만큼 떨어지면 알림 (속도 점수는 잴 때마다 흔들림). 나머지는 3점
S = requests.Session()
S.headers["User-Agent"] = "jupjupalarm-seo-check"
S.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=12))


def get(url, method="GET"):
    """(상태, 본문, 마지막 주소). 끊기거나 5xx·429면 세 번까지 다시."""
    st, body, last = 0, "", url
    for i in range(3):
        try:
            r = S.request(method, url, timeout=25, allow_redirects=True)
            st, last = r.status_code, r.url
            body = r.content.decode("utf-8", "replace") if method == "GET" else ""
            if st < 500 and st != 429:
                break
        except requests.RequestException:
            st = 0
        time.sleep(2 * (i + 1))
    return st, body, last


def sitemap():
    st, idx, _ = get(f"{BASE}/sitemap.xml")
    if st != 200:
        return None
    out = []
    for sm in re.findall(r"<loc>(.*?)</loc>", idx):
        st, x, _ = get(html.unescape(sm))
        if st != 200:
            return None
        out += [html.unescape(u) for u in re.findall(r"<loc>(.*?)</loc>", x)]
    return out


def check_page(url, body):
    """한 쪽의 문제 목록과 안쪽 주소들."""
    bad, head = [], body.split("</head>")[0]
    one = lambda pat, s=head: (re.search(pat, s, re.S) or [None, ""])[1].strip()
    if not one(r"<title>(.*?)</title>"):
        bad.append("제목 없음")
    if not one(r'<meta name="description" content="([^"]*)"'):
        bad.append("설명 없음")
    if one(r'<link rel="canonical" href="([^"]*)"') != url:
        bad.append("대표 주소(canonical)가 다름")
    if "noindex" in one(r'<meta name="robots" content="([^"]*)"'):
        bad.append("사이트맵에 있는데 검색 제외(noindex)")
    n = len(re.findall(r"<h1[\s>]", body))
    if n != 1:
        bad.append(f"H1이 {n}개")
    ld = re.findall(r'<script type="application/ld\+json">(.*?)</script>', body, re.S)
    if not ld:
        bad.append("구조화 데이터 없음")
    for x in ld:
        try:
            json.loads(x)
        except ValueError:
            bad.append("구조화 데이터가 깨짐")
    plain = re.sub(r"(?is)<(script|style)\b.*?</\1>|<!--.*?-->", "", body)
    tags = re.findall(r"<[a-zA-Z][^>]*>", plain)
    if any(re.search(r"=&#34;|=&quot;", t) and not re.search(r'="[^"]*(?:&#34;|&quot;)', t) for t in tags):
        bad.append("태그 따옴표가 깨짐")
    ids = set(re.findall(r'\sid="([^"]+)"', plain))
    links = set()
    for t in tags:
        for v in re.findall(r'\s(?:href|src)="([^"]*)"', t):
            v = html.unescape(v)
            if v.startswith("#"):
                if len(v) > 1 and v[1:] not in ids:
                    bad.append(f"페이지 안 링크 {v}의 자리가 없음")
                continue
            u = urljoin(url, v).split("#")[0]
            p = urlsplit(u)
            if p.scheme == "https" and p.netloc == "jupjupalarm.com":
                links.add(u.split("?")[0])
    og = one(r'<meta property="og:image" content="([^"]*)"')
    if og:
        links.add(html.unescape(og).split("?")[0])
    else:
        bad.append("공유 그림 없음")
    return sorted(set(bad)), links


def daily():
    issues, urls = {}, sitemap()
    if urls is None:
        return {"사이트맵": ["사이트맵이 열리지 않음"]}, []
    for p in ("/robots.txt", "/llms.txt", "/rss.xml"):
        if get(BASE + p)[0] != 200:
            issues[p] = ["열리지 않음"]
    refs = collections.defaultdict(set)
    seen = set(urls)
    titles = collections.defaultdict(list)
    with ThreadPoolExecutor(10) as ex:
        for url, (st, body, last) in zip(urls, ex.map(get, urls)):
            path = url.replace(BASE, "")
            if st != 200 or last != url:
                issues[path] = [f"열리지 않음 ({st or '접속 실패'})" if st != 200 else "다른 주소로 넘어감"]
                continue
            bad, links = check_page(url, body)
            if bad:
                issues[path] = bad
            titles[re.search(r"<title>(.*?)</title>", body, re.S)[1] if "<title>" in body else url].append(path)
            for u in links:
                refs[u].add(path)
        for ps in titles.values():
            if len(ps) > 1:
                issues.setdefault(ps[0], []).append(f"제목이 {ps[1]}와 같음")
        rest = [u for u in refs if u not in seen]
        for u, (st, _, _) in zip(rest, ex.map(lambda u: get(u, "HEAD"), rest)):
            if st != 200:
                issues[u.replace(BASE, "")] = [f"깨진 링크 ({st or '접속 실패'}) — {sorted(refs[u])[0]} 등 {len(refs[u])}쪽에서 연결"]
    return issues, urls


def sh(cmd, timeout, **kw):
    return subprocess.run([str(c) for c in cmd], timeout=timeout, capture_output=True, text=True, **kw)


def install():
    TOOLS.mkdir(parents=True, exist_ok=True)
    tag, want = TOOLS / "ok", " ".join(NPM + PIP)
    if tag.exists() and tag.read_text() == want:
        return
    env = {**os.environ, "PUPPETEER_SKIP_DOWNLOAD": "1", "PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD": "1"}
    (TOOLS / "package.json").write_text('{"private": true}')
    r = sh(["npm", "i", "--no-audit", "--no-fund", *NPM], 400, cwd=TOOLS, env=env)
    r2 = sh([sys.executable, "-m", "venv", TOOLS / "py"], 120)
    r3 = sh([TOOLS / "py/bin/pip", "-q", "install", *PIP], 400)
    if r.returncode or r2.returncode or r3.returncode:
        raise RuntimeError("도구 설치 실패: " + (r.stderr + r2.stderr + r3.stderr)[-400:])
    ca = Path.home() / ".ccr/ca-bundle.crt"   # 클라우드 세션의 프록시 인증서 — pyseoanalyzer는 certifi만 본다
    if ca.exists():
        cert = Path(sh([TOOLS / "py/bin/python", "-c", "import certifi;print(certifi.where())"], 30).stdout.strip())
        cert.write_text(cert.read_text() + "\n" + ca.read_text())
    tag.write_text(want)


def weekly(urls):
    """도구 5개 → ({점수 이름: 값}, 못 돌린 도구들)"""
    install()
    bin_, py, out = TOOLS / "node_modules/.bin", TOOLS / "py/bin", TOOLS / "out"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    apt = next((u for u in urls if "/apt/" in u), BASE + "/")
    guide = next((u for u in urls if re.search(r"/guide/.+/", u)), BASE + "/guide/")
    pages = {"home": BASE + "/", "apt": apt, "guide": guide}

    def seomator():
        f = out / "seomator.json"
        sh([bin_ / "seomator", "audit", BASE, "--crawl", "-m", "60", "--concurrency", "6", "-f", "json", "-o", f, "--no-save", "--fail-under", "0"], 280)
        d = json.loads(f.read_text())
        return {"seomator": d["overallScore"], **{f"seomator_{c['categoryId']}": c["score"] for c in d["categoryResults"] if c["categoryId"] in ("core", "links", "crawl", "schema", "geo")}}

    def geo():
        v = [json.loads(sh([py / "geo", "audit", "--url", u, "--format", "json"], 100).stdout)["score"] for u in pages.values()]
        return {"geo": round(sum(v) / len(v))}

    def linkinator():   # 배포된 파일 그대로를 이 컴퓨터에서 열어 전체를 훑음
        srv = subprocess.Popen([sys.executable, "-m", "http.server", "8791", "--bind", "127.0.0.1"], cwd=ROOT / "site/public", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            time.sleep(1)
            r = sh([bin_ / "linkinator", "http://localhost:8791", "--recurse", "--concurrency", "20", "--skip", r"^https?://(?!localhost:8791)", "--format", "json"], 200)
        finally:
            srv.terminate()
        ls = json.loads(r.stdout)["links"]
        if len(ls) < 500:
            raise RuntimeError(f"링크를 {len(ls)}개만 읽음")
        return {"broken_links": sum(x["state"] == "BROKEN" for x in ls), "links": len(ls)}

    def pyseo():
        d = json.loads(sh([py / "python-seo-analyzer", BASE, "--sitemap", BASE + "/sitemap-list.xml", "-f", "json"], 240).stdout)
        if not d["pages"]:
            raise RuntimeError("읽은 쪽이 없음")
        return {"pyseo_pages": len(d["pages"]), "pyseo_duplicates": len(d["duplicate_pages"])}

    def lighthouse():
        chrome = os.environ.get("CHROME_PATH") or next((p for p in ("/opt/pw-browsers/chromium",) if Path(p).exists()), "")
        env, got = {**os.environ, **({"CHROME_PATH": chrome} if chrome else {})}, []
        for n, u in pages.items():
            f = out / f"lh-{n}.json"
            sh([bin_ / "lighthouse", u, "--quiet", "--chrome-flags=--headless --no-sandbox", "--output", "json", "--output-path", f], 120, env=env)
            c = json.loads(f.read_text())["categories"]
            got.append((c["seo"]["score"] * 100, c["performance"]["score"] * 100, c["accessibility"]["score"] * 100))
        return {f"lighthouse_{k}": round(sum(g[i] for g in got) / len(got)) for i, k in enumerate(("seo", "perf", "a11y"))}

    scores, failed = {}, []

    def run(f):
        try:
            return f.__name__, f()
        except Exception as e:
            return f.__name__, f"{type(e).__name__}: {str(e)[:160]}"
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(run, (seomator, geo, linkinator, pyseo)))
    res.append(run(lighthouse))   # 속도를 재는 동안 다른 도구가 돌지 않게 마지막에 혼자
    for name, r in res:
        if isinstance(r, dict):
            scores.update(r)
        else:
            failed.append(f"{name} — {r}")
    return scores, failed


def compare(old, new):
    """지난번보다 나빠진 점수"""
    out = []
    for k, v in new.items():
        if k == "broken_links":
            if v > old.get(k, 0):
                out.append(f"{k} {old.get(k, 0)} → {v}")
        # pyseo_duplicates는 ?price= 가 붙은 같은 계산기(canonical은 하나)를 중복으로 세므로 알림에 쓰지 않는다
        elif k in old and k not in ("links", "pyseo_pages", "pyseo_duplicates") and old[k] - v >= DROP.get(k, 3):
            out.append(f"{k} {old[k]} → {v}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weekly", action="store_true")
    ap.add_argument("--state", default="/mnt/project-files/seo-watch")
    a = ap.parse_args()
    d = Path(a.state)
    d.mkdir(parents=True, exist_ok=True)
    f = d / "state.json"
    old = json.loads(f.read_text()) if f.exists() else {}
    issues, urls = daily()
    flat = sorted(f"{k}: {x}" for k, v in issues.items() for x in v)
    was, prev_urls = set(old.get("issues", [])), old.get("urls", [])
    res = {"date": dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="minutes"), "weekly": a.weekly, "pages": len(urls),
           "new_pages": len(set(urls) - set(prev_urls)) if prev_urls else 0,
           "new": [x for x in flat if x not in was], "still": [x for x in flat if x in was], "fixed": sorted(was - set(flat)) if urls else [], "worse": []}
    if prev_urls and urls and len(urls) < len(prev_urls) * 0.85:
        res["worse"].append(f"검색 대상 페이지가 {len(prev_urls)} → {len(urls)}쪽으로 줄었음")
    scores = old.get("scores", {})
    if a.weekly:
        now, res["tool_failed"] = weekly(urls)
        res["worse"] += compare(scores, now)
        res["scores"], res["scores_before"] = now, scores
        scores = {**scores, **now}
    res["alert"] = bool(res["new"] or res["worse"] or res.get("tool_failed"))
    f.write_text(json.dumps({"date": res["date"], "issues": flat if urls else sorted(was | set(flat)), "urls": urls or prev_urls, "scores": scores}, ensure_ascii=False, indent=0))
    with (d / "log.jsonl").open("a") as g:
        g.write(json.dumps({**res, "new": res["new"][:50], "still": len(res["still"])}, ensure_ascii=False) + "\n")
    print(json.dumps({**res, "new": res["new"][:40], "n_new": len(res["new"]), "still": res["still"][:10], "n_still": len(res["still"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
