#!/usr/bin/env bash
# 클라우드 세션 실행 환경 준비 (2026-11-30) — 렌더 전에 한 번: `source tools/setup_env.sh`
#
# 왜 필요한가 (매 세션 같은 문제가 났음):
#  · 세션의 `pip`(/usr/local/bin/pip)는 python3.13용이고 `python3`는 3.11이다. 그래서
#    `pip install pillow ...`는 3.13에만 깔리고 3.11은 /usr/lib/python3/dist-packages 의
#    3.13용 Pillow(C 확장 _imaging 없음)를 읽어 `cannot import name '_imaging'`로 죽는다.
#    → 항상 `python3 -m pip` 로 설치한다 (이 스크립트가 함).
#  · Playwright 버전이 /opt/pw-browsers 의 크로미움 번호와 달라 "Executable doesn't exist"가 난다.
#    → 임시 폴더에 링크를 만들고 PLAYWRIGHT_BROWSERS_PATH 를 export 한다 (playwright install 금지).
# source 로 실행해야 PLAYWRIGHT_BROWSERS_PATH 가 현재 셸에 남는다. (Bash 도구는 호출마다 셸이 새로 떠서
# 안 남으므로, 다른 호출에서는 `PLAYWRIGHT_BROWSERS_PATH=/tmp/pwb python3 reel.py ...`처럼 앞에 붙인다.)
# torch(Real-ESRGAN 확대용)는 reel.py를 돌릴 때만: `SETUP_TORCH=1 source tools/setup_env.sh`

PY=${PYTHON:-python3}
need=0
$PY - <<'P' 2>/dev/null || need=1
import PIL.Image, numpy, requests, playwright
P
if [ "$need" = 1 ]; then
  $PY -m pip install -q --break-system-packages --force-reinstall --no-deps pillow 2>&1 | tail -1
  $PY -m pip install -q --break-system-packages playwright numpy requests 2>&1 | tail -1
fi
if [ "${SETUP_TORCH:-0}" = 1 ]; then
  $PY -c "import torch" 2>/dev/null || $PY -m pip install -q --break-system-packages torch --index-url https://download.pytorch.org/whl/cpu 2>&1 | tail -1
fi

# Playwright 가 찾는 크로미움 번호 ↔ 설치된 번호 맞추기
PWB=/tmp/pwb
mkdir -p $PWB
for f in /opt/pw-browsers/*; do ln -sfn "$f" "$PWB/$(basename "$f")"; done
want=$($PY - <<'P' 2>/dev/null
import re,subprocess,sys
try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        print(re.search(r"chromium(?:_headless_shell)?-(\d+)", p.chromium.executable_path).group(1))
except Exception as e:
    m = re.search(r"chromium(?:_headless_shell)?-(\d+)", str(e))
    print(m.group(1) if m else "")
P
)
have=$(ls /opt/pw-browsers | sed -n 's/^chromium-\([0-9]*\)$/\1/p' | head -1)   # 2026-12-24: 예전엔 headless_shell 번호만 찾아 want가 비어 링크가 안 만들어졌음 (브라우저 수집이 조용히 실패)
if [ -n "$want" ] && [ -n "$have" ] && [ "$want" != "$have" ]; then
  ln -sfn /opt/pw-browsers/chromium_headless_shell-$have $PWB/chromium_headless_shell-$want
  ln -sfn /opt/pw-browsers/chromium-$have $PWB/chromium-$want
fi
export PLAYWRIGHT_BROWSERS_PATH=$PWB
$PY - <<'P' && echo "env ok: $($PY --version) · PLAYWRIGHT_BROWSERS_PATH=$PWB"
from playwright.sync_api import sync_playwright
import PIL.Image
with sync_playwright() as p:
    b = p.chromium.launch(); b.close()
P
