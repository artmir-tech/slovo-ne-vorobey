"""Общее для всех скриптов: где рабочая папка, настройки, слова, маскировка секретов."""
from __future__ import annotations
import json, os, re, sys
from pathlib import Path

for _s in (sys.stdout, sys.stderr): _s.reconfigure(encoding="utf-8")   # чтобы русский текст не ломался в Windows
REPO = Path(__file__).resolve().parents[1]
CACHE = Path(os.environ.get("SLOVO_CACHE", Path.home() / ".cache" / "slovo-ne-vorobey"))

DEFAULTS = {
    "records": "records",
    "transcribe": {"model": "gigaam-v3-e2e-rnnt", "quantization": "int8", "speakers": "auto", "threads": 4, "voice_match": 0.6},
    "digest": {"keep_session": 0.60, "keep_chat": 0.50, "keep_long": 0.35, "long_words": 60, "own_words_max": 0.10, "star_max": 0.15},
    "chat": {"target_chars": 90000, "max_chars": 130000},
    "search": {"embeddings": "auto", "model": "", "k": 10},
    "table": {"file": "", "sheet": "", "header_row": 1, "question_col": "A", "answer_cols": ["B"], "empty_marks": ["0", "1", "х", "x", "-", "нет"]},
    "themes": {"max_themes": 15, "max_subtheme": 200, "batch": 250},
    "limits": {"five_hour_stop": 90, "weekly_stop": 95, "step_percent": 12},
}
TYPES = ["ТЕЗИС", "СОВЕТ", "ИДЕЯ", "ОБРАЗ", "ПРИМЕР", "ОПРЕДЕЛЕНИЕ", "ДИАГНОЗ", "СЧИТЫВАНИЕ", "ВОПРОС", "ОТВЕТ", "ЗАПРОС", "ЗАДАЧА",
         "ДОГОВОРЁННОСТЬ", "РЕАКЦИЯ", "ФРАЗА", "КОНТРОЛЬ"]


def fail(msg: str):
    print("СТОП:", msg, file=sys.stderr)
    raise SystemExit(2)


def home() -> Path:
    """Рабочая папка: переменная SLOVO_HOME либо ближайшая вверх папка с config.yaml, где есть строка «slovo: 1»."""
    if os.environ.get("SLOVO_HOME"):
        return Path(os.environ["SLOVO_HOME"]).expanduser().resolve()
    p = Path.cwd().resolve()
    for d in [p, *p.parents]:
        c = d / "config.yaml"
        if c.exists() and re.search(r"(?m)^slovo:\s*1", c.read_text(encoding="utf-8")):
            return d
    fail("не нашёл рабочую папку. Создайте её: python scripts/init_workspace.py <папка>, затем задайте SLOVO_HOME или перейдите в неё")


def _merge(a, b):
    out = dict(a)
    for k, v in (b or {}).items():
        out[k] = _merge(a[k], v) if isinstance(v, dict) and isinstance(a.get(k), dict) else v
    return out


def config(h: Path | None = None) -> dict:
    import yaml
    h = h or home()
    c = _merge(DEFAULTS, yaml.safe_load((h / "config.yaml").read_text(encoding="utf-8")) or {})
    f = h / "specialist_profile.yaml"
    c["profile"] = (yaml.safe_load(f.read_text(encoding="utf-8")) or {}) if f.exists() else {}
    c["specialist"] = c["profile"].get("name") or "Специалист"
    return c


def jread(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def jwrite(p, d, indent=1):
    """Запись через временный файл: обрыв на середине не портит готовое."""
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    t = p.with_name(p.name + ".tmp")
    t.write_text(json.dumps(d, ensure_ascii=False, indent=indent), encoding="utf-8")
    os.replace(t, p)


def hms(t) -> str:
    t = int(t or 0)
    return f"{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}"


def stems(s: str) -> list[str]:
    """Грубые основы слов: первые 5 букв слов длиннее трёх. Этого хватает, чтобы сравнить «сказано» и «записано»."""
    return [w[:5] for w in re.findall(r"[а-яёa-z]{4,}", (s or "").lower().replace("ё", "е"))]


def transcripts(h: Path) -> list[dict]:
    return [jread(f) for f in sorted((h / "transcripts").glob("*.json"))]


SECRET = [
    ("карта", re.compile(r"\b\d{4}[ -]?\d{4}[ -]?\d{4}[ -]?\d{4}\b")),
    ("телефон", re.compile(r"(?<!\d)(?:\+7|8)[ (-]*\d{3}[ )-]*\d{3}[ -]?\d{2}[ -]?\d{2}(?!\d)|\+\d{10,14}\b")),
    ("почта", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]{2,}\b")),
    ("пароль", re.compile(r"(?i)\b(?:парол\w*|password|пин(?:-?код)?|код (?:доступа|двери|домофона|подтверждения))\b\s*(?:[:=—-]|от\s\S+\s*[:=—-]?)?\s*(?=\S*\d)\S{4,}")),
]


def mask(s: str) -> tuple[str, list[str]]:
    """Прячет карты, телефоны, почту, пароли. Возвращает текст и список того, что было найдено (без самих значений)."""
    found = []
    for name, rx in SECRET:
        s, n = rx.subn(f"[скрыто: {name}]", s)
        found += [name] * n
    return s, found
