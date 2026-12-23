#!/usr/bin/env python3
"""Собирает базу kb/kb.sqlite из transcripts/, digests/ и тем. Источник правды — файлы: базу можно удалить и собрать заново.
    python scripts/build_db.py            # база и векторы (если стоит llama-server)
    python scripts/build_db.py --no-vec   # только поиск по словам"""
import os, sqlite3, sys
from common import REPO, config, home, jread
import embed

SCHEMA = """
CREATE TABLE records(id TEXT PRIMARY KEY, kind TEXT, title TEXT, date TEXT, source TEXT, duration REAL, summary TEXT);
CREATE TABLE segments(record TEXT, i INT, t0 REAL, date TEXT, msg TEXT, spk TEXT, text TEXT, PRIMARY KEY(record,i));
CREATE TABLE chunks(id TEXT PRIMARY KEY, record TEXT, i0 INT, i1 INT, t0 REAL, date TEXT, text TEXT);
CREATE TABLE chapters(id TEXT PRIMARY KEY, record TEXT, n INT, title TEXT, about TEXT, t0 REAL, date TEXT, themes TEXT);
CREATE TABLE items(id TEXT PRIMARY KEY, record TEXT, chapter TEXT, type TEXT, who TEXT, i0 INT, i1 INT, t0 REAL, date TEXT, star INT, text TEXT, themes TEXT);
CREATE TABLE tests(id TEXT PRIMARY KEY, record TEXT, chapter TEXT, person TEXT, i0 INT, i1 INT, t0 REAL, date TEXT, question TEXT, answer TEXT, comment TEXT, flags TEXT, themes TEXT);
CREATE TABLE themes(id TEXT PRIMARY KEY, parent TEXT, name TEXT, about TEXT);
CREATE TABLE docs(n INTEGER PRIMARY KEY, kind TEXT, ref TEXT, record TEXT, date TEXT, who TEXT, type TEXT, title TEXT, body TEXT, hash TEXT);
CREATE VIRTUAL TABLE docs_fts USING fts5(title, body, content='docs', content_rowid='n', tokenize="unicode61 remove_diacritics 2");
"""

def main():
    h = home(); c = config(h); out = h / "kb/kb.sqlite"; tmp = out.with_suffix(".tmp"); tmp.unlink(missing_ok=True); out.parent.mkdir(exist_ok=True)
    db = sqlite3.connect(tmp); db.executescript(SCHEMA); A = {}
    f = h / "taxonomy/assign.json"
    if f.exists(): A = jread(f)
    th = h / "taxonomy/themes.yaml"
    if th.exists():
        import yaml
        for t in yaml.safe_load(th.read_text(encoding="utf-8"))["themes"]:
            db.execute("INSERT INTO themes VALUES(?,?,?,?)", (str(t["id"]), None, t["name"], t.get("about", "")))
            for s in t.get("sub", []): db.execute("INSERT INTO themes VALUES(?,?,?,?)", (str(s["id"]), str(t["id"]), s["name"], s.get("about", "")))
    docs = []; doc = lambda *x: docs.append((*x, embed.key(f"{x[6]}\n{x[7]}")))
    for p in sorted((h / "transcripts").glob("*.json")):
        T = jread(p); i = T["id"]; S = T["segments"]; chat = T["kind"] == "chat"; dp = h / f"digests/{i}.json"; D = jread(dp) if dp.exists() else None
        at = lambda k: (S[k].get("t0"), S[k].get("date", T["date"])[:10])
        db.execute("INSERT INTO records VALUES(?,?,?,?,?,?,?)", (i, T["kind"], T["title"], T["date"], T.get("source"), T.get("duration"), D["summary"] if D else None))
        db.executemany("INSERT INTO segments VALUES(?,?,?,?,?,?,?)", [(i, s["i"], s.get("t0"), s.get("date"), s.get("msg"), s["spk"], s["text"]) for s in S])
        g = []; n = 0
        for k, s in enumerate(S):
            g.append(s); size = sum(len(x["text"]) for x in g)
            if size < 1200 and k + 1 < len(S): continue
            n += 1; t = "\n".join(f"{x['spk']}: {x['text']}" for x in g); t0, d = at(g[0]["i"]); cid = f"{i}-k{n:03d}"
            db.execute("INSERT INTO chunks VALUES(?,?,?,?,?,?,?)", (cid, i, g[0]["i"], g[-1]["i"], t0, d, t)); doc("запись дословно", cid, i, d, "", "", T["title"], t); g = [s] if k + 1 < len(S) else []
        if not D: continue
        tm = lambda q: " ".join(A.get(q, []))
        for n, ch in enumerate(D["chapters"], 1):
            first = min([x["seg"][0] for x in ch["items"]] + [t["seg"][0] for t in D["tests"] if t["chapter"] == ch["id"]]); t0, d = at(first)
            db.execute("INSERT INTO chapters VALUES(?,?,?,?,?,?,?,?)", (ch["id"], i, n, ch["title"], ch["about"], t0, d, tm(ch["id"])))
            doc("глава", ch["id"], i, d, "", "", ch["title"], ch["about"] + "\n" + "\n".join(x["text"] for x in ch["items"])[:3000])
            for x in ch["items"]:
                a, b = x["seg"]; t0, d = at(a); db.execute("INSERT INTO items VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (x["id"], i, ch["id"], x["type"], x["who"], a, b, t0, d, int(x["star"]), x["text"], tm(x["id"]) or tm(ch["id"])))
                doc("мысль", x["id"], i, d, x["who"], x["type"], ch["title"], x["text"])
        for t in D["tests"]:
            a, b = t["seg"]; t0, d = at(a); db.execute("INSERT INTO tests VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", (t["id"], i, t["chapter"], t["person"], a, b, t0, d, t["question"], t["answer"], t["comment"], " ".join(t["flags"]), tm(t["id"]) or tm(t["chapter"])))
            doc("тест", t["id"], i, d, c["specialist"], "ТЕСТ", t["question"], f"{t['answer']}\n{t['comment']}")
    db.executemany("INSERT INTO docs(kind,ref,record,date,who,type,title,body,hash) VALUES(?,?,?,?,?,?,?,?,?)", docs)
    db.execute("INSERT INTO docs_fts(docs_fts) VALUES('rebuild')"); db.commit()
    q = lambda t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0]; print("записей", q("records"), "глав", q("chapters"), "мыслей", q("items"), "тестов", q("tests"), "дословных кусков", q("chunks"))
    db.close(); os.replace(tmp, out)
    if "--no-vec" not in sys.argv: embed.sync(h, c)
    print(f'Подключить к Claude (один раз): claude mcp add --transport stdio --scope user --env SLOVO_HOME="{h}" slovo -- "{sys.executable}" "{REPO / "scripts/mcp_server.py"}"')
main()
