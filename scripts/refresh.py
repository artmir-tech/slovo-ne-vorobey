#!/usr/bin/env python3
"""Пришли новые записи: всё, что делается без модели, одной командой. Готовое не пересчитывает.
    python scripts/refresh.py"""
import subprocess, sys
from pathlib import Path
from common import home
def main():
    h = home(); d = Path(__file__).parent; run = lambda *a: subprocess.run([sys.executable, str(d / a[0]), *a[1:]]); say = lambda s: print("==", s, flush=True)
    say("расшифровка"); run("transcribe.py")
    if (h / "voices.json").exists(): say("имена"); run("speakers.py", "auto")
    if any((h / "digests").glob("*.json")): say("дайджесты"); run("digest.py", "--all")
    say("база"); run("build_db.py")
    if (h / "taxonomy/themes.yaml").exists(): say("темы"); run("themes.py", "check")
    if (h / "taxonomy/assign.json").exists(): say("карта"); run("build_map.py")
    if (h / "vault").exists(): say("заметки"); run("build_vault.py")
    say("что дальше"); run("status.py")
main()
