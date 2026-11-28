import base64
import json
import os
import subprocess
from pathlib import Path
import requests
from PIL import Image, ImageDraw, ImageEnhance, ImageFont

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

    final_mp4 = OUTPUT_DIR / "final_reel.mp4"
    if final_mp4.exists():
        res_d = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(final_mp4)], capture_output=True, text=True)
        try:
            ss = max(1.0, float(res_d.stdout.strip()) * 0.72)
        except Exception:
            ss = 2.0
        res = subprocess.run(
            ["ffmpeg", "-y", "-ss", f"{ss:.1f}", "-i", str(final_mp4), "-vframes", "1", "-q:v", "2", str(out_path)],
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
    img = Image.open(img_path).convert("RGB").resize((1080, 1920))
    img = ImageEnhance.Color(img).enhance(1.30)
    img = ImageEnhance.Contrast(img).enhance(1.18)
    img = ImageEnhance.Sharpness(img).enhance(1.25)

    img = img.convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    for y in range(520):
        alpha = int(210 * (1 - y / 520))
        draw.line([(0, y), (1080, y)], fill=(10, 10, 20, alpha))

    words = (hook_text or "बबलू का देसी जुगाड़ फेल!").strip().split()
    mid = max(1, len(words) // 2)
    line1 = " ".join(words[:mid])
    line2 = " ".join(words[mid:]) if len(words) > 1 else ""

    font1 = find_font(96)
    font2 = find_font(92)

    b1 = draw.textbbox((0, 0), line1, font=font1)
    x1 = max(40, (1080 - (b1[2] - b1[0])) // 2)
    draw.text((x1, 130), line1, font=font1, fill=(255, 255, 255, 255), stroke_width=8, stroke_fill=(0, 0, 0, 255))

    if line2:
        b2 = draw.textbbox((0, 0), line2, font=font2)
        tw2 = b2[2] - b2[0]
        x2 = max(40, (1080 - tw2) // 2)
        draw.rounded_rectangle([(x2 - 28, 250), (x2 + tw2 + 28, 375)], radius=18, fill=(220, 38, 38, 240))
        draw.text((x2, 260), line2, font=font2, fill=(250, 204, 21, 255), stroke_width=7, stroke_fill=(0, 0, 0, 255))

    final = Image.alpha_composite(img, overlay).convert("RGB")
    final.save(img_path, quality=95)


def main():
    plan_path = OUTPUT_DIR / "edit_plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8")) if plan_path.exists() else {}
    hook = plan.get("thumbnailHook") or "बबलू का देसी जुगाड़ फेल!"
    vis_prompt = plan.get("thumbnailVisualPrompt") or "Dramatic colorful 3D Indian village comedy poster, vibrant lighting, no text"

    out_thumb = OUTPUT_DIR / "thumbnail.png"
    ok = generate_base_image(vis_prompt, out_thumb)
    if not ok:
        img = Image.new("RGB", (1080, 1920), (24, 119, 242))
        img.save(out_thumb)

    overlay_story_text(out_thumb, hook)
    print(f"THUMBNAIL_READY: {out_thumb} (Hook: {hook})")


if __name__ == "__main__":
    main()
