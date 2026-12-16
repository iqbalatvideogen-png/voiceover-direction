#!/usr/bin/env python3
"""Clean a narration recording with ffmpeg and normalise it as a voice stem.

Chain: highpass 80 Hz -> afftdn de-noise -> deesser -> acompressor 3:1 @ -18 dB -> two-pass loudnorm
(-16 LUFS, -2 dBTP by default) -> 48 kHz 24-bit mono WAV.

--analyze only reports peak level, noise floor and loudness so you can check recording levels
(peaks should sit between -18 and -12 dBFS; noise floor below -60 dBFS).
--light skips de-noise and de-ess (for TTS output that only needs level matching).
--learn-room-tone samples the noise profile from the first 0.5 s (start every take with room tone).

Examples:
  python3 clean_voice.py raw/take.wav --analyze
  python3 clean_voice.py raw/take.wav voice/voice.wav
  python3 clean_voice.py voice/voice_raw.wav voice/voice.wav --light
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def analyze(path):
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af",
             "astats=metadata=0:reset=0,ebur128=peak=true", "-f", "null", "-"])
    err = r.stderr
    peak = re.findall(r"Peak level dB:\s*(-?[\d.inf]+)", err)
    floor = re.findall(r"Noise floor dB:\s*(-?[\d.inf]+)", err)
    integ = re.findall(r"I:\s*(-?[\d.]+) LUFS", err)
    tp = re.findall(r"Peak:\s*(-?[\d.]+) dBFS", err)
    def last(x):
        try:
            return float(x[-1])
        except (IndexError, ValueError):
            return None
    info = {"peak_dbfs": last(peak), "noise_floor_dbfs": last(floor),
            "integrated_lufs": last(integ), "true_peak_dbtp": last(tp)}
    notes = []
    p, nf = info["peak_dbfs"], info["noise_floor_dbfs"]
    if p is not None:
        if p > -6:
            notes.append("peaks above -6 dBFS: risk of clipping; lower gain")
        elif p > -12:
            notes.append("peaks a little hot (> -12 dBFS); fine if no clipping")
        elif p < -24:
            notes.append("peaks below -24 dBFS: too quiet; raise gain (noise will rise after normalising)")
        else:
            notes.append("peak level OK (-24..-12 dBFS)")
    if nf is not None and nf > -50:
        notes.append("noise floor above -50 dBFS: treat the room or move closer to the mic")
    info["notes"] = notes
    return info


def loudnorm_measure(path, pre, target, tp):
    af = (pre + "," if pre else "") + f"loudnorm=I={target}:TP={tp}:LRA=11:print_format=json"
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", af, "-f", "null", "-"])
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr, re.S)
    if not m:
        sys.exit("loudnorm measurement failed:\n" + r.stderr[-800:])
    return json.loads(m.group(0))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", type=Path)
    ap.add_argument("output", type=Path, nargs="?")
    ap.add_argument("--analyze", action="store_true", help="report levels only")
    ap.add_argument("--light", action="store_true", help="skip de-noise and de-ess")
    ap.add_argument("--highpass", type=float, default=80.0)
    ap.add_argument("--noise-floor", type=float, default=-25.0, help="afftdn noise floor dB (-20..-40)")
    ap.add_argument("--learn-room-tone", action="store_true", help="learn noise from the first 0.5 s")
    ap.add_argument("--deess", type=float, default=0.5, help="deesser intensity 0..1")
    ap.add_argument("--ratio", type=float, default=3.0)
    ap.add_argument("--threshold-db", type=float, default=-18.0)
    ap.add_argument("--target-lufs", type=float, default=-16.0)
    ap.add_argument("--true-peak", type=float, default=-2.0)
    a = ap.parse_args()
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg not found")

    if a.analyze or not a.output:
        print(json.dumps(analyze(a.input), indent=2))
        return

    chain = [f"highpass=f={a.highpass:g}"]
    if not a.light:
        if a.learn_room_tone:
            chain.append("asendcmd=c='0.0 afftdn sn start; 0.5 afftdn sn stop'")
        chain.append(f"afftdn=nf={a.noise_floor:g}:tn=1")
        chain.append(f"deesser=i={a.deess:g}:m=0.5:f=0.5")
    thr = 10 ** (a.threshold_db / 20)
    chain.append(f"acompressor=threshold={thr:.4f}:ratio={a.ratio:g}:attack=5:release=80:makeup=1")
    pre = ",".join(chain)
    m = loudnorm_measure(a.input, pre, a.target_lufs, a.true_peak)
    ln = (f"loudnorm=I={a.target_lufs}:TP={a.true_peak}:LRA=11:measured_I={m['input_i']}:"
          f"measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:"
          f"offset={m['target_offset']}:linear=true")
    a.output.parent.mkdir(parents=True, exist_ok=True)
    r = run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-i", str(a.input), "-af", pre + "," + ln,
             "-ac", "1", "-ar", "48000", "-c:a", "pcm_s24le", str(a.output)])
    if r.returncode:
        sys.exit(r.stderr[-800:])
    before, after = analyze(a.input), analyze(a.output)
    after.pop("notes", None)  # recording-level advice applies to raw takes only
    li = after.get("integrated_lufs")
    after["stem_loudness_ok"] = li is not None and abs(li - a.target_lufs) <= 1.5
    print(json.dumps({"input": before, "output": after, "chain": pre}, indent=2))


if __name__ == "__main__":
    main()
