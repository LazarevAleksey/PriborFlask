# fix_mufta_props.py
import json, sys, shutil
from pathlib import Path

STRUCT = Path("structur.json")
if not STRUCT.exists():
    sys.exit(f"Не найден {STRUCT}")

with STRUCT.open(encoding="utf-8") as f:
    data = json.load(f)

by_id = {n["id"]: n for n in data["nodes"]}
FIELDS = ("zone", "bunch", "track")
fixed = 0

for n in data["nodes"]:
    if n.get("type") != "slot_mufta":
        continue
    parent = by_id.get(n.get("parent_id"))
    if not parent:
        continue
    pprops = parent.get("props", {})
    for f in FIELDS:
        if f in pprops and f not in n["props"]:
            n["props"][f] = pprops[f]
    fixed += 1

shutil.copy2(STRUCT, STRUCT.with_suffix(STRUCT.suffix + ".bak2"))
with STRUCT.open("w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print(f"Обновлено муфт: {fixed}")
print(f"Бэкап: {STRUCT}.bak2")