# ElevenLabs expressive direction

**Version warning.** ElevenLabs ships new models and changes tag behaviour often. Everything below reflects Eleven v3 (model id `eleven_v3` at the time of writing) and the newer expressive family that followed it. At production time:
1. Check the current text-to-speech docs and the models list (`GET https://api.elevenlabs.io/v1/models`, or `scripts/elevenlabs_tts.py --list-models`).
2. Confirm the model id, whether audio tags are supported, the per-request character limit, whether request stitching is supported, and whether pronunciation dictionaries apply.
3. Record the exact model id, voice id, settings and seed in `brief.md`. Re-check before re-rendering a project months later; a model update can change the voice.

## 1. How audio tags work

- A tag is a short English cue in square brackets: `[whispers]`, `[sighs]`, `[curious]`.
- It affects the words that follow until the next tag or a natural boundary (usually the sentence).
- Tags are performance hints, not commands. Results depend on the voice: a calm documentary voice will not shout convincingly. Choose a voice whose default range covers the emotions you need.
- Non-expressive models (older multilingual/turbo/flash models) read brackets aloud or ignore them. Use `--strip-tags` for those.

## 2. Tag vocabulary by function

Treat this as a tested-starting-point list. Verify any tag you have not used before with a 1-sentence render.

| Function | Tags | Use for |
|---|---|---|
| Emotion | `[curious]`, `[serious]`, `[excited]`, `[awe]`, `[amazed]`, `[sad]`, `[warmly]`, `[nervous]`, `[frustrated]`, `[hopeful]`, `[sarcastic]`, `[mischievously]`, `[thoughtful]` | The narrator's feeling on this line |
| Delivery | `[whispers]`, `[softly]`, `[quietly]`, `[deadpan]`, `[matter-of-fact]`, `[dramatically]`, `[flatly]`, `[playfully]`, `[confidently]`, `[reassuring]` | Tone and projection |
| Non-verbal | `[sighs]`, `[exhales]`, `[inhales deeply]`, `[laughs softly]`, `[chuckles]`, `[laughs]`, `[clears throat]`, `[gulps]`, `[hmm]` | Human texture; max one per 30 s |
| Pacing | `[pause]`, `[short pause]`, `[long pause]`, `[slows down]`, `[rushed]`, `[drawn out]`, `[hesitates]`, `[stammers]` | Rhythm inside a sentence |
| Avoid in narration | sound-effect tags (`[applause]`, `[gunshot]`), accent tags, character voices, `[shouts]`, `[crying]` | Unpredictable; music and SFX belong in the mix |

Combining: at most two tags in a row (`[thoughtful] [slows down]`). Put the emotional tag first, the pacing tag second.

## 3. Placement rules

1. Place a tag where the emotion **changes**, not at every sentence.
2. Place the tag immediately before the first word that carries the new emotion.
3. Average density: 1 tag per 1-2 sentences in explainers; 1 per 2-3 in documentaries (the voice should stay steady); 1 per sentence in Shorts.
4. Never put a tag at the very end of a chunk (it may be ignored or produce an odd sound).
5. Open each chunk with the emotion the previous chunk ended on, so joins match.

## 4. Punctuation and emphasis

| Device | Effect | Limit |
|---|---|---|
| `.` short sentences | Punch, finality | - |
| `...` ellipsis | Hesitation, weight, a held breath before a reveal | 1 per 2 sentences |
| `-` dash | Abrupt break, aside | 1 per sentence |
| `?` | Rising pitch | Only real questions |
| `!` | Energy; often overdone | Max 1 per minute in narration |
| CAPS on one word | Stress | 1 CAPS word per 3 sentences; never a whole phrase |
| Comma | Short breath | Use to control phrasing of long sentences |
| Line break | Usually no effect; do not rely on it | - |

Numbers: write them as you want them spoken ("twenty twenty-four" vs "two thousand twenty-four"; "3.5" -> "three point five"). Units: spell out ("kilometres per hour", not "km/h"). Symbols: spell out ("percent").

