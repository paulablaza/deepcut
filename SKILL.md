---
name: deepcut
description: >
  Remove silence, stutters, false starts, and dead air from video recordings
  using Deepgram word-level transcription. Use when editing raw screen
  recordings, tutorials, or walkthroughs with long pauses, natural speech
  stutters, or false starts. Not for cinematic content, interviews with
  intentional pauses, or multi-speaker audio.
license: MIT
metadata:
  author: Paul Martin Ablaza
  version: "1.0.0"
compatibility: >
  Requires Deepgram API key, FFmpeg, and Python 3.
---

# Deepcut

One-shot pipeline: Deepgram word-level transcription → gap + stutter + semantic cuts → segment render → concat → export.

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
- [ ] Step 3: Build cut list (gap + stutter + semantic)
- [ ] Step 4: Quality review (second pass)
- [ ] Step 5: Render segments + concat
- [ ] Step 6: Generate chapter timestamps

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

### Step 3: Build the cut list

Parse `transcript.json` → `words` (word-level) and `utterances` arrays.

**Gap cuts (mechanical):** Any gap between consecutive words > 0.8s → cut `[gap.start + 0.15, gap.end − 0.15]`. Don't use bare silence detection, it chops mid-word.

**Stutter cuts (mechanical):** Identical consecutive words with < 0.5s between them → cut the first occurrence.

**Semantic cuts:** Read ALL utterances and find:

| What to cut | What to keep |
|-------------|--------------|
| False starts → cut the failed attempt | Intentional self-corrections that read as humor |
| Retakes → keep the later/best take | Personality moments (honest reactions, funny comments) |
| Duplicated content → cut one | Meaningful pauses for emphasis |
| Dead-end debugging → cut | Debugging that actually teaches something |
| Filler/meta-commentary that doesn't teach or entertain | |
| Abandoned promises ("I'll show you later" but never does) | |

**Decision framework:** For each potential cut:
1. Does removing this change the meaning of what follows? If yes, keep it.
2. Would a human editor cut this? If "it depends", lean toward keeping.
3. Is this part of the speaker's natural flow? Personality > perfection.

Merge all three cut sources (sorted, overlapping merged with 0.1s tolerance). Build keeps as inverse of merged cuts.

**Gotcha:** Any keep segment < 0.75s between two semantic cuts causes audio blips. Extend to 0.75s by absorbing from adjacent cuts' padding.

### Step 4: Quality review (DON'T SKIP THIS)

Before rendering, show the user what you found and what you plan to cut:

```
Found:
- 47 gaps (dead air between words)
- 3 stutters (repeated words)
- 12 semantic cuts (false starts, retakes, filler)

Plan:
- Original: 45:23
- After cuts: 28:15
- Cutting: 17:08 (37.7%)

Proceed? [y/n]
```

Get user approval before rendering. This catches:
- Over-cuts that would remove good content
- Personality moments that should stay
- Any cuts the user disagrees with

### Step 5: Render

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

### Step 6: Free chapters

Map source→output time by summing kept duration before each chapter beat (pick beats from utterance dump). Write `chapters.txt`.

## Precision notes

- 0.15s padding works for most cases. If a key phrase gets cut, reduce to 0.10s for that segment.
- If any word starts/ends within 0.05s of a keep boundary, reduce padding to 0.10s.
- Any keep < 0.75s between semantic cuts: extend to 0.75s by absorbing 50% from each adjacent cut.
- After rendering, verify: `ffmpeg -v error -i final.mp4 -f null -` and require exit 0.

## Results

| Video | Raw | Final | Cut % | Gaps | Stutters | Semantic |
|-------|-----|-------|-------|------|----------|----------|
| Tutorial A | 48:00 | 20:12 | 58% | 223 | 8 | 27 |
| Tutorial B | 9:26 | 3:03 | 67% | 40 | 2 | 3 |
| Tutorial C | 14:43 | 3:51 | 74% | 72 | 1 | 29 |
| Tutorial D | 19:46 | 10:58 | 43% | 96 | 2 | 17 |

Typical: 40-60% of raw footage is dead air + retakes.
