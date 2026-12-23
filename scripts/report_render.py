#!/usr/bin/env python3
"""report.json + база → страница отчёта reports/<папка>/<Название>.html и заметка vault/Отчёты/<Название>.md (если есть vault).
    python scripts/report_render.py rost
Проверяет: у каждого пункта есть источник, источник есть в базе, слова в «кавычках» действительно стоят в источнике. С ошибками страницу не делает."""
import datetime, html, re, sys
import search as S
from common import REPO, config, fail, hms, home, jread
from report_collect import table

NAMES = dict(ТЕЗИС="мысль", СЧИТЫВАНИЕ="заметил сам", КОНТРОЛЬ="отложено", ДИАГНОЗ="вывод о человеке")
MON = "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split()
e = lambda s: html.escape(str(s or "")); norm = lambda s: " ".join(re.findall(r"\w+", (s or "").lower().replace("ё", "е")))
day = lambda d: f"{int(d[8:10])} {MON[int(d[5:7]) - 1]} {d[:4]}"
clock = lambda t: hms(t).lstrip("0:") if t and t >= 600 else f"{int(t or 0) // 60}:{int(t or 0) % 60:02d}"
count = lambda n: f"{n} " + ("источник" if n % 10 == 1 and n % 100 != 11 else "источника" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else "источников")

