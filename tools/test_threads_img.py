"""스레드 그림 규칙 (네트워크·크롬 없음). 실행: python3 tools/test_threads_img.py"""
import json
import sys
import tempfile
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rentcmp  # noqa: E402
import threads_img as t  # noqa: E402

T = Path(tempfile.mkdtemp())
t.ROOT = rentcmp.ROOT = T


def put(rel, v):
    (T / rel).parent.mkdir(parents=True, exist_ok=True)
    (T / rel).write_text(json.dumps(v, ensure_ascii=False), encoding="utf-8")


apt = {"title": "서울 행복주택 예비입주자", "kind": "rental", "rcpt": ["2027-01-04", "2027-01-06"], "units": 228, "target": "청년",
       "notice_date": "2026-12-22", "rent_models": [{"excl": 14.9, "deposit": 33650000, "monthly": 126190}]}
for k in ("a", "b", "s"):
    put(f"site/data/apt/{k}.json", apt)
put("site/data/nearby/a.json", {"kind": "rent", "scope": "중랑구", "months": ["202612"], "ours": {"deposit": 33650000, "monthly": 126190},
                                "comps": [{"name": f"단지{i}", "deposit": 40000000, "monthly": 500000} for i in range(4)]})
put("site/data/assets_map.json", {"가": {"key": "a"}, "나": {"key": "b"}, "다1": {"key": "s"}, "다2": {"key": "s"}, "라": {"key": "x"}, "마": {"key": "../a"}})

img = lambda f, **k: {"cat": "birdseye", "photo": True, "ok": True, "w": 1200, "h": 800, "file": f, **k}
(T / "photos/site/a").mkdir(parents=True)
Image.new("RGB", (1200, 800), (0, 200, 0)).save(T / "photos/site/a/ok.jpg")
put("photos/site/a/index.json", {"images": [img("photos/site/a/ok.jpg", ok=False), img("photos/site/a/ok.jpg", ok=None)]})
assert t.photo("a") is None                                   # 검수 전·탈락 그림은 쓰지 않음
assert t.make("가") == (["cards/threads/a.jpg"], "비교+숫자")
plain = Image.open(T / "cards/threads/a.jpg").size
put("photos/site/a/index.json", {"images": [img("photos/site/a/ok.jpg")]})
assert t.make("가")[1] == "사진+비교+숫자"
big = Image.open(T / "cards/threads/a.jpg")
assert big.size == (1080, plain[1] + t.PHOTO_H) and big.getpixel((500, 200))[1] > 150
assert t.make("나") == (["cards/threads/b.jpg"], "숫자")
assert t.make("다1")[0] == [] and t.make("라")[0] == [] and t.make("마")[0] == [] and t.make("없는 단지")[0] == []

# 같은 면적인데 타입마다 분양가가 다르면 범위로 (12/27 문래 카드: 최고 18억2,700만원인데 17억7,500만원만 적힘)
sale = lambda *m: {"title": "문래 무순위", "rcpt": ["2026-12-28", "2026-12-28"], "units": 128, "models": [{"type": t_, "max": v} for t_, v in m]}  # noqa: E731
put("site/data/apt/m.json", sale(("84A", 1827000000), ("84C", 1775000000), ("59A", 1900000000)))
put("site/data/apt/o.json", sale(("59A", 508010000), ("84A", 725150000)))
row = lambda k: rentcmp.facts(k)[1]["rows"][1]  # noqa: E731
assert row("m") == ["84㎡ 분양가", "17억 7,500만~18억 2,700만원"] and row("o") == ["59㎡ 최고 분양가", "5억 801만원"]

# 글과 카드 숫자 대조 (2026-12-27): 다르면 그림을 안 만든다
rent = "청년이면 월 12만6,190원\n보증금 3,365만원\n접수 1/4~6"
ok = "수도권 무주택이면, 문래 84㎡\n12/28 하루 접수\n최고 18억2,700만원"
assert t.card("m", "m", ok)[0]
assert "글과 숫자가 다름: 접수" in t.card("m", "m", ok.replace("12/28", "12/29"))[1]
assert "글과 숫자가 다름: 접수" in t.card("m", "m", ok.replace("12/28", "2/28"))[1]
assert t.card("가", "a", rent.replace("1/4~6", "내일(1/6) 마감"))[0]           # 접수가 시작된 뒤엔 마감일만 적어도 됨
assert "글과 숫자가 다름: 84㎡" in t.card("m", "m", ok.replace("18억2,700만원", "18억2,000만원"))[1]
assert t.card("o", "o", "84㎡ 최고 7억2,515만원, 12월 28일 접수")[0]          # 여러 면적이면 글이 말한 면적으로
assert t.card("가", "a", rent)[1] == "사진+비교+숫자"
assert "월세" in t.card("가", "a", rent.replace("12만6,190원", "13만원"))[1]
assert t.amounts("월 37만2천원, 2억9,460만원") == {372000, 294600000}
near = json.loads((T / "site/data/nearby/a.json").read_text())
near["ours"]["monthly"] = 200000
put("site/data/nearby/a.json", near)
assert t.card("가", "a", rent)[1] == "사진+숫자"                               # 다른 주택형 월세로 한 비교는 뺀다

put("cards/threads/sets.json", {"SH": "cards/sh"})
(T / "cards/sh").mkdir()
for f in ("02.jpg", "01.jpg", "preview.jpg"):
    Image.new("RGB", (10, 10)).save(T / "cards/sh" / f)
assert t.make("SH")[0] == ["cards/sh/01.jpg", "cards/sh/02.jpg"]
assert t.short("수원당수 A-5블록 행복주택 예비입주자 모집 (신혼부부 120명 · 1/5~1/7 접수)") == "수원당수 A-5블록 행복주택"
assert t.short("디에이치 반포124 1,801세대 · 1/4~1/7 접수") == "디에이치 반포124 1,801세대"
print("스레드 그림 규칙 통과")
