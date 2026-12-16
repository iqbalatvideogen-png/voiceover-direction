---
name: voiceover-direction
description: >-
  Directs narration line by line, then produces it one of two ways: the creator's own recorded voice
  (recording script with performance marks, mic and level setup, take management, ffmpeg cleanup chain)
  or ElevenLabs expressive TTS (Eleven v3 or newer expressive models) with detailed audio-tag emotion
  direction such as [curious], [whispers], [sighs], [excited], chunked by beat for a consistent tone.
  Writes voice/performance.md, voice/narration.tagged.txt, voice/voice.wav and voice/words.json (word
  timings via Whisper or a silence-based fallback). Always renders a 20-30 s sample for approval first.
  Use when the user says "voiceover", "narration", "record my voice", "ElevenLabs", "AI voice", "TTS",
  "make the voice more emotional", "audio tags", "voice direction", "it sounds robotic", "pronunciation",
  "re-record line", or "word timings".
---

# Voiceover Direction

Turns an approved script into a performed narration. First it decides how every line should feel (intent, emotion, intensity, pace, pauses, emphasis). Then it renders that performance either as ElevenLabs expressive speech with audio tags or as a recording script for the creator's own voice. It ends with a clean 48 kHz `voice/voice.wav` and word timings in `voice/words.json` that drive storyboard, captions and SFX.

House rule: final narration is **either the creator's own voice or ElevenLabs expressive TTS** with line-level direction. Free TTS (edge-tts, espeak, `say`) is allowed only as a timing scratch track and must never ship.

## When to use

- A script with beat ids `[B01]...` is approved and needs a voice.
- Narration exists but sounds flat, rushed, robotic or inconsistent between chunks.
- You need word-level timings for captions, cuts or SFX spotting.
- A single line needs a pickup (re-record or re-generate) that must match the rest.

## When not to use

- Script not written or not approved: `retention-scriptwriting` first.
- Music, SFX, ducking and loudness mastering: `sound-design-mix`.
- Burned captions and final encode: `video-assembly-render`.
- Character dialogue generated inside an AI video model: `ai-video-model-prompting`.
- Silent films with captions only: `silent-slice-of-life-style`.

## Inputs

| Input | Where | If missing |
|---|---|---|
| Approved script | `script/script.md` | Stop; hand back to `retention-scriptwriting`. |
| Voice path | `brief.md` (`voice: own` or `voice: elevenlabs`) | Ask: "Your own recorded voice, or an ElevenLabs narrator?" |
| Genre preset | `brief.md` genre | Infer from genre; confirm in the same question batch. |
| ElevenLabs voice | voice id from the ElevenLabs voice library, the connector's list-voices tool, or the user | Propose 2-3 candidates with a one-line profile each; never guess an id from memory. |
| ElevenLabs key | `ELEVENLABS_API_KEY` environment variable | Tell the user to set it in their shell. **Never ask for the key in chat, never write it to a file.** |
| Pronunciations | names, acronyms, foreign terms in the script | Collect into `voice/pronunciation.json` (template provided). |

Ask once, batched: voice path, voice candidate, any words with tricky pronunciation, target runtime.

## Workflow

1. **Read and segment.** Load `script/script.md`. Strip ledger comments. Keep beat ids. Split each beat into lines (one sentence or one breath group per line).
2. **Performance pass.** Fill `voice/performance.md` from `templates/performance.md`: one row per line with intent, emotion, intensity 1-5, pace, pauses, emphasis word, delivery note. Rules in "Method: performance pass". Mark the 3-5 lines that must land (hook, turn, payoff).
3. **Gate A: direction review.** Show the performance table for the hook and payoff beats only (not every row). Ask: "Does this emotional arc fit your channel?" Record in `brief.md` under `## Decisions`.
4. **Branch.**
   - **ElevenLabs path:** convert the performance table into `voice/narration.tagged.txt` (format below), build `voice/pronunciation.json`, choose voice and settings from `references/genre-presets.md`.
   - **Own-voice path:** generate `voice/recording-script.md` from `templates/recording-script.md` with performance marks; walk the creator through setup in `references/own-voice-recording.md`.
