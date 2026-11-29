"""Merge a voice recording with the silent demo video.

    .venv/Scripts/python.exe scripts/merge_voice.py [video/voice.m4a] [--offset 0.0]

The result is exactly as long as the video: a shorter voice track is padded with silence, a longer
one is trimmed (with a short fade-out). --offset delays (+) or advances (-) the voice in seconds.
Writes video/tracer-demo-final.mp4 (H.264 copied, AAC 192k).
"""
from __future__ import annotations

import argparse
import re
import subprocess
from pathlib import Path

import imageio_ffmpeg

ROOT = Path(__file__).resolve().parent.parent
FF = imageio_ffmpeg.get_ffmpeg_exe()


def duration(path: Path) -> float:
    out = subprocess.run([FF, "-hide_banner", "-i", str(path)], capture_output=True, text=True).stderr
    h, m, s = re.search(r"Duration: (\d+):(\d+):([\d.]+)", out).groups()
    return int(h) * 3600 + int(m) * 60 + float(s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("voice", nargs="?", default=str(ROOT / "video" / "voice.m4a"))
    ap.add_argument("--video", default=str(ROOT / "video" / "tracer-demo-silent.mp4"))
    ap.add_argument("--offset", type=float, default=0.0)
    a = ap.parse_args()
    video, voice = Path(a.video), Path(a.voice)
    vd, ad = duration(video), duration(voice)
    print(f"video {vd:.2f}s, voice {ad:.2f}s, offset {a.offset:+.2f}s")
    filt = []
    if a.offset > 0:
        filt.append(f"adelay={int(a.offset * 1000)}:all=1")
    elif a.offset < 0:
        filt.append(f"atrim=start={-a.offset},asetpts=PTS-STARTPTS")
    filt += [f"apad=whole_dur={vd:.3f}", f"afade=t=out:st={max(0, vd - 0.6):.3f}:d=0.6", f"atrim=end={vd:.3f}"]
    out = video.with_name("tracer-demo-final.mp4")
    subprocess.run([FF, "-v", "error", "-y", "-i", str(video), "-i", str(voice), "-map", "0:v:0", "-map", "1:a:0",
                    "-c:v", "copy", "-af", ",".join(filt), "-c:a", "aac", "-b:a", "192k", "-t", f"{vd:.3f}",
                    "-movflags", "+faststart", str(out)], check=True)
    print(f"wrote {out} ({duration(out):.2f}s)")
    if ad > vd - a.offset:
        print(f"note: the voice ran {ad - vd + a.offset:.1f}s past the end and was trimmed")


if __name__ == "__main__":
    main()
