#!/usr/bin/env python3
"""Проверяет, всё ли установлено. Ничего не ставит и не меняет: python scripts/doctor.py"""
import importlib.util as iu, os, platform, shutil, sys
from common import CACHE
WIN = platform.system() == "Windows"
def line(ok, name, why, how): ok = bool(ok); print(("есть   " if ok else "НЕТ    ") + name + ("" if ok else f" — {why}. Поставить: {how}")); return ok
ok = line((3, 11) <= sys.version_info[:2] <= (3, 14), f"Python {platform.python_version()}", "нужен 3.11–3.14", "uv venv --python 3.12")
for m, w in (("onnx_asr", "расшифровка"), ("sherpa_onnx", "разделение говорящих"), ("yaml", "настройки"), ("numpy", "поиск"), ("openpyxl", "таблицы"), ("mcp", "связь базы с Claude")):
    ok &= line(iu.find_spec(m) is not None, m, w, "uv pip install -r requirements.txt")
ok &= line(shutil.which("ffmpeg"), "ffmpeg", "читает аудио и видео", "winget install ffmpeg" if WIN else "brew install ffmpeg")
line(shutil.which("llama-server"), "llama-server", "поиск по смыслу; без него будет только поиск по словам", "winget install llama.cpp" if WIN else "brew install llama.cpp")
line((CACHE / "bge-m3-q8_0.gguf").exists(), "модель для поиска по смыслу", "без неё поиск по словам", "python scripts/get_model.py (635 МБ)")
free = shutil.disk_usage(os.path.expanduser("~")).free / 1e9
line(free > 5, f"свободно на диске {free:.0f} ГБ", "нужно хотя бы 5 ГБ", "освободить место")
print("Модели лежат в", CACHE)
sys.exit(0 if ok else 1)
