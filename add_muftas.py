# add_muftas.py
import json, sys, shutil, random
from pathlib import Path

STRUCT = Path("structur.json")
if not STRUCT.exists():
    sys.exit(f"Не найден {STRUCT}")

with STRUCT.open(encoding="utf-8") as f:
    data = json.load(f)

nodes = data["nodes"]
by_id = {n["id"]: n for n in nodes}

# 1. Все слоты скоростемеров
speed_slots = [n for n in nodes if n.get("type") == "slot_speed"]
print(f"Найдено слотов скоростемеров: {len(speed_slots)}")

# 2. Все предохранители (slot_fuse), сгруппированные по родителю
fuses_by_parent = {}
for n in nodes:
    if n.get("type") == "slot_fuse":
        pid = n.get("props", {}).get("parent_id")
        if pid:
            fuses_by_parent.setdefault(pid, []).append(n)

# 3. Создаём муфты
random.seed(42)  # для воспроизводимости (потом можно убрать)
new_muftas = []
for slot in speed_slots:
    kind = random.choice(["mufta", "stakan"])
    name = "Муфта" if kind == "mufta" else "Стакан"
    mufta = {
        "id": f"{slot['id']}_mufta",
        "type": "slot_mufta",
        "name": name,
        "parent_id": slot["id"],
        "props": { "container_kind": kind }
    }
    new_muftas.append(mufta)

# 4. Перевешиваем предохранители на муфты
moved = 0
for slot in speed_slots:
    mufta_id = f"{slot['id']}_mufta"
    for fuse in fuses_by_parent.get(slot["id"], []):
        fuse["props"]["parent_id"] = mufta_id
        moved += 1

# 5. Добавляем муфты в nodes
nodes.extend(new_muftas)

# 6. Бэкап и запись
shutil.copy2(STRUCT, STRUCT.with_suffix(STRUCT.suffix + ".bak"))
with STRUCT.open("w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print(f"Добавлено муфт: {len(new_muftas)}")
print(f"Перевешено предохранителей: {moved}")
print(f"Бэкап: {STRUCT}.bak")

# 7. Сводка
kinds = {}
for m in new_muftas:
    k = m["props"]["container_kind"]
    kinds[k] = kinds.get(k, 0) + 1
print(f"\nПо типу контейнера: {kinds}")