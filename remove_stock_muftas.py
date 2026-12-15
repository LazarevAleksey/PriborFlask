# remove_stock_muftas.py
import json, sys, shutil
from pathlib import Path

STRUCT = Path("structur.json")
if not STRUCT.exists():
    sys.exit(f"Не найден {STRUCT}")

with STRUCT.open(encoding="utf-8") as f:
    data = json.load(f)

nodes = data["nodes"]
by_id = {n["id"]: n for n in nodes}

# 1. Находим муфты у запаса
stock_muftas = [
    n for n in nodes
    if n.get("type") == "slot_mufta"
    and (by_id.get(n.get("parent_id"), {}).get("type") == "slot_stock"
         or str(n.get("parent_id", "")).startswith("slot_stock"))
]

if not stock_muftas:
    print("Муфт у запаса не найдено — нечего удалять.")
    sys.exit(0)

print(f"Найдено муфт у запаса: {len(stock_muftas)}")
for m in stock_muftas:
    print(f"  {m['id']} (parent={m['parent_id']})")

# 2. Проверим, есть ли у них дети
stock_mufta_ids = {m["id"] for m in stock_muftas}
children_of_stock_muftas = [
    n for n in nodes
    if n.get("props", {}).get("parent_id") in stock_mufta_ids
]
if children_of_stock_muftas:
    print(f"ВНИМАНИЕ: у муфт запаса есть дети: {len(children_of_stock_muftas)}")
    for c in children_of_stock_muftas:
        print(f"  {c['id']} ({c.get('type')})")
    # Удаляем и детей тоже (предохранители в запасе не нужны)
    to_remove = stock_mufta_ids | {c["id"] for c in children_of_stock_muftas}
else:
    to_remove = stock_mufta_ids

# 3. Удаляем
before = len(nodes)
data["nodes"] = [n for n in nodes if n["id"] not in to_remove]
after = len(data["nodes"])
removed = before - after

# 4. Бэкап и запись
shutil.copy2(STRUCT, STRUCT.with_suffix(STRUCT.suffix + ".bak3"))
with STRUCT.open("w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print(f"\nУдалено узлов: {removed}")
print(f"Бэкап: {STRUCT}.bak3")