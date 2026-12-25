"""둘째 축 릴스 '집 때문에 손해 보는 이야기' — 영화처럼 (2026-12-24 사용자 결정: 첫째 축과 같은 카드·자막 틀 금지, 실사·사람·이야기).

  python3 film.py reels/specs/<slug>.json   → reels/<slug>/<slug>.mp4, <slug>_thumb.jpg, manifest.json

첫째 축(reel.py)과 일부러 다르게: 카드·막대·노란 제목·검은 자막 상자·캐릭터 없음. 실제 촬영 영상과 인물 장면, 영화 자막, 날짜 자막, 직접 만든 피아노 음악.
원고: {"style": "film", "voice": "voices/<id>/", "scenes": [{"say": 대본, "shots": [{"clip": "<coverr id>", "ss": 2, "x": 0.5} | {"img": "photos/…jpg", "move": "in|out|left|right"}],
       "date": "2019년 2월"(왼쪽 위 날짜), "title": true(자막을 크게), "reveal": "4월 8일"(그 말에 검은 화면 + 쿵), "mood": "low|tense|warm"}]}
- clip은 coverr.co 무료 영상(상업 이용 가능·출처 표기 불필요). 원본 파일은 저장소에 올리지 않고 ~/.cache/coverr 에 받아 씀. 유료(Premium) 표시 영상은 쓰지 않는다.
- 사람이 나오면 화면에 '재연'을 띄운다. 실제 사건은 판결·보도로 확인된 사실만.
"""
import hashlib
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

import reel

ROOT = Path(__file__).resolve().parent
CACHE = Path.home() / ".cache" / "coverr"
FPS, W, H, SR = 30, 1080, 1920, 44100
# 편마다 색을 다르게 (2026-12-25 "같은 옷에 같은 배경" 지적): 원고의 look.color 로 고른다
_END = "vignette=PI/6,noise=alls=4:allf=t"
GRADES = {
    "summer": "eq=contrast=1.02:saturation=0.98:gamma=1.08,curves=r='0/0.01 0.5/0.51 1/0.98':b='0/0.02 0.5/0.485 1/0.93'," + _END.replace("PI/6", "PI/9"),
    "spring": "eq=contrast=1.02:saturation=0.97:gamma=1.08,curves=r='0/0.03 0.5/0.515 1/1':g='0/0.02 0.5/0.505 1/0.99':b='0/0.03 0.5/0.495 1/0.97'," + _END.replace("PI/6", "PI/9"),
    "autumn": "eq=contrast=1.06:saturation=0.95:gamma=1.04,curves=r='0/0.02 0.5/0.53 1/1':b='0/0.01 0.5/0.46 1/0.9'," + _END,
    "winter": "eq=contrast=1.05:saturation=0.8:gamma=1.08,curves=r='0/0.01 0.5/0.49 1/0.97':b='0/0.03 0.5/0.52 1/1'," + _END,
}
GRADES["night"] = ("eq=contrast=1.04:saturation=0.84:brightness=0.02:gamma=1.16,curves=r='0/0.01 0.5/0.51 1/0.98':g='0/0.015 0.5/0.5 1/0.97':b='0/0.045 0.5/0.49 1/0.90',"
                   + _END)


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode:
        raise SystemExit(f"ffmpeg 실패: {p.stderr[-600:]}")


def clip_file(cid):
    if cid.endswith(".mp4"):                                # 우리가 만든 인물 영상 (tools/img2clip.py)
        return ROOT / cid
    f = CACHE / f"{cid}.mp4"
    if not f.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        run(["curl", "-fsSL", "-m", "90", "-A", "jupjup-alarm/1.0 (+https://jupjupalarm.com)", "-o", str(f), f"https://cdn.coverr.co/videos/{cid}/1080p.mp4"])
    return f


def seconds(f):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)], capture_output=True, text=True).stdout)


