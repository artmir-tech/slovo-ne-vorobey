#!/usr/bin/env python3
"""Проверка перед тем, как чем-то делиться: нет ли в папке и во всей истории git личного.
    python scripts/check_private.py <папка> [--words ~/слова.txt] [--against <папка с личными текстами> …]
--words    список имён, компаний, мест: по одному в строке. Держите его ВНЕ проверяемой папки: сам список и есть личные данные.
--against  расшифровки, дайджесты, переписка: ищутся совпадения от 7 слов подряд."""
import argparse, base64, gzip, io, re, subprocess, sys, zipfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
RX = [("путь к домашней папке", r"/Users/(?!<|\.\.\.|…)[^\s/\"'<>]+/|/home/(?!<)[a-z][\w-]*/|[A-Z]:\\+Users\\+(?!<)\w+"),
      ("почта", r"\b[\w.+-]+@(?!users\.noreply|localhost|example\.|anthropic\.com)[\w-]+\.[a-z]{2,}\b"),
      ("ссылка на облако", r"(?i)\b(?:disk\.yandex\.\w+|yadi\.sk|drive\.google\.com|docs\.google\.com|dropbox\.com|1drv\.ms|t\.me|zoom\.us)/[\w/?=&%.+-]{3,}"),
      ("телефон", r"(?<![\d.])(?!.{0,8}000[ -]?00[ -]?00)(?:\+7|8)[ (-]*9\d{2}[ )-]*\d{3}[ -]?\d{2}[ -]?\d{2}(?!\d)"),
      ("ключ", r"\b(?:sk-[\w-]{20,}|gh[pousr]_\w{20,}|hf_\w{20,}|AKIA\w{12,}|\d{8,10}:AA[\w-]{30,})|-----BEGIN [A-Z ]*PRIVATE KEY"),
      ("адрес сервера", r"\b(?!127\.|0\.|10\.0\.0\.|192\.168\.|255\.)(?:\d{1,3}\.){3}\d{1,3}\b(?!\.\d)")]

def texts(name, b):
    """Обычный текст, таблицы внутри zip и сжатые данные внутри HTML."""
    if b[:2] == b"PK":
        try:
            with zipfile.ZipFile(io.BytesIO(b)) as z: return [(f"{name}!{n}", z.read(n).decode("utf-8", "ignore")) for n in z.namelist() if n.endswith((".xml", ".rels", ".txt", ".json", ".md"))]
        except zipfile.BadZipFile: return []
    if b"\0" in b[:4096]: return [(name + " (двоичный: только подписи внутри)", " ".join(x.decode("ascii") for x in re.findall(rb"[\x20-\x7e]{12,}", b)))] if len(b) < 2e7 else []
    t = b.decode("utf-8", "ignore"); out = [(name, t)]
    for m in re.findall(r"[A-Za-z0-9+/]{400,}={0,2}", t):
        try: out.append((name + " (сжатые данные)", gzip.decompress(base64.b64decode(m)).decode("utf-8", "ignore")))
        except Exception: pass
    return out

def shingles(t, n=7):
    w = re.findall(r"[а-яa-z]+", re.sub(r"\\n", " ", t.lower().replace("ё", "е")))
    for i in range(len(w) - n + 1):
        g = w[i:i + n]
        if sum(len(x) > 3 for x in g) >= 4 and sum(x[0] >= "а" for x in g) >= n - 1: yield i, " ".join(g)

def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument("dir"); a.add_argument("--words"); a.add_argument("--against", nargs="*", default=[]); a.add_argument("--ignore", nargs="*", default=[], help="какие файлы из --against не сверять, например \"*ПРОМПТ*\""); x = a.parse_args(); d = Path(x.dir).expanduser().resolve()
    F = []; git = lambda *q: subprocess.run(["git", "-C", str(d), *q], capture_output=True).stdout; isgit = (d / ".git").exists()
    if isgit:
        for f in git("ls-files", "-z", "--cached", "--others", "--exclude-standard").decode().split("\0"):
            if f and (d / f).is_file(): F += texts(f, (d / f).read_bytes()) + [("имя файла " + f, f)]
        have = 0
        for l in git("rev-list", "--objects", "--all").decode().splitlines():
            h, _, n = l.partition(" ")
            if n and git("cat-file", "-t", h).strip() == b"blob": F += texts(f"история {h[:8]} {n}", git("cat-file", "blob", h)); have += 1
        F.append(("подписи и сообщения коммитов", git("log", "--all", "--format=%an <%ae> %cn <%ce>%n%B").decode()))
    else: F = [y for p in d.rglob("*") if p.is_file() for y in texts(str(p.relative_to(d)), p.read_bytes())]; have = 0
    bad = {}
    add = lambda k, n, s: bad.setdefault((k, s), n)
    W = [w.strip() for w in Path(x.words).expanduser().read_text(encoding="utf-8").splitlines() if w.strip() and w[0] != "#"] if x.words else []
    wr = re.compile(r"(?<![а-яёa-z])(" + "|".join(re.escape(w.lower()) for w in W) + r")(?=[а-яёa-z]{0,3}(?![а-яёa-z]))", re.I) if W else None
    for n, t in F:
        for k, r in RX:
            for m in re.finditer(r, t): add(k, n, m.group(0)[:80])
        if wr:
            for m in wr.finditer(t): add("слово из списка", n, t[max(0, m.start() - 25):m.end() + 15].replace("\n", " "))
    if x.against:
        mine = {}
        for n, t in F:
            for i, s in shingles(t): mine.setdefault(s, n)
        cnt = 0
        for r in x.against:
            for p in Path(r).expanduser().rglob("*"):
                if p.is_file() and not any(p.match(g) for g in x.ignore) and p.suffix.lower() in (".json", ".txt", ".md", ".html", ".csv", ".yaml"):
                    cnt += 1
                    for i, s in shingles(p.read_text(encoding="utf-8", errors="ignore")):
                        if s in mine: add("совпало с личным текстом", mine[s], s)
        print("сверено с личными файлами:", cnt)
    print("файлов и версий проверено:", len(F), "| из истории git:", have, "| слов в списке:", len(W))
    for (k, s), n in sorted(bad.items()): print(f"  ✗ {k} · {n}: {s}")
    print("ЧИСТО" if not bad else f"НАЙДЕНО: {len(bad)}"); sys.exit(1 if bad else 0)
main()
