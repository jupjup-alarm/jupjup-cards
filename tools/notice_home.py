"""분양 홈페이지의 입주자모집공고 PDF → site/data/notice_text/<key>.txt (2026-12-25 — Mac 없이 자격·대출·층별 가격 칸을 채우려고).

청약홈 상세는 자동 접속을 막아 사용자 Mac(ego lite)이 켜져 있어야만 공고문이 들어왔다. 같은 공고문이 분양 홈페이지에 공개돼 있는 곳은 여기서 바로 받는다.

  python3 tools/notice_home.py            # 접수가 안 끝난 수도권 청약홈 공고 모두 (이미 받은 곳도 정정공고인지 매번 확인)
  python3 tools/notice_home.py <key> …    # 이 공고만
찾는 법: 첫 화면 → 글자에 '모집공고'·'공고문', 주소에 gongo·gonggo가 있는 화면 한 단계 → .pdf 링크.
받은 파일은 (1) %PDF 이고 (2) 글에 이 공고의 주택관리번호가 있거나, 단지 이름과 공고일이 모두 있을 때만 쓴다(첫 분양·무순위·회차가 한 화면에 섞여 있음).
규칙: robots.txt를 지키고, 401·403·429나 쿠키·로봇 확인 화면이 나오면 건너뛴다(우회하지 않음 → notice_wanted.json에 남아 Mac이 받음).
"""
import datetime as dt
import hashlib
import json
import re
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import notice_import as ni  # noqa: E402
import site_assets as sa  # noqa: E402

DATA = ni.ROOT / "site" / "data"
WORD = re.compile(r"모집\s*공고|공고문|gong+o|gonggo", re.I)
BAD = re.compile(r"팸플릿|팜플렛|카탈로그|개인정보|서약|위임장|신청서|pamphlet|catalog", re.I)
UA = {"User-Agent": "jupjup-alarm/1.0 (+https://jupjupalarm.com)"}
sq = lambda s: re.sub(r"[^0-9A-Za-z가-힣]", "", s or "")


def enc(u):
    p = urlparse(u)
    try:
        host = p.netloc.encode("idna").decode()
    except UnicodeError:
        host = p.netloc
    return p._replace(netloc=host, path=quote(unquote(p.path), safe="/%:@&=+$,;~*'()!"), query=quote(p.query, safe="=&%/:+,;"), fragment="").geturl()


class Blocked(Exception):
    pass


class Site:
    def __init__(self, root):
        self.s, self.root = sa.CurlSession(), enc(root if root.startswith("http") else "http://" + root)
        try:
            r = self.s.get(urljoin(self.root, "/robots.txt"), timeout=10, headers=UA)
            self.rp = sa.Robots(r.content.decode("utf-8", "replace") if r.ok else "")
        except Exception:  # noqa: BLE001
            self.rp = sa.Robots("")

    def get(self, u):
        if not self.rp.can_fetch("*", u):
            raise Blocked("robots.txt 금지")
        r = self.s.get(u, timeout=60, headers=UA)
        time.sleep(0.5)
        if r.status_code in (401, 403, 406, 429):
            raise Blocked(f"HTTP {r.status_code}")
        return r

    def links(self, u):
        """[(절대 주소, 글자)] — a[href]와 스크립트 속 .pdf 주소"""
        from bs4 import BeautifulSoup
        r = self.get(u)
        r.encoding = r.apparent_encoding or r.encoding
        if len(r.text) < 2000 and re.search(r"cookie|cupid|challenge", r.text, re.I):
            raise Blocked("쿠키 확인 화면")
        out = [(enc(urljoin(r.url, a["href"].strip())), a.get_text(" ", strip=True) + " " + " ".join(i.get("alt", "") for i in a.find_all("img")))
               for a in BeautifulSoup(r.text, "html.parser").find_all("a", href=True) if not a["href"].strip().lower().startswith(("javascript", "mailto", "tel", "#"))]
        out += [(enc(urljoin(r.url, m)), "") for m in re.findall(r"""["']([^"'<>]+?\.pdf(?:\?[^"'<>]*)?)["']""", r.text)]
        return list(dict.fromkeys(out))


def is_pdf(u):
    return urlparse(u).path.lower().endswith(".pdf")


