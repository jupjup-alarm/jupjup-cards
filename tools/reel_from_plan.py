"""시트 원고 → 릴스 파일, 손으로 옮기지 않기 (2026-12-24 사용자 결정).

왜: ④가 원고를 손으로 옮기다 썸네일 문구가 바뀌고('새 아파트 120명' → '신혼희망타운 120명'), 유튜브 행은 칸이 밀려
마감일·검색어가 엉뚱한 열에 들어갔다(12/24). 이제 글자는 전부 코드가 옮기고, 한 글자라도 다르면 멈춘다.

원고는 site/data/sheet/plan.json (jupjup-runner reelprep 워크플로가 '오늘의 발행 플랜'을 내려 둔 것):
  python3 tools/reel_from_plan.py prep                     # 실행기를 불러 원고·실거래를 지금 내려받고 기다림 (1~4분)
  python3 tools/reel_from_plan.py list                     # 오늘 릴스 행과 상태
  python3 tools/reel_from_plan.py make <행> <영문약칭>      # → reels/specs/<날짜>-<약칭>-reel.json (그림 배치까지 초안)
  python3 tools/reel_from_plan.py check <slug>             # 원고와 대조 — reel.py가 렌더 전에 같은 검사를 하고 다르면 멈춤
  python3 tools/reel_from_plan.py youtube <slug> <글.json>  # 유튜브 탭 한 행(25칸)과 S열 글을 만들고 형식 검사
  python3 tools/reel_from_plan.py check-youtube <slug>     # 시트에 쓴 뒤: prep로 다시 내려받은 유튜브 행이 맞는 칸에 있는지

make 뒤에는 shots·pool·proof(그림)만 고친다. say·word·thumb·voice는 고치지 않는다 — 원고가 이상하면 시트를 고치고 prep부터.
"""
import argparse
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
PLAN = ROOT / "site/data/sheet/plan.json"
YT = ROOT / "site/data/sheet/youtube.json"
SPECS = ROOT / "reels/specs"
RUNNER = "jupjup-alarm/jupjup-runner"
C = {"date": "날짜", "name": "단지명", "kind": "분류", "ch": "채널", "fmt": "포맷", "memo": "기획 메모", "status": "상태", "scenes": "인스타 카드뉴스 최종본(③)",
     "caption": "인스타 캡션 최종본(③)", "time": "예약 시각(선택)", "url": "인스타 이미지 URL", "script": "숏츠 대본(장면별 ---)", "voice": "내레이션 음성"}
CATS = [("birdseye", r"조감도|투시도|전경|외관|문주|광장"), ("interior", r"실내|인테리어|내부|거실|침실"), ("plan", r"평면"), ("siteplan", r"배치도"),
        ("dongho", r"동호"), ("location", r"위치|지도|지구|지역|입지"), ("community", r"커뮤니티|놀이터|시설")]
YT_HEAD = 25


def kst():
    return datetime.now(timezone.utc) + timedelta(hours=9)


def load(p):
    if not p.exists():
        sys.exit(f"{p.relative_to(ROOT)} 없음 — 먼저 `python3 tools/reel_from_plan.py prep`")
    return json.loads(p.read_text(encoding="utf-8"))


def plan_row(n):
    for r in load(PLAN)["rows"]:
        if r["_row"] == int(n):
            return r
    sys.exit(f"plan.json에 {n}행이 없어요 (오늘·어제 인스타 릴스 행만 있음) — prep를 다시")


def get(r, k):
    return str(r.get(C[k]) or "").strip()


