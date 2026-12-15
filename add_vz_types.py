# add_vz_types.py
import json, sys, shutil
from pathlib import Path

REFS = Path("data/refs.json")
if not REFS.exists():
    sys.exit(f"Не найден {REFS}")

with REFS.open(encoding="utf-8") as f:
    refs = json.load(f)

types = refs["device_types"]
existing = {t["id"] for t in types}

NEW_TYPES = [
    {
        "id": "RT_02",
        "name": "РТ-02М",
        "category_id": "vz_control",
        "model": "A",
        "is_container": False,
        "allowed_slot_types": ["slot_rt"],
        "children_types": [],
        "kip": 12, "rep": 24, "warn": 30
    },
    {
        "id": "RDK_77M",
        "name": "РДК-77М",
        "category_id": "vz_control",
        "model": "A",
        "is_container": False,
        "allowed_slot_types": ["slot_rdk"],
        "children_types": [],
        "kip": 12, "rep": 24, "warn": 30
    },
    {
        "id": "VUPZ_05M",
        "name": "ВУПЗ-05М",
        "category_id": "vz_control",
        "model": "A",
        "is_container": False,
        "allowed_slot_types": ["slot_vupz"],
        "children_types": ["BUK", "COMM_BOX", "VALVE_BLOCK", "RDK_77M", "RT_02"],
        "kip": 12, "rep": 24, "warn": 30
    }
]

added = 0
for t in NEW_TYPES:
    if t["id"] in existing:
        print(f"  уже есть: {t['id']}")
        continue
    types.append(t)
    added += 1
    print(f"  + {t['id']}: {t['name']}")

if not added:
    print("Нечего добавлять.")
    sys.exit(0)

shutil.copy2(REFS, REFS.with_suffix(REFS.suffix + ".bak_vz"))
with REFS.open("w", encoding="utf-8") as f:
    json.dump(refs, f, ensure_ascii=False, indent=2)

print(f"\nДобавлено типов: {added}")
print(f"Бэкап: {REFS}.bak_vz")