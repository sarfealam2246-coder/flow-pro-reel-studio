import json
import os
import re
import subprocess
import time
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parent.parent
INPUT_DIR = ROOT / "input_clips"
OUTPUT_DIR = ROOT / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def probe_clip(path: Path) -> dict:
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration:stream=codec_type",
        "-of", "json", str(path),
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        data = json.loads(res.stdout or "{}")
        dur = float(data.get("format", {}).get("duration") or 5.0)
        streams = [s.get("codec_type") for s in data.get("streams", [])]
        return {"file": path.name, "duration": round(dur, 2), "hasAudio": "audio" in streams}
    except Exception:
        return {"file": path.name, "duration": 6.0, "hasAudio": False}


def extract_quoted_hook(edit_prompt: str) -> str:
    """If user explicitly wrote thumbnail text in quotes in Edit Prompt, extract it directly."""
    matches = re.findall(r'["\u201c]([^"\u201d]{4,40})["\u201d]', edit_prompt or "")
    for m in matches:
        if any(ord(ch) > 127 for ch in m) or len(m.split()) >= 2:
            return m.strip()
    return ""


def parse_json_safe(text: str):
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.IGNORECASE | re.MULTILINE)
    return json.loads(cleaned)


def build_default_captions(total_dur: float, hook: str, edit_prompt: str) -> list[dict]:
    """Guarantee timed playing captions across the full reel if AI returns empty captions."""
    lines = []
    clean_hook = (hook or "देसी जुगाड़ कॉमेडी!").strip()
    lines.append(clean_hook)
    if total_dur >= 8.0:
        lines.append("आगे जो हुआ वो देखो 😂")
    if total_dur >= 14.0:
        lines.append("बबलू भैया का नया जुगाड़ 🔥")
    if total_dur >= 20.0:
        lines.append("लल्लू तो गया काम से! 😱")
    if total_dur >= 25.0:
        lines.append("अंत तक जरूर देखना 👀")

    n = max(1, len(lines))
    usable = max(2.0, total_dur - 0.6)
    slot = usable / n
    out = []
    for i, txt in enumerate(lines):
        st = round(0.25 + i * slot, 2)
        en = round(min(total_dur - 0.25, st + max(1.6, slot - 0.15)), 2)
        if en > st + 0.4:
            out.append({"start": st, "end": en, "text": txt})
    return out


def upload_to_gemini(path: Path, gemini_key: str) -> str | None:
    try:
        size = path.stat().st_size
        init_res = requests.post(
            f"https://generativelanguage.googleapis.com/upload/v1beta/files?key={gemini_key}",
            headers={
                "X-Goog-Upload-Protocol": "resumable",
                "X-Goog-Upload-Command": "start",
                "X-Goog-Upload-Header-Content-Length": str(size),
                "X-Goog-Upload-Header-Content-Type": "video/mp4",
                "Content-Type": "application/json",
            },
            json={"file": {"display_name": path.name}},
            timeout=25,
        )
        upload_url = init_res.headers.get("X-Goog-Upload-URL")
        if not upload_url:
            return None
        with open(path, "rb") as f:
            up_res = requests.post(
                upload_url,
                headers={
                    "Content-Length": str(size),
                    "X-Goog-Upload-Offset": "0",
                    "X-Goog-Upload-Command": "upload, finalize",
                },
                data=f.read(),
                timeout=90,
            )
        if not up_res.ok:
            return None
        file_info = up_res.json().get("file", {})
        uri = file_info.get("uri")
        name = file_info.get("name")
        for _ in range(20):
            st = requests.get(f"https://generativelanguage.googleapis.com/v1beta/{name}?key={gemini_key}", timeout=15)
            if st.ok and st.json().get("state") == "ACTIVE":
                return uri
            time.sleep(2)
        return uri
    except Exception as exc:
        print(f"Gemini video upload note ({path.name}): {exc}")
        return None