## 5. Voice selection

Pick by the job, then by timbre:
1. Shortlist 3 voices whose default sample is close to the persona (age, accent, pitch, energy). With the ElevenLabs MCP connector, use its list-voices tool; otherwise the Voice Library in the web app or `--list-voices`.
2. Render the same 2 lines (one calm, one emotional, about 300 characters total) with each at Natural stability.
3. Choose the voice that does **both** lines believably. A voice that only does calm will fail at the turn and payoff.
4. Record the voice id. Do not switch voice mid-project.

Voice design (generating a new voice from a text description) is allowed. Describe age, accent, pitch, texture, pace and recording character in plain words; save the result and record the id.

## 6. Settings

| Setting | v3 / expressive | Notes |
|---|---|---|
| Stability | 0.0 Creative / 0.5 Natural / 1.0 Robust | Natural for narration. Robust for long technical tutorials. Creative only for isolated dramatic beats. |
| Similarity boost | 0.75 default | Higher = closer to the original voice; too high can copy recording artefacts of a cloned voice. |
| Style | 0.0-0.3 if the model exposes it | Raises expressiveness on older models; on v3 the tags do this job. |
| Speaker boost | on | Slight clarity gain. |
| Seed | fixed integer per project | Same seed + same text + same settings gives closer (not identical) results. |
| Output | `pcm_44100` or `mp3_44100_192` | The script resamples to 48 kHz WAV. |

## 7. Chunking long scripts

- One request per beat; merge consecutive short beats until a request has >= 250 characters.
- Hard cap 2,400 characters per request (stay under the documented model limit, which you check per model).
- Split inside a beat only at sentence ends.
- Insert silences between chunks in post (default 0.35 s; `[pause Ns]` lines give exact values).
- Keep a manifest (`voice/tts/manifest.json`): chunk id, text hash, settings, request id, duration. The render script writes it.

## 8. Continuity and stitching

- Request stitching (sending the previous and next text, or previous request ids) helps prosody across chunks on models that support it. Check support for the model in use. The script passes `previous_text`/`next_text` only when `--stitch` is set.
- If stitching is unsupported: end chunks on complete sentences, keep the first tag of chunk N equal to the last emotion of chunk N-1, and keep chunks long enough that the voice settles.
- After assembly, listen to every join. If one beat sounds like a different take, re-render it with a different seed rather than tweaking settings for one chunk only.

## 9. Pronunciation

Order of preference:
1. **Phonetic respelling** directly in `narration.tagged.txt`: "Euler" -> "Oiler", "GIF" -> "jif" or "gif" as the creator prefers, "SQL" -> "sequel" or "S Q L".
2. **Alias dictionary** `voice/pronunciation.json`: `{"aliases": {"Nguyen": "Win", "LaTeX": "lay-tech"}, "case_sensitive": false}`. The render script substitutes whole words before sending, so the script stays clean for captions.
3. **ElevenLabs pronunciation dictionaries** (alias or phoneme rules, PLS format) uploaded to the account: model support varies; check before relying on them.

Acronyms: letters separated by spaces ("N A S A" vs "NASA" spoken as a word). Decide per acronym and keep it consistent.

## 10. Example: one beat, directed

Performance rows:

| Line | Intent | Emotion | Int. | Pace | Pauses | Emphasis |
|---|---|---|---|---|---|---|
| "Everyone blamed the weather." | inform | matter-of-fact | 2 | normal | after 0.3 | weather |
| "The weather was fine." | reveal | wry | 3 | slow | before 0.4 | fine |
| "What failed was a part that cost less than lunch." | reveal | serious | 4 | slow | before 0.6, after 1.0 | lunch |

Tagged text:

```
[B08]
[matter-of-fact] Everyone blamed the weather. [short pause] [wry] The weather was... fine.
[pause 0.6s]
[serious] [slows down] What failed was a part that cost less than LUNCH.
[pause 1.0s]
```
