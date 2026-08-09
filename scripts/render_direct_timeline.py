#!/usr/bin/env python
"""Render a DeepCut keep map as one direct FFmpeg hard-cut timeline."""
from __future__ import annotations

import argparse
import json
import math
import subprocess
from pathlib import Path


def coordinate(value: object, label: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{label} must be numeric.") from error
    if not math.isfinite(result) or result < 0:
        raise ValueError(f"{label} must be finite and non-negative.")
    return result


def validate_keeps(keeps: list[dict]) -> None:
    if not keeps:
        raise ValueError("Keep map is empty.")
    seen = set()
    previous_end = -1.0
    for index, keep in enumerate(keeps):
        start = coordinate(keep.get("start"), f"segment {index} start")
        end = coordinate(keep.get("end"), f"segment {index} end")
        if end <= start:
            raise ValueError(f"Segment {index} has invalid duration: {start}-{end}")
        key = (round(start, 3), round(end, 3))
        if key in seen:
            raise ValueError(f"Duplicate source window would create a loop: {key}")
        if start < previous_end:
            raise ValueError(f"Overlapping or out-of-order source window: {start} < {previous_end}")
        seen.add(key)
        previous_end = end


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="Raw source video.")
    parser.add_argument("--keeps", required=True, type=Path, help="keeps_final.json from build_hard_cuts.py.")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--filter-script", type=Path, help="Optional path for the generated FFmpeg filter graph.")
    parser.add_argument("--crf", default="21")
    parser.add_argument("--preset", default="veryfast")
    args = parser.parse_args()

    if not args.input.is_file():
        raise SystemExit(f"Input video not found: {args.input}")
    keeps = json.loads(args.keeps.read_text(encoding="utf-8"))
    if not isinstance(keeps, list):
        raise ValueError("Keep map must be a JSON array.")
    validate_keeps(keeps)

    filter_script = args.filter_script or args.output.with_suffix(".filter.txt")
    filter_script.parent.mkdir(parents=True, exist_ok=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)

    lines = []
    video_labels = []
    audio_labels = []
    for index, keep in enumerate(keeps):
        start = coordinate(keep["start"], f"segment {index} start")
        end = coordinate(keep["end"], f"segment {index} end")
        lines.append(f"[0:v]trim=start={start:.3f}:end={end:.3f},setpts=PTS-STARTPTS[v{index}]")
        lines.append(f"[0:a]atrim=start={start:.3f}:end={end:.3f},asetpts=PTS-STARTPTS[a{index}]")
        video_labels.append(f"[v{index}]")
        audio_labels.append(f"[a{index}]")

    # Concatenate audio separately. A combined A/V concat pads a short audio
    # segment to the video duration, which can leave tiny audible seams.
    lines.append("".join(video_labels) + f"concat=n={len(keeps)}:v=1:a=0[vout]")
    lines.append("".join(audio_labels) + f"concat=n={len(keeps)}:v=0:a=1[aout]")
    filter_script.write_text(";\n".join(lines) + "\n", encoding="utf-8")

    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(args.input),
        "-filter_complex_script", str(filter_script),
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-crf", str(args.crf), "-preset", args.preset,
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k",
        "-movflags", "+faststart",
        str(args.output),
    ]
    result = subprocess.run(command)
    if result.returncode:
        raise SystemExit(f"FFmpeg direct timeline render failed with exit {result.returncode}")
    print(f"rendered={args.output}")


if __name__ == "__main__":
    main()
