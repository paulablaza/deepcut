# deepcut

Tighten a screen recording with Deepgram word timestamps, reviewed semantic cuts, and a final Deepgram quality pass.

DeepCut is for tutorials, walkthroughs, demos, and solo screen recordings. It removes dead air, false starts, repeated takes, and tiny abandoned fragments without treating FFmpeg waveform silence removal as the editor.

## What it does

- Cuts word-level gaps over `0.30s` by default
- Keeps only `0.02s` of word-safe boundary room for a true hard-cut feel
- Removes reviewed false starts, repeats, loops, and abandoned phrases
- Drops micro-fragments below `1.20s`, unless they contain a protected product or tool name
- Rejects duplicate or overlapping source windows so output cannot loop
- Renders one direct FFmpeg timeline, with no per-segment fades or render-then-concat packet padding
- Re-transcribes the finished video with Deepgram before calling the edit done

The output is intentionally a straight jump-cut. It should feel quick and clean, not softened by fades or left with tiny visual twitches.

## Install

```bash
npx skills add paulablaza/deepcut
```

Works with Claude Code, Cursor, Codex, Copilot, Cline, Pi, Hermes Agent, and other skill-compatible agents.

## Setup

You need:

- A Deepgram API key
- FFmpeg on your PATH
- Python 3

```bash
export DEEPGRAM_API_KEY="your-key-here"
```

## Editing modes

These are editing policies for the agent. They are not CLI `--mode` flags. For `word-only`, pass `--keep-micro-fragments` to the map builder.

| Mode | Use it for | Behavior |
| --- | --- | --- |
| `hybrid-conservative` | Default tutorials and demos | Word gaps plus only high-confidence semantic cuts |
| `word-only` | You want every spoken word kept | Word-gap cuts, no semantic speech removals, and `--keep-micro-fragments` |
| `aggressive-semantic` | Heavy retakes or rough recordings | Reviewer-approved false-start and repeated-take cleanup, then final re-scan |

## Pipeline

1. Extract mono WAV audio.
2. Transcribe the raw video with Deepgram word timestamps.
3. Build word-gap candidates at `0.30s` with `0.02s` boundary padding.
4. Review semantic candidates. Cut only clear loops, false starts, repeated takes, dangling phrases, and micro-fragments.
5. Build a strict source-ordered keep map with `scripts/build_hard_cuts.py`.
6. Render the keep map in one FFmpeg direct timeline with `scripts/render_direct_timeline.py`.
7. Decode-check and waveform-check the export.
8. Re-transcribe the final MP4 with Deepgram.
9. Review the final transcript for surviving false starts, repeats, or bad joins. Apply one corrective hard-cut pass if the findings are clear.

The second Deepgram scan is mandatory. The raw transcript finds source gaps. The final transcript finds mistakes introduced or exposed by the actual edit.

## Scripts

Build a keep map from Deepgram output and a reviewer-approved semantic cut list:

```bash
python scripts/build_hard_cuts.py \
  --transcript scratch/transcript.json \
  --semantic-cuts scratch/semantic-cuts.json \
  --output-dir scratch/cut-map
```

Render that map as a direct hard-cut timeline. Audio and video are concatenated independently, so a video-frame boundary cannot add audio padding at every join:

```bash
python scripts/render_direct_timeline.py \
  --input raw.mkv \
  --keeps scratch/cut-map/keeps_final.json \
  --output export/final.mp4
```

The semantic cut file is a JSON array:

```json
[
  {
    "start": 42.18,
    "end": 45.06,
    "reason": "Abandoned first take replaced by the clean restart."
  }
]
```

## Quality gates

Before delivery, require all of these:

- Source keep windows are strictly increasing
- No duplicate or overlapping source windows
- No non-protected standalone fragment below `1.20s`
- `ffmpeg -v error -i final.mp4 -f null -` exits successfully
- Waveform QA finds no silence over one second
- A final Deepgram transcript has been reviewed for remaining false starts and repeated speech

Do not use `silenceremove`, `select/aselect`, or blind waveform silence removal as the primary edit. Waveform analysis is a post-render QA tool only.

## Writing style

Use simple, human writing. Do not use em dashes in DeepCut documentation, examples, release notes, or user-facing copy.

## Results

| Video | Raw | Final | Cut % | Method |
| --- | --- | --- | --- | --- |
| FreeBuff | 20:31 | 9:04 | 55% | Early semantic-only pass |
| Auto-edit AI | 33:07 | 18:04 | 45% | Hybrid hard cuts, direct timeline, final Deepgram re-scan |

## License

MIT, copyright 2026 Paul Martin Ablaza.

## Version history

- **1.2.0**: Hybrid hard-cut pipeline. Word-level gaps, `0.02s` safety margin, micro-fragment guard, direct timeline render, loop protection, and mandatory final Deepgram re-scan.
- **1.1.0**: Semantic-only approach.
- **1.0.0**: Mechanical plus semantic prototype.
