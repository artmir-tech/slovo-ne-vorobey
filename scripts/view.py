#!/usr/bin/env python3
"""Готовит расшифровку к чтению моделью: номера реплик, время, имена, части до 60 тыс. знаков.
    python scripts/view.py r001      → work/read/r001.1.txt, r001.2.txt …"""
import sys
from common import config, fail, home, hms, jread
def main():
    if len(sys.argv) < 2: fail("укажите id: python scripts/view.py r001")
    h = home(); c = config(h); size = int(sys.argv[2]) if len(sys.argv) > 2 else 60000
    d = jread(h / f"transcripts/{sys.argv[1]}.json"); chat = d["kind"] == "chat"; out = []; day = who = None
    for s in d["segments"]:
        if chat and s["date"][:10] != day: day = s["date"][:10]; who = None; out.append(f"== {day}")
        t = s["date"][11:16] if chat else hms(s["t0"]); out.append(f"[{s['i']}|{t}] " + (f"{s['spk']}: " if s["spk"] != who else "") + s["text"]); who = s["spk"]
    parts = [[]]; n = 0
    for l in out:
        if n + len(l) > size and parts[-1]: parts.append([]); n = 0
        parts[-1].append(l); n += len(l) + 1
    w = h / "work/read"; w.mkdir(parents=True, exist_ok=True); [f.unlink() for f in w.glob(f"{d['id']}.*.txt")]
    print(f"{d['id']} · {d['title']} · {d['date']} · специалист: {c['specialist']} · реплик {len(d['segments'])}")
    for k, p in enumerate(parts, 1): f = w / f"{d['id']}.{k}.txt"; f.write_text("\n".join(p) + "\n", encoding="utf-8"); print(f)
main()
