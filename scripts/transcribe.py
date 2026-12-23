#!/usr/bin/env python3
"""Расшифровка на своём компьютере: записи из config.records → transcripts/<id>.json. Звук никуда не уходит.
    python scripts/transcribe.py            # всё новое (готовое пропускает, можно прервать и запустить снова)
    python scripts/transcribe.py --list     # только показать список записей и id
    python scripts/transcribe.py --only r003
Отдельные дорожки участников (Zoom): папка «название.tracks», внутри по файлу на человека, имя файла = имя человека."""
import argparse, hashlib, re, subprocess, sys, tarfile, time, urllib.request, datetime as dt
from pathlib import Path
from common import CACHE, config, fail, home, hms, jread, jwrite

EXT = {".mp3", ".m4a", ".wav", ".ogg", ".opus", ".flac", ".aac", ".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi", ".wma", ".aiff"}
SR = 16000
GH = "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
SEG = "sherpa-onnx-pyannote-segmentation-3-0"
EMB = "3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx"


def guess_date(p: Path):
    s = p.name
    for rx, o in ((r"(20\d\d)[-_.](\d\d)[-_.](\d\d)", (1, 2, 3)), (r"(\d\d)[-_.](\d\d)[-_.](20\d\d)", (3, 2, 1)), (r"(20\d\d)(\d\d)(\d\d)", (1, 2, 3))):
        m = re.search(rx, s)
        if m:
            try: return dt.date(*[int(m.group(i)) for i in o]).isoformat(), "имя файла"
            except ValueError: pass
    return dt.date.fromtimestamp(p.stat().st_mtime).isoformat(), "дата файла, проверьте"


def title(p: Path) -> str:
    """Название без даты: дата хранится отдельно."""
    s = p.stem.replace(".tracks", ""); t = re.sub(r"20\d\d[-_.]?\d\d[-_.]?\d\d|\d\d[-_.]\d\d[-_.]20\d\d", "", s).strip(" -_.,")
    return t or s


def manifest(h: Path, c: dict) -> list[dict]:
    root = h / Path(c["records"]).expanduser()
    if not root.exists(): fail(f"нет папки с записями: {root}")
    mf = h / "manifest.json"; M = jread(mf) if mf.exists() else []
    have = {m["key"] for m in M}; new = []
    for p in sorted(root.rglob("*")):
        if any(x.name.endswith(".tracks") for x in p.parents): continue
        tr = p.is_dir() and p.name.endswith(".tracks")
        if not tr and (not p.is_file() or p.suffix.lower() not in EXT or p.name.startswith(".")): continue
        size = sum(f.stat().st_size for f in p.iterdir() if f.is_file()) if tr else p.stat().st_size
        key = hashlib.sha1(f"{p.stem}|{size}".encode()).hexdigest()[:16]
        if key in have: continue
        d, how = guess_date(p); new.append(dict(key=key, file=p.relative_to(h).as_posix() if h in p.parents else str(p), title=title(p), date=d, date_from=how, tracks=tr))
    new.sort(key=lambda m: (m["date"], m["title"])); n = max([int(m["id"][1:]) for m in M] or [0])
    for m in new: n += 1; M.append({"id": f"r{n:03d}", **m})
    jwrite(mf, M); return M


def get(url: str, dst: Path):
    if dst.exists(): return dst
    dst.parent.mkdir(parents=True, exist_ok=True); print("скачиваю", dst.name, "…", flush=True)
    t = dst.with_name(dst.name + ".part"); urllib.request.urlretrieve(url, t); t.rename(dst); return dst


def wave(path):
    import numpy as np
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "pipe:1"], capture_output=True)
    if r.returncode: raise RuntimeError("ffmpeg не прочитал файл: " + r.stderr.decode(errors="replace")[-200:])
    b = r.stdout; return np.frombuffer(b[:len(b) - len(b) % 4], dtype=np.float32)


