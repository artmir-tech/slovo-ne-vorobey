#!/usr/bin/env python3
"""Карта: один файл map/map.html. Открывается без интернета, сам никуда не обращается; внутри — личные тексты, в общий доступ его не кладут.
    python scripts/build_map.py ["Заголовок"]"""
import base64, collections, gzip, html, json, sys
import search as S
from common import REPO, config, fail, home, jread
def main():
    h = home(); c = config(h); db = S.connect(h); q = lambda s: [dict(r) for r in db.execute(s)]; T = q("SELECT * FROM themes ORDER BY id")
    if not T: fail("тем ещё нет: сначала themes.py")
    sp = c["specialist"]; mf = h / "manifest.json"; url = {m["id"]: m["url"] for m in (jread(mf) if mf.exists() else []) if m.get("url")}
    R = q("SELECT * FROM records ORDER BY date"); ri = {r["id"]: i for i, r in enumerate(R)}; C = q("SELECT * FROM chapters ORDER BY date,record,n"); ci = {x["id"]: i for i, x in enumerate(C)}
    talk = collections.defaultdict(set); [talk[r["record"]].add(r["spk"]) for r in q("SELECT DISTINCT record,spk FROM segments")]
    I = [(ci[x["chapter"]], x["i0"], dict(r=ri[x["record"]], c=ci[x["chapter"]], k=x["type"], w=x["who"], p=sorted(talk[x["record"]] - {sp}), s=x["star"], m=x["t0"], d=x["date"], t=x["themes"].split(), x=x["text"])) for x in q("SELECT * FROM items ORDER BY rowid")]
    I += [(ci[x["chapter"]], x["i0"], dict(r=ri[x["record"]], c=ci[x["chapter"]], k="ТЕСТ", w=x["person"], p=sorted({x["person"]} | (talk[x["record"]] - {sp})), s=0, m=x["t0"], d=x["date"], t=x["themes"].split(), q=x["question"], a=x["answer"], x=x["comment"])) for x in q("SELECT * FROM tests ORDER BY rowid")]
    I = [x[2] for x in sorted(I, key=lambda x: x[:2])]; near = collections.defaultdict(collections.Counter); inrec = collections.defaultdict(set)
    for x in C:
        k = x["themes"].split(); inrec[x["record"]] |= set(k)
        for a in k:
            for b in k: near[a][b] += 3 * (a != b)
    for s in inrec.values():
        for a in s:
            for b in s: near[a][b] += a != b
    subs = {t["parent"] for t in T}; tt = [dict(i=t["id"], n=t["name"], a=(t["about"] or "").rstrip("."), p=t["parent"], k=int(t["id"] in subs), z=[b for b, n in near[t["id"]].most_common(3) if n > 1]) for t in T]
    D = dict(r=[dict(n=r["title"], u=url.get(r["id"])) for r in R], c=[dict(r=ri[x["record"]], n=x["title"], a=x["about"], m=x["t0"], d=x["date"]) for x in C], i=I, t=tt, y=sorted({x["d"][:4] for x in I}), p=sorted({p for x in I for p in x["p"]}))
    b = base64.b64encode(gzip.compress(json.dumps(D, ensure_ascii=False, separators=(",", ":")).encode(), 9, mtime=0)).decode(); title = sys.argv[1] if len(sys.argv) > 1 else f"Карта тем: {sp}"
    o = h / "map/map.html"; o.parent.mkdir(exist_ok=True); o.write_text((REPO / "assets/map_template.html").read_text(encoding="utf-8").replace("__TITLE__", html.escape(title)).replace("__DATA__", b), encoding="utf-8")
    lost = sum(not x["t"] for x in I); print(f"{o} · {o.stat().st_size / 1e6:.2f} МБ · мыслей {len(I)}" + (f" · без темы {lost} (на карте не видны, но находятся поиском)" if lost else ""))
main()
