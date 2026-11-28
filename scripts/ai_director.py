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


def upload_to_gemini(path: Path, gemini_key: str) -> str | None:
    """Upload MP4 clip to Gemini File API so Gemini 2.5 Flash can watch & hear it."""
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
        # Poll until ACTIVE
        for _ in range(15):
            st = requests.get(f"https://generativelanguage.googleapis.com/v1beta/{name}?key={gemini_key}", timeout=15)
            if st.ok and st.json().get("state") == "ACTIVE":
                return uri
            time.sleep(2)
        return uri
    except Exception as exc:
        print(f"Gemini video upload note ({path.name}): {exc}")
        return None


def parse_json_safe(text: str):
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.IGNORECASE | re.MULTILINE)
    return json.loads(cleaned)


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
User's Edit Prompt (follow this carefully):
\"\"\"{edit_prompt}\"\"\"

Uploaded clips (in order): {json.dumps(clips_info)}
Total raw duration: {round(total_dur, 2)}s (Accepted range: 5s to 90s max).

Watch and listen to the clips carefully, then return ONLY valid JSON:
{{
  "hasSpeech": true,
  "musicMood": "suspense|comedy|emotional|energetic|none",
  "clips": [
    {{"file": "{clips_info[0]['file']}", "trimStart": 0.0, "trimEnd": {clips_info[0]['duration']}, "speed": 1.03, "transition": "fade"}}
  ],
  "sfxEvents": [
    {{"timeSec": 0.5, "sfx": "whoosh|boom|riser|pop|suspense_hit|comedy_boing|sparkle", "volume": 0.45}}
  ],
  "captions": [
    {{"start": 0.2, "end": 2.8, "text": "Short punchy Hindi/Hinglish caption"}}
  ],
  "thumbnailHook": "2-4 punchy Hindi/Hinglish words from this exact story for the thumbnail",
  "thumbnailVisualPrompt": "Vivid 9:16 poster scene matching the story, dramatic lighting, NO text in image"
}}

Rules:
- Cut dead/silent pauses at start/end of clips via trimStart/trimEnd.
- Keep final total duration <= 90s (any length from 5s to 90s is great).
- If characters already speak in the video, set hasSpeech=true so we preserve their real voice cleanly.
- Choose sfx from: whoosh, boom, riser, pop, suspense_hit, comedy_boing, sparkle.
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


def call_viral_strategist(edit_prompt: str, plan: dict) -> dict:
    """Use NVIDIA (with Groq failover) to craft viral Title, Description, and Hashtags."""
    prompt = f"""
Story / Edit Prompt: {edit_prompt}
Video Hook: {plan.get('thumbnailHook', '')}
Music Mood: {plan.get('musicMood', 'energetic')}

Create high-CTR viral YouTube Shorts & Facebook Reels metadata in Hindi+Hinglish.
Return ONLY JSON:
{{
  "title": "Catchy 50-70 char Hindi+Hinglish title",
  "description": "2-line engaging description with CTA",
  "hashtags": ["#Shorts", "#Reels", "#HindiStory", "#Viral", "#Trending", "#Bhojpuri", "#AIStory", "#Facts"]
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
                    timeout=35,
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
                timeout=30,
            )
            if r.ok:
                return parse_json_safe(r.json()["choices"][0]["message"]["content"])
        except Exception:
            pass

    return {
        "title": f"{plan.get('thumbnailHook') or 'असली कहानी'} 😱🔥 #Shorts",
        "description": f"{edit_prompt[:120]}\nपूरा वीडियो देखें और चैनल को सब्सक्राइब करें!",
        "hashtags": ["#Shorts", "#Reels", "#HindiStory", "#Viral", "#Trending", "#StoryTime"],
    }


def main():
    clips = sorted([p for p in INPUT_DIR.glob("*") if p.suffix.lower() in (".mp4", ".mov", ".mkv", ".webm")])
    if not clips:
        raise RuntimeError("input_clips/ me koi video clip nahi mila!")

    prompt_file = INPUT_DIR / "edit_prompt.txt"
    edit_prompt = prompt_file.read_text(encoding="utf-8").strip() if prompt_file.exists() else "Make it fast, engaging with smooth transitions, sound effects and background music."

    clips_info = [probe_clip(c) for c in clips[:8]]
    plan = call_gemini_director(clips_info, edit_prompt)

    if not isinstance(plan, dict) or not plan.get("clips"):
        # Deterministic fallback plan
        mood = "suspense" if any(w in edit_prompt.lower() for w in ["suspense", "dar", "raaz", "mystery", "horror"]) else ("comedy" if any(w in edit_prompt.lower() for w in ["comedy", "funny", "has", "maza"]) else "energetic")
        sfx_events = []
        t_acc = 0.0
        clip_plans = []
        for idx, c in enumerate(clips_info):
            d = max(1.0, c["duration"])
            clip_plans.append({"file": c["file"], "trimStart": 0.0, "trimEnd": d, "speed": 1.02, "transition": "fade"})
            if idx > 0:
                sfx_events.append({"timeSec": round(t_acc, 2), "sfx": "whoosh", "volume": 0.45})
            t_acc += d
        sfx_events.append({"timeSec": 0.3, "sfx": "boom" if mood == "suspense" else "pop", "volume": 0.5})
        plan = {
            "hasSpeech": any(c["hasAudio"] for c in clips_info),
            "musicMood": mood,
            "clips": clip_plans,
            "sfxEvents": sfx_events,
            "captions": [],
            "thumbnailHook": "असली सच देख लो!",
            "thumbnailVisualPrompt": f"Dramatic vertical Indian story poster scene: {edit_prompt[:150]}, cinematic lighting, no text",
        }

    meta = call_viral_strategist(edit_prompt, plan)
    tags_str = " ".join(meta.get("hashtags", []))
    meta["copyAllText"] = f"{meta.get('title', '')}\n\n{meta.get('description', '')}\n\n{tags_str}".strip()

    (OUTPUT_DIR / "edit_plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUTPUT_DIR / "viral_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("AI_DIRECTOR_PLAN_OK")


if __name__ == "__main__":
    main()
