#!/usr/bin/env python3
"""Имена вместо S0, S1. Назовите людей в одной записи — в остальных скрипт узнает их по голосу.
    python scripts/speakers.py show r001                 # кто сколько говорит и по три реплики каждого
    python scripts/speakers.py name r001 S0=Анна S1=Борис
    python scripts/speakers.py auto                      # подписать остальные записи по голосу"""
import sys, collections
from common import config, fail, home, jread, jwrite

def main():
    if len(sys.argv) < 2: fail(__doc__)
    h = home(); T = h / "transcripts"; ref = h / "voices.json"; R = jread(ref) if ref.exists() else {}; cmd = sys.argv[1]
    if cmd == "show":
        d = jread(T / f"{sys.argv[2]}.json"); n = collections.Counter()
        for s in d["segments"]: n[s["spk"]] += len(s["text"].split())
        for k, v in n.most_common():
            print(f"{k}: {v} слов"); [print("   ", s["text"][:160]) for s in sorted((s for s in d["segments"] if s["spk"] == k), key=lambda s: -len(s["text"]))[:3]]
    elif cmd == "name":
        p = T / f"{sys.argv[2]}.json"; d = jread(p); N = dict(x.split("=", 1) for x in sys.argv[3:])
        for s in d["segments"]: s["spk"] = N.get(s["spk"], s["spk"])
        for k, v in list(d.get("voices", {}).items()):
            if k in N: R.setdefault(N[k], []).append(v); d["voices"][N[k]] = d["voices"].pop(k)
        jwrite(p, d); jwrite(ref, R, None); print("подписано:", ", ".join(f"{a} → {b}" for a, b in N.items()))
    elif cmd == "auto":
        thr = config(h)["transcribe"]["voice_match"]
        for p in sorted(T.glob("*.json")):
            d = jread(p); V = {k: v for k, v in d.get("voices", {}).items() if k[:1] == "S" and k[1:].isdigit()}
            if not V or not R: continue
            score = sorted(((max(sum(a * b for a, b in zip(v, r)) for r in rs), k, n) for k, v in V.items() for n, rs in R.items()), reverse=True); N = {}
            for q, k, n in score:
                if q >= thr and k not in N and n not in N.values(): N[k] = n
            for s in d["segments"]: s["spk"] = N.get(s["spk"], s["spk"])
            for k, n in N.items(): d["voices"][n] = d["voices"].pop(k)
            if N: jwrite(p, d)
            print(d["id"], ", ".join(f"{k} → {n}" for k, n in N.items()) or "никого не узнал", "| остались без имени: " + ", ".join(sorted(set(V) - set(N))) if set(V) - set(N) else "")
    else: fail(__doc__)
main()
