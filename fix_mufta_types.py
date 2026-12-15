# fix_mufta_types.py
import json
from pathlib import Path

STRUCT = Path("structur.json")
DEVICES = Path("data/devices.json")

print("Загрузка данных...")
with STRUCT.open(encoding="utf-8") as f:
    struct_data = json.load(f)
with DEVICES.open(encoding="utf-8") as f:
    devices_data = json.load(f)

nodes = struct_data["nodes"]
devices = devices_data["devices"]

node_by_id = {n["id"]: n for n in nodes}

# Находим все РИС-В3М и запоминаем их слоты
ris_slots = {d["slot_id"] for d in devices if d.get("type_id") == "RIS_V3M" and d.get("slot_id")}

fixed_count = 0

# Проходим по всем муфтам
for n in nodes:
    if n.get("type") == "slot_mufta":
        parent_id = n.get("parent_id")
        if parent_id in ris_slots:
            # Если родитель - это слот с РИС-В3М, принудительно ставим муфту
            if n.get("props", {}).get("container_kind") != "mufta":
                n["props"]["container_kind"] = "mufta"
                n["name"] = "Муфта"
                fixed_count += 1

if fixed_count > 0:
    with STRUCT.open("w", encoding="utf-8") as f:
        json.dump(struct_data, f, ensure_ascii=False, indent=2)
    print(f"Исправлено контейнеров у РИС-В3М: {fixed_count}")
else:
    print("Все РИС-В3М уже имеют правильные контейнеры (Муфта).")