#!/usr/bin/env python3
"""줍줍알람 사이트 생성기 — site/data → site/public

    python3 site/build.py            # 오늘(한국 시간) 기준으로 전체 빌드
    python3 site/build.py --today 2026-11-02   # 날짜를 정해 미리보기

입력
  data/applyhome.json   '청약홈API' 탭 행 (⑦이 매일 덮어씀)
  data/apt/{key}.json   공고별 편집 데이터 (⑦이 작성: 한마디·FAQ·자격·이미지 등)
  data/regions.json     지역 슬러그 표
  data/state.json       첫 공개일·내용 지문 (빌드가 갱신, 커밋할 것)
출력
  public/               Cloudflare Pages가 그대로 배포 (빌드 명령 없음)
검사에 실패하면 종료 코드 1 — 그때는 푸시하지 않는다.
"""
import argparse, datetime as dt, functools, hashlib, html, json, os, re, shutil, sys
from pathlib import Path
from xml.sax.saxutils import escape as xesc

from jinja2 import Environment, FileSystemLoader, select_autoescape
sys.path.insert(0, str(Path(__file__).resolve().parent))
import guides as GUIDES
import tools as TOOLS_PAGES   # 도구 (/tools/) — 2026-11-20
import report as REPORT       # 월간 청약 결산 (/report/) — 2026-11-20
import cases as CASES         # 상황별 풀이 (/case/) — 2026-12-25
import after as AFTER         # 분양 그 후 (/after/) — 2026-12-25
import elig as ELIG           # 자격 빈칸을 법령으로 채우기 — 2026-12-25
import analysis as ANALYSIS   # 줍줍 분석 (/analysis/) — 2026-11-22
from markupsafe import Markup
sys.path.append(str(Path(__file__).resolve().parent.parent / "tools"))
import rentcmp                # 임대 월세 비교 — 릴스와 같은 기준 (2026-12-24)

SITE = Path(__file__).resolve().parent
REPO = SITE.parent
DATA = SITE / "data"
PUB = SITE / "public"
BASE = "https://jupjupalarm.com"
IG = "https://www.instagram.com/jupjup_alarm/"
THREADS = "https://www.threads.net/@jupjup_alarm"
KAKAO = "https://open.kakao.com/o/glNu0yVi"   # 카카오톡 오픈채팅 알림방 (2026-11-04 개설)
BLOG = "https://blog.naver.com/jupjupalarm"          # 청약노트 네이버 블로그 (연관 채널)
YOUTUBE = "https://www.youtube.com/channel/UCbIKC-joj_M279Tii7sLSiA"
# 쿠팡 파트너스 다이나믹 배너 (공고 페이지). mq = 이 화면 조건일 때만 불러옴(숨긴 채 노출되지 않게)
COUPANG = {
    "pc": {"mq": "(min-width:1024px)", "height": 298,
           "opts": {"id": 1044288, "template": "carousel", "trackingCode": "AF3230467", "subId": "jupjupalarm", "width": "100%", "height": "298", "tsource": ""}},
    # 메인: 첫 공고 묶음 아래 가로형 (PC 배너 id를 크기만 바꿔 씀)
    "home": {"mq": "(min-width:768px)", "height": 140,
             "opts": {"id": 1044288, "template": "carousel", "trackingCode": "AF3230467", "subId": "jupjupalarm", "width": "100%", "height": "140", "tsource": ""}},
    # 메인 모바일 (사용자 결정 2026-10-29: 시안 A 첫 묶음 아래 띠 + 시안 C 목록 끝 큰 배너).
    # 모바일 전용 배너 id 1044447 (사용자 생성 2026-10-29, 원본 300×120 — 폭은 100%로 맞춤)
    "home_mo": {"mq": "(max-width:767px)", "height": 120,
                "opts": {"id": 1044447, "template": "carousel", "trackingCode": "AF3230467", "subId": "jupjupalarm", "width": "100%", "height": "120", "tsource": ""}},
    "home_end_mo": {"mq": "(max-width:767px)", "height": 300,
                    "opts": {"id": 1044447, "template": "carousel", "trackingCode": "AF3230467", "subId": "jupjupalarm", "width": "100%", "height": "300", "tsource": ""}},
    # 공고 상세 모바일 (사용자 결정 2026-10-29: 시안 B 신청 자격 아래 띠 + 시안 C FAQ 뒤 큰 배너.
    # 2026-11-03 사용자 결정: 요약 카드 바로 아래(한마디 위)에 띠 배너 하나 더 — apt_top_mo. 애드센스는 그 위 3초 판단 카드 아래로 올림)
    # 2026-11-20 사용자 요청: 공고 상세 '일정·30초 체크' 메뉴 바로 위 띠 배너 (모바일)
    "apt_nav_mo": {"mq": "(max-width:1023px)", "height": 120,
                   "opts": {"id": 1044447, "template": "carousel", "trackingCode": "AF3230467", "subId": "jupjupalarm", "width": "100%", "height": "120", "tsource": ""}},
    "apt_mo": {"mq": "(max-width:1023px)", "height": 120,
               "opts": {"id": 1044447, "template": "carousel", "trackingCode": "AF3230467", "subId": "jupjupalarm", "width": "100%", "height": "120", "tsource": ""}},
    # /cp/ 쿠팡 배너 전용 페이지 (2026-11-09) — 1:1 큰 다이나믹 배너, 크기는 화면 폭에 맞춰 브라우저가 정함(data-sq)
    "cp_square": {"mq": "all", "height": 480, "square": 560, "opts": {"id": 1044288, "template": "carousel", "trackingCode": "AF3230467", "subId": "jupjupalarm", "width": "480", "height": "480", "tsource": ""}},
    "apt_end_mo": {"mq": "(max-width:1023px)", "height": 300,
                   "opts": {"id": 1044447, "template": "carousel", "trackingCode": "AF3230467", "subId": "jupjupalarm", "width": "100%", "height": "300", "tsource": ""}},
}
# 2026-11-22 사용자 결정: ① 쿠팡 배너 자리마다 subId를 따로(쿠팡 리포트에서 자리별 성과 구분, 영문·숫자만)
# ② 2026-12-24 사용자 결정 "아정당 배너를 모두 쿠팡배너로": 공고 상세 모바일 위쪽(apt_nav_mo)과 30초 체크 아래(apt_mo)도 쿠팡 띠. 요약 카드 아래 띠(apt_top_mo)는 바로 위 배너와 220px 거리라 뺌. 아정당 배너는 전부 없앰
# ③ 공고 중간(apt_mo)은 다이나믹 배너 대신 '입주 준비물' 상품 카드(macros.goods_card — subId jupjupHome, 투키즈노트 서버 /jj/goods.json)
# subId(쿠팡 채널 아이디) 규칙: 영문 대소문자·숫자만 8~20자, 쿠팡 파트너스에서 먼저 만든 채널만 (2026-11-22 사용자 확인)
CP_SUBID = {"pc": "jupjupPc", "home": "jupjupPc", "cp_square": "jupjupPc", "home_mo": "jjhomemo", "home_end_mo": "jjhomeend", "apt_end_mo": "jjaptend", "apt_mo": "jjaptend", "apt_nav_mo": "jjaptend"}
# 쿠팡 채널은 계정당 최대 10개라 쿠팡 파트너스에 이미 만든 것만 씀 (2026-11-22): PC·홈 PC·/cp/ = jupjupPc, 입주 준비물 카드 = jupjupHome(투키즈노트 서버 /jj/goods.json)
assert all(re.fullmatch(r"[A-Za-z0-9]{8,20}", v) for v in CP_SUBID.values())
for _k, _v in COUPANG.items():
    _v["opts"]["subId"] = CP_SUBID.get(_k, "jupjupalarm")
GOODS_API = "https://autodm.jupjupalarm.com/jj/goods.json"
# 2026-11-23 신문형 리디자인(칼럼·공고 상세) 본문 광고 자리 → 무엇을 채울지. 애드센스는 아직 광고가 안 나와서(사용자 2026-11-23) 쿠팡으로 채움 (2026-12-24부터 쿠팡만).
#   cp:<PC 자리>:<모바일 자리> = 쿠팡 다이나믹 배너(COUPANG 자리 이름, 비우면 그 폭엔 없음) · adsense = 애드센스 336×280 고정 (승인 뒤 바꿀 때 ADSENSE slots에 같은 이름으로 광고 단위 ID 추가)
NP_ADS = {"home_top": "cp:home:home_mo", "home_end": "cp::home_end_mo",
          "guide_mid": "cp:home:home_mo", "guide_mid2": "cp:home:home_mo", "guide_mid3": "cp:home:home_mo", "guide_end": "cp:home:home_end_mo",
          # 공고 상세: 모바일은 쿠팡 띠(apt_nav_mo·apt_mo)와 입주 준비물 카드, PC는 아래 쿠팡 가로 배너. apt_top(애드센스 자리)은 승인 뒤 "adsense"로
          "apt_check": "cp:home:", "apt_mid": "cp:home:", "apt_end": "cp:home:apt_end_mo"}
# 2026-12-11 사용자 요청(애드센스 '가치가 별로 없는 콘텐츠' 재심사 대응): 심사 기간에는 제휴 광고(쿠팡 배너·입주 준비물 카드)와
# 핫딜방 링크를 모든 페이지에서 끈다. 승인 뒤 False로 되돌리고 NP_ADS 자리 이름을 "adsense"로 바꾼다. /cp/(noindex 쿠팡 전용 페이지)는 그대로.
# 2026-12-24 사용자 결정: 심사를 아직 안 넣었으므로 쿠팡 배너를 다시 켬 (1월 SH 접수 시기). 애드센스를 신청하기 직전에 True로 바꾸고 다시 빌드할 것.
AFFILIATE_OFF = False
HOTDEAL_OFF = True   # 핫딜방 링크·하단 탭·말풍선 (2026-12-11에 끔 — 쿠팡만 켜기로 해서 따로 나눔, 2026-12-24)
# 애드센스 (승인 전이라 비어 있음 — client에 ca-pub-…, slots에 광고 단위 ID를 넣으면 그 자리에 나옴)
ADSENSE = {"client": "ca-pub-1196853150959268", "slots": {"apt_top": "5439503161", "guide_mid": "5439503161"}}  # 2026-11-03 사이트 연결 + 광고 단위 '사각형_반응형' (공고 3초 판단 카드 아래 — 11/3 한마디 아래에서 올림 · 가이드 본문 중간)
# 구글 애널리틱스 4 — 측정 ID(G-XXXXXXXXXX)를 넣으면 모든 페이지에 붙음 (사용자 요청 2026-10-29). 비우면 아무것도 안 붙음
GA = {"id": "G-6103BRQ0LP"}
COUPANG_NOTE = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
KST = dt.timezone(dt.timedelta(hours=9))
DOW = "월화수목금토일"

KINDS = {
    "mujeonwi": ("무순위·줍줍", "무순위(줍줍) 청약"),
    "private": ("민간분양", "민간분양 청약"),
    "public": ("공공분양", "공공분양 청약"),
    "newlywed": ("신혼희망타운", "신혼희망타운 청약"),
    "rental": ("공공임대", "공공임대·행복주택 모집"),
}
RENTAL_EXPLAIN = {
    "일반 매입임대": "LH가 도심의 기존 다가구·다세대 주택을 사들여 무주택 저소득 가구에 시중 시세보다 낮은 임대료로 빌려주는 공공임대예요. 단지 하나가 아니라 여러 동네의 집을 한 공고로 모집해요.",
    "청년 매입임대": "LH가 사들인 기존 주택을 무주택 청년에게 시중 시세보다 낮은 임대료로 빌려주는 공공임대예요. 여러 동네의 집을 한 공고로 모집해요.",
    "신혼·신생아 매입임대": "LH가 사들인 기존 주택을 신혼부부·신생아 가구에 시중 시세보다 낮은 임대료로 빌려주는 공공임대예요. 여러 동네의 집을 한 공고로 모집해요.",
    "다자녀 매입임대": "LH가 사들인 기존 주택을 다자녀 가구에 시중 시세보다 낮은 임대료로 빌려주는 공공임대예요.",
    "든든전세": "LH가 사들인 주택을 시세보다 낮은 전세로 빌려주는 매입임대예요. 월세 없이 보증금만 내요.",
}
# 2026-11-20 사용자 결정(애드센스 대비): 본문 섹션(자격·분양가·임대 조건·일정)을 다시 말하는 질문은 페이지에 싣지 않음.
# 본문에 없는 질문(실거주 의무·홍보관 위치 등)만 남고, 다 빠지면 '자주 묻는 질문' 섹션을 숨김. data/apt의 faq 원본은 그대로.
FAQ_DUP = re.compile(r"(자격은|분양가는|임대료는|보증금[^?]*월세는|보증금은|청약 일정은|일정은|언제[^?]*\?\s*$|집이 있어도|청약통장)")

COMP_FAQ = [   # 청약 경쟁률 허브 자주 묻는 질문 (2026-11-04) — 이 사이트 계산 방식과 일반 원칙만, 공고별 수치 없음
    ("평균 경쟁률과 최고 경쟁률은 어떻게 달라요?",
     "평균 경쟁률은 그 공고의 전체 접수 건수를 전체 공급 세대로 나눈 값이에요. 최고 경쟁률은 타입·순위별로 따로 낸 경쟁률 중 가장 높은 값이라, 인기 타입 하나에 몰리면 평균보다 훨씬 높게 나와요."),
    ("경쟁률이 1대 1보다 낮으면 무슨 뜻이에요?",
     "접수한 사람이 공급 세대보다 적은 '미달'이에요. 남은 세대는 나중에 무순위(줍줍)로 다시 나올 수 있어서, 미달 단지는 줍줍 공고를 같이 지켜보는 게 좋아요."),
    ("이 페이지의 경쟁률은 어디서 가져와요?",
     "한국부동산원 청약홈이 공개하는 공식 경쟁률을 공공데이터포털로 받아 그대로 옮겨요. 평균은 그 값으로 줍줍알람이 계산한 값이고, 공식 결과는 청약홈에서 다시 확인하세요."),
]

KIND_INTRO = {
    "mujeonwi": "1·2순위 청약이 끝난 뒤 남은 세대나 계약 취소분을 다시 뽑는 공고예요. 청약통장 없이 추첨으로 뽑고, 2025년 6월 10일부터는 무주택세대구성원만 신청할 수 있어요. 거주지역 요건과 재당첨 제한은 공고마다 달라요. 임의공급(사업주체가 조건을 따로 정하는 공급)도 여기에 함께 모았어요.",
    "private": "민간 건설사가 짓는 아파트의 일반 청약이에요. 청약통장이 필요하고, 지역·면적에 따라 가점제와 추첨제 비율이 달라요.",
    "public": "LH·SH·GH 같은 공공기관이 공급하는 분양 주택이에요. 무주택세대구성원이 청약통장으로 신청하고, 소득·자산 기준과 전매 제한·거주의무가 붙는 경우가 많아요. 토지임대부도 여기에 모았어요.",
    "newlywed": "신혼부부·예비신혼부부·한부모가족에게 공급하는 공공분양이에요. 소득·자산 기준이 있고, 신혼희망타운 전용 모기지와 연계되는 경우가 많아요.",
    "rental": "LH·SH·GH의 행복주택·국민임대·매입임대 같은 공공임대 모집 공고예요.",
}
STATUS = {  # 코드: (배지, 배지 class)
    "upcoming": ("접수 예정", "b-soon"),
    "open": ("접수 중", "b-open"),
    "waiting": ("발표 대기", "b-wait"),
    "announced": ("발표 완료", "b-done"),
    "pre": ("공고 전", "b-pre"),
    "released": ("공고 나옴", "b-soon"),
}

# ───────────────────────── 표기 도우미 (디자인 방향 문서 '표기 규칙') ─────────────────────────
TODAY = None  # main()에서 정함


def d(iso):
    """'2026-11-02' → '11.2(월)' (올해), '2027.2.16(화)' (다른 해)."""
    if not iso:
        return ""
    x = dt.date.fromisoformat(iso[:10])
    s = f"{x.month}.{x.day}({DOW[x.weekday()]})"
    return s if x.year == TODAY.year else f"{x.year}.{s}"


def drange(a, b):
    if not b or a == b:
        return d(a)
    return f"{d(a)} ~ {d(b)}"


def month(s):
    """'2029년 10월' / '2029-10' → '2029.10'"""
    m = re.search(r"(\d{4})\D+(\d{1,2})", s or "")
    return f"{m.group(1)}.{int(m.group(2))}" if m else (s or "")


