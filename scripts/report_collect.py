#!/usr/bin/env python3
"""Весь материал базы по теме отчёта. Что искать — в reports/<папка>/topic.json (формат в references/report.md).
    python scripts/report_collect.py rost                  # material.txt — читать целиком, material.json — всё найденное
    python scripts/report_collect.py --show r001-m003 …    # источник полностью и реплики вокруг него
Если рядом уже есть report.json, новое помечается «+»: так отчёт обновляют, когда записей прибавилось."""
import argparse, json, re
import embed, search as S
from common import config, fail, hms, home, jread, jwrite
import tests_table as TT

def table(h, c):
    """Строки собственной таблицы человека, где есть ответ."""
    p = TT.src(h, c)
    return [dict(id=f"row{r}", kind="таблица", test=v, point=" / ".join(x for x in a if x)) for r, v, a, ok in TT.rows(TT.load(p, c)[1], c) if ok] if p else []

def similarity(h, c, db, queries):
    """Насколько мысль близка к фразам темы. Без модели — пусто: тогда остаются слова и подтемы."""
    if not (queries and embed.ready(c) and (h / "kb/vectors.sqlite").exists()): return {}
    import numpy as np
    V = S.vectors(h); R = [(r["ref"], V[r["hash"]]) for r in db.execute("SELECT ref,hash FROM docs WHERE kind IN ('мысль','тест')") if r["hash"] in V]
    X = np.frombuffer(b"".join(v for _, v in R), dtype="f4").reshape(len(R), -1); Q = np.array([list(v) for v in embed.vec(queries, c)], dtype="f4")
    return dict(zip([r for r, _ in R], map(float, (X @ Q.T).max(1))))

def show(h, ids):
    db = S.connect(h)
    for i in ids:
        x = db.execute("SELECT * FROM items WHERE id=?", (i,)).fetchone() or db.execute("SELECT * FROM tests WHERE id=?", (i,)).fetchone()
        if not x: print(i, "— нет в базе"); continue
        x = dict(x); print(f"\n== {i} · {x['date']} · {x.get('type', 'ТЕСТ')} · {x.get('who') or x['person']}\n{x.get('text') or x['question'] + ' → ' + x['answer'] + chr(10) + x['comment']}\n-- в записи:")
        for s in db.execute("SELECT * FROM segments WHERE record=? AND i BETWEEN ? AND ? ORDER BY i", (x["record"], x["i0"] - 4, x["i1"] + 4)): print(f"[{s['i']}] {s['spk']}: {s['text']}")

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument("slug", nargs="?"); ap.add_argument("--items", type=int, default=260); ap.add_argument("--tests", type=int, default=130); ap.add_argument("--show", nargs="+"); a = ap.parse_args(); h = home(); c = config(h)
    if a.show: return show(h, a.show)
    P = h / "reports" / (a.slug or "?"); f = P / "topic.json"
    if not f.exists(): fail(f"нет {f}: сначала опишите тему, формат в references/report.md")
    T = jread(f); rx = re.compile("|".join(T["words"]), re.I); about = re.compile("|".join(T["about"]), re.I) if T.get("about") else None; sub = set(T.get("subthemes", [])); db = S.connect(h); sp = c["specialist"]; sim = similarity(h, c, db, T.get("queries", [])); I = []; Q = []
    head = {r["id"]: r["title"] for r in db.execute("SELECT id,title FROM chapters")}; own = lambda r: any(t == s or t.startswith(s + ".") for t in r["themes"].split() for s in sub)
    for r in map(dict, db.execute("SELECT * FROM items")):
        w = len(rx.findall(r["text"])); hw = bool(rx.search(head[r["chapter"]])); near = sim.get(r["id"], 0)
        if w or hw or own(r) or near > .5:
            I.append(r | dict(word=bool(w), head=head[r["chapter"]], score=min(w, 3) * .12 + .1 * hw + .14 * r["star"] + near + .12 * own(r) + .05 * (r["who"] == sp) + .08 * (r["type"] in ("СЧИТЫВАНИЕ", "ДИАГНОЗ", "СОВЕТ", "ЗАДАЧА", "ОПРЕДЕЛЕНИЕ")) - .12 * bool(about and not about.search(r["text"] + " " + head[r["chapter"]]))))
    for r in map(dict, db.execute("SELECT * FROM tests")):
        w = 2 * len(rx.findall(r["question"] + " " + r["answer"])) + len(rx.findall(r["comment"])); near = sim.get(r["id"], 0)
        if w or own(r) or near > .52: Q.append(r | dict(word=bool(w), score=min(w, 4) * .1 + near + .12 * own(r)))
    M = [x for x in table(h, c) if rx.search(x["test"] + " " + x["point"])]; by = lambda L: sorted(L, key=lambda x: -x["score"])
    if not I and not Q: fail("ничего не нашлось: проверьте words, queries и subthemes в topic.json")
    rest = by([x for x in I if not x["word"]])[:T.get("extra", 60)]; pick = by([x for x in I if x["word"]])[:max(0, a.items - len(rest))] + rest; pt = by(Q)[:a.tests]
    gaps = [f"{k['record']} [{k['i0']}–{k['i1']}]" for k in db.execute("SELECT * FROM chunks") if len(rx.findall(k["text"])) >= 2 and not any(x["record"] == k["record"] and x["i0"] <= k["i1"] + 3 and x["i1"] >= k["i0"] - 3 for x in I + Q)]
    rp = P / "report.json"; old = set(re.findall(r'"([rw]\d+-[mt]\d+|row\d+)"', rp.read_text(encoding="utf-8"))) if rp.exists() else None; new = lambda x: "+" if old is not None and x["id"] not in old else ""; one = lambda s, n: re.sub(r"\s+", " ", s or "").strip()[:n]; order = lambda L: sorted(L, key=lambda x: (x["date"], x["id"]))
    L = [f"# {T['title']}. {T['question']}", "", "## Мысли: дата, номер, кто, тип (★ важное) | глава | текст"] + [f"{new(x)}{x['date']} {x['id']} {x['who']} {x['type']}{'★' if x['star'] else ''} | {one(x['head'], 60)} | {one(x['text'], 380)}" for x in order(pick)]
    L += ["", "## Тесты: дата, номер, о ком | вопрос → ответ | пояснение"] + [f"{new(x)}{x['date']} {x['id']} {x['person']}{' (' + x['flags'] + ')' if x['flags'] else ''} | {one(x['question'], 130)} → {one(x['answer'], 150)} | {one(x['comment'], 260)}" for x in order(pt)]
    if M: L += ["", "## Своя таблица"] + [f"{new(x)}{x['id']} | {one(x['test'], 140)} → {one(x['point'], 200)}" for x in M]
    if gaps: L += ["", "## Слово звучит, а в дайджест рядом ничего не попало — загляните в запись"] + gaps[:40]
    jwrite(P / "material.json", dict(items=I, tests=Q, gaps=gaps)); (P / "material.txt").write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"{T['title']}: мыслей найдено {len(I)}, в чтение {len(pick)}; тестов {len(Q)}, в чтение {len(pt)}; строк своей таблицы {len(M)}; записей и окон {len({x['record'] for x in I + Q})}; мест без разбора {len(gaps)}{'' if sim else '; поиска по смыслу нет, собрано по словам и подтемам'}\n{P / 'material.txt'} · {sum(map(len, L)) // 1000 or 1} тыс. знаков")
if __name__ == "__main__": main()