def check_look(spec, others):
    """같은 사람은 좋지만 같은 옷·같은 장소·같은 색·같은 컷은 안 됨 (2026-12-25 사용자 지적). 문제 목록을 돌려준다.
    others: 최근 편들의 원고 (새 것부터)."""
    bad = []
    lk = spec.get("look") or {}
    miss = [k for k in ("outfit", "place", "color") if not lk.get(k)]
    if miss:
        return [f"look 에 {', '.join(miss)} 없음 — 예: {{\"outfit\": \"하늘색 반팔 셔츠\", \"place\": \"원룸·중개사무소\", \"color\": \"summer\"}}"]
    if lk["color"] not in GRADES:
        bad.append(f"look.color '{lk['color']}' 없음 — {', '.join(GRADES)}")
    src = lambda s: [x.get("clip") or x["img"] for sc in s["scenes"] for x in sc["shots"]]
    mine = src(spec)
    bad += [f"한 편에 같은 컷 {mine.count(x)}번: {x}" for x in sorted(set(mine)) if mine.count(x) > 1]
    for o in others[:4]:
        ol = o.get("look") or {}
        for k, name in (("outfit", "옷"), ("place", "장소")):
            if ol.get(k) == lk[k]:
                bad.append(f"{o['slug']} 편과 {name}이 같음: {lk[k]}")
        bad += [f"{o['slug']} 편에 쓴 컷: {x}" for x in sorted(set(mine) & set(src(o)))]
    if others and (others[0].get("look") or {}).get("color") == lk["color"]:
        bad.append(f"바로 앞 편({others[0]['slug']})과 색이 같음: {lk['color']}")
    return bad


def recent(spec, folder=ROOT / "reels" / "specs"):
    """이 편을 뺀 둘째 축 원고 — '올리는 날'(date)이 늦은 것부터."""
    al = [json.loads(f.read_text(encoding="utf-8")) for f in folder.glob("*-film.json")]
    return sorted((o for o in al if o["slug"] != spec["slug"] and o.get("look")), key=lambda o: o.get("date", ""), reverse=True)


def shot(sh, dur, out, grade=GRADES["night"]):
    """컷 하나 → 1080×1920. 영상은 세로로 잘라 아주 천천히 밀고 들어가고, 사진은 카메라가 움직이는 것처럼."""
    n = max(2, round(dur * FPS))
    if sh.get("clip"):
        z = float(sh.get("z", 1.0))
        x = float(sh.get("x", 0.5))
        sp = float(sh.get("speed", 1.0))
        if sh["clip"].endswith(".mp4"):                     # 만든 영상은 짧으니 컷 길이에 맞춰 아주 조금 느리게, 그래도 모자라면 마지막 장면을 잡아 둠
            sp = min(sp, max(0.7, seconds(clip_file(sh["clip"])) / dur))
        # 만든 영상(초당 24장)을 느리게 틀면 끊겨 보이므로 사이 장면을 채워 넣는다
        mid = "minterpolate=fps=60:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1," if sh["clip"].endswith(".mp4") else ""
        vf = (f"{mid}setpts=(PTS-STARTPTS)/{sp},fps={FPS},tpad=stop_mode=clone:stop_duration=3,scale={round(W * z / 2) * 2}:{round(H * z / 2) * 2}:force_original_aspect_ratio=increase:flags=lanczos,"
              f"crop={W}:{H}:'max(0,min(iw-{W},iw*{x}-{W // 2}))':'(ih-{H})*{sh.get('y', 0.35)}',unsharp=5:5:0.5,"
              f"zoompan=z='1+0.035*on/{n}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={W}x{H}:fps={FPS},{grade},format=yuv420p")
        cmd = ["ffmpeg", "-v", "error", "-y", "-ss", str(sh.get("ss", 0)), "-i", str(clip_file(sh["clip"])), "-vf", vf]
    else:
        mv = sh.get("move", "in")
        zb = float(sh.get("z", 1.0))                        # 1보다 크면 같은 사진의 일부를 가까이 (다른 컷처럼)
        z = {"in": f"{zb}*(1.04+0.11*on/{n})", "out": f"{zb}*(1.15-0.11*on/{n})"}.get(mv, f"{zb * 1.14}")
        px = {"left": f"(iw-iw/zoom)*(0.9-0.8*on/{n})", "right": f"(iw-iw/zoom)*(0.1+0.8*on/{n})"}.get(mv, f"(iw-iw/zoom)*{sh.get('x', 0.5)}")
        # 손으로 든 카메라처럼 아주 조금 흔들림
        shake_x, shake_y = "+3*sin(on/17)+2*sin(on/7.3)", "+3*cos(on/21)+2*sin(on/9.1)"
        vf = (f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase:flags=lanczos,crop={W * 2}:{H * 2},"
              f"zoompan=z='{z}':x='{px}{shake_x}':y='(ih-ih/zoom)*{sh.get('y', 0.5)}{shake_y}':d={n}:s={W}x{H}:fps={FPS},{grade},format=yuv420p")
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(ROOT / sh["img"]), "-vf", vf]
    src = clip_file(sh["clip"]) if sh.get("clip") else ROOT / sh["img"]
    key = hashlib.md5(json.dumps([sh, n, vf, src.stat().st_size], sort_keys=True).encode()).hexdigest()[:10]   # 같은 이름으로 다시 만든 컷도 알아챔
    c = out.parent / f"c-{key}.mp4"                      # 안 바뀐 컷은 다시 만들지 않음
    if not c.exists():
        run(cmd + ["-an", "-frames:v", str(n), "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", str(c) + ".tmp.mp4"])
        Path(str(c) + ".tmp.mp4").rename(c)
    return c


