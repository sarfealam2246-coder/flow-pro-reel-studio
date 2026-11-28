import json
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


def write_ass_captions(captions: list[dict], out_ass: Path, total_dur: float, fallback_hook: str = ""):
    if not captions and fallback_hook:
        captions = [{"start": 0.3, "end": max(2.2, min(4.5, total_dur - 0.3)), "text": fallback_hook}]

    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 1

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Noto Sans Devanagari,74,&H0000FFFF,&H000000FF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,6,3,2,50,50,340,1
Style: PopWhite,Noto Sans Devanagari,74,&H00FFFFFF,&H000000FF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,6,3,2,50,50,340,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    def fmt_t(sec: float) -> str:
        h = int(sec // 3600)
        m = int((sec % 3600) // 60)
        s = sec % 60
        return f"{h}:{m:02d}:{s:05.2f}"

    lines = [header]
    for idx, c in enumerate(captions):
        st = max(0.0, float(c.get("start", 0)))
        en = max(st + 0.5, float(c.get("end", st + 2.2)))
        txt = str(c.get("text", "")).replace("\n", " ").strip()
        if not txt:
            continue
        style = "Default" if idx % 2 == 0 else "PopWhite"
        anim = r"{\fad(70,70)\fscx82\fscy82\t(0,110,\fscx108\fscy108)\t(110,200,\fscx100\fscy100)}"
        lines.append(f"Dialogue: 0,{fmt_t(st)},{fmt_t(en)},{style},,0,0,0,,{anim}{txt}")
    out_ass.write_text("\n".join(lines), encoding="utf-8")


def normalize_clip(src: Path, dst: Path, trim_start: float, trim_end: float, speed: float):
    dur = probe_duration(src)
    s = max(0.0, min(trim_start, max(0.0, dur - 0.8)))
    e = max(s + 0.6, min(trim_end if trim_end > 0 else dur, dur))
    spd = max(0.90, min(1.20, speed or 1.0))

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
            "-c:v", "libx264", "-preset", "fast", "-crf", "19",
            "-c:a", "aac", "-b:a", "192k", str(dst),
        ]
    else:
        out_dur = (e - s) / spd
        cmd = [
            "ffmpeg", "-y", "-ss", str(s), "-to", str(e), "-i", str(src),
            "-f", "lavfi", "-t", f"{out_dur:.2f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
            "-vf", vf, "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "libx264", "-preset", "fast", "-crf", "19",
            "-c:a", "aac", "-b:a", "192k", "-shortest", str(dst),
        ]
    run_cmd(cmd, f"normalize {src.name}")


def join_with_xfade(norm_files: list[Path], dst: Path):
    if len(norm_files) == 1:
        dst.write_bytes(norm_files[0].read_bytes())
        return
    inputs = []
    for p in norm_files:
        inputs.extend(["-i", str(p)])
    durs = [probe_duration(p) for p in norm_files]
    xf_dur = 0.30
    v_filters = []
    a_filters = []
    cur_v = "[0:v]"
    cur_a = "[0:a]"
    offset = durs[0] - xf_dur
    for i in range(1, len(norm_files)):
        out_v = f"[v{i}]"
        out_a = f"[a{i}]"
        v_filters.append(f"{cur_v}[{i}:v]xfade=transition=fade:duration={xf_dur}:offset={max(0.2, offset):.2f}{out_v}")
        a_filters.append(f"{cur_a}[{i}:a]acrossfade=d={xf_dur}{out_a}")
        cur_v = out_v
        cur_a = out_a
        offset += durs[i] - xf_dur
    fc = ";".join(v_filters + a_filters)
    run_cmd([
        "ffmpeg", "-y", *inputs,
        "-filter_complex", fc,
        "-map", cur_v, "-map", cur_a,
        "-t", "90", "-c:v", "libx264", "-preset", "fast", "-crf", "19",
        "-c:a", "aac", "-b:a", "192k", str(dst),
    ], "xfade join")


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

    merged_video = TMP_DIR / "merged.mp4"
    join_with_xfade(norm_files, merged_video)
    total_dur = min(90.0, probe_duration(merged_video))

    mixed_video = TMP_DIR / "mixed.mp4"
    inputs = ["-i", str(merged_video)]
    filter_parts = ["[0:a]volume=1.15[voice]"]
    audio_labels = ["[voice]"]
    in_idx = 1

    for ev in plan.get("sfxEvents", [])[:12]:
        sfx_name = str(ev.get("sfx", "whoosh")).strip()
        sfx_path = SFX_DIR / f"{sfx_name}.wav"
        if not sfx_path.exists():
            sfx_path = SFX_DIR / "whoosh.wav"
        if sfx_path.exists():
            t_ms = max(0, int(float(ev.get("timeSec", 0.5)) * 1000))
            if t_ms < int(total_dur * 1000):
                vol = max(0.65, float(ev.get("volume", 0.75)))
                inputs.extend(["-i", str(sfx_path)])
                lbl = f"sfx{in_idx}"
                filter_parts.append(
                    f"[{in_idx}:a]aresample=44100,aformat=channel_layouts=stereo,volume={vol},adelay={t_ms}|{t_ms}[{lbl}]"
                )
                audio_labels.append(f"[{lbl}]")
                in_idx += 1

    mood = str(plan.get("musicMood", "comedy")).lower()
    music_path = MUSIC_DIR / f"{mood}.wav"
    if mood != "none" and music_path.exists():
        inputs.extend(["-stream_loop", "-1", "-i", str(music_path)])
        filter_parts.append(
            f"[{in_idx}:a]atrim=0:{total_dur:.2f},aresample=44100,aformat=channel_layouts=stereo,volume=0.30[bg_raw]"
        )
        filter_parts.append("[voice]asplit=2[voice_main][voice_sc]")
        filter_parts.append("[bg_raw][voice_sc]sidechaincompress=threshold=0.06:ratio=2.5:attack=30:release=300[bg_duck]")
        audio_labels[0] = "[voice_main]"
        audio_labels.append("[bg_duck]")
        in_idx += 1

    mix_in = "".join(audio_labels)
    filter_parts.append(f"{mix_in}amix=inputs={len(audio_labels)}:duration=first:normalize=0,alimiter=limit=0.95[aout]")
    filter_complex = ";".join(filter_parts)

    run_cmd([
        "ffmpeg", "-y", *inputs,
        "-filter_complex", filter_complex,
        "-map", "0:v:0", "-map", "[aout]",
        "-t", f"{total_dur:.2f}",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", str(mixed_video),
    ], "3-layer audio mix")

    final_mp4 = OUTPUT_DIR / "final_reel.mp4"
    captions = plan.get("captions", [])
    hook = str(plan.get("thumbnailHook", "")).strip()
    if captions or hook:
        ass_path = TMP_DIR / "captions.ass"
        write_ass_captions(captions, ass_path, total_dur, hook)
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
