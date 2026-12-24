"""원고 ↔ LH 공고문 대조 (2026-12-24 사용자 결정 — 수원당수 A-5: 마감 16:00이 16:10으로, 120명 중 80명 주거약자용이 빠진 채 게시됨).

공고문 글자(site/data/notice_text/<key>.txt, 없으면 LH에서 받음)에 원고의 시각·날짜·금액·인원이 있는지 본다. 모델 없음, 몇 초.
시각은 공고문만 기준: LH 시스템 자료(시트 'LH공고')는 마감을 16:10·16:05로 10분쯤 늦게 적어 두는데, 공고문이 안내하는 마감은 16:00이다.
**경고만** 하고 막지 않는다 — PDF 표가 깨져 나오면 맞는 값도 못 찾을 수 있으니, 경고가 나온 값만 공고문에서 직접 확인한다.

  python3 tools/notice_check.py <key> 원고.txt [원고2.txt …]   # 스레드·캡션·대본을 파일로 저장해 (③)
  python3 tools/notice_check.py --apt <key> …                 # 사이트 공고 JSON (⑦)
  python3 tools/notice_check.py --plan                        # plan.json의 오늘 릴스 행 (④)
종료 코드: 0 문제 없음 · 1 경고 있음 · 2 공고문이 없어 못 봄
"""
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEXT = ROOT / "site/data/notice_text"
SHEET = ROOT / "site/data/sheet"
MONEY = r"(?:\d+억(?:\s?[\d,]+만)?|[\d,]+만)(?:\s?\d천)?(?:\s?[\d,]+)?\s?원"


def rows(name):
    p = SHEET / f"{name}.json"
    return json.loads(p.read_text(encoding="utf-8"))["rows"] if p.exists() else []


def research(key):
    pan = key[2:]
    return next((r for r in reversed(rows("research")) if f"panId={pan}" in str(r.get("출처 URL"))), {}) if key.startswith("lh") else {}


def notice(key):
    p = TEXT / f"{key}.txt"
    if not p.exists() and key.startswith("lh"):      # ⓪ 수집기가 아직 안 돈 새 공고
        import requests
        sys.path.insert(0, str(ROOT / "tools"))
        import lh_files
        try:
            lh_files.run(key, requests.Session(), url=f"https://apply.lh.or.kr/lhapply/apply/wt/wrtanc/selectWrtancInfo.do?panId={key[2:]}")
        except Exception as e:  # noqa: BLE001
            print("공고문 받기 실패:", str(e)[:120])
    return p.read_text(encoding="utf-8") if p.exists() else ""


def lh_row(key):
    """LH 공고 상세 API 값(시트 'LH공고' 탭) — 공고문 글자에 없는 합계·평균 금액을 확인하는 둘째 공식 자료."""
    return " ".join(str(v) for x in rows("lh") if f"lh{x.get('공고ID')}" == key for v in x.values())


def won(t):
    t = re.sub(r"[\s,]", "", t)
    m = re.match(r"(?:(\d+)억)?(?:(\d+)만)?(?:(\d)천)?(\d+)?원", t)
    e, man, ch, w = (int(x or 0) for x in m.groups())
    return e * 10**8 + man * 10**4 + ch * 1000 + w