# ---------- 원고 읽기
def parse_scenes(txt):
    """'썸네일: a / b' + '장면 1: 핵심어: … / 사진: … / 어둡게: 예 / 증거: …' → (썸네일 두 줄, 장면 목록)."""
    m = re.search(r"^\s*썸네일\s*[:：]\s*(.+)$", txt, re.M)
    thumb = [x.strip() for x in m.group(1).split(" / ")] if m else []
    out = []
    for b in re.split(r"^\s*장면\s*\d+\s*[:：]", txt, flags=re.M)[1:]:
        b = " ".join(b.split())
        f = {}
        for part in re.split(r"\s*/\s*(?=(?:핵심어|사진|어둡게|증거)\s*[:：])", b):
            k, _, v = part.partition(":" if ":" in part else "：")
            f[k.strip()] = v.strip()
        w = f.get("핵심어", "")
        out.append({"word": "" if re.fullmatch(r"\(?\s*(비움|없음)?\s*\)?", w) else w, "photo": f.get("사진", ""),
                    "dim": f.get("어둡게", "").startswith("예"), "proof": f.get("증거", "")})
    return thumb, out


def parse_script(txt):
    return [" ".join(b.split()) for b in re.split(r"^\s*-{3,}\s*$", txt.replace("\r", ""), flags=re.M) if b.strip()]


def word_in(word, say):
    """핵심어를 대본에 나오는 모양 그대로 ('월 37만원대' → '37만 원대'). 대본에 없으면 ""."""
    for w in (word, re.sub(r"^(월|연|약|총|최고)\s*", "", word)):
        chars = [re.escape(c) for c in re.sub(r"\s", "", w)]
        m = re.search(r"\s*".join(chars), say) if chars else None
        if m:
            return m.group(0)
    return ""


def expected(r):
    """시트 한 행이 정하는 글자들 — make와 check가 같이 씀."""
    thumb, sc = parse_scenes(get(r, "scenes"))
    says = parse_script(get(r, "script"))
    m = re.match(r"(voices/[0-9a-f]+/)\s*\((\d+)개\)", get(r, "voice"))
    err = []
    if len(thumb) != 2:
        err.append(f"썸네일이 두 줄이 아님: {thumb}")
    if not says:
        err.append("Z열 대본이 비었음")
    if not m:
        err.append(f"AA열 음성이 아직 없음: {get(r, 'voice') or '빈칸'}")
    elif int(m.group(2)) != len(says):
        err.append(f"음성 {m.group(2)}개 ≠ 대본 {len(says)}블록 — 대본이 음성 뒤에 바뀌었을 수 있음")
    if len(sc) != len(says):
        err.append(f"N열 장면 {len(sc)}개 ≠ 대본 {len(says)}블록 (대본 기준으로 만듦)")
    sc += [{"word": "", "photo": "", "dim": False, "proof": ""}] * (len(says) - len(sc))
    return {"thumb": thumb, "scenes": [{"say": s, "word": word_in(x["word"], s), "raw_word": x["word"], **{k: x[k] for k in ("photo", "dim", "proof")}}
                                      for s, x in zip(says, sc)], "voice": m.group(1) if m else "", "errors": err}


# ---------- 그림
def key_of(name):
    v = json.loads((ROOT / "site/data/assets_map.json").read_text(encoding="utf-8")).get(name)
    return v["key"] if v else ""


def notice_day(key):
    p = ROOT / "site/data/apt" / f"{key}.json"
    d = json.loads(p.read_text(encoding="utf-8")).get("notice_date", "") if p.exists() else ""
    if not d:
        for x in json.loads((ROOT / "site/data/sheet/lh.json").read_text(encoding="utf-8"))["rows"]:
            if key == f"lh{x.get('공고ID')}":
                d = x.get("공고일", "")
    return d.replace("-", ".")


