# jupjup-cards — 줍줍알람 카드뉴스 이미지 저장소

이 저장소는 인스타그램 카드뉴스 JPG를 만들고 공개 주소로 제공하는 곳이다.
인스타 API는 공개 이미지 주소만 받기 때문에, 여기 올린 JPG의
`https://raw.githubusercontent.com/jupjup-alarm/jupjup-cards/<브랜치>/cards/<slug>/NN.jpg` 주소를
구글시트 '오늘의 발행 플랜' S열에 넣으면 시트 스크립트가 게시한다.

## 구조
- `render.py` — 카드 원고(JSON) → `cards/<slug>/NN.jpg`, `preview.jpg`, `manifest.json`, `dc/*.dc.html`
- `specs/<slug>.json` — 카드 원고
- `templates/char_*.svg` — 종이 캐릭터 (surprise=깜짝, happy=신남, wink=윙크, closing=마무리)
- `fonts/` — Pretendard (OFL) — 카드뉴스(render.py)·릴스 본편(reel.py)·릴스 썸네일(thumb.py)·사이트 공유 썸네일(site/og.py) 모두 Pretendard (2026-11-03 사용자 결정). 큰 제목은 Pretendard Black(`Pretendard Display`). Black Han Sans·Noto Sans KR은 예전 게시물 재현용으로만 남김
- `maps/` — 시트 스크립트가 올리는 네이버 지도 이미지
- `photos/` — 시트 스크립트가 올리는 단지 사진 ('청약조사' W열 → AA열), 평면도 `photos/plan-…` (AB열 → AC열), 배치도 `photos/layout-…` (AD열 → AE열), 동호배치도 `photos/dongho-…` (AF열 → AG열) — 배치도·동호배치도는 사이트(jupjupalarm.com) 공고 페이지용, AH열은 공식 홈페이지 주소
- `photos/site/<key>/` — 분양 홈페이지 자료 (2026-11-02): ① 조사 담당이 `tools/site_assets.py`로 홈페이지를 훑고 고른 이미지 주소를 '청약조사' AI열(홈페이지 자료, 첫 줄 `key: …`)에 적으면, ④·⑦이 `python3 tools/site_photos.py --text "<AI열>"`로 받는다 → `<분류>-….jpg`(birdseye 조감도·siteplan 단지배치·dongho 동호배치·plan 평면·community 커뮤니티·interior 인테리어), `index.json`(분류·label·w·h·photo 여부·E모델하우스 링크), `contact.jpg`(미리보기). 출처 문구 "이미지: <사업주체> 분양 홈페이지 · 실제와 다를 수 있음".
- `mapgen.py`, `data/` — 대체용 경계 지도 (통계청 SGIS 2018 행정구역 경계, 공공누리 제1유형)

- `tools/collect.py` — ⓪ 단지 그림 수집기 (모델 없음): 새 행부터 하루 6곳, 자바스크립트 홈페이지는 브라우저로, 'Ⅰ·Ⅱ단지 고르기' 안내 화면은 이 단지 주소로 따라감, 홈페이지 팸플릿 PDF·공고문 PDF 그림(`pamphlets/<key>/hp|notice/`), 0장이면 다음 날 다시(최대 3번), `--zero-only`는 ⑦ 직전 재수집. 쓸 그림 0장 단지는 assets_map `usable: 0`·`why` → '작업대상' 탭 '그림 0장'으로 ① 조사가 손으로 (2026-11-11). 사이트는 검수 `ok: false` 그림을 쓰지 않는다.
- 2026-12-24 수집 개선: ① LH 공고 주소에 panId만 있으면 LH가 '비정상적인 경로' 오류 화면(200)을 줘서 그림 0장이었음 → `lh_files.full_url()`이 시트 내보내기(lh.json·myhome.json)의 전체 주소로 바꿔 받음 ② LH 공고 첨부 '팸플릿' PDF의 큰 그림을 `pamphlets/<key>/lh/`로 뽑아 index에 팸플릿으로 등록 (빈 그림·그라데이션·흑백 마스크는 `notice_import._junk`로 거름) ③ '분양광고문.pdf'도 공고문으로 분류 ④ `collect.py --force-lh`: 오늘 이미 확인했어도 그림 8장 미만이면 LH 다시. ⑤ 팸플릿 PDF 그림은 `pdfimages -png`로 뽑는다 — `-j`는 인쇄용 CMYK 조감도가 색 반전(검은 그림)으로 나옴.
- 2026-12-24 추가: 쿠키 확인 화면이 있는 홈페이지는 브라우저가 화면에 띄우며 받은 그림을 그대로 저장(site_assets.py). LH 정정공고는 최신 것부터, panId 없는 LH 분양 행은 지구+블록 이름으로 `lh.json`에서 찾음. 0장 단지는 `CRAWL_V`를 올리면 한 번 더 훑음. 접속을 거절하는 홈페이지(403·502)는 우회하지 않음.
- 2026-12-24 확인: 파이썬 TLS가 못 맞추는 홈페이지(힐스테이트 `WRONG_SIGNATURE_TYPE`)는 `site_assets.CurlSession`이 curl로 받음(인증서 검증 그대로). 브랜드 홈페이지는 스톡·다른 단지 사진이 섞이고 블록 조감도가 '기타'로 빠질 수 있으니 접촉 시트로 확인. **공고문 PDF에는 쓸 그림이 없음**(LH 43·46쪽, 민영 88쪽 확인 — 주택전시관 약도뿐) → 그림은 팸플릿 PDF·홈페이지에서.
- 2026-12-24 그림 질: `collect.junk_reason()`이 로고·단색·무늬·긴 띠를 받기 전에 거름(검수된 640장으로 맞춘 규칙 — 규칙을 늘릴 땐 검수본으로 오탐 0인지 확인). '기타'로 빠진 큰 사진은 조감도가 2장 미만일 때 `etc-auto-N.jpg`(`ok: false, pending: true`)로 두고 review.py가 보여 줌. assets_map의 `pics`(공고문 화면 뺀 쓸 그림)·`unchecked`·`pending`을 jupjup-runner digest.py가 읽어 '작업대상' ② 줄에 '릴스 가능/X'로 적음.
- 2026-12-24 점검: 수집 규칙을 고치면 `python3 tools/test_photos.py`(네트워크 없음, 몇 초)를 돌릴 것 — tools/ 가 바뀌면 GitHub에서도 자동으로 돎. 쿠키 확인 홈페이지는 그림 자리에도 가끔 HTML을 주므로 site_assets가 그 페이지를 한 번만 새로고침함.
- `tools/review.py` — ⓪ 사진 검수 (2026-11-14, API 검수 대신 정기 작업이 눈으로): `list`로 아직 안 본 그림의 번호 붙은 접촉 시트 → 판정 JSON → `apply`로 index.json에 checked·ok·name_shown·full. 홈페이지·위키미디어·팸플릿 그림은 써도 된다 (사용자 결정 2026-11-14) — 사이트는 검수 전에도 쓰고, 검수에서 `ok: false`(다른 단지 그림·빈 그림·장식·스톡·인증서)로 표시된 것만 뺀다.
- `tools/notice_check.py` — LH 공고문 대조 (2026-12-24): `<key> 원고.txt`(③)·`--plan`(④)·`--apt <key>`(⑦). 마감 시각·금액·모집 인원·주거약자용 물량이 공고문과 다르면 **경고만**. 시각은 공고문 값(LH 시스템의 16:10·16:05 아님). 고치면 `python3 tools/test_notice_check.py`.
- `tools/contact.py` — 접촉 시트 (2026-11-09): 사진 후보·카드 장·영상 프레임·스크린샷을 번호 붙여 한 장으로 → 그 한 장만 Read로 열고, 문제 있는 번호만 원본을 연다 (`python3 tools/contact.py cards/<slug> -o /tmp/c.jpg`, 영상은 `reels/<slug>/reel.mp4 --every 1.5`).