def check(key, draft, txt, r, extra=""):
    """경고 문장 목록."""
    warn = []
    flat = re.sub(r"[ \t]+", " ", txt)
    nums = {int(x.replace(",", "")) for x in re.findall(r"\d[\d,]*", flat) if x.replace(",", "")}
    api = {int(x.replace(",", "")) for x in re.findall(r"\d[\d,]*", extra) if x.replace(",", "")} | {won(m.group(0)) for m in re.finditer(MONEY, extra)}
    nums |= api
    # 만원 단위 표기('34,500만원')까지 원으로
    has = lambda v: v in nums or (v % 1000 == 0 and v // 1000 in nums) or (v % 10000 == 0 and v // 10000 in nums)
    # 1) 시각
    times = {f"{int(h):02d}:{m}" for h, m in re.findall(r"\b(\d{1,2}):(\d\d)\b", flat)} | {f"{int(h):02d}:{int(m or 0):02d}" for h, m in re.findall(r"(\d{1,2})시(?:\s?(\d{1,2})분)?", flat)}
    end = str(r.get("접수 마감") or "")
    on_end = set()
    if re.match(r"\d{4}-\d\d-\d\d", end):
        mo, d = int(end[5:7]), int(end[8:10])
        on_end = {f"{int(h):02d}:{m}" for h, m in re.findall(rf"0?{mo}\.\s?0?{d}\.?\s?\([월화수목금토일]\)\s?(\d{{1,2}}):(\d\d)", flat)}
    for m in re.finditer(r"(오후\s?|오전\s?)?(\d{1,2})(?::(\d\d)|시(?:\s?(\d{1,2})분)?)(?!간)", draft):
        h = int(m.group(2)) + (12 if (m.group(1) or "").startswith("오후") and int(m.group(2)) < 12 else 0)
        t = f"{h:02d}:{int(m.group(3) or m.group(4) or 0):02d}"
        if h < 6 or h > 23:
            continue
        if t not in times:
            warn.append(f"시각 '{m.group(0).strip()}' — 공고문에 없는 시각" + (f" (접수 마감일 시각: {', '.join(sorted(on_end))})" if on_end else ""))
    # 2) 날짜 (1/7 · 1월 7일)
    dates = {(int(a), int(b)) for a, b in re.findall(r"(?<!\d)(?=(\d{1,2})\s?[./월]\s?(\d{1,2})(?!\d))", flat)}      # 겹쳐 읽기: '27.01.05'에서 1/5도
    for m in re.finditer(r"(?<![\d/.,])(\d{1,2})(?:/|월\s?)(\d{1,2})(?:일)?(?![\d/%])", draft):
        a, b = int(m.group(1)), int(m.group(2))
        if 1 <= a <= 12 and 1 <= b <= 31 and (a, b) not in dates:
            warn.append(f"날짜 '{m.group(0)}' — 공고문에 없는 날짜")
    # 3) 금액
    for m in re.finditer(MONEY + r"(대)?", draft):
        s, tail = m.group(0), draft[m.end():m.end() + 6]
        before = draft[max(0, m.start() - 12):m.start()]
        v = won(s.rstrip("대"))
        if re.search(r"약\s?$|환산|합치|차이|주변|시세|저렴", before) or re.match(r"\s?(쯤|안팎|정도|차이|저렴)", tail):
            continue        # 어림·계산값은 대조 대상이 아님
        if m.group(1):
            unit = 10**8 if re.match(r"\d+억원?대", s.replace(" ", "")) else 10**4 if "만" in s else 0
            if unit and not any(v <= n < v + unit or v <= n * 1000 < v + unit for n in nums):
                warn.append(f"금액 '{s}' — 이 범위의 금액이 공고문에 없음")
        elif not has(v) and not any(k // 1000 * 1000 == v for k in nums if k > 10000):
            warn.append(f"금액 '{s}' — 공고문에 없는 값")
    # 4) 모집 인원·호수 (타입별 인원을 더한 값은 맞는 것으로)
    parts = [int(x) for x in re.findall(r"(?:^|[·(,—-])[^·,]*?[A-Za-z형)]\S*\s(\d{1,4})(?=[·,\s(]|$)", str(r.get("공급세대") or ""))][:12]
    sums = {0}
    for x in parts:
        sums |= {y + x for y in sums}
    for m in re.finditer(r"(?<![\d,.~])(\d[\d,]*)\s?(명|호|세대)(?![선실])", draft):
        n = int(m.group(1).replace(",", ""))
        if n >= 10 and n not in nums and n not in sums:
            warn.append(f"인원·호수 '{m.group(0)}' — 공고문에 없는 숫자 (합계라면 더한 값이 맞는지 확인)")
    # 5) 아무나 못 넣는 물량
    if "주거약자" in flat and "주거약자" not in draft and "행복주택" in flat and "공공분양주택 입주자모집" not in flat[:3000]:
        ty = re.search(r"주거약자용 ?주택 ?\(([^)]{3,60})\)", flat)
        sup = str(r.get("공급세대") or "")
        n = sum(int(x) for x in re.findall(r"주거약자[^)·]*\)\s?(\d+)", sup))
        tot = re.search(r"(\d[\d,]*)\s?(?:명|호)", sup)
        share = n / int(tot.group(1).replace(",", "")) if n and tot else 0
        if share >= 0.1 or (ty and not n):
            warn.append("주거약자용 물량이 원고에 없음 — " + (f"모집 {tot.group(1)} 중 {n}" if n else f"타입 {ty.group(1)}") + "은 65세 이상·장애인 등 요건이 있어야 신청 가능")
    only = [w for w in ("남성전용", "여성전용") if w in re.sub(r"\s", "", flat)]
    for w in only if len(only) == 1 else []:       # 둘 다 있으면 집마다 나뉜 공고라 빼먹은 조건이 아님
        if w[:2] not in draft:
            warn.append(f"공고문에 '{w}'이 있는데 원고에 없음")
    return list(dict.fromkeys(warn))


def apt_text(d):
    keep = [d.get("units_note"), " ".join(m.get("type", "") + " " + (m.get("target") or "") for m in d.get("rent_models") or []), d.get("take"), d.get("who"), d.get("receipt_note"), *(x[1] for x in d.get("faq") or []), *(x[1] for x in d.get("eligibility") or []), *(s.get("note") for s in d.get("schedule") or [])]
    return re.sub(r"\{[dr]:[^}]*\}", "", "\n".join(str(x) for x in keep if x))


def run(key, draft, label):
    txt = notice(key)
    if len(txt) < 2000:
        print(f"{label}: 공고문 글자가 없어 대조 못 함 ({key})")
        return 2
    w = check(key, draft, txt, research(key), lh_row(key))
    print(f"{label}: " + ("문제 없음 ✔" if not w else f"경고 {len(w)}건 — 공고문에서 직접 확인"))
    for x in w:
        print("  ⚠", x)
    return 1 if w else 0


def main(a):
    if not a:
        sys.exit(__doc__)
    if a[0] == "--apt":
        out = [0]
        for k in a[1:]:
            f = ROOT / f"site/data/apt/{k}.json"
            if f.exists():
                out.append(run(k, apt_text(json.loads(f.read_text(encoding="utf-8"))), k))
            else:
                print(f"{k}: 페이지 원고 없음 (건너뜀)")
        return max(out)
    if a[0] == "--plan":
        amap = json.loads((ROOT / "site/data/assets_map.json").read_text(encoding="utf-8"))
        t, out = f"{datetime.now(timezone.utc) + timedelta(hours=9):%Y-%m-%d}", [0]
        for r in rows("plan"):
            key = (amap.get(r.get("단지명")) or {}).get("key", "")
            if r.get("날짜") == t and key.startswith("lh"):
                out.append(run(key, "\n".join(str(r.get(c) or "") for c in ("숏츠 대본(장면별 ---)", "인스타 카드뉴스 최종본(③)", "인스타 캡션 최종본(③)")), f"{r['_row']}행 {r['단지명'][:24]}"))
        return max(out)
    return run(a[0], "\n".join(Path(p).read_text(encoding="utf-8") for p in a[1:]), a[0])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
