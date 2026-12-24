"""가이드 안 '실제 공고로 보면' 칸 (2026-12-24 — 서치콘솔 대응: 제도 설명만 있는 글에 줍줍알람이 모은 실제 숫자를 붙임).

본문에 `:::live 이름` 한 줄을 쓰면 빌드가 지금까지 모은 공고 데이터로 문장과 표를 만든다 (모델 없음, 공고가 늘면 자동 갱신).
숫자는 청약홈 공식 경쟁률·당첨 가점과 각 공고의 보증금·월세 그대로이고, 가운데값·비율만 여기서 계산한다.
자료가 적으면(MIN 미만) 칸을 만들지 않는다. 기준일은 오늘이 아니라 쓰인 공고의 마지막 접수 마감일 — 데이터가 안 바뀌면 글도 안 바뀐다.
"""
import statistics as st

MIN = 5
RATE = 0.045


def won(v):
    m = int(v) // 10000
    e, r = divmod(m, 10000)
    k = (int(v) % 10000) // 1000 if v < 10_000_000 else 0
    return (f"{e}억" if e else "") + (f"{r:,}만" if r or not e else "") + (f"{k}천" if k else "") + "원"


def num(v):
    return f"{v:,.1f}".rstrip("0").rstrip(".") if v < 100 else f"{v:,.0f}"


def day(iso):
    y, m, d = iso.split("-")
    return f"{y}년 {int(m)}월 {int(d)}일"


def josa(w, a, b):
    """받침이 있으면 a, 없으면 b (은/는, 이/가)."""
    c = ord(w[-1]) - 0xAC00
    return w + (a if 0 <= c < 11172 and c % 28 else b)


def span(ns):
    e = sorted(n["rcpt"][1] or n["rcpt"][0] for n in ns)
    return f"{day(e[0])}~{day(e[-1])} 접수 마감"


def name(n):
    t = n.get("complex") or n["title"]
    return f"[{t[:26] + ('…' if len(t) > 26 else '')}]({n['url']})"


def where(n):
    return f"{n['sido']} {n.get('sigungu') or ''}".strip()


def cell(n):
    """단지 이름 + 아래 줄에 지역 (휴대폰에서 칸이 잘리지 않게 한 칸으로)."""
    return f"{name(n)}<br><small>{where(n)}</small>"


def table(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(r) + " |" for r in rows])


def rate(n):
    """공고 전체 평균 경쟁률 = 접수 합계 ÷ 공급 합계 (무순위·임의공급처럼 타입마다 한 줄인 공고만)."""
    c = n.get("comp")
    if not c or not c["rows"]:
        return None
    s, a = sum(r["supply"] for r in c["rows"]), sum(r["apply"] for r in c["rows"])
    return (a / s, s, a) if s else None