class Engine:
    def __init__(self, c):
        import onnx_asr
        t = c["transcribe"]; self.t = t
        asr = onnx_asr.load_model(t["model"], quantization=t["quantization"] or None, providers=["CPUExecutionProvider"])
        self.asr = asr.with_vad(onnx_asr.load_vad("silero", providers=["CPUExecutionProvider"]), max_speech_duration_s=20, min_silence_duration_ms=600)
        self.dia = self.ext = None

    def diar(self):
        if self.dia: return
        import sherpa_onnx as so
        seg = CACHE / SEG / "model.onnx"
        if not seg.exists():
            a = get(GH + f"speaker-segmentation-models/{SEG}.tar.bz2", CACHE / f"{SEG}.tar.bz2")
            with tarfile.open(a) as z: z.extractall(CACHE, filter="data")
        emb = str(get(GH + f"speaker-recongition-models/{EMB}", CACHE / EMB)); n = self.t["threads"]
        k = -1 if self.t["speakers"] == "auto" else int(self.t["speakers"])
        self.ext = so.SpeakerEmbeddingExtractor(so.SpeakerEmbeddingExtractorConfig(model=emb, num_threads=n))
        self.dia = so.OfflineSpeakerDiarization(so.OfflineSpeakerDiarizationConfig(
            segmentation=so.OfflineSpeakerSegmentationModelConfig(pyannote=so.OfflineSpeakerSegmentationPyannoteModelConfig(model=str(seg)), num_threads=n),
            embedding=so.SpeakerEmbeddingExtractorConfig(model=emb, num_threads=n),
            clustering=so.FastClusteringConfig(num_clusters=k, threshold=0.5), min_duration_on=0.3, min_duration_off=0.5))

    def voice(self, w, spans):
        """Отпечаток голоса: по самым длинным кускам человека, до 60 секунд."""
        import numpy as np
        s = self.ext.create_stream(); got = 0
        for a, b in sorted(spans, key=lambda x: x[0] - x[1]):
            s.accept_waveform(SR, w[int(a * SR):int(b * SR)]); got += b - a
            if got > 60: break
        s.input_finished(); v = np.array(self.ext.compute(s)); return [round(float(x), 5) for x in v / (np.linalg.norm(v) or 1)]

    def words(self, w, t0, spk):
        if len(w) < SR // 4: return []
        return [dict(t0=round(t0 + float(s.start), 2), t1=round(t0 + float(s.end), 2), spk=spk, text=s.text.strip()) for s in self.asr.recognize(w, sample_rate=SR) if s.text.strip()]

    def run(self, m):
        p = home() / m["file"]; segs = []; voices = {}
        if m["tracks"]:
            dur = 0
            for f in sorted(p.iterdir()):
                if f.suffix.lower() in EXT: w = wave(f); dur = max(dur, len(w) / SR); segs += self.words(w, 0, f.stem)
        else:
            w = wave(p); dur = len(w) / SR; spans = [[0.0, dur, None]]
            if str(self.t["speakers"]) not in ("0", "1"):
                self.diar(); spans = []
                for x in self.dia.process(w).sort_by_start_time():
                    if spans and spans[-1][2] == f"S{x.speaker}" and x.start - spans[-1][1] < 1: spans[-1][1] = max(spans[-1][1], x.end)
                    else: spans.append([x.start, x.end, f"S{x.speaker}"])
                for k in sorted({s[2] for s in spans}): voices[k] = self.voice(w, [(a, b) for a, b, q in spans if q == k])
            for a, b, k in spans: a0 = max(0, a - .2); segs += self.words(w[int(a0 * SR):int((b + .2) * SR)], a0, k or "S0")
        segs.sort(key=lambda s: s["t0"])
        for i, s in enumerate(segs): s["i"] = i
        return round(dur, 1), segs, voices


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only"); ap.add_argument("--list", action="store_true"); a = ap.parse_args()
    h = home(); c = config(h); M = manifest(h, c); bad = 0; eng = None
    if a.list:
        for m in M: print(m["id"], m["date"], f"({m['date_from']})", "готово" if (h / f"transcripts/{m['id']}.json").exists() else "ждёт", m["title"])
        return
    todo = [m for m in M if (not a.only or m["id"] == a.only) and not (h / f"transcripts/{m['id']}.json").exists()]
    print("записей", len(M), "к расшифровке", len(todo))
    for m in todo:
        try:
            t = time.time(); eng = eng or Engine(c); dur, segs, voices = eng.run(m)
            jwrite(h / f"transcripts/{m['id']}.json", dict(id=m["id"], kind="session", title=m["title"], date=m["date"], date_from=m["date_from"], source=m["file"], duration=dur,
                   model=c["transcribe"]["model"], voices=voices, segments=segs))
            print(f"{m['id']}: {hms(dur)} за {time.time() - t:.0f} с, реплик {len(segs)}, голосов {len(voices) or len({s['spk'] for s in segs})}", flush=True)
        except Exception as e: bad += 1; print(f"{m['id']}: НЕ ВЫШЛО — {e}", flush=True)
    sys.exit(1 if bad else 0)
if __name__ == "__main__": main()
