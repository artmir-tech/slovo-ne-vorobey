#!/usr/bin/env python3
"""Те же материалы заметками для Obsidian: vault/ (Записи, Темы, Тесты). Папка собирается заново — свои заметки держите в vault/Мои.
    python scripts/build_vault.py"""
import re, shutil
import search as S
from common import hms, home
def main():
    h = home(); db = S.connect(h); V = h / "vault"; q = lambda s, *a: [dict(r) for r in db.execute(s, a)]
    safe = lambda s: re.sub(r'[\\/:*?"<>|#^\[\]]+', " ", s).strip()[:90]
    for d in ("Записи", "Темы", "Тесты"): shutil.rmtree(V / d, ignore_errors=True); (V / d).mkdir(parents=True)
    (V / "Мои").mkdir(exist_ok=True); T = {t["id"]: t for t in q("SELECT * FROM themes ORDER BY id")}; tn = lambda i: f"{i} {safe(T[i]['name'])}"
    R = {r["id"]: r | {"note": S.note_name(r)} for r in q("SELECT * FROM records ORDER BY date")}
    at = lambda x: hms(x["t0"]) if x["t0"] is not None else x["date"]
    for i, r in R.items():
        o = [f"---\ndate: {r['date']}\nid: {i}\nkind: {r['kind']}\n---", f"# {r['title']}", r["summary"] or "_ещё не разобрано_"]
        for c in q("SELECT * FROM chapters WHERE record=? ORDER BY n", i):
            o.append(f"\n## {c['title']}\n{c['about']}" + "".join(f"\n[[{tn(t)}]]" for t in c["themes"].split() if t in T))
            o += [f"- {'★ ' if x['star'] else ''}**{x['type']}** · {x['who']} · `{at(x)}` {x['text']}" for x in q("SELECT * FROM items WHERE chapter=? ORDER BY rowid", c["id"])]
            o += [f"- **ТЕСТ** · {x['person']} · `{at(x)}` {x['question']} → **{x['answer']}** {x['comment']}" for x in q("SELECT * FROM tests WHERE chapter=? ORDER BY rowid", c["id"])]
        (V / "Записи" / f"{r['note']}.md").write_text("\n".join(o) + "\n", encoding="utf-8")
    for t in T.values():
        X = [x for x in q("SELECT * FROM items ORDER BY date,rowid") if t["id"] in x["themes"].split()]; o = [f"# {t['name']}", t["about"] or ""] + [f"- [[{tn(s['id'])}]]" for s in T.values() if s["parent"] == t["id"]] + ([f"\n[[{tn(t['parent'])}]]"] if t["parent"] else [])
        (V / "Темы" / f"{tn(t['id'])}.md").write_text("\n".join(o + [f"- {'★ ' if x['star'] else ''}{x['text']} — [[{R[x['record']]['note']}]]" for x in X]) + "\n", encoding="utf-8")
    (V / "Тесты" / "Все тесты.md").write_text("# Все тесты\n" + "\n".join(f"- {x['date']} · {x['person']} · {x['question']} → **{x['answer']}** — [[{R[x['record']]['note']}]]" for x in q("SELECT * FROM tests ORDER BY date")) + "\n", encoding="utf-8")
    F = {p.stem for p in V.rglob("*.md")}; bad = {l for p in V.rglob("*.md") if "Мои" not in p.parts for l in re.findall(r"\[\[([^\]|]+)", p.read_text(encoding="utf-8")) if l not in F}
    print("заметок", len(F), "битых ссылок", len(bad), *list(bad)[:5])
main()
