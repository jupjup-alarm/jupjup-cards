"""새 페이지 390px 점검 — 명령 하나 (2026-12-24, ⑦·⑧이 크롬 준비에 막혀 건너뛰던 단계).

  python3 site/tools/shot390.py apt/lh2015122300021238 guide/registry-read [-o 폴더]

site/public을 잠깐 띄워 390px 폭으로 끝까지 스크롤한 뒤 찍고, 1600px 높이로 잘라 한 장(<폴더>/sheet.jpg)에 모은다.
가로로 넘치는 요소·안 뜬 이미지·스크립트 오류를 글자로도 알려 준다. 바깥 주소(광고·분석)는 막고 연다. 문제가 있으면 종료 코드 1.
"""
import argparse
import functools
import http.server
import json
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
WIDE = """() => [...document.querySelectorAll('body *')].filter(e => {
  const r = e.getBoundingClientRect(); if (r.width < 1 || r.right <= innerWidth + 1) return false;
  for (let p = e.parentElement; p; p = p.parentElement) if (/(auto|scroll|hidden|clip)/.test(getComputedStyle(p).overflowX)) return false;
  return true; }).slice(0, 5).map(e => e.tagName.toLowerCase() + '.' + String(e.className.baseVal ?? e.className).slice(0, 40))"""


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pages", nargs="+")
    ap.add_argument("-o", default="/tmp/shot390")
    a = ap.parse_args()
    import render_env
    exe = render_env.chrome()
    if not exe:
        sys.exit("크롬 없음 — 390px 점검 못 함")
    from PIL import Image
    from playwright.sync_api import sync_playwright
    out = Path(a.o)
    out.mkdir(parents=True, exist_ok=True)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT / "site/public")))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}/"
    tiles, bad = [], False
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=exe)
        ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith((base, "data:", "blob:")) else r.abort())
        for page in a.pages:
            page = page.strip("/")
            pg = ctx.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)[:120]))
            res = pg.goto(base + page + "/", wait_until="load")
            h = pg.evaluate("document.documentElement.scrollHeight")
            for y in range(0, h, 600):
                pg.evaluate(f"scrollTo(0,{y})")
                pg.wait_for_timeout(60)
            pg.wait_for_timeout(300)
            wide = pg.evaluate(WIDE)
            broken = pg.evaluate("[...document.images].filter(i => i.src.startsWith(location.origin) && i.complete && !i.naturalWidth).map(i => i.src.split('/').pop()).slice(0,5)")
            pg.evaluate("scrollTo(0,0)")
            f = out / (page.replace("/", "_") + ".png")
            pg.screenshot(path=str(f), full_page=True)
            pg.close()
            im = Image.open(f).convert("RGB")
            tiles += [im.crop((0, y, im.width, min(y + 1600, im.height))) for y in range(0, im.height, 1600)]
            rep = {"page": page, "status": res.status, "height": im.height, "넘침": wide, "안 뜬 그림": broken, "오류": errs}
            bad |= res.status != 200 or bool(wide or broken or errs)
            print(json.dumps(rep, ensure_ascii=False))
        b.close()
    srv.shutdown()
    per = 5     # 한 장에 다섯 칸 — 글자가 읽히는 크기
    for i in range(0, len(tiles), per):
        part = tiles[i:i + per]
        s = Image.new("RGB", (400 * len(part), 1600), "#888")
        for j, t in enumerate(part):
            s.paste(t, (400 * j, 0))
        q = out / f"sheet{i // per + 1}.jpg"
        s.save(q, quality=80)
        print(q)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
