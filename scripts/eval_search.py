#!/usr/bin/env python3
"""Меряет поиск: вопросы с заранее известным ответом. Запускать до и после любой правки поиска.
Файл kb/questions.txt, по строке: «вопрос | r003» (любое место записи) или «вопрос | r003 45» (номер реплики).
    python scripts/eval_search.py"""
import search as S
from common import config, fail, home
def main():
    h = home(); c = config(h); f = h / "kb/questions.txt"
    if not f.exists(): fail("нет kb/questions.txt: возьмите 20–25 вопросов, на которые вы сами знаете, где ответ")
    db = S.connect(h); n = top1 = top5 = top10 = 0
    for l in f.read_text(encoding="utf-8").splitlines():
        if "|" not in l or l[0] == "#": continue
        q, a = [x.strip() for x in l.rsplit("|", 1)]; a = a.split(); n += 1; place = None
        for k, r in enumerate(S.search(h, c, q, 10), 1):
            if r["record"] != a[0]: continue
            if len(a) > 1:
                t = {"мысль": "items", "тест": "tests", "глава": None}.get(r["kind"], "chunks"); x = db.execute(f"SELECT i0,i1 FROM {t} WHERE id=?", (r["ref"],)).fetchone() if t else db.execute("SELECT min(i0),max(i1) FROM items WHERE chapter=?", (r["ref"],)).fetchone()
                if x[0] is None or not x[0] - 2 <= int(a[1]) <= x[1] + 2: continue
            place = k; break
        top1 += place == 1; top5 += bool(place and place <= 5); top10 += bool(place)
        if not place or place > 5: print(f"  {'не нашёл' if not place else 'место ' + str(place)}: {q}")
    print(f"вопросов {n}: первым {top1}, в пятёрке {top5}, в десятке {top10}")
main()
