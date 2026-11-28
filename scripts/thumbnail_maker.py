import base64
import json
import os
import subprocess
from pathlib import Path
import requests
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = ROOT / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def generate_base_image(prompt: str, out_path: Path) -> bool:
    acc_id = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
    token = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()

    if acc_id and token:
        for model in ["@cf/black-forest-labs/flux-1-schnell", "@cf/bytedance/stable-diffusion-xl-lightning"]:
            try:
                r = requests.post(
                    f"https://api.cloudflare.com/client/v4/accounts/{acc_id}/ai/run/{model}",
                    headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                    json={"prompt": prompt, "num_steps": 6, "width": 720, "height": 1280},
                    timeout=45,
                )
                if r.ok:
                    if "image/" in r.headers.get("Content-Type", ""):
                        out_path.write_bytes(r.content)
                        return True
                    b64 = r.json().get("result", {}).get("image")
                    if b64:
                        out_path.write_bytes(base64.b64decode(b64))
                        return True
            except Exception:
                continue

    if gemini_key:
        for g_model in ["gemini-2.0-flash-exp-image-generation", "gemini-2.5-flash-image"]:
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{g_model}:generateContent?key={gemini_key}",
                    headers={"Content-Type": "application/json"},
                    json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseModalities": ["IMAGE"]}},
                    timeout=45,
                )
                if r.ok:
                    for p in r.json()["candidates"][0]["content"]["parts"]:
                        if p.get("inlineData", {}).get("data"):
                            out_path.write_bytes(base64.b64decode(p["inlineData"]["data"]))
                            return True
            except Exception:
                continue

    # Fallback: extract high-contrast frame from final_reel.mp4
    final_mp4 = OUTPUT_DIR / "final_reel.mp4"
    if final_mp4.exists():
        res = subprocess.run(
            ["ffmpeg", "-y", "-ss", "1.0", "-i", str(final_mp4), "-vframes", "1", "-q:v", "2", str(out_path)],
            capture_output=True,
        )
        if res.returncode == 0 and out_path.exists():
            return True
    return False


def find_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for fp in candidates:
        if Path(fp).exists():
            return ImageFont.truetype(fp, size=size)
    return ImageFont.load_default()


def overlay_story_text(img_path: Path, hook_text: str):
    img = Image.open(img_path).convert("RGBA").resize((1080, 1920))
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Top dark banner for high-contrast story hook readability
    draw.rectangle([(0, 110), (1080, 420)], fill=(15, 23, 42, 205))
    font = find_font(86)
    text = (hook_text or "असली सच देख लो!").strip()[:36]

    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    x = max(40, (1080 - tw) // 2)
    y = 110 + (310 - th) // 2

    # Thick black stroke + bright yellow text
    draw.text((x, y), text, font=font, fill=(250, 204, 21, 255), stroke_width=5, stroke_fill=(0, 0, 0, 255))

    final = Image.alpha_composite(img, overlay).convert("RGB")
    final.save(img_path, quality=95)


def main():
    plan_path = OUTPUT_DIR / "edit_plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8")) if plan_path.exists() else {}
    hook = plan.get("thumbnailHook") or "असली सच देख लो!"
    vis_prompt = plan.get("thumbnailVisualPrompt") or "Dramatic cinematic Indian short story vertical poster, vibrant lighting, no text"

    out_thumb = OUTPUT_DIR / "thumbnail.png"
    ok = generate_base_image(vis_prompt, out_thumb)
    if not ok:
        img = Image.new("RGB", (1080, 1920), (24, 119, 242))
        img.save(out_thumb)

    overlay_story_text(out_thumb, hook)
    print(f"THUMBNAIL_READY: {out_thumb} (Hook: {hook})")


if __name__ == "__main__":
    main()
