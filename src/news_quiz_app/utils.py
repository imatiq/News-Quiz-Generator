import json
from datetime import datetime
from pathlib import Path

# utils.py = src/news_quiz_app/utils.py, to Files/ iske barabar wala folder hai
FILE_DIR = Path(__file__).resolve().parent / "Files"
DATA_DIR = FILE_DIR  # purana naam, taake run_classifier.py waghera na toote

CLS_FILE = FILE_DIR / "last_classified_id.json"
LQG_FILE = FILE_DIR / "last_quiz_gen_id.json"


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}")


def _read_id(path: Path) -> int:
    if not path.exists():  # pehli run
        return 0
    try:
        with path.open(encoding="utf-8") as f:
            return int(json.load(f)["id"])
    except (json.JSONDecodeError, KeyError, ValueError):  # file khali/kharab
        return 0


def _write_id(path: Path, value: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump({"id": value}, f)


def last_classified_id() -> int:
    return _read_id(CLS_FILE)


def save_new_cls_id(id: int) -> None:
    _write_id(CLS_FILE, id)


def last_gen_id() -> int:
    return _read_id(LQG_FILE)


def save_new_gen_id(last_id: int) -> None:
    _write_id(LQG_FILE, last_id)