import json
from datetime import datetime
from pathlib import Path

CLS_FILE = Path("../Files/last_classified_id.json")
LQG_FILE = Path("../Files/last_quiz_gen_id.json")

def log(msg: str):
    # Print a message with a timestamp
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}")



def last_classified_id():
    if not CLS_FILE.exists():  # pehli run: file nahi hoti
        return 0
    try:
        with CLS_FILE.open(encoding="utf-8") as f:
            return json.load(f)["id"]
    except (json.JSONDecodeError, KeyError):  # file khali/kharab ho to
        return 0

def save_new_cls_id(id: int) -> None:
    CLS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with CLS_FILE.open("w", encoding="utf-8") as f:
        json.dump({"id": id}, f)



def last_gen_id():
    if not LQG_FILE.exists():  # pehli run: file nahi hoti
        return 0
    try:
        with LQG_FILE.open(encoding="utf-8") as f:
            return json.load(f)["id"]
    except (json.JSONDecodeError, KeyError):  # file khali/kharab ho to
        return 0

def save_new_gen_id(last_id: int) -> None:  # self add
    LQG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LQG_FILE.open("w", encoding="utf-8") as f:
        json.dump({"id": last_id}, f)