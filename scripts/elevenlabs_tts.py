#!/usr/bin/env python3
"""Render voice/narration.tagged.txt with ElevenLabs expressive TTS, beat by beat.

- Reads [Bxx] beats, keeps audio tags like [curious] for expressive models (strips them otherwise),
  turns '[pause 1.2s]' lines into exact digital silence, applies a pronunciation alias file.
- One request per beat, merging short beats to >= --min-chars and splitting long ones at sentence ends.
- Caches chunks by content hash (re-runs only pay for changed text), writes a manifest,
  concatenates everything to a 48 kHz mono WAV with ffmpeg.
- --sample renders only the first ~25 s for the approval gate.

The API key is read ONLY from the ELEVENLABS_API_KEY environment variable. Never paste keys into chat.
Model ids and tag support change: check current ElevenLabs docs (or --list-models) before production.

Examples:
  python3 elevenlabs_tts.py --text voice/narration.tagged.txt --voice-id VOICE_ID --sample --out review/voice-sample.wav
  python3 elevenlabs_tts.py --text voice/narration.tagged.txt --voice-id VOICE_ID --out voice/voice.wav
  python3 elevenlabs_tts.py --text voice/narration.tagged.txt --voice-id X --dry-run      # plan only, no key needed
  python3 elevenlabs_tts.py --text voice/narration.tagged.txt --voice-id X --mock         # offline test tones
"""
import argparse
import hashlib
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import wave
from pathlib import Path

API = "https://api.elevenlabs.io/v1"
BEAT_RE = re.compile(r"^\s*\[(B\d{2,3}[a-z]?)\]\s*$")
PAUSE_RE = re.compile(r"^\s*\[pause\s+([\d.]+)\s*s\]\s*$", re.I)
INLINE_PAUSE_RE = re.compile(r"\[pause\s+([\d.]+)\s*s\]", re.I)
TAG_RE = re.compile(r"\[[^\]\[]{1,40}\]")
SENT_RE = re.compile(r"(?<=[.!?])\s+")
EXPRESSIVE_HINTS = ("v3", "v4", "expressive")


# ---------------------------------------------------------------- parsing
def parse_tagged(path):
    """Return list of items: {"beat": id, "kind": "text"|"pause", "text"/"sec"}."""
    items, beat = [], "B00"
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        line = re.sub(r"<!--.*?-->", "", raw).rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = BEAT_RE.match(line)
        if m:
            beat = m.group(1)
            continue
        m = PAUSE_RE.match(line)
        if m:
            items.append({"beat": beat, "kind": "pause", "sec": float(m.group(1))})
            continue
        # inline [pause Ns] splits a line into text / pause / text
        pos = 0
        for pm in INLINE_PAUSE_RE.finditer(line):
            seg = line[pos:pm.start()].strip()
            if seg:
                items.append({"beat": beat, "kind": "text", "text": seg})
            items.append({"beat": beat, "kind": "pause", "sec": float(pm.group(1))})
            pos = pm.end()
        seg = line[pos:].strip()
        if seg:
            items.append({"beat": beat, "kind": "text", "text": seg})
    return items


def apply_aliases(text, alias_file):
    if not alias_file:
        return text
    data = json.loads(Path(alias_file).read_text(encoding="utf-8"))
    flags = 0 if data.get("case_sensitive") else re.I
    for src, dst in sorted(data.get("aliases", {}).items(), key=lambda kv: -len(kv[0])):
        text = re.sub(r"(?<![\w])" + re.escape(src) + r"(?![\w])", dst, text, flags=flags)
    return text


def spoken_words(text):
    return len(re.findall(r"[A-Za-z0-9']+", TAG_RE.sub(" ", text)))


