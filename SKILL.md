---
name: deepcut
description: >
  Remove silence, stutters, false starts, and dead air from video recordings
  using Deepgram transcription and semantic analysis. Use when editing raw
  screen recordings, tutorials, or walkthroughs. Semantic-only approach:
  AI reviewer identifies cuts, oracle verifies, zero mechanical gap detection.
license: MIT
metadata:
  author: Paul Martin Ablaza
  version: "1.1.0"
compatibility: >
  Requires Deepgram API key, FFmpeg, and Python 3.
---

# Deepcut

Semantic-only pipeline: Deepgram transcription → reviewer subagent identifies cuts → oracle subagent verifies → tighten all inter-utterance gaps → segment render → concat → export.

**What to expect:** You give it a raw screen recording, it gives back a clean edit. Typical results: 40-60% of footage is dead air + retakes. A 20-minute recording usually becomes 8-12 minutes. Cost: ~$0.08 per 10 minutes of audio (Deepgram pricing).

## Setup

Before running the pipeline, verify these are available. If not, help the user set them up.

### 1. Deepgram API key

Check: `echo $DEEPGRAM_API_KEY`

If missing, walk the user through:
1. Go to [deepgram.com](https://deepgram.com) and create an account
2. Free tier includes $200 in credits, that's ~250 hours of transcription
3. Create an API key in the dashboard
4. Set it: `export DEEPGRAM_API_KEY="their-key-here"`

### 2. FFmpeg

Check: `ffmpeg -version`

If missing:
- Windows: `winget install ffmpeg` or download from [ffmpeg.org](https://ffmpeg.org/download.html)
- Mac: `brew install ffmpeg`
- Linux: `apt install ffmpeg` or equivalent

### 3. Python 3

Check: `python --version` (or `python3 --version`)

Should already be installed on most systems.

## Pipeline

Ask the user for:
1. **Video file path** - where is the raw recording?
2. **Output location** - where should the final edit go? Default: a folder next to the video (e.g., `video-name-deepcut/`)

- [ ] Step 1: Extract audio to WAV
- [ ] Step 2: Transcribe with Deepgram
- [ ] Step 3: Generate utterance dump
- [ ] Step 4: Reviewer subagent (identify cuts)
- [ ] Step 5: Oracle subagent (second-pass review)
- [ ] Step 6: Build keep list (semantic-only, zero dead air)
- [ ] Step 7: Render segments + concat
- [ ] Step 8: Verify

### Step 1: Extract audio

```bash
ffmpeg -y -i "input.mkv" -vn -acodec pcm_s16le -ar 16000 -ac 1 audio.wav
```

### Step 2: Transcribe with Deepgram

```bash
curl -s -X POST "https://api.deepgram.com/v1/listen?model=nova-3&smart_format=true&language=en&utterances=true&filler_words=true" \
  -H "Authorization: Token $DEEPGRAM_API_KEY" \
  -H "Content-Type: audio/wav" \
  --data-binary @audio.wav -o transcript.json
```

**Gotcha:** Use `--data-binary`, never `-d` (corrupts audio on Windows). If curl exits 55 (upload died), compress first with `ffmpeg -i audio.wav -c:a libmp3lame -b:a 64k audio.mp3` and retry with `Content-Type: audio/mpeg`.

### Step 3: Generate utterance dump

Parse `transcript.json` and write `utterances_dump.txt`:

```python
import json
with open('transcript.json') as f:
    data = json.load(f)
utterances = data['results']['utterances']
with open('utterances_dump.txt', 'w') as out:
    for u in utterances:
        mins = int(u['start'] // 60)
        secs = u['start'] % 60
        mine = int(u['end'] // 60)
        sece = u['end'] % 60
        out.write(f'[{mins:02d}:{secs:05.2f} - {mine:02d}:{sece:05.2f}] {u["transcript"]}\n')
```

### Step 4: Reviewer subagent (DON'T SKIP)

Launch a reviewer subagent to scan all utterances:

**Goal:** Identify every utterance to REMOVE (false starts, repeats, fragments, dead air).

**Rules:**
| What to cut | What to keep |
|-------------|--------------|
| False starts (abandoned sentences) | Personality reactions, humor |
| Repeated phrases (same idea twice) | Natural speech flow (uh, like) |
| Single-word fragments (stammers) | Product name introductions |
| Stammer clusters (multiple attempts) | Genuine corrections in same sentence |

**Output:** JSON with `remove` array (line, start, end, reason) and `tighten_gaps` array (after_line, gap_seconds).

### Step 5: Oracle subagent (DON'T SKIP)

Second-guess the reviewer's decisions:

**Check for:**
- Over-cuts (content wrongly flagged for removal)
- Missed cuts (false starts the reviewer missed)
- Gap accuracy (some gaps are screen recording content, not dead air)

**Output:** JSON with `rescues` (should keep), `add_cuts` (should remove), `approved_removals`.

### Step 6: Build keep list

Remove flagged utterances, tighten all inter-utterance gaps:

```python
# For each kept utterance:
# - If gap to next utterance > 0.3s: cut (start new keep)
# - If gap < 0.3s: merge into current keep
# - Trim opening silence (start from first utterance)
# - Result: zero dead air, continuous speech
```

### Step 7: Render

Never use `select/aselect` filter chains or `-c copy` extraction (keyframe drift). Per keep segment:

```bash
ffmpeg -y -ss <start> -i "input.mkv" -t <dur> \
  -c:v libx264 -crf 21 -preset veryfast -pix_fmt yuv420p \
  -c:a aac -b:a 160k \
  -af "afade=t=in:st=0:d=0.04,afade=t=out:st=<dur-0.04>:d=0.04" \
  -avoid_negative_ts make_zero seg_NNN.mp4
```

**Gotcha:** `-ss` BEFORE `-i` (fast seek). The 0.04s fades kill audio pops at joins.

Then concat: `ffmpeg -y -f concat -safe 0 -i concat.txt -c copy final.mp4` (absolute paths in concat.txt).

### Step 8: Verify

```bash
ffprobe -v error -show_entries format=duration,size -of json final.mp4
ffmpeg -v error -i final.mp4 -f null -
```

Require: decode exit 0, duration matches sum of keeps.

## Free chapters

Map source→output time by summing kept duration before each chapter beat (pick beats from utterance dump). Write `chapters.txt`.

## Gotchas

- **No mechanical cuts**, they create stutters and ugly transitions. Always semantic-only.
- **Always run reviewer + oracle**, fresh subagents every time, never skip the second pass.
- **Deepgram accuracy**, product names get misheard. Verify key terms.
- **`--data-binary` not `-d`**, `-d` corrupts binary audio on Windows.

## Results

| Video | Raw | Final | Cut % | Approach |
|-------|-----|-------|-------|----------|
| Tutorial A | 48:00 | 20:12 | 58% | Semantic-only v1.1.0 |
| Tutorial B | 9:26 | 3:03 | 67% | Semantic-only v1.1.0 |
| Tutorial C | 14:43 | 3:51 | 74% | Semantic-only v1.1.0 |
| Tutorial D | 19:46 | 10:58 | 43% | Semantic-only v1.1.0 |
| FreeBuff | 20:31 | 9:04 | 55% | **Semantic only** |

Typical: 40-60% of raw footage is dead air + retakes.

## Related skills

- **deepclip**, find and cut highlights or best moments from long videos
- **deepcaption**, add styled captions or subtitles to existing videos