def images(key):
    p = ROOT / "photos/site" / key / "index.json"
    idx = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"images": []}
    lh = key.startswith("lh")
    day = notice_day(key)
    out = []
    for im in idx["images"]:
        if im.get("ok") is False or im.get("name_shown") or im.get("cat") in ("pamphlet", "etc", "junk") or not (ROOT / im["file"]).exists():
            continue
        notice = Path(im["file"]).name.startswith("notice-")
        credit = f"자료: {'LH ' if lh else ''}입주자모집공고" + (f"({day})" if day else "") if notice else im.get("credit") or (
            f"이미지: LH 공고 {'팸플릿' if im.get('from') == 'pamphlet' else '단지정보'} · 실제와 다를 수 있음" if lh and im.get("from") not in ("auto", "ai")
            else f"이미지: {idx.get('owner') or '사업주체'} 분양 홈페이지 · 실제와 다를 수 있음")
        full = bool(im.get("full", im.get("photo") and im["cat"] in ("birdseye", "overview", "community", "interior", "aerial", "commons")))
        out.append({"img": im["file"], "credit": credit, "cat": "notice" if notice else im["cat"], "full": full, "use": 0})
    return out


def facts_of(key, name, says, site=True):
    import rentcmp
    return rentcmp.facts(key, name, " ".join(says), site)


def no_captures(spec):
    """공고문 캡처(notice-*.jpg)를 요약 카드로 바꾸고 바꾼 것을 알려 줌 (2026-12-26 사용자 승인 — 작아서 안 읽힘). reel.py가 렌더 전에 부름."""
    cap = lambda x: Path(str((x.get("img") if isinstance(x, dict) else x) or "")).name.startswith("notice-")
    scenes, notes = spec.get("scenes") or [], []
    hit = [k for k, s in enumerate(scenes) if cap(s.get("proof") or {})]
    if hit:
        ref = spec.get("_plan") or {}
        key = ref.get("key") or Path(scenes[hit[0]]["proof"]["img"]).parent.name
        mid, last = facts_of(key, ref.get("name", ""), [s.get("say") or "" for s in scenes])
        used = [s.get("proof") for s in scenes]
        for k in hit:
            c = last if k == len(scenes) - 1 else mid
            if c and c not in used:
                scenes[k]["proof"] = c
                used.append(c)
                notes.append(f"공고문 캡처 → 요약 카드: 장면 {k + 1}")
            else:
                del scenes[k]["proof"]
                notes.append(f"공고문 캡처 뺌: 장면 {k + 1} ({'같은 카드가 이미 있음' if c else '카드에 쓸 숫자 없음'})")
    for d, f in [(s, "shots") for s in scenes] + [(spec, "pool")]:
        keep = [x for x in d.get(f) or [] if not cap(x)]
        if len(keep) < len(d.get(f) or []) and (keep or f == "pool"):
            d[f] = keep
            notes.append(f"공고문 캡처 뺌: {f}")
    return notes


def wants(txt):
    return [c for c, pat in CATS if re.search(pat, txt)]