def candidates(site):
    first = site.links(site.root)
    pages = [u for u, t in first if not is_pdf(u) and sa.same_site(u, site.root) and WORD.search(t + " " + unquote(u))][:6]
    found = [(u, t) for u, t in first if is_pdf(u)]
    for p in pages:
        try:
            found += [(u, t or "모집공고") for u, t in site.links(p) if is_pdf(u)]
        except Blocked:
            raise
        except Exception:  # noqa: BLE001
            continue
    seen, out = set(), []
    for u, t in found:
        if u not in seen and not BAD.search(t + unquote(u)):
            seen.add(u)
            out.append((0 if WORD.search(t + unquote(u)) else 1, u))
    return [u for _, u in sorted(out)][:10]


def matches(row, text):
    """이 공고의 공고문인가 → 근거 한 마디 (아니면 '')"""
    no = row["주택관리번호"]
    t = sq(text)
    said = set(re.findall(r"주택관리번호[는은]?(\d{10})", t))
    if no in t and (not said or no in said):
        return "주택관리번호"
    y, m, d = map(int, row["모집공고일"].split("-"))
    day = re.search(rf"{y}\s*[.년]\s*0?{m}\s*[.월]\s*0?{d}(?!\d)", text)
    name = sq(re.sub(r"\(.*?\)", "", row["주택명"]))
    extra = re.search(r"\((\d+)회차\)", row["주택명"])
    if said and not extra:   # 다른 번호의 공고문. 단 N회차 공고문은 1회차 번호를 참고로 적으므로 회차·공고일로 가른다
        return ""
    if day and name in t and (not extra or f"{extra.group(1)}회차" in t):
        return "단지 이름·공고일"
    return ""


def run(row):
    key, home = row["주택관리번호"], (row.get("홈페이지") or "").strip()
    if not home or "apply.lh.or.kr" in home:
        return "홈페이지 없음"
    site, best = Site(home), None
    for u in candidates(site):
        r = site.get(u)
        if not r.content.startswith(b"%PDF"):
            if len(r.content) < 3000:
                raise Blocked("PDF 대신 확인 화면")
            continue
        with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
            f.write(r.content)
            f.flush()
            try:
                text, how = ni.text_of(Path(f.name))
            except (Exception, SystemExit) as e:  # noqa: BLE001 — 읽을 수 없는 다른 PDF 하나 때문에 이 공고를 놓치지 않게
                print(f"   읽지 못한 PDF 건너뜀: {unquote(u)[-50:]} ({type(e).__name__})")
                continue
        why = matches(row, text)
        if why and (not best or len(text) > len(best[0])):   # 축약본보다 전문
            best = (text, how, why, u, hashlib.md5(r.content).hexdigest(), len(r.content))
    if not best:
        return "맞는 공고문 PDF를 못 찾음"
    text, how, why, u, md5, size = best
    if len(text.strip()) < 3000:
        return "글자가 거의 없는 PDF(그림) — 쓰지 않음"
    mp, meta = ni.load_meta(key)
    if any(x.get("md5") == md5 for x in meta.get("files", [])) and (ni.OUT_T / f"{key}.txt").exists():
        return "그대로"
    again = (ni.OUT_T / f"{key}.txt").exists()
    ni.OUT_T.mkdir(parents=True, exist_ok=True)
    (ni.OUT_T / f"{key}.txt").write_text(f"===== {key}.pdf =====\n{text}", encoding="utf-8")
    if not meta.get("files"):
        meta["source"] = "분양 홈페이지 (tools/notice_home.py)"
    meta["files"] = [x for x in meta.get("files", []) if x.get("kind") != "notice"] + [
        {"name": f"{key}.pdf", "kind": "notice", "md5": md5, "bytes": size, "got": "ok", "text_by": how, "url": u, "match": why, "date": str(dt.date.today())}]
    meta["changed"] = True
    ni.save_meta(mp, meta)
    return f"{'바뀐 공고문 다시 받음' if again else '받음'} ({len(text):,}자, {why})"


def main():
    rows = json.loads((DATA / "applyhome.json").read_text())["rows"]
    today = str((dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=9)).date())
    want = set(sys.argv[1:])
    rows = [r for r in rows if (r["주택관리번호"] in want if want else r["접수 종료"] >= today and r["공급위치"][:2] in ("서울", "경기", "인천"))]
    for r in sorted(rows, key=lambda r: r["접수 시작"]):
        try:
            msg = run(r)
        except Blocked as e:
            msg = f"건너뜀 — {e}"
        except Exception as e:  # noqa: BLE001
            msg = f"실패 — {type(e).__name__} {str(e)[:80]}"
        print(f"{r['주택관리번호']} {r['주택명']}: {msg}", flush=True)


if __name__ == "__main__":
    main()
