#!/usr/bin/env python3
"""Создаёт рабочую папку с настройками. Готовое не перезаписывает.
    python scripts/init_workspace.py ~/slovo-moi-zapisi"""
import shutil, sys
from pathlib import Path
from common import REPO, fail

def main():
    if len(sys.argv) != 2: fail("укажите папку: python scripts/init_workspace.py <папка>")
    h = Path(sys.argv[1]).expanduser().resolve()
    if h == REPO or REPO in h.parents: fail("рабочая папка должна лежать отдельно от скилла: в ней личные записи")
    for d in ("records", "transcripts", "digests", "kb", "tables", "taxonomy", "map", "reports"): (h / d).mkdir(parents=True, exist_ok=True)
    for f in ("config.yaml", "specialist_profile.yaml", "STATUS.md"):
        if (h / f).exists(): print("уже есть:", f)
        else: shutil.copy(REPO / "assets" / f, h / f); print("создан:", f)
    g = h / ".gitignore"
    if not g.exists(): g.write_text("# здесь личные записи: в git не отдаём ничего\n*\n!.gitignore\n", encoding="utf-8")
    print("Рабочая папка:", h, "\nДальше: положите записи в records/ и заполните config.yaml и specialist_profile.yaml")
main()