def mujeonwi(notices):
    xs = [(n, *rate(n)) for n in notices if n["kind"] == "mujeonwi" and rate(n)]
    if len(xs) < MIN:
        return ""
    rs = [x[1] for x in xs]
    under = [x for x in xs if x[1] < 1]
    small, big = [x[1] for x in xs if x[2] <= 5], [x[1] for x in xs if x[2] > 30]
    out = [f"줍줍알람이 모은 무순위·잔여세대 공고 가운데 청약홈 경쟁률이 나온 **{len(xs)}곳**({span([x[0] for x in xs])})을 계산해 봤어요. "
           f"평균 경쟁률의 가운데값은 **{num(st.median(rs))}대 1**이고, {len(under)}곳({round(len(under) * 100 / len(xs))}%)은 모집 세대보다 접수가 적어 미달이었어요."]
    if len(small) >= 3 and len(big) >= 3:
        out.append(f"몇 세대가 나왔는지에 따라 크게 갈려요. 5세대 이하로 나온 {len(small)}곳의 가운데값은 {num(st.median(small))}대 1, 30세대 넘게 나온 {len(big)}곳은 {num(st.median(big))}대 1이었어요.")
    area = []
    for s in ("서울", "경기", "인천"):
        v = [x[1] for x in xs if x[0]["sido"] == s]
        if len(v) >= 3:
            area.append([f"{s}<br><small>{len(v)}곳</small>", f"{num(st.median(v))}대 1", f"{num(max(v))}대 1", f"{sum(r < 1 for r in v)}곳"])
    if len(area) > 1:
        out.append(table(["지역", "가운데값", "가장 높은 곳", "미달"], area))
    top = sorted(xs, key=lambda x: -x[1])[:5]
    out.append("경쟁률이 가장 높았던 5곳이에요. 대부분 남은 집이 몇 세대뿐이었어요." if all(x[2] <= 10 for x in top) else "경쟁률이 가장 높았던 5곳이에요.")
    out.append(table(["단지", "모집", "접수", "평균 경쟁률"], [[cell(n), f"{s:,}세대", f"{a:,}건", f"{num(r)}대 1"] for n, r, s, a in top]))
    out.append("전체 표는 [청약 경쟁률 모음](/competition/)에, 1순위에서 미달이 나 줍줍으로 다시 나올 수 있는 단지는 [줍줍 나올 수 있는 단지](/mujeonwi-watch/)에 있어요.")
    return "\n\n".join(out)


def gajeom(notices, scores):
    by = {n["key"]: n for n in notices}
    xs = [(by[k], r) for k, v in scores.items() if k in by for r in v.get("rows") or [] if r.get("min") and r["area"] == "해당지역"]
    if len(xs) < MIN:
        return ""
    mins = [r["min"] for _, r in xs]
    ns = list({n["key"]: n for n, _ in xs}.values())
    cut = lambda t: sum(m <= t for m in mins)
    out = [f"제도만 보면 내 점수가 높은지 낮은지 알기 어려워요. 줍줍알람이 모은 청약홈 당첨 가점 가운데 해당지역 최저 점수가 공개된 **{len(ns)}개 단지 {len(xs)}개 주택형**({span(ns)})을 정리했어요. "
           f"당첨 최저 가점의 가운데값은 **{num(st.median(mins))}점**, 가장 낮은 곳은 {num(min(mins))}점, 가장 높은 곳은 {num(max(mins))}점이었어요.",
           table(["내 가점", "최저 가점이 이 점수 이하였던 주택형"], [[f"{t}점", f"{len(xs)}개 중 {cut(t)}개 ({round(cut(t) * 100 / len(xs))}%)"] for t in (30, 40, 50, 60)])]
    lo, hi = sorted(xs, key=lambda x: x[1]["min"])[:3], sorted(xs, key=lambda x: -x[1]["min"])[:3]
    ty = lambda r: f"{float(''.join(c for c in r['type'] if c.isdigit() or c == '.')):.0f}㎡"
    seen, rows = set(), []
    for n, r in hi + lo[::-1]:
        if (n["key"], r["type"]) not in seen:
            seen.add((n["key"], r["type"]))
            rows.append([cell(n).replace("</small>", f" · {ty(r)}</small>"), f"{num(r['min'])}점", f"{num(r['avg'])}점"])
    out += ["가장 높았던 주택형 3개와 가장 낮았던 3개예요.", table(["단지", "최저", "평균"], rows),
            "지난 결과라 다음 단지의 커트라인을 뜻하지는 않아요. 내 점수를 넣어 비교하려면 [당첨 가점 커트라인](/scores/)에서 볼 수 있어요."]
    return "\n\n".join(out)


def _rent(notices, ok):
    """(공고, 임대조건 한 줄) — 보증금·월세가 모두 있는 것."""
    return [(n, m) for n in notices if n["kind"] == "rental" and ok(n) for m in n.get("rent_models") or [] if m.get("deposit") and m.get("monthly") and m.get("excl")]


