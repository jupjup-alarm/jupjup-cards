"""사진 수집 규칙 점검 (네트워크 없음). 실행: python3 tools/test_photos.py — 2026-12-24"""
import json
import random
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect as c  # noqa: E402
import lh_files  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

L = "https://apply.lh.or.kr/lhapply/apply/wt/wrtanc/selectWrtancInfo.do?panId="
TAIL = "&ccrCnntSysDsCd=02&uppAisTpCd=05&aisTpCd=05&mi=1027"
COL = "상세 페이지(LH청약플러스 공식)"
ROWS = [{"공고ID": i, "공고명": n, COL: L + i + TAIL} for i, n in (
    ("0000061220", "시흥거모 A-10블록 공공분양주택 입주자모집공고"), ("0000061230", "[정정공고]시흥거모 A-10블록 공공분양주택 입주자모집공고"),
    ("0000061239", "[정정공고]수원당수 B-3블록 공공분양주택 입주자모집공고"), ("0000061250", "시흥거모 B-3블록 공공분양주택 입주자모집공고"))]

# LH 주소: 정정공고 먼저 / panId 없으면 지구+블록 / 다른 지구의 같은 블록은 안 섞임 / LH가 아닌 단지는 없음
assert c.lh_urls({"단지명": "시흥거모 A-10블록 공공분양"}, L + "0000061220", ROWS)[0] == L + "0000061230" + TAIL
assert c.lh_urls({"단지명": "수원당수지구 B-3블록 공공분양주택 394세대"}, "", ROWS) == [L + "0000061239" + TAIL]
assert c.lh_urls({"단지명": "검단 서해그랑블 라비에 620세대"}, "", ROWS) == []
assert c.brand_root("https://www.lynn.co.kr") and c.brand_root("https://www.lottecastle.co.kr/")
assert not c.brand_root("https://pg2.lynn.co.kr") and not c.brand_root("https://hillstate.co.kr/s/gd") and not c.brand_root("https://ic-yemizi.com/")

with tempfile.TemporaryDirectory() as td:
    T = Path(td)
    # 잘린 LH 주소는 시트 내보내기의 전체 주소로
    lh_files.SHEET_DIR = T
    (T / "lh.json").write_text(json.dumps({"rows": ROWS}, ensure_ascii=False))
    assert lh_files.full_url(L + "0000061220") == L + "0000061220" + TAIL
    assert lh_files.full_url(L + "1" + TAIL) == L + "1" + TAIL

    # 못 쓰는 그림 거르기
    rnd = random.Random(1)

    def photo(name, w=1200, h=800):
        im = Image.new("RGB", (w, h))
        d = ImageDraw.Draw(im)
        for _ in range(900):
            x, y = rnd.randrange(w), rnd.randrange(h)
            d.rectangle([x, y, x + 90, y + 70], fill=tuple(rnd.randrange(256) for _ in range(3)))
        im.save(T / name, quality=90)
        return T / name
    ok = photo("a.jpg")
    Image.new("RGB", (900, 900), (235, 230, 220)).save(T / "flat.jpg")
    assert c.junk_reason(ok, "https://x/img/view01.jpg") == ""
    assert c.junk_reason(ok, "https://brand.co.kr/img/view01.jpg") == ""      # 도메인의 brand는 상관없음
    assert c.junk_reason(ok, "https://x/img/logo_main.jpg") and c.junk_reason(T / "flat.jpg") and c.junk_reason(photo("wide.jpg", 2000, 400))

    # 기타·위치로 잘못 분류된 큰 사진 → 검수 대기(ok: false), 지도와 공통 이미지는 제외
    out = T / "cache" / "k"
    out.mkdir(parents=True)
    ims = []
    for cat, name, src in (("etc", "1.jpg", "https://x/upload/20261218.jpg"), ("etc", "2.jpg", "https://x/common/images/bg.jpg"),
                           ("location", "3.jpg", "https://x/img/img_design02.jpg"), ("location", "4.jpg", "https://x/img/img_location02.jpg")):
        photo(f"cache/k/{name}")
        ims.append({"category": cat, "file": name, "src": src, "w": 1200, "h": 800, "photo": True, "birdseye_candidate": cat == "etc"})
    (out / "manifest.json").write_text(json.dumps({"images": ims}))
    (T / "photos/site/k").mkdir(parents=True)
    c.CACHE, c.SITE, c.ROOT = T / "cache", T / "photos/site", T
    c.crawl_site = lambda u, o: (types.SimpleNamespace(stderr="", stdout=""), False)
    idx = {"images": []}
    c.auto_site("k", "https://x", idx)
    wait = [i for i in idx["images"] if i.get("pending")]
    assert sorted(i["src"][-12:] for i in wait) == ["20261218.jpg", "design02.jpg"] and all(i["ok"] is False for i in wait), idx
    assert c.pic_counts(idx) == {"pics": 1, "unchecked": 1, "pending": 2}, c.pic_counts(idx)
    wait[0].update(ok=True, checked="2026-12-24", cat="birdseye")             # 검수에서 맞다고 하면 바로 씀
    assert c.pic_counts(idx) == {"pics": 2, "unchecked": 1, "pending": 1}
    # 손으로 넣은 그림(src 없음)이 섞여 있어도 수집이 멈추지 않아야 함 (2027-01-01: KeyError 'src'로 ⓪ 자료 전체가 죽음)
    hand = {"cat": "birdseye", "file": "photos/site/k/hand.jpg"}
    (T / "pamphlets/k/1").mkdir(parents=True)
    photo("pamphlets/k/1/cand-01.jpg")
    idx = {"images": [dict(hand)]}
    assert c.add_pamphlet("k", idx) == 1 and c.add_pamphlet("k", idx) == 0, idx
    idx = {"images": [dict(hand)]}
    c.auto_site("k", "https://x", idx)
    assert len(idx["images"]) > 1, idx
    # ego lite·홈페이지로 받은 공고문 기록(fileid 없음)이 있어도 LH 수집이 실패하지 않고, 그 기록을 덮어쓰지 않아야 함
    import lh_files as lf
    lf.OUT_F, lf.OUT_T, lf.attachments = T / "notice_files", T / "notice_text", lambda html: []
    lf.OUT_F.mkdir()
    rec = json.dumps({"key": "k", "source": "ego lite", "files": [{"name": "k.pdf", "kind": "notice"}]})
    (lf.OUT_F / "k.json").write_text(rec)
    page = types.SimpleNamespace(get=lambda *a, **k: types.SimpleNamespace(status_code=200, text="fileDownLoad"))
    res = lf.run("k", page, url="https://apply.lh.or.kr/x")
    assert "skip" in res and (lf.OUT_F / "k.json").read_text() == rec and not lf.OUT_T.exists(), res
    # 같은 기록에 fileid 없는 팸플릿이 있어도 collect의 LH 팸플릿 뽑기가 멈추지 않아야 함 (2027-01-02: KeyError 'fileid'로 ⓪ 전체 중단)
    (T / "site/data/notice_files").mkdir(parents=True)
    (T / "site/data/notice_files/k.json").write_text(json.dumps({"files": [
        {"name": "k-pamphlet.pdf", "kind": "pamphlet", "got": "ok"}, {"name": "k.pdf", "kind": "notice", "got": "ok"}]}))
    assert c.lh_pamphlet_pdf("k", {"images": []}) == 0
