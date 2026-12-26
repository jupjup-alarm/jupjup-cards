"""장소 3D 장면 — 실제 지형·건물·도로 자료로 동네를 3D로 세우고 카메라를 날린다 (분양 릴스 '장소 이야기'용, 2026-12-26).

쉽게: python3.13 tools/place3d.py init <key> <경도,위도> [--built] [--look dusk]  → specs/place3d/<key>-clip·near·side.json
  그다음 … specs/place3d/<key>-near.json --out /tmp/n --spp 12 --size 1080x1920 --jpg photos/place3d/<key>/near.jpg   (약 1분)
         … specs/place3d/<key>-clip.json --out /tmp/c --spp 8 --mp4 photos/place3d/<key>/clip.mp4   (12~18분, 백그라운드로)
실행: python3.13 tools/place3d.py <설정.json> --out <폴더> [--still 0,40,95] [--scale 100] [--spp 16]
- 자료: 건물·도로·물·토지 = Overture Maps(OpenStreetMap 포함, 상업 이용 가능·출처 표기), 높이 = AWS Terrain Tiles.
  항공사진(선택) = 국토지리정보원 (원본은 저장소에 올리지 않기): 설정에 "aerial":[{"img":파일,"box":[x0,y0,x1,y1]}] (EPSG:5179 미터, 다른 좌표계는 "crs")
  또는 도엽 폴더 "aerial":"~/.cache/ngii" (index.json = [{img,box,crs}]), "look":"day" 와 함께.
  처음 한 번 ~/.cache/place3d/<key>/ 에 받아 두고 다시 쓴다. 키·요금 없음.
- 그리기: Blender(bpy) Cycles, CPU. 필요: python3.13 -m pip install --break-system-packages bpy pyarrow shapely mapbox_earcut
- 우리 단지는 '빛나는 땅'으로만 표시한다. 아직 없는 아파트 동 모양을 지어내지 않는다.
- 높이 자료가 없는 건물은 종류·넓이로 어림한다 → 화면에 '실제와 다를 수 있음'을 꼭 넣을 것.
이미 지어진 단지(임대)는 "built": true → 건물을 남기고 우리 단지만 주황색으로 칠한다.
설정: {"key","lon","lat","radius":2300,"site":{"name":"OSM 이름"} 또는 {"polygon":[[lon,lat],…]} 또는 {"radius":120},
       "look":"dusk|day","sec":4,"fps":24,"cam":[{"t":0,"az":방위각°,"dist":m,"alt":m,"look":[동,북,높이]},…],
       "reveal":[시작초,끝초],"labels":[{"text","lon","lat","h":글자 높이 m,"t":나타나는 초}]}
결과: <out>/f_0000.jpg …, track.json (프레임마다 라벨의 화면 위치)
영상으로: … --mp4 photos/place3d/<key>/<이름>.mp4  → 라벨을 얹어 1080×1920 30fps mp4 + 같은 이름 .jpg(멈춘 그림)
  → 릴스 원고 shots 에 {"img": ".jpg", "clip": ".mp4", "credit": CREDIT}. 한 번에 하나만 돌릴 것(메모리).
시간: 4코어 CPU에서 세로 720×1280 한 장 7~12초 → 4초 컷 하나 약 12~18분. 멈춘 그림 한 장은 30초 안팎.
"""
import argparse
import io
import json
import math
import os
import sys
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

import numpy as np
import shapely
from PIL import Image, ImageDraw, ImageFilter
from shapely import wkb
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

RELEASE = "2026-12-16.0"
TYPES = ["buildings/building", "base/water", "base/land_use", "base/land", "transportation/segment", "base/infrastructure"]
ROAD_W = {"motorway": 24, "trunk": 24, "primary": 22, "secondary": 16, "tertiary": 11, "residential": 6,
          "unclassified": 6, "living_street": 5, "service": 4, "pedestrian": 4, "cycleway": 3, "footway": 2, "path": 2}
BIG = ("motorway", "trunk", "primary", "secondary")