def layout(key, exp, name=""):
    """장면마다 그림 배정: 풀화면은 사진부터, 그림(평면·배치)은 사진이 모자랄 때만. 같은 그림은 덜 쓴 것부터."""
    ims = images(key)
    notes = []
    photos, draws = [i for i in ims if i["full"]], [i for i in ims if not i["full"] and i["cat"] != "notice"]
    pick = lambda pool, cats, n, skip=(): sorted((i for i in pool if i["img"] not in skip),
                                                 key=lambda i: (i["use"], i["cat"] not in cats, i["cat"] not in ("birdseye", "overview"), i["cat"] == "location"))[:n]
    clean = lambda i: {"img": i["img"], "credit": i["credit"]}
    big = photos if len(photos) >= 5 else photos + sorted(draws, key=lambda i: ["siteplan", "interior", "plan", "location", "dongho"].index(i["cat"]) if i["cat"] in ("siteplan", "interior", "plan", "location", "dongho") else 9)
    if not big:
        return [], [], ["쓸 수 있는 단지 그림이 없음"]
    scenes, proof_used = [], set()
    n_sc = len(exp["scenes"])
    import rentcmp
    mid, last = facts_of(key, name, [s["say"] for s in exp["scenes"]])      # 공고문 캡처는 쓰지 않음 (2026-12-26)
    if not last:
        notes.append("요약 카드 없음: 접수일이나 금액을 자료에서 못 찾음")
    cheap = None
    for k, s in enumerate(exp["scenes"]):
        first = [i for i in photos if i["cat"] in ("birdseye", "overview")] if k == 0 else big      # 첫 컷은 늘 조감도·투시도
        sh = pick(first or big, wants(s["photo"]), 1)
        sh += pick(big, wants(s["photo"]), 1, {i["img"] for i in sh})
        for i in sh:
            i["use"] += 1
        d = {"type": "story", "say": s["say"], **({"word": s["word"]} if s["word"] else {}), **({"dim": True} if s["dim"] else {}), "shots": [clean(i) for i in sh]}
        pf = None
        if k == 0:
            pf, why = rentcmp.reel(key)
            cheap = pf
            d["title"] = exp["thumb"]          # 첫 프레임부터 훅 2줄 (2026-12-24)
            notes.append(f"장면 1 월세 비교: {why}" + ("" if pf else " → 막대 없음"))
        elif k == 1 and cheap and re.search(r"보증금까지|차이", s["say"]):
            pf = dict(cheap, at=0, still=True)  # 비교를 설명하는 동안 막대를 그대로 둠
        elif k == n_sc - 1 and last:
            pf = last
        elif s["proof"]:
            if "공고" in s["proof"]:
                x, mid = mid, None
            else:
                x = next(iter(pick(draws, wants(s["proof"]), 1, proof_used)), None)
            pf = x
        if pf:
            if "img" in pf:
                proof_used.add(pf["img"])
                pf = {"kind": "image", **clean(pf)}
            d["proof"] = pf
        scenes.append(d)
    if mid:                                     # 요약 카드를 아직 안 썼으면 금액·모집을 말하는 가운데 장면에 (평면도 카드가 있는 장면은 피함)
        free = [d for d in scenes[2:-1] if not d.get("dim")]
        free.sort(key=lambda d: ("proof" in d, not re.search(r"보증금|임대료|월세|분양가|만\s?원|모집|뽑", d["say"])))
        if free:
            free[0]["proof"] = mid
    n = len({i["img"] for i in ims if i["cat"] != "notice"})
    if n < 6:
        notes.append(f"그림 {n}장 — 임대 6장·분양 8장 기준 미달, 취소 검토")
    return scenes, [clean(i) for i in big], notes


# ---------- 대조
def compare(spec, r):
    """원고와 다른 점 목록 (비면 통과)."""
    e = expected(r)
    bad = [x for x in e["errors"] if "장면" not in x]
    if (spec.get("thumb") or {}).get("lines") != e["thumb"]:
        bad.append(f"썸네일이 원고와 다름: {(spec.get('thumb') or {}).get('lines')} ≠ {e['thumb']}")
    if spec.get("voice") != e["voice"]:
        bad.append(f"음성이 다름: {spec.get('voice')} ≠ {e['voice']}")
    if len(spec["scenes"]) != len(e["scenes"]):
        bad.append(f"장면 {len(spec['scenes'])}개 ≠ 대본 {len(e['scenes'])}블록")
    for k, (a, b) in enumerate(zip(spec["scenes"], e["scenes"]), 1):
        if a.get("say") != b["say"]:
            bad.append(f"장면 {k} 대본이 다름: {a.get('say')!r} ≠ {b['say']!r}")
        if (a.get("word") or "") != b["word"]:
            bad.append(f"장면 {k} 핵심어가 다름: {a.get('word')!r} ≠ {b['word']!r}")
        if bool(a.get("dim")) != b["dim"]:
            bad.append(f"장면 {k} 어둡게가 다름")
        pf = a.get("proof") or {}
        if pf.get("kind") == "compare":
            import rentcmp
            want, why = rentcmp.reel(key_of(get(r, "name")))
            same = lambda p: {x: (p or {}).get(x) for x in ("badge", "items", "src")}
            if "국토부 실거래가" in str(pf.get("src")) and "환산" in str(pf.get("src")) and same(pf) != same(want):
                bad.append(f"장면 {k} 월세 비교가 계산값과 다름 ({why})")
        if pf.get("kind") == "facts":
            name, says = get(r, "name"), [x["say"] for x in e["scenes"]]      # make 뒤에 사이트 글이 생겨도 멈추지 않게 둘 다 봄
            if not any(pf in facts_of(key_of(name), name, says, site) for site in (True, False)):
                bad.append(f"장면 {k} 요약 카드가 공고 자료와 다름")
        for im in [x.get("img") for x in a.get("shots") or []] + [pf.get("img")]:
            if im and not (ROOT / im).exists():
                bad.append(f"장면 {k} 그림 없음: {im}")
    return bad


