import json
from pathlib import Path

REFS = Path("data/refs.json")
DEVICES = Path("data/devices.json")

with REFS.open(encoding="utf-8") as f:
    refs = json.load(f)
    
# 1. Обновляем сроки в справочнике
for t in refs["device_types"]:
    if t["id"].startswith("FUSE_"):
        t["kip"] = 120
        t["rep"] = 0
        t["warn"] = 30

with REFS.open("w", encoding="utf-8") as f:
    json.dump(refs, f, ensure_ascii=False, indent=2)

# 2. Проставляем тестовые даты (только для тех, у кого их нет)
with DEVICES.open(encoding="utf-8") as f:
    devs = json.load(f)

import random
for d in devs["devices"]:
    if d.get("type_id", "").startswith("FUSE_") and not d.get("kip_last"):
        # Случайные даты от 2024 до 2027 года
        year = random.choice([2024, 2025, 2026, 2027])
        month = random.randint(1, 12)
        day = random.randint(1, 28)
        d["kip_last"] = f"{year}-{month:02d}-{day:02d}"

with DEVICES.open("w", encoding="utf-8") as f:
    json.dump(devs, f, ensure_ascii=False, indent=2)

print("Сроки проверки КИП для предохранителей обновлены.")