def call_gemini_director(clips_info: list[dict], edit_prompt: str) -> dict | None:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        return None
    parts = []
    for c in clips_info[:6]:
        uri = upload_to_gemini(INPUT_DIR / c["file"], key)
        if uri:
            parts.append({"file_data": {"mime_type": "video/mp4", "file_uri": uri}})

    total_dur = sum(c["duration"] for c in clips_info)
    director_instruction = f"""
You are a top-level Indian YouTube Shorts & Facebook Reels Video Director + Audio Editor.
User's Edit Prompt (MUST follow every instruction here):
\"\"\"{edit_prompt}\"\"\"

Uploaded clips (in order): {json.dumps(clips_info)}
Total raw duration: {round(total_dur, 2)}s (Accepted range: 5s to 90s).

Return ONLY valid JSON:
{{
  "hasSpeech": true,
  "musicMood": "suspense|comedy|emotional|energetic|none",
  "clips": [
    {{"file": "{clips_info[0]['file']}", "trimStart": 0.0, "trimEnd": {clips_info[0]['duration']}, "speed": 1.0, "transition": "fade"}}
  ],
  "sfxEvents": [
    {{"timeSec": 0.3, "sfx": "pop", "volume": 0.75}},
    {{"timeSec": 14.5, "sfx": "whoosh", "volume": 0.75}}
  ],
  "captions": [
    {{"start": 0.3, "end": 3.0, "text": "Short punchy Hindi/Hinglish dialogue or story line"}}
  ],
  "thumbnailHook": "2-4 punchy Hindi words matching this exact story",
  "thumbnailVisualPrompt": "Vivid 9:16 poster scene matching the story, NO text"
}}

CRITICAL RULES:
- Do NOT cut off dialogue at the start or end of speaking clips! Keep speed=1.0 when characters speak so dialogue never cuts off.
- Always include at least 3-5 well-timed sfxEvents (pop, whoosh, boom, comedy_boing, suspense_hit, sparkle) matching the Edit Prompt.
- ALWAYS generate 5-10 short, punchy, timed "captions" (2-3 seconds each, 3-6 words per line in Hindi/Hinglish) covering the entire video so text plays continuously on screen! Listen to the actual dialogue in the video and caption what characters say + funny reactions.
- Always honor any quoted thumbnail text in the Edit Prompt!
"""
    parts.append({"text": director_instruction})
    try:
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={key}",
            headers={"Content-Type": "application/json"},
            json={
                "contents": [{"parts": parts}],
                "generationConfig": {"temperature": 0.35, "responseMimeType": "application/json"},
            },
            timeout=90,
        )
        if r.ok:
            txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            return parse_json_safe(txt)
    except Exception as exc:
        print(f"Gemini director note: {exc}")
    return None


def call_text_director_fallback(clips_info: list[dict], edit_prompt: str) -> dict | None:
    """If Gemini video upload fails, use Groq text AI so Edit Prompt, Captions & Hook are NEVER ignored!"""
    total_dur = round(sum(c["duration"] for c in clips_info), 2)
    prompt = f"""
Read the user's Edit Prompt and create a complete JSON edit plan for clips {json.dumps(clips_info)} (total {total_dur}s):
Edit Prompt: \"\"\"{edit_prompt}\"\"\"
Return ONLY JSON with keys:
- hasSpeech (bool)
- musicMood (comedy|suspense|emotional|energetic)
- clips (list of {{file, trimStart: 0.0, trimEnd: clip duration, speed: 1.0, transition: "fade"}})
- sfxEvents (list of 4-6 events {{timeSec, sfx: pop|whoosh|boom|comedy_boing|suspense_hit|sparkle, volume: 0.75}})
- captions (REQUIRED: list of 5-8 short timed Hindi/Hinglish lines {{start, end, text}} of 2-3 seconds each covering 0.2s to {max(2.0, total_dur - 0.5)}s based on the story!)
- thumbnailHook (2-4 Hindi words from the prompt)
- thumbnailVisualPrompt (vivid 9:16 scene, NO text)
"""
    gq_key = os.getenv("GROQ_API_KEY", "").strip()
    if gq_key:
        try:
            r = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {gq_key}", "Content-Type": "application/json"},
                json={"model": "llama-3.3-70b-versatile", "messages": [{"role": "user", "content": prompt}], "response_format": {"type": "json_object"}},
                timeout=25,
            )
            if r.ok:
                return parse_json_safe(r.json()["choices"][0]["message"]["content"])
        except Exception:
            pass
    return None


def call_viral_strategist(edit_prompt: str, plan: dict) -> dict:
    prompt = f"""
Story / Edit Prompt: {edit_prompt}
Video Hook: {plan.get('thumbnailHook', '')}
Music Mood: {plan.get('musicMood', 'comedy')}

Create high-CTR viral YouTube Shorts & Facebook Reels metadata in Hindi+Hinglish+Bhojpuri.
Return ONLY JSON:
{{
  "title": "Catchy 50-70 char Hindi/Bhojpuri title with emoji",
  "description": "2-line engaging description with CTA",
  "hashtags": ["#Shorts", "#BhojpuriComedy", "#3DCartoon", "#DesiJugaad", "#ViralReels", "#HindiStory", "#ComedyShorts", "#Trending"]
}}
"""
    nv_key = os.getenv("NVIDIA_API_KEY", "").strip()
    if nv_key:
        for model in ["meta/llama-3.3-70b-instruct", "qwen/qwen2.5-72b-instruct"]:
            try:
                r = requests.post(
                    "https://integrate.api.nvidia.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {nv_key}", "Content-Type": "application/json"},
                    json={"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.5, "max_tokens": 600},
                    timeout=30,
                )
                if r.ok:
                    return parse_json_safe(r.json()["choices"][0]["message"]["content"])
            except Exception:
                continue

    gq_key = os.getenv("GROQ_API_KEY", "").strip()
    if gq_key:
        try:
            r = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {gq_key}", "Content-Type": "application/json"},
                json={"model": "llama-3.3-70b-versatile", "messages": [{"role": "user", "content": prompt}], "response_format": {"type": "json_object"}},
                timeout=25,
            )
            if r.ok:
                return parse_json_safe(r.json()["choices"][0]["message"]["content"])
        except Exception:
            pass

    return {
        "title": f"{plan.get('thumbnailHook') or 'देसी जुगाड़ कॉमेडी'} 😂🔥 #Shorts",
        "description": f"{edit_prompt[:120]}\nपूरा वीडियो देखें और चैनल को सब्सक्राइब करें!",
        "hashtags": ["#Shorts", "#BhojpuriComedy", "#3DCartoon", "#DesiJugaad", "#ViralReels", "#ComedyShorts"],
    }