## 원고(JSON) 형식
```json
{
  "slug": "2026-10-24-gyeonggi-happyhouse",      // 영문 소문자·숫자·하이픈만 (주소에 들어감)
  "title": "단지명",
  "series": "임대알람",                          // 줍줍알람 | 강남로또 | 내집마련 | 임대알람 | 주거꿀팁 | 이번주청약
  "cards": [
    {"type": "cover", "chips": ["임대알람", "청약통장 필요없음"], "lines": ["월세", "3만원대부터"],
     "highlight": "3만원대", "sub": "서브 카피 한 줄", "face": "신남"},
    {"type": "info", "eyebrow": "자격", "title": "누가 넣을 수 있나요?",
     "rows": [["대상", "무주택세대구성원"], ["통장", "필요없음"]],
     "text": "선택: 행 아래 문장", "note": "선택: ※ 보도 기준, 공고 확인 후 업데이트"},
    {"type": "check", "title": ["이것만은", "꼭 확인하세요"],
     "items": [["굵은 줄", "설명 줄"], ["…", "…"]], "note": "선택"},
    {"type": "closing", "lines": ["저장해두고", "일정 놓치지 마세요"], "highlight": "일정"}
  ]
}
```
- cover: `lines`는 2줄 권장, 한 줄 6~7자 이내 (넘치면 자동으로 글자가 줄어듦). `chips` 첫 칸은 시리즈 태그(괄호 없이), 둘째 칸은 문턱 태그(선택).
- **실사 표지**: '청약조사' AA열에 `photos/…jpg`(png·webp)가 있으면 cover에 `"photo": "photos/…"`, `"photo_credit": "이미지: <X열 출처 기관> 제공 조감도 · 실제와 다를 수 있음"`(실사진이면 "이미지: <출처> · <라이선스>")을 넣는다. 위쪽은 사진, 아래는 시리즈 색 위에 큰 글자. 사진에서 단지가 잘리면 `"photo_pos": "center 30%"`처럼 조정. AA열이 비었거나 "없음"·"사용 불가"·"사진 실패"면 photo 없이 기본 표지. 파일이 없으면 warnings에 `PHOTO:`가 나오고 기본 표지로 대체된다.
  - 사진 출처 우선순위(사용자 결정 2026-10-25): ① 공공누리 1유형(정책브리핑·국토부·LH 보도자료) ② 위키미디어 커먼즈 CC BY·BY-SA ③ 사업주체 공식 홍보 이미지(LH청약플러스 '단지조감도' 탭·팸플릿·분양 홈페이지 조감도). 공공누리 2·3·4유형, CC NC·ND, 네이버·카카오·구글 로드뷰·지도 캡처, 블로그·카페·부동산 앱 사진은 쓰지 않는다.
