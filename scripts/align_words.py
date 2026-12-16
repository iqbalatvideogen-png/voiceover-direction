#!/usr/bin/env python3
"""Word timings for narration: voice.wav + script -> voice/words.json [{"w","s","e","beat"}].

Engines (--engine auto tries them in this order):
  faster-whisper  word_timestamps=True, then mapped onto the script spelling (captions keep approved wording)
  whisper         openai-whisper, same mapping
  fallback        ffmpeg silencedetect -> speech segments; script words spread across segments by
                  syllable estimate, preferring sentence/comma breaks at silences (about +/-0.15 s per word)

The script can be script/script.md (beat paragraphs "[B01] Title" + text), voice/narration.tagged.txt
([B01] lines + tagged text) or plain text. Audio tags, [pause Ns], comments and headings are ignored.
Whisper models are downloaded by those libraries on first use (network needed once).

Examples:
  python3 align_words.py voice/voice.wav --script script/script.md --out voice/words.json --beats-out voice/beats.json
  python3 align_words.py voice/voice.wav --script script/script.md --out voice/words.json --engine fallback
"""
import argparse
import difflib
import json
import re
import subprocess
import sys
from pathlib import Path

BEAT_RE = re.compile(r"^\s*\[(B\d{2,3}[a-z]?)\]\s*(.*)$")
TAG_RE = re.compile(r"\[[^\]\[]{1,40}\]")
PUNCT_END = re.compile(r"[.!?]['\"]?$")
PUNCT_MID = re.compile(r"[,;:—-]['\"]?$")


# ------------------------------------------------------------ script
def script_words(path):
    """Return [(word, beat)] in spoken order."""
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    has_beats = any(BEAT_RE.match(l) for l in lines)
    out, beat, active = [], "B00", not has_beats
    text = "\n".join(lines)
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    for line in text.splitlines():
        m = BEAT_RE.match(line)
        if m:
            beat, active = m.group(1), True
            rest = m.group(2).strip()
            # "[B01] Hook" in script.md is a title; in tagged text the line holds only the id
            continue
        if line.lstrip().startswith("#"):
            if line.startswith("## ") and has_beats:
                active = False
            continue
        if not active:
            continue
        clean = TAG_RE.sub(" ", line)
        clean = re.sub(r"[*_`>|]", " ", clean)
        for tok in clean.split():
            if re.search(r"[A-Za-z0-9]", tok):
                out.append((tok, beat))
    return out


def norm(w):
    return re.sub(r"[^a-z0-9]", "", w.lower())


def syllables(word):
    w = norm(word)
    if not w:
        return 1
    if w.isdigit():
        return max(1, int(len(w) * 1.6))
    groups = re.findall(r"[aeiouy]+", w)
    n = len(groups)
    if w.endswith("e") and n > 1 and not w.endswith(("le", "ee")):
        n -= 1
    return max(1, n)


# ------------------------------------------------------------ audio helpers
def duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def speech_segments(path, noise_db, min_sil):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af",
                        f"silencedetect=noise={noise_db}dB:d={min_sil}", "-f", "null", "-"],
                       capture_output=True, text=True)
    total = duration(path)
    sil, start = [], None
    for line in r.stderr.splitlines():
        m = re.search(r"silence_start: (-?[\d.]+)", line)
        if m:
            start = max(0.0, float(m.group(1)))
        m = re.search(r"silence_end: ([\d.]+)", line)
        if m and start is not None:
            sil.append((start, float(m.group(1))))
            start = None
    if start is not None:
        sil.append((start, total))
    segs, t = [], 0.0
    for a, b in sil:
        if a - t > 0.05:
            segs.append([t, a])
        t = b
    if total - t > 0.05:
        segs.append([t, total])
    return [s for s in segs if s[1] - s[0] >= 0.06]


# ------------------------------------------------------------ fallback aligner
def fallback_align(words, segs):
    if not segs:
        raise SystemExit("no speech detected; check --silence-db")
    weights = [syllables(w) + 0.3 for w, _ in words]
    # never more segments than words: merge across the smallest gaps
    while len(segs) > len(words):
        gaps = [segs[i + 1][0] - segs[i][1] for i in range(len(segs) - 1)]
        i = gaps.index(min(gaps))
        segs[i:i + 2] = [[segs[i][0], segs[i + 1][1]]]
    D = sum(b - a for a, b in segs)
    W = sum(weights)
    cw = [0.0]
    for x in weights:
        cw.append(cw[-1] + x)
    splits, prev, acc = [0], 0, 0.0
    for j in range(len(segs) - 1):
        acc += segs[j][1] - segs[j][0]
        target = W * acc / D
        seg_w = W * (segs[j][1] - segs[j][0]) / D
        remaining_segs = len(segs) - 1 - j
        best, best_score = None, 1e9
        for k in range(prev + 1, len(words) - remaining_segs + 1):
            dev = abs(cw[k] - target) / max(seg_w, 1e-6)
            if dev > 0.6 and best is not None:
                if cw[k] > target:
                    break
                continue
            w = words[k - 1][0]
            bonus = 0.45 if PUNCT_END.search(w) else (0.25 if PUNCT_MID.search(w) else 0.0)
            score = dev - bonus
            if score < best_score:
                best, best_score = k, score
        if best is None:
            best = prev + 1
        splits.append(best)
        prev = best
    splits.append(len(words))
    out = []
    for j, (a, b) in enumerate(segs):
        i0, i1 = splits[j], splits[j + 1]
        ws = weights[i0:i1]
        tot = sum(ws) or 1.0
        t = a
        for i, x in zip(range(i0, i1), ws):
            d = (b - a) * x / tot
            out.append({"w": words[i][0], "s": round(t, 3), "e": round(t + d, 3), "beat": words[i][1]})
            t += d
    return out


