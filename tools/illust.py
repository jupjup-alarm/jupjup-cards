"""두 번째 축(집 때문에 손해 보는 이야기) 릴스용 자체 그림 — 사진·저작권 없이 종이 캐릭터와 도형으로 (2026-12-24).

  python3 tools/illust.py deposit      # photos/illust/<이름>/*.png (1080×1920)
가운데 자막(860~1100)과 위쪽 카드(300~850) 자리를 비우고, 그림은 아래쪽에 크게 둔다.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
R, N, W, Y, G, S = "#FF5233", "#0F1E3D", "#FFFFFF", "#FFE14D", "#19C37D", "#8E98A8"


def char(face, x, y, k=1.0):
    svg = (ROOT / f"templates/char_{face}.svg").read_text(encoding="utf-8")
    inner = svg[svg.index(">") + 1:svg.rindex("</svg>")]
    return f'<g transform="translate({x},{y}) scale({k})">{inner}</g>'


def txt(x, y, s, size=60, fill=W, anchor="middle", rot=0):
    return (f'<text x="{x}" y="{y}" font-family="Pretendard Display" font-weight="900" font-size="{size}" fill="{fill}" '
            f'text-anchor="{anchor}" transform="rotate({rot} {x} {y})">{s}</text>')


def box(x, y, w, h, fill="#D9A066", tape="#F2D3A6"):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}"/><rect x="{x + w * .42}" y="{y}" width="{w * .16}" height="{h * .45}" fill="{tape}"/>'
            f'<rect x="{x}" y="{y}" width="{w}" height="14" rx="7" fill="#000" opacity=".12"/>')


def house(x, y, k=1.0, wall="#F6F0E4", roof=R, lit=Y):
    win = "".join(f'<rect x="{70 + i * 130}" y="{210 + j * 130}" width="80" height="80" rx="8" fill="{lit if (i + j) % 2 == 0 else "#B9C7DA"}"/>' for i in range(3) for j in range(2))
    return (f'<g transform="translate({x},{y}) scale({k})"><rect x="20" y="150" width="440" height="430" rx="14" fill="{wall}"/>'
            f'<path d="M-10 165 L240 0 L490 165 Z" fill="{roof}"/>{win}<rect x="200" y="460" width="84" height="120" rx="8" fill="{N}"/><circle cx="268" cy="522" r="6" fill="{Y}"/></g>')


def shield(x, y, k, label, fill=G, crack=False):
    c = f'<path d="M0 -150 L-30 -60 L28 10 L-22 80 L6 170" fill="none" stroke="{N}" stroke-width="16"/>' if crack else ""
    return (f'<g transform="translate({x},{y}) scale({k})"><path d="M0 -170 L150 -110 L150 20 Q150 130 0 190 Q-150 130 -150 20 L-150 -110 Z" fill="{fill}" stroke="{W}" stroke-width="14"/>{c}'
            + txt(0, 25, label, 64) + "</g>")


def page(bg, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1920" width="1080" height="1920"><defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0" stop-color="{bg[0]}"/><stop offset="1" stop-color="{bg[1]}"/></linearGradient></defs><rect width="1080" height="1920" fill="url(#g)"/>{body}</svg>')


GROUND = '<rect x="0" y="1740" width="1080" height="180" fill="#000" opacity=".18"/>'
SETS = {"deposit": {   # 보증금 못 받고 이사 가면
    "1-leave": page(("#27406F", "#122347"), GROUND + house(540, 1170, 1.0) + box(90, 1560, 220, 180) + box(130, 1420, 160, 140, "#C98F55") + char("surprise", 270, 1420, 1.7)),
    "2-boxes": page(("#3A2A5E", "#1B1436"), GROUND + box(120, 1500, 300, 240) + box(170, 1300, 230, 200, "#C98F55") + box(420, 1580, 210, 160, "#E0AE77") + char("surprise", 640, 1340, 2.1)),
    "3-crack": page(("#5A1F2A", "#2A0E16"), GROUND + shield(540, 1480, 1.55, "내 보증금", S, True) + char("surprise", 60, 1500, 1.25)),
    "4-think": page(("#27406F", "#122347"), GROUND + house(300, 1200, .95, lit="#5E6F8E") + char("wink", 690, 1420, 1.7) + txt(860, 1360, "?", 190, Y, rot=12)),
    "5-paper": page(("#12543F", "#0A2C22"), GROUND + '<g transform="rotate(-4 540 1450)"><rect x="250" y="1170" width="580" height="570" rx="16" fill="#FFFDF6"/>'
                    + txt(540, 1260, "등기부등본", 58, N) + "".join(f'<rect x="310" y="{1310 + i * 52}" width="{460 - 70 * (i % 3)}" height="18" rx="9" fill="#D5DAE2"/>' for i in range(3))
                    + f'<rect x="296" y="1475" width="488" height="104" rx="12" fill="{Y}"/>' + txt(540, 1546, "임차권등기", 66, N) + '</g>' + char("happy", 760, 1500, 1.35)),
    "6-safe": page(("#12543F", "#0A2C22"), GROUND + shield(370, 1470, 1.5, "내 보증금") + char("happy", 640, 1370, 1.9)),
}}

if __name__ == "__main__":
    name = sys.argv[1]
    out = ROOT / "photos/illust" / name
    out.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(ROOT))
    import base64
    font = base64.b64encode(next((ROOT / "fonts").glob("Pretendard-Black.*")).read_bytes()).decode()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1080, "height": 1920})
        for k, svg in SETS[name].items():
            pg.set_content(f"<style>@font-face{{font-family:'Pretendard Display';src:url(data:font/otf;base64,{font})}}body{{margin:0}}</style>{svg}")
            pg.evaluate("document.fonts.ready")
            pg.screenshot(path=str(out / f"{k}.png"))
        b.close()
    print(*sorted(x.name for x in out.glob("*.png")))
