"""SH 공고문 글자 받기 (2026-12-24) — 공고 화면의 '미리보기'를 일반 브라우저로 열어 뷰어가 쓰는 글자 파일을 줄로 묶는다.

  python3 tools/sh_notice.py 315160 [315155 …]     # 청약조사 '출처 URL'의 seq 번호, key는 sh<seq>
      → site/data/notice_text/sh<seq>.txt   (한 공고 약 30초)

- 첫 첨부(입주자 모집공고문)만 받는다. 화면이 안 열리거나 거절되면 멈춘다 — 우회하지 않는다.
- 표는 칸 사이가 ' | '로 나온다. 글자 자리가 조금 어긋난 줄이 있으니 표를 옮길 때는 공고문의 '계' 숫자로 합계를 맞춰 볼 것.
"""
import html
import re
import sys
from pathlib import Path

import render_env

ROOT = Path(__file__).resolve().parents[1]
VIEW = "https://www.i-sh.co.kr/app/lay2/program/S48T1581C563/www/brd/m_247/view.do?multi_itm_seq=2&seq="


def page_text(xml):
    ch = []
    for m in re.finditer(r"<text l='([\d.-]+)' t='([\d.-]+)' w='([\d.-]+)' h='([\d.-]+)' >(.*?)</text>", xml, re.S):
        x, t, w, h = map(float, m.groups()[:4])
        c = html.unescape(m[5])
        if c.strip():
            ch.append((x, t + h, max(w, 3), c))
    ch.sort(key=lambda a: a[1])
    lines = []
    for c in ch:
        if lines and abs(c[1] - lines[-1][0]) <= 6:
            lines[-1][1].append(c)
        else:
            lines.append([c[1], [c]])
    out = []
    for _, cs in lines:
        s, end = "", None
        for x, _, w, c in sorted(cs):
            if end is not None:
                s += "  |  " if x - end > 14 else " " if x - end > 3.2 else ""
            s, end = s + c, x + w
        out.append(s)
    return "\n".join(out)


def fetch(seq):
    from playwright.sync_api import sync_playwright
    exe = render_env.chrome()
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        try:
            c = b.new_context()
            g = c.new_page()
            g.goto(VIEW + seq, timeout=30000, wait_until="domcontentloaded")
            g.wait_for_timeout(1500)
            with c.expect_page(timeout=15000) as new:
                g.locator("a.icoView").first.click()
            q = new.value
            q.wait_for_timeout(3000)
            fn, rs = re.search(r"fn=([^&]+)", q.url)[1], re.search(r"rs=([^&]+)", q.url)[1]
            n = q.evaluate("document.querySelectorAll('img.thumb__img').length")
            out = []
            for i in range(1, n + 1):
                st, xml = q.evaluate("async u => {const r = await fetch(u); return [r.status, await r.text()]}", f"{rs}{fn}.files/{fn}_{i}.xml")
                if st != 200:
                    raise SystemExit(f"sh{seq}: {i}쪽 응답 {st} — 멈춤")
                out.append(f"\n===== {i}쪽 =====\n" + page_text(xml))
                q.wait_for_timeout(120)
            return n, "\n".join(out)
        finally:
            b.close()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for seq in sys.argv[1:]:
        seq = seq.removeprefix("sh")
        n, t = fetch(seq)
        (ROOT / f"site/data/notice_text/sh{seq}.txt").write_text(t, encoding="utf-8")
        print(f"sh{seq}: {n}쪽 · {len(t):,}자")
