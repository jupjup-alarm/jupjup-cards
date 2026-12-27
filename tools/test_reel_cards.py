"""릴스 비교·요약 카드 규칙 (네트워크·크롬 없음). 실행: python3 tools/test_reel_cards.py"""
import json
import sys
import tempfile
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
import rentcmp as r  # noqa: E402

T = Path(tempfile.mkdtemp())
for d in ("site/data/nearby", "site/data/apt"):
    (T / d).mkdir(parents=True)
r.ROOT = T


def put(key, monthly, n=4, title="서울 행복주택 예비입주자", **apt):
    comps = [{"name": f"단지{i}", "deposit": 40_000_000, "monthly": 500_000} for i in range(n)] + [{"name": "LH 옆단지", "deposit": 0, "monthly": 1}]
    (T / f"site/data/nearby/{key}.json").write_text(json.dumps({"kind": "rent", "scope": "중랑구", "months": ["202611", "202612"],
                                                               "ours": {"deposit": 33_650_000, "monthly": monthly}, "comps": comps}))
    (T / f"site/data/apt/{key}.json").write_text(json.dumps({"title": title, "rcpt": ["2027-01-04", "2027-01-06"], "units": 228, "notice_date": "2026-12-22",
                                                            "target": "대학생·청년·신혼부부·고령자", "rent_models": [{"excl": 14.96, "monthly": 126_190}, {"excl": 26, "monthly": 200_000}], **apt}))


put("a", 126_190)
p, why = r.reel("a")
assert p["badge"] == "주변보다 월 40만원 싸게" and [i["value"] for i in p["items"]] == ["월 25만원", "월 65만원"], p   # 보증금까지 합친 값
assert "추정" in p["items"][1]["label"] and "4곳" in p["items"][1]["label"]                                    # 공공임대 단지는 비교에서 뺌
mid, last = r.facts("a")
assert ["대상", "대학생·청년·신혼부부 등"] in mid["rows"] and ["모집", "예비입주자 228명"] in mid["rows"] and ["크기", "14㎡부터"] in mid["rows"]
assert last["rows"] == [["접수", "1/4(월)~1/6(수)"], ["월세", "12만6천원부터"], ["보증금", "3,365만원부터"]] and "팔로우" in last["follow"]
put("b", 520_000)
assert r.reel("b")[0] is None                  # 싸지 않으면 '싸게' 카드 없음
put("c", 126_190, n=2)
assert r.reel("c")[0] is None                  # 비교 단지 부족
assert r.facts("없는키") == (None, None)

# 2026-12-26 공고문 캡처 대신 카드: 사이트 글이 아직 없는 새 공고는 시트 값으로
(T / "site/data/sheet").mkdir()
sheet = lambda n, rows: (T / f"site/data/sheet/{n}.json").write_text(json.dumps({"rows": rows}, ensure_ascii=False))
sheet("research", [
    {"단지명": "양원 예비입주자 모집", "분류": "LH임대", "공급유형": "행복주택", "공급세대": "금회 공급 11호 — 46A 6", "접수 시작": "2027-01-04", "접수 마감": "2027-01-06",
     "분양가/임대조건": "46A 보증금 1억2,409만원 / 월 46만5,330원 · 55A 보증금 1억4,959만원 / 월 56만950원"},
    {"단지명": "하남 장기전세", "분류": "LH임대", "공급유형": "장기전세", "공급세대": "50호", "접수 시작": "2026-12-21", "접수 마감": "2026-12-23", "분양가/임대조건": "감일 3억2,878만원 · 미사 2억143만원 · 월임대료 없음"},
    {"단지명": "서울 매입임대", "분류": "LH임대", "공급유형": "매입임대", "공급세대": "확인필요", "접수 시작": "2026-12-21", "접수 마감": "2026-12-23", "분양가/임대조건": "'시중임대료의 30% 수준'"},
    {"단지명": "병점 공공분양", "분류": "공공분양", "공급세대": "726세대", "접수 시작": "2026-12-07", "접수 마감": "2026-12-10", "분양가/임대조건": "평균 분양가: 61.98A 4억9,566만원 · 84.81A 6억7,731만원"},
    {"단지명": "날짜 없음", "분류": "LH임대", "접수 시작": "확인필요", "분양가/임대조건": "보증금 100만원 / 월 10만원"}])
sheet("applyhome", [{"주택관리번호": "20269", "공급규모(세대)": "3", "모집공고일": "2026-12-10", "접수 시작": "2026-12-21", "접수 종료": "2026-12-22", "입주 예정": "2027년 1월",
                     "주택형별 공급·최고 분양가": "39: 일반 1세대, 최고 3억977만원\n48: 일반 1세대, 최고 3억6,500만원"}])
