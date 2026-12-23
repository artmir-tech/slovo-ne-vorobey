#!/usr/bin/env python3
"""Где мы: сколько готово по этапам и что делать дальше. Пишет QUEUE.md — очередь на дайджест.
    python scripts/status.py
    python scripts/status.py --five 72 --week 40    # проценты лимита Claude: продолжать или ждать"""
import argparse
from common import config, home, jread
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--five", type=float); ap.add_argument("--week", type=float); a = ap.parse_args(); h = home(); c = config(h); L = c["limits"]
    if a.five is not None or a.week is not None:
        f, w = a.five or 0, a.week or 0
        if w >= L["weekly_stop"]: print(f"СТОП: неделя {w:.0f} %. Запишите состояние в STATUS.md и ждите сброса недели")
        elif f + L["step_percent"] > L["five_hour_stop"]: print(f"ЖДАТЬ сброса пятичасового окна: сейчас {f:.0f} %, следующий шаг может не поместиться")
        else: print(f"ПРОДОЛЖАТЬ: пятичасовое {f:.0f} %, неделя {w:.0f} %")
    mf = h / "manifest.json"; M = jread(mf) if mf.exists() else []; T = {p.stem: jread(p) for p in sorted((h / "transcripts").glob("*.json"))}; D = {p.stem for p in (h / "digests").glob("*.json")}
    un = [i for i, t in T.items() if any(s["spk"][:1] == "S" and s["spk"][1:].isdigit() for s in t["segments"])]; q = [i for i in sorted(T, key=lambda i: T[i]["date"], reverse=True) if i not in D]
    pc = lambda a, b: f"{a} из {b} ({a / b:.0%})" if b else "0"
    print("расшифровано:", pc(sum(m["id"] in T for m in M), len(M)), "| окон переписки:", sum(t["kind"] == "chat" for t in T.values()))
    if un: print("без имён говорящих:", ", ".join(un))
    print("дайджестов:", pc(len(D & set(T)), len(T)))
    for n, p in (("база", "kb/kb.sqlite"), ("таблица", "tables"), ("темы", "taxonomy/themes.yaml"), ("карта", "map/map.html")): x = h / p; print(f"{n}:", "есть" if (any(x.iterdir()) if x.is_dir() else x.exists()) else "нет")
    (h / "QUEUE.md").write_text("# Очередь на дайджест (сначала новое)\n" + "\n".join(f"- [{'x' if i in D else ' '}] {i} · {T[i]['date']} · {T[i]['title']} · {sum(len(s['text']) for s in T[i]['segments']) // 1000} тыс. знаков" for i in sorted(T, key=lambda i: T[i]["date"], reverse=True)) + "\n", encoding="utf-8")
    if q: print("дальше:", q[0])
main()
