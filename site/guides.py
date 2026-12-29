"""가이드 칼럼 (/guide/{slug}/) — site/data/guide/*.json → 페이지. 형식은 site/data/guide/README.md."""
import html
import json
import re
from pathlib import Path

from markupsafe import Markup
try:
    import markdown
except ImportError:  # pip install --break-system-packages markdown
    import subprocess, sys
    subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '--break-system-packages', 'markdown'], check=False)
    import markdown

SITE = Path(__file__).resolve().parent
import os
GDIR = Path(os.environ["GUIDE_DIR"]) if os.environ.get("GUIDE_DIR") else SITE / "data" / "guide"
CATS = ["청약 자격", "무순위", "임대", "대출", "신도시", "전세", "세금·규제"]
CAT_SLUG = {"청약 자격": "eligibility", "무순위": "mujeonwi", "임대": "rental", "대출": "loan", "신도시": "new-town",
            "전세": "jeonse", "세금·규제": "tax-rules"}   # 2026-11-03 전세·세금·규제 추가
TOOLS = {"gajeom", "dsr", "selfcheck"}


def load():
    out = []
    for f in sorted(GDIR.glob("*.json")):
        if f.name.startswith("_"):
            continue
        g = json.loads(f.read_text(encoding="utf-8"))
        g.setdefault("slug", f.stem)
        out.append(g)
    return out


def _md(text):
    return markdown.markdown(text, extensions=["tables", "sane_lists"], output_format="html")


def render_body(md_text, img_dir=None):
    """본문 마크다운 + ::: 상자 → (html, 목차, 쓰인 도구). img_dir: :::image·:::gallery 그림 파일이 있는 폴더(site/data/guide/img/{slug})."""
    lines = (md_text or "").replace("\r", "").split("\n")
    out, raw, tools = [], {}, []
    i = 0

    def stash(h):
        k = f"GRAW{len(raw)}X"
        raw[k] = h
        return f"\n\n{k}\n\n"

    while i < len(lines):
        ln = lines[i]
        m = re.match(r"^:::\s*(\w+)\s*(.*)$", ln.strip())
        if not m or ln.strip() == ":::":
            out.append(ln)
            i += 1
            continue
        kind, arg = m.group(1), m.group(2).strip()
        if kind == "tool" and arg.split()[0] in ("gajeom", "dsr"):
            tools.append(arg.split()[0])
            out.append(stash(f'<div class="g-tool" data-tool="{arg.split()[0]}"></div>'))
            i += 1
            continue
        j = i + 1
        while j < len(lines) and lines[j].strip() != ":::":
            j += 1
        inner = "\n".join(lines[i + 1:j])
        i = j + 1
        if kind in ("image", "gallery"):
            # 한 줄에 "파일명 | 설명". 파일은 site/data/guide/img/{slug}/ — 빌드가 /guide/{slug}/ 로 복사
            figs = []
            for x in inner.split("\n"):
                if not x.strip():
                    continue
                fn, _, label = (p.strip() for p in x.partition("|"))
                wh = ""
                try:
                    from PIL import Image
                    with Image.open(Path(img_dir) / fn) as im:
                        wh = f' width="{im.width}" height="{im.height}"'
                except Exception:
                    pass
                cap = f"<figcaption>{html.escape(label)}</figcaption>" if kind == "gallery" and label else ""
                figs.append(f'<figure><a href="{html.escape(fn)}" target="_blank" rel="noopener"><img src="{html.escape(fn)}" alt="{html.escape(label or arg)}" loading="lazy" decoding="async"{wh}></a>{cap}</figure>')
            cls = "g-gal" if kind == "gallery" else "g-one"
            out.append(stash(f'<div class="g-img"><div class="{cls}">{"".join(figs)}</div><p class="g-imgcap">{html.escape(arg)}</p></div>'))
            continue
        if kind == "figure":
            svg = inner.strip()
            svgs = re.findall(r"<svg\b.*?</svg>", svg, flags=re.S)
            if len(svgs) == 2:  # 가로형 + 모바일 세로형 (390px에서 글자가 너무 작아지지 않게)
                svg = f'<div class="g-cover-wide">{svgs[0]}</div><div class="g-cover-narrow">{svgs[1]}</div>'
            out.append(stash(f'<figure class="g-fig">{svg}<figcaption>{html.escape(arg)}</figcaption></figure>'))
        elif kind in ("note", "tip"):
            cls = "g-note" if kind == "note" else "g-tip"
            out.append(stash(f'<aside class="{cls}"><b>{html.escape(arg)}</b>{_md(inner)}</aside>'))
        elif kind == "check":
            items = [re.sub(r"^\s*[-*]\s*", "", x) for x in inner.split("\n") if x.strip()]
            lis = "".join(f"<li>{_md(x)[3:-4] if _md(x).startswith('<p>') else _md(x)}</li>" for x in items)
            out.append(stash(f'<section class="g-check"><h3>{html.escape(arg or "놓치기 쉬운 것")}</h3><ul>{lis}</ul></section>'))
        elif kind == "cases":
            parts = re.split(r"^###\s+(.+)$", inner, flags=re.M)
            cards = []
            for k in range(1, len(parts), 2):
                cards.append(f'<div class="g-case"><span class="g-ex">예시</span><h3>{html.escape(parts[k].strip())}</h3>{_md(parts[k + 1])}</div>')
            out.append(stash(f'<div class="g-cases">{"".join(cards)}</div><p class="g-casenote">예시 가구는 이해를 돕기 위한 가상 사례예요.</p>'))
        elif kind == "tool" and arg.startswith("selfcheck"):
            tools.append("selfcheck")
            title = arg[len("selfcheck"):].strip() or "나는 해당될까요?"
            qs, result = [], ""
            for x in inner.split("\n"):
                x = x.strip()
                if x.startswith("-"):
                    qs.append(x.lstrip("-* ").strip())
                elif x.startswith("결과:"):
                    result = x[3:].strip()
            rows = "".join(f'<li><span>{html.escape(q)}</span><span class="g-yn" role="group"><button type="button" data-v="1" aria-pressed="false">예</button><button type="button" data-v="0" aria-pressed="false">아니오</button></span></li>' for q in qs)
            out.append(stash(f'<div class="g-tool g-self" data-tool="selfcheck"><h3>{html.escape(title)}</h3><ol>{rows}</ol>'
                             f'<p class="g-selfres" aria-live="polite"><b data-yes>0</b> / {len(qs)}개 \'예\'</p><p class="g-toolnote">{html.escape(result)}</p></div>'))
        else:
            out.append(inner)
    body = _md("\n".join(out))
    for k, v in raw.items():
        body = body.replace(f"<p>{k}</p>", v).replace(k, v)
    toc = []

    def h2(m):
        n = len(toc) + 1
        text = re.sub(r"<[^>]+>", "", m.group(1))
        toc.append((f"s{n}", text))
        return f'<h2 id="s{n}"><span class="n">{n:02d}</span>{m.group(1)}</h2>'
    body = re.sub(r"<h2>(.*?)</h2>", h2, body)
    body = re.sub(r"<table>", '<div class="tbl"><table class="g-table">', body).replace("</table>", "</table></div>")
    return Markup(body), toc, tools


