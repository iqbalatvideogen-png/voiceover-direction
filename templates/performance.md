# Voice performance: <project title>

<!-- Save as voice/performance.md. One row per spoken line (sentence or breath group).
     Intensity 1-5 (average 2-3, max two 5s per 10 min, never adjacent). Pace: slow / normal / brisk.
     Pauses in seconds: before / after. Emphasis: exactly one word. Mark must-land lines with *. -->

## Setup

| Field | Value |
|---|---|
| Voice path | own / elevenlabs |
| Voice | <name> (<voice id>) or "creator" |
| Model | <e.g. eleven_v3, checked against current docs on YYYY-MM-DD> |
| Stability / similarity / seed | <0.5 / 0.75 / 4127> |
| Genre preset | <from references/genre-presets.md> |
| Target WPM | <...> |
| Narrator persona | <one line> |

## Beat intensity curve

| Beat | Role | Intensity | Emotion arc (start -> end) |
|---|---|---|---|
| B01 | Hook | 3 | curious -> intrigued |
| B02 | Stakes | 3 | serious |
| ... | | | |

## Line direction

| # | Beat | Line | Intent | Emotion | Int. | Pace | Pause before / after (s) | Emphasis | Note | Must land |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | B01 | <text> | intrigue | curious | 3 | normal | 0 / 0.3 | <word> | <<= 12 words> | * |
| 2 | B01 | <text> | reveal | serious | 4 | slow | 0.6 / 1.0 | <word> | | * |
| 3 | B02 | <text> | inform | matter-of-fact | 2 | brisk | 0 / 0.3 | <word> | | |

## Pronunciation list

| Word as written | Say it as | Applied via |
|---|---|---|
| <Nguyen> | <Win> | pronunciation.json alias |

## Decisions

- <date> Gate A direction approved: <yes/notes>
- <date> Gate B sample approved: review/voice-sample.wav, voice <id>, model <id>, stability <x>, seed <n>
