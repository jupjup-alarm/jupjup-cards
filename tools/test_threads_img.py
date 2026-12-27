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
put("site/data/apt/m.json", sale(("084.9A", 1827000000), ("084.9C", 1775000000), ("059.9A", 1900000000)))
put("site/data/apt/o.json", sale(("059.9A", 508010000), ("084.9A", 725150000)))
seen = []
low, rentcmp.low = rentcmp.low, lambda v: seen.append(v) or low(v)
assert rentcmp.facts("m")[1]["span"] == [1775000000, 1827000000] and rentcmp.facts("o")[1]["span"] is None
seen.clear()
assert t.card("m", "m")[0] and seen[-2:] == [1775000000, 1827000000]
rentcmp.low = low

put("cards/threads/sets.json", {"SH": "cards/sh"})
(T / "cards/sh").mkdir()
for f in ("02.jpg", "01.jpg", "preview.jpg"):
    Image.new("RGB", (10, 10)).save(T / "cards/sh" / f)
assert t.make("SH")[0] == ["cards/sh/01.jpg", "cards/sh/02.jpg"]
assert t.short("수원당수 A-5블록 행복주택 예비입주자 모집 (신혼부부 120명 · 1/5~1/7 접수)") == "수원당수 A-5블록 행복주택"
assert t.short("디에이치 반포124 1,801세대 · 1/4~1/7 접수") == "디에이치 반포124 1,801세대"
print("스레드 그림 규칙 통과")