def make_nearby(n):
    """site/data/nearby/<key>.json(국토부 실거래, tools/nearby.py) → 공고 페이지 '주변 단지 실거래 비교' 칸.
    2026-11-13 사용자 결정: 애드센스 '가치가 별로 없는 콘텐츠' — 공고 옮겨 적기가 아닌 우리 분석을 앞세움.
    문장은 숫자로만 만든다(모델 없음). 추정 표기를 붙이고 차익을 보장하지 않는다."""
    f = DATA / "nearby" / f"{n['key']}.json"
    if not f.exists():
        # 실거래 파일은 '청약조사' 줄의 수집 key(lh…)로 저장되는데, 페이지는 청약홈 번호일 수 있다 → 같은 줄(단지명)로 찾기 (2026-11-13)
        r = sheet_match(n)
        title = (r or {}).get("title", "").strip()
        f = next((g for g in sorted((DATA / "nearby").glob("*.json"))
                  if title and json.loads(g.read_text(encoding="utf-8")).get("name", "").strip() == title), None)
        if not f:   # 그래도 없으면 블록 번호가 같고 지역 낱말(2글자+)이 겹치는 파일 (예: '시흥 거모 아테라 A-6블록')
            words = lambda t: set(re.findall(r"[가-힣]{2,}", t)) - {"공공분양", "본청약", "신혼희망타운", "블록", "공공분양주택"}
            mb, mw = _sheet_blocks(n["title"]), words(n["title"])
            for g in sorted((DATA / "nearby").glob("*.json")):
                nm = json.loads(g.read_text(encoding="utf-8")).get("name", "")
                if mb and _sheet_blocks(nm) == mb and len(mw & words(nm)) >= 2:
                    f = g
                    break
        if not f:
            return None
    d = json.loads(f.read_text(encoding="utf-8"))
    st_, ours, comps = d.get("stats") or {}, d.get("ours") or {}, d.get("comps") or []
    if d.get("kind") == "rent":
        comps = rentcmp.private(comps) or comps       # 휴먼시아 등 공공임대 단지는 주변 시세에서 뺌 (2026-12-24, 릴스와 같은 기준)
    if not comps or not st_.get("n"):
        return None
    if not ours.get("area"):   # 2026-11-16: 면적 모르고 모은 비교(평택송화 '전용 0㎡ 안팎')는 싣지 않음
        return None
    mon = d.get("months") or []
    span = f"{mon[0][:4]}.{mon[0][4:]}~{mon[-1][:4]}.{mon[-1][4:]}" if len(mon) > 1 else ""
    area = ours.get("area") or 0
    where = str(d.get("scope") or "")
    lead, rows = [], []
    ym = lambda x: f"{str(x)[2:4]}.{str(x)[5:7]}" if x else ""
    if d["kind"] == "rent":
        mm, dm = st_.get("monthly_med"), st_.get("deposit_med")
        lead.append(f"{where}에서 전용 {area:g}㎡ 안팎(±8㎡) 아파트 월세 거래 {st_['n']}건({span})을 모았어요. "
                    f"보증금 중앙값 {money(dm)} · 월세 중앙값 {money(mm)}이에요.")
        for c in comps[:6]:
            rows.append([c["name"] + (f" ({c['built']})" if c.get("built") else ""), f"{round(c['area'], 1):g}㎡" if c.get("area") else "",
                         f"{money(c.get('deposit'))} / 월 {money(c.get('monthly'))}", ym(c.get("date")), f"{c['n']}건"])
        head = ["단지 (준공)", "면적", "최근 보증금 / 월세", "거래", "6개월 거래"]
    else:
        ppa, top = st_.get("ppa_med"), st_.get("top") or {}
        lead.append(f"{where}에서 전용 {area:g}㎡ 안팎(±8㎡) 아파트 매매 {st_['n']}건({span})을 모았어요. "
                    f"㎡당 중앙값은 {won(ppa)}이에요 — {area:g}㎡로 치면 약 {won(int(round(ppa * area, -6)))}.")
        if ppa and ours.get("price") and area:
            mine = ours["price"] / area
            pct = round(mine * 100 / ppa)
            lead.append(f"이 공고 {area:g}㎡ 분양가 {won(ours['price'])}(공고 기준)은 ㎡당 {won(int(mine))}으로, 주변 거래 중앙값의 약 {pct}% 수준이에요(추정)."
                        + (" 주변보다 비싸게 나온 공고예요." if pct > 105 else ""))
        if top.get("price"):
            lead.append(f"같은 기간 가장 비싸게 거래된 곳은 {top['name']}" + (f"({top['built']}년 준공)" if top.get("built") else "")
                        + f" {round(top['area'], 1):g}㎡ {won(top['price'])}({ym(top.get('date'))})이에요.")
        if st_.get("built_med"):
            lead.append(f"비교 단지는 대부분 {st_['built_med']}년 전후에 지어졌어요. 새 아파트는 같은 동네 구축보다 비싸게 거래되는 경우가 많으니 연식 차이도 함께 보세요.")
        for c in comps[:6]:
            rows.append([c["name"] + (f" ({c['built']})" if c.get("built") else ""), f"{round(c['area'], 1):g}㎡" if c.get("area") else "",
                         won(c["price"]) if c.get("price") else "", won(c["ppa"]) if c.get("ppa") else "", ym(c.get("date")), f"{c['n']}건"])
        head = ["단지 (준공)", "면적", "최근 거래가", "㎡당 (중앙값)", "거래", "6개월 거래"]
    # 2026-11-13 사용자 "UI가 중요": 판정 한 줄 + 막대 비교 + 숫자 칸 3개, 표는 접어 둠
    bars, verdict, tone, facts, reading = [], "", "n", [], []
    cmp = None   # 2026-11-22 지역 청약 리포트용 — 이 공고가 비교 기준의 몇 % 수준인지
    if d["kind"] == "rent":
        # 보증금이 서로 달라 월세만 비교하면 틀린다 → 보증금을 연 4.5%로 월세에 더한 '환산 월세'로 비교 (2026-11-13, 추정·가정 표기)
        R = 0.045 / 12
        eq = lambda dep, mon: (mon or 0) + (dep or 0) * R
        mm = st_.get("monthly_med")
        ceq = [eq(c.get("deposit"), c.get("monthly")) for c in comps if c.get("monthly")]
        vals = [(c["name"], c.get("built"), c.get("monthly"), f"보증금 {money(c.get('deposit'))} · {ym(c.get('date'))}") for c in comps[:5] if c.get("monthly")]
        if ours.get("monthly"):
            vals.insert(0, ("이 공고", None, ours["monthly"], f"보증금 {money(ours['deposit'])}" if ours.get("deposit") else ""))
        if ours.get("monthly") and ours.get("deposit") is not None and ceq:
            med_eq = rentcmp.statistics.median(ceq)
            mine = eq(ours["deposit"], ours["monthly"])
            pct = round(mine * 100 / med_eq)
            verdict = f"보증금까지 합쳐 보면 주변의 약 {pct}%" + (f" · 매달 약 {money(round(med_eq - mine, -3))} 아끼는 셈" if med_eq - mine >= 10000 else "")
            tone = "g" if pct <= 60 else ("y" if pct <= 85 else "r")
            cmp = {"pct": pct, "kind": "rent"}
            lead.append(f"보증금이 단지마다 달라서, 보증금을 연 4.5%로 월세에 더해(보증금 1,000만원 = 월 3만7,500원) 비교했어요. "
                        f"이 공고는 환산 월 {money(round(mine, -3))}, 주변 비교 단지 중앙값은 환산 월 {money(round(med_eq, -3))}이에요(추정).")
        fmt, unit, med = (lambda v: money(v)), "월세", mm
        facts = [("월세 거래", f"{st_['n']}건"), ("주변 월세 중앙값", money(mm)), ("주변 보증금 중앙값", money(st_.get("deposit_med")))]
    else:
        ppa = st_.get("ppa_med")
        vals = [(c["name"], c.get("built"), c.get("ppa"), f"{round(c['area'], 1):g}㎡ {won(c['price'])} · {ym(c.get('date'))}" if c.get("price") else "") for c in comps[:5] if c.get("ppa")]
        if ours.get("price") and area:
            mine = int(ours["price"] / area)
            vals.insert(0, ("이 공고", None, mine, f"{area:g}㎡ 분양가 {won(ours['price'])}"))
            # 새 공고를 30년 된 구축과 같이 놓으면 '비싸다'만 남는다 → 10년 이내 지은 단지가 있으면 그 단지들과 비교 (2026-11-13)
            yr = dt.date.today().year
            newp = sorted(c["ppa"] for c in comps if c.get("ppa") and str(c.get("built") or "").isdigit() and int(c["built"]) >= yr - 10)
            base, label = (newp[len(newp) // 2], f"주변 10년 이내 단지({len(newp)}곳)") if newp else (ppa, "주변 시세")
            old_only = not newp and st_.get("built_med") and st_["built_med"] < yr - 15
            if base and not old_only:
                pct = round(mine * 100 / base)
                diff = int(round(base * area - ours["price"], -6))
                verdict = f"{label}의 {pct}%" + (f" · {area:g}㎡ 기준 약 {won(diff)} 싸게" if diff >= 10**7 else (f" · 약 {won(-diff)} 비싸게" if diff <= -10**7 else " · 주변과 비슷"))
                tone = "g" if pct <= 70 else ("y" if pct <= 90 else "r")
                cmp = {"pct": pct, "kind": "sale", "new": bool(newp)}
                if newp:
                    lead.append(f"비교가 공정하도록 10년 이내에 지은 주변 단지 {len(newp)}곳의 ㎡당 중앙값 {won(base)}과도 견줘 봤어요 — 이 공고는 그 {pct}% 수준이에요(추정).")
            elif old_only:
                verdict = f"주변은 {st_['built_med']}년 전후 구축 위주 — 새 아파트와 단순 비교는 어려워요"
            # 2026-11-23 신문형 리디자인: '신축과 비교'와 '전체 거래와 비교'를 섞지 않고 두 칸으로 나눠 보여 줌 (화면용, verdict·cmp는 그대로)
            reading = []
            if newp:
                b0 = newp[len(newp) // 2]
                p0, d0 = round(mine * 100 / b0), int(round(b0 * area - ours["price"], -6))
                reading.append({"h": f"10년 이내 지은 주변 단지 {len(newp)}곳과 비교", "b": f"㎡당 가격의 {p0}%",
                                "s": (f"{area:g}㎡ 기준 약 {won(d0)} 싸요." if d0 >= 10**7 else (f"{area:g}㎡ 기준 약 {won(-d0)} 비싸요." if d0 <= -10**7 else "비슷한 수준이에요.")) + " 비교 단지와 생활권·입지가 다를 수 있어요."})
            if ppa:
                p1 = round(mine * 100 / ppa)
                reading.append({"h": f"{where} {area:g}㎡ 안팎 거래 {st_['n']}건과 비교", "b": f"㎡당 중앙값의 {p1}%",
                                "s": (f"구축까지 모두 합친 값이에요" + (f"(비교 단지 {st_['built_med']}년 전후)" if st_.get("built_med") else "") + ". ")
                                     + ("이 기준으로는 조금 비싼 편이에요." if p1 > 100 else "이 기준으로도 싼 편이에요.")})
            if len(reading) < 2:
                reading = []
        fmt, unit, med = (lambda v: won(v)), "㎡당", ppa
        top = st_.get("top") or {}
        facts = [("매매 거래", f"{st_['n']}건"), ("㎡당 중앙값", won(ppa) if ppa else "-"),
                 ("가장 비싼 거래", f"{won(top['price'])}" if top.get("price") else "-")]
        if st_.get("built_med"):
            facts.append(("비교 단지 연식", f"{st_['built_med']}년 전후"))
    mx = max([v for _, _, v, _ in vals] + [med or 0]) or 1
    for name_, yr, v, sub in vals:
        bars.append({"name": name_, "yr": f"'{str(yr)[2:]}" if yr else "", "w": round(v * 100 / mx, 1), "val": fmt(v), "sub": sub, "ours": name_ == "이 공고"})
    return {"lead": lead, "head": head, "rows": rows, "where": where, "made": str(d.get("made", ""))[:10],
            "bars": bars, "med_pos": round(med * 100 / mx, 1) if med else None, "med_txt": fmt(med) if med else "",
            "unit": unit, "verdict": verdict, "tone": tone, "facts": facts, "span": span, "area": area,
            "cmp": cmp, "built_med": st_.get("built_med"), "reading": reading}


def won(n):
    """원 단위 정수 → '8억9,800만원' (만원 아래는 버림 — 금액 표기는 이 함수 하나로)."""
    man = n // 10000
    eok, rest = divmod(man, 10000)
    if eok and rest:
        return f"{eok}억{rest:,}만원"
    if eok:
        return f"{eok}억원"
    return f"{rest:,}만원"


def money(n):
    """원 단위 정수 → '5,763만6,000원' (임대 보증금·월세처럼 원 단위까지 정확히)."""
    if n is None:
        return ""
    eok, rest = divmod(int(n), 10**8)
    man, w = divmod(rest, 10**4)
    out = ""
    if eok:
        out += f"{eok}억"
    if man:
        out += f"{man:,}만"
    if w:
        out += f"{w:,}"
    return (out or "0") + "원"


def parse_won(s):
    m = re.search(r"(?:(\d+)억)?\s*(?:([\d,]+)만)?\s*원", s)
    if not m or not (m.group(1) or m.group(2)):
        return None
    return int(m.group(1) or 0) * 10**8 + int((m.group(2) or "0").replace(",", "")) * 10**4


def phone(s):
    s = re.sub(r"\D", "", s or "")
    if not s:
        return ""
    if s.startswith("02"):
        return f"02-{s[2:-4]}-{s[-4:]}"
    if len(s) == 8:
        return f"{s[:4]}-{s[4:]}"
    return f"{s[:3]}-{s[3:-4]}-{s[-4:]}"


def py(m2):
    return f"{m2 / 3.3058:.1f}"


def m2(v):
    return f"{v:g}㎡" if float(v).is_integer() else f"{v:.2f}㎡"


def fill(text):
    """편집 문장 안의 {d:2026-11-02}, {r:2026-11-02:2026-11-03} 을 날짜 표기로 바꿈."""
    text = re.sub(r"\{d:(\d{4}-\d\d-\d\d)\}", lambda m: d(m.group(1)), text or "")
    return re.sub(r"\{r:(\d{4}-\d\d-\d\d):(\d{4}-\d\d-\d\d)\}", lambda m: drange(m.group(1), m.group(2)), text)


def tdate(iso):
    """<time> 태그."""
    return Markup(f'<time datetime="{iso[:10]}">{html.escape(d(iso))}</time>')


def tlwhen(a, b=None):
    """일정 왼쪽 날짜칸: 다른 해면 연도를 작은 줄로 따로 (2027.3.22(월)이 칸에서 꺾이지 않게)."""
    def one(iso, show_year):
        x = dt.date.fromisoformat(iso[:10])
        y = f'<span class="y">{x.year}</span>' if show_year else ""
        return f'{y}<time datetime="{iso[:10]}">{x.month}.{x.day}({DOW[x.weekday()]})</time>'
    xa = dt.date.fromisoformat(a[:10])
    out = one(a, xa.year != TODAY.year)
    if b and b != a:
        xb = dt.date.fromisoformat(b[:10])
        out += ('<br><span class="y">' + str(xb.year) + "</span>~ " if xb.year != xa.year else "<br>~ ") + one(b, False)
    return Markup(out)


def sd(iso):
    """'2026-11-02' → '11.2' (올해), '2027.2.16' (다른 해) — 날짜 카드용 짧은 표기."""
    if not iso:
        return ""
    x = dt.date.fromisoformat(iso[:10])
    return f"{x.month}.{x.day}" if x.year == TODAY.year else f"{x.year}.{x.month}.{x.day}"


# 공고 상세 바로가기 칩 (2026-11-03 사용자 결정 — 페이지에 실제로 있는 칸만, 나오는 순서대로)
# 2026-11-04 사용자 결정 "사람들이 흔히 쓰는 단어와 언어로": 나도 될까→30초 체크, 돈 계산→필요한 돈, FAQ→자주 묻는 질문 등
CHIPS = {"h-sch": "일정", "h-chk": "30초 체크", "h-gap": "시세 비교", "h-fund": "필요한 돈", "h-rent": "보증금·월세", "h-odds": "경쟁률 예상",
         "h-trap": "주의점", "h-comp": "경쟁률", "h-price": "분양가 표", "h-houses": "주택 목록", "h-plan": "평면도", "h-layout": "배치도",
         "h-tour": "단지 사진", "h-loc": "위치", "h-elig": "신청 자격", "h-faq": "자주 묻는 질문"}


# 2026-12-25 사용자 승인: 공고 상세 순서 — 한마디 → 신청 자격 → 가격·필요한 돈 → 일정 → 분석·시세 → 나머지
# 2026-12-25 사용자 지적 "왤케 콘텐츠가 없음": 분석 글이 8화면 아래에 있어 비어 보였다 → 한마디 바로 뒤로
SEC_ORDER = ["h-an", "h-elig", "h-chk", "h-fit", "h-price", "h-fund", "h-rent", "h-calc", "h-sch", "h-gap", "h-near", "h-odds", "h-trap", "h-hist"]


def reorder(h):
    secs = {}
    for m in re.finditer(r'<section class="[^"]*"[^>]*aria-labelledby="([\w-]+)"[^>]*>.*?</section>', h, re.S):
        if m.group(0).count("<section") == 1:
            secs[m.group(1)] = m.group(0)
    if "take-h" not in secs or "h-elig" not in secs:
        return h
    mv = [secs[k] for k in SEC_ORDER if k in secs]
    for s in mv:
        h = h.replace(s, "", 1)
    return h.replace(secs["take-h"], secs["take-h"] + "\n  " + "\n  ".join(mv), 1)


def chipnav(h, n):
    ids = [i for i in re.findall(r'<h2 id="([\w-]+)"', h) if i in CHIPS]
    if len(ids) < 3:
        return h.replace("<!--CHIPNAV-->", "")
    lab = dict(CHIPS)
    if n.get("is_rental"):
        lab["h-price"] = "임대 조건"
    if 'class="wrap page v4"' in h:
        # 2026-11-22 리디자인 v4: 바로가기는 4칸 고정 (판단 · 돈·일정 · 단지 · 자격·질문) — 칸마다 먼저 있는 h2로
        allids = set(re.findall(r'<h2 id="([\w-]+)"', h))
        tabs = [("판단", ["h-dz"]), ("돈·일정", ["h-sch", "h-fund", "h-rent", "h-price"]),
                ("단지", ["h-plan", "h-tour", "h-layout", "h-loc", "h-price"]), ("자격·질문", ["h-elig", "h-faq"])]
        got = [(t, next((i for i in c if i in allids), None)) for t, c in tabs]
        got = [(t, i) for t, i in got if i]
        if len(got) >= 3:
            nav = '<nav class="chipnav cn4" aria-label="이 페이지 바로가기">' + "".join(f'<a href="#{i}">{t}</a>' for t, i in got) + "</nav>"
            return h.replace("<!--CHIPNAV-->", nav)
    nav = '<nav class="chipnav" aria-label="이 페이지 바로가기">' + "".join(f'<a href="#{i}">{lab[i]}</a>' for i in ids) + "</nav>"
    return h.replace("<!--CHIPNAV-->", nav)


def h2s(text, n):
    """'계양신도시 카이브 유보라 AC3블록 청약 일정' → <span class="k">단지명</span> <span class="t">청약 일정</span> (검색어 그대로, 보기만 2단)."""
    t = str(text or "")
    for nm in sorted({x for x in (n.get("complex"), n.get("title"), n.get("h1_base")) if x}, key=len, reverse=True):
        if t.startswith(nm + " ") and len(t) > len(nm) + 1:
            return Markup(f'<span class="k">{html.escape(nm)}</span> <span class="t">{html.escape(t[len(nm) + 1:])}</span>')
    return t


def trange(a, b=None):
    if not b or a == b:
        return tdate(a)
    return Markup(f"{tdate(a)} ~ {tdate(b)}")


def tmonth(s):
    m = re.search(r"(\d{4})\D+(\d{1,2})", s or "")
    if not m:
        return s
    return Markup(f'<time datetime="{m.group(1)}-{int(m.group(2)):02d}">{m.group(1)}.{int(m.group(2))}</time>')


# ───────────────────────── 데이터 읽기 ─────────────────────────
def split_range(s):
    p = [x.strip() for x in (s or "").split("~")]
    return (p[0], p[1] if len(p) > 1 else p[0]) if p[0] else (None, None)


def parse_models(text):
    out = []
    for line in (text or "").splitlines():
        m = re.match(r"\s*([^:]+):\s*(.*)", line)
        if not m:
            continue
        name, rest = m.group(1).strip(), m.group(2)
        gen = re.search(r"일반\s*([\d,]+)", rest)
        spe = re.search(r"특공\s*([\d,]+)", rest)
        price = re.search(r"(?:최고|공급금액)\s*([\d억,만\s]+원)", rest)
        out.append({
            "type": name,
            "general": int(gen.group(1).replace(",", "")) if gen else 0,
            "special": int(spe.group(1).replace(",", "")) if spe else 0,
            "max": parse_won(price.group(1)) if price else None,
        })
    return out


def parse_comp(text):
    if not text:
        return None
    lines = text.splitlines()
    summary, rows = "", []
    for ln in lines:
        if ln.startswith("합계") or ln.startswith("1순위 합계"):
            summary = ln.split(":", 1)[1].strip()
            continue
        m = re.match(r"\s*(.+?):\s*공급\s*(\d+)\s*/\s*접수\s*(\d+)\s*/\s*경쟁률\s*(.+)", ln)
        if m:
            rows.append({"name": m.group(1), "supply": int(m.group(2)), "apply": int(m.group(3)), "rate": m.group(4).strip().replace(",", "")})
    short = ""
    m = re.search(r"([\d,]+)세대에\s*([\d,]+)\S*\s*접수.*?평균 약\s*([\d.]+)대 1", summary)
    if len(rows) == 1 and rows[0]["rate"][0].isdigit():
        r = rows[0]
        short = f"{r['supply']}세대에 {r['apply']:,}명 · {float(r['rate']):g}대 1"
    elif m:
        short = f"{m.group(1)}세대에 {m.group(2)}건 · 평균 {float(m.group(3)):g}대 1"
    return {"summary": summary, "rows": rows, "short": short}


def load():
    rows = {r["주택관리번호"]: r for r in json.loads((DATA / "applyhome.json").read_text())["rows"]}
    regions = json.loads((DATA / "regions.json").read_text())
    state_p = DATA / "state.json"
    state = json.loads(state_p.read_text()) if state_p.exists() else {}
    items = []
    for p in sorted((DATA / "apt").glob("*.json")):
        e = json.loads(p.read_text())
        items.append((e, rows.get(e["key"])))
    return items, regions, state


REQUIRED = ["title", "kind", "region", "take", "faq", "eligibility"]


def first_row(r):
    """무순위·임의공급 행 → 같은 단지 첫 분양 행 (이름에서 차수·괄호를 뺀 값이 같고 규제 정보가 있는 것)."""
    if r and "불법행위 재공급" in (r.get("원본(JSON)") or ""):   # 계약취소 재공급은 제한을 세는 방법이 공고마다 달라 계산하지 않는다
        return None
    nz = lambda s: re.sub(r"\(.*?\)|\s|무순위|임의공급|잔여세대|\d+차", "", s or "")
    c = [x for x in json.loads((DATA / "applyhome.json").read_text())["rows"]
         if x["주택관리번호"] != r["주택관리번호"] and nz(x["주택명"]) == nz(r["주택명"]) and ELIG.flags(x)] if r else []
    return min(c, key=lambda x: x["모집공고일"]) if c else None


def build_notice(e, row, regions, problems):
    key = e["key"]
    miss = [f for f in REQUIRED if not e.get(f)]
    if e.get("source") == "applyhome" and not row:
        miss.append("청약홈API 행")
    if len(e.get("faq", [])) < 3:
        miss.append("FAQ 3개 이상")
    if miss:
        problems.append((key, "보류 — 빈 값: " + ", ".join(miss)))
        return None
    r = row or {}
    n = dict(e)
    n["url"] = f"/apt/{key}/"
    n["address"] = e.get("address") or r.get("공급위치", "")
    n["units"] = int(e.get("units") or r.get("공급규모(세대)") or 0)
    n["notice_date"] = e.get("notice_date") or r.get("모집공고일")
    n["rcpt"] = (e.get("receipt_override") or e.get("rcpt") or [r.get("접수 시작"), r.get("접수 종료")])
    n["announce"] = e.get("announce") or r.get("당첨자 발표")
    n["contract"] = split_range(e.get("contract") or r.get("계약"))
    n["move_in"] = month(e.get("move_in") or r.get("입주 예정"))
    n["models"] = e.get("models") or parse_models(r.get("주택형별 공급·최고 분양가"))
    n["is_pre"] = bool(e.get("pre"))
    n["is_rental"] = e["kind"] == "rental"
    n["source_name"] = e.get("source_name") or ("청약홈" if e.get("source") == "applyhome" else "")
    # 임대: 주택형별 조건 → 면적표도 여기서 만든다
    if n["is_rental"]:
        rms = e.get("rent_models") or []
        n["rent_models"] = rms
        if any((m.get("monthly") or 0) > 10_000_000 for m in rms):     # 천원·원 단위를 헷갈린 표 (2026-12-24 SH 행복주택 월세 1,000배)
            problems.append((key, "보류 — 월세가 1,000만원을 넘는 줄이 있음 (천원·원 단위 확인)"))
            return None
        if rms and not e.get("areas"):
            areas = {}
            for m in rms:
                if m.get("excl"):
                    areas.setdefault(m["type"], {"excl": m["excl"], "supply": m.get("supply_area")})
            n["areas"] = areas or None
        rs = e.get("rent_summary") or {}
        if not rs and rms:
            deps = [m for m in rms if m.get("deposit")]
            if deps:
                lo = min(deps, key=lambda m: m["deposit"])
                rs = {"deposit": lo["deposit"], "monthly": lo.get("monthly"), "basis": f"{lo['type']} 기준 (가장 낮은 보증금)"}
        n["rent_summary"] = rs
        if not n["units"]:
            n["units"] = sum(m.get("units") or 0 for m in rms)
    # 매입임대(여러 동네 다가구): 주택 목록 → 지역·면적 묶음
    hs = e.get("houses") or []
    n["houses"] = hs
    n["unit_word"] = e.get("unit_word") or ("호" if hs else "세대")
    if hs:
        if not n["units"]:
            n["units"] = len(hs)
        grp = {}
        for h in hs:
            grp.setdefault(f"{h['sido']} {h['sigungu']}".strip(), []).append(h)
        n["house_groups"] = sorted(grp.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        bk = [("20㎡ 미만", 0, 20), ("20~40㎡", 20, 40), ("40~60㎡", 40, 60), ("60㎡ 이상", 60, 999)]
        n["area_buckets"] = [(lab, len([h for h in hs if h.get("excl") and lo <= h["excl"] < hi])) for lab, lo, hi in bk]
        ex = [h["excl"] for h in hs if h.get("excl")]
        n["excl_range"] = (min(ex), max(ex)) if ex else None
        n["house_sidos"] = sorted({h["sido"] for h in hs})
        for h in hs:
            h["road_short"] = " ".join(h.get("road", "").split()[1:])
        n["house_max"] = max(len(v) for _, v in n["house_groups"])
        n["bucket_max"] = max([c for _, c in n["area_buckets"]] + [1])
        rr = e.get("rent_range") or {}
        if rr and not n.get("rent_summary"):
            n["rent_summary"] = {"deposit": rr.get("deposit", [None])[0], "monthly": (rr.get("monthly") or [None])[0],
                                 "basis": "가장 낮은 금액 · 집마다 달라요", "range": True}
    n["steps"] = [[fill(a), fill(b)] for a, b in (e.get("steps") or [])]
    if n.get("lease"):
        n["lease"] = fill(n["lease"])
    n["comp"] = parse_comp(r.get("경쟁률(청약홈 공식)"))
    # 2026-12-25: 자격 빈칸('공고문 기준 적용')을 청약홈 규제 정보 + 법령으로 계산해 채움 (공고문 값이 있으면 그 값 우선)
    if r and not n.get("is_pre"):
        n["eligibility"] = ELIG.fill(e["eligibility"], r, e["region"].get("sigungu"), first_row(r) if e["kind"] == "mujeonwi" else None,
                                       (DATA / "notice_text" / f"{key}.txt").read_text() if (DATA / "notice_text" / f"{key}.txt").exists() else "")
        n["elig_calc"] = any(len(q) > 2 and q[2] in (ELIG.TAG, "첫 분양 기준") for q in n["eligibility"])
        if "확인" in str((e.get("account") or [""])[0]):
            fl = ELIG.flags(r)
            if fl and fl["metro"]:
                n["account"] = ["필요", "1순위 가입 " + ("2년" if fl["hot"] or fl["adj"] else "1년") + (" · 납입 횟수" if fl["kook"] else " · 예치금")]
    n["source_url"] = e.get("source_url") or r.get("청약홈 상세(공식 공고)")
    n["homepage"] = e.get("homepage") or r.get("홈페이지") or ""
    bs = (r.get("시행·시공") or "").split(" / ")
    n["developer"] = e.get("developer") or bs[0]
    n["builder"] = e.get("builder") or (bs[1] if len(bs) > 1 and bs[1] != bs[0] else "")
    n["phone"] = phone(e.get("phone") or r.get("문의"))
    n["fetched_at"] = r.get("받은 시각") or DATA_FETCHED or ""   # 2026-12-25 공고마다 자료를 받은 시각 (예전엔 첫 행 값이 모든 공고에 나왔음)
    n["has_notice_text"] = (DATA / "notice_text" / f"{n['key']}.txt").exists()   # 신뢰 문구 "공고문 대조"는 공고문 글자가 있을 때만
    # 지역 슬러그
    sido, sgg = e["region"]["sido"], e["region"].get("sigungu")
    n["sido"], n["sigungu"] = sido, sgg
    n["sido_slug"] = regions["sido"][sido]
    n["sgg_slug"] = regions["sigungu"].get(sido, {}).get(sgg) if sgg else None
    if sgg and not n["sgg_slug"]:
        problems.append((key, f"경고 — regions.json에 '{sido} {sgg}' 슬러그 없음"))
    # 가격
    prices = [m["max"] for m in n["models"] if m.get("max")]
    n["max_price"] = max(prices) if prices else None
    top = max((m for m in n["models"] if m.get("max")), key=lambda m: m["max"], default=None)
    n["max_type"] = top["type"] if top else ""
    n["has_special"] = any(m["special"] for m in n["models"])
    n["has_general"] = any(m["general"] for m in n["models"])
    n["sum_general"] = sum(m["general"] for m in n["models"])
    n["sum_special"] = sum(m["special"] for m in n["models"])
    if n["is_pre"]:
        ok = n["rcpt"][0] and e.get("price_text") and e.get("sources_extra")
    elif n["is_rental"]:
        ok = n["rcpt"][0] and n["source_url"] and (n["rent_models"] or n["rent_summary"] or (n["houses"] and e.get("rent_level")))
    else:
        ok = n["rcpt"][0] and n["max_price"] and n["source_url"]
    if not ok:
        problems.append((key, "보류 — 접수일·가격(임대조건)·공식 출처 중 빈 값"))
        return None
    # 일정
    if e.get("schedule"):
        sch = []
        for s in e["schedule"]:
            x = dict(s)
            if isinstance(x.get("date"), list):
                x["start"], x["end"] = x["date"]
            elif x.get("date"):
                x["start"] = x["end"] = x["date"]
            if x.get("note"):
                x["note"] = fill(x["note"])
            sch.append(x)
    else:
        sch = [{"label": "모집공고", "start": n["notice_date"], "end": n["notice_date"]}]
        if e["kind"] == "mujeonwi":
            sch.append({"label": "무순위 접수", "start": n["rcpt"][0], "end": n["rcpt"][1],
                        "note": "청약홈 인터넷 접수" + (", 하루" if n["rcpt"][0] == n["rcpt"][1] else "")})
        else:
            sp = r.get("특별공급 접수")
            if sp:
                a, b = split_range(sp)
                sch.append({"label": "특별공급 접수", "start": a, "end": b})
            f1a, f1b = split_range(r.get("1순위 접수"))
            if f1a:
                sch.append({"label": "1순위 접수", "start": f1a, "end": f1b})
            if n["rcpt"][1] and n["rcpt"][1] > (f1b or ""):
                raw_ = json.loads(r.get("원본(JSON)") or "{}")   # 2순위를 이틀 받는 공공분양은 첫날이 빠졌었다
                s2 = [v for k_, v in raw_.items() if v and re.fullmatch(r"GNRL_RNK2_\w+_RCPTDE", k_)]
                sch.append({"label": "2순위 접수", "start": min(s2) if s2 and min(s2) > (f1b or "") else n["rcpt"][1], "end": n["rcpt"][1]})
        where = e.get("announce_where") or "청약홈"
        sch.append({"label": "당첨자 발표", "start": n["announce"], "end": n["announce"], "note": f"{where}에서 확인"})
        if n["contract"][0]:
            sch.append({"label": "계약", "start": n["contract"][0], "end": n["contract"][1],
                        "note": "하루" if n["contract"][0] == n["contract"][1] else ""})
        sch.append({"label": "입주 예정", "month": n["move_in"]})
    for x in sch:
        if x.get("month") and "-" in x["month"]:
            x["month"] = month(x["month"])
    n["schedule"] = sch
    # 텍스트 채우기
    for f in ("take", "who", "receipt_note", "plan_note", "rent_note", "pre_note"):
        if n.get(f):
            n[f] = fill(n[f])
    n["faq"] = [[q, fill(a)] for q, a in e["faq"] if not FAQ_DUP.search(q)]
    # 본문 '자주 묻는 질문'과 같은 내용을 FAQPage 구조화 데이터로 (2026-11-02 SEO 기획안)
    n["faq_ld"] = None if not n["faq"] else {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {
        "@type": "Answer", "text": re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", str(a))).strip()}} for q, a in n["faq"]]}
    if n.get("gap"):
        n["gap"] = dict(n["gap"], text=fill(n["gap"]["text"]))
    n["price_label"] = e.get("price_label", "최고 분양가")
    n["nearby"] = make_nearby(n)
    n["np_tl"] = np_timeline(n)
    return n


def np_timeline(n):
    """2026-11-23 신문형 리디자인: 공고 상세 머리의 5단계 타임라인 (모집공고 → 접수 → 발표 → 계약 → 입주).
    일정(schedule)에서 단계마다 첫 항목을 고르고, 접수는 첫 접수 시작~마지막 접수 끝으로 묶음. 3단계 미만이면 빈 목록."""
    sch = [x for x in (n.get("schedule") or []) if x.get("start") or x.get("month")]
    pats = [("모집공고", r"공고"), ("접수", r"접수"), ("당첨자 발표", r"발표"), ("계약", r"계약"), ("입주", r"입주")]
    out = []
    for label, pat in pats:
        hit = [x for x in sch if re.search(pat, x.get("label", "")) and not (label != "입주" and x.get("month"))]
        if label == "모집공고":
            hit = [x for x in hit if not re.search(r"발표|접수|계약", x["label"])]
        if label == "입주":   # '예비입주자 접수·서류'는 입주가 아님
            hit = [x for x in hit if not re.search(r"예비|접수|서류|발표|계약|공고", x["label"])]
        if not hit:
            continue
        if label == "접수":
            hit = [x for x in hit if not re.search(r"서류|발표", x["label"])] or hit
            a, b = hit[0], hit[-1]
            out.append({"label": label, "start": a["start"], "end": b.get("end") or b["start"], "month": None})
        else:
            x = hit[0]
            if label == "당첨자 발표":   # 2026-12-25: '서류심사 대상자 발표'(1.26)가 당첨자 발표(5.28) 자리에 나오던 것 — 서류 발표는 건너뜀
                x = next((y for y in hit if "서류" not in y["label"]), None)
                if not x:
                    continue
            out.append({"label": label, "start": x.get("start"), "end": x.get("end") or x.get("start"), "month": x.get("month")})
    if len(out) < 3:
        return []
    t = TODAY.isoformat()
    seen_next = False
    for x in out:
        if x["month"]:
            done = x["month"] < t[:7]
            now = x["month"] == t[:7]
        else:
            done, now = x["end"] < t, x["start"] <= t <= x["end"]
        x["state"] = "done" if done else ("now" if now else "next")
    if not any(x["state"] == "now" for x in out):
        for x in out:
            if x["state"] == "next":
                x["state"] = "soon"
                break
    return out


DATA_FETCHED = ""


KWDIR = DATA / "keywords"
SEO_GAPS = {}


def _ns(x):
    return re.sub(r"\s+", "", x).upper()


def seo_of(n):
    """site/data/keywords/{key}.json(네이버 검색량)으로 제목 단어·설명 끝·소제목을 고른다.
    페이지에 실제로 있는 내용의 단어만 쓰고, 검색은 많은데 페이지에 없는 주제는 SEO_GAPS에 남긴다."""
    f = KWDIR / f"{n['key']}.json"
    if not f.exists():
        return None
    k = json.loads(f.read_text())
    vol = {}
    for r in k.get("rows", []):
        vol[_ns(r["kw"])] = max(vol.get(_ns(r["kw"]), 0), r["total"])
    names = k.get("names") or [n.get("complex") or n["title"]]

    def v(word):
        return max([vol.get(_ns(f"{nm} {word}"), 0) for nm in names] or [0])

    has = {
        "분양가": not n["is_rental"] and bool(n.get("max_price") or n.get("price_text")),
        "청약 일정": True, "분양 일정": n["is_pre"],
        "경쟁률": bool(n.get("comp")), "당첨자 발표": not n["is_pre"] and bool(n.get("announce")),
        "평면도": bool(n["imgs"].get("plans")), "배치도": bool(n["imgs"].get("layouts")),
        "줍줍": n["kind"] == "mujeonwi", "무순위": n["kind"] == "mujeonwi",
        "보증금": n["is_rental"] and bool((n.get("rent_summary") or {}).get("deposit")),
        "월세": n["is_rental"] and bool((n.get("rent_summary") or {}).get("monthly")),
        "자격": True, "입주자격": n["is_rental"], "시세": bool(n.get("gap")),
        "모델하우스": bool(n.get("model_house")), "입주": True,
    }
    words = [w for w in has if has[w] and w not in ("자격", "입주") and v(w) >= 20]
    words.sort(key=lambda w: -v(w))
    if "줍줍" in words and "무순위" in words:
        words.remove("무순위" if v("줍줍") >= v("무순위") else "줍줍")
    gaps = [(f"{names[0]} {w}", v(w)) for w in has if not has[w] and v(w) >= 100]
    gaps += [(r["kw"], r["total"]) for r in k.get("related", [])[:5] if r["total"] >= 300 and _ns(names[0]) in _ns(r["kw"])]
    if gaps:
        SEO_GAPS[n["key"]] = gaps
    return {"vol": v, "words": words, "names": names, "has": has}


def rcpt_short(n):
    """제목용 접수일 '12.14' · '12.14~17' · '12.30~1.2' — 2주 넘게 받는 공고(상시 임대 등)는 빈 값."""
    a, b = (n.get("rcpt") or [None, None])[:2]
    if not a:
        return ""
    da, db = dt.date.fromisoformat(a[:10]), dt.date.fromisoformat((b or a)[:10])
    if (db - da).days > 14:
        return ""
    if da == db:
        return f"{da.month}.{da.day}"
    return f"{da.month}.{da.day}~{db.day}" if da.month == db.month else f"{da.month}.{da.day}~{db.month}.{db.day}"


def kw_title(n, seo, required=None, default=()):
    base = n["title"]
    words = list(seo["words"]) if seo else []
    # 2026-12-11 사용자 결정: 무순위 제목엔 늘 '줍줍', 접수 중·예정 공고 제목엔 접수일 (홈두부식 검색 제목)
    if n.get("kind") == "mujeonwi" and "줍줍" not in base:
        base = base.replace("무순위", "무순위(줍줍)", 1) if "무순위" in base else base + " (줍줍)"
    if "줍줍" in words:
        words.remove("줍줍")
    rc_ = rcpt_short(n) if n.get("status") in ("open", "upcoming") and not n.get("is_pre") else ""
    words = [w for w in words if w not in base]
    if n["is_pre"]:
        words = ["예상 분양가" if w == "분양가" else w for w in words]
    pick = [required] if required else []
    for w in words + list(default):
        if len(pick) >= 2:
            break
        if w not in pick and w not in base and not (w == "청약 일정" and "분양 일정" in pick):
            pick.append(w)
    # H1도 같은 검색 문장으로 (2026-11-02 SEO 전략 v2 — 단지명 + 작은 글씨 검색어)
    n["h1_base"], n["h1_kw"] = base, "·".join(pick)
    return f"{base}{f' {rc_} 접수' if rc_ else ''} {'·'.join(pick)} · 줍줍알람"


def brand_h2(n, h2):
    """우리만 있는 분석 칸의 소제목을 검색어가 들어간 이름으로 (2026-11-02 SEO 전략 v2).
    단지명은 '한눈에 보기'·'시세 비교'와 kw_h2가 고른 3개, 합쳐 5개까지만 (모든 소제목 반복은 스팸처럼 보임)."""
    nm = n.get("complex") or n["title"]
    h2.setdefault("dz", f"{nm} 한눈에 보기")
    h2.setdefault("take", "넣을 만할까? 줍줍알람 한마디")
    h2.setdefault("gap", f"{nm} {'임대료' if n['is_rental'] else '분양가'} vs 주변 시세")
    h2.setdefault("odds", "경쟁률 예상, 얼마나 몰릴까")
    h2.setdefault("trap", "청약 전 주의점")
    if n["kind"] == "mujeonwi":
        h2.setdefault("elig", "무순위(줍줍) 신청 자격")
    h2.setdefault("loc", "위치·교통")
    return h2


def kw_h2(n, seo):
    """검색량이 있는 주제의 소제목 앞에 단지명을 붙인다 (최대 3개)."""
    h2 = {}
    nm = n.get("complex") or n["title"]
    if not seo:  # 키워드 파일이 없으면 검색이 가장 많은 두 주제(분양가·청약 일정)에만
        if not n["is_rental"] and not n["is_pre"]:
            h2["price"] = nm
        h2["sch"] = f"{nm} 청약 일정"
        return h2
    cand = [("sch", "청약 일정", "청약 일정"), ("price", "분양가", None), ("plan", "평면도", "평면도·면적"),
            ("comp", "경쟁률", "청약 경쟁률"), ("elig", "자격", "신청 자격"), ("layout", "배치도", "단지 배치도")]
    cand = [c for c in cand if seo["has"].get(c[1]) and seo["vol"](c[1]) >= 50]
    cand.sort(key=lambda c: -seo["vol"](c[1]))
    for sec, _, label in cand[:3]:
        h2[sec] = f"{nm} {label}" if label else nm
    # 검색량이 작아도 제목·H1에 쓴 두 주제(분양가·청약 일정)는 단지명으로 (2026-11-02 SEO 전략 v2)
    if len(h2) < 2 and not n["is_rental"] and not n["is_pre"]:
        h2.setdefault("price", nm)
    if len(h2) < 2:
        h2.setdefault("sch", f"{nm} 청약 일정")
    return h2


def status_of(n):
    t = TODAY.isoformat()
    if n.get("status_override"):
        return n["status_override"]
    if n.get("moved"):
        return "released"
    if n.get("is_pre"):
        return "pre"
    a, b = n["rcpt"]
    if t < a:
        return "upcoming"
    if t <= b:
        return "open"
    if n["announce"] and t < n["announce"]:
        return "waiting"
    return "announced"


def dday(n):
    a = dt.date.fromisoformat(n["rcpt"][0])
    return (a - TODAY).days


# ───────────────────────── 이미지 ─────────────────────────
IMG_SRC = {}      # 나온 그림 → 만든 원본 (data/img_src.json) — 파일 이름이 순번(tour-1)이라 원본이 바뀌면 옛 그림이 남던 것 (2026-12-25, 51장)
IMG_NEW = {}


@functools.lru_cache(None)
def src_sig(src_rel):
    return f"{src_rel}|{hashlib.sha1((REPO / src_rel).read_bytes()).hexdigest()[:12]}"


def img_same(dst, sig):
    """dst가 바로 이 원본으로 만든 것이면 True. 이번 빌드 기록도 남긴다."""
    k = dst.relative_to(PUB).as_posix()
    if not IMG_SRC and (DATA / "img_src.json").exists():
        IMG_SRC.update(json.loads((DATA / "img_src.json").read_text()))
    IMG_NEW[k] = sig
    return dst.exists() and IMG_SRC.get(k) == sig


def img_out(src_rel, dst, width, quality=78, force=False):
    from PIL import Image
    src = REPO / src_rel
    if not src.exists():
        return None
    dst.parent.mkdir(parents=True, exist_ok=True)
    if img_same(dst, f"{src_sig(src_rel)}|{width}|{quality}") and not force:
        from PIL import Image as I
        with I.open(dst) as im:
            return im.size
    im = Image.open(src).convert("RGB")
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    im.save(dst, "WEBP", quality=quality, method=6)
    return im.size


def og_from(src_rel, dst, pos=None):
    """공유 썸네일(1200×630) = 페이지 실사(photo)를 페이지 표지와 같은 구도(photo.pos 'center 40%')로 자름."""
    from PIL import Image
    src = REPO / src_rel
    tag = dst.with_suffix(".pos")
    if img_same(dst, f"{src_sig(src_rel)}|{pos}"):
        return
    im = Image.open(src).convert("RGB")
    W, H = 1200, 630
    s = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    fy = 0.5
    m = re.search(r"(\d+(?:\.\d+)?)%\s*$", str(pos or ""))
    if m:
        fy = min(max(float(m.group(1)) / 100, 0), 1)
    x, y = (im.width - W) // 2, round((im.height - H) * fy)
    im.crop((x, y, x + W, y + H)).save(dst, "JPEG", quality=82, optimize=True, progressive=True)
    tag.write_text(str(pos))


def og_default(dst):
    if dst.exists():
        return
    from PIL import Image, ImageDraw, ImageFont
    W, H = 1200, 630
    im = Image.new("RGB", (W, H), "#0F1E3D")
    dr = ImageDraw.Draw(im)
    f1 = ImageFont.truetype(str(REPO / "fonts/Pretendard-Black.otf"), 150)
    f2 = ImageFont.truetype(str(REPO / "fonts/Pretendard-Bold.otf"), 44)
    dr.text((W // 2, 250), "줍줍알람", font=f1, fill="#FFFFFF", anchor="mm")
    dr.rounded_rectangle((W // 2 - 300, 370, W // 2 + 300, 450), radius=40, fill="#FF5233")
    dr.text((W // 2, 410), "청약 공고를 한눈에", font=f2, fill="#FFFFFF", anchor="mm")
    dr.text((W // 2, 540), "jupjupalarm.com", font=f2, fill="#AEB5C1", anchor="mm")
    im.save(dst, "JPEG", quality=85)


def won_band(v):
    """원 → 썸네일용 짧은 금액(내림 + '대'): 138,640 → '13만원대', 57,636,000 → '5천만원대', 143,600,000 → '1억4천만원대'."""
    v = int(v or 0)
    if v >= 100_000_000:
        e, c = divmod(v, 100_000_000)
        c //= 10_000_000
        exact = v % 10_000_000 == 0
        return f"{e}억{f'{c}천' if c else ''}만원{'' if exact else '대'}" if c else f"{e}억원{'' if v % 100_000_000 == 0 else '대'}"
    if v >= 10_000_000:
        return f"{v // 10_000_000}천만원{'' if v % 10_000_000 == 0 else '대'}"
    return f"{v // 10_000:,}만원{'' if v % 10_000 == 0 else '대'}"



# ── 판단형 공고 페이지 (2026-10-29 사용자 요청 "넣는 게 이득인지 판단할 수 없다") ──
# apt JSON의 "decide" 블록이 있으면: 3초 판단 카드 · 이런 분께 · 시세 막대 · 돈 흐름(계산기) · 경쟁 근거 · 다만 · 자가 체크
def won_about(v):
    """'약 1억7천만원' — 천만 단위 내림 (판단 카드용 어림값)."""
    v = int(v or 0)
    e, r = divmod(v, 10**8)
    c = r // 10**7
    if e:
        return f"약 {e}억{f'{c}천' if c else ''}만원" if c else f"약 {e}억원"
    if c:
        return f"약 {c}천만원"
    return f"약 {v // 10**4:,}만원"


def comp_refs(notices, kind="mujeonwi", days=45):
    """최근 접수 끝난 같은 유형 공고의 청약홈 공식 경쟁률 (줍줍알람이 모은 값)."""
    out = []
    for r in json.loads((DATA / "applyhome.json").read_text())["rows"]:
        c = parse_comp(r.get("경쟁률(청약홈 공식)") or "")
        if not c or not c["rows"]:
            continue
        if kind == "mujeonwi" and not re.search(r"무순위|임의공급", r.get("구분") or ""):
            continue
        end = r.get("접수 종료") or ""
        if not end or (TODAY - dt.date.fromisoformat(end)).days > days:
            continue
        sup = sum(x["supply"] for x in c["rows"])
        app = sum(x["apply"] for x in c["rows"])
        if not sup:
            continue
        page = next((n for n in notices if n["key"] == r["주택관리번호"]), None)
        loc = re.sub(r"^(서울|인천|경기)\S*\s+(\S+).*$", r"\1 \2", r.get("공급위치") or "")
        out.append({"name": re.sub(r"\(.*?\)", "", r["주택명"]).strip(), "loc": loc, "supply": sup, "apply": app,
                    "rate": app / sup, "end": end, "url": f"/apt/{page['key']}/" if page else None})
    out.sort(key=lambda x: x["end"], reverse=True)
    return out


def make_decide_rental(n, src):
    """임대 판단 카드: 월 부담 · 문턱 · 거주기간 · 입주 돈 (2026-10-29 시범: 화성 동탄 행복주택)."""
    ms = [m for m in n.get("rent_models") or [] if m.get("deposit")]
    rs = n.get("rent_summary") or {}
    rr = n.get("rent_range") or {}
    mon = [m["monthly"] for m in ms if m.get("monthly")] or ([rs["monthly"]] if rs.get("monthly") else []) or (list(rr.get("monthly") or []))
    dep = [m["deposit"] for m in ms] or ([rs["deposit"]] if rs.get("deposit") else []) or (list(rr.get("deposit") or []))
    cards, rule = [], []
    # ① 월 부담 — 비교 시세(gap) > 공고의 '시중시세 O% 수준' > 금액만
    gap = n.get("gap") or {}
    v = gap.get("verdict") or ""
    if mon:
        lo, hi = min(mon), max(mon)
        head = f"월 {won_band(lo)}" if lo == hi else f"월 {won_band(lo)}~{won_band(hi)}"
    else:
        head = "월세 공고문 확인"
    m = re.search(r"주변 시세의 약 (\d+(?:\.\d+)?)% 수준", v)
    pm = re.search(r"(\d+(?:\.\d+)?)%", n.get("rent_level") or "")
    if n.get("jeonse"):         # 장기전세·미리내집 — 월세가 없음 (2026-12-24)
        cards.append({"k": "월세", "sig": "g", "head": "월세 없음", "sub": "전세금만 내요"})
    elif m:
        pct = float(m.group(1))
        cards.append({"k": "월세", "sig": "g" if pct <= 60 else ("y" if pct <= 85 else "r"), "head": head, "sub": f"주변 시세의 약 {m.group(1)}% (추정)"})
    elif re.search(r"저렴\(추정\)$", v):
        cards.append({"k": "월세", "sig": "g", "head": head, "sub": "주변 시세보다 " + v[:-4].strip() + " (추정)"})
    elif pm:
        pct = float(pm.group(1))
        cards.append({"k": "월세", "sig": "g" if pct <= 60 else ("y" if pct <= 85 else "r"), "head": head, "sub": n["rent_level"] + " (공고 기준)"})
    else:
        cards.append({"k": "월세", "sig": "n", "head": head, "sub": (n.get("analysis") or {}).get("h") or "이 공고는 주변 월세와 비교하지 않았어요"})
    rule.append("월세: 주변 시세(또는 공고의 시중시세)의 60% 이하면 좋음, 85% 이하면 보통, 그보다 비싸면 주의, 비교 전이면 표시 없음")
    d = src.get("door") or {}
    if d.get("head"):
        cards.append({"k": "자격", "sig": d.get("sig", "n"), "head": d["head"], "sub": d.get("sub", "")})
    rule.append("자격: 무주택·계층 자격 말고 소득·자산 기준과 거주지역 제한이 없으면 좋음, 하나 있으면 보통, 둘 다 있으면 주의")
    st = src.get("stay") or {}
    if st.get("head"):
        cards.append({"k": "살 수 있는 기간", "sig": st.get("sig", "n"), "head": st["head"], "sub": st.get("sub", "")})
    rule.append("살 수 있는 기간: 최장 10년 이상 살 수 있으면 좋음, 4~9년이면 보통, 그보다 짧으면 주의")
    if dep:
        lo, hi = min(dep), max(dep)
        sig = "r" if hi >= 100_000_000 else ("y" if hi >= 30_000_000 else "g")
        cards.append({"k": "보증금", "sig": sig, "head": ("전세금 " if n.get("jeonse") else "보증금 ") + (won(lo) if lo == hi else f"{won(lo)[:-1]}~{won(hi)}"),
                      "sub": src.get("dep_sub") or "블록·타입·계층별로 달라요"})
    rule.append("보증금: 보증금이 1억원 이상이면 주의, 3천만원 이상이면 보통, 그보다 적으면 좋음")
    conv = src.get("conv")
    if n.get("jeonse") or len(ms) > 26:      # 단지가 수십 곳인 SH 통합 공고 — 고르는 버튼이 수십 개가 되니 표로만
        ms = []
    opts = [[m["type"], m["deposit"], m.get("monthly") or 0] for m in ms]
    # 같은 타입이 계층별로 여러 줄이면(과천 16A 대학생·청년…) 버튼에 계층을 짧게 붙인다 — 같은 금액 줄은 하나로 (2026-11-04)
    types = [o[0] for o in opts]
    if len(set(types)) < len(types):
        seen, uniq = set(), []
        for m, o in zip(ms, opts):
            tg = re.split(r"\s+[—-]\s+", m.get("target") or "")[0].strip()
            if len(tg) > 12:
                tg = re.sub(r"\s*[(（][^)）]*[)）]", "", tg).strip()[:12]
            lab = f"{o[0]} {tg}".strip() if types.count(o[0]) > 1 else o[0]
            if (lab, o[1], o[2]) in seen:
                continue
            seen.add((lab, o[1], o[2]))
            uniq.append([lab, o[1], o[2]])
        labs = [u[0] for u in uniq]
        opts = [[f"{u[0]} ({labs[:i].count(u[0]) + 1})" if labs.count(u[0]) > 1 else u[0], u[1], u[2]] for i, u in enumerate(uniq)]
    return {"rental": True, "cards": cards, "rule": rule, "fit": src.get("fit"),
            "traps": [[a, fill(b)] for a, b in src.get("traps", [])], "check": src.get("check"),
            "rent": {"opts": opts, "conv": conv, "note": fill(src.get("rent_note", "")), "basis": src.get("rent_basis", "")},
            "links": src.get("links") or []}


def make_decide(n, notices):
    src = n["decide"]
    if n.get("is_rental"):
        return make_decide_rental(n, src)
    rcpt = n.get("rcpt") or [None, None]
    one_day = bool(rcpt[0]) and (not rcpt[1] or rcpt[0] == rcpt[1])
    cards, rule = [], []
    # ① 이득 — gap 첫 줄(시세) vs 둘째 줄(분양가)
    gap = n.get("gap") or {}
    rows = gap.get("rows") or []
    mk = parse_won(rows[0][1]) if rows else None
    pr = parse_won(rows[1][1]) if len(rows) > 1 else None
    bars = None
    if mk and pr and re.search(r"저렴\(추정\)$", gap.get("verdict", "")):
        pct = round(pr * 100 / mk)
        sig = "g" if pct <= 70 else ("y" if pct <= 90 else "r")
        base = re.sub(r"\s*\(.*?\)\s*$", "", rows[0][0])
        amt = re.sub(r"\s*저렴$", "", gap["verdict"][:-4].strip())      # '약 3억6천만원' — 리디자인 v4 첫 화면 큰 숫자
        cards.append({"k": "시세 차이", "sig": sig, "head": "시세보다 " + gap["verdict"][:-4].strip(), "sub": f"주변 시세의 {pct}% 가격 · {base} 대비 (추정)",
                      "amt": amt, "base": base})
        bars = {"mk": rows[0], "pr": rows[1], "pct": pct}
    elif gap.get("verdict"):
        cards.append({"k": "시세 차이", "sig": "r", "head": gap["verdict"], "sub": "근거는 아래 '시세와 비교하면'"})
    else:
        # 2026-12-25: '확인 중'은 분석 글이 이미 비교를 끝낸 공고에도 떠 있었음 → 분석 제목을 보여 줌
        ah = (n.get("analysis") or {}).get("h")
        cards.append({"k": "시세 차이", "sig": "n", "head": "분석에서 비교했어요" if ah else "비교한 시세 없음",
                      "sub": ah or "이 공고는 주변 시세와 비교하지 않았어요"})
    rule.append("시세 차이: 분양가가 주변 시세의 70% 이하면 좋음, 90% 이하면 보통, 그보다 비싸거나 차익 기대가 낮으면 주의")
    # ② 문턱 — 사람이 판정 (지역·소득·자산 조건 수)
    d = src.get("door") or {}
    if d.get("head"):
        cards.append({"k": "자격", "sig": d.get("sig", "n"), "head": d["head"], "sub": d.get("sub", "")})
    rule.append("자격: 청약통장·소득·거주지역 조건이 없으면 좋음, 하나 있으면 보통, 둘 이상이면 주의")
    # ③ 경쟁 — 공급 세대 수 + 최근 같은 유형 경쟁률
    refs = comp_refs(notices, n["kind"]) if n["kind"] == "mujeonwi" else []
    rates = sorted(x["rate"] for x in refs)
    med = rates[len(rates) // 2] if rates else None
    u = n.get("units") or 0
    sig = "r" if u <= 5 else ("y" if u <= 30 else "g")
    head = f"{u:,}세대뿐" if u <= 30 else f"{u:,}세대"
    if one_day:
        head += " · 하루 접수"
    sub = f"최근 수도권 줍줍 {len(rates)}곳 경쟁률 가운데값 {med:.1f}대 1" if med is not None else (src.get("comp_sub") or "")
    prev = [x for x in notices if x is not n and x.get("complex") and x.get("complex") == n.get("complex") and x.get("comp") and REPORT._avg(x) is not None and x["rcpt"][0] < n["rcpt"][0]]
    if prev:   # 앞 차수 결과가 있으면 다른 단지 평균보다 먼저 (0.4대 1이던 단지에 '가운데값 11대 1'만 보이던 것)
        p_ = max(prev, key=lambda x: x["rcpt"][0])
        sub = f"이 단지 {sd(p_['rcpt'][0])} 접수 평균 {REPORT._f(REPORT._avg(p_))}대 1" + (f" · 수도권 줍줍 가운데값 {med:.1f}대 1" if med is not None else "")
    cards.append({"k": "경쟁률", "sig": sig, "head": head, "sub": sub})
    rule.append("경쟁률: 공급이 5세대 이하면 주의, 30세대 이하면 보통, 그보다 많으면 좋음")
    # ④ 자금 — 계약금
    f = src.get("funds") or {}
    price = n.get("max_price") or 0
    dep = f.get("deposit_pct")
    if price and dep:
        amt = price * dep // 100
        sig = "r" if amt >= 150_000_000 else ("y" if amt >= 50_000_000 else "g")
        rest = price - amt
        cards.append({"k": "필요한 돈", "sig": sig, "head": f"계약금 {won_about(amt)}", "sub": f"입주 전까지 {won_about(rest)} 더" + (f" · {f['card_tail']}" if f.get("card_tail") else "")})
    rule.append("필요한 돈: 계약 때 필요한 현금이 1억5천만원 이상이면 주의, 5천만원 이상이면 보통, 그보다 적으면 좋음")
    # 돈 흐름
    opts = f.get("price_options") or ([[n.get("max_type") or "최고가", price]] if price else [])
    # 2026-11-04 사용자 요청: 고르기 버튼엔 타입만 ("A-5 56㎡ 평균 3억4,387만원" → "A-5 56㎡"), 금액은 버튼 아래 한 줄로
    def opt_short(a):
        t = re.sub(r"\s*[(（][^)）]*[)）]", "", a)
        t = re.sub(r"\s+(평균|최고|최저)(\s*분양가)?$", "", t)
        t = re.sub(r"\s+\d+동.*$", "", t)
        return t.strip() or a
    shorts = [opt_short(a) for a, _ in opts]
    if len(set(shorts)) < len(shorts):
        shorts = [a for a, _ in opts]
    opts = [[sh, v, ("평균 분양가" if "평균" in a else ("최저 분양가" if "최저" in a else ("최고 분양가" if "최고" in a else "분양가")))]
            for sh, (a, v) in zip(shorts, opts)]
    steps = [{"label": a, "when": fill(b), "pct": c} for a, b, c in f.get("steps", [])]
    out = {"cards": cards, "rule": rule, "bars": bars, "refs": refs[:10], "med": med,
           "fit": src.get("fit"), "traps": [[a, fill(b)] for a, b in src.get("traps", [])],
           "check": src.get("check"), "funds": {"opts": opts, "steps": steps, "dep": dep, "basis": f.get("basis", ""), "note": fill(f.get("note", ""))},
           "comp_note": fill(src.get("comp_note", ""))}
    return out


def og_price_label(n):
    """썸네일 가격 라벨: '최고 분양가' → '분양가' (사용자 요청 2026-10-29). 토지임대부 '최고 건물분양가' → '건물분양가'."""
    return re.sub(r"^최고\s*", "", n.get("price_label") or "분양가") or "분양가"


def gap_hook(n):
    """비교 단지 시세 차이 → (큰 줄, 작은 줄). 근거 단지가 있는 '저렴(추정)'·'O% 수준(추정)'만."""
    gap = n.get("gap") or {}
    v = (gap.get("verdict") or "").strip()
    base = re.sub(r"\s*\(.*?\)\s*$", "", (gap.get("rows") or [[""]])[0][0])
    if not base:
        return None
    if n.get("is_rental"):
        if re.fullmatch(r"(보증금|월세|전세|월 임대료) 약 .+ 저렴\(추정\)", v):
            big = "주변 시세보다 " + v[:-4].strip()       # '주변 시세보다 월세 약 32만원 저렴'
        elif re.fullmatch(r"주변 시세의 약 \d+(?:\.\d+)?% 수준\(추정\)", v):
            big = v[:-4].strip()                           # '주변 시세의 약 35% 수준'
        else:
            return None
    elif re.fullmatch(r"약 .+ 저렴\(추정\)", v):            # 토지임대부 '건물분양가 기준 …'은 제외 (단서가 썸네일에 안 들어감)
        big = "시세보다 " + v[:-4].strip()
    else:
        return None
    return big, f"{base} 대비"


def og_lines(n):
    """사진 없는 공고의 공유 카드 문구: (분류, 상태, 단지명, 지역, 큰 줄, 작은 줄)."""
    kind = n.get("kind_label") or KINDS.get(n["kind"], ("",))[0]
    st = STATUS.get(n["status"], ("", ""))[0]
    unit = f"{n['units']:,}{n.get('unit_word') or '세대'}" if n.get("units") else ""
    rcpt = n.get("rcpt") or [None, None]
    rng = (d(rcpt[0]) if not rcpt[1] or rcpt[0] == rcpt[1] else f"{d(rcpt[0])} ~ {d(rcpt[1])}") if rcpt[0] else ""
    rs = n.get("rent_summary") or {}
    big, small = "", ""
    if n.get("is_pre"):
        big = f"예상 {n.get('price_short') or n.get('price_text') or ''}".strip()
        small = f"{d(rcpt[0])} 접수 예정 · 보도 기준" if rcpt[0] else "보도 기준"
    elif n.get("is_rental"):
        if n.get("houses") and n.get("rent_level"):
            big = n["rent_level"]
        elif rs.get("deposit"):
            # 썸네일은 한눈에 — 원 단위까지 쓰지 않고 '대'로 (내림이라 사실과 어긋나지 않음)
            big = f"월 {won_band(rs['monthly'])} · 보증금 {won_band(rs['deposit'])}" if rs.get("monthly") else f"보증금 {won_band(rs['deposit'])}"
        else:
            big = unit
        small = " · ".join(x for x in (f"{rng} 접수" if rng and n["status"] in ("open", "upcoming") else "", unit if big != unit else "") if x)
    elif n["status"] in ("waiting", "announced"):
        comp = (n.get("comp") or {}).get("short")
        big = comp or (f"{og_price_label(n)} {won(n['max_price'])}" if n.get("max_price") else "")
        small = f"당첨자 발표 {d(n['announce'])}" if n.get("announce") else ""
    else:
        big = f"{og_price_label(n)} {won(n['max_price'])}" if n.get("max_price") else ""
        small = " · ".join(x for x in (f"{rng} 접수" if rng else "", unit) if x)
    loc = " ".join(x for x in (n.get("sido"), n.get("sigungu")) if x)
    head = None
    # 모든 공고(임대 포함)에 비교 단지 시세를 확보 (사용자 결정 2026-10-29) — 있으면 그 차이가 썸네일 주인공
    gh = gap_hook(n)
    if gh and n["kind"] != "mujeonwi" and n["status"] in ("open", "upcoming") and not n.get("is_pre"):
        big = gh[0]
        small = " · ".join(x for x in (gh[1], f"{rng} 접수" if rng else "") if x)
    # 줍줍(무순위·임의공급)은 분양가보다 '얼마나 싸게·언제까지'가 훅 (사용자 요청 2026-10-29, 마케터 관점)
    # 무엇인지(무순위 줍줍·임의공급 줍줍)는 항상 윗줄에 — 사용자 요청 "줍줍·분양·행복주택·매입임대처럼 어떤 건지 알려줘야"
    if n["kind"] == "mujeonwi":
        kind = f"{kind} 줍줍" if "줍줍" not in kind else kind
    if n["kind"] == "mujeonwi" and n["status"] in ("open", "upcoming") and not n.get("is_pre"):
        one_day = rcpt[0] and (not rcpt[1] or rcpt[0] == rcpt[1])
        when = f"{d(rcpt[0])} 하루 접수" if one_day else (f"{rng} 접수" if rng else "")
        bucket = next((c[0] for c in n.get("chips") or [] if re.fullmatch(r"\d+(?:\.\d+)?㎡ \d+억대", c[0])), "")
        city = loc.split(" ")[-1] if loc else ""
        gh = gap_hook(n)
        if gh:  # 근거 단지가 있는 차익만 (공고 페이지 gap과 같은 문장)
            big = gh[0]                                                  # '시세보다 약 10억9천만원 저렴'
            small = " · ".join(x for x in (gh[1], when) if x)            # 추정 표시는 바로 아래 줄에 항상
        else:
            big = bucket or big
            small = " · ".join(x for x in (when, unit) if x)
        head = f"{city} {kind}".strip()
    # ── 썸네일 = 훅만 (사용자 요청 2026-10-29 "핵심만, 정보 나열·의미 없는 문구 빼기") ──
    # 작은 줄은 쓰지 않는다: 비교 단지·(추정)·세대수 같은 근거는 공고 페이지 '시세와 비교하면'에서 (훅엔 꼬리표 없이 — ③ 규칙과 같음)
    small = ""
    # 발표 대기·발표 완료: '{단지명}' / '경쟁률 O대 1'
    if n["status"] in ("waiting", "announced") and not n.get("is_pre"):
        m = re.search(r"([\d.]+)대 1", (n.get("comp") or {}).get("short") or "")
        if m:
            big = f"경쟁률 {float(m.group(1)):.1f}".rstrip("0").rstrip(".") + "대 1"
            head = n.get("og_name") or re.sub(r"\s*(무순위|임의공급|잔여세대|줍줍)$", "", n["title"])  # 유형은 칩에
    # 상태 칩 = 급한 정도 (D-day·오늘 마감·하루 접수)
    if n["status"] in ("open", "upcoming") and rcpt[0] and not n.get("is_pre"):
        end = rcpt[1] or rcpt[0]
        one_day = not rcpt[1] or rcpt[0] == rcpt[1]
        if n["status"] == "open":
            left = (dt.date.fromisoformat(end) - TODAY).days
            st = "오늘 마감" if left <= 0 else (f"D-{left} 마감" if left <= 7 else "접수 중")
        else:
            left = (dt.date.fromisoformat(rcpt[0]) - TODAY).days
            st = f"D-{left}" if 0 < left <= 7 else f"{d(rcpt[0])} 접수"
            if one_day and 0 < left <= 7:
                st += " · 하루만 접수"
    return (kind, st, n["title"], loc, big, small) + ((head,) if head else ())


def og_make(n, dst, has_photo):
    """공유 썸네일 — site/og.py render() (시안 B·남색). 바뀐 게 없으면 다시 그리지 않음. 반환: 버전(내용 해시 8자)."""
    import og as OG
    lines = list(og_lines(n))
    ph = n.get("photo") if has_photo else None
    if not ph and n.get("map") and (REPO / n["map"]).exists():
        # 2026-11-13 사용자 결정: 단지 그림이 없는 공고는 남색 단색 대신 그 단지 위치 지도(네이버)를 배경으로
        ph = {"image": n["map"], "pos": "center 50%", "credit": "지도 © NAVER Corp.", "map": True}
    src = (REPO / ph["image"]) if ph else None
    key = json.dumps({"v": "B9-fit", "lines": lines, "photo": ph and [ph["image"], ph.get("pos"), ph.get("credit"), src.stat().st_mtime, ph.get("map")]}, ensure_ascii=False)
    ver = hashlib.sha1(key.encode()).hexdigest()[:8]
    tag = dst.with_suffix(".key")
    if dst.exists() and tag.exists() and tag.read_text(encoding="utf-8") == key:
        return ver
    im = OG.render(lines, ph, ph.get("credit") if ph else None)
    im.save(dst, "JPEG", quality=86, optimize=True, progressive=True)
    tag.write_text(key, encoding="utf-8")
    for old in (dst.with_suffix(".pos"),):
        if old.exists():
            old.unlink()
    return ver


HUB_OG_FILE = DATA / "hub_og.json"   # 허브별 고정 썸네일 사진 — 처음 고른 단지 사진을 계속 씀 (날마다 바뀌지 않게)


def og_hub(url, chip_t, l1, l2, small, pool):
    """목록·허브 페이지 고정 공유 썸네일 (2026-11-02 SEO 기획안 개선안 4). 날짜·건수 없는 문구만.
    사진은 그 허브 공고 중 단지 사진이 있는 것을 한 번 골라 hub_og.json에 고정. 반환: 이미지 주소(?v=)."""
    import og as OG
    fixed = json.loads(HUB_OG_FILE.read_text()) if HUB_OG_FILE.exists() else {}
    ph = fixed.get(url)
    if ph and not (REPO / ph["image"]).exists():
        ph = None
    if not ph:
        cand = sorted((x for x in pool if x.get("photo") and (REPO / x["photo"]["image"]).exists()), key=lambda x: x["key"])
        if cand:   # 허브마다 다른 사진이 되도록 주소로 고름 (한 번 정하면 고정)
            pick = cand[int(hashlib.sha1(url.encode()).hexdigest(), 16) % len(cand)]
            ph = {k: pick["photo"].get(k) for k in ("image", "pos", "credit")}
            fixed[url] = ph
            HUB_OG_FILE.write_text(json.dumps(fixed, ensure_ascii=False, indent=1, sort_keys=True))
    slug = re.sub(r"[^a-z0-9]+", "-", url.strip("/").lower()) or "home"
    dst = PUB / "og" / f"{slug}.jpg"
    dst.parent.mkdir(parents=True, exist_ok=True)
    key = json.dumps({"v": "H2-pretendard", "t": [chip_t, l1, l2, small], "photo": ph}, ensure_ascii=False)
    ver = hashlib.sha1(key.encode()).hexdigest()[:8]
    OG.render_hub(chip_t, l1, l2, small, ph, ph.get("credit") if ph else None).save(dst, "JPEG", quality=84, optimize=True, progressive=True)
    return f"/og/{slug}.jpg?v={ver}"


def og_card(n, dst):
    """사진 없는 공고용 공유 썸네일 (1200×630, 남색 카드)."""
    from PIL import Image, ImageDraw, ImageFont
    lines = og_lines(n)
    tag = dst.with_suffix(".key")
    key = json.dumps(lines + ["font:pretendard"], ensure_ascii=False)
    if dst.exists() and tag.exists() and tag.read_text(encoding="utf-8") == key:
        return
    kind, st, title, loc, big, small = lines
    W, H = 1200, 630
    im = Image.new("RGB", (W, H), "#0F1E3D")
    dr = ImageDraw.Draw(im)
    fh = lambda sz: ImageFont.truetype(str(REPO / "fonts/Pretendard-Black.otf"), sz)

    def fn(sz, bold=True):
        return ImageFont.truetype(str(REPO / ("fonts/Pretendard-Bold.otf" if bold else "fonts/Pretendard-Medium.otf")), sz)
    NOGLYPH = "·・‧∙•"  # Black Han Sans에 없는 글자는 Noto로

    def parts(t, f):
        out, cur, cf = [], "", None
        for ch in t:
            g = fn(f.size, True) if ch in NOGLYPH else f
            if cf is not None and (ch in NOGLYPH) != cf:
                out.append((cur, fn(f.size, True) if cf else f)); cur = ""
            cf = ch in NOGLYPH
            cur += ch
        if cur:
            out.append((cur, fn(f.size, True) if cf else f))
        return out

    def tlen(t, f):
        return sum(dr.textlength(x, font=g) for x, g in parts(t, f))

    def tdraw(x, y, t, f, fill):
        base = y + f.getmetrics()[0]  # 글꼴이 섞여도 같은 기준선에
        for seg, g in parts(t, f):
            dr.text((x, base), seg, font=g, fill=fill, anchor="ls")
            x += dr.textlength(seg, font=g)
    X = 80
    maxw = W - X - 70
    # 분류·상태 칩
    x, y = X, 60
    f = fn(30)
    for i, t in enumerate(c for c in (kind, st) if c):
        w = dr.textlength(t, font=f) + 44
        if i == 0:
            dr.rounded_rectangle((x, y, x + w, y + 54), 27, fill="#FF5233")
        else:
            dr.rounded_rectangle((x, y, x + w, y + 54), 27, outline="#AEB5C1", width=3)
        dr.text((x + 22, y + 27), t, font=f, fill="#FFFFFF", anchor="lm")
        x += w + 14
    # 아래쪽부터: 바닥글 → 작은 줄 → 큰 줄
    dr.text((X, H - 56), "줍줍알람 · jupjupalarm.com", font=fn(28), fill="#AEB5C1", anchor="lm")
    yb = H - 108
    if small:
        fs = fn(34, False)
        dr.text((X, yb), small, font=fs, fill="#FFFFFF", anchor="ls"); yb -= 56
    if big:
        fb = fn(52)
        while dr.textlength(big, font=fb) > maxw and fb.size > 34:
            fb = fn(fb.size - 4)
        dr.text((X, yb), big, font=fb, fill="#FFB4A3", anchor="ls"); yb -= fb.size + 26
    # 위쪽: 단지명(2줄까지, 넘치면 줄임) → 지역 — 큰 줄 위 공간 안에서
    room = yb - 140
    for sz in (84, 76, 68, 60, 54, 48):
        ft = fh(sz)
        rows, cur = [], ""
        for wd in title.split(" "):
            t2 = (cur + " " + wd).strip()
            if tlen(t2, ft) > maxw and cur:
                rows.append(cur); cur = wd
            else:
                cur = t2
        rows.append(cur)
        need = len(rows) * int(sz * 1.18) + (52 if loc else 0)
        if len(rows) <= 2 and all(tlen(r, ft) <= maxw for r in rows) and need <= room:
            break
    y = 140
    for r in rows[:2]:
        tdraw(X, y, r, ft, "#FFFFFF")
        y += int(sz * 1.18)
    if loc:
        dr.text((X, y + 4), loc, font=fn(32, False), fill="#AEB5C1")
    im.save(dst, "JPEG", quality=86, optimize=True)
    tag.write_text(key, encoding="utf-8")


def plan_type(im, nums):
    """평면도 그림의 타입명('59A') — 라벨에 숫자가 있으면 그것, 없으면 원본 파일 이름(unit_58-A.jpg)에서. 모르면 ''."""
    label = re.sub(r"\s*(평면도?|타입)\s*$", "", (im.get("label") or "").strip())
    if re.search(r"\d{2}", label):
        return label
    stem = re.sub(r"\.\w+$", "", (im.get("src") or "").split("?")[0].split("/")[-1])
    for m in re.finditer(r"(?<!\d)(\d{2,3})[-_]?([A-Za-z]\d?)?(?![A-Za-z0-9])", stem):
        if m.group(1) in nums:   # 이 공고에 있는 면적일 때만 (img_12 같은 순번을 타입으로 읽지 않게)
            return m.group(1) + (m.group(2) or "").upper()
    return ""


def index_plans(n, ims):
    """평면도 탭 (2026-12-26 "평면도에 59·74·84 타이틀이 안 들어감"): 탭 이름은 타입명, 같은 타입은 큰 그림 한 장만, 이번에 공급하는 면적 먼저.
    타입을 모르는 그림은 '평면 N' — build-report의 plan_untyped에 나오니 index.json label을 타입명으로 고친다."""
    nums = {m.group() for x in (n.get("models") or []) + (n.get("rent_models") or []) if (m := re.search(r"\d{2,3}", str(x.get("type") or "")))}
    out, at = [], {}
    for im in ims:
        t = plan_type(im, nums)
        k = (im.get("block"), t)
        if t and k in at:
            if im.get("w", 0) > at[k][1].get("w", 0):
                at[k][1] = im
            continue
        out.append([t, im])
        if t:
            at[k] = out[-1]
    if nums:
        out.sort(key=lambda x: not (set(re.findall(r"\d{2,3}", x[0])) & nums))
    out = out[:8]
    left = [im["file"] for t, im in out if not t]
    if left:
        PLAN_UNTYPED[n["key"]] = left
    return [{"type": t or (f"평면 {i}" if len(out) > 1 else "평면도"), "image": im["file"], "alt": f"{n['title']} {t} 평면도".replace("  ", " ")}
            for i, (t, im) in enumerate(out, 1)]


PLAN_UNTYPED = {}


def site_assets(n):
    """분양 홈페이지 자료 (photos/site/{key}/index.json — ① 조사 담당이 고른 것을 tools/site_photos.py로 받은 것, 2026-11-02).
    공고 json에 photo·plans·layouts가 없으면 여기서 채우고, 커뮤니티·인테리어·조감도는 '단지 둘러보기' 갤러리, E모델하우스·VR은 링크로."""
    # "assets_from": 같은 단지를 다른 번호로 받아 둔 사진 폴더를 빌려 씀 (2026-12-24, LH 번호·통합 공고 번호로 받은 경우)
    f = REPO / "photos" / "site" / n["key"] / "index.json"
    if not f.exists() and n.get("assets_from"):
        f = REPO / "photos" / "site" / n["assets_from"] / "index.json"
    if not f.exists():
        return None
    try:
        idx = json.loads(f.read_text(encoding="utf-8"))
    except ValueError:
        return None
    # ⓪ 검수에서 못 쓴다고 한 그림(ok: false — 무늬·로고·남의 사진 같은 홍보용 스톡)은 빼기 (2026-11-11)
    # 2026-11-14 사용자 결정: 홈페이지·위키미디어·팸플릿 그림은 써도 됨 — 검수 전에도 쓰고, ⓪ 검수에서 ok: false로 표시한 것만 뺌
    def usable(im):
        return im.get("ok", True) is not False
    pick = set(n.get("site_pick") or [])
    ims = [im for im in idx.get("images", []) if (REPO / im["file"]).exists() and (usable(im) or im["file"] in pick)]
    # 2026-11-14: 공고 json "site_pick": [파일 경로…]가 있으면 그 그림만 (⑦이 접촉 시트를 보고 고른 것, []면 하나도 안 씀)
    if "site_pick" in n:
        ims = [im for im in ims if im["file"] in pick]
    if not n.get("image_credit_owner"):
        n["image_credit_owner"] = idx.get("owner") or "분양 홈페이지"
    owner = n["image_credit_owner"]
    bird = [im for im in ims if im["cat"] == "birdseye"]
    if not n.get("photo"):
        big = next((im for im in bird if im["w"] >= 1000), None)
        if big:
            n["photo"] = {"image": big["file"], "credit": f"이미지: {owner} 조감도 · 실제와 다를 수 있음",
                          "alt": f"{n['title']} 조감도", "pos": "center 55%"}
        else:
            # 2026-11-13 "오늘 마감 공고에 실사가 없는 게 많음": 분양 홈페이지 수집기는 조감도를 'overview'로 분류해서
            # 위 조건(birdseye)에 안 걸렸음. ⓪ 검수를 통과(ok: true)한 사진만 — 단지 전경(overview) 먼저, 없으면 커뮤니티 투시도.
            okp = [im for im in ims if im.get("ok") is True and im.get("photo") and im["w"] >= 960 and im["w"] >= im["h"] * 1.05]  # 960: 대표 사진은 960px로 줄여 씀 (2026-12-11)
            alt = next((im for c in ("overview", "community") for im in okp if im["cat"] == c), None)
            com = next((im for im in ims if im["cat"] == "commons" and im["w"] >= 1000), None)
            if not alt and com:   # 공개 라이선스 실사(위키미디어 커먼즈) — 작가·라이선스 표기 그대로
                n["photo"] = {"image": com["file"], "credit": com.get("credit", "위키미디어 커먼즈"),
                              "alt": f"{n['title']} 사진", "pos": "center 50%"}
            if not alt and not com:   # 2026-11-13 홍보 사진이 없으면 위성사진(이미 지어진 단지의 실제 모습)
                sat = next((im for im in ims if im["cat"] == "aerial"), None)
                if sat:
                    n["photo"] = {"image": sat["file"], "credit": sat.get("credit", "위성사진 © NAVER Corp."),
                                  "alt": f"{n['title']} 위성사진", "pos": "center 50%"}
            if alt:
                word = "조감도" if alt["cat"] == "overview" else "투시도"
                n["photo"] = {"image": alt["file"], "credit": f"이미지: {owner if '홈페이지' in owner else owner + ' 분양 홈페이지'} {word} · 실제와 다를 수 있음",
                              "alt": f"{n['title']} {word}", "pos": "center 50%"}
    if not n.get("plans"):
        n["plans"] = index_plans(n, [im for im in ims if im["cat"] == "plan"])
    if not n.get("layouts"):
        lay = [im for im in ims if im["cat"] == "siteplan"][:2] + [im for im in ims if im["cat"] == "dongho"][:2]
        n["layouts"] = [{"kind": "동호배치도" if im["cat"] == "dongho" else "단지 배치도", "image": im["file"],
                         "alt": f"{n['title']} {'동호배치도' if im['cat'] == 'dongho' else '단지 배치도'}{(' ' + im['label']) if im['label'] else ''}"}
                        for im in lay]
    hero = (n.get("photo") or {}).get("image")
    gal = [im for im in bird if im["file"] != hero] + [im for im in ims if im["cat"] == "community"] + [im for im in ims if im["cat"] == "interior"]
    kind_ko = {"birdseye": "단지", "community": "커뮤니티", "interior": "인테리어"}
    n["gallery"] = [{"image": im["file"], "label": (im["label"] if im["label"] and im["label"] != im["cat"] else kind_ko[im["cat"]]), "kind": kind_ko[im["cat"]],
                     "alt": f"{n['title']} {kind_ko[im['cat']]} {im['label'] if im['label'] != im['cat'] else ''}".strip(), "photo": im.get("photo", True)} for im in gal[:8]]
    n["site_links"] = [l for l in idx.get("links", []) if l.get("kind") in ("emodel", "vr") and l.get("url", "").startswith("http")
                       and "youtube.com/embed" not in l["url"]][:3]
    return idx


SHEET_GENERIC = set("""블록 bl 공공분양 공공분양주택 분양 분양주택 신혼희망타운 잔여세대 행복주택 무순위 임의공급 청약 결과 주택 본청약 사전청약
예비입주자 추가모집 모집 입주 완료 입주자 공고 지구 단지 순번추첨 동호지정 영구임대 국민임대 10년공공임대 공공임대 지분적립형 토지임대부
분양 예정 차 lh sh gh 최초 재공급 계약취소분 일반 매입임대 전세임대 잔여 소득 완화""".split())


def _sheet_norm(s):
    return re.sub(r"[^0-9a-z가-힣]", "", (s or "").lower())


def _sheet_blocks(s):
    s = (s or "").upper().replace("-", "")
    return set(re.findall(r"(?<![A-Z0-9])([A-Z]{1,2}\d{1,2})(?=블록|BL|\b|[^0-9A-Z])", s))


_SHEET_ROWS = None


def sheet_rows():
    global _SHEET_ROWS
    if _SHEET_ROWS is None:
        f = DATA / "sheet_assets.json"
        try:
            _SHEET_ROWS = json.loads(f.read_text(encoding="utf-8")).get("rows", []) if f.exists() else []
        except ValueError:
            _SHEET_ROWS = []
    return _SHEET_ROWS


def sheet_match(n):
    """이 공고에 맞는 '청약조사' 줄 — ① AI열 key ② AH열 LH panId ③ 단지 이름 낱말·블록 번호가 맞는 줄 (청약 결과 줄 제외)."""
    rows = [r for r in sheet_rows() if "청약 결과" not in r.get("title", "")]
    key = n["key"]
    for r in rows:
        m = re.search(r"key\s*[:：]\s*([0-9A-Za-z_-]+)", r.get("site", ""))
        if m and m.group(1) == key:
            return r
    for r in rows:
        m = re.search(r"panId=(\d+)", r.get("homepage", ""))
        if m and f"lh{m.group(1)}" == key:
            return r
    mine = _sheet_norm(" ".join([n.get("title") or "", n.get("complex") or ""] + list(n.get("aliases") or []) + list(n.get("search_names") or [])))
    myb = _sheet_blocks(" ".join([n.get("title") or "", n.get("complex") or ""]))
    best, best_s = None, 0.0
    for r in rows:
        toks = [t for t in re.findall(r"[0-9A-Za-z가-힣]+", r["title"]) if len(t) >= 2 and t.lower() not in SHEET_GENERIC
                and not re.fullmatch(r"[A-Za-z]{1,2}-?\d{1,2}(블록|bl|BL)?|\d+(차|세대|호)?", t)]
        if not toks or _sheet_norm(toks[0]) not in mine:
            continue
        rb = _sheet_blocks(r["title"])
        if rb and myb and not (rb & myb):
            continue
        s = sum(1 for t in toks if _sheet_norm(t) in mine) / len(toks)
        if s >= 0.6 and s > best_s:
            best, best_s = r, s
    return best


def _sheet_files(v, cat):
    """'84A | photos/plan-….jpg' 줄들 → [(라벨, 파일)] (실패·없음 줄은 버림)."""
    out = []
    for ln in (v or "").splitlines():
        parts = [p.strip() for p in ln.split("|")]
        f = parts[-1]
        if f.startswith("photos/") and (REPO / f).exists():
            out.append((parts[0] if len(parts) > 1 else "", f))
    return out


def sheet_assets(n):
    """사진·평면도·배치도가 아직 없는 공고에 '청약조사' AA·AC·AE·AG열 파일을 붙인다 (2026-11-04 사용자 결정 — 손으로 옮기다 빠지는 일이 잦아서).
    json에 직접 넣은 값·photos/site 홈페이지 자료가 먼저다. 이용조건이 막힌 사진(공공누리 2~4유형·상업 이용 금지·사용 불가)은 쓰지 않는다."""
    if n.get("photo") and n.get("plans") and n.get("layouts"):
        return
    r = sheet_match(n)
    if not r:
        return
    src = r.get("photo_src", "")
    m = re.search(r"출처\s*[:：]\s*([^/\n]+)", src)
    owner = ""
    if m:
        main = m.group(1).strip()
        paren = re.search(r"[(（]([^)）]+)[)）]", main)
        base = re.sub(r"\s*[(（].*$", "", main).strip()
        owner = paren.group(1).split("·")[0].strip() if ("홈페이지" in base and paren) else base
    owner = owner or n.get("image_credit_owner") or ""
    if owner and not n.get("image_credit_owner"):
        n["image_credit_owner"] = owner
    blocked = re.search(r"공공누리\s*[234]\s*유형|상업적 이용금지|변경금지|사용 불가|CC\s*BY[- ]?N[CD]", src)
    name = n.get("complex") or n["title"]
    used = []
    if not n.get("photo") and not blocked:
        ph = _sheet_files(r.get("photo"), "photo")
        if ph:
            desc = r.get("photo_desc", "")
            word = "홍보 그림" if "일러스트" in desc else ("투시도" if "투시도" in desc else "조감도")
            n["photo"] = {"image": ph[0][1], "credit": f"이미지: {owner or '사업주체'} 제공 {word} · 실제와 다를 수 있음",
                          "alt": f"{name} {word}", "pos": "center 50%"}
            used.append("사진")
    if not n.get("plans"):
        pl = _sheet_files(r.get("plans"), "plan")
        if pl:
            n["plans"] = [{"type": t or f"평면 {i}", "image": f, "alt": f"{name} {t} 평면도".replace("  ", " ")} for i, (t, f) in enumerate(pl, 1)][:6]
            used.append("평면도")
    if not n.get("layouts"):
        lay = [("단지 배치도", f) for _, f in _sheet_files(r.get("layouts"), "layout")[:2]] + \
              [("동호배치도", f) for _, f in _sheet_files(r.get("dongho"), "dongho")[:2]]
        if lay:
            n["layouts"] = [{"kind": k, "image": f, "alt": f"{name} {k}"} for k, f in lay]
            used.append("배치도")
    if used:
        n["_sheet_assets"] = f"청약조사 {r['row']}행 ({'·'.join(used)})"


def locmap(n, out):
    """네이버 지도가 없는 공고의 위치 지도 — 통계청 SGIS 2018 행정구역 경계(공공누리 1유형)로 오프라인 생성 (2026-11-03 사용자 결정: 이미지 없는 공고에도 그림 하나)."""
    try:
        sys.path.insert(0, str(REPO))
        import mapgen
    except Exception:
        return None
    addr = (n.get("address") or "").replace("(", " ").replace(")", " ")
    toks = addr.split()
    sgg = None
    big = ("광역시", "특별시", "특별자치시", "특별자치도", "도")
    for i in range(len(toks) - 1):
        if toks[i].endswith(("시", "특례시")) and not toks[i].endswith(big) and toks[i + 1].endswith("구"):
            sgg = f"{toks[i]} {toks[i + 1]}"
            break
    sgg = sgg or n.get("sigungu") or ""
    # 2018 경계 자료 기준 이름으로: '화성특례시' → '화성시', 2026 인천 서구 분구(서해구·검단구) → '서구'
    sgg = sgg.replace("특례시", "시")
    if n.get("sido") == "인천" and sgg in ("서해구", "검단구"):
        sgg = "서구"
    dong = next((t for t in toks if re.fullmatch(r"[가-힣]+\d*(동|읍|면)", t) and not t.endswith("지구")), None)
    if not sgg:
        return None
    try:
        svg, info = mapgen.make_map(sgg, dong, n.get("sido"), width=780, height=440, accent="#FF5233", tint="#FFE3D9",
                                    label_dong=dong)
        if not svg and " " in sgg:
            svg, info = mapgen.make_map(sgg.split()[0], None, n.get("sido"), width=780, height=440, accent="#FF5233", tint="#FFE3D9")
    except Exception as e:
        print("위치 지도 실패", n["key"], e, file=sys.stderr)
        return None
    if not svg:
        return None
    out.mkdir(parents=True, exist_ok=True)
    (out / "locmap.svg").write_text(svg)
    return {"src": "locmap.svg", "w": 780, "h": 440, "area": f"{n.get('sido', '')} {sgg}" + (f" {dong}" if dong and info.get("found_dong") else "")}


def lead_of(n):
    if n.get("is_pre") or n.get("moved") or not n.get("rcpt") or not n["rcpt"][0]:
        return ""
    a, b = n["rcpt"]
    parts = []
    if n.get("units"):
        parts.append(f"{n['units']:,}{n.get('unit_word') or '세대'} 모집")
    rng = d(a) if (not b or a == b) else f"{d(a)}~{d(b)}"
    s = f"{rng} 접수"
    if n.get("is_rental"):
        rs = n.get("rent_summary") or {}
        if rs.get("deposit"):
            s += f", 보증금 {money(rs['deposit'])}" + (f"·월 {money(rs['monthly'])}" if rs.get("monthly") else "") + (f"({rs['basis']})" if rs.get("basis") else "")
    elif n.get("max_price"):
        s += f", {n.get('price_label') or '최고 분양가'} {won(n['max_price'])}" + (f"({n['max_type']})" if n.get("max_type") else "")
    if n.get("announce"):
        s += f", 당첨자 발표 {d(n['announce'])}"
    parts.append(s)
    return ". ".join(parts) + "."


def notice_images(n):
    out = PUB / "apt" / n["key"]
    imgs = {}
    site_assets(n)
    sheet_assets(n)
    if n.get("photo"):
        sz = img_out(n["photo"]["image"], out / "hero.webp", 960)
        if sz:
            imgs["hero"] = {"src": "hero.webp", "w": sz[0], "h": sz[1]}
    if n.get("map"):
        sz = img_out(n["map"], out / "map.webp", 960)
        if sz:
            imgs["map"] = {"src": "map.webp", "w": sz[0], "h": sz[1]}
    if "map" not in imgs and not n.get("houses"):
        lm = locmap(n, out)
        if lm:
            imgs["locmap"] = lm
    plans = []
    for p in n.get("plans", []):
        slug = re.sub(r"[^a-z0-9]+", "-", p["type"].lower()).strip("-") or "p"
        base, k = slug, 2
        while any(q["slug"] == slug for q in plans):   # 같은 이름 평면 여러 장이 한 파일로 덮이지 않게 (2026-11-11)
            slug, k = f"{base}-{k}", k + 1
        sz = img_out(p["image"], out / f"plan-{slug}.webp", 1200, 80)
        if sz:
            plans.append(dict(p, src=f"plan-{slug}.webp", w=sz[0], h=sz[1], slug=slug))
    imgs["plans"] = plans
    lays = []
    for i, p in enumerate(n.get("layouts", []), 1):
        sz = img_out(p["image"], out / f"layout-{i}.webp", 1200, 80)
        if sz:
            lays.append(dict(p, src=f"layout-{i}.webp", w=sz[0], h=sz[1]))
    imgs["layouts"] = lays
    gal = []
    for i, p in enumerate(n.get("gallery", []), 1):
        sz = img_out(p["image"], out / f"tour-{i}.webp", 1200, 80)
        if sz:
            gal.append(dict(p, src=f"tour-{i}.webp", w=sz[0], h=sz[1]))
    imgs["gallery"] = gal
    og_ver = ""
    try:
        out.mkdir(parents=True, exist_ok=True)
        og_ver = og_make(n, out / "og.jpg", "hero" in imgs)
    except Exception as e:  # 글꼴 문제 등 — 기본 이미지로
        print("og 썸네일 실패", n["key"], e, file=sys.stderr)
    # ?v= : 카카오톡 등은 같은 주소의 썸네일을 오래 기억해서, 내용이 바뀌면 주소를 바꿔 새로 읽게 함
    imgs["og"] = f"/apt/{n['key']}/og.jpg?v={og_ver}" if (out / "og.jpg").exists() and og_ver else "/og-default.jpg"
    return imgs


# ───────────────────────── 렌더링 ─────────────────────────
def env():
    e = Environment(loader=FileSystemLoader(SITE / "templates"), autoescape=select_autoescape(["html", "xml"]),
                    trim_blocks=True, lstrip_blocks=True)
    e.filters.update(sd=sd, h2s=h2s, combine=lambda a, b: {**a, **b}, money=money, mrange=lambda r: f"{money(r[0])[:-1]}~{money(r[1])}" if r and r[0] != r[1] else money(r[0]) if r else '', d=d, drange=drange, won=won, py=py, m2=m2, tdate=tdate, tlwhen=tlwhen, trange=trange, tmonth=tmonth,
                     jsonld=lambda o: Markup(json.dumps(o, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")))
    def crumb_ld(items, last, page_url):
        el = [{"@type": "ListItem", "name": lab, "item": BASE + u} for lab, u in items if u]
        el.append({"@type": "ListItem", "name": last})
        for i, x in enumerate(el, 1):
            x["position"] = i
        return {"@type": "BreadcrumbList", "itemListElement": el}
    def items_ld(items):
        return [{"@type": "ListItem", "position": i, "url": BASE + n["url"], "name": n["title"]} for i, n in enumerate(items, 1)]
    def steps4(n):
        """공고 상세 '접수 진행' 막대 (2026-11-04 리디자인 3단계) — 일정에서 접수·발표 단계만 최대 4개, 오늘 기준 끝남/지금/다음."""
        t = TODAY.isoformat()
        ev = [x for x in (n.get("schedule") or []) if x.get("start") and re.search(r"접수|발표|순위", x.get("label", ""))
              and not re.search(r"사전청약|서류|견본|포기|배정", x.get("label", ""))]
        if len(ev) < 2:
            return []
        st = []
        for x in ev:
            end = x.get("end") or x["start"]
            st.append({"label": re.sub(r"\s*\(.*?\)", "", x["label"]).replace("당첨자·동호수 발표", "당첨자 발표").replace("당첨자(서류 제출 대상자) 발표", "당첨자 발표"),
                       "date": x["start"], "state": "done" if end < t else ("now" if x["start"] <= t else "next")})
        # 같은 이름이 이어지면(1순위 두 번 등) 하나로
        out = []
        for x in st:
            if out and out[-1]["label"] == x["label"]:
                if x["state"] == "now" or (out[-1]["state"] == "done" and x["state"] != "done"):
                    out[-1]["state"] = x["state"] if out[-1]["state"] != "now" else "now"
                continue
            out.append(x)
        if len(out) > 4:
            i = next((k for k, x in enumerate(out) if x["state"] != "done"), len(out))
            a = max(0, min(i - 1, len(out) - 4))
            out = out[a:a + 4]
        return out if len(out) >= 2 else []
    def days_to(iso):
        return (dt.date.fromisoformat(iso) - TODAY).days if iso else None
    e.globals.update(editor=EDITOR, alarm_levels=ALARM_LEVELS, AUTHOR_LD=AUTHOR_LD, AFFILIATE_OFF=AFFILIATE_OFF, HOTDEAL_OFF=HOTDEAL_OFF, NP_ADS=NP_ADS, steps4=steps4, days_to=days_to, HAS_GUIDES=bool(GUIDES.load()), RENTAL_EXPLAIN=RENTAL_EXPLAIN, BASE=BASE, IG=IG, THREADS=THREADS, KAKAO=KAKAO, BLOG=BLOG, YOUTUBE=YOUTUBE, COUPANG=COUPANG, COUPANG_NOTE=COUPANG_NOTE, GOODS_API=GOODS_API, ADSENSE=ADSENSE, GA=GA, STATUS=STATUS, KINDS=KINDS, crumb_ld=crumb_ld, items_ld=items_ld,
                     logo=Markup((SITE / "static/favicon.svg").read_text().replace('<svg xmlns="http://www.w3.org/2000/svg" ', '<svg class="mark" aria-hidden="true" focusable="false" ')))
    return e


PAGES = {}  # url → dict(title, desc, html)


# ── 검색어 허브용 표 (2026-11-02 SEO 전략 v2)
def mk_table(cap, head, rows, left=2, txt=False):
    """head: 열 이름들, rows: [[셀…]] — 첫 칸은 행 머리(th). 셀이 Markup이면 그대로, 문자열이면 escape."""
    def c(v):
        return v if isinstance(v, Markup) else html.escape(str(v))
    LS, LC = ' style="text-align:left"', ' class="l"'
    th = "".join(f'<th scope="col"{LS if i < left else ""}>{c(h)}</th>' for i, h in enumerate(head))
    body = "".join("<tr>" + "".join((f'<th scope="row">{c(v)}</th>' if i == 0 else f'<td{LC if i < left else ""}>{c(v)}</td>')
                                    for i, v in enumerate(r)) + "</tr>" for r in rows)
    return Markup(f'<div class="tbl ntbl{" txt" if txt else ""}"><table class="num"><caption>{c(cap)}</caption><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>')


def alink(n):
    return Markup(f'<a href="{n["url"]}">{html.escape(n["title"])}</a>')


def gap_won(v):
    """'약 12억9천만원 저렴(추정)' → 1,290,000,000 (정렬용)"""
    t = 0
    for num, unit in re.findall(r"(\d[\d,]*)\s*(억|천|백|만)", v or ""):
        t += int(num.replace(",", "")) * {"억": 10**8, "천": 10**7, "백": 10**6, "만": 10**4}[unit]
    return t


def comp_table(rows, cap):
    return mk_table(cap, ["단지", "지역", "접수 마감", "공급", "접수", "평균 경쟁률", "최고 경쟁률"],
                    [[alink(r["n"]), f"{r['n']['sido']} {r['n']['sigungu'] or ''}", tdate(r["n"]["rcpt"][1]), r["supply"], r["apply"], r["avg"], r["top"]] for r in rows])


def mu_sections(crow_mu):
    """줍줍 허브 본문 — 자격 요약(가이드 facts와 같은 근거) + 최근 경쟁률 (청약로그ON 무순위 허브 구성 참고)"""
    rule = mk_table("무순위(줍줍) 신청 자격 — 주택공급에 관한 규칙 2026.6.15 시행본 기준", ["항목", "내용", "근거"], [
        ["청약통장", "필요 없어요", "규칙 제26조 제5항 단서·제47조의3 (통장 요건 없음)"],
        ["주택 소유", "무주택세대구성원 (세대원 전원 무주택, 분양권·입주권도 주택으로 셈)", "제26조 제5항 단서 제1호 · 2025.6.10 시행"],
        ["거주지역", "시장·군수·구청장이 필요하면 추가 — 해당 지역 또는 광역권(수도권 등). 공고마다 달라요", "제26조 제5항 제2호"],
        ["뽑는 방법", "추첨 (가점·순위 없음)", "제19조 제5항"],
        ["당첨 뒤", "계약하지 않아도 당첨자로 관리돼 재당첨 제한이 붙을 수 있어요. 계약금은 며칠 안에", "공고문 확인"],
    ], left=3, txt=True)
    out = [{"h2": "무순위(줍줍) 청약 신청 자격", "small": "한눈에",
            "html": rule + Markup('<p class="tbl-more"><a href="/guide/mujeonwi/">무순위 청약 조건·신청 방법 총정리 →</a></p>')}]
    if crow_mu:
        out.append({"h2": "최근 줍줍 경쟁률", "small": f"{len(crow_mu[:10])}곳",
                    "html": comp_table(crow_mu[:10], f"최근 접수가 끝난 무순위·임의공급 {len(crow_mu[:10])}곳 — 청약홈 공식 경쟁률")
                    + Markup('<p class="tbl-more"><a href="/competition/">청약 경쟁률 전체 보기 →</a></p>')})
    return out


# ── 허브·홈의 고정 제목·설명 (2026-11-04 사용자 결정 — 네이버 웹마스터 가이드: 메인 title·description을 자주 바꾸거나
#    80자 넘게 길면 불이익. 날짜·곳 수 같은 매일 바뀌는 숫자는 본문에만 두고, 제목·설명은 브랜드 문구로 고정) ──
HOME_TITLE = "줍줍알람 - 놓치기 쉬운 청약 공고 알림"
HOME_DESC = "줍줍(무순위)부터 공공분양·임대까지, 청약 공고의 일정·분양가·자격을 공식 데이터로 쉽게 정리해요."
FIXED_META = {
    "/type/": ("유형별 청약 공고 — 줍줍·분양·임대", "무순위(줍줍), 민간분양, 공공분양, 신혼희망타운, 공공임대 공고를 유형별로 모아 접수 일정과 자격을 정리해요."),
    "/type/mujeonwi/": ("줍줍 일정·무순위 청약 공고 — 접수일·분양가", "청약통장 없이 추첨으로 뽑는 줍줍(무순위)·임의공급 공고를 모아 접수일, 분양가, 신청 자격을 정리해요."),
    "/type/private/": ("민간분양 청약 일정 — 아파트 분양 공고 모음", "민간 건설사 아파트 분양 공고의 접수일, 분양가, 가점·추첨 비율과 자격을 청약홈 공식 데이터로 정리해요."),
    "/type/public/": ("공공분양 청약 일정 — LH·SH·GH 분양 공고", "LH·SH·GH 공공분양과 토지임대부 공고의 접수일, 분양가, 소득·자산 기준을 공식 데이터로 정리해요."),
    "/type/newlywed/": ("신혼희망타운 청약 일정 — 공고 모음", "신혼부부·예비신혼부부·한부모가족 대상 신혼희망타운 공고의 접수일, 분양가, 소득·자산 기준을 정리해요."),
    "/type/rental/": ("행복주택·공공임대 모집 공고 — 보증금·월세·자격", "LH·SH·GH 행복주택, 국민임대, 매입임대, 전세임대 모집 공고의 보증금·월세와 신청 자격을 정리해요."),
    "/region/": ("지역별 청약 공고 — 서울·경기·인천", "서울·경기·인천 시군구별 청약 공고를 모아 접수 일정, 분양가, 자격을 한눈에 볼 수 있게 정리해요."),
    "/region/seoul/mujeonwi/": ("서울 줍줍·무순위 청약 — 공고 모음", "서울 무순위(줍줍)·임의공급 공고의 접수일, 분양가, 자격과 청약홈 공식 경쟁률을 한 페이지에 모았어요."),
    "/region/gyeonggi/dongtan/": ("동탄 청약 일정 — 아파트 분양·임대", "화성 동탄 일대 아파트 분양과 행복주택 공고의 접수일, 분양가, 보증금과 자격을 정리해요."),
    "/competition/": ("청약 경쟁률 — 청약홈 공식 경쟁률 모음", "최근 접수가 끝난 아파트 분양·무순위(줍줍) 단지의 청약홈 공식 경쟁률을 공급·접수 건수와 함께 정리해요."),
    "/mujeonwi-watch/": ("줍줍 나올 수 있는 단지 — 1순위 미달 주택형 모음", "청약홈 공식 경쟁률에서 1순위 미달이 난 최근 단지와 주택형, 계약 일정, 다시 올라온 무순위 공고를 모았어요."),
    "/lotto/": ("로또 청약 — 시세보다 싸게 나온 공고", "주변 실거래보다 분양가가 낮게 나온 청약 공고를 비교 단지, 거래 시점과 함께 모았어요."),
    "/cheongyak/": ("청약 한눈에 — 접수 중·예정 분양 공고 정리", "지금 접수 중이거나 곧 열리는 아파트 분양·줍줍 공고의 마감일, 최고 분양가, 공급 세대와 줍줍알람 판단을 매일 모아요."),
    "/schedule/this-week/": ("이번주 청약 일정 — 줍줍·아파트 분양 접수일", "이번 주와 다음 주에 접수하는 아파트 분양, 줍줍(무순위), 공공분양, 임대 공고를 날짜순으로 정리해요."),
}


def fixed_meta(url, html_text):
    """허브 주소면 (제목, 설명) 고정값, 아니면 None. 지역·월별 허브는 이름만 넣는 틀."""
    if url == "/":
        return HOME_TITLE, HOME_DESC
    if url in FIXED_META:
        t, d_ = FIXED_META[url]
        return f"{t} · 줍줍알람", d_
    m = re.fullmatch(r"/schedule/(\d{4})-(\d{2})/", url)
    if m:
        ym = f"{m.group(1)}년 {int(m.group(2))}월"
        return (f"{ym} 청약 일정 — 아파트 분양·줍줍·임대 · 줍줍알람",
                f"{ym}에 접수하는 아파트 분양, 줍줍(무순위), 임대 공고의 접수일과 분양가를 날짜순으로 정리해요.")
    m = re.fullmatch(r"/region/[a-z-]+/(?:[a-z-]+/)?", url)
    if m:
        h1 = re.search(r"<h1[^>]*>(.*?)</h1>", html_text, re.S)
        place = re.sub(r"<[^>]+>", " ", h1.group(1)) if h1 else ""
        place = re.split(r"\s*청약", html.unescape(re.sub(r"\s+", " ", place)).strip())[0].strip()
        if place:
            return (f"{place} 청약 일정 — 아파트 분양·줍줍 공고 · 줍줍알람",
                    f"{place} 아파트 분양, 줍줍(무순위), 공공분양, 임대 공고의 접수일과 분양가, 자격을 날짜순으로 정리해요.")
    return None


def _set_meta(h, title, desc):
    e = lambda x: html.escape(x, quote=True)
    h = re.sub(r"<title>.*?</title>", lambda _: f"<title>{e(title)}</title>", h, count=1, flags=re.S)
    h = re.sub(r'<meta name="description" content="[^"]*">', lambda _: f'<meta name="description" content="{e(desc)}">', h, count=1)
    h = re.sub(r'<meta property="og:title" content="[^"]*">', lambda _: f'<meta property="og:title" content="{e(title.replace(" · 줍줍알람", ""))}">', h, count=1)
    h = re.sub(r'<meta property="og:description" content="[^"]*">', lambda _: f'<meta property="og:description" content="{e(desc)}">', h, count=1)
    if '<meta name="description"' not in h:
        h = h.replace("</title>", f'</title>\n<meta name="description" content="{e(desc)}">\n<meta property="og:description" content="{e(desc)}">', 1)
    return h


# '(추정)' 꼬리표는 화면에 쓰지 않는다 (2026-11-22 사용자 결정 "(추정) 이런건 앞으로 뺌").
# 공고 JSON의 gap.verdict '…저렴(추정)'은 코드가 차익 문장을 알아보는 표지라 그대로 두고, 화면으로 나갈 때만 지운다.
_EST = [
    (re.compile(r"\s*<small>\s*\((?:줍줍알람\s*)?추정\)\s*</small>"), ""),
    (re.compile(r"\s*<small>\s*줍줍알람 추정\s*</small>"), ""),
    (re.compile(r"\((?:줍줍알람\s*)?추정,\s*"), "("),
    (re.compile(r"\s?\((?:줍줍알람\s*)?추정\)"), ""),
    (re.compile(r"\s?\(추정[ ·]?(?:비교|가정)\)"), ""),
    (re.compile(r"추정 비교\)"), "참고 비교)"),
]


def no_estimate(s):
    for rx, rep in _EST:
        s = rx.sub(rep, s)
    return s


THIN_HUB = re.compile(r"/(region|type|week|report|schedule)/")
# 2026-12-31 사용자 결정: 구글이 이미 색인한 마감 공고·지역 페이지는 얇은 페이지 규칙에 걸려도 검색에 남긴다 (광고 코드는 계속 뺌)
KEEP_INDEXED = set(json.loads((DATA / "keep_indexed.json").read_text(encoding="utf-8"))["urls"])


def main_text_len(html_text):
    """본문(<main>)의 글자 수 — 스크립트·스타일·SVG·태그·공백 제외 (얇은 허브 판정용)."""
    t = re.sub(r"(?is)<(script|style|noscript|svg)\b.*?</\1>", " ", html_text)
    m = re.search(r"(?is)<main\b[^>]*>(.*)</main>", t)
    t = re.sub(r"(?s)<[^>]+>", " ", m.group(1) if m else t)
    return len(re.sub(r"\s+", " ", html.unescape(t)).strip())


# 2026-12-27 SEO 점검: Cloudflare가 메일 주소를 /cdn-cgi/l/email-protection(404) 링크로 바꿔 모든 페이지에 깨진 내부 링크가 생겼음 → 바꾸지 않게 표시
_MAILTO = re.compile(r'<a\b[^>]*href="mailto:[^>]*>.*?</a>', re.S)
mail_off = lambda h: _MAILTO.sub(r"<!--email_off-->\g<0><!--/email_off-->", h)


def write(url, html_text, title, desc, kind, lastmod=None, index=True):
    html_text, title, desc = no_estimate(html_text), no_estimate(title), no_estimate(desc)
    fm = fixed_meta(url, html_text) if kind == "list" or url == "/" else None
    if fm:
        title, desc = fm
        html_text = _set_meta(html_text, title, desc)
    # 2026-12-11 사용자 요청(애드센스 재심사 계획 1단계 ④): 목록·허브(지역·유형·주간·월간·일정)는 본문 글이 1,500자 미만이면
    #   얇은 페이지로 보고 검색 제외(noindex·사이트맵 제외). 페이지는 그대로 열림. 글이 늘면 다음 빌드에서 자동으로 다시 색인.
    if index and THIN_HUB.match(url) and url != "/schedule/this-week/" and main_text_len(html_text) < 1500:
        index = False
    if url in KEEP_INDEXED:
        index = True
        html_text = html_text.replace('<meta name="robots" content="noindex">', '<meta name="robots" content="max-image-preview:large">', 1)
    if not index and 'content="noindex"' not in html_text:
        if 'name="robots"' in html_text:
            html_text = re.sub(r'<meta name="robots" content="[^"]*">', '<meta name="robots" content="noindex">', html_text, count=1)
        else:
            html_text = html_text.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n<meta name="robots" content="noindex">', 1)
    PAGES[url] = {"title": title, "desc": desc, "kind": kind, "lastmod": lastmod, "index": index, "html": html_text}
    p = PUB / url.lstrip("/") / "index.html" if url.endswith("/") else PUB / url.lstrip("/")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(nowrap_units(html_text))


# 2026-11-23 아이폰 점검: '84' / '㎡', '9,050' / '만원', '11.' / '23(월)'처럼 숫자와 단위·날짜가 줄 끝에서 갈라지던 것 →
# 본문 글자에서만 <span class="nw">(white-space:nowrap)로 묶음. head·script·style·svg·select·textarea 안과 태그 속성은 건드리지 않음
_NW_SKIP = re.compile(r"(<head\b.*?</head>|<script\b.*?</script>|<style\b.*?</style>|<svg\b.*?</svg>|<select\b.*?</select>|<textarea\b.*?</textarea>|<[^>]+>)", re.S | re.I)
_NW_TOKEN = re.compile(r"\d{4}\.\d{1,2}\.\d{1,2}\([월화수목금토일]\)|\d{1,2}\.\d{1,2}\([월화수목금토일]\)"
                       r"|\d[\d,.]*억(?:\s?\d[\d,]*만)?원?|\d[\d,.]*\s?(?:천만원|만원|원|㎡|%|세대|곳|건|호|명|점|평|년|개월|대 1)")


_NW_OK = {"p", "td", "th", "dd", "small", "b", "strong", "em", "i", "li", "span", "figcaption", "caption", "address", "summary"}
_NW_BAD_CLS = ("hm-tile", "hm-pill", "gfeat-k", "an-tag", "badge", "chip", "dz-k")
_VOID = {"br", "img", "input", "meta", "link", "hr", "source", "wbr", "col", "area", "base", "embed", "param", "track"}


def nowrap_units(html_text):
    html_text = fill(html_text)  # 편집 문장에 남은 {d:…}·{r:…} 날짜 표기를 마지막에 한 번 더 치환
    """바로 바깥 태그가 글이 흐르는 칸(문단·표 칸·목록 항목·강조 글자·class 없는 span 등)일 때만 묶음.
    제목(h1~h6)·링크(a)·div·dt·button처럼 가로 배치(flex·grid)로 짜일 수 있는 칸 안은 건드리지 않음 — 묶음이 따로 놓여 칸이 넘쳤음(2026-11-23)."""
    parts = _NW_SKIP.split(html_text)
    stack = []
    for i, part in enumerate(parts):
        if i % 2 == 1:   # 태그 또는 건너뛸 덩어리
            m = re.match(r"<(/?)([a-zA-Z][a-zA-Z0-9]*)([^>]*)>$", part)
            if not m:
                continue
            close, tag, attrs = m.group(1), m.group(2).lower(), m.group(3)
            if tag in _VOID or attrs.rstrip().endswith("/"):
                continue
            if close:
                while stack and stack.pop()[0] != tag:
                    pass
            else:
                cm = re.search(r'class="([^"]*)"', attrs)
                stack.append((tag, cm.group(1) if cm else ""))
            continue
        if not part or not any(ch.isdigit() for ch in part) or not stack:
            continue
        tag, cls = stack[-1]
        up = stack[-2][0] if len(stack) > 1 else ""
        ok = (tag in _NW_OK and not any(b in cls for b in _NW_BAD_CLS)) \
            or (tag in ("h1", "h3") and not cls) \
            or (tag == "a" and not cls and up in ("h1", "h3", "th", "td", "dd", "b", "strong"))   # 표 칸·제목 속 일반 링크 (목록·문단 속 링크는 flex로 짜인 곳이 있어 제외)
        if not ok:
            continue
        parts[i] = _NW_TOKEN.sub(lambda mm: f'<span class="nw">{mm.group(0)}</span>' if len(mm.group(0)) > 2 else mm.group(0), part)
    return mail_off("".join(parts))


def content_hash(n):
    skip = {"fetched_at", "has_notice_text"}
    keep = {k: v for k, v in n.items() if k not in skip}
    return hashlib.sha1(json.dumps(keep, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:16]


def card(n):
    return n  # 템플릿 매크로가 그대로 씀


# 줍줍알람 판단 (2026-12-11 사용자 결정 — 공고 페이지 맨 위, 작성자 '줍줍알람 편집팀 최수빈')
# site/data/verdicts.json {key: {level 1~5, head, reasons[], made}} · 단계 뜻은 /about/#alarm
EDITOR = {"name": "최수빈", "team": "줍줍알람 편집팀", "url": "/editor/"}
ALARM_LEVELS = {5: "먼저 챙겨 볼 공고", 4: "조건 맞으면 챙겨 볼 공고", 3: "일부에게 맞는 공고",
                2: "꼼꼼히 따져 볼 공고", 1: "대부분 넘겨도 되는 공고"}
# 2026-12-25: 글은 AI가 쓰고 AI가 검수하므로(/editor/ 설명) 글쓴이를 개인이 아니라 편집팀으로 표시
AUTHOR_LD = {"@type": "Organization", "name": EDITOR["team"], "url": BASE + EDITOR["url"],
             "parentOrganization": {"@type": "Organization", "name": "줍줍알람", "url": BASE + "/"}}


def main():
    global TODAY, DATA_FETCHED
    ap = argparse.ArgumentParser()
    ap.add_argument("--today")
    ap.add_argument("--no-state", action="store_true", help="state.json을 고치지 않음 (미리보기용)")
    a = ap.parse_args()
    now = dt.datetime.now(KST)
    TODAY = dt.date.fromisoformat(a.today) if a.today else now.date()
    DATA_FETCHED = json.loads((DATA / "applyhome.json").read_text()).get("fetched_at", "")

    items, regions, state = load()
    problems = []
    notices = []
    for e, row in items:
        n = build_notice(e, row, regions, problems)
        if n:
            notices.append(n)
    byk = {n["key"]: n for n in notices}
    vf_ = DATA / "verdicts.json"
    VERDICTS = {k: v for k, v in json.loads(vf_.read_text()).items() if not k.startswith("_")} if vf_.exists() else {}
    # 당첨 가점 (2026-11-20) — site/tools/scores.py 가 받은 site/data/scores.json. 없으면 아무것도 안 나옴
    sp_ = DATA / "scores.json"
    SCORES = json.loads(sp_.read_text()) if sp_.exists() else {}
    for n in notices:
        rows_ = (SCORES.get(n["key"]) or {}).get("rows") or []
        if rows_:
            by_t = {}
            for r in rows_:
                by_t.setdefault(r.get("type") or "-", []).append(r)
            n["scores"] = [{"type": REPORT._tname(t) + "타입", "rows": v} for t, v in by_t.items()]
            loc = [r["min"] for r in rows_ if r.get("min") and "기타" not in (r.get("area") or "")] or [r["min"] for r in rows_ if r.get("min")]
            n["score_min"] = (min(loc), max(loc)) if loc else None
    # 공고 전 페이지에 공고가 나오면: 페이지는 그대로 두고(검색 순위 유지) 새 공고로 안내 + 예상 vs 실제 비교
    for n in notices:
        t = byk.get(n.get("moved_to") or "")
        if n.get("is_pre") and t:
            n["moved"] = t
            t["pre_page"] = n

    # 상태·지문·공개일
    for n in notices:
        n["status"] = status_of(n)
        n["dday"] = dday(n)
        # np_tl·nearby.reading은 화면용 파생값(2026-11-23 신문형) — 넣으면 디자인만 바꿔도 모든 공고 수정일이 바뀜
        h = content_hash({k: v for k, v in n.items() if k not in ("status", "dday", "moved", "pre_page", "np_tl", "nearby")}
                         | ({"nearby": {k: v for k, v in n["nearby"].items() if k != "reading"} if n["nearby"] else n["nearby"]} if "nearby" in n else {})
                         | {"_moved": (n.get("moved") or {}).get("key"), "_pre": (n.get("pre_page") or {}).get("key")}
                         | ({"_vd": VERDICTS[n["key"]]} if n["key"] in VERDICTS else {}))  # 판단이 붙거나 바뀌면 최종 수정일도
        st = state.get(n["key"], {})
        if st.get("hash") != h:
            st["modified"] = now.isoformat(timespec="seconds")
            st["hash"] = h
        st.setdefault("published", now.isoformat(timespec="seconds"))
        state[n["key"]] = st
        n["published"], n["modified"] = st["published"], st["modified"]

    for n in notices:
        if n.get("decide"):
            n["dz"] = make_decide(n, notices)

    # 출력 폴더 정리 (이미지는 남겨 재사용)
    PUB.mkdir(exist_ok=True)
    for p in PUB.iterdir():
        if p.name == "apt":
            continue
        shutil.rmtree(p) if p.is_dir() else p.unlink()
    css_hash = np_hash = None
    for f in (SITE / "static").iterdir():
        if f.is_dir():
            shutil.copytree(f, PUB / f.name)
            continue
        if f.name == "style.css":
            css_hash = hashlib.sha1(f.read_bytes()).hexdigest()[:8]
            shutil.copy2(f, PUB / f"style.{css_hash}.css")
        elif f.name == "np.css":   # 2026-11-23 신문형 리디자인 (칼럼·공고 상세만 — style.css 뒤에 얹음)
            np_hash = hashlib.sha1(f.read_bytes()).hexdigest()[:8]
            shutil.copy2(f, PUB / f"np.{np_hash}.css")
        else:
            shutil.copy2(f, PUB / f.name)
    og_default(PUB / "og-default.jpg")

    E = env()
    order = {"open": 0, "upcoming": 1, "pre": 2, "waiting": 3, "announced": 4, "released": 5}

    def sort_key(n):
        # 접수 중은 마감 빠른 순(2026-11-09 사용자 지적 — 예전엔 시작일 순이라 2월에 연 수시모집 D-55가 맨 위), 예정은 시작 빠른 순
        if n["status"] == "open":
            k = n["rcpt"][1] or n["rcpt"][0]
        elif n["status"] == "upcoming":
            k = n["rcpt"][0]
        else:
            k = "~" + n["announce"]
        return (order[n["status"]], k, n["title"])

    def sorted_n(lst):
        lst = sorted(lst, key=sort_key)
        ann = [n for n in lst if n["status"] == "announced"]
        ann.sort(key=lambda n: n["announce"], reverse=True)
        return [n for n in lst if n["status"] != "announced"] + ann

    common = dict(today=TODAY, built=now, css=f"/style.{css_hash}.css", css_np=f"/np.{np_hash}.css" if np_hash else None,
                  np_date=f"{TODAY.year}년 {TODAY.month}월 {TODAY.day}일 {DOW[TODAY.weekday()]}요일",
                  np_open=sum(1 for n in notices if n["status"] == "open"), kinds_used=sorted({n["kind"] for n in notices}, key=list(KINDS).index))

    # 지역 목록 구성
    sido_map = {}
    for n in notices:
        for sd in ([n["sido"]] + [x for x in n.get("house_sidos", []) if x != n["sido"]]):
            sido_map.setdefault(sd, []).append(n)
    sgg_pages = {}
    for n in notices:
        if n["sgg_slug"]:
            sgg_pages.setdefault((n["sido"], n["sigungu"]), []).append(n)
    sgg_pages = {k: v for k, v in sgg_pages.items() if len(v) >= 3}

    AFTER_LINKS = AFTER.links()   # 공고번호 → /after/ (2026-12-25)
    def crumb_for(n):
        c = [("홈", "/"), (n["sido"], f"/region/{n['sido_slug']}/")]
        if n["sigungu"]:
            u = f"/region/{n['sido_slug']}/{n['sgg_slug']}/" if (n["sido"], n["sigungu"]) in sgg_pages else None
            c.append((n["sigungu"], u))
        return c

    # ── 공고 페이지
    apt_tpl = E.get_template("apt.html")
    gmeta = GUIDES.load()

    def guide_for(n):
        for g in gmeta:
            if n["kind"] in (g.get("notice_kinds") or []):
                mt = g.get("notice_match") or []
                if not mt or any(w in n["title"] + (n.get("kind_label") or "") + (n.get("rental_type") or "") for w in mt):
                    return {"url": f"/guide/{g['slug']}/", "h1": g["h1"]}
        return None

    # 공고 상세 '신청 전에 읽어볼 가이드' (사용자 요청 2026-10-29) — 이름이 맞는 칼럼(notice_match) → 공고 유형별 기본 칼럼 순, 있는 글만 최대 3편
    KIND_GUIDES = {
        "mujeonwi": ["mujeonwi", "homeless-criteria", "after-winning-money", "dsr-ltv-dti"],
        "private": ["cheongyak-gajeom", "first-priority", "dsr-ltv-dti", "after-winning-money"],
        "public": ["homeless-criteria", "didimdol-bogeumjari", "cheongyak-gajeom", "newborn-loan"],
        "newlywed": ["newlywed", "newborn-loan", "didimdol-bogeumjari", "homeless-criteria"],
        "rental": ["lh-rental-types", "homeless-criteria", "youth-jeonse-loan"],  # 행복주택·청년·국민임대·매입임대 칼럼은 notice_match로 붙음
    }
    gby = {g["slug"]: g for g in gmeta}

    def guides_for(n):
        text = n["title"] + (n.get("kind_label") or "") + (n.get("rental_type") or "") + " ".join(n.get("aliases") or []) + (n.get("sigungu") or "")
        picks = [g["slug"] for g in gmeta if g.get("notice_match") and (not g.get("notice_kinds") or n["kind"] in g["notice_kinds"])
                 and any(w in text for w in g["notice_match"])]
        picks += [s for s in KIND_GUIDES.get(n["kind"], []) if s in gby]
        out, seen = [], set()
        for s in picks:
            if s in seen:
                continue
            seen.add(s)
            g = gby[s]
            out.append({"url": f"/guide/{s}/", "h1": g["h1"], "category": g.get("category", ""), "read_min": GUIDES.read_min(g)})
        return out[:4]

    # 마감 공고 '청약 결과' 요약 (2026-11-20 사용자 요청 — 마감 뒤에도 쓸모 있는 페이지로). 숫자로만 쓴다
    by_cx = {}
    for x in notices:
        if x.get("complex"):
            by_cx.setdefault(re.sub(r"\s+", "", x["complex"]), []).append(x)
    for n in notices:
        if n["status"] not in ("waiting", "announced") or n.get("is_pre"):
            continue
        av = REPORT._avg(n) if n.get("comp") else None
        rt = REPORT._rates(n) if n.get("comp") else []
        ud = REPORT._under(n) if n.get("comp") else 0
        later = [x for x in by_cx.get(re.sub(r"\s+", "", n.get("complex") or "-"), [])
                 if x is not n and x["kind"] == "mujeonwi" and (x["rcpt"][0] or "") > (n["rcpt"][1] or n["rcpt"][0] or "")]
        if av is None and not n.get("score_min") and not later:
            continue
        sent = []
        if av is not None:
            sm = re.search(r"([\d,]+)세대에\s*([\d,]+)", (n["comp"] or {}).get("short") or "")
            sent.append((f"공급 {sm.group(1)}세대에 {sm.group(2)}건이 접수돼 " if sm else "") + f"평균 {REPORT._f(av)}대 1이었어요.")
            if rt and max(rt) != av:
                sent.append(f"가장 높은 주택형은 {REPORT._f(max(rt))}대 1이에요.")
            if ud:
                sent.append(f"미달 난 주택형 칸이 {ud}개 있어요.")
        if n.get("score_min"):
            lo, hi = n["score_min"]
            sent.append(f"해당지역 최저 당첨 가점은 {int(round(lo))}" + (f"~{int(round(hi))}" if round(hi) != round(lo) else "") + "점이에요.")
        n["result"] = {"text": " ".join(sent), "avg": av, "top": max(rt) if rt else None, "under": ud,
                       "score": n.get("score_min"), "later": sorted(later, key=lambda x: x["rcpt"][0])[:3]}
        # 2026-11-22 애드센스 '독창적인 콘텐츠 부족' 대응 (사용자 결정): 결과를 우리 데이터와 견줘 마감 페이지만의 내용으로
        r_ = n["result"]
        # ① 미달 난 주택형 — 이 타입이 무순위로 다시 나올 수 있다
        r_["under_types"] = list(dict.fromkeys(REPORT._tname(row["name"].split()[0]) for row in (n.get("comp") or {}).get("rows", []) if "△" in row["rate"]))
        # ② 같은 시·도에서 비슷한 때(접수 마감 앞뒤 120일) 결과가 나온 공고와 견주기
        r_["peers"] = None
        if av is not None:
            end_ = dt.date.fromisoformat(n["rcpt"][1] or n["rcpt"][0])
            peers = []
            for x in notices:
                if x.get("is_pre") or not x.get("comp") or x["sido"] != n["sido"] or not (x["rcpt"][1] or x["rcpt"][0]):
                    continue
                xa = REPORT._avg(x)
                if xa is None or abs((dt.date.fromisoformat(x["rcpt"][1] or x["rcpt"][0]) - end_).days) > 120:
                    continue
                peers.append((xa, x))
            if len(peers) >= 4:
                vals = sorted(v for v, _ in peers)
                med = vals[len(vals) // 2] if len(vals) % 2 else (vals[len(vals) // 2 - 1] + vals[len(vals) // 2]) / 2
                rank = 1 + sum(1 for v, _ in peers if v > av)
                under_n = sum(1 for v, _ in peers if v < 1)
                same_k = sorted(v for v, x in peers if x["kind"] == n["kind"])
                r_["peers"] = {"n": len(peers), "med": med, "rank": rank, "under": under_n}
                ps = (f"같은 기간 {n['sido']}에서 경쟁률이 나온 공고 {len(peers)}곳의 평균 경쟁률 가운데값은 {REPORT._f(round(med, 1))}대 1이고, "
                      f"이 공고는 그중 {rank}번째로 높았어요.")
                if under_n:
                    ps += f" {len(peers)}곳 가운데 {under_n}곳은 미달이었어요."
                if len(same_k) >= 3 and len(same_k) < len(peers):
                    km = same_k[len(same_k) // 2]
                    ps += f" {n['kind_label']}만 보면 {len(same_k)}곳 가운데값이 {REPORT._f(round(km, 1))}대 1이에요."
                r_["peer_text"] = ps
        # ③ 접수 전 줍줍알람 판단 (3초 판단 카드) — 결과와 나란히. 판단은 바꾸지 않고 그대로 남긴다
        sig_w = {"g": "좋음", "y": "보통", "r": "주의"}
        r_["before"] = [{"k": c["k"], "sig": c["sig"], "w": sig_w.get(c["sig"], "확인 중"), "head": c["head"]}
                        for c in (n.get("dz") or {}).get("cards", []) if c.get("head")]

    # 단지 공고 이력 (2026-11-22 사용자 결정 — 1순위 → 무순위 n차 → 임의공급까지 한 단지의 공고를 한 표로. 다른 데서 못 보는 우리 데이터)
    for cx, grp in by_cx.items():
        if len(grp) < 2:
            continue
        grp = sorted(grp, key=lambda x: (x["rcpt"][0] or x.get("announce") or "9", x["title"]))
        rows_ = []
        for x in grp:
            m_ = re.search(r"(\d+)\s*차", x["title"])
            lab = "공고 전 (보도)" if x.get("is_pre") else (x["kind_label"] + (f" {m_.group(1)}차" if m_ else ""))
            xa = REPORT._avg(x) if x.get("comp") else None
            rows_.append({"n": x, "label": lab, "when": x["rcpt"][0], "when2": x["rcpt"][1],
                          "units": f"{x['units']:,}{x.get('unit_word') or '세대'}" if x.get("units") else "",
                          "price": (won(x["max_price"]) if x.get("max_price") and not x.get("is_pre") else (x.get("price_text") or "") if x.get("is_pre") else ""),
                          "avg": (REPORT._f(xa) + "대 1") if xa is not None else ("" if x["status"] in ("open", "upcoming", "pre") or x.get("is_pre") else "청약홈 경쟁률 없음"),
                          "under": xa is not None and xa < 1})
        real = [r for r in rows_ if not r["n"].get("is_pre") and r["n"].get("max_price")]
        sent = [f"이 단지는 줍줍알람에 공고가 {len(rows_)}번 올라왔어요."]
        if len(real) >= 2 and real[0]["n"]["max_price"] != real[-1]["n"]["max_price"]:
            a_, b_ = real[0]["n"], real[-1]["n"]
            dlt = b_["max_price"] - a_["max_price"]
            if abs(dlt) >= 10**6:
                sent.append(f"공고에 나온 최고 분양가는 {d(a_['rcpt'][0])} {won(a_['max_price'])}에서 {d(b_['rcpt'][0])} {won(b_['max_price'])}으로 "
                            f"{won(abs(dlt))} {'올랐' if dlt > 0 else '내렸'}어요(공고마다 나온 주택형이 달라 최고가 타입이 다를 수 있어요).")
        und = [r for r in rows_ if r["under"]]
        if und:
            sent.append(f"{', '.join(r['label'] for r in und)} 때 평균 경쟁률이 1대 1에 못 미쳤어요 — 남은 물량은 보통 무순위·임의공급으로 다시 나와요.")
        for x in grp:
            x["history"] = {"rows": [dict(r, cur=r["n"] is x) for r in rows_], "text": " ".join(sent)}

    # 2026-12-11 사용자 요청(사진 없는 공고 보강): 사진은 공고 key별(photos/site/<key>/)이라 같은 단지의 새 차수 공고엔 안 따라옴.
    # 대표 사진이 없는 공고는 같은 단지(complex 같음) 다른 공고의 대표 사진을 출처 문구 그대로 빌려 쓴다. 평면도·배치도는 차수마다 다를 수 있어 안 빌림.
    for n in notices:
        site_assets(n)
        sheet_assets(n)
    for n in notices:
        if n.get("photo") or not n.get("complex"):
            continue
        sib = [x for x in by_cx.get(re.sub(r"\s+", "", n["complex"]), []) if x is not n and x.get("photo") and (REPO / x["photo"]["image"]).exists()]
        if sib:
            src = max(sib, key=lambda x: x["rcpt"][0] or x.get("announce") or "")
            n["photo"] = dict(src["photo"], alt=f"{n.get('complex') or n['title']} {'조감도' if '조감도' in src['photo'].get('credit', '') else '사진'}")
            n["_photo_from"] = src["key"]
    for n in notices:
        n["imgs"] = notice_images(n)
        same = [x for x in notices if x is not n and x["sido"] == n["sido"] and x["status"] in ("open", "upcoming")]
        same_kind = [x for x in notices if x is not n and x["kind"] == n["kind"] and x not in same and x["status"] in ("open", "upcoming")]
        extra = [byk[k] for k in n.get("related_extra", []) if k in byk]
        rel = extra + [x for x in sorted_n(same) + sorted_n(same_kind) if x not in extra]
        n["related"] = rel[:4]
        n["related_title"] = f"{n['sido']}에서 곧 접수하는 공고" if same else "함께 볼 공고"
        # 첫 문단: 검색자가 찾는 답(세대·접수·가격·발표)을 먼저 한 문장으로 (2026-11-03 리디자인 v2 — SEO 우선)
        n["lead"] = lead_of(n)
        # '이 공고로 계산해 보기' 칩 (2026-11-20 사용자 요청) — 최고 분양가 타입의 값을 계산기 주소로 넘김
        if n.get("max_price") and not n["is_rental"] and not n["is_pre"]:
            ex_ = TOOLS_PAGES._excl(n.get("max_type") or "", n.get("areas"))
            f_ = ((n.get("decide") or {}).get("funds") or {})
            dp_ = sum(p for l, _, p in f_.get("steps", []) if "계약" in l)
            md_ = sum(p for l, _, p in f_.get("steps", []) if "중도" in l)
            q_ = f"price={n['max_price'] // 10000}" + (f"&area={ex_:g}" if ex_ else "")
            qp_ = f"price={n['max_price'] // 10000}" + (f"&dep={dp_}&mid={md_}" if dp_ and dp_ + md_ <= 100 else "")
            n["calc"] = {"type": n.get("max_type") or "", "won": won(n["max_price"]), "links": [
                ("취득세", f"/tools/acquisition-tax/?{q_}"), ("분양 대금 일정", f"/tools/payment-plan/?{qp_}"),
                ("주담대 한도", f"/tools/loan-limit/?price={n['max_price'] // 10000}"), ("평당가", f"/tools/price-per-pyeong/?{q_}")]}
            if n["kind"] in ("public", "newlywed", "private"):
                n["calc"]["links"].append(("특공 소득 기준", "/tools/special-supply-income/"))
        # 한마디: 결론 한 문장 + 나머지는 '왜 그런지 보기'로 접음 (2026-11-03 사용자 결정 — 읽기 쉬운 구조)
        tk = (n.get("take") or "").strip()
        m_ = re.search(r"(?<=[.!?])\s+", tk)
        n["take_head"], n["take_rest"] = (tk[:m_.start()], tk[m_.end():]) if m_ and m_.start() >= 20 else (tk, "")
        vd_ = VERDICTS.get(n["key"])
        if vd_ and not n.get("moved") and vd_.get("level") in ALARM_LEVELS:
            n["vd"] = {**vd_, "label": ALARM_LEVELS[vd_["level"]]}
        # 첫 화면 '다음 할 일' (2026-11-03 사용자 결정 — 접수 끝난 공고로 들어온 사람을 지금 넣을 수 있는 공고로)
        n["next_alts"] = []
        if n["status"] in ("waiting", "announced"):
            for x in rel[:2]:
                if x["status"] == "open":
                    tag = "오늘 마감" if x["rcpt"][1] == TODAY.isoformat() else f"마감 {d(x['rcpt'][1])}"
                else:
                    tag = f"D-{dday(x)}"
                n["next_alts"].append({"url": x["url"], "title": x["title"], "tag": tag})
        st = n["status"]
        typ = n["kind_label"]
        seo = seo_of(n)
        n["h2"] = brand_h2(n, kw_h2(n, seo))
        if n.get("moved"):
            title = f"{n['title']} 예상 vs 실제 분양가 — 공고 전 전망 정리 · 줍줍알람"
            n["h1_base"], n["h1_kw"] = n["title"], "예상 vs 실제 분양가"
        elif n["is_pre"]:
            title = kw_title(n, seo, None, ("분양 일정", "예상 분양가"))
        elif n["is_rental"]:
            title = kw_title(n, seo, None, ("전세금", "자격") if n.get("jeonse") else ("보증금", "월세", "자격"))
        elif st == "announced" or (st == "waiting" and n["comp"]):
            title = kw_title(n, seo, "경쟁률", ("당첨자 발표",))
        else:
            title = kw_title(n, seo, None, ("분양가", "청약 일정"))
        rc = drange(*n["rcpt"])
        rs = n.get("rent_summary") or {}
        if n.get("moved"):
            m = n["moved"]
            desc = f"공고 전 예상 {n.get('price_short') or n['price_text']} → 실제 최고 {won(m['max_price']) if m.get('max_price') else '공고문 확인'}. 보도로 알려진 전망과 실제 입주자모집공고를 비교하고, 확정 일정·분양가 페이지로 안내해요."
        elif n["is_pre"]:
            desc = f"{n['units']:,}세대 · 예상 분양가 {n['price_text']} · 청약 접수 {d(n['rcpt'][0])} 전망(보도 기준). 공고 전 단지의 일정·분양가 전망·시세 비교를 정리. 공고가 나오면 공식 값으로 바꿔요."
        elif n["is_rental"] and n["houses"]:
            rr = n.get("rent_range") or {}
            cond = n.get("rent_level") or ""
            if rr.get("deposit"):
                cond += f" · 보증금 {money(rr['deposit'][0])[:-1]}~{money(rr['deposit'][1])} · 월 {money(rr['monthly'][0])[:-1]}~{money(rr['monthly'][1])}"
            sgs = "·".join(g for g, _ in n["house_groups"][:4])
            desc = f"{n['units']}호({sgs}) · {cond} · 접수 {rc} {n.get('receipt_note') or ''}. 주택 목록·면적·자격·신청 방법을 한 번에."
        elif n["is_rental"]:
            cond = (f"보증금 {money(rs['deposit'])}" + (f" · 월 {money(rs['monthly'])}" if rs.get("monthly") else "")) if rs.get("deposit") else f"주택형 {len(n['rent_models'])}개"
            ucnt = f" · {n['units']:,}{n['unit_word']}" if n["units"] else ""
            desc = f"접수 {rc} · {cond}{ucnt} · {n.get('target') or n['kind_label']}. 신청 자격·일정과 공식 공고 링크를 한 번에."
        elif n["comp"] and n["comp"]["rows"]:
            best = max(n["comp"]["rows"], key=lambda r: r["apply"] / max(r["supply"], 1))
            desc = f"{n['comp']['summary'] or ''} · 당첨자 발표 {d(n['announce'])} · {n['price_label']} {won(n['max_price'])}. 일정·분양가·자격과 공식 공고 링크를 한 번에."
        else:
            desc = f"접수 {rc} · {n['max_type']} {n['price_label']} {won(n['max_price'])} · {n['units']:,}세대 · {typ}. 일정·분양가·자격과 공식 공고 링크를 한 번에."
        if seo and seo["words"] and not n.get("moved"):
            tail = "·".join(seo["words"][:3])
            desc = re.sub(r"(일정·분양가·자격과 공식 공고 링크를 한 번에|신청 자격·일정과 공식 공고 링크를 한 번에|주택 목록·면적·자격·신청 방법을 한 번에)\.$",
                          f"{n.get('complex') or n['title']} {tail}까지 공식 공고 기준으로 정리.", desc)
        # 2026-12-25: 어느 공고나 같은 꼬리말 대신 그 공고 분석의 결론을 검색 설명에
        h_ = ((n.get("analysis") or {}).get("h") or "").strip()
        if h_ and not n.get("moved"):
            desc = re.sub(r"(?<=\. )[^.]*(?:한 번에|기준으로 정리)\.$", "", desc).strip() + f" {h_}."
        n["page_title"], n["desc"] = title, desc
        gl = guides_for(n)  # 가장 맞는 칼럼은 신청 자격 아래 '처음이라면' 링크, 나머지는 FAQ 뒤 가이드 섹션
        n["guide_link"] = gl[0] if gl else guide_for(n)
        n["guides"] = gl[1:4]
        n["crumb"] = crumb_for(n)
        # 2026-11-22 (서치콘솔 '크롤링됨 - 현재 색인 생성되지 않음' 153곳 · 사용자 결정): 당첨자 발표까지 끝났는데 결과·분석·공고 이력이
        #   하나도 없는 공고는 청약홈 요약만 남은 얇은 페이지 → 검색 제외(noindex·사이트맵 제외). 페이지는 그대로 열림.
        #   결과(경쟁률·가점)가 들어오면 다음 빌드에서 자동으로 다시 색인 대상.
        # 2026-12-11 사용자 요청(애드센스 재심사 계획 1단계 ③): 발표 대기·완료 공고는 '줍줍알람 분석'이나 공고 이력이 없으면
        #   결과가 있어도 검색 제외. 색인되는 공고를 이 사이트만의 분석이 있는 곳 중심으로 좁힘. 페이지·공고 파일은 그대로.
        thin_apt = (n["status"] in ("waiting", "announced") and not n.get("is_pre") and not n.get("moved")
                    and not n.get("analysis") and not n.get("history"))
        # 2026-12-11 사용자 결정(서치콘솔 '크롤링됨 - 색인 안 됨' 163쪽, "같이 올려"): 당첨자 발표까지 끝난 공고는 분석이 있어도
        #   공고 이력·줍줍알람 판단이 없으면 검색 제외(noindex·사이트맵 제외). 페이지·분석 글은 그대로 열림.
        if (n["status"] == "announced" and not n.get("moved") and not n.get("history") and not n.get("vd")):
            thin_apt = True
        # 2026-12-25 사용자 승인: 접수가 끝났는데(발표 대기·완료) '줍줍알람 분석'이 없는 공고는 공고 이력이 있어도 검색 제외.
        #   분석을 채우면 다음 빌드에서 자동으로 다시 색인 대상. 공고 전 페이지(pre·moved)는 그대로.
        if n["status"] in ("waiting", "announced") and not n.get("is_pre") and not n.get("moved") and not n.get("analysis"):
            thin_apt = True
        if n["url"] in KEEP_INDEXED:
            thin_apt = False
        n["noindex"] = thin_apt
        n["after_url"] = AFTER_LINKS.get(n["key"])
        h = apt_tpl.render(n=n, **common, page_url=n["url"], title=title, desc=desc, og=n["imgs"]["og"], noindex=thin_apt)
        if n["status"] in ("open", "upcoming"):
            h = reorder(h)
        h = chipnav(h, n)
        write(n["url"], h, title, desc, "apt", n["modified"], index=not thin_apt)

    # ── 목록 공통
    list_tpl = E.get_template("list.html")

    def hub_lead(groups_, order_):
        """허브 첫 문단: 오늘 기준 묶음별 접수 중·예정 수 (2026-11-04 허브 보강 — 구글이 먼저 읽은 허브가 목록뿐이라 부실)."""
        act = [(k, len([x for x in groups_[k] if x["status"] in ("open", "upcoming")])) for k in order_ if k in groups_]
        tot = sum(len(groups_[k]) for k in order_ if k in groups_)
        live_ = sum(a for _, a in act)
        parts = ", ".join(f"{k} {a}곳" for k, a in act if a)
        return (f"{d(TODAY.isoformat())} 기준 청약 공고 {tot}곳 중 지금 접수 중이거나 곧 접수하는 공고는 {live_}곳이에요"
                + (f" ({parts})" if parts else "") + ". 묶음마다 마감이 가까운 공고부터 3곳씩 보여드려요.")

    def hub_desc(prefix, groups_, order_):
        act = [(k, len([x for x in groups_[k] if x["status"] in ("open", "upcoming")])) for k in order_ if k in groups_]
        return (f"{d(TODAY.isoformat())} 기준 {prefix} 청약 공고 모음 — 접수 중·예정 "
                + ", ".join(f"{k} {a}곳" for k, a in act) + ". 접수일·분양가·자격을 공식 데이터로 정리.")

    def list_page(url, h1, title, desc, groups, intro=None, crumb=None, links=None, kind="list", empty=None, tbl_label=None, og_t=None,
                  sections=None, h1_kw=None, tbl=True, **extra):
        all_n = [x for _, g in groups for x in g]
        lm = max([x["modified"] for x in all_n], default=now.isoformat(timespec="seconds"))
        # '한눈에 보기' 표 — 접수 중·예정만 최대 12곳 (2026-11-02 SEO 기획안 개선안 1)
        live = tsort({x["key"]: x for x in all_n if x["status"] in ("open", "upcoming")}.values())
        tbl = live[:12] if tbl else []
        cap = (f"{tbl_label or h1} 접수 중·예정 {len(live)}곳" + (f" 중 {len(tbl)}곳" if len(live) > len(tbl) else "")
               + f" — {d(TODAY.isoformat())} 기준 · 청약홈·LH·마이홈 공식 데이터")
        # 2026-11-13 애드센스 '가치가 별로 없는 콘텐츠' 대응: ① 목록 요약 문단(숫자로 만든 이 페이지만의 정리)
        # ② 공고가 3곳 미만인 얇은 목록(지난달·먼 달·공고 적은 지역)은 검색 노출 제외(noindex·사이트맵 제외)
        summary = list_summary(all_n, live)
        # ③ 2026-11-16 (구글 노출 0 점검 · 사용자 결정): 시군구 목록·월별 일정은 공고 6곳 미만이면 글 1,500자도 안 되는
        #    얇은 페이지라 함께 검색 제외 (페이지는 그대로 열림 — 사람·내부 링크용)
        nkeys = len({x["key"] for x in all_n})
        small = re.fullmatch(r"/region/[^/]+/[^/]+/|/schedule/\d{4}-\d{2}/", url) is not None
        thin = (nkeys < 3 or (small and nkeys < 6)) and url not in ("/schedule/this-week/",)
        h = list_tpl.render(h1=h1, groups=groups, intro=intro, crumb=crumb or [("홈", "/")], links=links, empty=empty,
                            page_url=url, title=title, desc=desc, og=og_hub(url, *og_t, all_n) if og_t else "/og-default.jpg",
                            items=all_n, tbl=tbl, tbl_cap=cap, sections=sections or [], h1_kw=h1_kw, summary=summary,
                            noindex=thin, **extra, **common)
        write(url, h, title, desc, kind, lm, index=not thin)

    def list_summary(all_n, live):
        if not live:
            return ""
        out = [f"{d(TODAY.isoformat())} 기준 접수 중·예정인 공고는 {len(live)}곳이에요."]
        sg = {}
        for x in live:
            k = f"{x.get('sido', '')} {x.get('sigungu', '')}".strip()
            sg[k] = sg.get(k, 0) + 1
        top = sorted(sg.items(), key=lambda t: -t[1])[:3]
        if len(sg) > 1:
            out.append("많은 곳은 " + ", ".join(f"{k} {v}곳" for k, v in top) + "이에요.")
        nxt = sorted((x for x in live if x["status"] == "upcoming" and x.get("rcpt") and x["rcpt"][0]), key=lambda x: x["rcpt"][0])
        if nxt:
            out.append(f"가장 먼저 접수를 시작하는 곳은 {nxt[0].get('complex') or nxt[0]['title']}({d(nxt[0]['rcpt'][0])})이에요.")
        ends = sorted((x for x in live if x["status"] == "open" and x.get("rcpt") and x["rcpt"][-1]), key=lambda x: x["rcpt"][-1])
        if ends:
            out.append(f"마감이 가장 가까운 곳은 {ends[0].get('complex') or ends[0]['title']}({d(ends[0]['rcpt'][-1])})예요.")
        ps = sorted(x["max_price"] for x in live if x.get("max_price") and not x.get("is_rental"))
        if len(ps) >= 2:
            out.append(f"분양 공고의 최고 분양가는 {won(ps[0])}부터 {won(ps[-1])}까지예요.")
        lots = [x for x in live if (x.get("gap") or {}).get("verdict", "").endswith("저렴(추정)")]
        if lots:
            out.append(f"주변 실거래보다 싸게 나온 곳은 {len(lots)}곳이에요.")
        return " ".join(out)

    def tsort(lst):
        """표 순서: 접수 중은 마감 빠른 순(수시모집처럼 오래 열린 건 뒤로), 그다음 접수 예정은 시작 빠른 순."""
        return sorted(lst, key=lambda x: (0, x["rcpt"][1] or x["rcpt"][0], x["title"]) if x["status"] == "open" else (1, x["rcpt"][0], x["title"]))

    def grouped(lst):
        s = sorted_n(lst)
        g = [("지금 접수 중", [x for x in s if x["status"] == "open"]),
             ("접수 예정", [x for x in s if x["status"] == "upcoming"]),
             ("공고 예정 (보도 기준)", [x for x in s if x["status"] == "pre"]),
             ("당첨자 발표 대기", [x for x in s if x["status"] == "waiting"]),
             ("최근 발표", [x for x in s if x["status"] == "announced"])]
        return [x for x in g if x[1]]

    # ── 검색어 허브 (2026-11-02 SEO 전략 v2) — 행정구역·유형이 아니라 사람들이 검색하는 이름으로 묶은 목록
    def gtxt(x):
        return " ".join([x["title"], x.get("complex") or "", x.get("address") or "", " ".join(x.get("aliases") or [])])
    seoul_mu = [x for x in notices if x["sido"] == "서울" and x["kind"] == "mujeonwi"]          # 서울 줍줍 1,310 · 서울 무순위 청약 760
    dongtan = [x for x in notices if x["sido"] == "경기" and "동탄" in gtxt(x)]                   # 동탄 청약 2,410 · 동탄 분양 2,830
    lotto = [x for x in notices if not x["is_rental"] and x.get("gap") and "저렴" in (x["gap"].get("verdict") or "")
             and "건물분양가" not in x["gap"]["verdict"]]  # 로또 청약 2,160 · 토지임대부는 시세 훅으로 쓰지 않음(README 공유 썸네일 규칙)
    hw = regions["sigungu"].get("경기", {}).get("화성특례시")
    HUB_LINKS, hub_quick = {}, []
    if seoul_mu:
        HUB_LINKS["/region/seoul/"] = [("서울 줍줍·무순위", "/region/seoul/mujeonwi/")]
        hub_quick.append(("서울 줍줍", "/region/seoul/mujeonwi/", f"무순위·임의공급 {len(seoul_mu)}곳"))
    if dongtan:
        HUB_LINKS["/region/gyeonggi/"] = [("동탄 청약", "/region/gyeonggi/dongtan/")]
        if hw:
            HUB_LINKS[f"/region/gyeonggi/{hw}/"] = [("동탄 청약만 보기", "/region/gyeonggi/dongtan/")]
        hub_quick.append(("동탄 청약", "/region/gyeonggi/dongtan/", f"공고 {len(dongtan)}곳"))
    if lotto:
        hub_quick.append(("로또 청약", "/lotto/", "시세보다 싼 공고"))

    # 홈
    home_tpl = E.get_template("home.html")
    s = sorted_n(notices)
    week_end = TODAY + dt.timedelta(days=6 - TODAY.weekday())
    nxt_end = week_end + dt.timedelta(days=7)
    home_groups = [
        # 오늘 마감은 바로 위 '오늘 마감' 칸에 따로 나오므로 빼고 D-1부터 (2026-11-09 사용자 결정)
        ("지금 접수 중", [x for x in s if x["status"] == "open" and (x["rcpt"][1] or x["rcpt"][0]) != TODAY.isoformat()]),
        ("이번 주 접수", [x for x in s if x["status"] == "upcoming" and x["rcpt"][0] <= week_end.isoformat()]),
        ("다가오는 접수", [x for x in s if x["status"] == "upcoming" and x["rcpt"][0] > week_end.isoformat()]),
        ("공고 예정 (보도 기준)", [x for x in s if x["status"] == "pre"]),
        ("당첨자 발표 대기", [x for x in s if x["status"] == "waiting"]),
        ("최근 발표", [x for x in s if x["status"] == "announced"][:6]),
    ]
    home_groups = [g for g in home_groups if g[1]]
    # 제목·설명: 검색어('청약 공고'·'줍줍')와 오늘 숫자를 앞에 (2026-11-02 SEO 기획안 개선안 2)
    n_open = len([x for x in s if x["status"] == "open"])
    n_up = len([x for x in s if x["status"] == "upcoming"])
    mu_now = [x for x in s if x["kind"] == "mujeonwi" and x["status"] in ("open", "upcoming")]
    title = f"줍줍알람 — 청약 일정·줍줍 공고 | 지금 접수 중 {n_open}곳·예정 {n_up}곳"   # 청약 일정 5,890 · 줍줍 5,210 (_site.json 10/29)
    desc = (f"{d(TODAY.isoformat())} 기준 청약 공고 접수 중 {n_open}곳·접수 예정 {n_up}곳."
            + ((f" 줍줍(무순위) {len(mu_now)}건: " + "·".join((x.get("complex") or x["title"]) for x in mu_now[:2]) + (" 등." if len(mu_now) > 2 else ".")) if mu_now else "")
            + " 무순위·민간분양·공공분양·신혼희망타운·임대의 접수일, 분양가, 자격을 청약홈 공식 데이터로 정리해요.")
    regions_used = sorted(sido_map, key=lambda k: list(regions["sido"]).index(k))
    home_tbl = tsort([x for x in s if x["status"] in ("open", "upcoming")])[:12]
    home_og = og_hub("/", "청약 공고 모음", "오늘 볼 청약 공고", "한눈에 보기", "줍줍(무순위) · 분양 · 신혼희망타운 · 임대 — 접수일 · 분양가 · 자격", s)
    # 홈 첫 화면: 마감 임박 (2026-11-03 리디자인 v2 — 링크 상자 대신 실제 공고가 먼저)
    t0, t1 = TODAY.isoformat(), (TODAY + dt.timedelta(days=1)).isoformat()
    due = [("오늘 마감", d(t0), [x for x in s if x["status"] == "open" and x["rcpt"][1] == t0]),
           ("내일 마감", d(t1), [x for x in s if x["status"] == "open" and x["rcpt"][1] == t1])]
    due = [g for g in due if g[2]]
    if not due:
        soon = tsort([x for x in s if x["status"] == "upcoming"])[:5]
        if soon:
            due = [("곧 접수 시작", "", soon)]
    # 홈 리디자인 2단계(2026-11-04 캔버스 시안 v3): 숫자 칸 3개 + 이번 주 7일 줄 — 빌드가 날마다 다시 채움
    for x in s:
        x["dend"] = (dt.date.fromisoformat(x["rcpt"][1] or x["rcpt"][0]) - TODAY).days if x["rcpt"][0] else None
    wk0 = TODAY - dt.timedelta(days=TODAY.weekday())
    live_s = [x for x in s if x["status"] in ("open", "upcoming")]
    home_week = []
    for i in range(7):
        di = (wk0 + dt.timedelta(days=i)).isoformat()
        ends = sum(1 for x in live_s if (x["rcpt"][1] or x["rcpt"][0]) == di)
        starts = sum(1 for x in live_s if x["rcpt"][0] == di and (x["rcpt"][1] or x["rcpt"][0]) != di)
        anns = sum(1 for x in s if not x["is_pre"] and x.get("announce") == di)
        past = di < t0
        tag, tc = ("", "")
        if not past:
            tag, tc = (f"마감 {ends}", "e") if ends else (f"접수 {starts}", "s") if starts else (f"발표 {anns}", "a") if anns else ("", "")
        home_week.append({"iso": di, "dow": "월화수목금토일"[i], "day": int(di[8:]), "past": past, "today": di == t0, "tag": tag, "tc": tc})
    n_week = len([x for x in s if x["status"] == "upcoming" and x["rcpt"][0] <= week_end.isoformat()])
    # 홈 숫자 칸 3개: 평소엔 오늘 마감·내일 마감·이번 주 접수. 셋 다 0이면(주말 등) 빈 사이트처럼 보이므로
    # 지금 접수 중·다음 주 접수 시작·다음 주 마감으로 바꿈 (2026-11-14 사용자 결정)
    n_t0 = len([x for x in s if x["status"] == "open" and x["rcpt"][1] == t0])
    n_t1 = len([x for x in s if x["status"] == "open" and x["rcpt"][1] == t1])
    nw0, nw1 = (week_end + dt.timedelta(days=1)).isoformat(), nxt_end.isoformat()
    if n_t0 or n_t1 or n_week:
        tiles = [("t-t", "오늘 마감", n_t0, "#today" if n_t0 else "/schedule/this-week/"),
                 ("t-n", "내일 마감", n_t1, "#tomorrow" if n_t1 else "/schedule/this-week/"),
                 ("t-w", "이번 주 접수", n_week, "#week" if n_week else "/schedule/this-week/")]
    else:
        n_ns = len([x for x in s if x["status"] == "upcoming" and nw0 <= x["rcpt"][0] <= nw1])
        n_ne = len([x for x in s if x["status"] in ("open", "upcoming") and nw0 <= (x["rcpt"][1] or x["rcpt"][0]) <= nw1])
        tiles = [("t-t", "지금 접수 중", n_open, "#open"),
                 ("t-n", "다음 주 접수 시작", n_ns, "#next"),
                 ("t-w", "다음 주 마감", n_ne, "#next")]
    # 홈 '가이드' 띠 (2026-11-14 사용자 요청 — 애드센스 거절: 첫 화면에서 품질 높은 가이드가 안 보임)
    #  기초 4편(누구나 먼저 읽을 글) + 지금 접수 중 공고와 이어진 글 순으로 6편, 첫 화면 바로 아래에.
    live = [x for x in s if x["status"] in ("open", "upcoming")]
    hg = []
    for g in GUIDES.load():
        kinds = set(g.get("notice_kinds") or [])
        g = dict(g, url=f"/guide/{g['slug']}/", read_min=GUIDES.read_min(g), n_live=len([x for x in live if x["kind"] in kinds]))
        hg.append(g)
    hg.sort(key=lambda g: g["slug"])
    hg.sort(key=lambda g: g.get("published") or "", reverse=True)   # 최신순 (2026-11-14 사용자 요청)
    home_guides, n_guides = hg[:6], len(hg)
    # 홈 '이번 주 줍줍알람 한마디' (2026-11-20 사용자 결정 — 애드센스: 첫 화면에 직접 쓴 판단 글이 먼저 보이게)
    #  이번 주(없으면 다음 주까지) 접수 중·접수 시작 공고 중 한마디가 있는 것 3곳.
    #  순서: 주변 시세보다 싸다(추정) → 접수 중 → 마감·시작 빠른 순. 한마디 원문을 그대로 보여 줌.
    def _pick(lim):
        c = [x for x in live if (x.get("take") or "").strip() and x["rcpt"][0] and x["rcpt"][0] <= lim]
        return sorted(c, key=lambda x: (not (x.get("gap") or {}).get("verdict", "").endswith("저렴(추정)"),
                                        x["status"] != "open", x["rcpt"][1] or x["rcpt"][0], x["title"]))
    home_takes = _pick(week_end.isoformat())[:3]
    if len(home_takes) < 3:
        home_takes += [x for x in _pick(nxt_end.isoformat()) if x not in home_takes][:3 - len(home_takes)]
    # 홈 개편 v5 (2026-12-11 사용자 요청 — 애드센스 재심사: 첫 화면을 직접 쓴 판단·칼럼 중심으로)
    #  ① 이번 주 꼭 볼 공고 5곳(한마디가 있는 공고, 한 줄 판단) ② 이번 주 칼럼 1편 크게 ③ 분석·칼럼 6편 ④ 처음 청약 가이드 6편 ⑤ 계산기 4개 ⑥ 전체 일정 보기
    def _one(t, lim=96):
        t = re.sub(r"\s+", " ", (t or "").strip())
        m = re.match(r"(.+?[.!?])(\s|$)", t)
        t = m.group(1) if m else t
        return t if len(t) <= lim else t[:lim - 1].rstrip() + "…"
    #  '분석이 있는 공고' = 주변 시세 비교(nearby.cmp)까지 한 공고. 수시모집처럼 접수가 한 달 넘게 열린 건 빼고,
    #  분양(줍줍·민간·공공·신혼희망) → 사진 있는 것 → 접수 빠른 순. 이번 주에 5곳이 안 되면 다음 주까지.
    _SALE = ("mujeonwi", "private", "public", "newlywed")
    def _pick5(lim):
        c = [x for x in live if (x.get("take") or "").strip() and ((x.get("nearby") or {}).get("cmp"))
             and x["rcpt"][0] and x["rcpt"][0] <= lim
             and (dt.date.fromisoformat(x["rcpt"][1] or x["rcpt"][0]) - dt.date.fromisoformat(x["rcpt"][0])).days <= 31]
        return sorted(c, key=lambda x: (x["kind"] not in _SALE, not (x.get("imgs") or {}).get("hero"), x["rcpt"][0], x["rcpt"][1] or x["rcpt"][0], x["title"]))
    home_picks = _pick5(week_end.isoformat())[:5]
    if len(home_picks) < 5:
        home_picks += [x for x in _pick5(nxt_end.isoformat()) if x not in home_picks][:5 - len(home_picks)]
    home_picks = [dict(x, one=_one(x.get("take"))) for x in home_picks]
    _an = ANALYSIS.load(TODAY)
    home_feature, home_cols = (_an[0] if _an else None), _an[1:7]
    _gby = {g["slug"]: g for g in hg}
    home_starter = [_gby[k] for k in ("homeless-criteria", "cheongyak-account", "first-priority", "cheongyak-gajeom", "applyhome-guide", "mujeonwi") if k in _gby]
    # 2026-12-24 (서치콘솔: 구글이 하루 2~3쪽만 읽음): 직접 모은 숫자가 있는 오래 남는 10쪽을 홈에서 바로 연결
    home_data = [("/scores/", "당첨 가점 커트라인"), ("/competition/", "청약 경쟁률"), ("/mujeonwi-watch/", "줍줍 나올 수 있는 단지"), ("/lotto/", "시세보다 싼 공고")] \
        + [(f"/guide/{k}/", t) for k, t in (("mujeonwi", "무순위 실제 경쟁률"), ("cheongyak-gajeom", "가점, 몇 점이면 됐나"), ("happy-house", "행복주택 실제 월세"),
                                             ("lh-rental-types", "임대주택 유형별 금액"), ("national-rental", "국민임대 실제 월세"), ("newlywed", "신혼희망타운 분양가")) if k in _gby]
    # 홈 리디자인 v4 (2026-11-22 사용자 결정 — 시안 '공고 앱' 홈): 숫자 칸 3개(접수 중·이번 주 시작·발표 대기)
    #  → 7일 띠(그날 접수 시작 수, 주말이면 다음 주) → 날짜별 카드(마감·시작, 가격은 '5.8억'). 아래 목록·표는 그대로.
    v_w0 = wk0 + dt.timedelta(days=7) if TODAY.weekday() >= 5 else wk0
    v_days = [(v_w0 + dt.timedelta(days=i)).isoformat() for i in range(7)]
    n_vstart = len([x for x in live_s if v_days[0] <= x["rcpt"][0] <= v_days[-1] and x["rcpt"][0] >= t0])
    n_wait = len([x for x in s if x["status"] == "waiting"])
    tiles = [("t-o", "지금 접수 중", n_open, "#open" if n_open else "/schedule/this-week/", f"내일 마감 {n_t1}곳" if n_t1 else (f"오늘 마감 {n_t0}곳" if n_t0 else "마감 빠른 순")),
             ("t-s", "다음 주 시작" if v_w0 != wk0 else "이번 주 시작", n_vstart, "#dates", f"{d(v_days[0])[:-3]}~{d(v_days[-1])[:-3]}"),
             ("t-a", "발표 대기", n_wait, "/competition/", "경쟁률 보기 ›")]
    def eok(v):
        if not v:
            return ""
        e = v / 100_000_000
        return (f"{e:.1f}".rstrip("0").rstrip(".") + "억") if e >= 1 else f"{v // 10000:,}만"
    v_dates = []
    for di in sorted({x["rcpt"][0] for x in live_s if x["rcpt"][0] >= t0} | {(x["rcpt"][1] or x["rcpt"][0]) for x in live_s if (x["rcpt"][1] or x["rcpt"][0]) >= t0}):
        ends = [x for x in live_s if (x["rcpt"][1] or x["rcpt"][0]) == di and x["rcpt"][0] != di]
        starts = [x for x in live_s if x["rcpt"][0] == di]
        rows = []
        for x in ends + starts:
            one = (x["rcpt"][1] or x["rcpt"][0]) == x["rcpt"][0]
            if x in ends:
                st, cl = ("접수 중 · " + ("오늘 마감" if di == t0 else "내일 마감" if di == t1 else "마감"), "o")
            else:
                st, cl = ("접수 시작" + (" · 하루만" if one else ""), "s")
            meta = " · ".join(v for v in [x["kind_label"], " ".join(v for v in [x["sido"], (x.get("sigungu") or "").split(" ")[0]] if v),
                                          (f"{x['units']:,}{x.get('unit_word') or '세대'}" if x.get("units") else "")] if v)
            rows.append({"n": x, "st": st, "cl": cl, "meta": meta, "pr": "" if x["is_rental"] else eok(x.get("max_price"))})
        lab = ("오늘 · " if di == t0 else "내일 · " if di == t1 else "") + d(di)
        v_dates.append({"iso": di, "label": lab, "ne": len(ends), "ns": len(starts), "rows": rows})
        if len(v_dates) == 3:
            break
    have = {g["iso"] for g in v_dates}
    v_week = []
    for di in v_days:
        c = len([x for x in live_s if x["rcpt"][0] == di])
        v_week.append({"iso": di, "dow": "월화수목금토일"[dt.date.fromisoformat(di).weekday()], "day": int(di[8:]), "n": c,
                       "past": di < t0, "today": di == t0, "href": f"#d-{di}" if di in have else "/schedule/this-week/"})
    h = home_tpl.render(home_after=AFTER.cards()[:8], home_data=home_data, home_picks=home_picks, home_feature=home_feature, home_cols=home_cols, home_starter=home_starter, n_cols=len(_an), home_an=ANALYSIS.load(TODAY)[:4], tiles=tiles, v_dates=v_dates, v_week=v_week, home_takes=home_takes, home_guides=home_guides, n_guides=n_guides, groups=home_groups, page_url="/", title=title, desc=desc, og=home_og, due=due, home_week=home_week, n_week=n_week,
                        week_label=f"{d(wk0.isoformat())} ~ {d(week_end.isoformat())}", t1=t1,
                        regions_used=regions_used, region_slug=regions["sido"], sido_map=sido_map, hub_quick=hub_quick, n_open=n_open, n_up=n_up,
                        tbl=home_tbl, tbl_cap=f"청약 공고 접수 중·예정 {n_open + n_up}곳 중 {len(home_tbl)}곳 — {d(TODAY.isoformat())} 기준 · 청약홈·LH·마이홈 공식 데이터", **common)
    write("/", h, title, desc, "list", max(x["modified"] for x in notices))

    # 월별 일정 (접수 시작 달 기준)
    months = {}
    for n in notices:
        months.setdefault(n["rcpt"][0][:7], []).append(n)
    mkeys = sorted(months)
    for i, mk in enumerate(mkeys):
        y, m = int(mk[:4]), int(mk[5:])
        lst = sorted(months[mk], key=lambda x: (x["rcpt"][0], x["title"]))
        days = {}
        for x in lst:
            days.setdefault(x["rcpt"][0], []).append(x)
        groups = [(Markup(f"{tdate(k)} 접수 시작"), v) for k, v in days.items()]
        kinds = {}
        for x in lst:
            kinds[KINDS[x["kind"]][0]] = kinds.get(KINDS[x["kind"]][0], 0) + 1
        sidos = sorted({x["sido"] for x in lst}, key=lambda k: list(regions["sido"]).index(k))
        intro = (f"{y}년 {m}월에 접수를 시작하는 청약 공고 {len(lst)}곳을 날짜순으로 모았어요. "
                 f"지역은 {', '.join(sidos)}, 유형은 " + ", ".join(f"{k} {v}곳" for k, v in kinds.items()) + "이에요.")
        links = []
        if i > 0:
            links.append((f"← {int(mkeys[i-1][5:])}월 일정", f"/schedule/{mkeys[i-1]}/"))
        if i < len(mkeys) - 1:
            links.append((f"{int(mkeys[i+1][5:])}월 일정 →", f"/schedule/{mkeys[i+1]}/"))
        list_page(f"/schedule/{mk}/", f"{y}년 {m}월 청약 일정",
                  f"{y}년 {m}월 청약 일정 — 아파트 분양·줍줍·임대 {len(lst)}곳 · 줍줍알람",
                  f"{m}월 청약 일정: {y}년 {m}월에 접수하는 아파트 분양·줍줍(무순위)·임대 {len(lst)}곳의 접수일과 분양가를 날짜순으로 정리. " + ", ".join(sidos) + ".",
                  groups, intro, [("홈", "/"), ("청약 일정", "/schedule/this-week/")], links,
                  og_t=("청약 일정", f"{y}년 {m}월", "청약 일정", "아파트 분양 · 줍줍 · 임대 — 접수 시작일 순서"))

    # 이번 주
    wk_start = TODAY - dt.timedelta(days=TODAY.weekday())
    this_wk = [x for x in notices if wk_start.isoformat() <= x["rcpt"][0] <= week_end.isoformat()]
    next_wk = [x for x in notices if week_end.isoformat() < x["rcpt"][0] <= nxt_end.isoformat()]
    groups = []
    for label, lst in ((f"이번 주 {d(wk_start.isoformat())} ~ {d(week_end.isoformat())}", this_wk),
                       (f"다음 주 {d((week_end + dt.timedelta(days=1)).isoformat())} ~ {d(nxt_end.isoformat())}", next_wk)):
        groups.append((label, sorted(lst, key=lambda x: (x["rcpt"][0], x["title"]))))
    # 2026-12-11 홈 개편 v5: 홈에 있던 접수 중·다가오는 접수·공고 예정·발표 대기·최근 발표 목록을 이 페이지로 옮김
    groups += [g for g in home_groups if g[0] != "이번 주 접수"]
    links = [(f"{int(k[5:])}월 전체 일정", f"/schedule/{k}/") for k in mkeys]
    # 첫머리에 답부터: 다음 접수일마다 어디가 시작하는지 (2026-12-25 — 목록까지 내려가야 답이 보이던 것)
    days_ = {}
    for x in sorted((x for x in notices if x["status"] == "upcoming" and x["rcpt"][0] > TODAY.isoformat()), key=lambda x: (x["is_rental"], -(x.get("units") or 0))):
        days_.setdefault(x["rcpt"][0], []).append(x)
    lead_ = "".join(f"<li><b>{d(k)}</b> " + ", ".join(f'<a href="{x["url"]}">{html.escape(x.get("complex") or x["title"])}</a>' for x in v[:6]) + (f" 외 {len(v) - 6}곳" if len(v) > 6 else "") + "</li>"
                    for k, v in sorted(days_.items())[:6])
    secs_wk = [{"h2": "다음에 접수하는 곳", "small": f"{d(TODAY.isoformat())} 기준", "html": Markup(f'<ul class="wk-lead">{lead_}</ul>'), "top": True}] if lead_ else []
    list_page("/schedule/this-week/", "이번 주 청약 일정", f"이번 주 청약 일정 — 아파트 분양·줍줍 {len(this_wk)}곳 · 줍줍알람",
              f"이번 주({drange(wk_start.isoformat(), week_end.isoformat())}) 청약 일정과 다음 주 아파트 분양 일정 미리보기. 줍줍(무순위)·민간분양·공공분양·임대 {len(this_wk)}곳의 접수일·분양가·자격을 한눈에.",
              groups, "월요일부터 일요일까지 접수를 시작하는 공고예요. 다음 주 공고도 미리 확인하세요. 아래에는 지금 접수 중인 공고, 그 뒤에 접수할 공고, 당첨자 발표를 기다리는 공고까지 모았어요.",
              [("홈", "/"), ("청약 일정", None)], links, empty="이번 주에 접수를 시작하는 공고가 없어요.", tbl_label="이번 주·다음 주", sections=secs_wk,
              og_t=("청약 일정", "이번 주", "청약 일정", "접수일 · 분양가 · 자격 한눈에"))

    # 지역 청약 리포트 (2026-11-22 사용자 결정 — 애드센스 '독창적인 콘텐츠 부족': 지역 목록을 그 지역 숫자로 만든 분석 페이지로).
    #   문장은 숫자로만 만든다(모델 없음). 데이터가 둘 이상 갈래로 모이지 않으면 만들지 않는다.
    def region_report(lst, place):
        lst = [x for x in {x["key"]: x for x in lst}.values() if not x.get("is_pre")]
        if len(lst) < 3:
            return None
        med_ = lambda v: (sorted(v)[len(v) // 2] if len(v) % 2 else (sorted(v)[len(v) // 2 - 1] + sorted(v)[len(v) // 2]) / 2) if v else None
        nm_ = lambda x: x.get("complex") or x["title"]
        comp = [(REPORT._avg(x), x) for x in lst if x.get("comp")]
        comp = [(v, x) for v, x in comp if v is not None]
        p84 = sorted(((md["max"], x) for x in lst if not x.get("is_rental") for md in (x.get("models") or [])
                      if md.get("max") and REPORT._excl(md["type"]) in (84, 85)), key=lambda t: t[0])
        sale = [(x["nearby"]["cmp"]["pct"], x) for x in lst if (x.get("nearby") or {}).get("cmp") and x["nearby"]["cmp"]["kind"] == "sale"]
        rent = [(x["nearby"]["cmp"]["pct"], x) for x in lst if (x.get("nearby") or {}).get("cmp") and x["nearby"]["cmp"]["kind"] == "rent"]
        scored = [x for x in lst if x.get("score_min")]
        if sum(1 for c in (len(comp) >= 2, len(p84) >= 2, len(sale) + len(rent) >= 2, len(scored) >= 2) if c) < 2:
            return None
        kc = {}
        for x in lst:
            kc[x["kind_label"]] = kc.get(x["kind_label"], 0) + 1
        paras = [f"{place}에서 줍줍알람이 정리한 청약 공고는 {len(lst)}곳이에요. 유형별로는 "
                 + ", ".join(f"{k} {v}곳" for k, v in sorted(kc.items(), key=lambda kv: -kv[1])) + "이에요."]
        kpi = [("정리한 공고", f"{len(lst)}곳")]
        if len(comp) >= 2:
            vals = [v for v, _ in comp]
            hi, lo = max(comp, key=lambda t: t[0]), min(comp, key=lambda t: t[0])
            und = [x for v, x in comp if v < 1]
            hn, ln = nm_(hi[1]), nm_(lo[1])
            if hn == ln:   # 같은 단지의 차수 공고끼리면 공고 이름으로 구분
                hn, ln = hi[1]["title"], lo[1]["title"]
            t = (f"청약홈 공식 경쟁률이 나온 {len(comp)}곳의 평균 경쟁률 가운데값은 {REPORT._f(round(med_(vals), 1))}대 1이에요. "
                 f"가장 높았던 곳은 {hn}{REPORT._ro(hn)} {REPORT._f(hi[0])}대 1, 가장 낮았던 곳은 {ln} {REPORT._f(lo[0])}대 1이에요.")
            t += (f" 평균 1대 1에 못 미친 미달 공고는 {len(und)}곳({', '.join(nm_(x) for x in und[:3])}{' 등' if len(und) > 3 else ''})이에요."
                  if und else " 평균 1대 1에 못 미친 미달 공고는 없었어요.")
            mu = [v for v, x in comp if x["kind"] == "mujeonwi"]
            ot = [v for v, x in comp if x["kind"] != "mujeonwi"]
            if len(mu) >= 2 and len(ot) >= 2:
                t += f" 무순위(줍줍) {len(mu)}곳은 가운데값 {REPORT._f(round(med_(mu), 1))}대 1, 일반 청약 {len(ot)}곳은 {REPORT._f(round(med_(ot), 1))}대 1로 갈렸어요."
            paras.append(t)
            kpi += [("경쟁률 가운데값", f"{REPORT._f(round(med_(vals), 1))}대 1"), ("미달 공고", f"{len(und)}곳 / {len(comp)}곳")]
        if len(p84) >= 2:
            lo_, hi_ = p84[0], p84[-1]
            if lo_[1] is hi_[1]:
                paras.append(f"전용 84㎡ 최고 분양가는 {nm_(lo_[1])} 한 곳에서 {won(lo_[0])}~{won(hi_[0])}이에요.")
            else:
                paras.append(f"전용 84㎡ 최고 분양가는 {nm_(lo_[1])} {won(lo_[0])}부터 {nm_(hi_[1])} {won(hi_[0])}까지 나왔어요"
                             f" (공고 {len({x['key'] for _, x in p84})}곳 · 주택형 {len(p84)}개).")
        if len(sale) >= 2:
            pv = [v for v, _ in sale]
            cheap = [x for v, x in sale if v < 95]
            blt = med_([int(x["nearby"]["built_med"]) for _, x in sale if str(x["nearby"].get("built_med") or "").isdigit()])
            paras.append(f"국토교통부 실거래가로 주변 아파트와 견줘 본 분양 공고 {len(sale)}곳에서, 분양가(㎡당)는 비교 기준의 가운데값 약 {round(med_(pv))}% 수준이었어요(추정)."
                         f" 주변보다 5% 넘게 싸게 나온 곳은 {len(cheap)}곳이에요."
                         + (f" 비교한 주변 단지는 대개 {int(blt)}년 전후에 지어진 곳이라, 새 아파트 가격과 그대로 견주기는 어려워요." if blt else ""))
            kpi.append(("분양가 / 주변 시세", f"약 {round(med_(pv))}%"))
        if len(rent) >= 2:
            rv = [v for v, _ in rent]
            paras.append(f"임대 공고 {len(rent)}곳은 보증금을 월세로 환산해 주변 전월세와 견주면 가운데값 약 {round(med_(rv))}% 수준이었어요(추정)."
                         f" 가장 낮은 곳은 {nm_(min(rent, key=lambda t: t[0])[1])} 약 {min(rv)}%예요.")
            if len(sale) < 2:
                kpi.append(("임대료 / 주변 시세", f"약 {round(med_(rv))}%"))
        if len(scored) >= 2:
            lo_s = min(scored, key=lambda x: x["score_min"][0])
            hi_s = max(scored, key=lambda x: x["score_min"][1])
            paras.append(f"당첨 가점이 공개된 {len(scored)}곳의 해당지역 최저 당첨 가점은 {nm_(lo_s)} {int(round(lo_s['score_min'][0]))}점부터 "
                         f"{nm_(hi_s)} {int(round(hi_s['score_min'][1]))}점까지였어요.")
        h_ = '<div class="rr-kpi num">' + "".join(f"<div><span>{html.escape(k)}</span><b>{html.escape(v)}</b></div>" for k, v in kpi[:4]) + "</div>"
        h_ += '<div class="rr-text">' + "".join(f"<p>{html.escape(t)}</p>" for t in paras) + "</div>"
        h_ += ('<p class="rr-src">청약홈 공식 경쟁률·당첨 가점, 국토교통부 실거래가(최근 6개월, 공고별 같은 동·비슷한 면적), 각 입주자모집공고 기준 · '
               '줍줍알람이 매일 다시 계산해요 · <a href="/about/#criteria">계산 방법</a></p>')
        return {"top": True, "h2": f"{place} 청약 리포트", "small": f"{d(TODAY.isoformat())} 기준", "html": Markup(h_)}

    # 지역
    for sido, lst in sido_map.items():
        slug = regions["sido"][sido]
        open_n = [x for x in lst if x["status"] in ("open", "upcoming")]
        sub = sorted({(x["sigungu"], x["sgg_slug"]) for x in lst if (x["sido"], x["sigungu"]) in sgg_pages})
        sgg_counts = {}
        for x in lst:
            sgg_counts[x["sigungu"] or "기타"] = sgg_counts.get(x["sigungu"] or "기타", 0) + 1
        intro = (f"{sido}의 청약 공고 {len(lst)}곳을 모았어요. 지금 접수 중이거나 접수 예정인 공고는 {len(open_n)}곳이에요. "
                 + "시·군·구별로는 " + ", ".join(f"{k} {v}곳" for k, v in sgg_counts.items()) + "이에요.")
        nearest = min((x["rcpt"][0] for x in open_n if x["status"] == "upcoming"), default=None)   # 이미 접수 중인 수시모집(2월 시작 등)이 '가장 가까운 접수일'로 잡히던 문제 (2026-11-02)
        list_page(f"/region/{slug}/", f"{sido} 청약 일정·분양 공고",
                  f"{sido} 청약 일정 — 아파트 분양·줍줍 접수 중·예정 {len(open_n)}곳 · 줍줍알람",
                  f"{sido} 청약 일정과 {sido} 아파트 분양 공고 {len(lst)}곳 중 접수 중·예정 {len(open_n)}곳." + (f" 다음 접수 시작 {d(nearest)}." if nearest else "") + " 줍줍(무순위)·민간분양·공공분양·신혼희망타운 분양가와 자격.",
                  grouped(lst), intro, [("홈", "/"), ("지역", "/region/")], tbl_label=f"{sido} 청약 공고", sections=[r_ for r_ in [region_report(lst, sido)] if r_], og_t=(sido, f"{sido} 청약 공고", "한눈에 보기", "아파트 분양 · 줍줍 · 임대 — 접수일 · 분양가 · 자격"), links=
                  [(f"{a} 공고", f"/region/{slug}/{b}/") for a, b in sub] + HUB_LINKS.get(f"/region/{slug}/", []) + [(f"{g['name']} 분양 기록", g["url"]) for g in AFTER.cards() if g["area"] == sido][:6])
    for (sido, sgg), lst in sgg_pages.items():
        slug, sslug = regions["sido"][sido], regions["sigungu"][sido][sgg]
        open_n = [x for x in lst if x["status"] in ("open", "upcoming")]
        list_page(f"/region/{slug}/{sslug}/", f"{sido} {sgg} 청약 공고",
                  f"{sido} {sgg} 청약 일정·분양가 — 접수 중·예정 {len(open_n)}곳 · 줍줍알람",
                  f"{sido} {sgg} 청약 공고 {len(lst)}곳의 접수일·분양가·자격.", grouped(lst),
                  None, [("홈", "/"), ("지역", "/region/"), (sido, f"/region/{slug}/")], links=HUB_LINKS.get(f"/region/{slug}/{sslug}/"),
                  sections=[r_ for r_ in [region_report(lst, f"{sido} {sgg}")] if r_],
                  og_t=(sido, f"{sgg} 청약 공고", "한눈에 보기", "아파트 분양 · 줍줍 · 임대 — 접수일 · 분양가 · 자격"))
    # 지역 목록
    h = E.get_template("index_list.html").render(
        h1="지역별 청약 공고", title="지역별 청약 공고 · 줍줍알람",
        desc=hub_desc("시·도별", sido_map, regions_used),
        entries=[(k, f"/region/{regions['sido'][k]}/", len(sido_map[k]),
                  len([x for x in sido_map[k] if x["status"] in ("open", "upcoming")]),
                  tsort([x for x in sido_map[k] if x["status"] in ("open", "upcoming")])[:3]) for k in regions_used],
        lead=hub_lead(sido_map, regions_used),
        page_url="/region/", og="/og-default.jpg", crumb=[("홈", "/"), ("지역", None)], **common)
    write("/region/", h, "지역별 청약 공고 · 줍줍알람", hub_desc("시·도별", sido_map, regions_used), "list")

    # 청약 경쟁률 표 행 (경쟁률 허브·줍줍 허브 공용)
    crow = []
    for n in sorted((x for x in notices if x.get("comp") and x["comp"]["rows"]), key=lambda x: (x["rcpt"][1] or x["rcpt"][0], x["title"]), reverse=True):
        m = re.search(r"([\d,]+)세대에\s*([\d,]+)\S*\s*·\s*(?:평균\s*)?([\d.]+)대 1", n["comp"]["short"] or "")
        rates = [float(r["rate"]) for r in n["comp"]["rows"] if re.fullmatch(r"[\d.]+", r["rate"])]
        if not m:
            continue
        crow.append({"n": n, "supply": f"{m.group(1)}세대", "apply": f"{m.group(2)}건", "avg": f"{float(m.group(3)):g}대 1",
                     "top": f"{max(rates):g}대 1" if rates else "—", "topv": max(rates) if rates else 0})
    # 유형
    by_kind = {}
    for n in notices:
        by_kind.setdefault(n["kind"], []).append(n)
    for k, lst in by_kind.items():
        label, kw = KINDS[k]
        open_n = [x for x in lst if x["status"] in ("open", "upcoming")]
        sidos = sorted({x["sido"] for x in open_n}, key=lambda s_: list(regions["sido"]).index(s_))
        if k == "mujeonwi":   # '줍줍 공고' 검색어 허브 (2026-11-02 SEO 기획안 개선안 2)
            o_ = [x for x in sorted_n(lst) if x["status"] == "open"]
            u_ = [x for x in sorted_n(lst) if x["status"] == "upcoming"]
            top = [(x.get("complex") or x["title"]) for x in (o_ + u_)[:2]]
            cnt = f"지금 접수 중 {len(o_)}건" + (f"·예정 {len(u_)}건" if u_ else "") if o_ else (f"접수 예정 {len(u_)}건" if u_ else "접수 일정 모음")
            t_ = f"줍줍·무순위 청약 공고 — {cnt} · 줍줍알람"   # 네이버 검색량: 줍줍 5,210 · 무순위 청약 3,450 · 줍줍 청약 3,230 (_site.json 10/29)
            ds_ = (f"{d(TODAY.isoformat())} 기준 줍줍(무순위)·임의공급 공고 {cnt.replace('지금 ', '')}"
                   + ((f": {'·'.join(top)}" + (" 등" if len(o_) + len(u_) > 2 else "")) if top else "")
                   + ". 청약통장 없이 추첨으로 뽑는 공고의 접수일·분양가·자격을 공식 데이터로 정리.")
        else:
            t_ = f"{kw} 일정 — 접수 중·예정 {len(open_n)}곳 · 줍줍알람"
            ds_ = f"{kw} 공고 {len(lst)}곳 중 접수 중·예정 {len(open_n)}곳" + (f"({', '.join(sidos)})" if sidos else "") + ". 접수일·분양가·자격을 공식 데이터로 정리."
        h1_, links_, secs_, h1_kw_ = f"{label} 청약 공고", None, None, None
        if k == "mujeonwi":
            h1_ = "줍줍 일정·무순위 청약 공고"   # 네이버 웹문서에서 '줍줍 일정'이 가장 높다(12/25 5위)
        if k == "rental":   # 검색은 '행복주택'(월 47,500)으로 한다 — 이름·제목 앞에 (2026-11-02 SEO 전략 v2, 주소는 유지)
            h1_ = "행복주택·공공임대 모집 공고"
            t_ = f"행복주택·공공임대 모집 공고 — 접수 중·예정 {len(open_n)}곳 · 줍줍알람"
            ds_ = (f"{d(TODAY.isoformat())} 기준 행복주택·국민임대·매입임대·전세임대 모집 공고 {len(lst)}곳 중 접수 중·예정 {len(open_n)}곳"
                   + (f"({', '.join(sidos)})" if sidos else "") + ". 보증금·월세·자격·주변 시세 비교를 공식 공고 기준으로 정리.")
            links_ = [(lb, u) for lb, u in (("행복주택 자격·소득 기준", "/guide/happy-house/"), ("청년 임대주택 종류 비교", "/guide/youth-rental/"),
                                            ("LH 임대주택 유형", "/guide/lh-rental-types/")) if u.split("/")[2] in gby]
        if k == "mujeonwi":
            links_ = [("분양 그 후 — 줍줍까지 온 단지 기록", "/after/"), ("줍줍 나올 수 있는 단지", "/mujeonwi-watch/"), ("서울 줍줍·무순위", "/region/seoul/mujeonwi/"), ("로또 청약 (시세보다 싼 공고)", "/lotto/"),
                      ("무순위 자격 총정리", "/guide/mujeonwi/"), ("청약 경쟁률", "/competition/")]
            secs_ = mu_sections([r for r in crow if r["n"]["kind"] == "mujeonwi"])
            h1_kw_ = cnt if (o_ or u_) else None
        list_page(f"/type/{k}/", h1_, t_, ds_,
                  grouped(lst), KIND_INTRO[k], [("홈", "/"), ("유형", "/type/")], tbl_label=label, links=links_, sections=secs_, h1_kw=h1_kw_,
                  og_t=("줍줍(무순위)", "줍줍 공고", "한눈에 보기", "청약통장 없이 추첨 · 접수일 · 분양가 · 자격") if k == "mujeonwi"
                  else (label, f"{label} 공고", "한눈에 보기", "접수일 · 분양가 · 자격 — 공식 데이터로 정리"))
    h = E.get_template("index_list.html").render(
        h1="유형별 청약 공고", title="유형별 청약 공고 · 줍줍알람",
        desc=hub_desc("무순위(줍줍)·민간분양·공공분양·신혼희망타운·공공임대 유형별", {KINDS[k][0]: v for k, v in by_kind.items()}, [KINDS[k][0] for k in sorted(by_kind, key=list(KINDS).index)]),
        entries=[(KINDS[k][0], f"/type/{k}/", len(v), len([x for x in v if x["status"] in ("open", "upcoming")]),
                  tsort([x for x in v if x["status"] in ("open", "upcoming")])[:3])
                 for k, v in sorted(by_kind.items(), key=lambda kv: list(KINDS).index(kv[0]))],
        intros={KINDS[k][0]: KIND_INTRO[k] for k in by_kind},
        lead=hub_lead({KINDS[k][0]: v for k, v in by_kind.items()}, [KINDS[k][0] for k in sorted(by_kind, key=list(KINDS).index)]),
        page_url="/type/", og="/og-default.jpg", crumb=[("홈", "/"), ("유형", None)], **common)
    write("/type/", h, "유형별 청약 공고 · 줍줍알람",
          hub_desc("무순위(줍줍)·민간분양·공공분양·신혼희망타운·공공임대 유형별", {KINDS[k][0]: v for k, v in by_kind.items()},
                   [KINDS[k][0] for k in sorted(by_kind, key=list(KINDS).index)]), "list")

    # 검색어 허브 그리기
    def lcnt(lst):
        o_ = len([x for x in lst if x["status"] == "open"])
        u_ = len([x for x in lst if x["status"] == "upcoming"])
        return (f"지금 접수 중 {o_}건" + (f"·예정 {u_}건" if u_ else "")) if o_ else (f"접수 예정 {u_}건" if u_ else "최근 공고 모음")
    if seoul_mu:
        c_ = lcnt(seoul_mu)
        cr = [r for r in crow if r["n"] in seoul_mu]
        list_page("/region/seoul/mujeonwi/", "서울 줍줍·무순위 청약 공고", f"서울 줍줍·무순위 청약 — {c_} · 줍줍알람",
                  f"{d(TODAY.isoformat())} 기준 서울 무순위(줍줍)·임의공급 공고 {len(seoul_mu)}곳({c_.replace('지금 ', '')}). 접수일·분양가·자격·청약홈 공식 경쟁률을 한 페이지에.",
                  grouped(seoul_mu),
                  f"서울에서 나온 무순위(줍줍)·임의공급 공고 {len(seoul_mu)}곳을 모았어요. 청약통장 없이 추첨으로 뽑고, 무주택세대구성원만 넣을 수 있어요. "
                  "거주지역 요건(서울 또는 수도권 등)은 공고마다 달라요.",
                  [("홈", "/"), ("지역", "/region/"), ("서울", "/region/seoul/"), ("줍줍·무순위", None)],
                  [("서울 전체 청약", "/region/seoul/"), ("전국 줍줍 공고", "/type/mujeonwi/"), ("무순위 자격 총정리", "/guide/mujeonwi/")],
                  tbl_label="서울 줍줍·무순위", h1_kw=c_,
                  sections=[{"h2": "서울 줍줍 최근 경쟁률", "small": f"{len(cr[:10])}곳",
                             "html": comp_table(cr[:10], f"서울 무순위·임의공급 최근 {len(cr[:10])}곳 — 청약홈 공식 경쟁률")}] if cr else None,
                  og_t=("서울 줍줍", "서울 줍줍 공고", "한눈에 보기", "청약통장 없이 추첨 · 접수일 · 분양가 · 경쟁률"))
    if dongtan:
        c_ = lcnt(dongtan)
        crumb_ = [("홈", "/"), ("지역", "/region/"), ("경기", "/region/gyeonggi/")] + ([("화성", f"/region/gyeonggi/{hw}/")] if hw else []) + [("동탄", None)]
        list_page("/region/gyeonggi/dongtan/", "동탄 청약·분양 공고", f"동탄 청약 일정 — 아파트 분양·임대 {len(dongtan)}곳 · 줍줍알람",
                  f"{d(TODAY.isoformat())} 기준 화성 동탄 일대 청약 공고 {len(dongtan)}곳({c_.replace('지금 ', '')}). 동탄 아파트 분양·행복주택의 접수일·분양가·보증금·자격.",
                  grouped(dongtan),
                  f"화성 동탄신도시 일대에서 나온 청약 공고 {len(dongtan)}곳을 모았어요. 화성시 전체 공고는 화성 페이지에 있어요.",
                  crumb_, ([("화성 전체 청약", f"/region/gyeonggi/{hw}/")] if hw else []) + [("경기 청약", "/region/gyeonggi/")]
                  + ([("2기 신도시 정리", "/guide/new-town-2nd/")] if "new-town-2nd" in gby else []),
                  tbl_label="동탄", h1_kw=c_,
                  og_t=("동탄", "동탄 청약 공고", "한눈에 보기", "아파트 분양 · 임대 — 접수일 · 분양가 · 자격"))
    if lotto:
        lot = sorted(lotto, key=lambda x: (x["status"] not in ("open", "upcoming", "pre"), -gap_won(x["gap"]["verdict"])))
        live_ = [x for x in lot if x["status"] in ("open", "upcoming")]
        rows_ = []
        for x in lot:
            g = x["gap"]
            base = " · ".join(f"{k} {v}" for k, v in (g.get("rows") or [])[:1])
            rows_.append([alink(x), f"{x['sido']} {x['sigungu'] or ''}", STATUS[x["status"]][0], g["verdict"], base or "—"])
        tbl_ = mk_table(f"주변 실거래보다 분양가가 낮은 공고 {len(lot)}곳 — 비교 단지 실거래 기준 · {d(TODAY.isoformat())}",
                        ["단지", "지역", "상태", "시세 대비", "비교 기준 (실거래)"], rows_, left=5, txt=True)
        top_ = live_[0] if live_ else lot[0]
        # 2026-11-04 사용자 결정(2번): 모바일에서 표 대신 차익 순위 카드 + 정렬·지역·'지금 넣을 수 있는 것만' 칩, 표는 맨 아래 '한눈에 보기'로
        cards_ = []
        for x in lot:
            g = x["gap"]
            gr = g.get("rows") or []
            mk_ = parse_won(gr[0][1]) if gr else None
            pr_ = parse_won(gr[1][1]) if len(gr) > 1 else None
            pct_ = round(pr_ * 100 / mk_) if (mk_ and pr_ and pr_ < mk_) else None
            st = x["status"]
            end_ = (x["rcpt"][1] or x["rcpt"][0]) if st == "open" else (x["rcpt"][0] if st in ("upcoming", "pre") else None)
            cards_.append({"n": x, "pct": pct_, "won": gap_won(g["verdict"]), "end": end_ or "9999-12-31",
                           "live": st in ("open", "upcoming"), "v": re.sub(r"\s*\(추정\)\s*$", "", g["verdict"]),
                           "mk": gr[0] if gr else None, "pr": gr[1] if len(gr) > 1 else None})
        lotto_sum = {"n": len(lot), "live": len(live_), "top": max(cards_, key=lambda c: c["won"]),
                     "sidos": [sd for sd in ("서울", "경기", "인천") if any(c["n"]["sido"] == sd for c in cards_)]
                              + (["그 밖"] if any(c["n"]["sido"] not in ("서울", "경기", "인천") for c in cards_) else [])}
        list_page("/lotto/", "로또 청약 — 시세보다 싸게 나온 공고", f"로또 청약 — 시세보다 싸게 나온 공고 {len(lot)}곳 · 줍줍알람",
                  f"{d(TODAY.isoformat())} 기준 주변 실거래보다 분양가가 낮은 청약 공고 {len(lot)}곳(접수 중·예정 {len(live_)}곳). "
                  f"{top_.get('complex') or top_['title']} {top_['gap']['verdict']} 등. 비교 단지와 실거래 시점을 함께 정리.",
                  grouped(lot),
                  "같은 생활권·비슷한 면적 아파트의 최근 실거래가보다 분양가가 낮게 나온 공고만 모았어요. 비교 단지와 거래 시점을 표에 함께 적었어요. "
                  "차익이 클수록 경쟁이 몰리고, 실거주 의무·전매 제한·재당첨 제한이 붙는 경우가 많으니 공고별 '주의점'을 꼭 확인하세요.",
                  [("홈", "/"), ("로또 청약", None)],
                  [("줍줍 공고", "/type/mujeonwi/"), ("청약 경쟁률", "/competition/"), ("서울 줍줍", "/region/seoul/mujeonwi/")],
                  tbl=False, h1_kw=f"접수 중·예정 {len(live_)}곳",
                  sections=[{"h2": "한눈에 보기 — 시세 비교 표", "small": f"{len(lot)}곳", "html": tbl_}],
                  lotto=cards_, lotto_sum=lotto_sum,
                  og_t=("로또 청약", "시세보다 싼 공고", "한눈에 보기", "주변 실거래와 비교 · 비교 단지 · 거래 시점"))

    def comp_intro(rows_, best_):
        """경쟁률 허브 첫 문단 — 숫자 요약 (2026-11-04 허브 보강)."""
        avgv = [float(r["avg"].split("대")[0]) for r in rows_]
        under = sum(1 for v in avgv if v < 1)
        mu = sum(1 for r in rows_ if r["n"]["kind"] == "mujeonwi")
        bn = best_["n"].get("complex") or best_["n"]["title"]
        return (f"최근 접수가 끝난 {len(rows_)}곳(무순위·줍줍 {mu}곳 포함)의 청약홈 공식 경쟁률이에요. "
                f"타입 기준 최고 경쟁률은 {bn} {best_['top']}이고, 평균 경쟁률이 1대 1에 못 미친 미달 단지는 {under}곳이에요.")

    # 청약 경쟁률 허브 (2026-11-02 SEO 기획안 3단계 — 네이버 '청약 경쟁률' 월 약 4,300회 검색, _site.json) — crow는 유형 허브 앞에서 계산
    if crow:
        best = max(crow, key=lambda r: r["topv"])
        h1 = "청약 경쟁률"
        title = f"청약 경쟁률 — 최근 청약홈 공식 경쟁률 {len(crow)}곳 · 줍줍알람"
        desc = (f"{d(TODAY.isoformat())} 기준 최근 접수가 끝난 아파트 청약·무순위(줍줍) {len(crow)}곳의 청약홈 공식 경쟁률. "
                f"최고 {best['n'].get('complex') or best['n']['title']} {best['top']}. 단지별 공급·접수 건수와 평균·최고 경쟁률을 한 표로.")
        crumb = [("홈", "/"), ("청약 경쟁률", None)]
        h = E.get_template("competition.html").render(
            h1=h1, rows=crow, crumb=crumb, page_url="/competition/", title=title, desc=desc,
            score_rows=sorted([x for x in notices if x.get("score_min")], key=lambda x: x.get("announce") or "", reverse=True)[:20],
            intro=comp_intro(crow, best),
            faq=COMP_FAQ, faq_ld={"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in COMP_FAQ]},
            tbl_cap=f"청약홈 공식 경쟁률 {len(crow)}곳 — {d(TODAY.isoformat())} 기준 · 접수 마감이 최근인 순서",
            og=og_hub("/competition/", "청약 경쟁률", "청약 경쟁률", "한눈에 보기", "청약홈 공식 경쟁률 — 무순위(줍줍) · 아파트 분양", [r["n"] for r in crow]),
            **common)
        write("/competition/", h, title, desc, "list", max(r["n"]["modified"] for r in crow))

    # 청약 한눈에 고정 허브 (2026-12-11 사용자 결정 — 홈두부 '청약 한눈에'·'필요자금 목록' 참고).
    #   주소·제목·설명은 고정(FIXED_META), 본문(접수 중·예정 표, 오늘 바뀐 것, 최근 경쟁률)만 매일 바뀜.
    def _cash(x):
        c = next((c for c in ((x.get("dz") or {}).get("cards") or []) if c.get("k") == "필요한 돈"), None)
        return c["head"].replace("계약금 ", "") if c else ""
    _sale = ("mujeonwi", "private", "public", "newlywed")
    live_ = [x for x in notices if x["kind"] in _sale and not x["is_pre"] and not x.get("moved") and x["status"] in ("open", "upcoming")]
    hub_open = sorted([x for x in live_ if x["status"] == "open"], key=lambda x: (x["rcpt"][1] or "", x["title"]))
    hub_up = sorted([x for x in live_ if x["status"] == "upcoming"], key=lambda x: (x["rcpt"][0] or "", x["title"]))
    for x in live_:
        x["hub_cash"] = _cash(x)
    rent_live_ = [x for x in notices if x["is_rental"] and x["status"] in ("open", "upcoming")]
    t_iso = TODAY.isoformat()
    changes_ = [("새로 올린 공고", [x for x in notices if (x.get("published") or "")[:10] == t_iso and x["status"] in ("open", "upcoming")]),
                ("오늘 접수 시작", [x for x in live_ if x["rcpt"][0] == t_iso]),
                ("오늘 마감", [x for x in hub_open if x["rcpt"][1] == t_iso])]
    changes_ = [(k, v) for k, v in changes_ if v]
    comp_recent = [r for r in (crow or [])][:6]
    hub_url = "/cheongyak/"
    t_, ds_ = FIXED_META[hub_url]
    h = E.get_template("cheongyak.html").render(
        h1="청약 한눈에", page_url=hub_url, title=t_ + " · 줍줍알람", desc=ds_, crumb=[("홈", "/"), ("청약 한눈에", None)],
        hub_open=hub_open, hub_up=hub_up, rent_n=len(rent_live_), changes=changes_, comp_recent=comp_recent,
        n_vd=sum(1 for x in live_ if x.get("vd")), og="/og-default.jpg", nav="schedule", **common)
    write(hub_url, h, t_ + " · 줍줍알람", ds_, "list", TODAY.isoformat())

    # 월간 청약 결산 (2026-11-20 사용자 요청)
    REPORTS = REPORT.build(E, notices, write, common, BASE, TODAY, won, KINDS, d)
    WEEKS = REPORT.build_weeks(E, notices, write, common, TODAY, d)        # /week/ — 주간 정리
    ANALYSES = ANALYSIS.build(E, write, common, TODAY, GUIDES)                     # /analysis/ — 줍줍 분석 글 (2026-11-22)
    CASES.build(E, write, common, TODAY)                                   # /case/ — 상황별 풀이 (2026-12-25)
    AFTER.build(E, write, common, TODAY)                                   # /after/ — 분양 그 후 (2026-12-25)
    HAS_SCORES = REPORT.build_scores(E, notices, write, common, TODAY, d)   # /scores/ — 가점 데이터가 있을 때만
    HAS_WATCH = REPORT.build_watch(E, notices, write, common, TODAY, d, won)   # /mujeonwi-watch/ — 1순위 미달 단지 (2026-11-22)

    # 가이드 칼럼
    GUIDES.build(E, notices, write, common, PUB, BASE, TODAY, problems, ANALYSES)

    # 도구 (/tools/) — 2026-11-20 사용자 요청 (realty.daangn.com/tools 참고)
    TOOLS_PAGES.build(E, notices, write, common, PUB, BASE, TODAY, problems)

    # 정보 허브 (/info/) — 2026-11-20 사용자 결정: 하단 탭 '가이드' → '정보', 가이드를 맨 위에
    gl_ = sorted(GUIDES.load(), key=lambda g: g.get("slug", ""))
    gl_.sort(key=lambda g: g.get("published") or "", reverse=True)
    for g in gl_:
        g["url"] = f"/guide/{g['slug']}/"
    gcats_ = [(c, GUIDES.CAT_SLUG[c], len([g for g in gl_ if g.get("category") == c])) for c in GUIDES.CATS]
    gcats_ = [x for x in gcats_ if x[2]]
    t_ = "청약 정보 | 가이드·계산기·경쟁률·월간 결산 모음 · 줍줍알람"
    ds_ = (f"청약 가이드 {len(gl_)}편, 청약 가점·특공 소득·취득세·주담대 한도 등 계산기 {len(TOOLS_PAGES.TOOLS)}종, "
           "청약홈 공식 경쟁률·당첨 가점, 월간 청약 결산을 한곳에 모았어요.")
    h = E.get_template("info.html").render(weeks=WEEKS or [], has_scores=HAS_SCORES, guides=gl_[:6], n_guides=len(gl_), gcats=gcats_, tools=TOOLS_PAGES.TOOLS, reports=REPORTS or [],
                                           page_url="/info/", title=t_, desc=ds_, og="/og-default.jpg", crumb=[("홈", "/"), ("청약 정보", "")], nav="info", **common)
    write("/info/", h, t_, ds_, "list", max(n["modified"] for n in notices))

    # 기본 페이지
    pg = E.get_template("page.html")
    for slug, (h1, desc) in BASIC.items():
        vds_ = sorted([n for n in notices if n.get("vd")], key=lambda n: (n["vd"].get("made", ""), n["rcpt"][0] or ""), reverse=True)
        body = E.get_template(f"pages/{slug}.html").render(**common, n_count=len(notices), verdicts=vds_)
        title = f"{h1} · 줍줍알람"
        h = pg.render(h1=h1, body=Markup(body), page_url=f"/{slug}/", title=title, desc=desc, og="/og-default.jpg",
                      crumb=[("홈", "/"), (h1, None)], **common)
        write(f"/{slug}/", h, title, desc, "page")

    # 404
    h = E.get_template("404.html").render(page_url="/404.html", title="페이지를 찾을 수 없어요 · 줍줍알람",
                                          desc="", og="/og-default.jpg", groups=home_groups[:2], **common)
    # 2026-12-11 404는 검색 제외(콘텐츠 없음) → 애드센스 코드 빼기
    h = _ADS_INS.sub("", _ADS_PUSH.sub("", _ADS_SCRIPT.sub("", h)))
    (PUB / "404.html").write_text(mail_off(h))

    # 단지 이름 → 페이지 주소 (시트 스크립트가 스레드 링크·DM에 씀). 공개는 되지만 사이트맵에는 넣지 않음.
    links = []
    for n in notices:
        names = [n["title"], n.get("complex") or ""] + list(n.get("aliases") or [])
        row = next((r for e_, r in items if e_["key"] == n["key"] and r), None)
        if row:
            names.append(row.get("주택명", ""))
        links.append({"key": n["key"], "url": BASE + n["url"], "status": n["status"], "kind": n["kind"],
                      "names": sorted({x for x in names if x}), "rcpt": n["rcpt"],
                      "moved_to": (BASE + n["moved"]["url"]) if n.get("moved") else None})
    (PUB / "links.json").write_text(json.dumps({"built_at": now.isoformat(timespec="seconds"), "links": links},
                                               ensure_ascii=False, separators=(",", ":")))

    # 단지 이름 검색 (2026-11-04 리디자인 7단계) — 브라우저가 /search.json 을 받아 페이지 안에서 바로 거름. 서버·외부 검색 없음.
    #   /search/ 는 noindex · 사이트맵 제외. links.json(시트 스크립트용)은 형식 그대로 둠.
    SORD = {"open": 0, "upcoming": 1, "pre": 2, "waiting": 3, "announced": 4, "released": 5}
    def sprice(n):
        if n["is_pre"]:
            return "예상 " + (n.get("price_short") or n.get("price_text") or "")
        if n["is_rental"]:
            if n.get("houses") and n.get("rent_level"):
                return n["rent_level"]
            rs = n.get("rent_summary") or {}
            return ("보증금 " + money(rs["deposit"]) + (" · 월 " + money(rs["monthly"]) if rs.get("monthly") else "")) if rs.get("deposit") else ""
        return f"{n.get('price_label') or '최고 분양가'} {won(n['max_price'])}" if n.get("max_price") else ""
    sidx = []
    for n, l in zip(notices, links):
        sidx.append({"t": n["title"], "k": n["kind_label"], "a": f"{n['sido']} {n.get('sigungu') or ''}".strip(),
                     "n": " ".join(x for x in l["names"] if x != n["title"]) + " " + (n.get("address") or "") + " " + (n.get("near") or ""),
                     "u": n["url"], "s": n["status"], "r": n["rcpt"], "p": sprice(n)})
    sidx.sort(key=lambda x: (SORD.get(x["s"], 9), x["r"][1] or x["r"][0] or "9999"))
    hubs = [{"t": PAGES[u]["title"].split(" · ")[0].split(" — ")[0], "u": u} for u in PAGES
            if (u.startswith("/region/") or u.startswith("/type/")) and u.count("/") >= 3]
    (PUB / "search.json").write_text(json.dumps({"built_at": now.isoformat(timespec="seconds"), "n": sidx, "h": hubs},
                                                ensure_ascii=False, separators=(",", ":")))
    live_pop = [x for x in sorted(notices, key=lambda x: (x["rcpt"][1] or x["rcpt"][0])) if x["status"] == "open"][:6]
    h = E.get_template("search.html").render(page_url="/search/", title="단지 이름으로 찾기 · 줍줍알람", desc="", og="/og-default.jpg",
                                             pop=live_pop, **common)
    write("/search/", h, "단지 이름으로 찾기 · 줍줍알람", "", "list", index=False)

    # /cp/ 쿠팡 배너 페이지 (2026-11-09 사용자 요청) — 머리글 바로 아래 1:1 다이나믹 배너 하나. noindex · 사이트맵 제외.
    h = E.get_template("cp.html").render(page_url="/cp/", title="추천 상품 · 줍줍알람", desc="", og="/og-default.jpg", noindex=True, **common)
    write("/cp/", h, "추천 상품 · 줍줍알람", "", "page", index=False)

    # 사이트맵·RSS·robots·헤더
    finalize_pages()   # 2026-12-11 애드센스 재심사 구조 개선 ①②
    write_sitemaps(now)
    write_rss(notices, now)
    write_llms()
    (DATA / "img_src.json").write_text(json.dumps(IMG_NEW, ensure_ascii=False, indent=0, sort_keys=True))
    (PUB / "robots.txt").write_text(f"User-agent: *\nAllow: /\nDisallow: /data/\nDisallow: /drafts/\n\nSitemap: {BASE}/sitemap.xml\n")
    (PUB / "_headers").write_text(HEADERS)
    redirects = json.loads((DATA / "redirects.json").read_text()) if (DATA / "redirects.json").exists() else []
    (PUB / "_redirects").write_text("".join(f"{a} {b} 301\n" for a, b in redirects))

    # 청약홈 공고문 받을 목록 (2026-11-04 사용자 결정 — 청약홈 상세는 자동 접속을 막아서, 사용자 Mac의 ego lite 브라우저가
    # 사람처럼 열어 공고문 PDF를 ~/줍줍알람/공고문/<key>.pdf 로 받는다 → ⑦이 Mac 폴더에서 가져와 notice_text로)
    want = []
    for n in notices:
        if n.get("source") != "applyhome" or status_of(n) not in ("open", "upcoming"):
            continue
        url = n.get("source_url") or ""
        if "applyhome.co.kr" not in url:
            continue
        mf = DATA / "notice_files" / f"{n['key']}.json"
        meta = json.loads(mf.read_text()) if mf.exists() else {}
        need = []
        if not (DATA / "notice_text" / f"{n['key']}.txt").exists():
            need.append("notice")
        if not meta.get("pamphlet_none") and not any(x.get("kind") == "pamphlet" for x in meta.get("files", [])):
            need.append("pamphlet")   # 2026-11-04 사용자 결정 "공고문과 팜플렛이 있으면 팜플렛도 받아야 해"
        site_idx = REPO / "photos" / "site" / n["key"] / "index.json"
        if n.get("homepage") and not site_idx.exists() and not meta.get("site_none"):
            need.append("site")   # 2026-11-04 사용자 결정 "공식 홈페이지에서 평면도·단지배치도·동호수배치도·단지 둘러보기도"
        if not need:
            continue
        want.append({"key": n["key"], "title": n["title"], "rcpt": n["rcpt"], "url": url,
                     "homepage": n.get("homepage") or "", "need": need,
                     "save_as": f"{n['key']}.pdf", "pamphlet_as": f"{n['key']}-pamphlet.pdf",
                     "site_as": f"{n['key']}-site.txt", "owner": n.get("developer") or ""})
    want.sort(key=lambda x: x["rcpt"][0])
    wf = DATA / "notice_wanted.json"
    wtxt = json.dumps({"how": "ego lite: need에 notice가 있으면 url(청약홈)에서 '모집공고문' PDF → ~/줍줍알람/공고문/<save_as>, pamphlet이 있으면 청약홈·homepage(분양 홈페이지)에서 팸플릿·카탈로그 PDF → ~/줍줍알람/공고문/<pamphlet_as>(여러 개면 -pamphlet2.pdf…), 어디에도 없으면 notice_import.py --no-pamphlet <key>. site가 있으면 homepage에서 평면도·단지배치도·동호배치도·조감도·커뮤니티·단지 둘러보기 그림의 원본 주소(가장 큰 것)를 AI열 형식으로 ~/줍줍알람/공고문/<site_as>에 적고 notice_import.py --site로 받음(그림이 없으면 --no-site <key>). 캡차·차단 화면이면 멈추고 건너뜀(우회 금지).",
                       "items": want}, ensure_ascii=False, indent=1)
    if not wf.exists() or wf.read_text() != wtxt:
        wf.write_text(wtxt)

    # 고아 공고 이미지 폴더 정리 (페이지가 없는 apt/ 폴더는 이미지뿐이면 남겨둠 — 지우지 않음)
    errs = check(notices)
    report = {"built_at": now.isoformat(timespec="seconds"), "today": TODAY.isoformat(), "pages": len(PAGES),
              "notices": len(notices), "problems": problems, "errors": errs,
              "seo_gaps": {k: [f"{a} ({b:,})" for a, b in v] for k, v in SEO_GAPS.items()},
              "sheet_assets": {n["key"]: n["_sheet_assets"] for n in notices if n.get("_sheet_assets")},
              "plan_untyped": PLAN_UNTYPED}
    (SITE / "build-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    if not a.no_state:
        (DATA / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=1, sort_keys=True))
    print(f"pages {len(PAGES)} · notices {len(notices)} · problems {len(problems)} · errors {len(errs)}")
    for p in problems:
        print("  ", *p)
    for e_ in errs:
        print("  ERROR", e_)
    sys.exit(1 if errs else 0)


BASIC = {
    "editor": ("줍줍알람 편집팀 최수빈", "줍줍알람 공고 페이지의 '줍줍알람 판단'과 한마디를 쓰는 편집팀 최수빈 소개. 무엇을 확인하고 어떤 기준으로 판단하는지, 최근에 쓴 판단 목록."),
    "about": ("소개·작성 원칙", "줍줍알람이 누구이고 어떤 공식 데이터로 청약 공고·경쟁률·당첨 가점을 정리하는지, 시세 차이와 좋음·보통·주의 판정, 계산기·월간 결산을 어떻게 만드는지 설명해요."),
    "sources": ("데이터 출처", "청약홈·LH·마이홈 공공데이터, 국토부 실거래가, 지도, 단지 이미지 등 줍줍알람이 쓰는 자료의 출처와 이용 조건."),
    "privacy": ("개인정보 처리방침", "줍줍알람 사이트의 개인정보 처리방침. 수집하는 정보, 쿠키, 방문 통계, 문의 방법."),
    "terms": ("이용약관", "줍줍알람 사이트 이용약관. 정보 제공 목적, 책임의 한계, 저작권."),
    "contact": ("문의·오류 제보", "줍줍알람에 문의하거나 공고 정보의 오류를 알려주는 방법."),
    "advertise": ("분양 광고 문의", "줍줍알람 인스타그램 릴스·스레드·사이트 분양 단지 광고 문의 — contact@jupjupalarm.com"),
}

HEADERS = """/*
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
  X-Frame-Options: SAMEORIGIN
  Permissions-Policy: interest-cohort=()
  Strict-Transport-Security: max-age=31536000
/style.*.css
  Cache-Control: public, max-age=31536000, immutable
/np.*.css
  Cache-Control: public, max-age=31536000, immutable
/apt/*/*.webp
  Cache-Control: public, max-age=604800
/favicon.*
  Cache-Control: public, max-age=604800
/links.json
  Cache-Control: public, max-age=300
  Access-Control-Allow-Origin: *
"""


# 2026-12-11 사용자 결정(애드센스 재심사 구조 개선 ①②):
#   ① 검색 제외(noindex) 페이지에는 애드센스 코드를 넣지 않는다 — 분석 없는 얇은 페이지를 심사 대상에서 뺌.
#   ② 색인 페이지에서 검색 제외 공고(/apt/…)로 가는 링크는 걸지 않는다(줄은 그대로 보이고 링크만 뺌).
#      지난 공고는 월별 청약 일정(/schedule/YYYY-MM/) 한곳에서만 링크로 연다. 공고 페이지 자체는 그대로 열림.
_ADS_SCRIPT = re.compile(r'<script async src="https://pagead2\.googlesyndication\.com/pagead/js/adsbygoogle\.js[^"]*"[^>]*></script>\n?')
_ADS_PUSH = re.compile(r"<script>document\.querySelectorAll\('ins\.adsbygoogle'\)[^<]*</script>\n?")
_ADS_INS = re.compile(r'<div class="[^"]*\bad-g\b[^"]*"><ins class="adsbygoogle"[^>]*></ins></div>|<div class="np-ad-s"><ins class="adsbygoogle[^>]*></ins></div>')
_APT_A = re.compile(r'<a\b([^>]*?)\shref="(/apt/[^"#?]+/)(#[^"]*)?"')


def finalize_pages():
    noidx = {u for u, p in PAGES.items() if not p["index"]}
    cut_links = cut_ads = 0
    for url, p in PAGES.items():
        h0 = h = p["html"]
        if url in KEEP_INDEXED:
            h = _ADS_INS.sub("", _ADS_PUSH.sub("", _ADS_SCRIPT.sub("", h)))
        if not p["index"] or 'name="robots" content="noindex"' in h:
            h = _ADS_INS.sub("", _ADS_PUSH.sub("", _ADS_SCRIPT.sub("", h)))
            cut_ads += h != h0
        elif not re.fullmatch(r"/schedule/\d{4}-\d{2}/", url):
            def un(m):
                nonlocal cut_links
                if m.group(2) in noidx:
                    cut_links += 1
                    return f'<a{m.group(1)} data-past="1"'
                return m.group(0)
            h = _APT_A.sub(un, h)
        if h != h0:
            p["html"] = h
            f = PUB / url.lstrip("/") / "index.html" if url.endswith("/") else PUB / url.lstrip("/")
            f.write_text(nowrap_units(h))
    print(f"finalize: 광고 코드 뺀 검색 제외 페이지 {cut_ads}쪽 · 뺀 링크 {cut_links}개")


def write_llms():
    """llms.txt (2026-12-25 사용자 결정) — AI가 읽을 안내. 검색 대상 페이지만, 사이트맵과 같은 기준으로 만든다. 구글은 쓰지 않는다고 밝혔다."""
    sec = [("청약 일정·목록", lambda u: re.match(r"/(schedule/this-week|type|region|competition|scores|lotto|mujeonwi-watch|cheongyak)/", u)),
           ("단지별 분양 기록 (첫 분양부터 무순위까지)", lambda u: u.startswith("/after/")), ("공고 (일정·분양가·자격·분석)", lambda u: u.startswith("/apt/")),
           ("데이터 분석 칼럼", lambda u: u.startswith(("/analysis/", "/report/"))), ("상황별 풀이", lambda u: u.startswith("/case/")),
           ("청약 가이드", lambda u: u.startswith("/guide/")), ("계산기", lambda u: u.startswith("/tools/")), ("운영 원칙·출처", lambda u: u in ("/about/", "/sources/", "/editor/"))]
    clean = lambda s: re.sub(r"\s+", " ", html.unescape(s or "")).strip()
    out = ["# 줍줍알람 (jupjupalarm.com)", "", "> 서울·경기·인천 아파트 청약, 무순위(줍줍), 공공임대 공고를 청약홈·LH·국토교통부 공식 데이터로 정리하고 분석하는 한국어 사이트예요.", "",
           "- 분양가·일정·경쟁률은 청약홈 공공데이터, 실거래는 국토교통부 자료예요. 공고마다 기준 날짜와 출처를 적어요.",
           "- 글은 AI가 쓰고 다른 AI가 원자료와 대조해요. 책임자는 최수빈이에요.",
           "- 청약 조건은 정정될 수 있으니 인용할 때 기준 날짜를 함께 적고, 신청 전에는 공식 공고문을 봐야 해요.", f"- 사이트맵: {BASE}/sitemap.xml · RSS: {BASE}/rss.xml"]
    for name, ok in sec:
        us = sorted((u for u, p in PAGES.items() if p["index"] and ok(u)), key=lambda u: (PAGES[u]["lastmod"] or "", u), reverse=True)
        if us:
            out += ["", f"## {name}", ""] + [f"- [{clean(PAGES[u]['title']).replace(' · 줍줍알람', '')}]({BASE}{u}): {clean(PAGES[u]['desc'])}" for u in us]
    (PUB / "llms.txt").write_text("\n".join(out) + "\n")


def sync_modified(url, lm):
    """글의 구조화 데이터 dateModified를 사이트맵 lastmod와 같은 날로 (2026-12-27 SEO 점검 — 둘이 다르면 검색엔진이 수정일을 믿지 않는다)."""
    f = PUB / url.lstrip("/") / "index.html"
    s = f.read_text()
    t = re.sub(r'("dateModified":\s*")[^"]*(")', lambda m: m.group(1) + lm + m.group(2), s)
    if t != s:
        f.write_text(t)


def write_sitemaps(now):
    groups = {"apt": [], "list": [], "page": []}
    # 2026-12-11: 수정 날짜가 없는 페이지(소개·약관·허브)는 본문(<main>) 해시가 바뀐 날을 lastmod로 (data/page_lastmod.json)
    lmf = DATA / "page_lastmod.json"
    seen = json.loads(lmf.read_text()) if lmf.exists() else {}
    for url, p in PAGES.items():
        if p["index"]:
            lm = p["lastmod"]
            if not lm:
                m = re.search(r"(?is)<main\b[^>]*>(.*)</main>", p["html"])
                hsh = hashlib.sha1((m.group(1) if m else p["html"]).encode()).hexdigest()[:12]
                if url not in seen or seen[url][0] != hsh:
                    seen[url] = [hsh, now.date().isoformat()]
                lm = seen[url][1]
            groups[p["kind"]].append((url, lm))
            if p["kind"] != "apt":
                sync_modified(url, lm)
    lmf.write_text(json.dumps(seen, ensure_ascii=False, indent=1, sort_keys=True))
    files = {"apt": "sitemap-apt.xml", "list": "sitemap-list.xml", "page": "sitemap-guide.xml"}
    latest = {}
    for k, f in files.items():
        lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
        for url, lm in sorted(groups[k]):
            lines.append(f"<url><loc>{BASE}{xesc(url)}</loc>" + (f"<lastmod>{lm}</lastmod>" if lm else "") + "</url>")
        lines.append("</urlset>")
        (PUB / f).write_text("\n".join(lines) + "\n")
        latest[f] = max([lm for _, lm in groups[k] if lm], default=now.isoformat(timespec="seconds"))
    idx = ['<?xml version="1.0" encoding="UTF-8"?>', '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for f, lm in latest.items():
        idx.append(f"<sitemap><loc>{BASE}/{f}</loc><lastmod>{lm}</lastmod></sitemap>")
    idx.append("</sitemapindex>")
    (PUB / "sitemap.xml").write_text("\n".join(idx) + "\n")


def rfc_dt(iso):
    """'2026-10-29'(가이드)·'2026-11-02T20:42:02+09:00'(공고) → 시간대 있는 datetime (날짜만이면 9시 KST)"""
    t = dt.datetime.fromisoformat(iso if "T" in iso else iso + "T09:00:00")
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone(dt.timedelta(hours=9)))


def write_rss(notices, now):
    # 공고 최근 30건 + 가이드 칼럼 전부 (2026-11-02 — 처음엔 공고만 넣어 가이드가 빠져 있었음)
    items = [{"title": n["page_title"], "url": n["url"], "desc": n["desc"], "date": n["modified"]}
             for n in sorted((n for n in notices if PAGES.get(n["url"], {}).get("index")), key=lambda n: n["modified"], reverse=True)[:30]]   # 검색 제외 공고는 빼고
    items += [{"title": p["title"], "url": u, "desc": p["desc"], "date": p["lastmod"]} for u, p in PAGES.items()
              if p["index"] and p["lastmod"] and re.fullmatch(r"/(after|case|analysis)/[^/]+/", u)]   # 2026-12-25 단지 기록·풀이·칼럼도
    for g in GUIDES.load():
        u = f"/guide/{g['slug']}/"
        if u in PAGES:   # 실제로 발행된 칼럼만
            items.append({"title": PAGES[u]["title"], "url": u, "desc": PAGES[u]["desc"], "date": g.get("published") or g.get("checked")})
    items.sort(key=lambda x: rfc_dt(x["date"]), reverse=True)

    def rfc(iso):
        return rfc_dt(iso).strftime("%a, %d %b %Y %H:%M:%S %z")
    out = ['<?xml version="1.0" encoding="UTF-8"?>', '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>',
           "<title>줍줍알람</title>", f"<link>{BASE}/</link>", "<description>무순위·청약 공고를 공식 데이터로 정리해요</description>",
           "<language>ko</language>", f'<atom:link href="{BASE}/rss.xml" rel="self" type="application/rss+xml"/>',
           f"<lastBuildDate>{rfc(now.isoformat())}</lastBuildDate>"]
    for n in items:
        out.append(f"<item><title>{xesc(n['title'].replace(' · 줍줍알람', ''))}</title><link>{BASE}{n['url']}</link>"
                   f"<guid isPermaLink=\"true\">{BASE}{n['url']}</guid><description>{xesc(n['desc'])}</description>"
                   f"<pubDate>{rfc(n['date'])}</pubDate></item>")
    out.append("</channel></rss>")
    (PUB / "rss.xml").write_text("\n".join(out) + "\n")


def check(notices):
    """기획안 '검사 체크리스트' 자동 확인."""
    errs = []
    seen_t, seen_d = {}, {}
    for url, p in PAGES.items():
        if not p["index"]:
            continue
        if p["title"] in seen_t:
            errs.append(f"title 중복: {url} = {seen_t[p['title']]}")
        seen_t[p["title"]] = url
        if p["desc"]:
            if p["desc"] in seen_d:
                errs.append(f"description 중복: {url} = {seen_d[p['desc']]}")
            seen_d[p["desc"]] = url
        hx = p["html"]
        if f'<link rel="canonical" href="{BASE}{url}">' not in hx:
            errs.append(f"canonical 없음/다름: {url}")
        if hx.count("<h1") != 1:
            errs.append(f"H1 개수 {hx.count('<h1')}: {url}")
        for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', hx, re.S):
            try:
                json.loads(m.group(1))
            except Exception as ex:
                errs.append(f"JSON-LD 오류 {url}: {ex}")
        for m in re.finditer(r'<img [^>]*>', hx):
            tag = m.group(0)
            for attr in ("width=", "height=", "alt="):
                if attr not in tag:
                    errs.append(f"img {attr} 없음: {url} {tag[:60]}")
    # 내부 링크
    exist = set(PAGES) | {"/404.html"}
    for url, p in PAGES.items():
        for m in re.finditer(r'href="(/[^"#]*)"', p["html"]):
            h = m.group(1)
            if "?" in h:
                if h.startswith("/tools/"):   # 계산기에 값 넘기기 (2026-11-20) — rel=nofollow + 계산기 canonical
                    h = h.split("?")[0]
                else:
                    errs.append(f"주소에 ? : {url} → {h}")
            if h.endswith("/") and h not in exist:
                errs.append(f"깨진 링크: {url} → {h}")
            elif not h.endswith("/") and not (PUB / h.lstrip("/")).exists() and not (PUB / url.lstrip("/") / h).exists():
                errs.append(f"없는 파일: {url} → {h}")
        for m in re.finditer(r'src="([^":]+)"', p["html"]):
            s = m.group(1).split("?")[0]  # ?v= 캐시 무효화 꼬리는 떼고 확인
            base = PUB / url.lstrip("/") if url.endswith("/") else (PUB / url.lstrip("/")).parent
            f = PUB / s.lstrip("/") if s.startswith("/") else base / s
            if not f.exists():
                errs.append(f"없는 이미지: {url} → {s}")
    # 화면 숫자 = 데이터
    for n in notices:
        hx = PAGES[n["url"]]["html"]
        if n.get("max_price") and not n["is_pre"] and not n["is_rental"] and won(n["max_price"]) not in hx:
            errs.append(f"최고가 표시 누락: {n['url']}")
    return errs


if __name__ == "__main__":
    main()
