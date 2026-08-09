---
name: deepcut
description: >
  Auto-edit a solo screen recording, tutorial, or walkthrough with Deepgram
  word-level timestamps. Use hybrid hard cuts to remove dead air, reviewed false
  starts, repeated takes, and tiny fragments, then re-scan the finished export
  with Deepgram before delivery.
license: MIT
metadata:
  author: Paul Martin Ablaza
  version: "1.2.0"
compatibility: >
  Requires a Deepgram API key, FFmpeg, and Python 3.
---

# DeepCut

DeepCut is a **hybrid hard-cut** pipeline:

```text
Raw video
  -> Deepgram raw transcript
  -> word-gap map + semantic review
  -> strict keep map
  -> one direct FFmpeg timeline render
  -> decode and waveform QA
  -> Deepgram final transcript
  -> final semantic QA
```

The primary editor is Deepgram word-level timing plus reviewed semantic decisions. FFmpeg renders the timeline. Waveform silence detection is only a quality check after rendering.

## Editing contract

Default mode is `hybrid-conservative`:

- Split at Deepgram word gaps greater than `0.30s`.
- Use only `0.02s` padding around a word boundary.
- Use direct jump cuts. Do not add fades between every segment.
- Remove semantic speech only when it is clearly a false start, loop, repeated take, dangling clause, or micro-fragment.
- Drop standalone fragments below `1.20s` unless they contain a product name, tool name, or necessary list item.
- Never bridge across a cut to preserve a tiny fragment.
- Never allow duplicate, overlapping, or out-of-order source windows.
- Always re-transcribe the finished export with Deepgram and review it before delivery.

The target is fast, straight cuts. Do not leave polite pauses, soft fades, or tiny twitchy fragments that make the edit feel awkward.

## Modes

These are editing policies, not CLI `--mode` flags. For `word-only`, pass `--keep-micro-fragments` to the map builder.

| Mode | Rule |
| --- | --- |
| `hybrid-conservative` | Default. Word gaps plus high-confidence semantic cuts. |
| `word-only` | No semantic speech removal. Use word gaps, hard cuts, loop safety, final re-scan, and `--keep-micro-fragments`. |
| `aggressive-semantic` | Use when the recording has heavy retakes. Apply only reviewer-approved semantic cuts, then final re-scan. |

Ask for a mode only when the user has not made their preference clear. If they ask for a tight auto-edit, use `hybrid-conservative`.

## Prerequisites

Check without exposing secrets:

```bash
ffmpeg -version
python --version
```

Require a Deepgram API key from `DEEPGRAM_API_KEY` or another user-approved secret source. Do not print, commit, or log the key.

## 1. Inspect the source

Get the input path and output directory. Confirm the actual input before cutting:

```bash
ffprobe -v error \
  -show_entries format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate \
  -of json "input.mkv"
```

Create `scratch/` beside the output. Keep the raw source untouched.

## 2. Extract and transcribe the raw audio

```bash
ffmpeg -y -i "input.mkv" -vn -acodec pcm_s16le -ar 16000 -ac 1 scratch/audio.wav

curl -sS --fail-with-body -X POST \
  "https://api.deepgram.com/v1/listen?model=nova-3&smart_format=true&language=en&utterances=true&filler_words=true" \
  -H "Authorization: Token $DEEPGRAM_API_KEY" \
  -H "Content-Type: audio/wav" \
  --data-binary @scratch/audio.wav \
  -o scratch/transcript.json
```

Use `--data-binary`, never `-d`. If the WAV upload fails with curl error 55, encode a 64k mono MP3 and retry with `Content-Type: audio/mpeg`.

Confirm the Deepgram metadata duration roughly matches `ffprobe` before creating cuts.

## 3. Build the raw word-gap candidates

Use `scripts/build_hard_cuts.py` after semantic review, or inspect the word timestamps yourself.

Rules:

- A word gap over `0.30s` is a candidate source cut.
- Boundary padding is `0.02s`, not a fade.
- Do not use FFmpeg waveform silence removal to create the initial map.
- Treat Deepgram timings as word-safe boundaries, not a reason to cut inside a word.
- Do not force every short word or sentence to survive. A standalone fragment below `1.20s` should disappear unless it is a protected product name, tool name, or required list item.