5. **Sample-first gate (mandatory).** Render or record only the first 20-30 s (hook + start of stakes).
   - ElevenLabs: `python3 scripts/elevenlabs_tts.py --text voice/narration.tagged.txt --voice-id <id> --model-id eleven_v3 --sample --out voice/sample.wav`. If the ElevenLabs MCP connector is connected, its generate-speech tool may render the sample instead; use only voice ids returned by its list-voices tool.
   - Own voice: the creator records the hook three ways (as written, +1 intensity, -1 intensity).
   - Save to `review/voice-sample.wav`. **Gate B: "Approve this voice and delivery for the full narration?"** Nothing else is rendered until yes. Record voice id, model id, settings and seed in `brief.md`.
6. **Full render / record.** ElevenLabs: run without `--sample`. Chunks are cached by content hash, so re-runs only pay for changed beats. Own voice: record beat by beat, three takes of every must-land line.
7. **Clean and assemble.** Own voice: `python3 scripts/clean_voice.py raw/take.wav voice/voice.wav` (high-pass, de-noise, de-ess, compression, loudness to -16 LUFS stem). ElevenLabs output already lands in `voice/voice.wav` at 48 kHz; run `clean_voice.py --light` only if levels vary between chunks.
8. **Align.** `python3 scripts/align_words.py voice/voice.wav --script script/script.md --out voice/words.json --beats-out voice/beats.json`. Uses faster-whisper or openai-whisper when installed, otherwise a silence-detection fallback. Spot-check 5 words against the waveform.
9. **Listen-through QA.** Listen to the whole file at 1x, once, with the performance table open. Log pickups in `voice/pickups.md` (beat, line, problem, fix). ElevenLabs: edit those beats in the tagged text and re-run the full command; unchanged chunks come from the cache, so only edited chunks are billed (audition one beat first with `--beats B07 --out review/B07-pickup.wav`). Own voice: record pickups in the same room, position and gain.
10. **Hand off.** Tell `storyboard-shot-planning` and `sound-design-mix` that `voice/voice.wav`, `voice/words.json` and `voice/beats.json` are final. Any later script edit invalidates the affected beats only.

## Method

### Performance pass (every line)

| Field | Values | How to decide |
|---|---|---|
| Intent | inform, intrigue, warn, reassure, reveal, joke, reflect, invite | What the line must do to the viewer. One verb. |
| Emotion | curious, calm, serious, amused, awed, tense, warm, wry, urgent, sad, excited, deadpan | What the narrator feels, not what the topic is. |
| Intensity | 1 (barely there) to 5 (peak) | Average 2-3. Max two 5s per 10 minutes. Never two 5s in adjacent beats. |
| Pace | slow (-15%), normal, brisk (+10%) | Slow for definitions, reveals, numbers. Brisk for lists and setup. |
| Pauses | before / after, in seconds (0.3 / 0.6 / 1.0 / 2.0) | 0.6 s before a reveal word; 1.0 s after a payoff sentence; 2.0 s only in documentaries. |
| Emphasis | one word per line | The word that changes meaning if stressed. Usually the new information, never "the" or "very". |
| Note | free text, <= 12 words | e.g. "smile on 'obviously', drop pitch on last word". |

Emotional arc rules:
- Map intensity per beat before per line. Typical long-form curve: hook 3, stakes 3, context 2, act 1 2-3, turn 4, act 2 3, midpoint 4, act 3 3, payoff 4-5, close 2.
- Contrast beats: the line before a reveal is quieter (intensity -1) so the reveal lands.
- Emotion changes at most once per line and only at a punctuation point.
- Numbers and names: slow pace, emphasis on the number, 0.3 s pause before it.

### ElevenLabs expressive TTS

Read `references/elevenlabs-direction.md` before writing tags. Summary:

