#!/usr/bin/env python3
"""Собирает дайджест из краткой записи digests/src/<id>.txt и проверяет его. Формат записи — references/digest.md.
    python scripts/digest.py r001          # собрать digests/r001.json и проверить
    python scripts/digest.py --gaps r001   # что ещё не взято: реплики специалиста, где сохранено меньше 40 % слов
    python scripts/digest.py --all         # проверить все готовые"""
import re, sys
from common import TYPES, config, fail, home, jread, jwrite, mask, stems


def parse(h, i):
    f = h / f"digests/src/{i}.txt"
    if not f.exists(): fail(f"нет записи {f}")
    d = dict(schema="digest-1", id=i, summary="", speakers_note=None, chapters=[], tests=[], omitted=[]); E = []
    rng = lambda s: [int(x) for x in (s.split("-") if "-" in s else [s, s])]
    for n, l in enumerate(f.read_text(encoding="utf-8").split("\n"), 1):
        l = l.strip()
        if not l or l.startswith("//"): continue
        try:
            m = re.match(r"(summary|speakers_note)\s*:\s*(.*)", l)
            if m: d[m[1]] = m[2]; continue
            if l.startswith("## "):
                t, _, a = l[3:].partition("|"); d["chapters"].append(dict(id=f"{i}-c{len(d['chapters']) + 1:02d}", title=t.strip(), about=a.strip(), items=[])); continue
            if re.match(r"-\d", l): a, _, w = l[1:].partition("|"); d["omitted"].append(dict(seg=rng(a.strip()), why=w.strip())); continue
            if not d["chapters"]: raise ValueError("мысль стоит до первой главы (строка «## Название | о чём»)")
            x = [y.strip() for y in l.split("|")]
            if x[0].lstrip("*") == "ТЕСТ":
                x += [""] * (7 - len(x)); fl = [y for y in re.split(r"[,\s]+", x[6]) if y]
                d["tests"].append(dict(id=f"{i}-t{len(d['tests']) + 1:02d}", person=x[1], seg=rng(x[2]), question=x[3], answer=x[4], comment=x[5], flags=fl, star=l[0] == "*", chapter=d["chapters"][-1]["id"])); continue
            if len(x) < 4: raise ValueError("нужно ТИП|кто|номера|текст")
            ch = d["chapters"][-1]; ch["items"].append(dict(type=x[0].lstrip("*"), who=x[1], seg=rng(x[2]), text="|".join(x[3:]), star=l[0] == "*"))
        except Exception as e: E.append(f"строка {n}: {e}: {l[:70]}")
    k = 0
    for ch in d["chapters"]:
        for it in ch["items"]: k += 1; it["id"] = f"{i}-m{k:03d}"
    return d, E


def turns(T, who):
    """Подряд идущие реплики специалиста (в переписке — отдельные сообщения)."""
    out = []
    for s in T["segments"]:
        if s["spk"] != who: continue
        if out and T["kind"] != "chat" and out[-1][-1]["i"] == s["i"] - 1: out[-1].append(s)
        else: out.append([s])
    return out


def coverage(T, d, who):
    got = {}
    rows = [(it["seg"], it["text"]) for ch in d["chapters"] for it in ch["items"]] + [(t["seg"], " ".join((t["question"], t["answer"], t["comment"]))) for t in d["tests"]]
    for (a, b), t in rows:
        s = set(stems(t))
        for k in range(a, b + 1): got.setdefault(k, set()).update(s)
    om = {k for o in d["omitted"] for k in range(o["seg"][0], o["seg"][1] + 1)}; R = []
    for g in turns(T, who):
        g = [s for s in g if s["i"] not in om]
        if not g: continue
        S = [(set(stems(s["text"])), got.get(s["i"], set())) for s in g]; n = sum(len(a) for a, _ in S)
        if n: R.append((g, n, sum(len(a & b) for a, b in S), sum(len(s["text"].split()) for s in g)))
    return R, om


