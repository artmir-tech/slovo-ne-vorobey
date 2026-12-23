#!/usr/bin/env python3
"""Поиск по базе: слова и смысл вместе.
    python scripts/search.py "страх потерять деньги" [--kind тест] [--who Имя] [--year 2025] [--k 10]"""
import argparse, re, sqlite3
import embed
from common import config, hms, home

_V = {}

def vectors(h):
    """Векторы держим в памяти, пока файл не изменился: для связи с Claude это экономит секунды на каждом вопросе."""
    p = h / "kb/vectors.sqlite"; k = (str(p), p.stat().st_mtime)
    if _V.get("k") != k: _V.update(k=k, v=dict(embed.store(h).execute("SELECT hash,vec FROM v")))
    return _V["v"]

def connect(h):
    p = h / "kb/kb.sqlite"
    if not p.exists(): raise SystemExit("базы ещё нет: python scripts/build_db.py")
    c = sqlite3.connect(f"file:{p}?mode=ro", uri=True, check_same_thread=False); c.row_factory = sqlite3.Row; return c

def note_name(r):
    """Имя заметки о записи в vault: одно и то же для заметок, тем и отчётов."""
    t = re.sub(r'[\\/:*?"<>|#^\[\]]+', " ", r["title"]).strip()[:90]
    return f"{r['date']} {t} {r['id']}"

def search(h, c, q, k=10, kind=None, who=None, year=None, record=None):
    """Два списка — по словам (FTS5) и по смыслу (векторы) — складываются по местам. У длинного вопроса вес слов меньше: в нём много случайных."""
    db = connect(h); w = [x for x in re.findall(r"[а-яёa-z0-9]{3,}", q.lower())]; score = {}
    cond = " AND ".join(f"{a}" for a, b in (("d.kind=?", kind), ("d.who=?", who), ("substr(d.date,1,4)=?", year and str(year)), ("d.record=?", record)) if b) or "1"; par = [b for b in (kind, who, year and str(year), record) if b]
    if w:
        m = " OR ".join(f'"{x[:max(4, len(x) - 2)] if len(x) > 4 else x}"*' for x in w); lw = 1.0 if len(w) <= 4 else .5
        for n, r in enumerate(db.execute(f"SELECT d.n FROM docs_fts f JOIN docs d ON d.n=f.rowid WHERE docs_fts MATCH ? AND {cond} ORDER BY bm25(docs_fts,2.0,1.0) LIMIT 200", [m, *par])): score[r[0]] = lw / (30 + n)
    if embed.ready(c) and (h / "kb/vectors.sqlite").exists():
        import numpy as np
        V = vectors(h); R = [(r["n"], V[r["hash"]]) for r in db.execute(f"SELECT d.n,d.hash FROM docs d WHERE {cond}", par) if r["hash"] in V]
        if R:
            X = np.frombuffer(b"".join(v for _, v in R), dtype="f4").reshape(len(R), -1); s = X @ np.frombuffer(embed.vec([q], c)[0].tobytes(), dtype="f4")
            for n, j in enumerate(np.argsort(-s)[:200]): score[R[j][0]] = score.get(R[j][0], 0) + 1 / (30 + n)
    out = []
    for n in sorted(score, key=score.get, reverse=True)[:k]:
        r = dict(db.execute("SELECT * FROM docs WHERE n=?", (n,)).fetchone()); t = db.execute({"мысль": "SELECT t0 FROM items WHERE id=?", "тест": "SELECT t0 FROM tests WHERE id=?", "глава": "SELECT t0 FROM chapters WHERE id=?"}.get(r["kind"], "SELECT t0 FROM chunks WHERE id=?"), (r["ref"],)).fetchone()
        r.pop("hash"); r.pop("n"); r["time"] = hms(t[0]) if t and t[0] is not None else ""; out.append(r)
    return out

if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument("q"); a.add_argument("--k", type=int, default=10); a.add_argument("--kind"); a.add_argument("--who"); a.add_argument("--year"); x = a.parse_args(); h = home()
    for r in search(h, config(h), x.q, x.k, x.kind, x.who, x.year): print(f"[{r['ref']}] {r['date']} {r['time']} {r['kind']} {r['type']} {r['who']} · {r['title']}\n    {r['body'][:220].replace(chr(10), ' / ')}")