Write an utterance dump with line number, start, end, and transcript text for review.

## 4. Review semantic cuts

Review every utterance. A reviewer or second pass should return timestamped JSON candidates:

```json
[
  {
    "start": 42.18,
    "end": 45.06,
    "reason": "Abandoned first take replaced by the clean restart."
  }
]
```

Cut:

- Clear repeated takes, keep the clean later take
- Abandoned sentence starts and dangling clauses
- A duplicated word or stammer cluster when the sentence remains natural
- Replayed demo audio that genuinely feels like an accidental loop
- Single-word or tiny filler fragments that create a twitchy transition

Keep:

- Product and tool introductions
- Useful demonstrations and screen-work context
- Natural personality, humor, or an honest reaction
- A repeated phrase when it appears in two distinct demonstrations
- A pause that is needed to understand on-screen work

If meaning is uncertain, keep it. Do not let a reviewer turn the video into sterile AI speech.

## 5. Build a strict keep map

```bash
python scripts/build_hard_cuts.py \
  --transcript scratch/transcript.json \
  --semantic-cuts scratch/semantic-cuts.json \
  --output-dir scratch/cut-map
```

The map builder must produce:

```text
scratch/cut-map/
  keeps_final.json
  cuts_final.json
  semantic_cuts_applied.json
  dropped_fragments.json
```

Require all of these before rendering:

- Strictly increasing source windows
- Zero overlap
- Zero duplicate windows
- No non-protected standalone fragment below `1.20s`

## 6. Render one direct hard-cut timeline

Do not render hundreds of MP4 files with per-segment audio fades and then concat them. That can add AAC or frame padding at every join.

Render all keep windows in one FFmpeg filter graph instead:

```bash
python scripts/render_direct_timeline.py \
  --input "input.mkv" \
  --keeps scratch/cut-map/keeps_final.json \
  --output export/final.mp4
```

The renderer uses `trim` and `atrim`, resets each retained window to zero, then concatenates video and audio on separate tracks. This prevents video-frame timing from padding audio at each join. It produces direct cuts with no fade layer.

Never use `select/aselect`, `silenceremove`, or stream-copy extraction as the primary render method.

## 7. Validate the first export

```bash
ffprobe -v error -show_entries format=duration,size -of json export/final.mp4
ffmpeg -v error -i export/final.mp4 -f null -
ffmpeg -hide_banner -i export/final.mp4 \
  -af "silencedetect=noise=-38dB:d=1.0" -f null -
```

Require decode exit code 0. Any waveform silence longer than one second must be inspected. Do not cut a quiet word just because a loose threshold labels it silence.

## 8. Mandatory final Deepgram re-scan

This step is required, not optional.

```bash
ffmpeg -y -i export/final.mp4 -vn -acodec pcm_s16le -ar 16000 -ac 1 scratch/final-audio.wav

curl -sS --fail-with-body -X POST \
  "https://api.deepgram.com/v1/listen?model=nova-3&smart_format=true&language=en&utterances=true&filler_words=true" \
  -H "Authorization: Token $DEEPGRAM_API_KEY" \
  -H "Content-Type: audio/wav" \
  --data-binary @scratch/final-audio.wav \
  -o scratch/final-transcript.json
```

Audit the final transcript for:

- Surviving false starts and dangling clauses
- Repeated speech that feels like a loop
- Repeated words or stammer clusters
- Awkward direct joins
- Tiny orphan fragments

A final transcript can report 0.3 to 0.9 second natural speech pacing gaps. Do not blindly remove them. Use this pass to find semantic defects, then check any candidate against the video.

If high-confidence issues remain, update the semantic cut list and render one corrective direct-timeline pass. Re-run decode, waveform, and Deepgram checks after that pass.

## Deliverables

```text
export/
  <video>-autocut.mp4
  cut-notes.md
  transcript-raw.json
  transcript-final.json
  final-transcript.md
  chapters.txt
```

Keep intermediate WAVs, cut maps, and filter scripts inside `scratch/`.

## Writing style

Use plain, human writing in documentation, examples, release notes, and user-facing copy. Do not use em dashes.