def _med(ms):
    d, w, a = (st.median([m[k] for m in ms]) for k in ("deposit", "monthly", "excl"))
    return d, w, a


def happy(notices):
    xs = _rent(notices, lambda n: "행복주택" in (n.get("kind_label") or ""))
    ns = list({n["key"]: n for n, _ in xs}.values())
    if len(ns) < MIN:
        return ""
    grp = [("대학생·청년", lambda t: "청년" in t or "대학생" in t), ("신혼부부·한부모", lambda t: "신혼" in t or "한부모" in t), ("고령자", lambda t: "고령" in t), ("주거급여수급자", lambda t: "주거급여" in t)]
    rows, first = [], {}
    for lab, f in grp:
        ms = [(n, m) for n, m in xs if f(m.get("target") or "")]
        k = len({n["key"] for n, _ in ms})
        if k >= 3:
            d, w, a = _med([m for _, m in ms])
            lo = min(ms, key=lambda x: x[1]["monthly"])
            first[lab] = (d, w)
            rows.append([f"{lab}<br><small>{k}곳 · {a:.0f}㎡</small>", won(d), won(w), won(lo[1]["monthly"])])
    if len(rows) < 2:
        return ""
    out = [f"줍줍알람이 정리한 수도권 행복주택 공고 가운데 보증금과 월세가 공개된 **{len(ns)}곳**({span(ns)})의 실제 금액이에요. 가운데값이라 절반은 이보다 싸고 절반은 비싸요.",
           table(["계층", "보증금", "월세", "가장 낮은 월세"], rows)]
    ys = []
    for n in ns:
        c = [m for k, m in xs if k is n and ("청년" in (m.get("target") or "") or "대학생" in (m.get("target") or ""))]
        if c:
            ys.append((n, min(c, key=lambda m: m["monthly"])))
    ys.sort(key=lambda x: x[1]["monthly"])
    if len(ys) >= 4:
        a, b = ys[0], ys[-1]
        out.append(f"같은 청년 계층이라도 동네에 따라 차이가 커요. 단지마다 가장 싼 방만 모으면 {josa(where(a[0]), '은', '는')} 월 {won(a[1]['monthly'])}, {josa(where(b[0]), '은', '는')} 월 {won(b[1]['monthly'])}이었어요. 방 크기도 {min(m['excl'] for _, m in ys):.0f}~{max(m['excl'] for _, m in ys):.0f}㎡로 달라요.")
        out.append(table(["단지", "면적", "보증금", "월세"], [[cell(n), f"{round(m['excl'], 1):g}㎡", won(m["deposit"]), won(m["monthly"])] for n, m in ys[:8]]))
    out.append("보증금이 큰 집은 월세만 보면 싸 보여요. 비교할 때는 보증금을 월세로 바꿔 함께 보세요. [전월세 전환 계산기](/tools/jeonse-monthly/)로 계산할 수 있어요.")
    return "\n\n".join(out)


def types(notices):
    rows, ns = [], []
    for lab, key in (("영구임대", "영구임대"), ("국민임대", "국민임대"), ("행복주택", "행복주택"), ("10년 공공임대", "10년")):
        xs = _rent(notices, lambda n: key in (n.get("kind_label") or ""))
        k = {n["key"]: n for n, _ in xs}
        if len(k) >= 3:
            ns += k.values()
            d, w, a = _med([m for _, m in xs])
            rows.append((w + d * RATE / 12, [lab, f"{len(k)}곳 · {a:.0f}㎡", won(d), won(w), won(round((w + d * RATE / 12) / 1000) * 1000)]))
    if len(rows) < 2 or len(ns) < MIN:
        return ""
    lo, hi = min(rows)[1], max(rows)[1]
    return "\n\n".join([
        f"시세의 몇 %라는 말은 와닿지 않죠. 줍줍알람이 정리한 수도권 공고 {len(ns)}곳({span(ns)})의 실제 금액으로 유형을 비교했어요. 모두 가운데값이고, 마지막 칸은 보증금을 연 4.5%로 월세에 합친 계산값이에요.",
        table(["유형", "보증금", "월세", "합치면"], [[f"{r[0]}<br><small>{r[1]}</small>", *r[2:]] for _, r in rows]),
        f"보증금까지 합쳐 보면 {josa(lo[0], '이', '가')} 월 {lo[4]}으로 가장 낮고, {josa(hi[0], '이', '가')} 월 {hi[4]}으로 가장 높아요. 면적이 서로 달라 같은 크기 비교는 아니에요. 지금 신청할 수 있는 곳은 [임대 공고 모음](/type/rental/)에 있어요."])