- **꽉 찬 실사 표지** (2026-10-27, @donnamu_grow 참고 — 첫 장은 항상 실사): cover에 `"photo_style": "full"`을 주면 사진이 카드 전체를 채우고 아래만 어둡게, 흰 글씨 2줄 + 칩 + 서브 (종이 캐릭터 없음). 사진 후보는 '오늘의 발행 플랜' AC열 `photos/mood/…jpg`(시트 스크립트가 AB열 검색어로 Pixabay/Pexels에서 받음 — 무료·출처 표기 불필요라 photo_credit 없이)와 단지 조감도(AA열, 이때는 photo_credit 유지) 중 가장 눈에 띄는 것. 표지는 주목용이라 실제 단지가 아니어도 됨 (사용자 결정).
- **근거 한 줄 + 둘째 줄 강조 (주비서식, 2026-11-02 사용자 결정)**: cover에 `"basis": "<③ 원고 1장의 '근거:' 줄 그대로>"`를 넣으면 칩 아래·메인 위에 작은 근거 한 줄(한 줄 고정, 넘치면 자동 축소)이 들어가고, 메인 둘째 줄 전체가 강조색이 된다(`accent_line` 기본 2, 다른 줄이면 `"accent_line": 1`). '서브:' 줄은 `sub`에 — 근거를 sub에 넣지 말 것. 릴스 hook도 같은 `basis`·`accent_line`.
- info: `rows`는 2~4개. 값이 길면 자동 줄바꿈되고, 원하는 곳에서 끊으려면 값에 `\n`을 넣는다. `title`은 문자열 또는 줄 배열.
- check: `items` 최대 3개.
- week (주간 일정 목록, 이번주청약용): `{"type": "week", "title": "10/27 ~ 10/29", "items": [{"date": "10/27", "dow": "월", "series": "줍줍알람", "name": "단지명", "point": "한 줄 포인트"}]}` — 한 장에 최대 4건, 넘치면 장을 나눈다. 표지는 `chips: ["이번주청약", "10/27 ~ 11/02"]`.
- map (위치 지도): `{"type": "map", "eyebrow": "위치", "title": "어디에 있냐면요", "sido": "서울", "sigungu": "강동구", "dong": "강일동", "label": "강일동", "address": "서울 강동구 강일동 고덕강일3단지", "rows": [["가까운 역", "…"]]}`
  - **네이버 지도 우선**: 시트 스크립트가 '청약조사' 주소로 네이버 지도(길·역 표시)를 받아 `maps/xxxx.png`로 이 저장소에 올리고, '청약조사' Y열에 그 경로를 적는다. Y열에 `maps/…png`가 있으면 카드에 `"image": "maps/…png"`를 넣어라 (출처 "© NAVER Corp."가 자동으로 들어감). 렌더링 전에 반드시 `git pull --rebase origin main`으로 최신 지도를 받아라.
  - Y열이 비었거나 "주소 못 찾음"·"지도 실패"면 `image` 없이 아래 경계 지도로 그린다.
  - 경계 지도: 통계청 SGIS 2018 행정구역 경계(공공누리 1유형)로 오프라인 렌더링한다. 지도 하단 출처 문구는 자동으로 들어간다.
  - `dong`은 **행정동** 이름이다. 공고문 주소의 법정동(예: 박촌동)이 행정동 목록에 없으면 렌더링 warnings에 그 시군구의 행정동 후보가 나온다. 웹 검색("○○동 행정동")으로 관할 행정동을 찾아 `dong`에 넣고, `label`에는 "박촌동 일대"처럼 사람들이 아는 이름을 쓴다.
  - 행정동을 끝내 못 정하면 `dong`을 빼라 (시군구만 강조된다).
  - 단지가 여러 곳(예: 24개 단지 모집)이거나 생활정보·주간 일정이면 지도 카드를 넣지 않는다.
  - `rows`는 최대 2개 (가까운 역 등, 원고에 있는 사실만).
- plan (평면도): `{"type": "plan", "eyebrow": "평면도", "title": "84A 이렇게 생겼어요", "image": "photos/plan-….jpg", "rows": [["공급", "일반 19·특공 53세대"], ["최고 분양가", "5억7,026만원"]], "credit": "이미지: LH 제공 평면도 · 실제와 다를 수 있음"}` — 가격 장 바로 뒤에 1~2장(주력 타입). rows 최대 2개, 값은 '청약홈API' 탭·원고 숫자 그대로.
  - 이미지 출처: '청약조사' AC열 `photos/plan-…` (분양 홈페이지 평면 이미지를 시트 스크립트가 받아둔 것)만 쓴다. AC열이 비었거나 "없음"·"실패"면 평면도 카드를 **빼고** 만든다 (사용자 결정 2026-10-26: 팸플릿 PDF는 올리지 않음). 반드시 Read로 열어 타입명이 맞는지 확인.
  - credit은 X열 출처(사업주체)로: "이미지: <사업주체> 제공 평면도 · 실제와 다를 수 있음".
- **홈페이지 사진 카드** (2026-11-02): plan 카드는 평면도 말고도 `photos/site/<key>/`의 커뮤니티·조감도·동호배치도에 쓸 수 있다. 사진(index.json `photo: true` — 커뮤니티·조감도 컷)은 `"fit": "cover"`(칸을 꽉 채움, 선택 `"pos": "center 40%"`), 그림(평면·배치·동호·커뮤니티 평면)은 fit 없이. 예: `{"type":"plan","eyebrow":"커뮤니티","title":"단지 안에 이런 게 있어요","image":"photos/site/2026940241/community-2.jpg","fit":"cover","credit":"이미지: <사업주체> 분양 홈페이지 · 실제와 다를 수 있음"}`
- 원고의 문구·숫자는 바꾸지 말 것. 칸 배치만 정리한다.

