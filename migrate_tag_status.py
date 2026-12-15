import json
from pathlib import Path

DEVICES = Path("data/devices.json")
with DEVICES.open(encoding="utf-8") as f:
    data = json.load(f)

count = 0
for d in data["devices"]:
    if "tag_status" not in d:
        d["tag_status"] = "ok"
        count += 1

with DEVICES.open("w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print(f"Добавлено tag_status: {count} приборов.")