import site_assets as sa   # robots.txt 읽기 (2026-12-24 xi.co.kr: BOM + 'Disallow: /' + 단지 폴더만 허용)
rb = lambda t, *u: [sa.Robots(t).can_fetch("*", "https://x.kr" + p) for p in u]
assert rb("\ufeffUser-agent: *\r\nDisallow: /\r\nAllow: \r\nAllow: /YIS/\r\n", "/", "/apt", "/YIS/view?c=1") == [False, False, True]
assert rb("", "/a") == rb("User-agent: *\nDisallow:\n", "/a") == [True] and rb("User-agent: Yeti\nDisallow: /\n", "/a") == [True]
# SH·GH key, 공고 번호 없는 SH 행의 이유, ② 기획 직전 --rows 파일 읽기 (2027-01-02)
SHV = "https://www.i-sh.co.kr/app/lay2/program/S48T1581C563/www/brd/m_247/view.do?multi_itm_seq=2"
assert c.key_of({"출처 URL": SHV + "&seq=315491"}, []) == ("sh315491", "")
assert c.key_of({"출처 URL": "https://apply.gh.or.kr/sb/sr/sr7155/selectPbancDetailView.do?pbancNo=863"}, []) == ("gh863", "")
assert c.key_of({"출처 URL": SHV, "단지명": "SH 제52차 장기전세주택"}, []) == ("", "") and c.no_id_reason({"출처 URL": SHV}).startswith("SH 공고 번호 없음")
assert c.no_id_reason({"출처 URL": "https://example.com", "단지명": "검단 라비에"}) == ""
with tempfile.TemporaryDirectory() as td:
    f = Path(td) / "rows.json"
    f.write_text(json.dumps({"header": [["날짜", "분류", "단지명"]], "range": "'청약조사'!A316:AJ317", "values": [["2027-01-02", "GH임대", "GH 신혼"], []]}, ensure_ascii=False))
    assert c.rows_from_file(f) == [{"_row": 316, "날짜": "2027-01-02", "분류": "GH임대", "단지명": "GH 신혼"}]
    f.write_text(json.dumps([{"_row": 5, "단지명": "가"}, {"단지명": "번호 없음"}], ensure_ascii=False))
    assert c.rows_from_file(f) == [{"_row": 5, "단지명": "가"}]
    f.write_text(json.dumps({"header": [["단지명"]], "ranges": [{"range": "'청약조사'!A3:AJ3", "values": [["가"]]}, {"range": "'청약조사'!A9:AJ10", "values": [["나"], ["다"]]}]}, ensure_ascii=False))
    assert [(r["_row"], r["단지명"]) for r in c.rows_from_file(f)] == [(3, "가"), (9, "나"), (10, "다")]
print("test_photos OK")
