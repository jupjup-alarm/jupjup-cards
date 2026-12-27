"""상황별 풀이 (/case/) — 2026-12-25 사용자 결정: 흔히 막히는 상황을 공고문 원문으로 풀어 주는 글.

원고: site/data/cases/<slug>.json — 형식은 줍줍 분석(site/analysis.py)과 같고 templates/analysis.html 을 함께 쓴다.
  추가 칸: method_h(근거 절 제목), sources([[이름, 주소]]).
규칙: '독자가 보낸 질문'·'사연'처럼 실제 사람이 물어본 것으로 읽히는 말은 쓰지 않는다 (실제로 받은 질문일 때만).
      상황은 '이런 상황이라면'으로 적고, 답은 공고문·법령에서 확인한 내용만. 공고마다 다를 수 있는 값은 어느 공고 기준인지 적는다.
"""
import json
from pathlib import Path

from guides import og_article

DIR = Path(__file__).resolve().parent / "data" / "cases"


def load(today):
    out = []
    for p in sorted(DIR.glob("*.json")):
        g = json.loads(p.read_text())
        if g.get("draft") or g["published"] > str(today):
            continue
        g["url"] = f"/case/{g['slug']}/"
        g["sec"], g["more_h"] = "상황별 풀이", "다른 상황 풀이"
        g["faq_ld"] = [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in g.get("faq", [])]
        out.append(g)
    return sorted(out, key=lambda g: (g["published"], g.get("order", 0)), reverse=True)


def build(E, write, common, today):
    posts = load(today)
    if not posts:
        return []
    for g in posts:
        title = f"{g['title']} · 줍줍알람"
        h = E.get_template("analysis.html").render(g=g, more=[x for x in posts if x is not g][:4], **common, page_url=g["url"], title=title,
            desc=g["dek"], og=og_article(g, "상황별 풀이"), crumb=[("홈", "/"), ("상황별 풀이", "/case/"), (g["card"], "")], nav="guide")
        write(g["url"], h, title, g["dek"], "page", g.get("updated") or g["published"])
    title = "상황별 청약·임대 풀이 — 공고문으로 확인한 답 · 줍줍알람"
    desc = "임대주택 이사, 자동차 가액, 부모님 대신 신청처럼 자주 막히는 상황을 LH 공고문 원문으로 풀어요."
    blog_ld = [{"@type": "BlogPosting", "headline": g["title"], "url": common.get("BASE", "https://jupjupalarm.com") + g["url"], "datePublished": g["published"], "dateModified": g.get("updated") or g["published"]} for g in posts]
    h = E.get_template("analysis_index.html").render(posts=posts, blog_ld=blog_ld, idx_h="상황별 풀이",
        idx_p="청약과 임대에서 자주 막히는 상황을 공고문 원문으로 풀어요. 어느 공고를 봤는지 글 끝에 적어 둬요.",
        **common, page_url="/case/", title=title, desc=desc, og="/og-default.jpg", crumb=[("홈", "/"), ("상황별 풀이", "")], nav="guide")
    write("/case/", h, title, desc, "list", posts[0]["published"])
    return posts