- **Model:** Eleven v3 (`eleven_v3` at the time of writing) or a newer expressive model. Model ids and the exact tag set change; check the current ElevenLabs docs and the models endpoint at production time and record what you used.
- **Tag placement:** put a tag in square brackets immediately before the words where the emotion changes, not at the start of every sentence. Example: `[curious] So why did the second one survive? [pause] [serious] Because nobody followed the drawings.`
- **Tag density:** 1 tag per 1-2 sentences on average. More tags make delivery erratic; fewer make it flat.
- **Tag groups:** emotion (`[curious]`, `[serious]`, `[excited]`, `[awe]`, `[sad]`, `[warmly]`), delivery (`[whispers]`, `[softly]`, `[deadpan]`, `[matter-of-fact]`), non-verbal (`[sighs]`, `[laughs softly]`, `[exhales]`, `[clears throat]`), pacing (`[pause]`, `[short pause]`, `[long pause]`, `[slows down]`, `[rushed]`).
- **Punctuation:** ellipsis `...` adds hesitation and weight; em dash `-` for a sharp break; full stops between short sentences for punch; question marks lift pitch. CAPS on one word adds stress (max one CAPS word per 3 sentences).
- **Hard silences** are not left to the model: write `[pause 1.5s]` on its own and the render script inserts exact digital silence.
- **Settings:** v3 stability has three stops. Creative (0.0): most emotional, follows tags strongly, can drift or hallucinate. Natural (0.5): default for narration. Robust (1.0): most consistent, follows tags weakly. Start Natural; use Creative only for a single dramatic beat rendered separately.
- **Chunking:** one request per beat, merged up to >= 250 characters (very short prompts give unstable delivery) and <= 2,400 characters. Same voice, model, settings and seed for every chunk. 0.35 s silence between beats unless the performance table says otherwise.
- **Continuity:** request stitching (`previous_text` / `next_text`, previous request ids) improves joins on models that support it; check whether the current expressive model supports it before passing `--stitch`. Otherwise keep chunks at sentence boundaries and match the opening tag of each chunk to the previous chunk's closing emotion.
- **Pronunciation:** respell phonetically in the tagged text ("Nguyen" -> "Win"), or keep the spelling in the script and add an alias in `voice/pronunciation.json`, which the script substitutes before sending. ElevenLabs pronunciation dictionaries (alias and phoneme rules) work on some models only; check support for the model you use.

Format of `voice/narration.tagged.txt`:

```
# voice: <voice name> (<voice id>)  model: eleven_v3  stability: 0.5  seed: 4127
[B01]
[curious] One driver taps the brakes. [short pause] Watch the car... fifty places behind.
[B02]
[matter-of-fact] Nothing, at first. [slows down] Then the car behind brakes a little HARDER.
[pause 0.6s]
```

### Own-voice recording

Full procedure in `references/own-voice-recording.md`. Key numbers:
- Room: soft furnishings, mic 15-20 cm from mouth, 45 degrees off-axis to avoid plosives, pop filter.
- Levels: peaks between -18 and -12 dBFS, noise floor below -60 dBFS. Record 48 kHz / 24-bit WAV.
- Record 10 s of room tone at the start of every session (used by the de-noiser).
- Takes: slate each take by voice ("B07, take 2"), keep the best take per beat in `voice/takes/B07_t2.wav`, log in `voice/takes.md`.
- Cleanup chain (`scripts/clean_voice.py`): high-pass 80 Hz -> FFT de-noise (-25 dB floor) -> de-ess -> compressor 3:1 at -18 dB -> two-pass loudnorm to -16 LUFS / -2 dBTP -> 48 kHz.

### Timing via word alignment

`scripts/align_words.py` writes `voice/words.json` as `[{"w": "word", "s": 0.00, "e": 0.31, "beat": "B01"}]`.
- With faster-whisper or openai-whisper installed it uses real word timestamps, then maps them onto the script spelling (so captions keep the approved wording).
- Without them it detects speech segments with ffmpeg `silencedetect` and spreads words across segments by syllable count, preferring sentence breaks at silences. Accuracy is about +/-0.15 s per word: good for beat timing and SFX spotting, not for karaoke captions. Install faster-whisper for caption-grade timing.

