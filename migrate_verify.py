# migrate_verify.py
import json
from pathlib import Path

DEVICES = Path("data/devices.json")
PENDING = Path("data/pending.json")

with DEVICES.open(encoding="utf-8") as f:
    data = json.load(f)

count = 0
for d in data["devices"]:
    if "last_verified_at" not in d:
        d["last_verified_at"] = None
        d["last_verified_by"] = None
        d["verify_status"] = None  # None | "not_found"
        count += 1

with DEVICES.open("w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

# Создаём пустой pending.json, если его нет
if not PENDING.exists():
    with PENDING.open("w", encoding="utf-8") as f:
        json.dump({"pending": []}, f, ensure_ascii=False, indent=2)

print(f"Добавлено полей сверки: {count} приборов.")
print(f"Создан файл: {PENDING}")