def check_spec(spec):
    """reel.py가 렌더 전에 부름. _plan이 없는 원고는 대조하지 않는다(None)."""
    ref = spec.get("_plan")
    if not ref:
        return None
    if not PLAN.exists():
        return ["plan.json 없음 — prep 먼저"]
    rows = json.loads(PLAN.read_text(encoding="utf-8"))["rows"]
    r = next((x for x in rows if x["_row"] == ref["row"] and get(x, "name") == ref["name"] and get(x, "date") == ref["date"]), None)
    if not r:
        return [f"plan.json에서 {ref['row']}행({ref['name'][:20]})을 못 찾음 — prep를 다시"]
    return compare(spec, r)


# ---------- 명령
def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True)


def cmd_prep(a):
    runs = lambda: json.loads(subprocess.run(["gh", "api", f"repos/{RUNNER}/actions/workflows/reelprep.yml/runs?event=workflow_dispatch&per_page=5"],
                                             capture_output=True, text=True).stdout or '{"workflow_runs":[]}')["workflow_runs"]
    before = {x["id"] for x in runs()}
    p = subprocess.run(["gh", "api", "-X", "POST", f"repos/{RUNNER}/actions/workflows/reelprep.yml/dispatches", "-f", "ref=main"], capture_output=True, text=True)
    if p.returncode:
        sys.exit("실행기를 못 부름: " + (p.stderr or p.stdout)[-300:])
    end, state = time.time() + a.wait, "시작 기다리는 중"
    while time.time() < end:
        time.sleep(8)
        new = [x for x in runs() if x["id"] not in before]
        if new:
            state = f"{new[0]['status']} {new[0].get('conclusion') or ''} {new[0]['html_url']}"
            if new[0]["status"] == "completed":
                if new[0]["conclusion"] != "success":
                    sys.exit("실행기 실패: " + state)
                g = git("pull", "-q", "--no-rebase", "--no-edit", "origin", "main")
                if g.returncode:
                    sys.exit("받기 실패: " + g.stderr[-300:])
                print("내려받음 — 원고 시각", load(PLAN).get("dumped_at"))
                return
    sys.exit(f"{a.wait}초 안에 안 끝남 ({state}) — 잠시 뒤 `git pull` 하고 list로 확인")


def cmd_list(a):
    d = load(PLAN)
    print("원고 내려받은 시각:", d.get("dumped_at"))
    for r in d["rows"]:
        if get(r, "date") != (a.date or f"{kst():%Y-%m-%d}"):
            continue
        e = expected(r)
        print(f"{r['_row']}행 {get(r, 'time')[-5:]} [{get(r, 'status')}] {get(r, 'name')[:44]} · 음성 {get(r, 'voice') or '없음'} · S열 {'있음' if get(r, 'url') else '비었음'}"
              + (f" · ⚠ {' / '.join(e['errors'])}" if e["errors"] else ""))