## 3D 동네 화면 — `tools/place3d.py` (2026-12-26 사용자 결정 "위성지도 같은 퀄리티 말고")
- 실제 지형·건물·도로 자료(Overture Maps·OpenStreetMap, AWS 높이 자료)로 동네를 3D로 세우고 Blender(CPU)로 그린다. 키·요금 없음. 준비: `python3.13 -m pip install --break-system-packages bpy pyarrow shapely mapbox_earcut numpy pillow`
- `python3.13 tools/place3d.py init <key> <경도,위도> [--built] [--look dusk]` → `specs/place3d/<key>-clip·near·side.json` (가까운 역 이름·카메라 자동). 그림 한 장 약 1분(`--jpg`), 4초 영상 12~18분(`--mp4`, 끊기면 같은 명령으로 이어서). **한 번에 하나만** (메모리).
- 우리 단지는 이미 지어졌으면 주황색 건물(`--built`), 아니면 빛나는 땅으로만 표시 — 없는 아파트 동을 지어내지 않는다. 칠해진 곳이 정말 우리 단지인지 네이버 지도로 꼭 확인.
- 실제 항공사진 입히기 (2026-12-26): 설정에 `"aerial"`(국토지리정보원 항공사진 조각과 EPSG:5179 범위)과 `"look": "day"`를 주면 땅·지붕·나무 자리가 실제 사진으로 바뀐다. 사진은 정식으로 내려받거나 인증키로 받은 것만 게시물에 쓴다(출처 "항공사진 국토지리정보원" 필수, 원본 파일은 저장소에 올리지 않는다). 완성 그림의 인스타 게시와 해외 서버 처리는 대장이 국토지리정보원에 전화로 확인함(12/26, 가능). 건물 옆면은 그린 것이다.
  - 받는 법(키 없이, 2026-12-26 대장과 해 봄): 국토정보플랫폼 통합지도검색에서 1:5,000 도엽번호(예: 37608088)로 검색 → '정사영상' 탭 → 최신 연도 체크 → 다운로드. 로그인·생년월일·준수사항 동의는 대장이 직접, 사용목적은 사실대로 "콘텐츠 제작". 맥의 INNORIX로 받는다. map.ngii.go.kr 은 클라우드에서 접속이 막혀 있다.
  - 절반(0.5m)으로 줄인 도엽 jpg와 `index.json`(`img`·`box`·`crs` — 받은 정사영상은 EPSG:5186)을 `~/.cache/ngii/`에 두고 설정에 `"aerial": "~/.cache/ngii", "look": "day", "exposure": 0.05~0.45`(그늘진 쪽을 보는 그림은 높게). 이미 받은 도엽 12장은 대장 맥 `줍줍알람/항공사진/작업용/`에 있다(공덕·아현·신정·성수·반포·역삼 둘레). 없는 동네는 새로 받아야 한다.
- 출처 필수: `3D 그림 · 실제와 다를 수 있음 · © OpenStreetMap·Overture Maps`. 높이 자료가 없는 건물은 어림한 높이, 최근 새로 지은 단지는 자료에 없을 수 있음. 구글어스 화면은 상업·홍보에 쓸 수 없어 금지, 위성사진(photos/sat/)도 릴스 풀화면에 쓰지 않는다.
- 릴스에서 움직이는 컷: story 장면 shots에 `{"img": "….jpg", "clip": "….mp4", "credit": …}`. 그 장면에 clip 하나만 넣으면 끊지 않고 이어서 나온다 (크롬 없는 세션은 img로).
- 캐러셀(단지 여러 곳 임대 공고, 주 2편·4편 시험)은 `specs/2026-12-28-sh-happyhouse-486.json`처럼 — 표지 3D 동네 그림(항공사진이 있으면 낮, 없으면 노을) + 단지마다 `plan` 카드. S열에는 manifest의 jpg 주소들(카드 영상으로 바꾸지 않음).

