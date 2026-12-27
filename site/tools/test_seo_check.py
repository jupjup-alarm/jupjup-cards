"""seo_check.py가 문제를 실제로 잡는지 (네트워크 없음): python3 site/tools/test_seo_check.py"""
import seo_check as C

U = C.BASE + "/x/"
OK = (f'<html><head><title>제목</title><meta name="description" content="설명"><link rel="canonical" href="{U}">'
      f'<meta property="og:image" content="{C.BASE}/og/x.jpg?v=1"></head><body><h1>큰 제목</h1><a href="#a">가기</a><p id="a"><a href="/y/?p=1#z">다른 쪽</a>'
      '<img src="p.webp"></p><script type="application/ld+json">{"a": 1}</script></body></html>')
bad, links = C.check_page(U, OK)
assert not bad, bad
assert links == {U, C.BASE + "/y/", C.BASE + "/x/p.webp", C.BASE + "/og/x.jpg"}, links
for a, b, want in [("<title>제목</title>", "", "제목 없음"), ('content="설명"', 'content=""', "설명 없음"), (f'href="{U}"', 'href="/"', "canonical"),
                   ("</head>", '<meta name="robots" content="noindex"></head>', "noindex"), ("<h1>큰 제목</h1>", "", "H1이 0개"), ('{"a": 1}', "{a}", "데이터가 깨짐"),
                   ('id="a"', "", "자리가 없음"), ('<a href="#a">', "<a href=&#34;#a&#34;>", "따옴표"), ("og:image", "og:none", "공유 그림")]:
    assert a in OK, a
    got = C.check_page(U, OK.replace(a, b, 1))[0]
    assert any(want in x for x in got), (want, got)
assert C.compare({"geo": 80, "lighthouse_perf": 88}, {"geo": 77, "lighthouse_perf": 80, "broken_links": 1, "pyseo_duplicates": 5}) == ["geo 80 → 77", "broken_links 0 → 1"]
print("ok")