def main():
    clips = sorted([p for p in INPUT_DIR.glob("*") if p.suffix.lower() in (".mp4", ".mov", ".mkv", ".webm")])
    if not clips:
        raise RuntimeError("input_clips/ me koi video clip nahi mila!")

    prompt_file = INPUT_DIR / "edit_prompt.txt"
    edit_prompt = prompt_file.read_text(encoding="utf-8").strip() if prompt_file.exists() else "Make it fast, engaging with comedy music and sound effects."

    clips_info = [probe_clip(c) for c in clips[:8]]
    total_dur = sum(c["duration"] for c in clips_info)
    plan = call_gemini_director(clips_info, edit_prompt)
    if not isinstance(plan, dict) or not plan.get("clips"):
        plan = call_text_director_fallback(clips_info, edit_prompt)

    quoted_hook = extract_quoted_hook(edit_prompt)

    if not isinstance(plan, dict) or not plan.get("clips"):
        low = edit_prompt.lower()
        mood = "comedy" if any(w in low for w in ["comedy", "कॉमेडी", "funny", "हँसी", "जुगाड़"]) else ("suspense" if any(w in low for w in ["suspense", "सस्पेंस", "dar", "raaz", "horror"]) else "energetic")
        sfx_events = [{"timeSec": 0.25, "sfx": "pop", "volume": 0.75}]
        t_acc = 0.0
        clip_plans = []
        for idx, c in enumerate(clips_info):
            d = max(1.0, c["duration"])
            clip_plans.append({"file": c["file"], "trimStart": 0.0, "trimEnd": d, "speed": 1.0, "transition": "fade"})
            if idx > 0:
                sfx_events.append({"timeSec": round(max(0.1, t_acc - 0.15), 2), "sfx": "whoosh", "volume": 0.75})
            t_acc += d
        sfx_events.append({"timeSec": round(max(1.0, t_acc * 0.72), 2), "sfx": "boom", "volume": 0.8})
        sfx_events.append({"timeSec": round(max(1.5, t_acc * 0.78), 2), "sfx": "comedy_boing" if mood == "comedy" else "sparkle", "volume": 0.75})
        hook = quoted_hook or "देसी जुगाड़ फेल!"
        plan = {
            "hasSpeech": any(c["hasAudio"] for c in clips_info),
            "musicMood": mood,
            "clips": clip_plans,
            "sfxEvents": sfx_events,
            "captions": build_default_captions(total_dur, hook, edit_prompt),
            "thumbnailHook": hook,
            "thumbnailVisualPrompt": f"Dramatic colorful 3D cartoon Indian village comedy poster: {edit_prompt[:140]}, NO text",
        }
    else:
        if quoted_hook:
            plan["thumbnailHook"] = quoted_hook
        for cp in plan.get("clips", []):
            match = next((ci for ci in clips_info if ci["file"] == cp.get("file")), None)
            if match and match.get("hasAudio"):
                cp["speed"] = 1.0
                cp["trimStart"] = 0.0
                cp["trimEnd"] = match["duration"]
        if not plan.get("captions") and "no text" not in edit_prompt.lower() and "no caption" not in edit_prompt.lower():
            plan["captions"] = build_default_captions(total_dur, plan.get("thumbnailHook", ""), edit_prompt)

    meta = call_viral_strategist(edit_prompt, plan)
    tags_str = " ".join(meta.get("hashtags", []))
    meta["copyAllText"] = f"{meta.get('title', '')}\n\n{meta.get('description', '')}\n\n{tags_str}".strip()

    (OUTPUT_DIR / "edit_plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUTPUT_DIR / "viral_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("AI_DIRECTOR_PLAN_OK")


if __name__ == "__main__":
    main()