rows = lambda *a: r.facts(*a)[1]["rows"]
assert rows("lh1", "양원 예비입주자 모집", "월 46만 원대래요. 11호를 뽑는대요") == [["접수", "1/4(월)~1/6(수)"], ["월세", "46만5천원부터"], ["보증금", "1억 2,409만원부터"]]
assert rows("lh1", "양원 예비입주자 모집", "55형은 월 56만 950원이래요")[1:] == [["월세", "56만원"], ["보증금", "1억 4,959만원"]]      # 대본이 말한 주택형, 최저가가 아니니 '부터' 없음
assert ["모집", "예비입주자 11명"] not in r.facts("lh1", "양원 예비입주자 모집", "12호를 뽑는대요")[0]["rows"]                 # 대본과 다른 수는 안 씀
assert rows("lh2", "하남 장기전세")[1:] == [["월세", "없음"], ["보증금", "2억 143만원부터"]]
assert rows("lh3", "서울 매입임대")[1:] == [["임대료", "시세의 30%"]]
assert rows("lh4", "병점 공공분양", "4억 9천만 원대부터")[1] == ["61㎡ 평균 분양가", "4억 9,566만원"]
assert r.facts("lh5", "날짜 없음") == (None, None)
assert rows("20269", "", "48형은 3억 6,500만 원, 딱 3채")[1:] == [["48㎡ 최고 분양가", "3억 6,500만원"], ["모집", "3세대"]]

import reel_from_plan as rp  # noqa: E402
cap = lambda n: {"kind": "image", "img": f"photos/site/lh1/{n}.jpg"}
sp = {"_plan": {"key": "lh1", "name": "양원 예비입주자 모집"}, "pool": [{"img": "photos/site/lh1/notice-qual.jpg"}, {"img": "a.jpg"}],
      "scenes": [{"say": "월 46만 원대"}, {"say": "가", "proof": cap("notice-mark")}, {"say": "나", "proof": cap("notice-qual-crop")}, {"say": "다", "proof": cap("plan-46")}, {"say": "라", "proof": cap("notice-schedule")}]}
rp.no_captures(sp)
assert [(s.get("proof") or {}).get("kind") for s in sp["scenes"]] == [None, "facts", None, "image", "facts"] and sp["pool"] == [{"img": "a.jpg"}]
assert "notice-" not in json.dumps(sp)

import reel  # noqa: E402
import reel_pil as pil  # noqa: E402
th = {"hl": "#19C37D"}
reel.engine = lambda: "browser"
h = reel.proof_html(p, th, 0, 5)
assert "bigcmp" in h and "40만원 싸게" in h
assert "pf facts" in reel.proof_html(last, th, 0, 5)
reel.engine = lambda: "pil"                     # 크롬이 없으면 예전 모양으로 떨어져야 함
assert "pf cmp" in reel.proof_html(p, th, 0, 5) and "pf facts" in reel.proof_html(mid, th, 0, 5)   # 요약 카드는 두 판이 같은 모양 (2026-12-26)
for c in (mid, last, r.facts("20269", "", "딱 3채")[1]):
    tree = pil._Tree()
    tree.feed(reel.proof_html(c, th, 0, 5))
    im = pil.proof_card(pil.proof_model(pil.find(tree.root, "facts")[0]), 9)
    assert im.width == 960 and 300 < im.height < 610, im.size      # 330~940px — 자막(960px)과 겹치지 않게
# 2026-12-27 자막 나누기: 글자 수가 아니라 말이 끊기는 자리에서, 금액 중간은 절대 끊지 않음
import reel  # noqa: E402

caps = lambda say, **k: [reel.shown(" ".join(w for w, _ in p)) for _, _, p in reel.phrases_of(say, 0, 6, **k)]
YW = "46형은 보증금 1억 2,400만 원대에 월 46만 5,330원이래요."
assert caps(YW) == ["46형은 보증금 1억 2,400만 원대에", "월 46만 5,330원이래요."], caps(YW)
assert reel.line_break("월 46만 5,330원이래요.".split()) is None and reel.line_break("39형은 최고 3억 977만 원".split()) == 1
for say in (YW, "최고 분양가는 8억 2,383만 원이라고 합니다.", "서울에 시세의 30에서 40퍼센트만 내는 신혼 임대가 나왔대요.", "내일 오후 4시 10분이면 접수가 끝나요.", "서울 18개 구에서 모집해요."):
    p = [x.split() for x in caps(say)]
    assert [w for x in p for w in x] == reel.shown(say).split() and all(len(" ".join(x)) <= reel.CAP_MAX for x in p), p      # 빠지는 말 없이 두 줄 안
    assert not any(reel.glued(a[-1], b[0]) for a, b in zip(p, p[1:])), p
    assert not any((k := reel.line_break(x)) and reel.glued(x[k - 1], x[k]) for x in p), p
own = ["46형은 보증금", "1억 2,400만 원대에", "월 46만 5,330원이래요."]
assert caps(YW, caps=own) == own                                                            # 원고가 정한 나누기
reel.WARN.clear()
for bad in (["46형은 보증금 1억", "2,400만 원대에", "월 46만 5,330원이래요."], ["46형은 보증금", "월 46만 5,330원이래요."], own[:2]):
    assert caps(YW, caps=bad) == caps(YW)                                                   # 틀린 나누기는 경고하고 자동으로
assert len(reel.WARN) == 3, reel.WARN

print("test_reel_cards OK")