def read_min(g):
    text = re.sub(r"<svg\b.*?</svg>", "", g.get("body") or "", flags=re.S)  # 그림 SVG 코드는 읽는 글이 아님
    n = len(re.sub(r"\s+", "", text + " ".join(g.get("answer") or [])))
    return max(3, round(n / 600))


def og_image(g, out_path, kicker=""):
    """1200×630 공유 이미지: 남색 바탕 + 분류 + 제목."""
    from PIL import Image, ImageDraw, ImageFont
    fonts = SITE.parent / "fonts"
    im = Image.new("RGB", (1200, 630), (15, 30, 61))
    dr = ImageDraw.Draw(im)
    mid = ImageFont.truetype(str(fonts / "Pretendard-Bold.otf"), 34)
    dr.rounded_rectangle((80, 84, 80 + 22, 84 + 22), 11, fill=(255, 82, 51))
    dr.text((118, 74), kicker or f"{g.get('category', '')} 가이드", font=mid, fill=(255, 241, 236))
    for size in (76, 64, 54, 46):   # 긴 제목은 글자를 줄여 끝까지 보이게
        big = ImageFont.truetype(str(fonts / "Pretendard-Black.otf"), size)
        gap = round(size * 100 / 76)
        lines, cur = [], ""
        for w in (g.get("h1") or g["title"]).split(" "):
            t = (cur + " " + w).strip()
            if dr.textlength(t, font=big) > 1040 and cur:
                lines.append(cur)
                cur = w
            else:
                cur = t
        lines.append(cur)
        if len(lines) * gap <= 340:
            break
    y = 170
    for ln in lines:
        dr.text((80, y), ln, font=big, fill=(255, 255, 255))
        y += gap
    dr.text((80, 540), "줍줍알람 · jupjupalarm.com", font=mid, fill=(154, 163, 178))
    im.save(out_path, quality=88)


