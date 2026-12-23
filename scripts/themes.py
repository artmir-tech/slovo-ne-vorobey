#!/usr/bin/env python3
"""Темы: список предлагает модель, утверждает человек, раскладывает модель, проверяет скрипт.
    python scripts/themes.py groups 40     # похожие главы кучками → taxonomy/groups.txt (сырьё для списка тем)
    … модель пишет taxonomy/themes.yaml, человек соглашается, ставим approved: true …
    python scripts/themes.py split         # главы пачками → taxonomy/chapters/01.txt
    … модель пишет taxonomy/out/01.txt: «номер код» или «номер код второй_код»; не тема — «номер -» …
    python scripts/themes.py check         # каждая глава на месте, коды существуют, где тесно
    python scripts/themes.py apply         # taxonomy/assign.json; после него снова build_db.py и build_map.py"""
import sys
import embed, search as S
from common import config, fail, home, jwrite

def chapters(h): return [dict(r) for r in S.connect(h).execute("SELECT c.*, (SELECT group_concat(text,' ') FROM items WHERE chapter=c.id) body, (SELECT group_concat(question||' → '||answer,' ') FROM tests WHERE chapter=c.id) t FROM chapters c ORDER BY c.date,c.record,c.n")]

def themes(h):
    import yaml
    f = h / "taxonomy/themes.yaml"
    if not f.exists(): fail("нет taxonomy/themes.yaml — формат в references/themes.md")
    y = yaml.safe_load(f.read_text(encoding="utf-8")); return y, {str(s["id"]): s for t in y["themes"] for s in t.get("sub") or [t]}

def groups(h, c, k):
    import numpy as np
    C = chapters(h); f = h / "taxonomy/groups.txt"; f.parent.mkdir(exist_ok=True)
    if not C: fail("глав ещё нет: сначала дайджесты и build_db.py")
    if not embed.ready(c):
        f.write_text("\n".join(f"- {x['date'][:7]} {x['title']} — {x['about']}" for x in C) + "\n", encoding="utf-8"); print("кучек нет: они требуют поиска по смыслу (get_model.py). Записал все главы подряд, глав", len(C), "→ taxonomy/groups.txt"); return
    V = dict(embed.store(h).execute("SELECT hash,vec FROM v")); R = {r[0]: r[1] for r in S.connect(h).execute("SELECT ref,hash FROM docs WHERE kind='глава'")}
    X = np.frombuffer(b"".join(V[R[x["id"]]] for x in C), dtype="f4").reshape(len(C), -1); k = min(k, max(2, len(C) // 3)); g = np.random.default_rng(1); M = X[[g.integers(len(X))]]
    while len(M) < k: d = np.clip(1 - (X @ M.T).max(1), 1e-9, None) ** 2; M = np.vstack([M, X[g.choice(len(X), p=d / d.sum())]])
    for _ in range(40):
        a = (X @ M.T).argmax(1); N = np.array([X[a == j].mean(0) if (a == j).any() else M[j] for j in range(k)]); N /= np.linalg.norm(N, axis=1, keepdims=True)
        if np.allclose(N, M): break
        M = N
    L = []
    for j in sorted(range(k), key=lambda j: -(a == j).sum()):
        m = sorted(np.where(a == j)[0], key=lambda i: -X[i] @ M[j]); L.append(f"## Кучка {j + 1}: глав {len(m)}"); L += [f"- {C[i]['date'][:7]} {C[i]['title']} — {C[i]['about']}" for i in m[:12]]
    f.write_text("\n".join(L) + "\n", encoding="utf-8"); print("глав", len(C), "кучек", k, "→ taxonomy/groups.txt")

def split(h, c):
    y, _ = themes(h)
    if y.get("approved") is not True: fail("список тем ещё не согласован: покажите его человеку, после «да» поставьте approved: true")
    if len(y["themes"]) > c["themes"]["max_themes"]: print(f"тем {len(y['themes'])}, больше {c['themes']['max_themes']}: человеку будет трудно ориентироваться")
    d = h / "taxonomy/chapters"; d.mkdir(exist_ok=True); (h / "taxonomy/out").mkdir(exist_ok=True); [f.unlink() for f in d.glob("*.txt")]; C = chapters(h); b = c["themes"]["batch"]
    for n in range(0, len(C), b): (d / f"{n // b + 1:02d}.txt").write_text("\n".join(f"{x['id']} | {x['title']} | {x['about']} | {((x['body'] or '') + ' ' + (x['t'] or ''))[:400]}" for x in C[n:n + b]) + "\n", encoding="utf-8")
    print("глав", len(C), "файлов", (len(C) + b - 1) // b)

def read(h, c):
    _, K = themes(h); C = {x["id"]: x for x in chapters(h)}; A = {}; E = []
    for f in sorted((h / "taxonomy/out").glob("*.txt")):
        for l in f.read_text(encoding="utf-8").splitlines():
            x = l.split("#")[0].split()
            if not x: continue
            if x[0] not in C: E.append(f"{f.name}: нет главы {x[0]}"); continue
            if x[0] in A: E.append(f"{f.name}: глава {x[0]} уже разложена")
            b = [y for y in x[1:] if y != "-" and y not in K]
            if len(x) < 2 or len(x) > 3 or b: E.append(f"{f.name}: {l.strip()[:60]} — нужен один или два кода из themes.yaml")
            A[x[0]] = [y for y in x[1:] if y in K]
    miss = [i for i in C if i not in A]
    if miss: E.append(f"не разложено глав: {len(miss)} ({', '.join(miss[:8])})")
    return A, E, K, C

def check(h, c, quiet=False):
    A, E, K, C = read(h, c); n = {k: sum(k in v for v in A.values()) for k in K}; print("глав", len(C), "разложено", len(A), "не тема", sum(not v for v in A.values()), "второй код", f"{sum(len(v) == 2 for v in A.values()) / max(1, len(A)):.0%}")
    [print("  ✗", e) for e in E]; print("\n".join(f"  {k} {K[k]['name']}: {v}" + (" — тесно, разделите" if v > c["themes"]["max_subtheme"] else " — пусто" if not v else "") for k, v in n.items())); return A, E

def main():
    h = home(); c = config(h); x = sys.argv[1] if len(sys.argv) > 1 else ""
    if x == "groups": groups(h, c, int(sys.argv[2]) if len(sys.argv) > 2 else 40)
    elif x == "split": split(h, c)
    elif x in ("check", "apply"):
        A, E = check(h, c)
        if E: sys.exit(1)
        if x == "apply": jwrite(h / "taxonomy/assign.json", A); print("записано: taxonomy/assign.json. Дальше build_db.py и build_map.py")
    else: fail(__doc__)
if __name__ == "__main__": main()
