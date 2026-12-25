"""둘째 축(film.py) — 장면 사진(가상 인물)을 2초쯤 움직이는 영상으로 (2026-12-25).

실행: python3 tools/img2clip.py <목록.json>    목록: [{"img": "photos/film/<편>/1.jpg", "out": "photos/film/<편>/1.mp4", "prompt": "영어 움직임", "seed": 1, "frames": 41}]
- 모델: Wan2.2-TI2V-5B(Apache 2.0)를 사진 → 영상 4단계로 줄인 Turbo 판을 CPU로 직접 돌림 — 키·한도·요금 없음. 704×1280 한 컷에 7~9분.
- 실제 사람 사진은 넣지 않는다 — tools/cast.py 로 만든 가상 인물만.
"""
import argparse
import gc
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

MODEL = "FastVideo/FastWan2.2-TI2V-5B-FullAttn-Diffusers"
CACHE = Path.home() / ".cache" / "img2clip"
SKIP = 1
NET = "yetter-ai/Wan2.2-TI2V-5B-Turbo-Diffusers"      # 사진 → 영상으로 훈련된 판 (2026-12-25: FastWan은 글 → 영상용이라 사진을 넣으면 머리·피부가 뭉개짐)
SIGMAS = (1.0, 0.9375, 0.8333, 0.625)   # 이 모델이 배운 4단계


