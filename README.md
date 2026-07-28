# deepcut

[![skills.sh](https://skills.sh/paulablaza/deepcut/badge)](https://skills.sh/paulablaza/deepcut)

Remove silence, stutters, false starts, and dead air from video recordings using Deepgram transcription. One-shot pipeline, no manual editing needed.

## What it does

Feed it a raw screen recording, get back a clean edit. It uses Deepgram's word-level timestamps to find:
- Long pauses and dead air
- Stutters and repeated words  
- False starts and abandoned sentences
- Retakes (keeps the best one)
- Debugging dead-ends that go nowhere

The semantic analysis pass is what makes it different from basic silence removers. It actually understands what you said and cuts like a human editor would.

## Install

```bash
npx skills add paulablaza/deepcut
```

Works with Claude Code, Cursor, Codex, Copilot, Cline, Pi, and 70+ other agents.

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
2. Build cut list (gaps + stutters + semantic analysis)
3. Quality review pass
4. Render segments with audio fades → concat
5. Bonus: free YouTube chapter timestamps

## Results

| Video | Raw | Final | Cut % |
|-------|-----|-------|-------|
| Tutorial A | 48:00 | 20:12 | 58% |
| Tutorial B | 9:26 | 3:03 | 67% |
| Tutorial C | 14:43 | 3:51 | 74% |
| Tutorial D | 19:46 | 10:58 | 43% |

Typical: 40-60% of raw footage is dead air + retakes.

## License

MIT - © 2026 Paul Martin Ablaza

## Version history

- **1.0.0** - Initial release