# ------------------------------------------------------------ whisper engines
def whisper_words(path, engine, model, language, device):
    if engine == "faster-whisper":
        from faster_whisper import WhisperModel
        m = WhisperModel(model, device=device, compute_type="int8" if device == "cpu" else "float16")
        segs, _ = m.transcribe(str(path), word_timestamps=True, language=language, vad_filter=False)
        return [(w.word.strip(), float(w.start), float(w.end)) for s in segs for w in (s.words or [])]
    import whisper
    m = whisper.load_model(model, device=device)
    r = m.transcribe(str(path), word_timestamps=True, language=language)
    return [(w["word"].strip(), float(w["start"]), float(w["end"])) for s in r["segments"] for w in s.get("words", [])]


def map_to_script(words, heard):
    """Map transcript timings onto script tokens; interpolate words the recogniser missed."""
    a = [norm(w) for w, _ in words]
    b = [norm(w) for w, _, _ in heard]
    times = [None] * len(words)
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            _, s, e = heard[blk.b + k]
            times[blk.a + k] = (s, e)
    end_audio = heard[-1][2] if heard else 0.0
    i = 0
    while i < len(words):
        if times[i] is not None:
            i += 1
            continue
        j = i
        while j < len(words) and times[j] is None:
            j += 1
        left = times[i - 1][1] if i > 0 else (heard[0][1] if heard else 0.0)
        right = times[j][0] if j < len(words) else end_audio
        if right <= left:
            right = left + 0.08 * (j - i)
        ws = [syllables(words[k][0]) + 0.3 for k in range(i, j)]
        tot, t = sum(ws), left
        for k, x in zip(range(i, j), ws):
            d = (right - left) * x / tot
            times[k] = (t, t + d)
            t += d
        i = j
    return [{"w": w, "s": round(s, 3), "e": round(e, 3), "beat": bt} for (w, bt), (s, e) in zip(words, times)]


# ------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("audio", type=Path)
    ap.add_argument("--script", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("voice/words.json"))
    ap.add_argument("--beats-out", type=Path, help="optional beats.json with start/end per beat")
    ap.add_argument("--engine", choices=["auto", "faster-whisper", "whisper", "fallback"], default="auto")
    ap.add_argument("--model", default="base", help="whisper model size (tiny/base/small/medium/large-v3)")
    ap.add_argument("--language", default=None)
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--silence-db", type=float, default=-35.0, help="fallback: silence threshold (dBFS)")
    ap.add_argument("--min-silence", type=float, default=0.18, help="fallback: shortest silence that splits (s)")
    ap.add_argument("--offset", type=float, default=0.0, help="add this many seconds to every timing")
    a = ap.parse_args()

    words = script_words(a.script)
    if not words:
        sys.exit("no words found in script")
    order = ["faster-whisper", "whisper", "fallback"] if a.engine == "auto" else [a.engine]
    result, used = None, None
    for eng in order:
        if eng == "fallback":
            result = fallback_align(words, speech_segments(a.audio, a.silence_db, a.min_silence))
            used = eng
            break
        try:
            heard = whisper_words(a.audio, eng, a.model, a.language, a.device)
            if not heard:
                raise RuntimeError("no words recognised")
            result, used = map_to_script(words, heard), eng
            break
        except ImportError:
            continue
        except Exception as e:  # model download failure, decode error...
            print(f"[align] {eng} failed: {e}; trying next engine", file=sys.stderr)
    for w in result:
        w["s"] = round(w["s"] + a.offset, 3)
        w["e"] = round(w["e"] + a.offset, 3)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, indent=1))
    beats = {}
    for w in result:
        b = beats.setdefault(w["beat"], {"beat": w["beat"], "start": w["s"], "end": w["e"], "words": 0})
        b["end"] = w["e"]
        b["words"] += 1
    if a.beats_out:
        a.beats_out.parent.mkdir(parents=True, exist_ok=True)
        a.beats_out.write_text(json.dumps(list(beats.values()), indent=1))
    acc = "word-accurate" if used != "fallback" else "approx +/-0.15 s per word (install faster-whisper for caption-grade timing)"
    print(f"engine={used} words={len(result)} beats={len(beats)} span={result[0]['s']:.2f}-{result[-1]['e']:.2f}s; {acc}")
    print(f"wrote {a.out}" + (f" and {a.beats_out}" if a.beats_out else ""))


if __name__ == "__main__":
    main()
