# deepcut

[![skills.sh](https://skills.sh/paulablaza/deepcut/badge)](https://skills.sh/paulablaza/deepcut)

Remove silence, stutters, false starts, and dead air from video recordings using Deepgram transcription. Semantic-only pipeline, no mechanical gap detection. One-shot pipeline, no manual editing needed.

## What it does

Feed it a raw screen recording, get back a clean edit. It uses an AI reviewer to identify what to cut:

- **False starts**, sentences started but abandoned or restarted
- **Repeated phrases**, same idea said twice, keeps the better version
- **Fragments**, single-word stammers with no content
- **Dead air**, all pauses between spoken segments tightened to zero
- **Stammer clusters**, multiple attempts before getting it right

**No mechanical gap detection.** Basic silence removers create ugly stutters and cut mid-word. Deepcut uses semantic analysis to understand what you said and cut like a human editor would.

## Install

```bash
npx skills add paulablaza/deepcut
```

Works with Claude Code, Cursor, Codex, Copilot, Cline, Pi, Hermes Agent, and 70+ other agents.

## Setup

You'll need:
- **Deepgram API key** - free at [deepgram.com](https://deepgram.com) (free tier: $200 credits, ~250 hours)
- **FFmpeg** - download at [ffmpeg.org](https://ffmpeg.org/download.html)
- **Python 3** - should already be installed

```bash
export DEEPGRAM_API_KEY="your-key-here"
```

The agent will walk you through this if anything's missing.

## Usage

Once installed, just tell your agent:

> "Edit this video with deepcut" or "Remove the silence and stutters from my recording"

The agent will follow the SKILL.md instructions to run the full pipeline.

## How it works

1. Extract audio → transcribe with Deepgram
2. **Reviewer subagent** scans transcript for false starts, repeats, fragments
3. **Oracle subagent** second-guesses the reviewer (catches over-cuts and missed cuts)
4. Build keep list: remove flagged utterances, tighten all inter-utterance gaps
5. Render segments with audio fades → concat
6. Bonus: free YouTube chapter timestamps

## Results

| Video | Raw | Final | Cut % | Notes |
|-------|-----|-------|-------|-------|
| Tutorial A | 48:00 | 20:12 | 58% | First pipeline |
| Tutorial B | 9:26 | 3:03 | 67% | Short tutorial |
| Tutorial C | 14:43 | 3:51 | 74% | Heavy retakes |
| Tutorial D | 19:46 | 10:58 | 43% | Screen recording |
| FreeBuff | 20:31 | 9:04 | 55% | Semantic-only |

Typical: 40-60% of raw footage is dead air + retakes.

## License

MIT - (c) 2026 Paul Martin Ablaza

## Version history

- **1.1.0** - Semantic-only approach (no mechanical cuts). Reviewer+oracle always runs. Zero dead air.
- **1.0.0** - Initial release (mechanical + semantic)
