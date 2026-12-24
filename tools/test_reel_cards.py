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
                                                            "target": "대학생·청년·신혼부부·고령자", "rent_models": [{"excl": 14.96, "monthly": 1}, {"excl": 26, "monthly": 2}], **apt}))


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

import reel  # noqa: E402
th = {"hl": "#19C37D"}
reel.engine = lambda: "browser"
h = reel.proof_html(p, th, 0, 5)
assert "bigcmp" in h and "40만원 싸게" in h
assert "pf facts" in reel.proof_html(last, th, 0, 5)
reel.engine = lambda: "pil"                     # 크롬이 없으면 예전 모양으로 떨어져야 함
assert "pf cmp" in reel.proof_html(p, th, 0, 5) and "pf doc" in reel.proof_html(mid, th, 0, 5)
print("test_reel_cards OK")
