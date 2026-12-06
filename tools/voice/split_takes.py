#!/usr/bin/env python3
"""split_takes.py - 10文ずつ録った音声を、1文ずつの WAV に切り分ける(自分の声のモデル用)。

    python3 tools/voice/split_takes.py <録音フォルダ> <出力フォルダ>
    python3 tools/voice/split_takes.py rec/ out/ --min-silence 0.9 --threshold -40

<録音フォルダ> には emotion_01.(wav|m4a|mp3|flac) 〜 emotion_10.* を置く(録音シートのファイル名)。
ブロック nn は文 (nn-1)*10+1 〜 nn*10 にあたる。各ブロックを「長めの無音」で区切り、ちょうど10個に
分かれたときだけ、EMOTION100_001.wav〜 の名前で書き出す。10個にならないブロックは書き出さず、
何個に分かれたかを表示する(読み間違い・間が短すぎ・雑音などを疑い、そのブロックを録り直す)。

書き出す WAV は 44.1kHz・モノラル・16bit。前後の無音を0.15秒残して削り、音量をそろえる(-20 LUFS 前後)。
録音は個人の声のデータなので、公開リポジトリにはコミットしない(.gitignore で除外している)。
"""
import os, re, subprocess, sys

SENTENCES_PER_BLOCK = 10
EXTS = (".wav", ".m4a", ".mp3", ".flac", ".ogg", ".webm")

def silences(path, threshold_db, min_silence):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-af",
                        f"silencedetect=noise={threshold_db}dB:d={min_silence}", "-f", "null", "-"],
                       capture_output=True, text=True)
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    dur = float(re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr).groups()[2]) + \
          60 * float(re.search(r"Duration: (\d+):(\d+):", r.stderr).group(2)) + \
          3600 * float(re.search(r"Duration: (\d+):", r.stderr).group(1))
    return list(zip(starts, ends + [dur] * (len(starts) - len(ends)))), dur

def speech_spans(sil, dur, pad=0.15):
    spans, cur = [], 0.0
    for s, e in sil:
        if s - cur > 0.25:                       # ignore tiny blips
            spans.append((max(0.0, cur - pad), min(dur, s + pad)))
        cur = e
    if dur - cur > 0.25:
        spans.append((max(0.0, cur - pad), dur))
    return spans

def cut(src, start, end, dst):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{start:.3f}", "-to", f"{end:.3f}", "-i", src,
                    "-af", "loudnorm=I=-20:TP=-2:LRA=11", "-ar", "44100", "-ac", "1", "-sample_fmt", "s16", dst],
                   check=True)

def main():
    a = sys.argv[1:]
    thr = float(a[a.index("--threshold") + 1]) if "--threshold" in a else -40.0
    gap = float(a[a.index("--min-silence") + 1]) if "--min-silence" in a else 0.9
    paths = [x for x in a if not x.startswith("--") and not re.match(r"^-?[\d.]+$", x)]
    if len(paths) != 2: print(__doc__); sys.exit(1)
    src_dir, out_dir = paths
    os.makedirs(out_dir, exist_ok=True)
    ok, bad = 0, []
    for b in range(1, 11):
        cands = [os.path.join(src_dir, f"emotion_{b:02d}{e}") for e in EXTS]
        src = next((p for p in cands if os.path.exists(p)), None)
        if not src:
            bad.append(f"emotion_{b:02d}: ファイルがない"); continue
        sil, dur = silences(src, thr, gap)
        spans = speech_spans(sil, dur)
        if len(spans) != SENTENCES_PER_BLOCK:
            bad.append(f"emotion_{b:02d}: {len(spans)}個に分かれた(10個のはず) → 録り直しか、--min-silence を調整")
            continue
        for k, (s, e) in enumerate(spans):
            n = (b - 1) * SENTENCES_PER_BLOCK + k + 1
            cut(src, s, e, os.path.join(out_dir, f"EMOTION100_{n:03d}.wav"))
        ok += 1
        print(f"emotion_{b:02d}: OK ({dur:.1f}秒 → 10文)")
    print(f"\n{ok}/10 ブロックを書き出しました → {out_dir}")
    for m in bad: print("  要確認:", m)

if __name__ == "__main__":
    main()
