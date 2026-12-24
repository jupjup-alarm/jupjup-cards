"""렌더 환경 자동 준비 (2026-12-24) — reel.py·thumb.py가 부름.

왜: 크롬·torch를 쓸 수 있는 세션인데도 `source tools/setup_env.sh`를 빠뜨리거나 Bash 호출이 바뀌어 환경변수가 사라지면
조용히 Pillow 판으로 그리고 확대도 건너뛰었음 (12/12~12/24 릴스). 이제 코드가 직접 찾고, 없을 때만 대체한다.
"""
import functools
import importlib
import os
import subprocess
import sys
from pathlib import Path


@functools.lru_cache(maxsize=1)
def chrome():
    """쓸 수 있는 크로미움 실행 파일 경로. 없으면 "" (설치는 하지 않음).
    ⚠ `with sync_playwright()` 안에서 처음 부르면 Playwright가 겹쳐 실패하니 밖에서 먼저 부를 것 (그다음은 기억한 값)."""
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            own = p.chromium.executable_path
    except Exception:  # noqa: BLE001 — playwright 자체가 없음
        return ""
    for c in (own, "/opt/pw-browsers/chromium"):
        if c and Path(c).is_file() and os.access(c, os.X_OK):
            return c
    return ""


def torch_ready():
    """torch가 있으면 True. 클라우드 세션(리눅스, /opt/pw-browsers 있음)에 없으면 한 번 설치해 본다."""
    try:
        import torch  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        pass
    if not Path("/opt/pw-browsers").exists() or os.environ.get("REEL_NO_TORCH_INSTALL") == "1":
        return False
    print("torch 설치 중 (처음 한 번)…", file=sys.stderr, flush=True)
    try:
        r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--break-system-packages", "torch",
                            "--index-url", "https://download.pytorch.org/whl/cpu"], capture_output=True, text=True, timeout=600)
        if r.returncode:
            print("torch 설치 실패:", (r.stderr or r.stdout)[-300:], file=sys.stderr)
            return False
        importlib.invalidate_caches()
        import torch  # noqa: F401
        return True
    except Exception as e:  # noqa: BLE001
        print("torch 설치 실패:", str(e)[:200], file=sys.stderr)
        return False
