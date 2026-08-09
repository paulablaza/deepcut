#!/usr/bin/env python
"""Build an auditable DeepCut hard-cut map from Deepgram word timestamps.

Semantic cuts come from reviewed JSON. This script merges them with word-level
gap cuts. It does not use waveform silence as the primary editor.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

DEFAULT_PROTECTED = {
    "deepcut", "deepclip", "deepcaption", "deepgram", "opencode", "hermes",
    "claude", "gemini", "grok", "youtube", "capcut",
}


def timestamp(value: object, label: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{label} must be numeric.") from error
    if not math.isfinite(result) or result < 0:
        raise ValueError(f"{label} must be a finite, non-negative timestamp.")
    return result


def load_words(transcript_path: Path) -> tuple[dict, list[dict]]:
    data = json.loads(transcript_path.read_text(encoding="utf-8"))
    words = data["results"]["channels"][0]["alternatives"][0].get("words", [])
    if not words:
        raise ValueError("Deepgram transcript has no word-level timestamps.")
    previous_start = -1.0
    for index, word in enumerate(words):
        start = timestamp(word.get("start"), f"word {index} start")
        end = timestamp(word.get("end"), f"word {index} end")
        if end <= start:
            raise ValueError(f"word {index} must end after it starts.")
        if start < previous_start:
            raise ValueError("Word timestamps must be source ordered.")
        previous_start = start
    return data, words


def merge_cuts(cuts: list[dict], tolerance: float = 0.02) -> list[dict]:
    validated = []
    for index, cut in enumerate(cuts):
        start = timestamp(cut.get("start"), f"semantic cut {index} start")
        end = timestamp(cut.get("end"), f"semantic cut {index} end")
        if end <= start:
            raise ValueError(f"semantic cut {index} must end after it starts.")
        validated.append({
            "start": start,
            "end": end,
            "type": cut.get("type", "semantic"),
            "reason": cut.get("reason", "reviewed semantic cut"),
        })

    merged: list[dict] = []
    for cut in sorted(validated, key=lambda item: (item["start"], item["end"])):
        if not merged or cut["start"] > merged[-1]["end"] + tolerance:
            merged.append(dict(cut))
        else:
            previous = merged[-1]
            previous["end"] = max(previous["end"], cut["end"])
            previous["type"] = "merged"
            previous["reason"] += " | " + cut["reason"]
    return merged


def overlaps(word: dict, cut: dict) -> bool:
    return timestamp(word["start"], "word start") < cut["end"] and timestamp(word["end"], "word end") > cut["start"]


def cut_between(previous: dict, current: dict, semantic: list[dict]) -> bool:
    """A reviewed cut must always split a run, even when it is shorter than the gap threshold."""
    previous_end = timestamp(previous["end"], "previous word end")
    current_start = timestamp(current["start"], "current word start")
    return any(cut["start"] < current_start and cut["end"] > previous_end for cut in semantic)


def hard_bounds(first: dict, last: dict, semantic: list[dict], pad: float, source_duration: float) -> tuple[float, float]:
    first_start = timestamp(first["start"], "first word start")
    last_end = timestamp(last["end"], "last word end")
    start = max(0.0, first_start - pad)
    end = min(source_duration, last_end + pad)

    preceding = [cut["end"] for cut in semantic if cut["end"] <= first_start]
    following = [cut["start"] for cut in semantic if cut["start"] >= last_end]
    if preceding:
        start = max(start, max(preceding))
    if following:
        end = min(end, min(following))
    return start, end


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transcript", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--semantic-cuts", type=Path, help="Reviewed JSON array of {start,end,reason} intervals.")
    parser.add_argument("--gap-threshold", type=float, default=0.30)
    parser.add_argument("--boundary-pad", type=float, default=0.02)
    parser.add_argument("--min-fragment", type=float, default=1.20)
    parser.add_argument("--keep-micro-fragments", action="store_true", help="Keep all short fragments. Use for word-only mode.")
    parser.add_argument("--protected-terms", default=",".join(sorted(DEFAULT_PROTECTED)))
    args = parser.parse_args()

    if not math.isfinite(args.gap_threshold) or args.gap_threshold <= 0:
        raise SystemExit("Gap threshold must be positive and finite.")
    if not math.isfinite(args.boundary_pad) or args.boundary_pad < 0:
        raise SystemExit("Boundary pad must be finite and non-negative.")
    if not math.isfinite(args.min_fragment) or args.min_fragment <= 0:
        raise SystemExit("Minimum fragment must be positive and finite.")

    data, words = load_words(args.transcript)
    source_duration = timestamp(data.get("metadata", {}).get("duration", words[-1]["end"]), "source duration")
    if source_duration < timestamp(words[-1]["end"], "last word end"):
        raise ValueError("Source duration ends before the last word.")

    reviewed = []
    if args.semantic_cuts:
        reviewed = json.loads(args.semantic_cuts.read_text(encoding="utf-8"))
        if not isinstance(reviewed, list):
            raise ValueError("semantic-cuts must be a JSON array.")
    semantic = merge_cuts(reviewed)

    retained = [
        {"index": index, **word}
        for index, word in enumerate(words)
        if not any(overlaps(word, cut) for cut in semantic)
    ]
    if not retained:
        raise ValueError("All words were removed. Check semantic cuts.")

    runs: list[list[dict]] = []
    for word in retained:
        if not runs:
            runs.append([word])
            continue
        previous = runs[-1][-1]
        gap = timestamp(word["start"], "word start") - timestamp(previous["end"], "previous word end")
        if gap > args.gap_threshold or cut_between(previous, word, semantic):
            runs.append([word])
        else:
            runs[-1].append(word)

    protected = {term.strip().lower() for term in args.protected_terms.split(",") if term.strip()}
    dropped: list[dict] = []
    kept_runs: list[list[dict]] = []
    for run in runs:
        duration = timestamp(run[-1]["end"], "run end") - timestamp(run[0]["start"], "run start")
        tokens = {str(word.get("word", "")).lower() for word in run}
        protected_run = bool(tokens & protected)
        if duration < args.min_fragment and not protected_run and not args.keep_micro_fragments:
            dropped.append({
                "start": timestamp(run[0]["start"], "run start"),
                "end": timestamp(run[-1]["end"], "run end"),
                "duration": duration,
                "text": " ".join(word.get("punctuated_word", word["word"]) for word in run),
                "reason": f"micro-fragment under {args.min_fragment:.2f}s",
            })
        else:
            kept_runs.append(run)
    if not kept_runs:
        raise ValueError("No renderable speech remains after micro-fragment filtering. Lower --min-fragment or use --keep-micro-fragments.")

    keeps: list[dict] = []
    for run in kept_runs:
        start, end = hard_bounds(run[0], run[-1], semantic, args.boundary_pad, source_duration)
        if keeps and start < keeps[-1]["end"]:
            start = keeps[-1]["end"]
        if end - start <= 0.08:
            continue
        keeps.append({
            "segment": len(keeps),
            "start": round(start, 3),
            "end": round(end, 3),
            "duration": round(end - start, 3),
            "word_indices": [word["index"] for word in run],
            "text": " ".join(word.get("punctuated_word", word["word"]) for word in run),
        })
    if not keeps:
        raise ValueError("No renderable source windows remain after applying cuts.")

    cuts: list[dict] = []
    if keeps[0]["start"] > 0:
        cuts.append({"start": 0.0, "end": keeps[0]["start"], "type": "opening"})
    for previous, current in zip(keeps, keeps[1:]):
        if current["start"] > previous["end"]:
            cuts.append({"start": previous["end"], "end": current["start"], "type": "gap_or_semantic"})
    if keeps[-1]["end"] < source_duration:
        cuts.append({"start": keeps[-1]["end"], "end": source_duration, "type": "trailing"})

    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "keeps_final.json").write_text(json.dumps(keeps, indent=2, ensure_ascii=False), encoding="utf-8")
    (args.output_dir / "cuts_final.json").write_text(json.dumps(cuts, indent=2, ensure_ascii=False), encoding="utf-8")
    (args.output_dir / "semantic_cuts_applied.json").write_text(json.dumps(semantic, indent=2, ensure_ascii=False), encoding="utf-8")
    (args.output_dir / "dropped_fragments.json").write_text(json.dumps(dropped, indent=2, ensure_ascii=False), encoding="utf-8")

    strict_order = all(current["start"] >= previous["end"] for previous, current in zip(keeps, keeps[1:]))
    print(f"segments={len(keeps)} planned_duration={sum(item['duration'] for item in keeps):.3f}s")
    print(f"semantic_cuts={len(semantic)} dropped_micro_fragments={len(dropped)} strict_source_order={strict_order}")


if __name__ == "__main__":
    main()
