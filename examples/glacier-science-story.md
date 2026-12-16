# Worked example: science storytelling narration with ElevenLabs

## User request

> "Script's approved. I want an AI voice for this one, warm and a bit awed, not over the top. It's a 9-minute science story about how glaciers move. Make it sound human."

## 1. Batched questions (one message)

1. Voice path confirmed: ElevenLabs. Is `ELEVENLABS_API_KEY` set in your shell? (Do not paste it here.)
2. Three voice candidates from the voice list (warm mid-low, unhurried; warm female mid, bright; older male, gravelly). Pick one, or I render a 2-line audition of each.
3. Any names to pronounce a specific way? (The script mentions a hypothetical research station name "Hrafnsdalur" and the term "basal sliding".)

User: candidate 1, audition skipped, says the station name as "HRAPS-dah-lur".

## 2. Performance pass excerpt (`voice/performance.md`)

Preset: science storytelling (WPM 140-155, Natural stability, 1 tag per 1-2 sentences).

Beat intensity curve: B01 3, B02 3, B03 2, B04 2, B05 3, B06 4 (turn), B07 3, B08 4 (midpoint), B09 3, B10 4 (payoff), B11 2.

| # | Beat | Line | Intent | Emotion | Int. | Pace | Pause b/a | Emphasis | Must land |
|---|---|---|---|---|---|---|---|---|---|
| 1 | B01 | "This river of ice is moving right now." | intrigue | awed | 3 | slow | 0 / 0.4 | moving | * |
| 2 | B01 | "You could watch it all day and never see it." | intrigue | wry | 3 | normal | 0 / 0.3 | never | |
| 3 | B01 | "But leave a camera here for a month..." | intrigue | curious | 3 | normal | 0 / 0.6 | month | * |
| 4 | B06 | "The ice isn't sliding on rock. It's sliding on water." | reveal | amazed | 4 | slow | 0.6 / 1.0 | water | * |

## 3. Tagged text excerpt (`voice/narration.tagged.txt`)

```
# voice: candidate-1 (<voice id from list>)  model: eleven_v3 (checked against docs 2026-12-14)  stability: 0.5  seed: 4127
[B01]
[awe] [slows down] This river of ice is moving right now.
[wry] You could watch it all day... and never see it.
[curious] But leave a camera here for a month...
[pause 0.6s]
[B06]
[thoughtful] For years the explanation seemed simple.
[pause 0.6s]
[amazed] The ice isn't sliding on rock. [short pause] It's sliding on WATER.
[pause 1.0s]
```

`voice/pronunciation.json`: `{"aliases": {"Hrafnsdalur": "HRAPS-dah-lur"}}` (the script keeps the real spelling for captions).

## 4. Sample gate

```
python3 scripts/elevenlabs_tts.py --text voice/narration.tagged.txt --voice-id <id> \
  --aliases voice/pronunciation.json --sample --out review/voice-sample.wav
```

Output: 2 chunks, about 26 s. User feedback: "B01 line 2 sounds smug." Fix: `[wry]` -> `[warmly]`, re-render sample (only the changed chunk is billed). Approved; `brief.md` records voice id, model id, stability 0.5, seed 4127.

## 5. Full render, align, QA

```
python3 scripts/elevenlabs_tts.py --text voice/narration.tagged.txt --voice-id <id> --aliases voice/pronunciation.json --out voice/voice.wav
python3 scripts/align_words.py voice/voice.wav --script script/script.md --out voice/words.json --beats-out voice/beats.json
```

Listen-through log (`voice/pickups.md`): B08 joins to B09 with a jump in energy -> re-render B09 with seed 4128; B10 "basal" pronounced "bay-zal" correctly. Words: 1,312 script words = 1,312 entries in `words.json`. Runtime 8:52 vs 9:00 estimate (-1.5%).

Hand-off message to `storyboard-shot-planning` and `sound-design-mix`: final `voice/voice.wav` (48 kHz, -16 LUFS stem), `voice/words.json`, `voice/beats.json`.