def cmd_make(a):
    r = plan_row(a.row)
    e = expected(r)
    stop = [x for x in e["errors"] if "N열" not in x]
    if stop:
        sys.exit("만들 수 없음: " + " / ".join(stop))
    if not re.fullmatch(r"[a-z0-9-]+", a.short):
        sys.exit("약칭은 영문 소문자·숫자·하이픈만")
    key = a.key or key_of(get(r, "name"))
    scenes, pool, notes = layout(key, e, get(r, "name")) if key else ([], [], ["단지 key를 못 찾음 — --key로 주세요"])
    if not scenes:
        sys.exit("만들 수 없음: " + " / ".join(notes))
    slug = f"{get(r, 'date')}-{a.short}-reel"
    kind = get(r, "kind")
    spec = {"slug": slug, "title": " ".join(e["thumb"]), "series": "임대알람" if "임대" in kind else "내집마련" if "공공" in kind else "줍줍알람",
            "style": "story", "voice": e["voice"], "voice_speed": 1.0, "bgm": a.bgm, "thumb": {"lines": e["thumb"]}, "pool": pool, "scenes": scenes,
            "_plan": {"row": r["_row"], "date": get(r, "date"), "name": get(r, "name"), "key": key}}
    out = SPECS / f"{slug}.json"
    out.write_text(json.dumps(spec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for s in e["scenes"]:
        if s["raw_word"] and not s["word"]:
            notes.append(f"핵심어 '{s['raw_word']}'는 대본에 없는 말이라 뺌")
    print(out.relative_to(ROOT))
    print("\n".join(" · " + n for n in e["errors"] + notes))
    cmd_check(argparse.Namespace(slug=slug))


def cmd_check(a):
    spec = json.loads((SPECS / f"{a.slug}.json").read_text(encoding="utf-8"))
    bad = check_spec(spec)
    if bad is None:
        sys.exit("_plan이 없는 원고 — make로 만든 원고만 대조할 수 있음")
    if bad:
        sys.exit("원고와 다름:\n - " + "\n - ".join(bad))
    print("원고와 같음 ✔")


def cmd_youtube(a):
    """글.json: {"title", "line1"(설명 첫 줄), "facts": [..], "tags": [..], "comment"(질문 한 줄), "keywords": [3개], "source", "hash": [..], "deadline"(선택)}"""
    spec = json.loads((SPECS / f"{a.slug}.json").read_text(encoding="utf-8"))
    man = json.loads((ROOT / "reels" / a.slug / "manifest.json").read_text(encoding="utf-8"))
    if check_spec(spec):
        sys.exit("원고와 다름 — check 먼저")
    r, t = plan_row(spec["_plan"]["row"]), json.loads(Path(a.text).read_text(encoding="utf-8"))
    research = {x.get("단지명"): x for x in load(ROOT / "site/data/sheet/research.json")["rows"]}.get(get(r, "name"), {})
    fm = {"A": "A 미스터리 단지", "B": "B 이달의 N건", "C": "C 경쟁률 승부", "D": "D 나도 되나 체크", "E": "E 이번 달부터 바뀜"}
    memo = get(r, "memo")
    m = re.search(r"\[포맷:([A-E])\]", memo)
    hook = re.search(r"\[훅:[^\]]+\]", memo)
    dead = t.get("deadline") or str(research.get("접수 마감") or "")
    kw = t.get("keywords") or []
    desc = "\n".join([t["line1"], "📌 공고별 자격·일정 정리 👉 jupjupalarm.com", "", *t["facts"], "", f"출처: {t['source']}", "",
                      "※ 청약 전 입주자모집공고를 꼭 확인하세요. 이미지는 사업주체 제공(실제와 다를 수 있음). 내레이션은 AI 음성입니다.",
                      "인스타·스레드 @jupjup_alarm", "", " ".join(["#" + h.lstrip("#") for h in t["hash"] if h.lstrip("#") != "shorts"] + ["#shorts"])])
    row = [get(r, "date"), get(r, "time")[-5:].strip().zfill(5), a.slug, fm.get(m.group(1), "") if m else "", t["title"], desc, ", ".join(t["tags"]),
           t["comment"] + "\n공고별 자격·일정 정리는 jupjupalarm.com", man["video"], man["cover"], "대기", "", f"{round(man['duration'])}초",
           "", "", "", "", hook.group(0) if hook else "", "", "", "", "", "", dead, " / ".join(kw)]
    bad = []
    if len(row) != YT_HEAD:
        bad.append(f"칸 수 {len(row)} ≠ {YT_HEAD}")
    if len(t["title"]) > 60:
        bad.append(f"제목 {len(t['title'])}자 > 60자")
    if len(kw) != 3:
        bad.append("검색어는 3개")
    if not re.fullmatch(r"\d{4}-\d\d-\d\d|결과|상시|공고 전", dead):
        bad.append(f"접수 마감 형식이 틀림: {dead!r}")
    if not re.fullmatch(r"\d\d:\d\d", row[1]):
        bad.append(f"시각 형식이 틀림: {row[1]!r}")
    head = t["title"] + t["line1"]
    miss = [w for w in dict.fromkeys(" ".join(kw).split()) if w not in head]
    if bad:
        sys.exit("유튜브 행 문제:\n - " + "\n - ".join(bad))
    if miss:
        print("⚠ 제목·설명 첫 줄에 없는 검색어 낱말:", ", ".join(miss), file=sys.stderr)
    print(json.dumps({"range": "'유튜브'!A1:Y1", "values": [row], "S": man["video"] + "\n" + man["cover"], "S_cell": f"'오늘의 발행 플랜'!S{r['_row']}"}, ensure_ascii=False))


def cmd_check_youtube(a):
    r = next((x for x in load(YT)["rows"] if x.get("편ID") == a.slug), None)
    if not r:
        sys.exit("유튜브 탭에 이 편이 없음 (쓴 뒤 prep를 다시 했는지 확인)")
    man = json.loads((ROOT / "reels" / a.slug / "manifest.json").read_text(encoding="utf-8"))
    get_ = lambda part: next((str(v) for k, v in r.items() if part in k), "")
    bad = [n for n, ok in (("영상 주소", man["video"] in r.values()), ("표지 주소", man["cover"] in r.values()),
                           ("접수 마감", re.fullmatch(r"\d{4}-\d\d-\d\d|결과|상시|공고 전", get_("마감"))), ("목표 검색어", get_("검색어").count(" / ") == 2)) if not ok]
    p = next((x for x in load(PLAN)["rows"] if x["_row"] == (json.loads((SPECS / f"{a.slug}.json").read_text()).get("_plan") or {}).get("row")), None)
    if p and get(p, "url") != man["video"] + "\n" + man["cover"]:
        bad.append("발행 플랜 S열")
    if bad:
        sys.exit("시트에서 틀린 칸: " + ", ".join(bad))
    print("시트 유튜브 행·S열 ✔")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prep")
    p.add_argument("--wait", type=int, default=480)
    p = sub.add_parser("list")
    p.add_argument("--date", default="")
    p = sub.add_parser("make")
    p.add_argument("row")
    p.add_argument("short")
    p.add_argument("--key", default="")
    p.add_argument("--bgm", default="music/beat-one.mp3")
    sub.add_parser("check").add_argument("slug")
    p = sub.add_parser("youtube")
    p.add_argument("slug")
    p.add_argument("text")
    sub.add_parser("check-youtube").add_argument("slug")
    a = ap.parse_args()
    {"prep": cmd_prep, "list": cmd_list, "make": cmd_make, "check": cmd_check, "youtube": cmd_youtube, "check-youtube": cmd_check_youtube}[a.cmd](a)


if __name__ == "__main__":
    main()
