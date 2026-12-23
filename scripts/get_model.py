#!/usr/bin/env python3
"""Скачивает модель для поиска по смыслу (bge-m3, 635 МБ) в ~/.cache/slovo-ne-vorobey. Запускать, когда человек согласен на скачивание."""
import urllib.request
from common import CACHE
from embed import URL
p = CACHE / "bge-m3-q8_0.gguf"
if p.exists(): print("уже есть:", p)
else:
    CACHE.mkdir(parents=True, exist_ok=True); t = p.with_name(p.name + ".part")
    urllib.request.urlretrieve(URL, t, lambda n, b, s: n % 2000 == 0 and print(f"  {n * b / 1e6:.0f} из {s / 1e6:.0f} МБ", flush=True)); t.rename(p); print("готово:", p)