# ── 음악: 피아노 + 낮은 현 (외부 음원 없음) ──
def note(f, d, vel=1.0):
    t = np.arange(int(SR * d)) / SR
    y = sum(a * np.sin(2 * np.pi * f * k * (1 + 0.0004 * k * k) * t) * np.exp(-t * (1.1 + 0.75 * k)) for k, a in ((1, 1), (2, .42), (3, .2), (4, .1), (5, .05)))
    y[:int(.006 * SR)] *= np.linspace(0, 1, int(.006 * SR))
    return y * vel


def pad(fs, d):
    t = np.arange(int(SR * d)) / SR
    y = sum(np.sin(2 * np.pi * f * t + p) + .5 * np.sin(2 * np.pi * f * 1.003 * t) + .22 * np.sin(4 * np.pi * f * t) for p, f in enumerate(fs)) / len(fs)
    e = np.minimum(1, np.minimum(t / 1.6, (d - t) / 1.6))
    return y * np.clip(e, 0, 1)


AMB = {"raindrops": "rain", "asian-man": "street", "asian-guy": "street", "hallway": "hum"}   # 컷에 맞는 현장음


def effect(kind, d):
    """컷에 직접 붙이는 소리 (shot의 "sfx"): beep 도어락 누르고 열림 · busy 통화 끊김음 · ring 통화 연결음."""
    y = np.zeros(int(SR * (d + .3)))

    def tone(fs, at, ln, g=1.0):
        t = np.arange(int(SR * ln)) / SR
        w = sum(np.sin(2 * np.pi * f * t) for f in fs) / len(fs) * np.minimum(1, np.minimum(t / .004, (ln - t) / .012)) * g
        i = int(at * SR)
        w = w[:max(0, len(y) - i)]
        y[i:i + len(w)] += w
    if kind == "beep":
        for k in range(4):
            tone([2050, 4100], .12 + k * .23, .075, .8)
        for k, f in enumerate((1318, 1760, 2093)):
            tone([f, f * 2], 1.2 + k * .11, .12, .7)
    elif kind == "busy":
        k = 0
        while .15 + k * .7 < d:
            tone([480, 620], .15 + k * .7, .35, .7)
            k += 1
    elif kind == "ring":
        tone([440, 480], .15, min(1.0, d), .6)
    return y


def ambience(kind, d, seed):
    n = int(SR * (d + .5))
    F = np.fft.rfft(np.random.default_rng(seed).normal(size=n))
    f = np.fft.rfftfreq(n, 1 / SR)
    if kind == "rain":
        F *= np.exp(-((np.log(np.maximum(f, 1)) - np.log(3200)) ** 2) / 1.6)
    elif kind == "street":
        F *= 1 / (1 + (f / 180) ** 1.6)
    else:                                                   # hum: 복도 형광등
        F *= 1 / (1 + (f / 90) ** 2)
    y = np.fft.irfft(F, n)
    y /= np.abs(y).max()
    if kind == "hum":
        t = np.arange(n) / SR
        y = .5 * y + .25 * np.sin(2 * np.pi * 120 * t) + .08 * np.sin(2 * np.pi * 240 * t)
    k = int(SR * .25)
    y[:k] *= np.linspace(0, 1, k)
    y[-k:] *= np.linspace(1, 0, k)
    return y