def og_article(g, kicker):
    """분석·분양 그 후·상황별 풀이 글의 공유 이미지 (2026-12-27 SEO 점검 — 43편이 모두 같은 기본 이미지였음). 글꼴이 없으면 기본 이미지."""
    d = SITE / "public" / g["url"].strip("/")
    d.mkdir(parents=True, exist_ok=True)
    try:
        og_image(g, d / "og.jpg", kicker)
    except Exception as e:
        print("og 이미지 실패", g["url"], e)
        return "/og-default.jpg"
    return f"{g['url']}og.jpg"


def load_links():
    """가이드 → 주제가 맞는 계산기·분석 글 (site/data/guide_links.json, 2026-12-29 사용자 결정 '링크 넣기')."""
    p = GDIR.parent / "guide_links.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def build(E, notices, write, common, pub, base, today, problems, posts=()):
    import live
    import tools as TOOLS_
    links, post_by = load_links(), {p["slug"]: p for p in posts}
    known = {f.stem for f in (GDIR.parent / "analysis" / "posts").glob("*.json")}   # 아직 공개 전인 글은 조용히 건너뜀
    sp = GDIR.parent / "scores.json"
    scores = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {}

    def fill_live(g):
        """':::live 이름' 한 줄 → 실제 공고 숫자 (site/live.py). 자료가 모자라면 그 칸(바로 위 '## 제목'이 이 칸만을 위한 것이면 제목도)을 뺀다."""
        def one(m):
            t = live.render(m.group(2), notices, scores)
            if not t:
                problems.append((g["slug"], f"경고 — live {m.group(2)}: 자료 부족, 칸 뺌"))
                return "" if m.group(1) else ""
            return (m.group(1) or "") + t
        return re.sub(r"^((?:## [^\n]+\n\n)?):::live (\w+)[ ]*$", one, g.get("body", ""), flags=re.M)
    guides = load()
    # 최신순 (2026-11-14 사용자 요청 "가이드 최신순으로, 글마다 발행일") — 같은 날은 이름순
    guides.sort(key=lambda g: g.get("slug", ""))
    guides.sort(key=lambda g: g.get("published") or "", reverse=True)
    for g in guides:
        g["pub_dot"] = (g.get("published") or "").replace("-", ".")
    by = {g["slug"]: g for g in guides}
    tpl = E.get_template("guide.html")
    open_n = [n for n in notices if n["status"] in ("open", "upcoming")]
    import shutil
    for g in guides:
        idir = GDIR / "img" / g["slug"]
        body, toc, tools = render_body(fill_live(g), idir)
        if idir.is_dir():
            d = pub / "guide" / g["slug"]
            d.mkdir(parents=True, exist_ok=True)
            for f in idir.iterdir():
                if f.is_file():
                    shutil.copy2(f, d / f.name)
        g["html"], g["toc"], g["tools"] = body, toc, tools
        # 애드센스 '가이드 본문 중간' 자리: 소제목(h2)이 3개 이상이면 가운데 h2 바로 앞에서 나눈다 (2026-11-03)
        hs = [m.start() for m in re.finditer(r"<h2[\s>]", str(body))]
        if len(hs) >= 3:
            cut = hs[len(hs) // 2]
            g["html_a"], g["html_b"] = Markup(str(body)[:cut]), Markup(str(body)[cut:])
        else:
            g["html_a"], g["html_b"] = body, ""
        # 2026-11-23 신문형 리디자인: 본문 광고 최대 3곳 — 2·4·6번째 소제목 바로 앞 (소제목이 모자라면 그만큼만).
        # parts = [(광고 자리 이름 또는 None, 본문 조각)] — 첫 조각엔 광고 없음
        cuts = [(slot, hs[i]) for slot, i in (("guide_mid", 1), ("guide_mid2", 3), ("guide_mid3", 5)) if i < len(hs)]
        if len(hs) < 3:
            cuts = []
        sb, parts, prev, pslot = str(body), [], 0, None
        for slot, pos in cuts:
            parts.append((pslot, Markup(sb[prev:pos])))
            prev, pslot = pos, slot
        parts.append((pslot, Markup(sb[prev:])))
        g["parts"] = parts
        g["url"] = f"/guide/{g['slug']}/"
        g["read_min"] = read_min(g)
        g["cat_slug"] = CAT_SLUG.get(g.get("category"), "etc")
        g["faq_ld"] = [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in (g.get("faq") or [])]
    for g in guides:
        kinds = set(g.get("notice_kinds") or [])
        match = g.get("notice_match") or []
        lst = [n for n in open_n if n["kind"] in kinds and (not match or any(w in (n["title"] + (n.get("kind_label") or "") + " ".join(n.get("aliases") or [])) for w in match))]
        lst.sort(key=lambda n: n["rcpt"][0])
        g["notices"] = lst[:4]
        g["n_live"] = len(lst)   # 가이드 목록 '지금 접수 중·예정 N건' (2026-11-04 리디자인 5단계, 빌드가 날마다 채움)
        g["rel"] = [by[s] for s in (g.get("related") or []) if s in by and s != g["slug"]][:6]
        lk = links.get(g["slug"])
        if lk is None:
            problems.append((g["slug"], "경고 — guide_links.json에 없음: 맞는 계산기·분석 글을 적을 것"))
            lk = {}
        g["calc"] = [(TOOLS_.BY[t]["name"], f"/tools/{t}/") for t in lk.get("tools", []) if t in TOOLS_.BY]
        g["posts"] = [post_by[a] for a in lk.get("posts", []) if a in post_by]
        for bad in [t for t in lk.get("tools", []) if t not in TOOLS_.BY] + [a for a in lk.get("posts", []) if a not in known]:
            problems.append((g["slug"], f"경고 — guide_links.json: 없는 주소 {bad}"))
        if len(g["rel"]) < 2:
            g["rel"] += [x for x in guides if x is not g and x.get("category") == g.get("category") and x not in g["rel"]][:2 - len(g["rel"])]
        d = pub / "guide" / g["slug"]
        d.mkdir(parents=True, exist_ok=True)
        try:
            og_image(g, d / "og.jpg")
            og = f"{g['url']}og.jpg"
        except Exception as e:  # 글꼴이 없으면 기본 이미지
            problems.append((g["slug"], f"경고 — 공유 이미지 실패: {e}"))
            og = "/og-default.jpg"
        title = f"{g['title']} · 줍줍알람"
        desc = g.get("description") or (g.get("answer") or [g.get("dek", "")])[0]
        crumb = [("홈", "/"), ("가이드", "/guide/"), (g.get("category", ""), f"/guide/#{g['cat_slug']}")]
        h = tpl.render(g=g, **common, page_url=g["url"], title=title, desc=desc, og=og, og_type="article", crumb=crumb, nav="guide")
        write(g["url"], h, title, desc, "page", None if ":::live" in g.get("body", "") else g.get("checked") or g.get("published"))   # 실제 공고 칸이 있는 글은 본문이 바뀐 날을 수정일로
    # 모음
    cats = [(c, CAT_SLUG[c], [g for g in guides if g.get("category") == c]) for c in CATS]
    cats = [x for x in cats if x[2]]   # 아직 글이 없는 분류는 목록에서 숨김
    cats = [c for c in cats if c[2]]
    h = E.get_template("guide_index.html").render(
        cats=cats, guides=guides, latest=guides[:6], feat=(by["mujeonwi"] if by.get("mujeonwi", {}).get("n_live") else max(guides, key=lambda g: g.get("n_live", 0))) if any(g.get("n_live") for g in guides) else None, guides_ld=[{"@type": "ListItem", "position": i, "url": base + g["url"], "name": g["h1"]} for i, g in enumerate(guides, 1)], **common, page_url="/guide/", title="청약·임대·대출 가이드 — 칼럼 모음 · 줍줍알람",
        desc=f"청약 가점·무순위·임대주택·주택담보대출(DSR·LTV)·신도시까지, 법령과 공식 안내를 근거로 정리한 칼럼 {len(guides)}편.",
        og="/og-default.jpg", crumb=[("홈", "/"), ("가이드", None)], nav="guide")
    write("/guide/", h, "청약·임대·대출 가이드 — 칼럼 모음 · 줍줍알람", "", "list", index=bool(guides))
    return guides
