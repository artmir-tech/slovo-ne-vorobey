#!/usr/bin/env python3
"""Переписка → окна в том же виде, что и расшифровки. Карты, телефоны, почта и пароли прячутся сразу: модель их не увидит.
    python scripts/chat_import.py ~/Downloads/ChatExport_2026-01-10          # Telegram Desktop: «Экспорт истории чата» → JSON
    python scripts/chat_import.py ~/Downloads/_chat.txt                      # WhatsApp: экспорт без медиа
    … --voice   расшифровать голосовые Telegram на этом компьютере (экспорт должен быть с голосовыми)"""
import argparse, hashlib, re
from pathlib import Path
from common import config, fail, home, jread, jwrite, mask

def telegram(f, voice, h, c):
    d = jread(f); out = []; eng = None; vc = h / "work/voice"
    for m in d.get("messages", []):
        if m.get("type") != "message": continue
        t = m.get("text") or ""; t = t if isinstance(t, str) else "".join(x if isinstance(x, str) else x.get("text", "") for x in t)
        if m.get("media_type") in ("voice_message", "video_message"):
            p = f.parent / str(m.get("file", "")); k = vc / f"{m['id']}.txt"
            if k.exists(): v = k.read_text(encoding="utf-8")
            elif voice and p.is_file():
                from transcribe import Engine, wave
                eng = eng or Engine(c); v = " ".join(s["text"] for s in eng.words(wave(p), 0, "")); vc.mkdir(parents=True, exist_ok=True); k.write_text(v, encoding="utf-8")
            else: v = "[голосовое не расшифровано]"
            t = f"🎤 {v} {t}".strip()
        elif m.get("photo"): t = f"[фото] {t}".strip()
        elif m.get("file") and not t: t = f"[файл] {Path(str(m.get('file_name') or m['file'])).name}"
        if t: out.append((str(m["id"]), m["date"], m.get("from") or "?", t))
    return d.get("name") or f.parent.name, out

def whatsapp(f):
    rx = re.compile(r"^\u200e?\[?(\d\d)[./](\d\d)[./](\d{2,4}),? (\d\d:\d\d)(?::\d\d)?\]?(?: -)? ([^:]{1,60}): (.*)$"); out = []
    for l in f.read_text(encoding="utf-8").split("\n"):
        m = rx.match(l)
        if m: y = m[3] if len(m[3]) == 4 else "20" + m[3]; out.append(["", f"{y}-{m[2]}-{m[1]}T{m[4]}:00", m[5], m[6]])
        elif out and l.strip(): out[-1][3] += "\n" + l
    for r in out: r[0] = hashlib.sha1("|".join(r[1:]).encode()).hexdigest()[:10]   # своего номера у сообщения нет
    return f.stem, out

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("path"); ap.add_argument("--voice", action="store_true"); a = ap.parse_args()
    h = home(); c = config(h); p = Path(a.path).expanduser(); f = p / "result.json" if p.is_dir() else p
    if not f.exists(): fail(f"нет файла {f}")
    name, M = telegram(f, a.voice, h, c) if f.suffix == ".json" else whatsapp(f)
    if not M: fail("не нашёл сообщений: проверьте, что экспорт в JSON (Telegram) или .txt (WhatsApp)")
    old = {str(x["msg"]) for q in (h / "transcripts").glob("w*.json") for d in [jread(q)] if d.get("chat") == name for x in d["segments"]}; total = len(M); M = [m for m in M if m[0] not in old]
    if not M: print(f"новых сообщений нет: все {total} уже в базе"); return
    W = [[]]; size = 0; hid = []
    for k, (i, d, w, t) in enumerate(M):
        t, x = mask(re.sub(r"\n{2,}", "\n", t).strip()); hid += [(i, y) for y in x]; W[-1].append((i, d, w, t)); size += len(t) + 12
        nxt = M[k + 1][1][:10] if k + 1 < len(M) else None
        if nxt and (size >= c["chat"]["max_chars"] or (size >= c["chat"]["target_chars"] and nxt != d[:10])): W.append([]); size = 0
    n = max([int(q.stem[1:]) for q in (h / "transcripts").glob("w*.json")] or [0])
    for g in W:
        n += 1; seg = [dict(i=k, msg=i, date=d, spk=w, text=t) for k, (i, d, w, t) in enumerate(g)]
        jwrite(h / f"transcripts/w{n:03d}.json", dict(id=f"w{n:03d}", kind="chat", chat=name, title="переписка с {} по {}, {}".format(*(".".join(x[1][:10].split("-")[::-1]) for x in (g[0], g[-1])), name), date=g[0][1][:10], source=f"{f.parent.name}/{f.name}", segments=seg))
    print(f"сообщений {total}, новых {len(M)}, окон {len(W)}, люди: {', '.join(sorted({m[2] for m in M}))}")
    if hid: print(f"\nСпрятано личных данных: {len(hid)}. В самом чате они лежат открыто — пароли смените:"); [print(f"  сообщение {i}: {y}") for i, y in hid]
main()