def score(total, moods, hits, amb=()):
    """moods: [(시작, 끝, low|tense|warm)], hits: '쿵' 시각, amb: [(종류, 시작, 길이)] 현장음."""
    out = np.zeros(int(SR * (total + 4)))

    def put(y, at, g):
        i = int(at * SR)
        j = min(len(out), i + len(y))
        if i < len(out):
            out[i:j] += y[:j - i] * g
    A = 220.0
    st = lambda s: A * 2 ** (s / 12)
    prog = {"low": [(0, 3, 7, 14), (-4, 0, 3, 10), (-7, -4, 0, 8), (-5, -1, 2, 11)], "warm": [(-9, -5, -2, 7), (-2, 2, 5, 10), (0, 3, 7, 12), (-4, 0, 3, 7)],
            "tense": [(0, 1, 7), (0, 3, 6)]}
    for a, b, m in moods:
        k, t = 0, a
        while t < b - .4:
            ch = prog[m][k % len(prog[m])]
            bar = 3.6 if m != "tense" else 2.8
            d = min(bar, b - t)
            put(pad([st(ch[0] - 12), st(ch[1] - 12), st(ch[2] - 12)], d + 1.2), t, .11 if m != "tense" else .15)
            if m != "tense":
                for i, s in enumerate((ch[0], ch[2], ch[3], ch[1])):
                    if t + i * bar / 4 < b - .2:
                        put(note(st(s + (12 if m == "warm" else 0)), 3.2, .9 - .12 * i), t + i * bar / 4, .16)
            else:
                for i in range(int(d / 1.4)):              # 심장 소리
                    for q, g in ((0, .5), (.24, .32)):
                        tt = np.arange(int(SR * .22)) / SR
                        put(np.sin(2 * np.pi * (58 - 60 * tt) * tt) * np.exp(-tt * 17), t + i * 1.4 + q, g)
            t += bar
            k += 1
    for i, (kind, a, d) in enumerate(amb):
        if kind in ("beep", "busy", "ring"):
            put(effect(kind, d), a, {"beep": .3, "busy": .2, "ring": .16}[kind])
        else:
            put(ambience(kind, d, i), a, {"rain": .2, "street": .16, "hum": .13}[kind])
    tt = np.arange(int(SR * 2.6)) / SR
    boom = np.sin(2 * np.pi * (46 - 5 * tt) * tt) * np.exp(-tt * 1.7)
    put(boom, 0, .55)                                       # 첫 순간
    for h in hits:                                          # 공개 순간: 차오르다 쿵
        put(boom, h, .95)
        r = np.random.default_rng(1).normal(size=int(SR * 1.2))
        r = np.convolve(r, np.ones(60) / 60, "same") * np.linspace(0, 1, len(r)) ** 3
        put(r, max(0, h - 1.2), .5)
    n = int(SR * 2.2)                                       # 울림(방 크기)
    ir = np.random.default_rng(7).normal(size=n) * np.exp(-np.arange(n) / SR * 2.6)
    ir /= np.sqrt((ir ** 2).sum())
    L = 1 << (len(out) + n).bit_length()
    wet = np.fft.irfft(np.fft.rfft(out, L) * np.fft.rfft(ir, L), L)[:len(out)]
    y = (out + .38 * wet)[:int(SR * total)]
    y[-int(SR * 1.2):] *= np.linspace(1, 0, int(SR * 1.2))
    return y / max(1e-6, np.abs(y).max()) * .8