def build_chunks(items, min_chars, max_chars, beat_gap):
    """Group text into requests. Each chunk: {id, beats, text, pause_after}."""
    # 1) per beat segments separated by explicit pauses
    segs = []  # {"beats":[..], "text":str, "pause_after":float}
    for it in items:
        if it["kind"] == "pause":
            if segs:
                segs[-1]["pause_after"] += it["sec"]
            else:
                segs.append({"beats": [it["beat"]], "text": "", "pause_after": it["sec"]})
            continue
        if segs and segs[-1]["beats"][-1] == it["beat"] and segs[-1]["pause_after"] == 0 and segs[-1]["text"]:
            segs[-1]["text"] += " " + it["text"]
        else:
            if segs and segs[-1]["beats"][-1] != it["beat"]:
                segs[-1]["pause_after"] = max(segs[-1]["pause_after"], beat_gap)
            segs.append({"beats": [it["beat"]], "text": it["text"], "pause_after": 0.0})
    # 2) merge short segments forward (only across zero/short gaps keeps prosody; pauses are kept)
    merged = []
    for s in segs:
        # never merge across an explicit pause longer than the beat gap: exact silences stay exact
        if (merged and len(merged[-1]["text"]) < min_chars and merged[-1]["text"]
                and merged[-1]["pause_after"] <= beat_gap + 1e-6
                and len(merged[-1]["text"]) + len(s["text"]) <= max_chars and s["text"]):
            prev = merged[-1]
            prev["text"] = prev["text"] + " " + s["text"]
            prev["beats"] += [b for b in s["beats"] if b not in prev["beats"]]
            prev["pause_after"] = s["pause_after"]
        else:
            merged.append(dict(s))
    # 3) split long segments at sentence ends
    out = []
    for s in merged:
        if len(s["text"]) <= max_chars:
            out.append(s)
            continue
        parts, cur = [], ""
        for sent in SENT_RE.split(s["text"]):
            if cur and len(cur) + 1 + len(sent) > max_chars:
                parts.append(cur)
                cur = sent
            else:
                cur = (cur + " " + sent).strip()
        if cur:
            parts.append(cur)
        for k, p in enumerate(parts):
            out.append({"beats": s["beats"], "text": p,
                        "pause_after": s["pause_after"] if k == len(parts) - 1 else 0.15})
    for i, c in enumerate(out):
        c["id"] = f"{i + 1:03d}_{c['beats'][0]}" + (f"-{c['beats'][-1]}" if len(c["beats"]) > 1 else "")
    return out


def take_sample(chunks, sample_sec, wpm=150.0):
    """Keep chunks until ~sample_sec of speech; cut the last chunk at a sentence end."""
    out, t = [], 0.0
    for c in chunks:
        dur = spoken_words(c["text"]) / wpm * 60
        if t + dur <= sample_sec + 3:
            out.append(c)
            t += dur + c["pause_after"]
            if t >= sample_sec - 3:
                break
            continue
        keep = ""
        for sent in SENT_RE.split(c["text"]):
            cand = (keep + " " + sent).strip()
            if t + spoken_words(cand) / wpm * 60 > sample_sec + 3 and keep:
                break
            keep = cand
        out.append(dict(c, text=keep, pause_after=0.0, id=c["id"] + "s"))
        break
    return out


# ---------------------------------------------------------------- audio helpers
def need_ffmpeg():
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg not found on PATH; install ffmpeg first.")


def write_pcm_wav(path, pcm_bytes, rate):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm_bytes)


def mock_audio(path, text, wpm, rate=44100):
    """Offline stand-in: one short tone per word with gaps, so timing tools can be tested."""
    n_words = max(1, spoken_words(text))
    word_s = 60.0 / wpm
    frames = bytearray()
    for i in range(n_words):
        on = int(rate * word_s * 0.72)
        off = int(rate * word_s * 0.28)
        f = 180 + (i % 5) * 25
        for k in range(on):
            env = min(1.0, k / 400, (on - k) / 400)
            frames += struct.pack("<h", int(9000 * env * math.sin(2 * math.pi * f * k / rate)))
        frames += b"\x00\x00" * off
    write_pcm_wav(path, bytes(frames), rate)


def duration_of(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def concat(parts, out_path, rate=48000):
    """parts: list of (file or None, silence_sec). Writes 48 kHz mono 24-bit WAV."""
    need_ffmpeg()
    tmp = Path(tempfile.mkdtemp(prefix="el_concat_"))
    norm = []
    for i, (f, sil) in enumerate(parts):
        if f:
            p = tmp / f"p{i:04d}.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(f), "-ac", "1", "-ar", str(rate),
                            "-c:a", "pcm_s24le", str(p)], check=True)
            norm.append(p)
        if sil and sil > 0:
            p = tmp / f"s{i:04d}.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                            f"anullsrc=r={rate}:cl=mono", "-t", f"{sil:.3f}", "-c:a", "pcm_s24le", str(p)], check=True)
            norm.append(p)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in norm))
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c:a", "pcm_s24le", "-ar", str(rate), str(out_path)], check=True)
    shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- API