def tone(y, target=0.38, strength=0.3):
    """밝기 고르기 (2026-12-25 사용자 지적 "장면이 너무 밝다"). 원본 사진의 밝기에 맞추면 창문·벽이 하얗게 날아가므로 맞추지 않는다.
    넓게 본 밝기로 밝은 자리(창문·흰 벽)는 누르고 어두운 자리(그늘진 얼굴)는 조금 올린 뒤, 가장 밝은 부분을 0.88 아래로 부드럽게 눌러 디테일을 남긴다.
    y: (장면, 세로, 가로, 3) 0~1."""
    import numpy as np
    from PIL import Image, ImageFilter
    rgb = np.array([.2126, .7152, .0722], "float32")
    out = np.empty_like(y, dtype="float32")
    h, w = y.shape[1:3]
    for n, f in enumerate(y.clip(0, 1)):
        wide = Image.fromarray(((f @ rgb) * 255).astype("uint8")).resize((w // 4, h // 4)).filter(ImageFilter.GaussianBlur(11)).resize((w, h), Image.BICUBIC)
        gain = ((target + .08) / (np.asarray(wide, "float32") / 255 + .08)) ** strength
        dark = (f @ rgb).mean() < .25                      # 밤 장면은 밤으로 둔다
        z = f * (np.minimum(gain, 1.0) if dark else gain)[..., None]
        z = np.where(z > .62, .62 + .26 * np.tanh((z - .62) / .26), z)
        lum = (z @ rgb)[..., None]
        out[n] = lum + (z - lum) * .9                      # 모델이 진하게 그리는 색을 조금 뺀다
    return out


def fast_decoder():
    """가벼운 해독기 taew2_2 (TAEHV, MIT) — 원래 해독기(5분 이상)보다 수십 배 빠르다. 구조는 가중치 파일 이름 그대로."""
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    from huggingface_hub import hf_hub_download
    from safetensors.torch import load_file

    class Mem(nn.Module):                                   # 앞 장면을 같이 보고 그려서 깜빡이지 않음
        def __init__(self, n):
            super().__init__()
            self.conv = nn.Sequential(nn.Conv2d(n * 2, n, 3, padding=1), nn.ReLU(), nn.Conv2d(n, n, 3, padding=1), nn.ReLU(), nn.Conv2d(n, n, 3, padding=1))

        def forward(self, x):
            return F.relu(self.conv(torch.cat([x, torch.cat([torch.zeros_like(x[:1]), x[:-1]])], 1)) + x)

    class Grow(nn.Module):                                  # 장면 수 늘리기
        def __init__(self, n, k):
            super().__init__()
            self.conv = nn.Conv2d(n, n * k, 1, bias=False)

        def forward(self, x):
            return self.conv(x).reshape(-1, *x.shape[1:])

    class Clamp(nn.Module):
        def forward(self, x):
            return torch.tanh(x / 3) * 3
    up = lambda: nn.Upsample(scale_factor=2)
    c = lambda a, b: nn.Conv2d(a, b, 3, padding=1, bias=False)
    net = nn.Sequential(Clamp(), nn.Conv2d(48, 256, 3, padding=1), nn.ReLU(), Mem(256), Mem(256), Mem(256), up(), Grow(256, 1), c(256, 128),
                        Mem(128), Mem(128), Mem(128), up(), Grow(128, 2), c(128, 64), Mem(64), Mem(64), Mem(64), up(), Grow(64, 2), c(64, 64),
                        nn.ReLU(), nn.Conv2d(64, 12, 3, padding=1))
    sd = load_file(hf_hub_download("Kijai/WanVideo_comfy", "taew2_2.safetensors"))
    net.load_state_dict({k[8:]: v.float() for k, v in sd.items() if k.startswith("decoder.")})
    return lambda z: F.pixel_shuffle(net.float()(z[0].permute(1, 0, 2, 3).float()), 2)[3:].clamp(0, 1)      # 장면, 3, 세로, 가로


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("jobs")
    ap.add_argument("--size", default="704x1280")
    ap.add_argument("--frames", type=int, default=41)      # 24장/초, 4의 배수 + 1
    ap.add_argument("--best", action="store_true", help="원래 해독기로 풀기 (느림)")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    jobs = [j for j in json.loads(Path(a.jobs).read_text()) if a.force or not Path(j["out"]).exists()]
    if not jobs:
        return print("만들 영상 없음")
    import numpy as np
    import torch
    from diffusers import AutoencoderKLWan, WanTransformer3DModel
    from huggingface_hub import snapshot_download
    from PIL import Image, ImageOps
    from transformers import AutoTokenizer, UMT5EncoderModel
    root = snapshot_download(MODEL, ignore_patterns=["*.png", "*.jpg", "*.gif", "*.mp4", "transformer/*.safetensors"])   # 있으면 다시 받지 않음
    w, h = map(int, a.size.split("x"))
    bf = torch.bfloat16
    CACHE.mkdir(parents=True, exist_ok=True)
    key = lambda *x: CACHE / (hashlib.md5(repr(x).encode()).hexdigest()[:16] + ".pt")
    ek = [key("글", j["prompt"]) for j in jobs]
    zk = [key("움직임", NET, SIGMAS, j["prompt"], Path(j["img"]).stat().st_size, j.get("seed", 1), a.size, j.get("frames", a.frames)) for j in jobs]
    say = lambda what, t: print(f"{what} {time.time() - t:.0f}초", flush=True)
    # 메모리(15GB)를 넘지 않게 글 → 움직임 → 영상 순서로 모델을 하나씩만 올린다. 중간 결과는 저장해 두어 끊겨도 이어서 한다
    with torch.inference_mode():
        todo = [(j, e) for j, e, z in zip(jobs, ek, zk) if not e.exists() and not z.exists()]
        if todo:
            t = time.time()
            tok = AutoTokenizer.from_pretrained(root, subfolder="tokenizer")
            te = UMT5EncoderModel.from_pretrained(root, subfolder="text_encoder", torch_dtype=bf, low_cpu_mem_usage=True)
            for j, f in todo:
                x = tok(j["prompt"], padding="max_length", max_length=512, truncation=True, return_tensors="pt")
                e = te(x.input_ids, x.attention_mask).last_hidden_state
                e[:, int(x.attention_mask.sum()):] = 0
                torch.save(e.clone(), f)
            del te
            gc.collect()
            say(f"글 {len(todo)}개", t)
        vae = AutoencoderKLWan.from_pretrained(root, subfolder="vae", torch_dtype=bf)
        mean = torch.tensor(vae.config.latents_mean).view(1, -1, 1, 1, 1)
        std = torch.tensor(vae.config.latents_std).view(1, -1, 1, 1, 1)
        if any(not z.exists() for z in zk):
            net = WanTransformer3DModel.from_pretrained(snapshot_download(NET, allow_patterns=["transformer/*"]), subfolder="transformer", torch_dtype=bf, low_cpu_mem_usage=True)
            for j, e, z in zip(jobs, ek, zk):
                if z.exists():
                    continue
                t = time.time()
                e = torch.load(e)
                im = ImageOps.fit(Image.open(j["img"]).convert("RGB"), (w, h), Image.LANCZOS)
                px = torch.from_numpy(np.asarray(im).copy()).permute(2, 0, 1)[None, :, None].float() / 127.5 - 1
                cond = (vae.encode(px.to(bf)).latent_dist.mode().float() - mean) / std
                g = torch.Generator().manual_seed(j.get("seed", 1))
                shape = (1, cond.shape[1], (j.get("frames", a.frames) - 1) // 4 + 1, cond.shape[3], cond.shape[4])
                x = torch.randn(shape, generator=g)
                keep = torch.ones(shape[2:])
                keep[0] = 0                                 # 첫 장면은 사진 그대로 두고 그 뒤만 그린다
                for i, s in enumerate(SIGMAS):
                    x[:, :, :1] = cond
                    ts = (keep[:, ::2, ::2] * s * 1000).flatten()[None]
                    v = net(hidden_states=x.to(bf), timestep=ts, encoder_hidden_states=e, return_dict=False)[0].float()
                    x0 = x - s * v
                    n = SIGMAS[i + 1] if i + 1 < len(SIGMAS) else 0
                    x = (1 - n) * x0 + n * torch.randn(shape, generator=g) if n else x0
                x[:, :, :1] = cond
                torch.save(x.clone(), z)
                say(f"움직임 {j['out']}", t)
            del net
            gc.collect()
        dec = None if a.best else fast_decoder()
        for j, z in zip(jobs, zk):
            t = time.time()
            if a.best:                                      # 원래 해독기 (한 편에 5분 이상)
                y = (vae.decode((torch.load(z) * std + mean).to(bf), return_dict=False)[0][0].float().clamp(-1, 1).permute(1, 0, 2, 3) + 1) / 2
            else:
                y = dec(torch.load(z))
            y = tone(y[SKIP:].permute(0, 2, 3, 1).numpy())
            fr = (y.clip(0, 1) * 255).round().astype("uint8")
            out = Path(j["out"])
            out.parent.mkdir(parents=True, exist_ok=True)
            p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", "24", "-i", "-",
                                  "-c:v", "libx264", "-crf", "18", "-preset", "slow", "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
            p.communicate(fr.tobytes())
            say(f"영상 {out}", t)


if __name__ == "__main__":
    sys.exit(main())