def ts(t):
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def subs(spec, tl, total):
    """영화 자막 (상자 없음). title 장면은 크게, date는 왼쪽 위에 천천히, reveal은 검은 화면 한가운데."""
    st = ("Style: {},{},{},&H00FFFFFF,&H00FFFFFF,&H{}000000,&H78000000,0,0,0,0,100,100,{},0,1,{},{},{},{},{},{},1\n")
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 2\nScaledBorderAndShadow: yes\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            + st.format("Sub", "Pretendard SemiBold", 64, "50", 0, 1.6, 1.5, 2, 90, 90, 500) + st.format("Title", "Pretendard ExtraBold", 104, "60", -2, 2, 3, 1, 84, 60, 500)
            + st.format("Date", "Pretendard Medium", 50, "60", 5, 1.2, 1.5, 7, 92, 90, 330) + st.format("Reveal", "Pretendard ExtraBold", 190, "FF", -4, 0, 0, 5, 40, 40, 0)
            + st.format("Tag", "Pretendard Medium", 28, "60", 1, 1, 1, 9, 60, 62, 300) + st.format("End", "Pretendard Medium", 34, "60", 0, 1, 1, 2, 80, 80, 425)
            + "\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    ev, hits, blacks = [], [], []
    # 태그({\\fad(…,…)}) 안의 쉼표는 두고, 보이는 글자에서만 숨 표시 쉼표를 뺀다
    clean = lambda t: "".join(p if p.startswith("{") else reel.shown(p) for p in re.split(r"(\{[^}]*\})", t))
    add = lambda a, b, s, t, l=1: ev.append(f"Dialogue: {l},{ts(a)},{ts(b)},{s},,0,0,0,,{clean(t) if s in ('Sub', 'Title') else t}")
    for i, (sc, (a, d, g)) in enumerate(zip(spec["scenes"], tl)):
        vs = a + reel.lead(i)
        phs = list(reel.phrases_of(sc["say"], vs, g["s1"] - g["s0"], list(g["spans"]), end=a + d))
        if sc.get("merge"):                                 # 첫 화면부터 문장 전체가 보이게 앞 구절들을 합침
            m = phs[:sc["merge"]]
            phs = [(m[0][0], m[-1][1], [w for x in m for w in x[2]])] + phs[sc["merge"]:]
        for j, (p0, p1, ph) in enumerate(phs):
            ws = [w for w, _ in ph]
            if sc.get("date") and "".join(ws).strip(",.") == sc["date"].replace(" ", ""):
                continue                                    # 날짜는 왼쪽 위에 이미 뜸
            k = sc["breaks"][j] if sc.get("breaks") else reel.line_break(ws, 13 if sc.get("title") else 16)
            txt = " ".join(ws) if k is None else " ".join(ws[:k]) + "\\N" + " ".join(ws[k:])
            rv = sc.get("reveal")
            if rv and rv.replace(" ", "")[:3] in "".join(ws).replace(" ", ""):
                at = next(t for w, t in ph if w.startswith(rv.split()[0]))
                if sc.get("soft"):                          # 답을 보여 주는 순간: 화면은 그대로 두고 글자만 크게
                    add(at, min(p1 + .6, a + d), "Reveal", r"{\fad(200,300)\bord3\shad4}" + rv, 3)
                    k = reel.line_break(ws, 16)
                    add(max(a, p0), p1 - .04, "Sub", r"{\fad(140,110)}" + (" ".join(ws) if k is None else " ".join(ws[:k]) + "\\N" + " ".join(ws[k:])))
                    continue
                hits.append(at)
                hold = min(a + d, max(at + 1.5, min(p1, at + 1.9)))
                blacks.append((at - .05, hold))
                add(at, hold, "Reveal", r"{\fad(60,350)\t(0,1900,\fscx106\fscy106)}" + rv, 3)
                if at > p0 + .3:
                    add(p0, at - .05, "Sub", r"{\fad(120,60)}" + " ".join(w for w, t in ph if t < at))
                continue
            nt = sc.get("note")                             # 꼭 기억할 한 줄: 그 말이 나올 때 화면 가운데에
            if nt and nt["on"] in " ".join(ws):
                add(p0, min(a + d, p1 + nt.get("hold", .8)), "Reveal", r"{\fad(250,300)\fs104\bord3\shad4\fsp0}" + nt["text"].replace("\n", "\\N"), 3)
            add(max(a, p0), p1 - .04, "Title" if sc.get("title") else "Sub", r"{\fad(%d,110)}" % (0 if p0 <= .2 else 140) + txt)
        if sc.get("date"):
            add(a + .15, a + min(d, 3.4), "Date", r"{\fad(500,500)}" + sc["date"])
    ai = any(str(x.get("clip", "")).endswith(".mp4") or x.get("img") for sc in spec["scenes"] for x in sc.get("shots", []))
    add(0, total, "Tag", "재연 (AI 영상)" if ai else "재연")        # 만든 장면은 만든 것이라고 밝힌다
    if spec.get("end_note"):
        add(total - 3.6, total, "End", r"{\fad(500,0)}" + spec["end_note"].replace("\n", "\\N"))
    return head + "\n".join(ev) + "\n", hits, blacks


