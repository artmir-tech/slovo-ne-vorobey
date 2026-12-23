"""Смысловые векторы: модель bge-m3 через llama-server на этом компьютере (127.0.0.1). Без неё поиск работает по словам.
Векторы лежат отдельно в kb/vectors.sqlite и считаются только для нового текста."""
from __future__ import annotations
import array, atexit, hashlib, json, math, shutil, socket, sqlite3, subprocess, time, urllib.request
from pathlib import Path
from common import CACHE

URL = "https://huggingface.co/ggml-org/bge-m3-Q8_0-GGUF/resolve/main/bge-m3-q8_0.gguf"   # 635 МБ
_srv = {}
key = lambda s: hashlib.sha1(s.strip().encode()).hexdigest()

def model(c) -> Path | None:
    p = Path(c["search"]["model"]).expanduser() if c["search"]["model"] else CACHE / "bge-m3-q8_0.gguf"
    return p if p.exists() else None

def ready(c) -> bool:
    return c["search"]["embeddings"] != "off" and bool(shutil.which("llama-server")) and model(c) is not None

def vec(texts, c):
    if not _srv or _srv["p"].poll() is not None:
        s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
        p = subprocess.Popen(["llama-server", "-m", str(model(c)), "--embeddings", "--host", "127.0.0.1", "--port", str(port), "-c", "8192", "-b", "8192", "-ub", "8192"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        _srv.update(p=p, u=f"http://127.0.0.1:{port}"); atexit.register(lambda: p.poll() is None and p.terminate())
        for _ in range(240):
            try:
                if urllib.request.urlopen(_srv["u"] + "/health", timeout=1).status == 200: break
            except Exception: pass
            if p.poll() is not None: raise RuntimeError("llama-server не запустился")
            time.sleep(.5)
    r = urllib.request.Request(_srv["u"] + "/v1/embeddings", json.dumps({"input": [t[:6000] for t in texts]}).encode(), {"Content-Type": "application/json"}); out = []
    for d in sorted(json.load(urllib.request.urlopen(r, timeout=600))["data"], key=lambda x: x["index"]):
        v = d["embedding"]; n = math.sqrt(sum(x * x for x in v)) or 1; out.append(array.array("f", (x / n for x in v)))
    return out

def store(h):
    v = sqlite3.connect(h / "kb/vectors.sqlite"); v.execute("CREATE TABLE IF NOT EXISTS v(hash TEXT PRIMARY KEY, vec BLOB)"); return v

def sync(h, c):
    if not ready(c): print("векторы: пропущено — нужны llama-server и модель (python scripts/get_model.py). Поиск пока по словам"); return
    v = store(h); have = {x for x, in v.execute("SELECT hash FROM v")}; db = sqlite3.connect(h / "kb/kb.sqlite")
    todo = list({k: f"{t}\n{b}".strip() for k, t, b in db.execute("SELECT hash,title,body FROM docs") if k not in have}.items())
    for i in range(0, len(todo), 16):
        g = todo[i:i + 16]; v.executemany("INSERT OR REPLACE INTO v VALUES(?,?)", [(k, x.tobytes()) for (k, _), x in zip(g, vec([t for _, t in g], c))]); v.commit()
        if i % 800 == 0 and i: print(f"  векторы {i}/{len(todo)}", flush=True)
    print("векторы: новых", len(todo))