## Quality checklist

- [ ] `voice/performance.md` has a row for every line; average intensity 2-3; no adjacent 5s.
- [ ] Voice sample (20-30 s) approved and the approval recorded with voice id, model id, settings, seed.
- [ ] No free TTS in the final file; scratch tracks deleted or clearly named `scratch-*.wav`.
- [ ] All names, acronyms and numbers pronounced correctly (listen to each once).
- [ ] No audible joins between chunks: tone, loudness and room sound match across beats.
- [ ] Own voice: peaks -18 to -12 dBFS at record; no clipping; no mouth clicks on must-land lines.
- [ ] `voice/voice.wav` is 48 kHz; stem loudness about -16 LUFS; true peak <= -2 dBTP.
- [ ] `voice/words.json` word count equals the script word count; spot-check of 5 words within 0.15 s.
- [ ] Runtime within +/-8% of the script estimate; no line sped up to fit.
- [ ] API key never printed, logged or committed.

## Common mistakes

- Tagging every sentence. The model over-acts and the voice wobbles between emotions.
- Mixing settings between chunks (stability, seed, voice) and getting a different-sounding narrator per beat.
- Asking the model for long silences with tags. Insert real silence instead.
- Directing the topic instead of the narrator ("[sad]" for a sad fact the narrator delivers calmly).
- Rendering the full script before a sample is approved.
- Speeding up audio to hit a runtime. Cut words instead (`retention-scriptwriting`).
- Own voice: recording too hot (peaks above -6 dBFS) then compressing the distortion.

## Troubleshooting

| Problem | Fix |
|---|---|
| A tag is read aloud ("bracket whispers") | The model does not support audio tags; use an expressive model or run with `--strip-tags`. |
| Voice drifts between beats | Same seed and settings for all chunks; switch stability to Natural/Robust; make chunks >= 250 chars; try `--stitch` if the model supports it. |
| Emotion too strong / theatrical | Remove every second tag; lower stability to Robust; replace `[excited]` with `[warmly]`. |
| Emotion too flat | Stability Creative for that beat only; add one non-verbal tag (`[exhales]`) before the key line; use an ellipsis before the reveal word. |
| Wrong pronunciation | Phonetic respelling in the tagged text, or an alias in `pronunciation.json`; audition with `--beats Bxx --out review/test.wav`, then re-run the full render (cached chunks are free). |
| Hallucinated words or repeated phrase | Re-render the beat with a different seed; shorten the chunk; avoid unusual punctuation runs. |
| Own voice: hiss after cleanup | Record fresh room tone; raise de-noise floor to -30 dB; check gain staging, not the plugin. |
| Own voice: harsh "s" sounds | Lower de-ess threshold; move mic 5 cm further or more off-axis. |
| words.json drifts late in the file | Fallback mode: lower `--silence-db` (e.g. -40) so more pauses are found, or align each beat's chunk from `voice/tts/` with `--offset <beat start>`, or install faster-whisper. |
| HTTP 401 from ElevenLabs | Key not set or wrong; set `ELEVENLABS_API_KEY` in the shell; never paste it in chat. |
| HTTP 429 / quota | Wait and re-run; cached chunks are not re-billed. |

## Works with

- Receives from: `retention-scriptwriting` (script with beat ids), `channel-niche-strategy` (narrator persona), `video-explainer` (voice choice in `brief.md`).
- Hands to: `storyboard-shot-planning` (words.json, beats.json), `sound-design-mix` (voice stem), `video-assembly-render` (captions from words.json), `kinetic-typography-style` (word-synced text), `video-quality-review` (sync and pronunciation checks).
- Niche presets come from `*-playbook` skills such as `math-channel-playbook` and `cinematic-documentary-playbook`.