def main():
    if len(sys.argv) < 2: fail(__doc__)
    h = home(); c = config(h); P = h / "reports" / sys.argv[1]; f = P / "report.json"
    if not f.exists() or not (P / "material.json").exists(): fail(f"в {P} нужны material.json (report_collect.py) и report.json")
    D = jread(f); M = jread(P / "material.json"); db = S.connect(h); sp = c["specialist"]; q = lambda s, *a: [dict(r) for r in db.execute(s, a)]; R = {r["id"]: r for r in q("SELECT * FROM records")}; mf = h / "manifest.json"; URL = {m["id"]: m["url"] for m in (jread(mf) if mf.exists() else []) if m.get("url")}; ROW = {x["id"]: x for x in table(h, c)}; C = {}; E = []
    need = [k for k in ("title", "lead", "short", "sections", "tests", "years", "todo", "open") if k not in D]
    if need: fail(f"в report.json нет: {', '.join(need)}")

    def get(i):
        if i in C: return C[i]
        x = None
        if i in ROW: x = dict(who="Своя таблица", kind="строка", test=ROW[i]["test"], point=ROW[i]["point"], text="", date="", place=f"таблица, строка {i[3:]}", url=None, note=None, raw=ROW[i]["test"] + " " + ROW[i]["point"])
        elif i[:3] != "row":
            t = q("SELECT * FROM tests WHERE id=?", i); r = (q("SELECT * FROM items WHERE id=?", i) or t or [None])[0]
            if r:
                k = R[r["record"]]; chat = k["kind"] == "chat"; fl = (r.get("flags") or "").split(); u = URL.get(k["id"])
                x = dict(who=sp if t else r["who"], kind=("тест, о ком: " + r["person"] + (", в пересказе клиента" if "retold" in fl else "") + (", вопрос восстановлен" if "сборщик" in fl else "")) if t else NAMES.get(r["type"], r["type"].lower()), test=r["question"] if t else None, point=r["answer"] if t else None, text=r["comment"] if t else r["text"], date=r["date"],
                         place=f"{day(r['date'])}, " + (f"переписка, сообщение {r['i0']}" if chat else f"{k['title']}, {clock(r['t0'])}"), url=u.replace("{sec}", str(int(r["t0"] or 0))) if u else None, note=S.note_name(k),
                         raw=" ".join([r["question"], r["answer"], r["comment"]] if t else [r["text"]]) + " " + " ".join(s["text"] for s in q("SELECT text FROM segments WHERE record=? AND i BETWEEN ? AND ? ORDER BY i", r["record"], r["i0"], r["i1"])))
        if not x: E.append(f"нет в базе: {i}")
        C[i] = x; return x

    def check(p, where, must=True):
        refs = p.get("refs") or []
        if must and not refs: E.append(f"{where}: пункт без источника: {p['text'][:70]}")
        raw = [norm(x["raw"]) for x in map(get, refs) if x]
        for z in re.findall(r"«([^«»]+)»", p["text"]):
            bits = [norm(b) for b in re.split(r"…|\.\.\.", z) if norm(b)]
            if len(norm(z).split()) > 2 and not any(all(b in t for b in bits) for t in raw): E.append(f"{where}: этих слов нет в источниках: «{z[:80]}»")

    for k in ("short", "todo"): [check(p, k) for p in D[k]]
    for s in D["sections"]: [check(p, s["title"]) for p in s["points"]]
    [check(p, "по годам") for p in D["years"]]; [check(p, "расхождения") for p in D.get("conflicts", [])]; [check(p, "открытые вопросы", False) for p in D["open"]]; [check(p, "круг") for p in (D.get("loop") or {}).get("steps", [])]
    [get(i) for g in D["tests"] for i in g["ids"]]; [get(i) for i in D.get("phrases", [])]
    if E: print("\n".join("  ✗ " + x for x in E)); fail(f"ошибок {len(E)}, страница не сделана")

    def src(i):
        x = get(i); a = e(x["place"]); return f'<div class="s"><p class="m"><b>{e(x["who"])}</b> · {e(x["kind"])}</p>' + (f'<p>{e(x["test"])}<br><b>→ {e(x["point"])}</b></p>' if x["test"] else "") + (f'<p>{e(x["text"])}</p>' if x["text"] else "") + f'<p class="m">{a}' + (f' <a href="{e(x["url"])}" target="_blank" rel="noopener noreferrer">Открыть запись</a>' if x["url"] else "") + "</p></div>"

    def years(refs): y = sorted({get(i)["date"][:4] for i in refs} - {""}); return "" if not y else ", " + (y[0] if len(y) == 1 else f"{y[0]}–{y[-1]}")

    def pt(p, tag="li"):
        r = p.get("refs") or []; return f'<{tag} class="p"><p>{e(p["text"])}</p>' + (f'<p class="mine">Мнение сборщика: {e(p["mine"])}</p>' if p.get("mine") else "") + (f'<details><summary>{count(len(r))}{years(r)}</summary>{"".join(map(src, r))}</details>' if r else "") + f"</{tag}>"

    def tests(g):
        o = ""
        for x in map(get, g["ids"]): o += f'<tr><td>{e(x["test"])}</td><td><b>{e(x["point"])}</b>' + (f'<details><summary>Пояснение</summary><p>{e(x["text"])}</p></details>' if x["text"] else "") + f'</td><td class="m">{e(x["place"])}</td></tr>'
        return f'<h3>{e(g["title"])}</h3><div class="tw"><table><tr><th>Вопрос</th><th>Ответ</th><th>Когда</th></tr>{o}</table></div>'

    sec = lambda a, t, b: f'<section id="{a}"><h2>{e(t)}</h2>{b}</section>'; ul = lambda L, k="": f'<ul class="{k}">{"".join(map(pt, L))}</ul>'; w = M["items"] + M["tests"]; yy = sorted({x["date"][:4] for x in w}); parts = [("short", "Коротко", f'<ol>{"".join(map(pt, D["short"]))}</ol>')]
    if D.get("loop"): parts.append(("loop", D["loop"]["title"], f'<p class="m">{e(D["loop"].get("note"))}</p><ol class="loop">{"".join(map(pt, D["loop"]["steps"]))}</ol>'))
    parts += [(f"s{k}", s["title"], ul(s["points"])) for k, s in enumerate(D["sections"], 1)]
    if D["tests"]: parts.append(("tests", "Вопросы и ответы", "".join(map(tests, D["tests"]))))
    parts.append(("years", "Как менялось", '<div class="yr">' + "".join(f'<div><h3>{e(y["y"])}</h3>{pt(y, "div")}</div>' for y in D["years"]) + "</div>"))
    if D["todo"]: parts.append(("todo", "Советы и задания", ul(D["todo"], "todo")))
    if D.get("conflicts"): parts.append(("conf", "Где ответы расходятся", ul(D["conflicts"])))
    if D.get("phrases"): parts.append(("ph", "Фразы", "".join(f'<blockquote>{e(x["point"] or x["text"])}<span class="m">{e(x["who"])}, {e(x["place"])}</span></blockquote>' for x in map(get, D["phrases"]))))
    parts.append(("open", "Открытые вопросы", ul(D["open"]) + (f'<p class="m">{e(D["gap"])}</p>' if D.get("gap") else "")))
    B = f'<header><p class="m">Отчёт по записям и переписке · {e(sp)} · {day(datetime.date.today().isoformat())}</p><h1>{e(D["title"])}</h1><p class="lead">{e(D["lead"])}</p><p class="m">По теме найдено мыслей: {len(M["items"])}, вопросов с ответами: {len(M["tests"])}, записей и окон переписки: {len({x["record"] for x in w})}, {yy[0]}{"–" + yy[-1] if len(yy) > 1 else ""}.</p></header><nav>' + "".join(f'<a href="#{a}">{e(t)}</a>' for a, t, _ in parts) + "</nav>" + "".join(sec(*x) for x in parts) + '<footer class="m">Выводы сделал тот, кто собирал отчёт. В источниках речь очищена от повторов и оговорок. Нужна точная формулировка — откройте запись, место указано.</footer>'
    name = re.sub(r'[\\/:*?"<>|]+', " ", D["title"]).strip(); o = P / f"{name}.html"; o.write_text((REPO / "assets/report_template.html").read_text(encoding="utf-8").replace("__TITLE__", e(D["title"])).replace("__BODY__", B), encoding="utf-8"); print(f"{o} · источников {len(C)}, все найдены, цитаты сверены")
    if not (h / "vault").exists(): return
    ref = lambda i: f"[[{get(i)['note']}|{get(i)['place']}]]" if get(i)["note"] else get(i)["place"]
    def md(p): return f"- {p['text']}" + (f" *(мнение сборщика: {p['mine']})*" if p.get("mine") else "") + "".join(f"\n    - {ref(i)}: " + (f"{get(i)['test']} → **{get(i)['point']}**" if get(i)["test"] else re.sub(r"\s+", " ", get(i)["text"])[:260]) for i in p.get("refs") or [])
    L = ["---", "type: отчёт", f"updated: {datetime.date.today().isoformat()}", "---", f"# {D['title']}", D["lead"], "", "## Коротко"] + list(map(md, D["short"]))
    if D.get("loop"): L += ["", f"## {D['loop']['title']}", D["loop"].get("note", "")] + list(map(md, D["loop"]["steps"]))
    for s in D["sections"]: L += ["", f"## {s['title']}"] + list(map(md, s["points"]))
    L += ["", "## Вопросы и ответы"] + [f"- {get(i)['test']} → **{get(i)['point']}** ({ref(i)})" for g in D["tests"] for i in g["ids"]] + ["", "## Как менялось"] + [f"- **{y['y']}.** {y['text']}" for y in D["years"]] + ["", "## Советы и задания"] + [f"- [ ] {p['text']} ({ref(p['refs'][0])})" for p in D["todo"]]
    if D.get("conflicts"): L += ["", "## Где ответы расходятся"] + list(map(md, D["conflicts"]))
    L += ["", "## Открытые вопросы"] + list(map(md, D["open"])); n = h / "vault/Отчёты" / f"{name}.md"; n.parent.mkdir(exist_ok=True); tail = n.read_text(encoding="utf-8").split("## Мои дополнения", 1)[1:] if n.exists() else []
    n.write_text("\n".join(L) + "\n\n## Мои дополнения" + (tail[0] if tail else "\n*Пишите сюда: при обновлении отчёта этот раздел сохраняется.*\n"), encoding="utf-8"); print(n)
if __name__ == "__main__": main()