def main(path):
    spec = json.loads(Path(path).read_text(encoding="utf-8"))
    bad = check_look(spec, recent(spec))
    if bad:
        raise SystemExit("화면이 겹침 (옷·장소·색·컷을 바꿀 것):\n- " + "\n- ".join(bad))
    grade = GRADES[spec["look"]["color"]]
    out = ROOT / "reels" / spec["slug"]
    tmp = out / "_film"
    tmp.mkdir(parents=True, exist_ok=True)
    reel.require_voice(spec)
    tl, total = reel.timeline(spec)
    jobs = []
    for i, (sc, (a, d, g)) in enumerate(zip(spec["scenes"], tl)):
        wt = [float(s.get("w", 1)) for s in sc["shots"]]
        edges = [round((a + d * sum(wt[:k]) / sum(wt)) * FPS) for k in range(len(wt) + 1)]
        for k, sh in enumerate(sc["shots"]):
            f = tmp / f"s{i:02d}_{k}.mp4"
            jobs.append((sh, (edges[k + 1] - edges[k]) / FPS, f))
    with ThreadPoolExecutor(4) as ex:
        order = list(ex.map(lambda j: shot(*j, grade), jobs))
    (tmp / "list.txt").write_text("".join(f"file '{f}'\n" for f in order))
    ass, hits, blacks = subs(spec, tl, total)
    (tmp / "s.ass").write_text(ass, encoding="utf-8")
    moods = []
    for sc, (a, d, g) in zip(spec["scenes"], tl):
        m = sc.get("mood", "low")
        if m != "none":
            if moods and moods[-1][2] == m and abs(moods[-1][1] - a) < .05:
                moods[-1] = (moods[-1][0], a + d, m)
            else:
                moods.append((a, a + d, m))
    amb, t = [], 0.0
    for sh, d, _ in jobs:
        k = next((v for q, v in AMB.items() if q in str(sh.get("clip"))), None)
        if k and not any(b0 < t + d and t < b1 for b0, b1 in blacks):
            amb.append((k, t, d))
        if sh.get("sfx"):
            amb.append((sh["sfx"], t, d))
        t += d
    y = score(total, moods, hits, amb)
    import wave
    with wave.open(str(tmp / "m.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((y * 32000).astype("<i2").tobytes())
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(tmp / "list.txt"), "-i", str(tmp / "m.wav")]
    fa, lab = "", ""
    for i, (a, d, g) in enumerate(tl):
        cmd += ["-ss", f"{g['s0']:.3f}", "-t", f"{g['s1'] - g['s0']:.3f}", "-i", str(g["file"])]
        fa += f"[{i + 2}:a]aresample={SR},aformat=channel_layouts=mono,adelay={int((a + reel.lead(i)) * 1000)}[v{i}];"
        lab += f"[v{i}]"
    fa += (f"{lab}amix=inputs={len(tl)}:normalize=0,apad=whole_dur={total:.3f},asplit[vo][sc];[1:a]volume={spec.get('music_volume', .5)}[mu];"
           "[mu][sc]sidechaincompress=threshold=0.03:ratio=3.5:attack=60:release=600[du];[vo][du]amix=inputs=2:normalize=0,loudnorm=I=-15:TP=-1.5:LRA=9[ao];")
    bl = "".join(f",drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='between(t,{a:.2f},{b:.2f})'" for a, b in blacks)
    from PIL import Image                                   # 자막 뒤만 자연스럽게 어두워지는 그늘 (띠 자국 없이)
    al = np.interp(np.arange(H), [0, 260, 420, 980, 1330, H], [70, 60, 0, 0, 135, 175]).astype("uint8")
    Image.fromarray(np.dstack([np.zeros((H, W, 3), "uint8"), np.repeat(al[:, None], W, 1)])).save(tmp / "scrim.png")
    cmd += ["-loop", "1", "-i", str(tmp / "scrim.png")]
    fv = (f"[0:v][{len(tl) + 2}:v]overlay=shortest=1{bl},ass={tmp / 's.ass'}:fontsdir={ROOT / 'fonts'},"
          f"fade=t=out:st={total - .7:.2f}:d=0.7,format=yuv420p[vo2]")
    mp4 = out / f"{spec['slug']}.mp4"
    run(cmd + ["-filter_complex", fa + fv, "-map", "[vo2]", "-map", "[ao]", "-t", f"{total:.3f}", "-c:v", "libx264", "-preset", "veryfast" if "--draft" in sys.argv else "medium", "-crf", "23", "-maxrate", "6M", "-bufsize", "12M",
               "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-movflags", "+faststart", str(mp4)])
    run(["ffmpeg", "-v", "error", "-y", "-ss", str(spec.get("thumb_at", 1.2)), "-i", str(mp4), "-frames:v", "1", "-q:v", "2", str(out / f"{spec['slug']}_thumb.jpg")])
    base = f"https://raw.githubusercontent.com/jupjup-alarm/jupjup-cards/main/reels/{spec['slug']}/{spec['slug']}"
    man = {"slug": spec["slug"], "style": "film", "duration": round(total, 2), "voiced": True, "video": base + ".mp4", "cover": base + "_thumb.jpg", "warnings": reel.WARN}
    (out / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(man, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
