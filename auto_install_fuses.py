# auto_install_fuses.py
import json
from pathlib import Path
from collections import defaultdict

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

# 1. Собираем все свободные гнезда (slot_fuse) и определяем, какой номинал там должен быть
# В structur.json у старых гнезд остался родитель (скоростемер) и историческое имя (Элемент 1)
# Но откуда взять номинал? Мы знаем, что в КЗП ставили 5А и 15А, в скоростемеры - 2А.
free_slots = []

for n in nodes:
    if n.get("type") == "slot_fuse":
        # Проверяем, занято ли гнездо (ищем прибор с таким slot_id)
        is_occupied = any(d.get("slot_id") == n["id"] for d in devices)
        if not is_occupied:
            # По умолчанию ставим 2А (для муфт скоростемеров)
            # Если это гнездо в КЗП или РЦ, можно поменять логику, но пока ставим 2А
            free_slots.append(n["id"])

print(f"Найдено свободных гнезд: {len(free_slots)}")

# 2. Собираем свободные предохранители из запаса, группируя их по номиналу
# (у прибора rating_a = 2, 3 и т.д.)
free_fuses_by_rating = defaultdict(list)
for d in devices:
    if str(d.get("type_id", "")).startswith("FUSE_") and d.get("state") == "Запас участка" and not d.get("slot_id"):
        rating = d.get("props", {}).get("rating_a")
        free_fuses_by_rating[rating].append(d)

# 3. Расставляем
installed_count = 0
for slot_id in free_slots:
    # Пытаемся найти предохранитель на 2А. Если нет — берем любой свободный.
    # (В идеале нужно знать, какой номинал должен быть в конкретном гнезде, 
    # но для теста просто заполним все гнезда доступными приборами)
    
    # Приоритет: 2А
    fuse = None
    if free_fuses_by_rating[2]:
        fuse = free_fuses_by_rating[2].pop(0)
    else:
        # Ищем любой доступный
        for rating, fuses in free_fuses_by_rating.items():
            if fuses:
                fuse = fuses.pop(0)
                break
                
    if not fuse:
        print("Закончились свободные предохранители!")
        break

    # Меняем данные прибора
    fuse["state"] = "Эксплуатация"
    fuse["slot_id"] = slot_id
    fuse["loc"] = ""
    
    installed_count += 1

# 4. Сохраняем
if installed_count > 0:
    with DEVICES.open("w", encoding="utf-8") as f:
        json.dump(devices_data, f, ensure_ascii=False, indent=2)
    print(f"Успешно установлено предохранителей: {installed_count}")
else:
    print("Ничего не установлено.")