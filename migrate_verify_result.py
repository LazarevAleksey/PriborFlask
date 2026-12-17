# migrate_verify_result.py
import json
from pathlib import Path

DEVICES = Path("data/devices.json")
if not DEVICES.exists():
    raise SystemExit(f"Не найден {DEVICES}")

with DEVICES.open(encoding="utf-8") as f:
    data = json.load(f)

count = 0
for d in data["devices"]:
    if "verify_result" not in d:
        # Если прибор уже помечен «не найден» — ставим not_found, иначе None
        if d.get("verify_status") == "not_found":
            d["verify_result"] = "not_found"
        else:
            d["verify_result"] = None
        count += 1

with DEVICES.open("w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print(f"Добавлено verify_result: {count} приборов.")