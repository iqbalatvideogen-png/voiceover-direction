# Voiceover Direction (ElevenLabs v3/v4 or Your Own Voice)

> Line-by-line emotional performance direction; ElevenLabs expressive audio-tag narration or a recording script for the creator's own voice; sample-first.

Part of the **[AI Video Production Skills](https://github.com/iqbalatvideogen-png/AI-Video-Production-Skills)** library (Writing, voice and audio). Version 1.2.0.

Directs narration line by line, then produces it one of two ways: the creator's own recorded voice (recording script with performance marks, mic and level setup, take management, ffmpeg cleanup chain) or ElevenLabs expressive TTS (Eleven v3 or newer expressive models) with detailed audio-tag emotion direction such as [curious], [whispers], [sighs], [excited], chunked by beat for a consistent tone. Writes voice/performance.md, voice/narration.tagged.txt, voice/voice.wav and voice/words.json (word timings via Whisper or a silence-based fallback). Always renders a 20-30 s sample for approval first. Use when the user says "voiceover", "narration", "record my voice", "ElevenLabs", "AI voice", "TTS", "make the voice more emotional", "audio tags", "voice direction", "it sounds robotic", "pronunciation", "re-record line", or "word timings".

## Install

Claude Code (personal skills folder):

```bash
git clone https://github.com/iqbalatvideogen-png/voiceover-direction.git ~/.claude/skills/voiceover-direction
```

Project-only install: clone into `<your-project>/.claude/skills/voiceover-direction` instead.

Claude.ai / Claude Desktop: download this repo as a ZIP and upload it under Settings → Capabilities → Skills.

Check: start Claude Code and ask *"What skills do you have for video?"*. `voiceover-direction` should be listed.

## Use

Just describe what you want; Claude loads the skill when the request matches. You can also name it:

```text
Use the voiceover-direction skill to ...
```

For the full idea-to-video pipeline, also install `video-explainer`, which routes between all skills in the library.

## What's inside

```text
SKILL.md
VERSION
examples/
  glacier-science-story.md
references/
  elevenlabs-direction.md
  genre-presets.md
  own-voice-recording.md
scripts/
  align_words.py
  clean_voice.py
  elevenlabs_tts.py
templates/
  narration.tagged.txt
  performance.md
  pronunciation.json
  recording-script.md
```

## Requirements

See the *Inputs* and *Workflow* sections of [SKILL.md](SKILL.md). Typical tools: Python 3.10+, Node 18+, FFmpeg, Playwright (Chromium) for code-rendered styles. Narration uses your own recorded voice or ElevenLabs (API key in the `ELEVENLABS_API_KEY` environment variable, never in chat).

## Credits

Original skill. Technique research drew on the MIT-licensed [DoorlessAI explainer-video](https://github.com/doorlessai/explainer-video) and [stickman-video-director](https://github.com/doorlessai/stickman-video-director) projects; no code or text was copied from them.

## License

MIT. See [LICENSE](LICENSE).
