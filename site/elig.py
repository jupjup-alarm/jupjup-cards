"""신청 자격 빈칸 채우기 (2026-12-25 사용자 결정 — 사람·Mac 없이 돌아가게).

청약홈 공식 API에 있는 규제 정보(투기과열지구·조정대상지역·분양가상한제·주택 종류)를 법령 표에 대입한다.
  근거: 주택공급에 관한 규칙 제4조·제27조·제28조·제54조, 주택법 제57조의2·제64조, 시행령 별표 3
        (site/data/guide/rewin-resale-residence.json · first-priority.json 에 출처와 함께 정리됨 — 법이 바뀌면 두 가이드와 여기를 같이 고친다)
공고 json의 '공고문 기준 적용' 칸만 바꾼다. 공고문에서 적은 값이 있으면 그 값이 우선. 계산할 수 없는 것은 그대로 둔다.
시험: python3 site/tools/test_elig.py (공고문이 있는 공고의 실제 값과 대조)
"""
import json, re

TAG = "법령으로 계산"
SURE = ("의정부시", "구리시", "하남시", "고양시", "수원시", "성남시", "안양시", "부천시", "광명시", "과천시", "의왕시", "군포시")   # 과밀억제권역 전역
MIXED = ("남양주시", "시흥시")                                       # 일부만 과밀억제권역 — 인천도 구역마다 다름


def flags(row):
    try:
        r = json.loads(row.get("원본(JSON)") or "{}")
    except ValueError:
        return None
    if r.get("SPECLT_RDN_EARTH_AT") not in ("Y", "N"):
        return None
    return {"hot": r["SPECLT_RDN_EARTH_AT"] == "Y", "adj": r.get("MDAT_TRGET_AREA_SECD") == "Y", "cap": r.get("PARCPRC_ULS_AT") == "Y",
            "kook": r.get("HOUSE_DTL_SECD_NM") == "국민", "metro": r.get("SUBSCRPT_AREA_CODE_NM") in ("서울", "경기", "인천"), "sido": r.get("SUBSCRPT_AREA_CODE_NM"),
            "land": "토지임대" in (row.get("주택명") or "")}


def rules(f, sigungu):
    """규제 정보 → {항목: 값}. 확실하지 않은 항목은 넣지 않는다."""
    o, reg = {}, f["hot"] or f["adj"]
    if f["land"] or not f["metro"]:
        return o
    o["재당첨"] = "10년" if f["cap"] or f["hot"] else "7년" if f["adj"] else "없음"
    if reg or f["cap"]:
        o["전매"] = "최대 3년"
    elif f["sido"] == "서울" or (sigungu or "").split(" ")[0] in SURE:
        o["전매"] = "1년"
    elif f["sido"] == "인천" or (sigungu or "").split(" ")[0] in MIXED:
        o["전매"] = "6개월~1년 (구역에 따라 달라요)"
    else:
        o["전매"] = "6개월"
    o["거주의무"] = "분양가상한제 주택이라 최대 5년까지 붙을 수 있어요" if f["cap"] else "없음"
    if f["kook"]:
        o["통장"] = "필요 · 1순위는 가입 2년, 24회 이상 납입" if reg else "필요 · 1순위는 가입 1년, 12회 이상 납입"
        o["대상"] = "무주택세대구성원"
    else:
        o["통장"] = "필요 · 1순위는 가입 2년과 지역·면적별 예치금" if reg else "필요 · 1순위는 가입 1년과 지역·면적별 예치금"
        o["대상"] = "서울·경기·인천에 사는 성년자" + (" · 1순위는 세대주, 2주택 이상이 아니고 5년 안에 당첨된 적 없는 세대" if reg else "")
    city = "서울" if f["sido"] == "서울" else "인천" if f["sido"] == "인천" else (sigungu or "").split(" ")[0]
    if city and not f["kook"]:
        o["거주지역"] = f"{city} 거주자 먼저" + (" (보통 2년 이상 산 사람)" if f["hot"] else "") + " · 다른 수도권 거주자도 신청 가능"
    return o


def cols(text):
    """'단지 주요정보' 표를 칸 자리로 읽는다 — 값이 두세 줄로 나뉘면 줄 순서로는 재당첨·전매가 뒤바뀐다 (2026-12-25 영종)."""
    ls = text[:60000].split("\n")
    for i, l in enumerate(ls):
        if re.search(r"재당첨 ?제한\s{2,}전매 ?제한\s{2,}거주 ?의무", l):
            break
    else:
        return {}
    mid = lambda m: (m.start() + m.end()) / 2
    head = [(mid(m), re.sub(r"\s", "", m.group(0))) for m in re.finditer(r"\S+(?: \S+)*", l)]
    got = {h: "" for _, h in head}
    for l2 in ls[i + 1:i + 9]:
        if re.search(r"구분|공고일|유의사항", l2):
            break
        for m in re.finditer(r"\S+(?: \S+)*", l2):
            h = min(head, key=lambda x: abs(x[0] - mid(m)))[1]
            got[h] += " " + m.group(0)
    o = {}
    for h, v in got.items():
        k = "재당첨" if "재당첨" in h else "전매" if "전매" in h else "거주의무" if "거주" in h else None
        m = re.search(r"없음|미적용|해당 ?없음|\d+ ?(?:년|개월)|소유권이전등기[^\s*]*까지", v)
        if k and m:
            o[k] = "없음" if re.match(r"없음|미적용|해당", m.group(0)) else m.group(0).replace(" ", "")
    return o


