"""둘째 축(film.py) 자막·음악 규칙 (네트워크·ffmpeg 없음). 실행: python3 tools/test_film.py"""
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent))
import film  # noqa: E402

S = [{"say": "집주인이 비밀번호를 알려 줬습니다.", "title": True}, {"say": "2019년, 전세가 끝났습니다.", "date": "2019년"},
     {"say": "올라간 날은, 4월 8일이었습니다.", "reveal": "4월 8일"},
     {"say": "계좌 이름이 같은지 보세요.", "note": {"on": "계좌 이름", "text": "등기부 주인\n= 계좌 이름"}}]
tl, t = [], 0.0
for s in S:
    d = len(s["say"]) * .16
    tl.append((t, d + .4, {"s0": 0.0, "s1": d, "spans": [(0.0, d)]}))
    t += d + .4
ass, hits, blacks = film.subs({"scenes": S, "end_note": "출처"}, tl, t)
ev = [x.split(",", 9) for x in ass.splitlines() if x.startswith("Dialogue")]
by = lambda st: [re.sub(r"\{[^}]*\}", "", e[9]) for e in ev if e[3] == st]
assert len(by("Title")) >= 1 and "비밀번호" in " ".join(by("Title"))
assert by("Date") == ["2019년"] and not any(x.strip(",") == "2019년" for x in by("Sub")), by("Sub")      # 날짜가 두 번 나오지 않음
assert by("Reveal")[0] == "4월 8일" and len(hits) == len(blacks) == 1 and blacks[0][0] < hits[0] < blacks[0][1]
assert "등기부 주인\\N= 계좌 이름" in by("Reveal") and by("Tag") == ["재연"] and by("End") == ["출처"]
assert "BorderStyle" in ass and not re.search(r"^Style:.*,3,[\d.]+,[\d.]+,\d,", ass, re.M)              # 검은 자막 상자(3) 금지 — 첫째 축과 다르게
y = film.score(6, [(0, 3, "low"), (3, 6, "tense")], [3.0], [("rain", 1, 1)])
assert len(y) == 6 * film.SR and np.isfinite(y).all() and np.abs(y).max() <= .81
for k in ("beep", "busy", "ring"):
    e = film.effect(k, 2)
    assert 0.2 < np.abs(e).max() <= 1 and np.isfinite(e).all(), k

# 숨 표시 쉼표는 화면에 안 보이고, 숫자 쉼표는 남는다 (2026-12-25 사용자 지적)
import reel  # noqa: E402
assert reel.shown("집주인이, 비밀번호까지") == "집주인이 비밀번호까지" and reel.shown("보증금 9,500만 원이,") == "보증금 9,500만 원이"
assert not any("," in x for x in by("Sub") + by("Title")), by("Sub") + by("Title")
assert "\\fad(" in ass

# 같은 옷·장소·색·컷이 겹치면 멈춤 (2026-12-25 "매번 같은 옷에 같은 배경" 지적)
def ep(slug, outfit, place, color, *shots, date=""):
    return {"slug": slug, "date": date, "look": {"outfit": outfit, "place": place, "color": color}, "scenes": [{"shots": [{"img": x} for x in shots]}]}


one = ep("a", "하늘색 셔츠", "원룸", "summer", "1.jpg", "2.jpg")
assert film.check_look(one, []) == []
assert film.check_look(one, [ep("b", "노란 니트", "이삿날 골목", "spring", "3.jpg")]) == []
assert len(film.check_look(one, [ep("b", "하늘색 셔츠", "원룸", "summer", "2.jpg")])) == 4                    # 옷·장소·컷·색
assert film.check_look(one, [ep("b", "x", "y", "spring", "9.jpg"), ep("c", "z", "w", "summer", "8.jpg")]) == []   # 색은 바로 앞 편만 봄
assert any("같은 컷 2번" in x for x in film.check_look(ep("a", "x", "y", "night", "1.jpg", "1.jpg"), []))
assert "look" in film.check_look({"slug": "a", "scenes": []}, [])[0]

# 밝은 장면은 눌러서 하얗게 날아가지 않고, 밤 장면은 밝아지지 않는다 (2026-12-25 "너무 밝다")
sys.path.insert(0, str(Path(__file__).parent))
import img2clip  # noqa: E402
ramp = np.repeat(np.linspace(.45, 1.1, 160, dtype="float32")[None, :, None], 96, 0)[None].repeat(3, 3)
o = img2clip.tone(ramp)
assert o.max() <= .89 and o.mean() < ramp.clip(0, 1).mean() - .1 and (np.diff(o[0, 48, :, 0]) > -4e-3).all(), (o.max(), o.mean())
night = np.full((1, 96, 160, 3), .12, "float32")
assert img2clip.tone(night).mean() <= .1201
print("test_film OK")
