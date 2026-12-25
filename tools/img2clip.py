"""둘째 축(film.py) — 장면 사진(가상 인물)을 2초쯤 움직이는 영상으로 (2026-12-25).

실행: python3 tools/img2clip.py <목록.json>    목록: [{"img": "photos/film/<편>/1.jpg", "out": "photos/film/<편>/1.mp4", "prompt": "영어 움직임", "seed": 1}]
- 모델: FastWan2.2-TI2V-5B (Apache 2.0) 를 CPU로 직접 돌림 — 키·한도·요금 없음. 3번 만에 그리는 판이라 빠르다.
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
SKIP = 6
SIGMAS = (1.0, 0.757, 0.522)            # 이 모델이 배운 3단계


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
    ap.add_argument("--size", default="544x960")
    ap.add_argument("--frames", type=int, default=49)      # 24장/초, 4의 배수 + 1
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
    root = snapshot_download(MODEL, ignore_patterns=["*.png", "*.jpg", "*.gif", "*.mp4"])   # 있으면 다시 받지 않음
    w, h = map(int, a.size.split("x"))
    bf = torch.bfloat16
    CACHE.mkdir(parents=True, exist_ok=True)
    key = lambda *x: CACHE / (hashlib.md5(repr(x).encode()).hexdigest()[:16] + ".pt")
    ek = [key("글", j["prompt"]) for j in jobs]
    zk = [key("움직임", j["prompt"], Path(j["img"]).stat().st_size, j.get("seed", 1), a.size, a.frames) for j in jobs]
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
            net = WanTransformer3DModel.from_pretrained(root, subfolder="transformer", torch_dtype=bf, low_cpu_mem_usage=True)
            for j, e, z in zip(jobs, ek, zk):
                if z.exists():
                    continue
                t = time.time()
                e = torch.load(e)
                im = ImageOps.fit(Image.open(j["img"]).convert("RGB"), (w, h), Image.LANCZOS)
                px = torch.from_numpy(np.asarray(im).copy()).permute(2, 0, 1)[None, :, None].float() / 127.5 - 1
                cond = (vae.encode(px.to(bf)).latent_dist.mode().float() - mean) / std
                g = torch.Generator().manual_seed(j.get("seed", 1))
                shape = (1, cond.shape[1], (a.frames - 1) // 4 + 1, cond.shape[3], cond.shape[4])
                x = torch.randn(shape, generator=g)
                keep = torch.ones(shape[2:])
                keep[0] = 0                                 # 첫 장면은 사진 그대로 두고 그 뒤만 그린다
                for i, s in enumerate(SIGMAS):
                    x[:, :, :1] = cond
                    ts = (keep[:, ::2, ::2] * round(s * 1000)).flatten()[None]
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
            # 앞 몇 장은 사진에서 움직임으로 넘어가며 밝기가 튀므로 버리고, 나머지는 색을 원본 사진에 맞춘다 (장면마다 같은 값이라 깜빡이지 않음)
            y = y[SKIP:].permute(0, 2, 3, 1).numpy()
            src = np.asarray(ImageOps.fit(Image.open(j["img"]).convert("RGB"), (w, h), Image.LANCZOS)) / 255
            m0, s0, m1, s1 = y.mean((0, 1, 2)), y.std((0, 1, 2)), src.mean((0, 1)), src.std((0, 1))
            y = (y - m0) * np.clip(s1 / s0, .75, 1.15) + m1
            fr = (y.clip(0, 1) * 255).round().astype("uint8")
            out = Path(j["out"])
            out.parent.mkdir(parents=True, exist_ok=True)
            p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", "24", "-i", "-",
                                  "-c:v", "libx264", "-crf", "18", "-preset", "slow", "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
            p.communicate(fr.tobytes())
            say(f"영상 {out}", t)


if __name__ == "__main__":
    sys.exit(main())
