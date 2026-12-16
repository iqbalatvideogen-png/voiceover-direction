# Own-voice recording guide

For creators who narrate their own videos. Beginners can follow this top to bottom in one session of about 60-90 minutes for a 10-minute script.

## 1. Gear (minimum that works)

| Item | Minimum | Better |
|---|---|---|
| Mic | Dynamic USB mic, or a phone voice-memo app in a quiet closet | XLR dynamic or small-diaphragm condenser + USB interface |
| Pop filter | Foam windscreen or a sock over the mic | Mesh pop filter |
| Headphones | Any closed-back | Closed-back studio headphones |
| Software | Audacity, Reaper, GarageBand, or any DAW that records 48 kHz WAV | Same |

Dynamic mics reject room sound better; prefer them in untreated rooms.

## 2. Room

- Record in the smallest, softest room you have: a wardrobe full of clothes beats a bare office.
- Clap test: clap once. If you hear a ring or echo, add blankets, cushions or a mattress behind and beside you.
- Turn off fans, fridges if audible, notifications. Close windows.
- Face into the soft side of the room (the mic picks up what is in front of you and the wall behind you).

## 3. Mic position

- 15-20 cm from mouth (a spread hand from thumb to little finger).
- 45 degrees off-axis (aim the mic at the corner of your mouth) to avoid plosive pops on "p" and "b".
- Keep the distance constant. Mark your chair position with tape.

## 4. Levels

- Sample rate 48 kHz, 24-bit, mono WAV.
- Set gain so your loudest line (the payoff, at intensity 5) peaks between **-12 and -18 dBFS**. Normal lines will sit around -20 to -24 dBFS.
- Noise floor (room silent, you not speaking) should read below **-60 dBFS**. Above -50 dBFS, fix the room first.
- Never let a peak hit 0 dBFS. Clipping cannot be repaired.

Quick level check: record the payoff line, then run `python3 scripts/clean_voice.py take.wav --analyze` which prints peak and noise floor.

## 5. Session routine

1. Drink water (room temperature). Avoid dairy and coffee 1 hour before. A green apple slice reduces mouth clicks.
2. Warm up 3 minutes: lip trills, humming up and down, read one paragraph aloud at double speed.
3. Record **10 s of room tone** (silence, same position). The cleanup script uses it.
4. Record beat by beat from `voice/recording-script.md`. Slate each take aloud: "B07, take 2".
5. For must-land lines (marked with a star), record three takes: as written, one intensity up, one down.
6. If you stumble, pause 2 s and restart the sentence. Do not stop the recording; cut later.
7. Take a 5-minute break every 20 minutes. Voice tone changes with fatigue; re-record the first beat at the end if it sounds different.

## 6. Performance marks (used in the recording script)

| Mark | Meaning |
|---|---|
| `/` | short breath, 0.3 s |
| `//` | full pause, 0.6-1.0 s |
| `^word` | stress this word |
| `>` ... `<` | speed up through this span |
| `<` ... `>` | slow down through this span |
| `(smile)` | audible smile |
| `(down)` | drop pitch at the end, finality |
| `(up)` | keep pitch up, more to come |
| `*` | must-land line, record 3 takes |
| `[3]` | intensity 1-5 |

## 7. Take management

- Folder: `voice/takes/` with files named `B07_t2.wav`.
- Log `voice/takes.md`: beat | take | keep? | note ("t2 best energy, t3 cleaner ending").
- Pick one take per beat, then assemble in order with 0.3-0.6 s gaps (or as the performance table says).
- Use room tone, not digital silence, to fill gaps in own-voice edits.
- Pickups (re-recording one line later): use the same room, position, gain and time of day; record the sentence before and after too, so it blends.

## 8. Cleanup chain

`scripts/clean_voice.py input.wav voice/voice.wav [--noise-floor -25] [--deess 0.5]` runs ffmpeg:

1. `highpass=f=80` removes rumble and handling noise.
2. `afftdn=nf=-25` FFT de-noise; better with a room tone sample (the script learns the noise profile from the first 0.5 s if `--learn-room-tone` is set and the file starts with room tone).
3. `deesser` tames harsh "s" sounds.
4. `acompressor` threshold -18 dB, ratio 3:1, attack 5 ms, release 80 ms, makeup to taste.
5. Two-pass `loudnorm` to -16 LUFS integrated, -2 dBTP (the voice stem; the final mix is mastered to -14 LUFS by `sound-design-mix`).
6. Resample to 48 kHz, 24-bit.

Order matters: de-noise before compression, otherwise the compressor lifts the noise.

## 9. Timing

After assembly, run `scripts/align_words.py` for `voice/words.json`. If faster-whisper is installed, timings are word-accurate. Do not time-stretch speech to fit visuals; let the edit follow the voice.
