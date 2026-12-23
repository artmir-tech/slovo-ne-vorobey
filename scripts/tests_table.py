#!/usr/bin/env python3
"""Таблица тестов: вопрос → ответ специалиста. Исходный файл человека не меняется никогда: работа идёт с копией.
    python scripts/tests_table.py match    # к каждому тесту из записей ищет похожие строки таблицы → tables/candidates.txt
    … модель читает кандидатов и пишет tables/decisions.txt: «id теста | номер строки» либо «id | new» либо «id | skip» …
    python scripts/tests_table.py build    # копия с комментариями, вкладка «Новые из записей», проверка, что исходные ячейки не тронуты
Нет своей таблицы (table.file пусто) — build соберёт новую из всех тестов."""
import re, shutil, sys, datetime as dt
from pathlib import Path
import embed, search as S
from common import config, fail, hms, home, stems

def src(h, c):
    f = c["table"]["file"]
    if not f: return None
    p = h / Path(f).expanduser()
    if not p.exists(): fail(f"нет таблицы {p}")
    if p.suffix.lower() != ".xlsx": fail("нужен файл .xlsx: откройте таблицу и сохраните копию в этом формате")
    return p

def load(p, c):
    import openpyxl
    w = openpyxl.load_workbook(p); s = w[c["table"]["sheet"]] if c["table"]["sheet"] else w.worksheets[0]; return w, s

def rows(s, c):
    t = c["table"]; empty = {str(x).lower() for x in t["empty_marks"]}; out = []
    for r in range(t["header_row"] + 1, s.max_row + 1):
        v = str(s[f"{t['question_col']}{r}"].value or "").strip()
        if v: a = [str(s[f"{k}{r}"].value if s[f"{k}{r}"].value is not None else "").strip() for k in t["answer_cols"]]; out.append((r, v, a, any(x and x.lower() not in empty for x in a)))
    return out

def tests(h): return [dict(r) for r in S.connect(h).execute("SELECT t.*, r.title FROM tests t JOIN records r ON r.id=t.record ORDER BY t.date, t.rowid")]

def match(h, c):
    p = src(h, c)
    if not p: print("своей таблицы нет — сразу запускайте build"); return
    R = rows(load(p, c)[1], c); T = tests(h); sim = None
    if embed.ready(c) and R and T:
        import numpy as np
        A = np.array([list(v) for i in range(0, len(T), 16) for v in embed.vec([t["question"] for t in T[i:i + 16]], c)]); B = np.array([list(v) for i in range(0, len(R), 16) for v in embed.vec([r[1] for r in R[i:i + 16]], c)]); sim = A @ B.T
    L = []
    for n, t in enumerate(T):
        a = set(stems(t["question"])); sc = []
        for m, r in enumerate(R): b = set(stems(r[1])); j = len(a & b) / max(1, len(a | b)); sc.append((j + (float(sim[n, m]) if sim is not None else 0), r))
        L.append(f"## {t['id']} | {t['date']} | {t['person']} | {t['question']} → {t['answer']}"); L += [f"   строка {r[0]}: {r[1]} → {' / '.join(r[2]) or '—'}" for q, r in sorted(sc, key=lambda x: -x[0])[:5]]
    (h / "tables/candidates.txt").write_text("\n".join(L) + "\n", encoding="utf-8"); print("тестов", len(T), "строк в таблице", len(R), "→ tables/candidates.txt")

def note(t): return f"{t['date']} · {t['person']} · {t['title']}{' · ' + hms(t['t0']) if t['t0'] is not None else ''}\nВопрос: {t['question']}\nОтвет: {t['answer']}" + (f"\n{t['comment']}" if t["comment"] else "") + (f"\nПометки: {t['flags']}" if t["flags"] else "")

def build(h, c):
    import openpyxl
    from openpyxl.comments import Comment
    from openpyxl.styles import Alignment, Font
    p = src(h, c); T = tests(h); out = h / "tables" / f"{p.stem if p else 'Тесты'} + записи.xlsx"; D = {}
    if p:
        f = h / "tables/decisions.txt"
        if not f.exists(): fail("нет tables/decisions.txt: сначала match, потом решения")
        for l in f.read_text(encoding="utf-8").splitlines():
            if l.strip() and l[0] != "#": x = [y.strip() for y in l.split("|")]; D[x[0]] = (x[1].split() or [""])[0].lower() if len(x) > 1 else ""
        miss = [t["id"] for t in T if t["id"] not in D]; valid = {str(r[0]) for r in rows(load(p, c)[1], c)}; bad = [k for k, v in D.items() if v not in ("new", "skip") and v not in valid]
        if miss or bad: fail(f"без решения: {', '.join(miss) or 'нет'}; неверная строка: {', '.join(bad) or 'нет'}")
        shutil.copy(p, out); w, s = load(out, c); t0 = c["table"]; by = {}
        for t in T:
            if D[t["id"]].isdigit(): by.setdefault(int(D[t["id"]]), []).append(t)
        for r, ts in by.items():
            x = s[f"{t0['question_col']}{r}"]; old = x.comment.text + "\n———\n" if x.comment else ""; x.comment = Comment(old + "\n———\n".join(note(t) for t in ts), "Записи", width=420, height=min(600, 130 * len(ts)))
        hid = 0
        for r, v, a, ok in rows(s, c):
            if not ok and r not in by and not s.row_dimensions[r].hidden: s.row_dimensions[r].hidden = True; hid += 1
        new = [t for t in T if D[t["id"]] == "new"]; n = w.create_sheet("Новые из записей")
    else: w = openpyxl.Workbook(); n = w.active; n.title = "Тесты"; new = T
    n.append(["Вопрос", "Ответ", "Пояснение", "О ком", "Дата", "Запись", "Место", "Пометки", "№"])
    for t in new: n.append([t["question"], t["answer"], t["comment"], t["person"], dt.date.fromisoformat(t["date"]), t["title"], hms(t["t0"]) if t["t0"] is not None else "", t["flags"], t["id"]])
    for k, wd in zip("ABCDEFGHI", (46, 28, 60, 14, 12, 34, 10, 14, 12)): n.column_dimensions[k].width = wd; n[f"{k}1"].font = Font(bold=True)
    for r in n.iter_rows(min_row=2):
        for x in r: x.alignment = Alignment(wrap_text=True, vertical="top")
    n.freeze_panes = "A2"; n.auto_filter.ref = n.dimensions; w.save(out)
    if p:
        A, B = openpyxl.load_workbook(p), openpyxl.load_workbook(out)
        diff = [f"{s.title}!{x.coordinate}" for s in A for r in s.iter_rows() for x in r if x.value != B[s.title][x.coordinate].value]
        if diff: out.unlink(); fail(f"копия разошлась с исходником: {diff[:5]} — файл удалён")
        print(f"исходные ячейки совпали. К старым строкам: {sum(len(v) for v in by.values())}, новых: {len(new)}, пропущено: {sum(v == 'skip' for v in D.values())}, строк без ответа скрыто: {hid}")
    else: print("новая таблица, тестов:", len(new))
    print(out)

if __name__ == "__main__":
    h = home(); c = config(h); {"match": match, "build": build}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda *_: fail(__doc__))(h, c)
