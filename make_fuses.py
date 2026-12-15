# make_fuses.py
import json, sys, shutil
from pathlib import Path

DEVICES = Path("data/devices.json")
if not DEVICES.exists():
    sys.exit(f"Не найден {DEVICES}")

# 1. Читаем
with DEVICES.open(encoding="utf-8") as f:
    data = json.load(f)

# 2. Проверяем, что старых FUSE_* нет
old_fuses = [d for d in data.get("devices", []) if str(d.get("type_id", "")).startswith("FUSE_")]
if old_fuses:
    print(f"ВНИМАНИЕ: найдено {len(old_fuses)} старых FUSE_* — удалите их сначала.")
    for d in old_fuses[:5]:
        print(f"  {d.get('id')}: {d.get('type_id')}")
    sys.exit(1)

# 3. Распределение 50 приборов
#    (PN_BK, PN_K, PB_BK, PB_K) -> {rating: count}
PLAN = {
    "FUSE_PN_BK": {2: 3, 3: 3, 4: 3, 5: 3,   # ходовые
                   0.3: 1, 0.5: 1, 1: 1, 10: 1, 15: 1},
    "FUSE_PN_K":  {2: 2, 3: 2, 4: 2, 5: 2,
                   0.3: 1, 0.5: 1, 1: 1, 10: 1, 15: 1},
    "FUSE_PB_BK": {2: 2, 3: 2, 4: 2, 5: 2,
                   0.3: 1, 0.5: 1, 1: 1, 10: 1, 15: 1},
    "FUSE_PB_K":  {2: 1, 3: 1, 4: 1, 5: 1,
                   0.3: 1, 0.5: 1, 1: 1},   # 10А и 15А — не заводим
}
# Всего: 15+14+14+7 = 50

# 4. Генерируем
new_fuses = []
i = 0
for type_id, ratings in PLAN.items():
    for rating, count in ratings.items():
        for _ in range(count):
            i += 1
            new_fuses.append({
                "id": f"dev-fuse-{i:02d}",
                "type_id": type_id,
                "serial": f"ПР-{i:02d}",
                "year": 2024,
                "kip_last": "",
                "rep_last": "",
                "state": "Запас участка",
                "loc": "STOCK_UCH",
                "slot_id": "",
                "pilot": False,
                "note": "",
                "props": { "rating_a": rating }
            })

assert len(new_fuses) == 50, f"Ожидалось 50, получилось {len(new_fuses)}"

# 5. Бэкап и запись
shutil.copy2(DEVICES, DEVICES.with_suffix(DEVICES.suffix + ".bak"))
data["devices"].extend(new_fuses)

with DEVICES.open("w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print(f"Добавлено {len(new_fuses)} предохранителей.")
print(f"Бэкап: {DEVICES}.bak")

# 6. Краткая сводка по типам
from collections import Counter
c = Counter(d["type_id"] for d in new_fuses)
print("\nПо типам:")
for t, n in sorted(c.items()):
    print(f"  {t}: {n}")