def notice(text):
    """공고문 첫 장 '단지 주요정보' 표 → 실제 값 (청약홈 표준 서식). 없으면 {}."""
    o = {}
    flat = re.sub(r"\s+", " ", text[:60000])
    m = re.search(r"재당첨 ?제한 전매 ?제한 거주 ?의무 ?기간(?: 분양가상한제)?(?: 택지유형)? (없음|미적용|해당없음|\d+ ?년) (?:최초 당첨자 ?발표일 ?\([^)]*\) ?로?부터 ?)?(없음|해당없음|\d+ ?(?:년|개월)|소유권[^없미]{0,60}?까지)(.{0,90}?) (없음|미적용|해당없음|\d+ ?년)(?= )", flat)
    if m:
        nz = lambda s: "없음" if s in ("미적용", "해당없음") else s.replace(" 년", "년").strip()
        o["재당첨"], o["전매"], o["거주의무"] = nz(m.group(1)), nz(m.group(2)), nz(m.group(4))
    o.update(cols(text))
    m = re.search(r"무순위\(사후\) ?입주자모집공고일 현재 (.{1,14}?)에 거주하는 무주택세대구성원", flat)
    if m:
        o["거주지역"] = "전국 어디에 살아도 신청 가능" if m.group(1) in ("전국", "국내") else re.sub(r"[‘’'\"]", "", m.group(1)) + "에 사는 사람만"
    m = re.search(r"주택유형 +해당지역 +기타지역[^\n]*\n\s*(?:민영|국민)[^\s]* +([^\n]{4,60}?거주자)", text)
    if m:
        z = re.sub(r"입주자 ?모집공고일 ?(현재|기준)?", "", re.sub(r"\s+", " ", m.group(1))).replace("경기도 ", "").replace("특별시", "").replace("광역시", "").strip()
        if not re.search(r"수도권|(?<!\d)년 이상|(?<!\d)개월 이상", z) and len(z) < 30:   # 글자가 빠진 표는 쓰지 않는다
            o["거주지역"] = z.replace(" 계속 거주자", " 산 사람") + "에게 먼저 배정"
    return o


def fill(rows, row, sigungu, first=None, text=""):
    """자격 표의 빈칸을 채운 새 표. first = 같은 단지 첫 분양의 청약홈 행(무순위에는 규제 정보가 없어서)."""
    f = flags(row or {}); src = TAG
    base = f is None and first is not None
    if base:
        f, src = flags(first), "첫 분양 기준"
    real = notice(text)
    if not f and not real:
        return rows
    v, out = dict(rules(f, sigungu) if f else {}), []
    if base and v:   # 무순위의 재당첨 제한은 규제지역일 때만 붙는다 (분양가상한제여도 비규제지역 무순위는 '없음' — 공고문 10건으로 확인, test_elig.py 2026-12-25)
        v["재당첨"] = "10년" if f["hot"] else "7년" if f["adj"] else "없음"
    v.update(real)
    for r in rows:
        k, val = r[0], str(r[1])
        if "공고문 기준 적용" not in val:
            out.append(r); continue
        p = []
        if "재당첨" in k and v.get("재당첨"):
            p.append(("재당첨 제한 " if "전매" in k or "거주" in k else "") + v["재당첨"])
        if "전매" in k and v.get("전매"):
            p.append(("전매 제한 " if p or "거주" in k else "") + v["전매"])
        if ("거주의무" in k or "거주 의무" in k) and v.get("거주의무"):
            p.append(("거주의무 " if p else "") + v["거주의무"])
        if not p and (not base or real.get("거주지역")):
            if "통장" in k and "소득" not in k:
                p.append(None if base or not f else v.get("통장"))
            elif re.search(r"거주지역|해당지역|지역 우선|신청 지역", k) and "소득" not in k:
                p.append(real.get("거주지역") if base or not f else v.get("거주지역"))
            elif re.search(r"^(신청 자격|신청 대상|대상)$", k):
                p.append(None if base or not f else v.get("대상"))
        p = [x for x in p if x]
        used = [n for n in ("재당첨", "전매", "거주의무", "거주지역") if n in k.replace(" ", "") or (n == "거주지역" and "해당지역" in k)]
        tag = [] if real and used and all(n in real for n in used) else [src]
        out.append([k, " · ".join(p)] + tag if p else r)
    return out
