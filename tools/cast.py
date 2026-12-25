"""둘째 축(film.py) 장면 만들기 — 같은 가상 인물, 편마다 다른 옷·장소 (2026-12-25 사용자 결정).

실행: python3 tools/cast.py <목록.json>      목록: [{"out": "photos/film/<편>/1.jpg", "prompt": "영어 장면", "refs": ["photos/cast/lead.jpg"], "seed": 1}]
- 모델: FLUX.2 [klein] 4B (Apache 2.0, 상업 이용 가능) 를 이 컴퓨터 CPU로 직접 돌림 — 키·한도·요금 없음.
- refs 에 인물 기준 사진을 넣으면 얼굴을 유지한 채 옷·장소만 바뀐다 (최대 4장). 주인공은 lead.jpg(얼굴) + lead-body.jpg(체형) 두 장을 같이 — 얼굴만 넣으면 머리가 크고 어깨가 좁게 나온다 (2026-12-25). 실제 사람 사진은 넣지 않는다 — 가상 인물만.
- 이미 있는 out 은 건너뜀 (--force 로 다시).
"""
import argparse
import gc
import json
import sys
import time
from pathlib import Path

MODEL = "black-forest-labs/FLUX.2-klein-4B"
STYLE = ("Cinematic film still, photorealistic, shot on 35mm, shallow depth of field, natural skin texture, soft balanced exposure with detail in the highlights, not overexposed, "
         "realistic Korean setting, no text, no letters, no logo, no watermark.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("jobs")
    ap.add_argument("--size", default="720x1280")
    ap.add_argument("--steps", type=int, default=4)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    jobs = [j for j in json.loads(Path(a.jobs).read_text()) if a.force or not Path(j["out"]).exists()]
    if not jobs:
        return print("만들 장면 없음")
    import torch
    from diffusers import Flux2KleinPipeline
    from PIL import Image
    w, h = map(int, a.size.split("x"))
    kw = {"torch_dtype": torch.bfloat16, "low_cpu_mem_usage": True}
    t = time.time()
    with torch.inference_mode():
        # 메모리(15GB)를 넘지 않게: 글 이해 모델로 문장을 먼저 다 읽고 내린 뒤, 그림 모델을 올린다
        enc = Flux2KleinPipeline.from_pretrained(MODEL, transformer=None, vae=None, **kw)
        emb = [enc.encode_prompt(f"{j['prompt']} {STYLE}")[0].clone() for j in jobs]
        del enc
        gc.collect()
        print(f"문장 {len(jobs)}개 {time.time() - t:.0f}초", flush=True)
        pipe = Flux2KleinPipeline.from_pretrained(MODEL, text_encoder=None, tokenizer=None, **kw)
        for j, e in zip(jobs, emb):
            t = time.time()
            refs = [Image.open(r).convert("RGB") for r in j.get("refs", [])]
            im = pipe(image=refs or None, prompt_embeds=e, width=w, height=h, num_inference_steps=a.steps,
                      guidance_scale=1.0, generator=torch.Generator().manual_seed(j.get("seed", 1))).images[0]
            out = Path(j["out"])
            out.parent.mkdir(parents=True, exist_ok=True)
            im.save(out, quality=93)
            print(f"{out} {time.time() - t:.0f}초", flush=True)


if __name__ == "__main__":
    sys.exit(main())
