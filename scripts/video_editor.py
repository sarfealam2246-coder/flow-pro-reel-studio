import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INPUT_DIR = ROOT / "input_clips"
OUTPUT_DIR = ROOT / "output"
SFX_DIR = ROOT / "assets" / "sfx"
MUSIC_DIR = ROOT / "assets" / "music"
TMP_DIR = ROOT / "tmp_work"
TMP_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def run_cmd(cmd: list[str], label: str):
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"{label} failed: {res.stderr[-500:]}")


def probe_duration(path: Path) -> float:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True,
    )
    try:
        return max(0.5, float(res.stdout.strip()))
    except Exception:
        return 4.0


def has_audio_stream(path: Path) -> bool:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True,
    )
    return "audio" in (res.stdout or "")


def write_ass_captions(captions: list[dict], out_ass: Path):
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Noto Sans Devanagari,64,&H0000FFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,2,40,40,340,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    def fmt_t(sec: float) -> str:
        h = int(sec // 3600)
        m = int((sec % 3600) // 60)
        s = sec % 60
        return f"{h}:{m:02d}:{s:05.2f}"

    lines = [header]
    for c in captions:
        st = max(0.0, float(c.get("start", 0)))
        en = max(st + 0.4, float(c.get("end", st + 2.0)))
        txt = str(c.get("text", "")).replace("\n", " ").strip()
        if txt:
            lines.append(f"Dialogue: 0,{fmt_t(st)},{fmt_t(en)},Default,,0,0,0,,{txt}")
    out_ass.write_text("\n".join(lines), encoding="utf-8")


def normalize_clip(src: Path, dst: Path, trim_start: float, trim_end: float, speed: float):
    dur = probe_duration(src)
    s = max(0.0, min(trim_start, max(0.0, dur - 0.8)))
    e = max(s + 0.6, min(trim_end if trim_end > 0 else dur, dur))
    spd = max(0.85, min(1.25, speed or 1.0))

    vf = (
        f"setpts=(PTS-STARTPTS)/{spd},"
        "scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,fps=30,format=yuv420p"
    )
    if has_audio_stream(src):
        af = f"atempo={spd},aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo"
        cmd = [
            "ffmpeg", "-y", "-ss", str(s), "-to", str(e), "-i", str(src),
            "-vf", vf, "-af", af,
            "-c:v", "libx264", "-preset", "fast", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k", str(dst),
        ]
    else:
        out_dur = (e - s) / spd
        cmd = [
            "ffmpeg", "-y", "-ss", str(s), "-to", str(e), "-i", str(src),
            "-f", "lavfi", "-t", f"{out_dur:.2f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
            "-vf", vf, "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "libx264", "-preset", "fast", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k", "-shortest", str(dst),
        ]
    run_cmd(cmd, f"normalize {src.name}")


def main():
    plan = json.loads((OUTPUT_DIR / "edit_plan.json").read_text(encoding="utf-8"))
    norm_files: list[Path] = []
    for idx, c in enumerate(plan.get("clips", [])):
        src = INPUT_DIR / c["file"]
        if not src.exists():
            continue
        dst = TMP_DIR / f"norm_{idx}.mp4"
        normalize_clip(src, dst, float(c.get("trimStart", 0)), float(c.get("trimEnd", 0)), float(c.get("speed", 1.0)))
        norm_files.append(dst)

    if not norm_files:
        raise RuntimeError("No valid clips to render!")

    # Step 1: Concatenate clips (with smooth fade transitions if >1 clip)
    merged_video = TMP_DIR / "merged.mp4"
    if len(norm_files) == 1:
        merged_video.write_bytes(norm_files[0].read_bytes())
    else:
        # Build concat list for rock-solid zero-crash joining, capped at 90s
        concat_txt = TMP_DIR / "concat.txt"
        concat_txt.write_text("\n".join(f"file '{p.resolve()}'" for p in norm_files), encoding="utf-8")
        run_cmd([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-t", "90", "-c:v", "libx264", "-preset", "fast", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k", str(merged_video),
        ], "concat clips")

    total_dur = min(90.0, probe_duration(merged_video))

    # Step 2: 3-Layer Pro Audio Mix (Voice + Exact-Timestamp SFX + Sidechain-Ducked Music)
    mixed_video = TMP_DIR / "mixed.mp4"
    inputs = ["-i", str(merged_video)]
    filter_parts = ["[0:a]loudnorm=I=-14:TP=-1.5:LRA=11[voice]"]
    audio_labels = ["[voice]"]
    in_idx = 1

    # Add SFX tracks
    for ev in plan.get("sfxEvents", [])[:12]:
        sfx_name = str(ev.get("sfx", "whoosh")).strip()
        sfx_path = SFX_DIR / f"{sfx_name}.wav"
        if not sfx_path.exists():
            sfx_path = SFX_DIR / "whoosh.wav"
        if sfx_path.exists():
            t_ms = max(0, int(float(ev.get("timeSec", 0.5)) * 1000))
            if t_ms < int(total_dur * 1000):
                vol = float(ev.get("volume", 0.45))
                inputs.extend(["-i", str(sfx_path)])
                lbl = f"sfx{in_idx}"
                filter_parts.append(
                    f"[{in_idx}:a]aresample=44100,aformat=channel_layouts=stereo,volume={vol},adelay={t_ms}|{t_ms}[{lbl}]"
                )
                audio_labels.append(f"[{lbl}]")
                in_idx += 1

    # Add Background Music with Sidechain Ducking
    mood = str(plan.get("musicMood", "energetic")).lower()
    music_path = MUSIC_DIR / f"{mood}.wav"
    if mood != "none" and music_path.exists():
        inputs.extend(["-stream_loop", "-1", "-i", str(music_path)])
        filter_parts.append(
            f"[{in_idx}:a]atrim=0:{total_dur:.2f},aresample=44100,aformat=channel_layouts=stereo,volume=0.16[bg_raw]"
        )
        filter_parts.append("[voice]asplit=2[voice_main][voice_sc]")
        filter_parts.append("[bg_raw][voice_sc]sidechaincompress=threshold=0.03:ratio=6:attack=20:release=250[bg_duck]")
        audio_labels[0] = "[voice_main]"
        audio_labels.append("[bg_duck]")
        in_idx += 1

    mix_in = "".join(audio_labels)
    filter_parts.append(f"{mix_in}amix=inputs={len(audio_labels)}:duration=first:normalize=0[aout]")
    filter_complex = ";".join(filter_parts)

    run_cmd([
        "ffmpeg", "-y", *inputs,
        "-filter_complex", filter_complex,
        "-map", "0:v:0", "-map", "[aout]",
        "-t", f"{total_dur:.2f}",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", str(mixed_video),
    ], "3-layer audio mix")

    # Step 3: Burn crisp Story Captions if provided
    final_mp4 = OUTPUT_DIR / "final_reel.mp4"
    captions = plan.get("captions", [])
    if captions:
        ass_path = TMP_DIR / "captions.ass"
        write_ass_captions(captions, ass_path)
        run_cmd([
            "ffmpeg", "-y", "-i", str(mixed_video),
            "-vf", f"ass={ass_path.as_posix()}",
            "-c:v", "libx264", "-preset", "fast", "-crf", "19",
            "-c:a", "copy", str(final_mp4),
        ], "burn captions")
    else:
        final_mp4.write_bytes(mixed_video.read_bytes())

    print(f"FINAL_REEL_READY: {final_mp4} ({round(total_dur, 2)}s)")


if __name__ == "__main__":
    main()