def check(T, d, c):
    E, W = [], []; q = c["digest"]; who = c["specialist"]; N = len(T["segments"]); names = {s["spk"] for s in T["segments"]}; seen = {}
    if who not in names: E.append(f"в расшифровке нет специалиста «{who}»: есть {', '.join(sorted(names))}. Подпишите голоса (speakers.py) или поправьте name в профиле")
    txt = lambda a, b: " ".join(s["text"] for s in T["segments"][max(0, a):b + 1])
    def seg(o, tag):
        a, b = o["seg"]
        if not 0 <= a <= b < N: E.append(f"{tag}: номера {a}–{b} вне записи (0–{N - 1})"); return False
        return True
    def close(t, a, b, need, tag):
        s = stems(t); src = set(stems(txt(a, b)))
        if len(s) > 3 and sum(x in src for x in s) / len(s) < need: E.append(f"{tag}: только {sum(x in src for x in s) / len(s):.0%} слов есть в репликах {a}–{b}, нужно {need:.0%}: {t[:60]}…")
    last = -1; stars = items = 0
    for ch in d["chapters"]:
        if not ch["items"] and not any(t["chapter"] == ch["id"] for t in d["tests"]): E.append(f"глава «{ch['title']}» пустая")
        for it in ch["items"]:
            tag = f"{it['type']} [{it['seg'][0]}–{it['seg'][1]}]"; items += 1; stars += it["star"]
            if it["type"] not in TYPES: E.append(f"{tag}: неизвестный тип, есть {', '.join(TYPES)}")
            if it["who"] not in names: W.append(f"{tag}: «{it['who']}» не говорит в этой записи")
            if not seg(it, tag): continue
            close(it["text"], *it["seg"], .85 if it["type"] == "ФРАЗА" else .6, tag)
            if it["seg"][1] - it["seg"][0] > 40: E.append(f"{tag}: больше 40 реплик на одну мысль, разделите")
            if it["text"] in seen: E.append(f"{tag}: повтор мысли из {seen[it['text']]}")
            seen[it["text"]] = tag; f = mask(it["text"])[1]
            if f: E.append(f"{tag}: в тексте личные данные ({', '.join(f)}) — уберите и отметьте в пропусках")
        s = [x["seg"][0] for x in ch["items"]]
        if s and min(s) + 60 < last: W.append(f"глава «{ch['title']}» стоит не по порядку записи")
        last = max([last] + s)
    for t in d["tests"]:
        tag = f"ТЕСТ [{t['seg'][0]}–{t['seg'][1]}]"
        if not t["question"] or not t["answer"]: E.append(f"{tag}: нет вопроса или ответа"); continue
        if seg(t, tag):
            close(t["answer"] + " " + t["comment"], *t["seg"], .6, tag)
            s = stems(t["question"]); src = set(stems(txt(t["seg"][0] - 8, t["seg"][1])))
            if "сборщик" not in t["flags"] and s and sum(x in src for x in s) / len(s) < .5: W.append(f"{tag}: вопрос вслух так не звучал — если он восстановлен по смыслу, добавьте метку «сборщик»: {t['question'][:60]}")
    for o in d["omitted"]:
        if seg(o, "пропуск") and not o["why"]: E.append(f"пропуск {o['seg']}: нет причины")
    keep = 0
    if not E or who in names:
        R, om = coverage(T, d, who); tot = sum(r[1] for r in R); keep = sum(r[2] for r in R) / max(1, tot); need = q["keep_chat"] if T["kind"] == "chat" else q["keep_session"]
        if keep < need: E.append(f"сохранено {keep:.0%} слов специалиста, нужно не меньше {need:.0%}: добавьте мысли (digest.py --gaps {d['id']})")
        for g, n, k, w in R:
            if w >= q["long_words"] and k / n < q["keep_long"]: E.append(f"длинная реплика [{g[0]['i']}–{g[-1]['i']}] ужата до {k / n:.0%}, нужно {q['keep_long']:.0%}")
            elif k == 0 and w >= 25: E.append(f"реплика [{g[0]['i']}–{g[-1]['i']}] не попала никуда ({w} слов): {g[0]['text'][:60]}…")
        for g in turns(T, who):
            w = sum(len(s["text"].split()) for s in g if s["i"] in om)
            if w >= 60: W.append(f"в пропуске [{g[0]['i']}–{g[-1]['i']}] {w} слов специалиста — точно ничего важного?")
    own = len(d["summary"]) + sum(len(x["about"]) for x in d["chapters"]); all_ = own + sum(len(it["text"]) for x in d["chapters"] for it in x["items"]) + sum(len(t["answer"] + t["comment"]) for t in d["tests"])
    if own > 600 and own / max(1, all_) > q["own_words_max"]: E.append(f"своих слов {own / all_:.0%}, можно {q['own_words_max']:.0%}: сократите summary и «о чём»")
    if stars > max(1, items * q["star_max"]): E.append(f"звёзд {stars} на {items} мыслей, можно {q['star_max']:.0%}")
    if not d["summary"]: E.append("нет summary")
    return E, W, keep, items


def main():
    a = sys.argv[1:]
    if not a: fail(__doc__)
    h = home(); c = config(h); bad = 0; gaps = "--gaps" in a; ids = [x for x in a if x[0] != "-"]
    if "--all" in a: ids = sorted(p.stem for p in (h / "digests").glob("*.json"))
    for i in ids:
        T = jread(h / f"transcripts/{i}.json")
        if "--all" in a: d, E = jread(h / f"digests/{i}.json"), []
        else: d, E = parse(h, i)
        if gaps:
            R, _ = coverage(T, d, c["specialist"]); print(f"{i}: сохранено {sum(r[2] for r in R) / max(1, sum(r[1] for r in R)):.0%}")
            for g, n, k, w in R:
                if w >= 12 and k / n < .4: print(f"\n[{g[0]['i']}–{g[-1]['i']}] взято {k / n:.0%}\n" + " ".join(s["text"] for s in g))
            continue
        e, W, keep, items = check(T, d, c); E += e; d.update(title=T["title"], date=T["date"], kind=T["kind"], kept=round(keep, 3)); bad += bool(E)
        print(f"{i}: {'ОШИБКИ ' + str(len(E)) if E else 'OK'} · глав {len(d['chapters'])} · мыслей {items} · тестов {len(d['tests'])} · слов специалиста сохранено {keep:.0%}")
        [print("  ✗", x) for x in E]; [print("  ?", x) for x in W]
        if not E and "--all" not in a: jwrite(h / f"digests/{i}.json", d)
    sys.exit(1 if bad else 0)
if __name__ == "__main__": main()