def api_key():
    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not key:
        sys.exit("ELEVENLABS_API_KEY is not set. Set it in your shell environment "
                 "(export ELEVENLABS_API_KEY=...). Do not paste API keys into chat or commit them.")
    return key


def http_json(url, key):
    req = urllib.request.Request(url, headers={"xi-api-key": key, "accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode())


def tts_http(key, voice_id, body, output_format):
    url = f"{API}/text-to-speech/{voice_id}?output_format={output_format}"
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"xi-api-key": key, "content-type": "application/json",
                                          "accept": "audio/*"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return r.read(), r.headers.get("request-id")
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:400]
        sys.exit(f"ElevenLabs HTTP {e.code}: {detail}")


def tts_sdk(key, voice_id, body, output_format):
    from elevenlabs import VoiceSettings
    from elevenlabs.client import ElevenLabs
    client = ElevenLabs(api_key=key)
    vs = body.get("voice_settings", {})
    kw = dict(text=body["text"], model_id=body["model_id"], output_format=output_format,
              voice_settings=VoiceSettings(**vs))
    for k in ("seed", "previous_text", "next_text", "language_code"):
        if k in body:
            kw[k] = body[k]
    audio = b"".join(client.text_to_speech.convert(voice_id, **kw))
    return audio, None


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--text", type=Path, help="voice/narration.tagged.txt")
    ap.add_argument("--voice-id", help="ElevenLabs voice id (from the voice library / list-voices, never guessed)")
    ap.add_argument("--model-id", default="eleven_v3", help="model id; verify against current docs (default eleven_v3)")
    ap.add_argument("--out", type=Path, default=Path("voice/voice.wav"), help="final 48 kHz WAV")
    ap.add_argument("--chunk-dir", type=Path, help="per-chunk audio folder (default: <out dir>/tts)")
    ap.add_argument("--stability", type=float, default=0.5, help="v3: 0.0 Creative, 0.5 Natural, 1.0 Robust")
    ap.add_argument("--similarity", type=float, default=0.75)
    ap.add_argument("--style", type=float, default=None, help="style exaggeration (models that expose it)")
    ap.add_argument("--speaker-boost", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--seed", type=int, default=4127)
    ap.add_argument("--language-code", default=None)
    ap.add_argument("--format", choices=["wav", "mp3"], default="wav", help="chunk format (wav uses pcm_44100)")
    ap.add_argument("--aliases", type=Path, help="pronunciation.json alias file")
    ap.add_argument("--min-chars", type=int, default=250)
    ap.add_argument("--max-chars", type=int, default=2400)
    ap.add_argument("--beat-gap", type=float, default=0.35, help="silence between beats (s)")
    ap.add_argument("--beats", help="only render these beats, e.g. B03,B07, to a separate --out file for auditioning pickups")
    ap.add_argument("--sample", action="store_true", help="render only the first ~25 s for approval")
    ap.add_argument("--sample-sec", type=float, default=25.0)
    ap.add_argument("--strip-tags", choices=["auto", "yes", "no"], default="auto",
                    help="remove [tags] before sending (auto: strip unless the model id looks expressive)")
    ap.add_argument("--stitch", action="store_true", help="send previous_text/next_text (only if model supports it)")
    ap.add_argument("--backend", choices=["http", "sdk"], default="http")
    ap.add_argument("--force", action="store_true", help="ignore cache and re-render")
    ap.add_argument("--dry-run", action="store_true", help="print the chunk plan; no network, no key")
    ap.add_argument("--mock", action="store_true", help="offline test: synthesize placeholder tones instead of calling the API")
    ap.add_argument("--list-models", action="store_true", help="list models available to your key")
    ap.add_argument("--list-voices", action="store_true", help="list voices available to your key")
    a = ap.parse_args()

    if a.list_models or a.list_voices:
        key = api_key()
        if a.list_models:
            for m in http_json(f"{API}/models", key):
                print(f"{m.get('model_id'):<32} tts={m.get('can_do_text_to_speech')} "
                      f"max_chars={m.get('max_characters_request_free_user') or ''} {m.get('name')}")
        if a.list_voices:
            for v in http_json(f"{API}/voices", key).get("voices", []):
                labels = ", ".join(f"{k}={val}" for k, val in (v.get("labels") or {}).items())
                print(f"{v.get('voice_id')}  {v.get('name'):<24} {labels}")
        return
    if not a.text or not a.voice_id:
        ap.error("--text and --voice-id are required (unless --list-models/--list-voices)")

    expressive = any(h in a.model_id.lower() for h in EXPRESSIVE_HINTS)
    strip = a.strip_tags == "yes" or (a.strip_tags == "auto" and not expressive)

    items = parse_tagged(a.text)
    if a.beats:
        wanted = {b.strip() for b in a.beats.split(",")}
        items = [i for i in items if i["beat"] in wanted]
    chunks = build_chunks(items, a.min_chars, a.max_chars, a.beat_gap)
    if a.sample:
        chunks = take_sample(chunks, a.sample_sec)
    for c in chunks:
        t = apply_aliases(c["text"], a.aliases)
        if strip:
            t = re.sub(r"\s{2,}", " ", TAG_RE.sub(" ", t)).strip()
        c["send"] = t

    settings = {"stability": a.stability, "similarity_boost": a.similarity, "use_speaker_boost": a.speaker_boost}
    if a.style is not None:
        settings["style"] = a.style
    out_fmt = "pcm_44100" if a.format == "wav" else "mp3_44100_192"
    chunk_dir = a.chunk_dir or (a.out.parent / "tts")

    est = sum(spoken_words(c["send"]) for c in chunks) / 150 * 60 + sum(c["pause_after"] for c in chunks)
    print(f"model={a.model_id} voice={a.voice_id} tags={'stripped' if strip else 'kept'} "
          f"chunks={len(chunks)} chars={sum(len(c['send']) for c in chunks)} est~{est:.0f}s"
          + (" [SAMPLE]" if a.sample else ""))
    for c in chunks:
        print(f"  {c['id']:<14} {len(c['send']):>5} ch  +{c['pause_after']:.2f}s  {c['send'][:70]}")
    if a.dry_run:
        return

    key = None if a.mock else api_key()
    chunk_dir.mkdir(parents=True, exist_ok=True)
    man_path = chunk_dir / "manifest.json"
    manifest = json.loads(man_path.read_text()) if man_path.exists() else {}
    parts = []
    for idx, c in enumerate(chunks):
        body = {"text": c["send"], "model_id": a.model_id, "voice_settings": settings, "seed": a.seed}
        if a.language_code:
            body["language_code"] = a.language_code
        if a.stitch:
            if idx > 0:
                body["previous_text"] = chunks[idx - 1]["send"]
            if idx < len(chunks) - 1:
                body["next_text"] = chunks[idx + 1]["send"]
        h = hashlib.sha256(json.dumps([body, a.voice_id, out_fmt, a.mock], sort_keys=True).encode()).hexdigest()[:16]
        ext = "wav" if a.format == "wav" else "mp3"
        f = chunk_dir / f"{c['id']}_{h}.{ext}"
        if f.exists() and not a.force:
            print(f"  cached  {f.name}")
        else:
            if a.mock:
                mock_audio(f, c["send"], wpm=150)
                rid = "mock"
            else:
                fn = tts_sdk if a.backend == "sdk" else tts_http
                audio, rid = fn(key, a.voice_id, body, out_fmt)
                if a.format == "wav":
                    write_pcm_wav(f, audio, 44100)
                else:
                    f.write_bytes(audio)
            manifest[c["id"]] = {"file": f.name, "hash": h, "beats": c["beats"], "text": c["send"],
                                 "request_id": rid, "model_id": a.model_id, "voice_id": a.voice_id,
                                 "settings": settings, "seed": a.seed}
            print(f"  wrote   {f.name}")
        manifest.setdefault(c["id"], {})["duration"] = round(duration_of(f), 3)
        parts.append((f, c["pause_after"]))
    man_path.write_text(json.dumps(manifest, indent=2))
    concat(parts, a.out)
    print(f"done: {a.out} ({duration_of(a.out):.1f}s). Listen before approving; manifest: {man_path}")


if __name__ == "__main__":
    main()