## 렌더링
- 실행 환경 (2026-11-14): 클라우드 세션 기본 python3는 3.11 — reel.py·render.py는 3.11에서도 돌게 유지할 것 (f-string 안에 따옴표·역슬래시 금지, 3.12 전용 문법 쓰지 않기). Playwright가 "Executable doesn't exist … chromium_headless_shell-NNNN"으로 멈추면 설치된 Playwright와 /opt/pw-browsers의 크로미움 버전이 다른 것 — 임시 폴더에 /opt/pw-browsers/* 를 링크하고 없는 번호 이름을 설치된 번호로 링크한 뒤 `PLAYWRIGHT_BROWSERS_PATH=<그 폴더>`로 실행 (`playwright install` 금지).
```bash
source tools/setup_env.sh   # 2026-11-30: 환경 자동 정리 (pip는 python3.13용이라 `python3 -m pip`로 깔고, Playwright 크로미움 번호 링크까지). reel.py는 SETUP_TORCH=1 을 앞에 붙여서. Bash 호출마다 셸이 새로 뜨면 PLAYWRIGHT_BROWSERS_PATH=/tmp/pwb 를 명령 앞에 붙인다
python3 render.py specs/<slug>.json
```
- 크롬·torch 자동 준비 (2026-12-24): reel.py·thumb.py가 `tools/render_env.py`로 크롬(/opt/pw-browsers 포함)을 직접 찾고, 확대할 그림이 있는데 torch가 없으면 클라우드 세션에서 한 번 설치한다 — 환경변수·setup_env.sh를 빠뜨려도 크롬으로 그리고 확대함. 확대는 한 장에 1~2분, 그 뒤 렌더 약 1분이라 백그라운드로 돌릴 것. 사이트 390px 점검은 `python3 site/tools/shot390.py apt/<key>`, 바뀐 공고 자동 처리는 `python3 site/tools/changed.py --auto`.
- 크롬 없는 세션 (2026-12-12): reel.py·thumb.py는 크롬(Playwright 브라우저)이 없으면 자동으로 Pillow 판(`reel_pil.py`·`thumb_pil.py`)으로 그린다 — 브라우저를 깔거나 띄우지 말 것. 강제로 고르려면 `REEL_ENGINE=pil` 또는 `browser`. manifest warnings에 `렌더: 브라우저 없이(Pillow)`가 붙는다. render.py(카드뉴스, 11/9 중단)는 크롬 판만 있다.
출력 첫 줄의 `warnings`에 `OVERFLOW`나 `cover text overlaps character`가 있으면 원고를 줄 나눔·행 정리로 고쳐 다시 렌더링한다.
`zoom 0.9x`는 자동으로 조금 줄였다는 뜻이라 괜찮다 (0.8 미만이면 행을 정리하는 게 좋다).
반드시 `preview.jpg`와 각 장을 직접 열어 눈으로 확인한다.

## 올리기
```bash
git pull --rebase origin main   # 시트 스크립트가 maps/ 에 지도를 올리므로 먼저 받기
git add specs cards && git commit -m "cards: <slug>" && git push origin HEAD:main
```
main에 푸시가 거절되면 `cards` 브랜치에 푸시하고 `CARDS_BRANCH=cards`로 다시 렌더링해 주소를 맞춘다.

## 카드 영상 — `cardreel.py` (2026-11-03 사용자 결정) — 2026-12-26 캐러셀 시험에는 쓰지 않음
- 인스타 카드뉴스는 캐러셀 대신 **카드 영상 릴스**로 올린다 (새 계정이라 캐러셀 도달이 1~5명 — 릴스는 비팔로워에게 추천됨, @donnamu_grow 카드 영상 175만 회 형식).
- 카드를 render.py로 만든 뒤 `python3 cardreel.py cards/<slug>` → `reels/<slug>-cards/<slug>-cards.mp4`(1080×1920, 표지 2.4초·카드마다 3.1초, 밀어 넘기기 + 작은 효과음), `<slug>-cards_thumb.jpg`, `manifest.json`.
- '오늘의 발행 플랜' S열에는 카드 jpg 주소 대신 그 manifest의 video + 줄바꿈 + cover를 넣는다 (시트 스크립트가 .mp4를 보고 릴스로 게시). 실패하면 예전처럼 jpg 주소. 올리기: `git add specs cards photos reels`.

## 숏츠(릴스) — `reel.py`
- 🧷 원고는 코드가 옮긴다 (2026-12-24 사용자 결정): `python3 tools/reel_from_plan.py prep`(jupjup-runner `reelprep` 실행기를 불러 시트 원고 `site/data/sheet/plan.json`·새 공고 주변 실거래를 지금 내려받음, 2~5분) → `list` → `make <행> <약칭>` → 그림만 손보기 → `reel.py`(렌더 전에 원고와 대조, 다르면 멈춤) → `youtube <slug> <글.json>` → 시트에 쓴 뒤 `prep`·`check-youtube`. say·word·thumb·voice는 손으로 고치지 않는다.
- 🔥 비교 릴스 (2026-12-24, 릴스 78편 집계: "주변보다 N만원 싸게" 임대 5편 모두 조회 3만 6천 이상): 원고 생성기가 자동으로 넣음 — 첫 장면 `"title": [훅 2줄]`(첫 프레임부터) → 2.4초에 큰 비교 카드(compare + `badge`), 가운데·마지막 장면 요약 카드(`"kind": "facts"`, rentcmp.facts — 사이트 공고 자료 숫자). 평면도 풀화면은 `"fit": "contain"`. 크롬이 없으면 예전 카드로. 고치면 `python3 tools/test_reel_cards.py`.
- 🔢 공고문 캡처 금지 → 숫자 요약 카드 (2026-12-26 사용자 결정, 작아서 안 읽힘): `rentcmp.facts(key, 단지명, 대본)`이 접수일·월세·보증금(분양은 접수일·분양가·모집, 전세·매입임대도) 카드를 만든다. 자료는 사이트 공고 → 없으면 시트 research.json·applyhome.json(새 공고는 릴스가 사이트 글보다 먼저라 apt가 없음). 대본이 말한 주택형 금액을 고르고, 대본과 다른 모집 수는 뺀다. `notice-*.jpg`를 proof·shots·pool에 넣어도 reel.py가 카드로 바꾸거나 뺀다(예전 편 재현만 `REEL_KEEP_NOTICE=1`). 크롬 판·Pillow 판 모양이 같다.
- 🏠 임대 월세 비교 `tools/rentcmp.py <key>` (2026-12-24): 보증금을 연 4.5%로 월세에 합친 값으로 주변 단지 가운데값과 비교 (사이트 build.py와 같은 함수). 주변의 90% 이하·비교 단지 3곳 이상일 때만 첫 장면 막대. 월세만 떼어 비교하지 않는다.
- 원고: `reels/specs/<slug>.json` → `python3 reel.py reels/specs/<slug>.json` → `reels/<slug>/reel.mp4`, `cover.jpg`, `preview.jpg`, `manifest.json` + 이름 붙은 사본 `<slug>.mp4`·`<slug>_thumb.jpg` (manifest의 video·cover 주소는 사본 쪽 — 내려받아도 파일명이 겹치지 않게, 2026-11-02)
- 썸네일 (2026-11-02 "썸네일이 너무 구려서"): reel.py가 끝에 `thumb.py`로 `<slug>_thumb.jpg`를 큰 글자 표지(사진 꽉 채움 + 칩·빨간 띠 + 근거 한 줄 + 2줄, 둘째 줄 노랑)로 다시 만든다. hook의 photo·chips(둘째 칩 = 빨간 띠)·basis(없으면 sub)·lines를 쓰고, 원고 맨 위 `"thumb": {"badge": "11/4 마감", "lines": [...], "basis": ...}`로 덮어쓸 수 있다. 사진이 없으면 첫 프레임 사본 그대로. 단독 실행: `python3 thumb.py thumbs/<slug>.json`.
- ⭐ 이야기 장면 `beat` (2026-10-27 릴스 재구성 — 슬라이드형 표 대신 이야기형): `{"type": "beat", "eyebrow": "가격", "big": "4억 8,600만원", "big_sub": "43㎡ 최고가", "highlight": "4억 8,600만원", "say": "<그 장면 내레이션 대본 그대로>", "bg": "photos/…jpg 또는 maps/…png 또는 none", "bg_credit": "…", "bg_pos": "center 40%"}` — 풀화면 배경(사진은 천천히 흐름, 네이버 지도는 핀 쪽으로 확대·출처 자동) 위에 숫자·핵심어 하나를 크게(`big`, 한 줄, 넘치면 자동 축소, 줄을 나누려면 `\n`), 아래에 `say` 자막이 음성에 맞춰 단어별로 켜짐(숫자 든 단어는 강조색). 원고 맨 위에 `"bg"`·`"bg_credit"`을 주면 배경 없는 beat에 공통으로 깔림. hook도 `"bg": "maps/…png"`로 지도 확대 배경 가능. cta는 `"ask"`(댓글 질문·팔로우 한 줄) 추가 가능. 새 릴스는 hook → beat 3~4개 → cta가 기본 (points는 예전 형식 호환용).
- ⚡ **템포형 — 2026-11-10 중단(새 원고 만들지 않음, 코드는 예전 편 재현용)** (2026-11-03 사용자 결정 — 상위 계정 10곳 비교: 1~2초마다 컷, 맨 위 고정 제목, 증거 화면)**: 원고 맨 위에 `"tempo": "fast"`와 `"title_bar": "SH 토지임대부 · 고덕강일3단지\n강동 신축 59㎡ 3억대 떴다"`(1~2줄, 줄당 18자 안팎, 둘째 줄은 강조색 — 영상 내내 맨 위 고정)를 넣는다. 그러면:
  - beat 배경 사진이 약 1.8초마다 다른 구도로 끊겨 바뀌고(컷), 장면이 바뀔 때 '휙'·숫자/카드가 나올 때 '톡' 효과음이 작게 들어간다 (`"sfx": false`로 끔, 효과음은 ffmpeg로 직접 만든 것).
  - 자막은 지금 말하는 구절(숨 단위)만 크게 화면 아래쪽에 나온다.
  - beat에 `"proof"`(증거 카드)를 넣을 수 있다 — 장면 30% 지점에 튀어나오고 그때 큰 숫자는 물러난다:
    · 비교 막대 `{"kind":"compare","head":"59㎡ 비교 (추정)","items":[{"label":"고덕강일3단지 건물분양가","value":"3억9,050만원"},{"label":"옆 강동리버스트8단지 실거래","value":"13억원"}],"src":"국토부 실거래가 2026.09"}` — 첫 줄이 이 단지(강조색). 막대 길이는 value 숫자로 자동(억·만 단위 읽음, 직접 주려면 `"n"`). 숫자는 '청약조사' H열 근거 그대로.
    · 공고문 요약 메모 `{"kind":"doc","head":"고덕강일3단지","lines":["59㎡ 건물분양가 3억9,050만원","월 토지임대료 51만1,500원","거주의무 5년 · 전매 10년"],"mark":1,"src":"출처: SH 입주자모집공고"}` — '공고문 요약' 딱지가 붙은 우리 메모(진짜 공고문 캡처처럼 꾸미지 않음), mark 줄에 형광펜.
    · 그림 `{"kind":"image","img":"photos/site/<key>/plan-….jpg","credit":"이미지: <사업주체> 분양 홈페이지 · 실제와 다를 수 있음"}` — 평면도·조감도·동호배치도.
  - 단지 소개 릴스의 beat 배경은 그 단지 자료(홈페이지 사진·조감도·네이버 지도)만 — 단지와 상관없는 분위기 사진은 hook 표지 말고는 쓰지 않는다 (없으면 `"bg": "none"` + proof 카드).
- 장면: `hook`(첫 프레임부터 훅이 보임 — 1초 룰, lines의 `{n}` 자리에 `count.to` 숫자가 강조 펄스), `points`(rows 2~4개, text 선택), `cta`. 1080×1920. 핵심 내용은 세로 가운데(피드 4:5 영역 y≈285~1635)에 모으고, 위 300px·아래 420px·오른쪽 140px(인스타 버튼 자리)는 비운다 — 2026-10-25 "너무 위로 몰림" 피드백 반영.
- 훅 장면 실사 배경: hook에 `"photo"`, `"photo_credit"`(카드 표지와 같은 값), 선택 `"photo_pos"`를 넣으면 위쪽에 단지 사진이 천천히 확대되고 글자는 아래로 내려간다 (종이 캐릭터는 숨김). 표지 cover.jpg에도 사진이 들어간다.
- 평면도 장면: `{"type": "plan", "eyebrow", "title", "image", "rows"(최대 2개, 한 줄 요약으로 표시), "credit"}` — ③ 원고에 평면도 장면이 있을 때만 (장면 수 = 대본 블록 수 유지).
- 호흡 (2026-10-27, 오싹알람 규칙 적용): 내레이션 대본(Z열)의 쉼표·말줄임표 = '여기서 숨 쉰다'. 시트 스크립트가 [pause short]로 바꿔 Chirp3-HD 목소리로 읽히고, reel.py가 실제 쉼 위치에 맞춰 단어 자막을 켠다. 쉼이 대본과 다르면 warnings에 `호흡:`이 나온다 (영상은 만들어짐 — ③ 대본 쉼표 위치 문제).
- 내레이션 이어 붙이기 (2026-11-03 "대사가 쉬는 부분이 많다"): reel.py가 음성 앞뒤 무음을 잘라 장면을 말 길이에 딱 맞춘다(장면 사이 숨 약 0.4초, 장면 기본 길이 5초 무시). 시트 스크립트가 대본 전체를 한 번에 읽힌 `voices/<id>/full.mp3`도 올리면 그걸 장면 경계(가장 긴 쉼)에서 잘라 써서 장면이 바뀌어도 말투가 이어진다 (없으면 장면별 파일).
- 🎬 **이야기형 `"style": "story"` (2026-11-05 사용자 결정 — 분양통식 · 2026-11-10부터 하루 릴스 1편, 이야기형만 — 템포형 중단)**: 맨 위 고정 제목·칩·정보 카드·말하는 캐릭터 없음. 장면 = 대본 블록(장면 수 = 음성 조각 수).
  `{"type":"story","say":"<그 블록 대본 그대로>","word":"3억대","shots":[{"img":"photos/site/<key>/interior-84a.jpg","credit":"이미지: … · 실제와 다를 수 있음","pos":"center 40%"},…],"dim":false,"proof":{…선택}}` · 마지막은 `{"type":"end","say":"…"}` (배경이 흐려지고 자막만 — shots가 없으면 첫 장면 첫 컷이라 다시 보기로 이어짐).
  - 한 구절(숨 단위) = 한 컷, 구절이 길면 약 2.2초마다 더 끊음. 사진은 shots를 차례로 돌려 쓰고 컷마다 구도가 바뀜(앞으로 걸어 들어가는 움직임). 컷마다 그 사진의 credit이 오른쪽 위에.
  - 🖼 사진 돌려쓰기 막기 (2026-11-10 사용자 결정): 원고 맨 위 `"pool": [{"img":…,"credit":…},…]`에 쓸 수 있는 단지 그림을 모두 넣으면, 장면 컷이 shots보다 많을 때 같은 사진을 돌리지 않고 편 전체에서 덜 쓴 사진(다른 장면 shots + pool)을 꺼내 씀. 바로 앞 컷과 같은 사진은 피함. warnings에 `사진: 컷 N개 · 서로 다른 사진 M장`, 4번 넘게 쓴 사진은 `사진 반복:`. 목표는 서로 다른 그림 10장 이상.
  - 🔍 저해상도 그림 자동 확대 (2026-11-20 사용자 결정 "해상도가 낮으면 Real-ESRGAN(x4plus)로 확대 후 영상"): reel.py가 렌더링 전에 풀화면 그림(story shots·pool·hook photo·beat bg) 중 짧은 변 1080px 미만을 `tools/upscale.py`(Real-ESRGAN x4plus, CPU)로 4배 확대한 `<이름>-x4.jpg`로 바꿔 씀 — 원고에는 원본 경로를 그대로 적는다. 지도(maps/)·위성사진(photos/sat/)·proof 카드는 그대로. 확대본은 원본 옆에 저장(있으면 재사용) → `git add photos`로 같이 커밋. 필요: `python3 -m pip install --break-system-packages torch --index-url https://download.pytorch.org/whl/cpu` (가중치 64MB는 처음 한 번 ~/.cache/realesrgan/에 자동으로 받음). warnings에 `확대(Real-ESRGAN x4): N장`, torch가 없으면 `확대 못 함:` (영상은 원본으로 만들어짐 — torch 설치 후 다시 렌더). 한 장에 CPU 약 20~40초. 끄기: `REEL_NO_UPSCALE=1`.
  - 🏗 건설회사·브랜드 로고 (2026-11-17 사용자 결정 "릴스 사진 쓸 때 건설회사 로고는 나와도 돼"): 조감도 외벽 로고 등은 보여도 됨 — 로고 때문에 사진을 빼거나 자르지 않는다. 단지 이름 글자가 크게 보이는 것만 피함.
  - 단지 그림 받기: LH 공고는 `python3 tools/lh_files.py lh<panId> --url "<LH 공고 상세 주소>" --images` → `photos/site/lh<panId>/`(단지조감도·전경사진 birdseye, 지구·지역조감도·위치도 location, 단지배치도 siteplan, 동호배치도 dongho, 평면도 plan, 실내 투시도 interior + index.json·contact.jpg, credit "이미지: LH 공고 단지정보 · 실제와 다를 수 있음"). 분양 단지는 `tools/site_photos.py`(AI열).
  - 자막: 화면 가운데 작은 검은 상자에 지금 말하는 구절. 크기·위치 고정, 한 줄(15자)을 넘으면 두 줄 길이가 비슷하면서 말이 끊기는 자리(쉼표·조사 뒤, 숫자와 단위는 한 줄 — 2026-11-14부터 '월 56만원'·'약 40퍼센트'처럼 월·연·약·총·최고 + 금액, 숫자 + 단위, '11월 16일' 날짜는 줄바꿈·자막 끊김 없이 무조건 붙임: reel.py glued())에서 나눔 — 템포형 자막도 같음 (2026-11-05 사용자 결정, 모든 자막). 자막 시간은 읽는 소리 길이(숫자·㎡)와 실제 쉼에 맞춤. 긴 문장은 글자 수가 찰 때마다가 아니라 말이 끊기는 자리에서 나누고, '1억 2,400만'·'46만 5,330원' 같은 금액은 자막도 줄도 끊지 않음 (2026-12-27 `cap_chunks`). warnings에 `자막 확인:`이 나온 곳이 어색하면 그 장면에 `"caps": ["첫 자막", "둘째 자막", …]`으로 직접 나눈다 — say 글자를 그대로 나누기만 하고(고치면 안 씀), 한 덩이 30자까지, 틀리면 `자막 나누기(caps) 안 씀:` 경고와 함께 자동으로 나눔. `word`: 장면 핵심어 하나를 아래쪽에 바닥에 세운 듯 크게 + '쿵' (proof가 있으면 word 대신 증거 카드).
  - `"dim": true`: 질문 구절(? 로 끝나는 구절, 없으면 첫 구절) 동안 화면을 어둡게 + 빨간 자막 + '탁' — "이게 어떻게 가능할까요?", "근데 위치가 진짜 놀랍습니다" 같은 고리 장면.
  - 배경음악: 원고 맨 위 `"bgm": "music/<곡>.mp3"`(기본 beat-one, CC0 — music/README.md), `"bgm_volume"` 기본 0.13. 장면 바뀔 때 '휙'.
  - 썸네일: 원고 맨 위 `"thumb": {"lines": ["인천 신혼집", "3억대 9채 남았다"]}` (첫 장면 첫 컷 위에 큰 글자). 단지 이름은 썸네일·영상에 넣지 않음(댓글 DM·캡션에).
- 🔊 **내레이션 필수 (2026-11-05 사용자 결정 "릴스는 음성이 필수야")**: reel.py는 voice가 없거나, 음성 파일이 없거나, 장면 수 ≠ 음성 조각(01.mp3…) 수이거나, 다 만든 영상의 말이 3초 미만·평균 음량 -32dB 미만이면 멈춘다 (11/4·11/5 무음 릴스 4편 사고 — 음성이 생기기 전에 만들었음). AA열 음성이 올라올 때까지 기다렸다가 만들 것. manifest에 `voiced`·`narration_s`·`mean_db`·`voice`. 효과음만 쓰는 시험은 `REEL_ALLOW_SILENT=1`.
- 내레이션: 원고에 `"voice": "voices/<id>/"` (시트 '오늘의 발행 플랜' AA열 값)을 넣으면 `voices/<id>/01.mp3`… 를 장면 순서대로 붙이고, 장면 길이를 음성에 맞춰 늘리고, 종이 캐릭터 입을 음성 크기에 맞춰 움직인다. 음성은 시트 스크립트가 Z열 대본(장면마다 `---`로 구분)으로 구글 TTS를 돌려 올린다. 렌더링 전 `git pull --rebase origin main`.
- 올리기: `git add reels && git commit -m "reels: <slug>" && git push origin HEAD:main` (`reel.html`은 올리지 않음). S열에 `manifest.json`의 video, cover 주소를 줄바꿈으로 → 시트 스크립트가 릴스로 게시.

## 숏츠(릴스) 둘째 축 — `film.py` (2026-12-24 사용자 결정)
- '집 때문에 손해 보는 이야기'. **첫째 축(reel.py)과 같은 틀 금지** — 카드·비교 막대·노란 제목·검은 자막 상자·캐릭터·단지 그림을 쓰지 않는다. 실제 촬영 영상과 사람, 실제 사건의 이야기로. 대본 규칙은 jupjup-runner `prompts/2_plan.md` '🎬 릴스 둘째 축'.
- `python3 film.py reels/specs/<slug>.json` (`--draft`면 빠르게) → `reels/<slug>/<slug>.mp4`·`_thumb.jpg`·`manifest.json`. 컷은 `_film/`에 저장해 두고 안 바뀐 것은 다시 만들지 않는다.
- 장면 옵션: `title`(큰 자막) · `date`(왼쪽 위 날짜) · `reveal`(그 말에 검은 화면 + 글자 + 쿵, 한 편에 한 번) · `note`(기억할 한 줄) · `mood` low|tense|warm|none · `breaks`(자막 줄바꿈 직접).
- 👕 **같은 사람은 좋지만 같은 옷·같은 배경은 안 됨** (2026-12-25 사용자 지적). 주인공은 가상 인물 한 명(20대 여성, 2026-12-25 사용자 결정 — `photos/cast/lead.jpg` 얼굴 + `lead-body.jpg` 체형, 두 장을 같이 기준으로 넣는다)이고, **편마다 옷·장소·계절·색을 바꾼다**. 원고 맨 위에 `"date"`(올리는 날)와 `"look": {"outfit": "하늘색 반팔 셔츠 + 배낭", "place": "여름 원룸·중개사무소", "color": "summer|spring|autumn|winter|night"}`를 쓴다 — 최근 4편과 옷·장소·컷이 같거나, 바로 앞 편과 색이 같거나, 한 편에 같은 컷이 두 번이면 film.py가 멈춘다.
- 장면 만들기 (키·한도·요금 없음, CPU로 직접): ① `python3 tools/cast.py <목록.json> --size 704x1280` — 얼굴·체형 기준 사진을 넣고 옷·장소를 문장으로 적어 사진을 만든다(FLUX.2 klein 4B, 한 장 약 2분). 빛은 "soft"로 — "strong noon sunlight" 같은 말은 창문·벽이 하얗게 날아간다. **나온 사진은 접촉 시트로 보고** 손이 셋·어색한 손·상표·일본풍 골목은 다시 만든다 ② `python3 tools/img2clip.py <목록.json>` — 그 사진을 2초쯤 움직이는 영상으로(Wan2.2-TI2V-5B **Turbo**, 한 컷 7~9분). '글 → 영상'용 FastWan은 사진을 넣으면 머리·피부가 뭉개지니 쓰지 않는다. 움직임 문장은 작고 차분하게("calm small movements"). 실제 사람 사진은 넣지 않는다. 메모리가 15GB라 **동시에 돌리지 말 것**. 컷에는 `"clip": "photos/film/<편>/01.mp4"`.
- 얼굴이 안 나오는 컷(비·복도·문·키보드)은 coverr.co 무료 영상 id를 `clip`에 써도 된다 (상업 이용 가능, 유료 표시·AI 표시 영상은 쓰지 않음. **원본 파일은 저장소에 올리지 않는다** — ~/.cache/coverr). 예전 배우 영상(`coverr-asian-man-…`)은 11개 모두 같은 날 밤·검은 목폴라라 더 쓰지 않는다.
- 사람이 나오므로 '재연' 표시는 늘 띄운다. 음악·현장음은 코드로 만든 것(외부 음원 없음). 고치면 `python3 tools/test_film.py`.

## 사이트 (jupjupalarm.com) — `site/`
- `python3 site/build.py` → `site/public/` (Cloudflare Pages 배포). 데이터·규칙은 `site/README.md`.
- 카드·릴스 작업 때 `site/`는 건드리지 않는다 (⑦ SEO 발행 담당 영역).