# ── 자료 받기 ───────────────────────────────────────────────
def fetch(cfg, cache):
    import pyarrow.compute as pc
    import pyarrow.dataset as ds
    import pyarrow.fs as fs
    import pyarrow.parquet as pq
    R = cfg["radius"] * 1.1
    dlat, dlon = R / 110950, R / (111320 * math.cos(math.radians(cfg["lat"])))
    W, S, E, N = cfg["lon"] - dlon, cfg["lat"] - dlat, cfg["lon"] + dlon, cfg["lat"] + dlat
    cache.mkdir(parents=True, exist_ok=True)
    need = [t for t in TYPES if not (cache / (t.split("/")[1] + ".parquet")).exists()]
    if need:
        kw = {}
        if os.environ.get("HTTPS_PROXY"):
            p = urlparse(os.environ["HTTPS_PROXY"])
            kw["proxy_options"] = {"scheme": "http", "host": p.hostname, "port": p.port,
                                   **({"username": p.username, "password": p.password} if p.username else {})}
        ca = Path.home() / ".ccr/ca-bundle.crt"
        if ca.exists():
            kw["tls_ca_file_path"] = str(ca)
        s3 = fs.S3FileSystem(anonymous=True, region="us-west-2", **kw)
        for item in need:
            th, t = item.split("/")
            d = ds.dataset(f"overturemaps-us-west-2/release/{RELEASE}/theme={th}/type={t}/", filesystem=s3, format="parquet")
            f = (pc.field("bbox", "xmin") < E) & (pc.field("bbox", "xmax") > W) & (pc.field("bbox", "ymin") < N) & (pc.field("bbox", "ymax") > S)
            pq.write_table(d.to_table(filter=f), cache / f"{t}.parquet")
            print("받음", t, flush=True)
    dem = cache / "dem.npy"
    if not dem.exists():
        z = 13
        n = 2 ** z
        px = lambda lo, la: ((lo + 180) / 360 * n * 256, (1 - math.asinh(math.tan(math.radians(la))) / math.pi) / 2 * n * 256)
        g = np.linspace(-1, 1, int(2 * cfg["radius"] / 10) + 1)
        tiles = {}
        lo = cfg["lon"] + g * dlon / 1.1
        la = cfg["lat"] + g * dlat / 1.1
        xs = np.array([px(v, cfg["lat"])[0] for v in lo])
        ys = np.array([px(cfg["lon"], v)[1] for v in la])

        def tile(tx, ty):
            if (tx, ty) not in tiles:
                b = urllib.request.urlopen(f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{tx}/{ty}.png", timeout=60).read()
                a = np.asarray(Image.open(io.BytesIO(b)).convert("RGB")).astype(float)
                tiles[tx, ty] = a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768
            return tiles[tx, ty]
        x0, y0 = int(xs.min()) - 1, int(ys.min()) - 1
        w, h = int(xs.max()) - x0 + 3, int(ys.max()) - y0 + 3
        mos = np.empty((h, w))
        for j in range(h):
            Y = y0 + j
            for tx in range(x0 // 256, (x0 + w - 1) // 256 + 1):
                a, b = max(x0, tx * 256), min(x0 + w, tx * 256 + 256)
                mos[j, a - x0:b - x0] = tile(tx, Y // 256)[Y % 256, a - tx * 256:b - tx * 256]
        fx, fy = xs - x0, ys - y0
        ix, iy = fx.astype(int), fy.astype(int)
        ax, ay = fx - ix, (fy - iy)[:, None]
        z_ = (mos[np.ix_(iy, ix)] * (1 - ax) + mos[np.ix_(iy, ix + 1)] * ax) * (1 - ay) + (mos[np.ix_(iy + 1, ix)] * (1 - ax) + mos[np.ix_(iy + 1, ix + 1)] * ax) * ay
        np.save(dem, z_)


def aerial(cfg):
    """항공사진 조각들: [{"img": 파일, "box": [x0,y0,x1,y1]}] — box 는 미터, 좌표계는 "crs"(없으면 EPSG:5179 영상지도, 내려받은 정사영상은 EPSG:5186)."""
    src = cfg.get("aerial", [])
    if not isinstance(src, str):
        return [a for a in src if Path(a["img"]).exists()]
    d = Path(src).expanduser()          # 폴더 이름만 적으면 그 안의 index.json 에서 이 동네에 걸치는 도엽을 고른다
    if not (d / "index.json").exists():
        raise SystemExit(f"항공사진 폴더가 없음: {d} (index.json 과 도엽 jpg 를 넣을 것 — 저장소에는 올리지 않기)")
    idx, R, out = json.loads((d / "index.json").read_text(encoding="utf-8")), cfg["radius"], []
    for a in (idx.values() if isinstance(idx, dict) else idx):
        e, n = to_tm(cfg["lon"], cfg["lat"], a["crs"])
        x0, y0, x1, y1 = a["box"]
        if x0 < e + R and x1 > e - R and y0 < n + R and y1 > n - R:
            out.append({**a, "img": str(d / a["img"])})
    if not out:
        raise SystemExit("이 동네를 덮는 항공사진 도엽이 없음")
    return out


# 횡메르카토르(GRS80, 원점 위도 38°): 중앙 경도, 축척, 더하는 동·북쪽 값
TM = {"5179": (127.5, .9996, 1000000, 2000000),      # 인증키로 받는 영상지도
      "5186": (127.0, 1.0, 200000, 600000)}          # 내려받는 정사영상 파일 (중부원점)


def to_tm(lon, lat, crs="5179"):
    """경도·위도 → 한국 평면좌표 미터 (crs 는 "5179"·"EPSG:5186"처럼)."""
    lon0, k0, fe, fn = TM[str(crs).split(":")[-1]]
    a, f = 6378137.0, 1 / 298.257222101
    e2 = f * (2 - f); ep = e2 / (1 - e2)
    M = lambda p: a * ((1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256) * p - (3 * e2 / 8 + 3 * e2**2 / 32 + 45 * e2**3 / 1024) * np.sin(2 * p)
                       + (15 * e2**2 / 256 + 45 * e2**3 / 1024) * np.sin(4 * p) - 35 * e2**3 / 3072 * np.sin(6 * p))
    p, l = np.radians(lat), np.radians(np.asarray(lon) - lon0)
    N = a / np.sqrt(1 - e2 * np.sin(p) ** 2); T = np.tan(p) ** 2; C = ep * np.cos(p) ** 2; A = l * np.cos(p)
    x = N * (A + (1 - T + C) * A**3 / 6 + (5 - 18 * T + T**2 + 72 * C - 58 * ep) * A**5 / 120)
    y = M(p) - M(np.radians(38.0)) + N * np.tan(p) * (A**2 / 2 + (5 - T + 9 * C + 4 * C**2) * A**4 / 24)
    return fe + k0 * x, fn + k0 * y


def drape(im, aer, w, R, PX):
    """항공사진을 땅 그림 위에 제자리로 펴 바른다 (북쪽이 위, 한 변 2R 미터)."""
    lon = lambda x: w.cfg["lon"] + x / w.kx
    lat = lambda y: w.cfg["lat"] + y / w.ky
    n = im.width
    c = [(-R, R), (R, R), (-R, -R)]        # 이 동네 크기에서는 두 좌표계 차이가 1차식으로 충분 (오차 1m 안쪽)
    cover = Image.new("L", (n, n), 0)
    for a in aer:
        t = Image.open(a["img"]).convert("RGB")
        x0, y0, x1, y1 = a["box"]
        E = [to_tm(lon(x), lat(y), a.get("crs", "5179")) for x, y in c]
        sx, sy = t.width / (x1 - x0), t.height / (y1 - y0)
        q = [((e - x0) * sx, (y1 - m) * sy) for e, m in E]
        co = [(q[1][0] - q[0][0]) / n, (q[2][0] - q[0][0]) / n, q[0][0], (q[1][1] - q[0][1]) / n, (q[2][1] - q[0][1]) / n, q[0][1]]
        big = t.transform((n, n), Image.AFFINE, co, Image.BICUBIC)
        m = Image.new("L", t.size, 255).transform((n, n), Image.AFFINE, co, Image.NEAREST)
        im.paste(big, (0, 0), m)
        cover.paste(255, (0, 0), m)
    c8 = np.asarray(im)[::8, ::8][np.asarray(cover)[::8, ::8] > 0]
    med = np.median(c8, 0) if len(c8) else np.array([100.] * 3)
    g = min(1.45, max(1.0, 95 / med.mean()))                                       # 내려받은 정사영상은 어두워서 가운데 밝기를 맞춘다
    tint = np.clip((med.mean() / med) ** .35, .88, 1.15)                               # 초록·푸른 기운도 가운데 색으로 조금만
    lut = [min(255, int(255 * min(1, v / 255 * g * k) ** .92)) for k in tint * (1.06, 1.03, 1.02) for v in range(256)]
    im.paste(im.point(lut), (0, 0), cover)
    return im, cover


def blur(a, r):
    """상자 흐림 3번 = 가우시안 비슷하게 (scipy 없이)."""
    for _ in range(3):
        for ax in (0, 1):
            p = np.pad(a, [(r + 1, r) if i == ax else (0, 0) for i in (0, 1)], mode="edge").cumsum(ax)
            a = (np.take(p, range(2 * r + 1, p.shape[ax]), ax) - np.take(p, range(0, p.shape[ax] - 2 * r - 1), ax)) / (2 * r + 1)
    return a


class World:
    def __init__(self, cfg, cache):
        import pyarrow.parquet as pq
        self.cfg, self.R = cfg, cfg["radius"]
        self.kx, self.ky = 111320 * math.cos(math.radians(cfg["lat"])), 110950
        org = np.array([cfg["lon"], cfg["lat"]])
        tr = lambda g: shapely.transform(g, lambda c: (c - org) * [self.kx, self.ky])
        box = shapely.box(-self.R, -self.R, self.R, self.R)
        self.data = {}
        for t in TYPES[:5]:
            t = t.split("/")[1]
            out = []
            for r in pq.read_table(cache / f"{t}.parquet").to_pylist():
                g = tr(wkb.loads(r["geometry"]))
                if g.intersects(box):
                    if t != "building":
                        g = shapely.make_valid(g).intersection(box)
                    out.append((g, r))
            self.data[t] = out
        s = cfg.get("site", {})
        if "polygon" in s:
            self.site = tr(Polygon(s["polygon"]))
        elif "name" in s:
            m = [g for g, r in self.data["land_use"] if (r["names"] or {}).get("primary") == s["name"]]
            if not m:
                sys.exit(f"site 이름을 못 찾음: {s['name']}")
            self.site = unary_union(m)
        elif "radius" in s:
            self.site = Point(0, 0).buffer(s["radius"])
        else:       # 좌표를 품은 가장 작은 단지 땅
            m = [g for g, r in self.data["land_use"] if r["class"] in ("residential", "construction", "commercial") and g.contains(Point(0, 0))]
            if not m:
                sys.exit("좌표를 품은 단지 땅이 없음 — site에 name·polygon·radius를 적을 것")
            self.site = min(m, key=lambda g: g.area)
        if self.site.geom_type != "Polygon":
            self.site = max(self.site.geoms, key=lambda g: g.area)
        polys = [g for g, r in self.data["water"] if g.area > 3000 and r["class"] in ("river", "water", "lake", "canal", "reservoir", None)]
        self.water = unary_union(polys) if polys else Polygon()
        dem = blur(np.load(cache / "dem.npy"), 3)
        n = dem.shape[0]
        m = Image.new("L", (n, n), 0)
        d = ImageDraw.Draw(m)
        for g in parts(self.water):
            d.polygon([((x + self.R) / 10, (y + self.R) / 10) for x, y in g.exterior.coords], fill=1)
            for h in g.interiors:
                d.polygon([((x + self.R) / 10, (y + self.R) / 10) for x, y in h.coords], fill=0)
        w = np.asarray(m).astype(bool)
        self.level = float(np.percentile(dem[w], 20)) if w.any() else -999
        self.dem = blur(np.where(w, self.level - 4, np.maximum(dem, self.level + 3)), 1)
        self.over = blur(w.astype(float), 6)      # 다리 높이용: 물 위에 가까울수록 1

    def z(self, x, y, a=None):
        a = self.dem if a is None else a
        fx = np.clip((np.asarray(x) + self.R) / 10, 0, a.shape[1] - 1.001)
        fy = np.clip((np.asarray(y) + self.R) / 10, 0, a.shape[0] - 1.001)
        i, j = fx.astype(int), fy.astype(int)
        u, v = fx - i, fy - j
        return (a[j, i] * (1 - u) + a[j, i + 1] * u) * (1 - v) + (a[j + 1, i] * (1 - u) + a[j + 1, i + 1] * u) * v

    def deck(self, x, y):
        """길 높이: 물 위에서는 다리만큼 올라간다."""
        o = np.clip(self.z(x, y, self.over) * 1.6, 0, 1)
        return np.where(o > .02, np.maximum(self.z(x, y), self.level + 3) + 11 * o * o * (3 - 2 * o), self.z(x, y))


def parts(g):
    if g.is_empty:
        return []
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon"] if g.geom_type != "Polygon" else [g]


def height(r, area, rng):
    if r["height"]:
        return min(float(r["height"]), 330)
    if r["num_floors"]:
        return r["num_floors"] * 3.0 + 2
    c = r["class"]
    if c in ("apartments",):
        return rng.uniform(38, 60) if area > 250 else rng.uniform(14, 20)
    if c in ("roof", "parking", "garage"):
        return 5
    if c in ("school", "kindergarten", "church", "religious", "civic"):
        return rng.uniform(10, 17)
    if area < 90:
        return rng.uniform(5, 9)
    if area < 400:
        return rng.uniform(9, 17)
    return rng.uniform(13, 28)


# ── Blender ────────────────────────────────────────────────
def build(w, look):
    import bpy
    import mapbox_earcut as earcut
    rng = np.random.default_rng(7)
    R = w.R
    dusk = look != "day"
    FOG = (0.27, 0.17, 0.22) if dusk else (0.60, 0.71, 0.84)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene

    def mesh(name, v, faces_idx, loop_tot, mats, uv=None, attr=None, mat_i=None, smooth=False):
        me = bpy.data.meshes.new(name)
        v = np.asarray(v, np.float32)
        faces_idx, loop_tot = np.asarray(faces_idx, np.int32), np.asarray(loop_tot, np.int32)
        me.vertices.add(len(v))
        me.vertices.foreach_set("co", v.ravel())
        if not len(loop_tot):       # 점만 (나무 심을 자리)
            me.update()
            ob = bpy.data.objects.new(name, me)
            sc.collection.objects.link(ob)
            return ob
        me.loops.add(len(faces_idx))
        me.loops.foreach_set("vertex_index", faces_idx)
        me.polygons.add(len(loop_tot))
        me.polygons.foreach_set("loop_start", np.r_[0, loop_tot.cumsum()[:-1]].astype(np.int32))
        if uv is not None:
            me.uv_layers.new(name="UV").data.foreach_set("uv", np.asarray(uv, np.float32).ravel())
        if attr is not None:
            me.attributes.new("rnd", "FLOAT", "FACE").data.foreach_set("value", np.asarray(attr, np.float32))
        for m in mats:
            me.materials.append(m)
        if mat_i is not None:
            me.polygons.foreach_set("material_index", np.asarray(mat_i, np.int32))
        me.polygons.foreach_set("use_smooth", np.full(len(loop_tot), smooth))
        me.update(calc_edges=True)
        ob = bpy.data.objects.new(name, me)
        sc.collection.objects.link(ob)
        return ob

    class NT:
        """노드 줄여 쓰기."""
        def __init__(self, name):
            self.m = bpy.data.materials.new(name)
            self.m.use_nodes = True
            self.t = self.m.node_tree
            self.t.nodes.clear()

        def n(self, typ, props=None, **inp):
            nd = self.t.nodes.new(typ)
            for k, v in (props or {}).items():
                setattr(nd, k, v)
            for k, v in inp.items():
                k = int(k[1:]) if k[0] == "i" and k[1:].isdigit() else k.replace("_", " ")
                s = nd.inputs[k]
                if hasattr(v, "is_output"):
                    self.t.links.new(v, s)
                else:
                    s.default_value = (*v, 1) if isinstance(v, tuple) and len(v) == 3 and s.type == "RGBA" else v
            return nd

        def math(self, op, a, b=0.0, c=None):
            kw = {"i0": a, "i1": b}
            if c is not None:
                kw["i2"] = c
            return self.n("ShaderNodeMath", {"operation": op}, **kw).outputs[0]

        def mix(self, f, a, b):
            nd = self.t.nodes.new("ShaderNodeMix")
            nd.data_type = "RGBA"
            for i, v in ((0, f), (6, a), (7, b)):
                if hasattr(v, "is_output"):
                    self.t.links.new(v, nd.inputs[i])
                else:
                    nd.inputs[i].default_value = (*v, 1) if isinstance(v, tuple) else v
            return nd.outputs[2]

        def out(self, shader, fog=True):
            if fog:     # 멀수록 노을색으로 흐려짐 (진짜 안개보다 훨씬 빠름)
                d = self.n("ShaderNodeCameraData").outputs["View Distance"]
                f = self.math("SUBTRACT", 1.0, self.math("EXPONENT", self.math("DIVIDE", self.math("MAXIMUM", self.math("SUBTRACT", d, 1100.0), 0.0), -5200.0)))
                f = self.math("MULTIPLY", f, self.n("ShaderNodeLightPath").outputs["Is Camera Ray"])
                e = self.n("ShaderNodeEmission", Color=FOG, Strength=.9 if dusk else 1.0).outputs[0]
                shader = self.n("ShaderNodeMixShader", i0=f, i1=shader, i2=e).outputs[0]
            self.n("ShaderNodeOutputMaterial", Surface=shader)
            return self.m

    def pbr(nt, color, rough=.8, emit=None, strength=0.0, metal=0.0, **kw):
        return nt.n("ShaderNodeBsdfPrincipled", Base_Color=color, Roughness=rough, Metallic=metal,
                    **({"Emission_Color": emit, "Emission_Strength": strength} if emit is not None else {}), **kw).outputs[0]

    photo = not dusk and bool(aerial(w.cfg))
    # 외벽: UV = (가로 m, 층). 창문·층 띠·켜진 창을 계산으로 그린다
    def facade(name, wx, fill_w, fill_h, walls, glass, lit):
        nt = NT(name)
        uv = nt.n("ShaderNodeSeparateXYZ", Vector=nt.n("ShaderNodeUVMap").outputs[0])
        u, v = nt.math("DIVIDE", uv.outputs[0], wx), nt.math("DIVIDE", uv.outputs[1], 3.0)
        fu, fv = nt.math("FRACT", u), nt.math("FRACT", v)
        inside = lambda f, r: nt.math("LESS_THAN", nt.math("ABSOLUTE", nt.math("SUBTRACT", f, .5)), r / 2)
        win = nt.math("MULTIPLY", inside(fu, fill_w), inside(fv, fill_h))
        win = nt.math("MULTIPLY", win, nt.math("GREATER_THAN", v, 1.0))
        rnd = nt.n("ShaderNodeAttribute", {"attribute_name": "rnd"}).outputs["Fac"]
        cell = nt.n("ShaderNodeCombineXYZ", X=nt.math("FLOOR", u), Y=nt.math("FLOOR", v), Z=nt.math("MULTIPLY", rnd, 977.0)).outputs[0]
        wn = nt.n("ShaderNodeTexWhiteNoise", {"noise_dimensions": "3D"}, Vector=cell)
        on = nt.math("MULTIPLY", win, nt.math("LESS_THAN", wn.outputs[0], lit))
        ramp = nt.n("ShaderNodeValToRGB", Fac=rnd)
        el = ramp.color_ramp.elements
        ramp.color_ramp.interpolation = "CONSTANT"
        while len(el) < len(walls):
            el.new(.5)
        for i, c in enumerate(walls):
            el[i].position, el[i].color = i / len(walls), (*c, 1)
        warm = nt.mix(wn.outputs[1], (1.0, .62, .28), (1.0, .85, .62))
        if photo:      # 창마다 하늘 비침·커튼이 조금씩 다르다
            glass = nt.mix(nt.math("POWER", wn.outputs[0], 2.5), glass, (.42, .45, .46))
        col = nt.mix(win, ramp.outputs[0], glass)
        ro = nt.math("SUBTRACT", .82, nt.math("MULTIPLY", win, .68))
        glow = nt.math("ADD", .25, nt.math("MULTIPLY", nt.math("FRACT", nt.math("MULTIPLY", wn.outputs[0], 71.0)), 1.0 if name == "off" else 1.9))
        return nt.out(pbr(nt, col, ro, warm, nt.math("MULTIPLY", on, glow if dusk else 0.0)))

    if photo:      # 낮 실사판: 밝은 외벽, 넓은 창과 얇은 층 띠 (한국 아파트 비율)
        apt = facade("apt", 3.4, .84, .56, [(.66, .64, .60), (.72, .70, .67), (.58, .56, .53), (.68, .63, .55), (.52, .54, .57)], (.13, .17, .20), 0)
        low = facade("low", 3.4, .56, .46, [(.40, .27, .21), (.62, .58, .52), (.50, .48, .46), (.68, .65, .60), (.44, .36, .31)], (.10, .13, .16), 0)
        off = facade("off", 1.7, .92, .84, [(.30, .34, .38), (.42, .44, .46), (.22, .28, .34), (.55, .56, .57)], (.12, .18, .24), 0)
        hl = facade("hl", 3.4, .84, .56, [(.95, .36, .05), (.90, .33, .05)], (.13, .13, .13), 0)
    else:
      apt = facade("apt", 3.4, .62, .52, [(.46, .41, .35), (.54, .51, .46), (.36, .33, .30), (.50, .43, .33), (.31, .33, .37)], (.05, .07, .10), .30)
      low = facade("low", 2.6, .46, .48, [(.36, .21, .15), (.55, .50, .44), (.42, .40, .38), (.60, .56, .50), (.30, .22, .18)], (.05, .06, .08), .26)
      off = facade("off", 1.8, .90, .80, [(.20, .22, .25), (.32, .33, .34), (.14, .18, .24), (.42, .42, .42)], (.06, .10, .15), .36)
      hl = facade("hl", 3.4, .62, .52, [(.95, .36, .05), (.90, .33, .05)], (.10, .06, .04), .30)
    nt = NT("roof")
    rnd = nt.n("ShaderNodeAttribute", {"attribute_name": "rnd"}).outputs["Fac"]
    roof = nt.out(pbr(nt, nt.mix(nt.math("GREATER_THAN", rnd, .82), nt.mix(rnd, (.20, .19, .18), (.42, .40, .37)), (.12, .24, .17)), .9))
    aer = aerial(w.cfg)
    if aer:        # 지붕에도 항공사진을 위에서 내려 비춘다 (그림은 아래에서 땅과 함께 만든다)
        nt = NT("roof_photo")
        at = nt.n("ShaderNodeMapping", {"vector_type": "TEXTURE"}, Vector=nt.n("ShaderNodeNewGeometry").outputs["Position"])
        at.inputs["Location"].default_value = (-w.R, -w.R, 0)
        at.inputs["Scale"].default_value = (2 * w.R, 2 * w.R, 1)
        roof_tex = nt.n("ShaderNodeTexImage", Vector=at.outputs[0])
        roof = nt.out(pbr(nt, roof_tex.outputs[0], .9))

    # 건물
    V, F, L, UV, A, M = [], [], [], [], [], []
    nv = 0
    site_b = w.site.buffer(2)
    built = bool(w.cfg.get("built"))      # 이미 지어진 단지: 건물을 남기고 우리 단지만 색을 입힌다

    def prism(p, z0, z1, mat, r):
        nonlocal nv
        p = shapely.set_precision(p.simplify(.4), .01)
        for q in parts(p):
            q = shapely.geometry.polygon.orient(q)
            rings = [np.array(c.coords)[:-1] for c in [q.exterior, *q.interiors]]
            for c in rings:
                n = len(c)
                if n < 3:
                    continue
                V.append(np.c_[c, np.full(n, z0)]); V.append(np.c_[c, np.full(n, z1)])
                i = np.arange(n); j = (i + 1) % n
                F.append((np.c_[i, j, j + n, i + n] + nv).ravel()); L.append(np.full(n, 4))
                seg = np.hypot(*(c[j] - c[i]).T)
                bays = np.maximum(np.round(seg / 3.4), 1) * 3.4      # 벽마다 창 칸이 딱 떨어지게
                h = z1 - z0
                o = np.zeros(n)
                if photo and mat in (0, 4):      # 짧은 옆벽(측벽)은 창 없이
                    h = np.where((seg < 13) & (seg > 5), 0, h)
                UV.append(np.stack([np.c_[o, o], np.c_[bays, o], np.c_[bays, o + h], np.c_[o, o + h]], 1).reshape(-1, 2))
                A.append(np.full(n, r)); M.append(np.full(n, mat))
                nv += 2 * n
            pts = np.concatenate(rings)
            tri = np.asarray(earcut.triangulate_float64(pts, np.cumsum([len(c) for c in rings]).astype(np.uint32)), np.int64)
            V.append(np.c_[pts, np.full(len(pts), z1)])
            F.append(tri + nv); L.append(np.full(len(tri) // 3, 3)); UV.append(np.zeros((len(tri), 2)))
            A.append(np.full(len(tri) // 3, r)); M.append(np.full(len(tri) // 3, 3))
            nv += len(pts)

    foot = []
    for g, r in w.data["building"]:
        for p in parts(g):
            if p.area < 25 or r.get("is_underground"):
                continue
            c = p.representative_point()
            if (site_b.contains(c) and not built) or w.water.contains(c):
                continue
            foot.append(p)
            h = height(r, p.area, rng)
            xs, ys = np.array(p.exterior.coords).T
            z = w.z(xs, ys)
            cls = r["class"]
            mat = 0 if cls == "apartments" and h > 20 else 2 if h > 42 or cls in ("office", "commercial") and p.area > 500 else 1
            rr = rng.random()
            if built and site_b.contains(c):
                mat = 4
            prism(p, z.min() - 2, z.min() + h, mat, rr)
            if h > 20:        # 옥탑·난간
                q = shapely.affinity.scale(p, .34, .5) if p.area < 1500 else p.buffer(-9)
                if not q.is_empty:
                    prism(q.intersection(p), z.min() + h, z.min() + h + (6 if mat in (0, 4) else 4), 3, rr)
    mesh("bld", np.concatenate(V), np.concatenate(F), np.concatenate(L), [apt, low, off, roof, hl], np.concatenate(UV), np.concatenate(A), np.concatenate(M))

    # 땅: 토지 종류·도로를 그림 한 장으로 칠해 지형에 덮는다
    PX = .8 if not aer else max(.4, 2 * R / 8192)
    n = int(2 * R / PX)
    im = Image.new("RGB", (n, n), (104, 100, 94))
    em = Image.new("L", (n // 2, n // 2), 0)
    d, de = ImageDraw.Draw(im), ImageDraw.Draw(em)
    T = lambda c, k=PX: [((x + R) / k, (R - y) / k) for x, y in c]
    GREEN = {"park": (62, 86, 42), "grass": (72, 98, 46), "forest": (38, 58, 30), "wood": (38, 58, 30), "garden": (62, 88, 42), "cemetery": (56, 82, 40),
             "pitch": (124, 98, 66), "golf_course": (70, 104, 48), "construction": (140, 116, 88), "school": (128, 112, 90), "scrub": (60, 78, 40),
             "grassland": (80, 98, 52), "sand": (170, 150, 118), "playground": (120, 92, 70), "track": (134, 66, 48), "farmland": (96, 98, 56), "meadow": (80, 98, 52)}
    greens = []
    for g, r in sorted(w.data["land_use"] + w.data["land"], key=lambda t: -t[0].area):
        c = r["class"]
        if c in GREEN:
            for p in parts(g):
                d.polygon(T(p.exterior.coords), fill=GREEN[c])
                if c in ("park", "forest", "wood", "garden", "cemetery", "scrub"):
                    greens.append((p, c))
    roads = []
    for g, r in w.data["segment"]:
        if r["subtype"] == "rail" and r["class"] != "subway":
            for l in getattr(g, "geoms", [g]):
                if l.geom_type == "LineString":
                    d.line(T(l.coords), fill=(78, 68, 60), width=int(5 / PX))
        if r["subtype"] != "road" or r["class"] not in ROAD_W:
            continue
        fl = [f for x in (r.get("road_flags") or []) for f in (x["values"] or [])]
        if "is_tunnel" in fl:
            continue
        for l in getattr(g, "geoms", [g]):
            if l.geom_type == "LineString" and l.length > 3:
                roads.append((l, r["class"], "is_bridge" in fl))
    roads.sort(key=lambda t: ROAD_W[t[1]])
    for l, c, b in roads:
        d.line(T(l.coords), fill=(126, 120, 112), width=max(1, int((ROAD_W[c] + 3) / PX)), joint="curve")
    for l, c, b in roads:
        d.line(T(l.coords), fill=(58, 58, 62) if ROAD_W[c] > 4 else (92, 88, 82), width=max(1, int(ROAD_W[c] / PX)), joint="curve")
    for l, c, b in roads:
        if c in BIG:
            for off_ in (-ROAD_W[c] / 4, ROAD_W[c] / 4):
                o = l.offset_curve(off_)
                for q in getattr(o, "geoms", [o]):
                    if len(q.coords) > 1:
                        d.line(T(q.coords), fill=(150, 148, 140), width=1)
            d.line(T(l.coords), fill=(196, 160, 60), width=1)
            de.line(T(l.coords, PX * 2), fill=150 if c != "secondary" else 95, width=max(1, int(ROAD_W[c] * .9 / PX / 2)))
        elif c in ("tertiary", "residential"):
            de.line(T(l.coords, PX * 2), fill=45, width=2)
    em = em.filter(ImageFilter.GaussianBlur(5))
    for p in ([] if built or aer else parts(w.site)):
        d.polygon(T(p.exterior.coords), fill=(150, 124, 94))
        de.polygon(T(p.exterior.coords, PX * 2), fill=26)
        x0, y0, x1, y1 = p.bounds       # 흙·콘크리트 얼룩 (공사 터 느낌, 건물 모양은 그리지 않음)
        for _ in range(int(p.area / 900)):
            q = Point(rng.uniform(x0, x1), rng.uniform(y0, y1)).buffer(rng.uniform(5, 22), 3)
            if p.contains(q):
                k_ = rng.uniform(.84, 1.10)
                d.polygon(T(q.exterior.coords), fill=tuple(int(v * k_) for v in (150, 124, 94)))
    if aer:
        im, cover = drape(im, aer, w, R, PX)
    noise = np.random.default_rng(1).normal(0, 5, (n // 4, n // 4))
    noise = np.asarray(Image.fromarray(noise.astype(np.float32)).resize((n, n), Image.BILINEAR))
    arr = np.clip(np.asarray(im).astype(np.int16) + noise[..., None].astype(np.int16), 0, 255).astype(np.uint8)
    tmp = Path(os.environ.get("TMPDIR", "/tmp")) / f"place3d-{os.getpid()}"
    tmp.mkdir(exist_ok=True)
    Image.fromarray(arr).save(tmp / "ground.jpg", quality=92)
    em.save(tmp / "emit.png")
    g_im = bpy.data.images.load(str(tmp / "ground.jpg"))
    if aer:
        roof_tex.image = g_im
    nt = NT("ground")
    gc = nt.n("ShaderNodeTexImage", {"image": g_im}).outputs[0]
    e_im = bpy.data.images.load(str(tmp / "emit.png"))
    e_im.colorspace_settings.name = "Non-Color"
    ge = nt.n("ShaderNodeTexImage", {"image": e_im}).outputs[0]
    ground = nt.out(pbr(nt, gc, .95, (1.0, .56, .22), nt.math("MULTIPLY", ge, .55 if dusk else 0.0)))
    k = w.dem.shape[0]
    gx, gy = np.meshgrid(np.linspace(-R, R, k), np.linspace(-R, R, k))
    idx = np.arange(k * k).reshape(k, k)
    q = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1).reshape(-1)
    guv = np.stack([(gx + R) / (2 * R), (gy + R) / (2 * R)], -1).reshape(-1, 2)
    mesh("ground", np.c_[gx.ravel(), gy.ravel(), w.dem.ravel()], q, np.full((k - 1) ** 2, 4), [ground], guv[q], smooth=True)

    # 물
    if not w.water.is_empty:
        nt = NT("water")
        co = nt.n("ShaderNodeNewGeometry").outputs["Position"]
        ns = nt.n("ShaderNodeTexNoise", Vector=co, Scale=.045, Detail=5.0)
        bp = nt.n("ShaderNodeBump", Height=ns.outputs[0], Strength=.22, Distance=6.0)
        wm = nt.out(pbr(nt, (.012, .03, .042) if dusk else (.02, .07, .09), .07, Normal=bp.outputs[0]))
        X = R * 1.0
        mesh("water", [(-X, -X, w.level), (X, -X, w.level), (X, X, w.level), (-X, X, w.level)], [0, 1, 2, 3], [4], [wm])

    # 다리: 물 위를 지나는 큰길
    V, F, L, BM = [], [], [], []
    nv = 0
    for l, c, b in roads:
        if not l.intersects(w.water) or ROAD_W[c] < 6:
            continue
        s = np.arange(0, l.length + 9, 10).clip(max=l.length)
        P = np.array([l.interpolate(t).coords[0] for t in s])
        tn = np.gradient(P, axis=0)
        tn /= np.maximum(np.hypot(*tn.T), 1e-6)[:, None]
        nr = np.c_[-tn[:, 1], tn[:, 0]] * ROAD_W[c] / 2
        z = w.deck(*P.T) + .5
        a = np.stack([np.c_[P + nr, z], np.c_[P - nr, z], np.c_[P - nr, z - 2.6], np.c_[P + nr, z - 2.6]], 1)
        m = len(P)
        V.append(a.reshape(-1, 3))
        i = np.arange(m - 1)[:, None] * 4 + nv
        for e, f in ((0, 1), (1, 2), (2, 3), (3, 0)):
            F.append(np.c_[i + f, i + e, i + 4 + e, i + 4 + f].ravel()); L.append(np.full(m - 1, 4)); BM.append(np.full(m - 1, int(e == 0)))
        nv += 4 * m
        for t in np.arange(20, l.length, 60):      # 교각
            pt = l.interpolate(t)
            if w.water.contains(pt):
                x, y = pt.coords[0]
                zt = float(w.deck(x, y)) - 2
                cs = np.array(pt.buffer(3.2, 2).exterior.coords)[:-1]
                V.append(np.r_[np.c_[cs, np.full(8, w.level - 5)], np.c_[cs, np.full(8, zt)]])
                j = np.arange(8)
                F.append((np.c_[j, (j + 1) % 8, (j + 1) % 8 + 8, j + 8] + nv).ravel()); L.append(np.full(8, 4)); BM.append(np.zeros(8))
                nv += 16
    if V:
        nt = NT("bridge")
        mesh("bridge", np.concatenate(V), np.concatenate(F), np.concatenate(L), [nt.out(pbr(nt, (.23, .22, .21), .85)), ground], mat_i=np.concatenate(BM),
             uv=(np.concatenate(V)[np.concatenate(F), :2] + R) / (2 * R))

    # 나무: 숲·공원·큰길 가로수
    tree_pts = []
    fu = unary_union([f.buffer(1.5) for f in foot])
    road_u = unary_union([l.buffer(ROAD_W[c] / 2 + 1) for l, c, b in roads if ROAD_W[c] > 5])
    shapely.prepare(fu); shapely.prepare(road_u); shapely.prepare(w.water); shapely.prepare(w.site)
    for p, c in greens:
        dens = .012 if c in ("forest", "wood") else .0035
        x0, y0, x1, y1 = p.bounds
        m = int(min((x1 - x0) * (y1 - y0) * dens, 60000))
        if m:
            P = rng.uniform((x0, y0), (x1, y1), (m, 2))
            tree_pts.append(P[shapely.contains_xy(p, *P.T)])
    for l, c, b in roads:
        if ROAD_W[c] >= 11 and not b:
            for sgn in (-1, 1):
                o = l.offset_curve(sgn * (ROAD_W[c] / 2 + 3))
                for q in getattr(o, "geoms", [o]):
                    if q.length > 10:
                        tree_pts.append(np.array([q.interpolate(t).coords[0] for t in np.arange(4, q.length, 11)]))
    # 아파트 단지 안 조경
    for g, r in w.data["land_use"]:
        if r["class"] == "residential":
            for p in parts(g):
                x0, y0, x1, y1 = p.bounds
                P = rng.uniform((x0, y0), (x1, y1), (int((x1 - x0) * (y1 - y0) * .006), 2))
                if len(P):
                    tree_pts.append(P[shapely.contains_xy(p, *P.T)])
    if aer:        # 항공사진이 있는 곳은 사진 속 나무 자리에만 심는다
        a8, cv8 = np.asarray(im), np.asarray(cover)
        px = lambda Q: (((R - Q[:, 1]) / PX).astype(int).clip(0, n - 1), ((Q[:, 0] + R) / PX).astype(int).clip(0, n - 1))
        old = np.concatenate(tree_pts) if tree_pts else np.zeros((0, 2))
        new = rng.uniform(-R, R, (int(4 * R * R * .016), 2))
        iy, ix = px(new)
        c = a8[iy, ix].astype(int)
        green = (cv8[iy, ix] > 0) & (c[:, 1] > c[:, 0] + 8) & (c[:, 1] > c[:, 2] + 6) & (c.sum(1) < 300) & (c.sum(1) > 60)
        tree_pts = [old[cv8[px(old)] == 0], new[green]]
    P = np.concatenate(tree_pts) if tree_pts else np.zeros((0, 2))
    if len(P):
        ok = ~(shapely.contains_xy(fu, *P.T) | shapely.contains_xy(road_u, *P.T) | shapely.contains_xy(w.water, *P.T) | (shapely.contains_xy(w.site, *P.T) & (not built)))
        P = P[ok & (np.abs(P) < R).all(1)]
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1)
        ico = bpy.context.object
        base = np.array([v.co[:] for v in ico.data.vertices])
        tris = np.array([p.vertices[:] for p in ico.data.polygons])
        bpy.data.objects.remove(ico)
        nt = NT("tree")
        oi = nt.n("ShaderNodeObjectInfo").outputs["Random"]
        leaf = nt.mix(oi, (.030, .062, .018), (.085, .115, .032))
        if photo:      # 잎 색은 그 자리 사진 색에서
            at = nt.n("ShaderNodeMapping", {"vector_type": "TEXTURE"}, Vector=nt.n("ShaderNodeObjectInfo").outputs["Location"])
            at.inputs["Location"].default_value = (-R, -R, 0)
            at.inputs["Scale"].default_value = (2 * R, 2 * R, 1)
            leaf = nt.mix(.6, leaf, nt.n("ShaderNodeTexImage", {"image": g_im}, Vector=at.outputs[0]).outputs[0])
        tm = nt.out(pbr(nt, leaf, .95))
        kinds = 5
        which = rng.integers(0, kinds, len(P))
        for kd in range(kinds):
            jit = base * (1 + rng.normal(0, .13, (len(base), 1))) * [1, 1, rng.uniform(1.0, 1.45)] * rng.uniform(2.6, 4.2) + [0, 0, 4]
            t = mesh(f"tree{kd}", jit, tris.ravel(), np.full(len(tris), 3), [tm], smooth=True)
            Q = P[which == kd]
            pts = mesh(f"trees{kd}", np.c_[Q, w.z(*Q.T)], [], [], [])
            t.parent = pts
            pts.instance_type = "VERTS"
    # 단지 터: 빛나는 테두리 + 위로 올라가는 빛 커튼
    ring = np.array(w.site.simplify(2).segmentize(8).exterior.coords)[:-1]
    zr = w.z(*ring.T)
    m = len(ring)
    i = np.arange(m); j = (i + 1) % m
    nt = NT("curtain")
    v = nt.n("ShaderNodeSeparateXYZ", Vector=nt.n("ShaderNodeUVMap").outputs[0]).outputs[1]
    a = nt.math("MULTIPLY", nt.math("POWER", nt.math("SUBTRACT", 1.0, v), 2.2), .85)
    e = nt.n("ShaderNodeEmission", Color=(1.0, .50, .06), Strength=2.2 if dusk else 3.0).outputs[0]
    cm = nt.out(nt.n("ShaderNodeMixShader", i0=a, i1=nt.n("ShaderNodeBsdfTransparent").outputs[0], i2=e).outputs[0], fog=False)
    cu = mesh("curtain", np.r_[np.c_[ring, zr], np.c_[ring, zr + 1]], np.c_[i, j, j + m, i + m].ravel(), np.full(m, 4), [cm],
              np.tile([(0, 0), (1, 0), (1, 1), (0, 1)], (m, 1)))
    nt = NT("line")
    lm = nt.out(nt.n("ShaderNodeEmission", Color=(1.0, .62, .12), Strength=9.0 if dusk else 6.0).outputs[0], fog=False)
    inner = np.array([w.site.buffer(-4).exterior.interpolate(w.site.buffer(-4).exterior.project(Point(p))).coords[0] for p in ring]) if w.site.buffer(-4).geom_type == "Polygon" else ring * .99
    mesh("line", np.r_[np.c_[ring, zr + 1.2], np.c_[inner, zr + 1.2]], np.c_[i, j, j + m, i + m].ravel(), np.full(m, 4), [lm])
    # 자동차 불빛 (프레임마다 움직임)
    lanes = [(l, c, s) for l, c, b in roads if c in BIG and l.length > 40 for s in (-1, 1)]
    ln = np.array([l.length for l, _, _ in lanes])
    cars = rng.choice(len(lanes), int(min(ln.sum() / 32, 6000)), p=ln / ln.sum()) if len(lanes) else np.zeros(0, int)
    c0, cv, cl = rng.random(len(cars)), rng.uniform(11, 19, len(cars)), rng.uniform(.25, .85, len(cars))
    obs = {}
    for nm, col in (("head", (.55, .55, .55) if photo else (1.0, .86, .62)), ("tail", (.16, .17, .19) if photo else (1.0, .05, .02))):
        nt = NT(nm)
        cmt = nt.out(nt.n("ShaderNodeEmission", Color=col, Strength=9.0 if dusk else .6).outputs[0], fog=False)
        B = np.array([(x, y, z) for z in (0, 1.1) for x, y in ((-1.9, -.9), (1.9, -.9), (1.9, .9), (-1.9, .9))])
        FB = np.array([(4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
        ob = mesh(nm, np.zeros((len(cars) * 8, 3)), (FB[None] + np.arange(len(cars))[:, None, None] * 8).ravel(), np.full(len(cars) * 5, 4), [cmt])
        obs[nm] = (ob, B)

    def tick(t, rise):
        co_ = np.r_[np.c_[ring, zr], np.c_[ring, zr + 1 + rise * (w.cfg.get("curtain", 38))]]
        cu.data.vertices.foreach_set("co", co_.astype(np.float32).ravel()); cu.data.update()
        if len(cars):
            pos = np.empty((len(cars), 3)); dr = np.empty((len(cars), 2))
            for a_, li in enumerate(cars):
                l, c, s = lanes[li]
                q = (c0[a_] * l.length + cv[a_] * t) % l.length
                p0, p1 = l.interpolate(q), l.interpolate(min(q + 2, l.length))
                dx, dy = p1.x - p0.x, p1.y - p0.y
                h = math.hypot(dx, dy) or 1
                dr[a_] = dx / h, dy / h
                o = s * cl[a_] * ROAD_W[c] / 2
                pos[a_, :2] = p0.x + dr[a_, 1] * o, p0.y - dr[a_, 0] * o
            pos[:, 2] = w.deck(*pos[:, :2].T) + 1.0
            fwd = np.array([lanes[li][2] for li in cars])
            for nm, k in (("head", 1), ("tail", -1)):
                ob, B = obs[nm]
                # 카메라 쪽으로 오는 차는 흰 불, 가는 차는 빨간 불로 보인다 → 도로 양쪽을 나눠 그림
                use = (fwd == k)[:, None, None]
                bx = B[None, :, 0, None] * dr[:, None] + B[None, :, 1, None] * np.c_[-dr[:, 1], dr[:, 0]][:, None]
                P3 = np.concatenate([pos[:, None, :2] + bx, np.broadcast_to(pos[:, None, 2:] + B[None, :, 2:], (len(cars), 8, 1))], 2)
                P3 = np.where(use, P3, [0, 0, -500.0])
                ob.data.vertices.foreach_set("co", P3.astype(np.float32).ravel()); ob.data.update()

    # 하늘·해
    wo = bpy.data.worlds.new("w")
    sc.world = wo
    wo.use_nodes = True
    t = wo.node_tree
    t.nodes.clear()
    tc = t.nodes.new("ShaderNodeTexCoord"); sp = t.nodes.new("ShaderNodeSeparateXYZ"); rp = t.nodes.new("ShaderNodeValToRGB")
    bg = t.nodes.new("ShaderNodeBackground"); ou = t.nodes.new("ShaderNodeOutputWorld")
    t.links.new(tc.outputs["Generated"], sp.inputs[0]); t.links.new(sp.outputs[2], rp.inputs[0]); t.links.new(bg.outputs[0], ou.inputs[0])
    stops = [(0, FOG), (.07, (.36, .19, .19)), (.20, (.17, .13, .25)), (.45, (.05, .07, .19)), (1, (.03, .05, .13))] if dusk else [(0, FOG), (.14, (.44, .60, .82)), (.4, (.17, .34, .66)), (1, (.08, .20, .5))]
    e = rp.color_ramp.elements
    while len(e) < len(stops):
        e.new(.5)
    for s, (p, c) in zip(e, stops):
        s.position, s.color = p, (*c, 1)
    mp = t.nodes.new("ShaderNodeMapping"); nz = t.nodes.new("ShaderNodeTexNoise"); cr = t.nodes.new("ShaderNodeValToRGB"); mx = t.nodes.new("ShaderNodeMix")
    mp.inputs["Scale"].default_value = (1.6, 1.6, 9)
    nz.inputs["Scale"].default_value, nz.inputs["Detail"].default_value = 2.2, 7
    cr.color_ramp.elements[0].position, cr.color_ramp.elements[1].position = .50, .78
    cr.color_ramp.elements[1].color = (.55, .55, .55, 1)
    mx.data_type = "RGBA"
    mx.inputs[7].default_value = (.52, .24, .20, 1) if dusk else (.95, .93, .90, 1)
    for x, y in ((tc.outputs["Generated"], mp.inputs[0]), (mp.outputs[0], nz.inputs[0]), (nz.outputs[0], cr.inputs[0]), (cr.outputs[0], mx.inputs[0]), (rp.outputs[0], mx.inputs[6]), (mx.outputs[2], bg.inputs[0])):
        t.links.new(x, y)
    bg.inputs[1].default_value = .9 if dusk else 1.0
    sl = bpy.data.lights.new("sun", "SUN")
    sl.energy, sl.angle, sl.color = (2.6, .02, (1.0, .56, .30)) if dusk else (4.4, .01, (1.0, .80, .58))
    so = bpy.data.objects.new("sun", sl)
    so.rotation_euler = (math.radians(78 if dusk else 62), 0, math.radians(w.cfg.get("sun_az", -70)))
    sc.collection.objects.link(so)
    print("건물", len(foot), "나무", len(P), "차", len(cars), flush=True)
    return sc, tick


CREDIT = "3D 그림 · 실제와 다를 수 있음 · © OpenStreetMap·Overture Maps"
CREDIT_AIR = "3D 그림 · 실제와 다를 수 있음 · 항공사진 국토지리정보원 · © OpenStreetMap·Overture Maps"


def paint(cfg, im, pts, sec):
    """라벨(흰 알약 + 핀)을 그림 위에. 화면 밖·카메라 뒤·위아래 버튼 자리는 뺀다."""
    from PIL import ImageFont
    W, H = im.size
    k = W / 1080
    font = ImageFont.truetype(str(Path(__file__).resolve().parent.parent / "fonts/Pretendard-Bold.otf"), round(40 * k))
    d = ImageDraw.Draw(im, "RGBA")
    used = []
    for lb, (x, y, gx, gy, z, *hid) in zip(cfg.get("labels", []), pts):
        a = min(1, max(0, (sec - lb.get("t", 0)) / .3))
        x, y, gx, gy = x * W, y * H, gx * W, gy * H
        w, h = d.textlength(lb["text"], font=font) / 2 + 26 * k, 34 * k
        top, bot = (230 * k, H - 650 * k) if H > W * 1.5 else (h + 20, H - h - 20)
        if z <= 0 or a <= 0 or not (w + 20 < x < W - w - 20 and top < y < bot) or any(abs(x - u) < w + v and abs(y - t) < 2 * h + 8 for u, t, v in used):
            continue
        used.append((x, y, w))
        c = lambda *v: (*v, int(255 * a))
        if not any(hid):     # 건물에 가린 곳이면 핀을 찍지 않는다 (앞 건물에 역이 있는 것처럼 보임)
            d.line([(x, y + h - 4), (gx, gy)], fill=c(255, 255, 255), width=max(2, round(4 * k)))
            d.ellipse([gx - 9 * k, gy - 9 * k, gx + 9 * k, gy + 9 * k], fill=c(255, 196, 40))
        d.rounded_rectangle([x - w, y - h, x + w, y + h], h, fill=c(255, 255, 255))
        d.text((x, y), lb["text"], font=font, fill=c(15, 30, 61), anchor="mm")
    return im


def to_mp4(cfg, out, dest):
    """프레임 + 라벨 → mp4 (24fps로 그린 것을 30fps로 담음)."""
    import subprocess
    track = json.loads((out / "track.json").read_text())
    files = sorted(out.glob("f_*.jpg"))
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    W, H = 1080, 1920
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(cfg["fps"]), "-i", "-",
                           "-r", "30", "-c:v", "libx264", "-crf", "17", "-preset", "medium", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(dest)], stdin=subprocess.PIPE)
    for i, f in enumerate(files):
        im = Image.open(f).convert("RGB").resize((W, H), Image.LANCZOS)
        n = int(f.stem[2:])
        paint(cfg, im, track.get(str(n), []), n / cfg["fps"])
        if i == len(files) * 2 // 3:
            im.save(dest.with_suffix(".jpg"), quality=92)
        ff.stdin.write(im.tobytes())
    ff.stdin.close()
    if ff.wait():
        sys.exit("ffmpeg 실패")
    print(dest, len(files), "장")


def ease(t):
    return t * t * (3 - 2 * t)


def presets(key, lon, lat, built, look, site):
    """단지 좌표 하나로 설정 3개: clip(날아 들어가는 4초 영상), near·side(멈춘 그림). 가까운 역 이름은 지도 자료에서 자동."""
    import pyarrow.parquet as pq
    cfg = {"key": key, "lon": lon, "lat": lat, "radius": 1500 if built else 2300, "site": site, "built": built, "curtain": 14 if built else 38}
    cache = Path.home() / ".cache/place3d" / key
    fetch(cfg, cache)
    w = World(cfg, cache)
    size = math.sqrt(w.site.area)
    st = {}
    for r in pq.read_table(cache / "infrastructure.parquet").to_pylist():
        nm = ((r["names"] or {}).get("primary") or "").split("(")[0].strip()
        if r["class"] in ("subway_station", "railway_station") and nm:
            c = wkb.loads(r["geometry"]).centroid
            m = Point((c.x - lon) * w.kx, (c.y - lat) * w.ky).distance(w.site)
            nm = nm if nm.endswith("역") else nm + "역"
            if m < 1300 and m < st.get(nm, (9e9,))[0]:
                st[nm] = (m, c.x, c.y)
    near = sorted(st.items(), key=lambda t: t[1][0])[:3]
    labels = [{"text": n, "lon": x, "lat": y, "h": 90} for n, (m, x, y) in near]
    az = 200
    if near:        # 역이 바로 앞이면 역 너머로 단지를 보고, 멀면 역이 단지 뒤쪽에 보이게
        x, y = (near[0][1][1] - lon) * w.kx, (near[0][1][2] - lat) * w.ky
        az = (math.degrees(math.atan2(x, y)) + (180 if near[0][1][0] > 250 else 0) + 25) % 360
    D = max(330, size * 1.9)
    base = {**cfg, "look": look, "exposure": .15 if look == "day" else .35, "labels": labels, "sun_az": az - 110}
    still = lambda a_, d, h: {**base, "sec": 1, "fps": 24, "reveal": [-2, -1], "sun_az": a_ - 110,
                              "cam": [{"t": t, "az": a_, "dist": d, "alt": h, "look": [0, 0, 20]} for t in (0, 1)]}
    dst = Path("specs/place3d")
    dst.mkdir(parents=True, exist_ok=True)
    for nm, c in (("clip", {**base, "sec": 4, "fps": 24, "reveal": [.8, 2.2], "labels": [{**x, "t": 2.0} for x in labels],
                            "cam": [{"t": 0, "az": az - 28, "dist": D * 2.1, "alt": D * .55, "look": [0, 0, 40]}, {"t": 4, "az": az, "dist": D * 1.15, "alt": D * .75, "look": [0, 0, 10]}]}),
                  ("near", still(az, D, D * .65)), ("side", still(az + 130, D * 1.2, D * .8))):
        (dst / f"{key}-{nm}.json").write_text(json.dumps(c, ensure_ascii=False, indent=1))
        print(dst / f"{key}-{nm}.json")
    print("역(직선거리):", ", ".join(f"{n} {m:.0f}m" for n, (m, _, _) in near) or "1.3km 안에 없음")


def cam_at(keys, t):
    ks = [k["t"] for k in keys]
    i = max(0, min(len(ks) - 2, int(np.searchsorted(ks, t, "right")) - 1))
    a, b = keys[i], keys[i + 1]
    u = ease(min(1, max(0, (t - a["t"]) / (b["t"] - a["t"]))))
    m = lambda k: a[k] + (b[k] - a[k]) * u
    look = np.array(a["look"], float) * (1 - u) + np.array(b["look"], float) * u
    az = math.radians(m("az"))
    return look + [math.sin(az) * m("dist"), math.cos(az) * m("dist"), m("alt")], look


def main():
    if sys.argv[1:2] == ["init"]:
        ap = argparse.ArgumentParser(prog="place3d.py init")
        ap.add_argument("key"); ap.add_argument("lonlat", help="경도,위도 ('청약조사' 좌표 열 그대로)")
        ap.add_argument("--built", action="store_true", help="이미 지어진 단지"); ap.add_argument("--look", default="day", choices=["day", "dusk"])
        ap.add_argument("--name", help="지도에 적힌 단지 이름 (좌표로 못 찾을 때)"); ap.add_argument("--radius", type=float, help="그래도 없으면 반지름 m")
        a = ap.parse_args(sys.argv[2:])
        lon, lat = map(float, a.lonlat.split(","))
        return presets(a.key, lon, lat, a.built, a.look, {"name": a.name} if a.name else {"radius": a.radius} if a.radius else {})
    ap = argparse.ArgumentParser()
    ap.add_argument("cfg"); ap.add_argument("--out", required=True)
    ap.add_argument("--jpg", help="멈춘 그림 한 장: 첫 프레임에 라벨을 얹어 이 경로로")
    ap.add_argument("--still", help="이 프레임만 (예: 0,40,95)")
    ap.add_argument("--scale", type=int, default=100); ap.add_argument("--spp", type=int, default=16)
    ap.add_argument("--size", default="720x1280")
    ap.add_argument("--mp4", help="다 그린 뒤 이 경로로 영상 만들기 (프레임이 다 있으면 영상만)")
    a = ap.parse_args()
    cfg = {"radius": 2300, "sec": 4, "fps": 24, "look": "dusk", **json.loads(Path(a.cfg).read_text())}
    out = Path(a.out)
    if a.mp4 and (out / "track.json").exists() and len(list(out.glob("f_*.jpg"))) == round(cfg["sec"] * cfg["fps"]):
        return to_mp4(cfg, out, a.mp4)
    cache = Path.home() / ".cache/place3d" / cfg["key"]
    fetch(cfg, cache)
    w = World(cfg, cache)
    import bpy
    from bpy_extras.object_utils import world_to_camera_view
    from mathutils import Vector
    t0 = time.time()
    sc, tick = build(w, cfg["look"])
    cd = bpy.data.cameras.new("c")
    cd.lens, cd.clip_end, cd.sensor_fit = cfg.get("lens", 30), 20000, "VERTICAL"
    cd.sensor_height = 36
    cam = bpy.data.objects.new("c", cd)
    sc.collection.objects.link(cam)
    sc.camera = cam
    r = sc.render
    r.engine = "CYCLES"
    r.resolution_x, r.resolution_y = map(int, a.size.split("x"))
    r.resolution_percentage = a.scale
    r.image_settings.file_format = "JPEG"
    r.image_settings.quality = 95
    r.use_persistent_data = True
    c = sc.cycles
    c.samples, c.use_denoising, c.denoiser = a.spp, True, "OPENIMAGEDENOISE"
    c.denoising_quality, c.denoising_prefilter = "BALANCED", "FAST"
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces, c.transparent_max_bounces = 3, 1, 2, 8
    c.sample_clamp_indirect, c.use_light_tree = 4, False
    c.caustics_reflective = c.caustics_refractive = False
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = cfg.get("contrast", "AgX - High Contrast")
    sc.view_settings.exposure = cfg.get("exposure", .35)
    print(f"세움 {time.time() - t0:.0f}초", flush=True)
    out.mkdir(parents=True, exist_ok=True)
    N = round(cfg["sec"] * cfg["fps"])
    if a.jpg:
        a.still = a.still or "0"
    frames = [int(v) for v in a.still.split(",")] if a.still else range(N)
    track = {}
    rv = cfg.get("reveal", [0, 1])
    for f in frames:
        t = f / cfg["fps"]
        eye, look = cam_at(cfg["cam"], t)
        eye[2] = max(eye[2], float(w.z(eye[0], eye[1])) + 25)
        cam.location = eye
        cam.rotation_euler = (Vector(look) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
        tick(t, ease(min(1, max(0, (t - rv[0]) / max(rv[1] - rv[0], .01)))))
        bpy.context.view_layer.update()
        track[f] = []
        for lb in cfg.get("labels", []):
            x, y = (lb["lon"] - cfg["lon"]) * w.kx, (lb["lat"] - cfg["lat"]) * w.ky
            p = world_to_camera_view(sc, cam, Vector((x, y, float(w.z(x, y)) + lb.get("h", 60))))
            g = world_to_camera_view(sc, cam, Vector((x, y, float(w.z(x, y)))))
            top = Vector((x, y, float(w.z(x, y)) + 12))
            ray = top - Vector(eye)
            hit, at, *_ = sc.ray_cast(bpy.context.evaluated_depsgraph_get(), Vector(eye), ray.normalized(), distance=ray.length)
            track[f].append([p.x, 1 - p.y, g.x, 1 - g.y, p.z, bool(hit and (at - top).length > 60)])
        fp = out / f"f_{f:04d}.jpg"
        if not fp.exists() or a.still:
            t1 = time.time()
            r.filepath = str(fp)
            bpy.ops.render.render(write_still=True)
            print(f"{f} {time.time() - t1:.1f}초", flush=True)
    for v in track.values():     # 영상 도중에 핀이 깜빡이지 않게 마지막 프레임 기준으로 통일
        for q, last in zip(v, track[frames[-1]]):
            q[5] = last[5]
    (out / "track.json").write_text(json.dumps(track))
    if a.jpg:
        im = Image.open(out / f"f_{frames[0]:04d}.jpg").convert("RGB")
        Path(a.jpg).parent.mkdir(parents=True, exist_ok=True)
        paint(cfg, im, track[frames[0]], 99).save(a.jpg, quality=92)
        print(a.jpg)
    if a.mp4 and not a.still:
        to_mp4(cfg, out, a.mp4)


if __name__ == "__main__":
    main()