def national(notices):
    xs = _rent(notices, lambda n: "국민임대" in (n.get("kind_label") or ""))
    ns = list({n["key"]: n for n, _ in xs}.values())
    if len(ns) < 4:
        return ""
    ms = [m for _, m in xs]
    d, w, a = _med(ms)
    lo = [(n, min((m for k, m in xs if k is n), key=lambda m: m["monthly"])) for n in ns]
    lo.sort(key=lambda x: x[1]["monthly"])
    return "\n\n".join([
        f"줍줍알람이 정리한 수도권 국민임대 공고 {len(ns)}곳({span(ns)})의 주택형 {len(ms)}개를 모으면, 가운데값은 {a:.0f}㎡에 보증금 {won(d)}, 월세 {won(w)}이에요. 단지마다 월세가 가장 낮은 주택형은 이래요.",
        table(["단지", "면적", "보증금", "월세"], [[cell(n), f"{round(m['excl'], 1):g}㎡", won(m["deposit"]), won(m["monthly"])] for n, m in lo]),
        f"{sum('예비' in n['title'] for n in ns)}곳은 예비입주자 모집이었어요. 당첨돼도 빈집이 나올 때까지 순번을 기다려야 해요."])


def newlywed(notices):
    sale = [(n, max((m for m in n["models"] if m.get("max")), key=lambda m: m["max"])) for n in notices if n["kind"] == "newlywed" and any(m.get("max") for m in n.get("models") or [])]
    rent = _rent(notices, lambda n: "신혼희망타운" in n["title"] or "신혼희망" in (n.get("kind_label") or ""))
    rn = list({n["key"]: n for n, _ in rent}.values())
    if len(sale) + len(rn) < MIN or len(sale) < 3:
        return ""
    sale.sort(key=lambda x: x[1]["max"])
    out = [f"줍줍알람이 정리한 신혼희망타운 분양 공고 {len(sale)}곳({span([n for n, _ in sale])})의 최고 분양가예요. {where(sale[0][0])} {won(sale[0][1]['max'])}부터 {where(sale[-1][0])} {won(sale[-1][1]['max'])}까지 벌어져요.",
           table(["단지", "공급", "최고 분양가"], [[cell(n), f"{n['units']:,}세대", won(m["max"])] for n, m in sale])]
    if rn:
        lo = sorted(((n, min((m for k, m in rent if k is n), key=lambda m: m["monthly"])) for n in rn), key=lambda x: x[1]["monthly"])
        out += ["신혼희망타운 안에는 분양 대신 빌려 사는 행복주택도 섞여 있어요. 최근 공고의 가장 낮은 임대 조건이에요.",
                table(["단지", "면적", "보증금", "월세"], [[cell(n), f"{round(m['excl'], 1):g}㎡", won(m["deposit"]), won(m["monthly"])] for n, m in lo])]
    return "\n\n".join(out)


def render(kind, notices, scores):
    f = {"mujeonwi": mujeonwi, "happy": happy, "types": types, "national": national, "newlywed": newlywed}.get(kind)
    return gajeom(notices, scores) if kind == "gajeom" else f(notices) if f else ""
