"""AI画像を作る(このPCのGPUだけで動く。.venv-img の Python で実行される)。

使い方: .venv-img\\Scripts\\python.exe -m vpost.gen_images 仕事.json
仕事.json: {"out_dir": "...", "items": [{"file": "a03.png", "prompt": "..."}]}
モデル: Stable Diffusion XL 1.0(商用利用できる許諾)。外には何も送らない(最初のモデル取得を除く)。
"""
import hashlib
import json
import os
import sys
from pathlib import Path

DEFAULT_STYLE = "cinematic illustration, dramatic lighting, rich colors"
COMMON = "vertical composition, no text, no letters, no watermark, no logo"
NEGATIVE = ("text, letters, words, watermark, logo, signature, photo of a real person, celebrity, "
            "portrait of a famous person, deformed, extra fingers, blurry, low quality")
MODEL = "stabilityai/stable-diffusion-xl-base-1.0"
W, H, STEPS = 768, 1344, 26


def main(job_path: str) -> None:
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    import torch
    from diffusers import StableDiffusionXLPipeline
    job = json.loads(Path(job_path).read_text(encoding="utf-8"))
    out = Path(job["out_dir"])
    out.mkdir(parents=True, exist_ok=True)
    pipe = StableDiffusionXLPipeline.from_pretrained(
        MODEL, torch_dtype=torch.float16, variant="fp16", use_safetensors=True)
    pipe.enable_model_cpu_offload()   # 8GBのGPUでも動くように
    pipe.vae.enable_slicing()
    for it in job["items"]:
        seed = int(hashlib.sha1(it["prompt"].encode()).hexdigest()[:8], 16)  # 同じ文なら同じ絵
        g = torch.Generator("cpu").manual_seed(seed)
        img = pipe(prompt=f"{it['prompt']}, {job.get('style') or DEFAULT_STYLE}, {COMMON}", negative_prompt=NEGATIVE, width=it.get("w", W), height=it.get("h", H),
                   num_inference_steps=STEPS, guidance_scale=6.5, generator=g).images[0]
        img.save(out / it["file"])
        print("ok", it["file"], flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
