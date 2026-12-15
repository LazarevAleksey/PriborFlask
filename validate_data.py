# validate_data.py
import json, sys
from pathlib import Path
from collections import Counter

ROOT = Path(".")
STRUCT = ROOT / "structur.json"
DEVICES = ROOT / "data" / "devices.json"
REFS = ROOT / "data" / "refs.json"

errors = []
warnings = []

def load(p):
    if not p.exists():
        sys.exit(f"Не найден {p}")
    with p.open(encoding="utf-8") as f:
        return json.load(f)

print("Загрузка...")
struct = load(STRUCT)
devices = load(DEVICES)
refs = load(REFS)

nodes = struct["nodes"]
devs = devices["devices"]

node_ids = [n["id"] for n in nodes]
dev_ids = [d["id"] for d in devs]

# ============ STRUCTUR ============
print(f"\n[structur.json] узлов: {len(nodes)}")

# Дубли id
dup = [i for i, c in Counter(node_ids).items() if c > 1]
if dup:
    errors.append(f"structur: дубли id: {dup}")

node_by_id = {n["id"]: n for n in nodes}

# parent_id существует
for n in nodes:
    pid = n.get("parent_id") or n.get("props", {}).get("parent_id")
    if pid and pid not in node_by_id:
        errors.append(f"structur: {n['id']} → parent_id={pid} не существует")

# slot_mufta → slot_speed/slot_stock
muftas = [n for n in nodes if n.get("type") == "slot_mufta"]
print(f"  slot_mufta: {len(muftas)}")
for m in muftas:
    pid = m.get("parent_id")
    parent = node_by_id.get(pid)
    if not parent:
        errors.append(f"structur: {m['id']} → parent {pid} не найден")
        continue
    if parent.get("type") not in ("slot_speed", "slot_stock"):
        errors.append(f"structur: {m['id']} → parent {pid} ({parent.get('type')}), ожидался slot_speed/stock")
    kind = m.get("props", {}).get("container_kind")
    if kind not in ("mufta", "stakan"):
        errors.append(f"structur: {m['id']} → container_kind={kind!r}, ожидалось mufta/stakan")
    if "zone" not in m.get("props", {}):
        warnings.append(f"structur: {m['id']} без zone")

# slot_fuse → slot_mufta (или slot_speed)
fuses = [n for n in nodes if n.get("type") == "slot_fuse"]
print(f"  slot_fuse: {len(fuses)}")
on_mufta = 0
on_speed = 0
for f in fuses:
    pid = f.get("props", {}).get("parent_id")
    parent = node_by_id.get(pid)
    if not parent:
        errors.append(f"structur: {f['id']} → parent {pid} не найден")
        continue
    ptype = parent.get("type")
    if ptype == "slot_mufta":
        on_mufta += 1
    elif ptype == "slot_speed":
        on_speed += 1
    else:
        errors.append(f"structur: {f['id']} → parent {pid} ({ptype}), ожидался slot_mufta/slot_speed")
print(f"    на муфте: {on_mufta}, на скоростемере: {on_speed}")

# ============ REFS ============
print(f"\n[refs.json]")

types = refs.get("device_types", [])
type_ids = [t["id"] for t in types]
dup_types = [i for i, c in Counter(type_ids).items() if c > 1]
if dup_types:
    errors.append(f"refs: дубли типов: {dup_types}")

fuse_types = [t for t in types if t["id"].startswith("FUSE_")]
print(f"  FUSE_* типов: {len(fuse_types)} (ожидалось 4)")
if len(fuse_types) != 4:
    errors.append(f"refs: FUSE_* типов {len(fuse_types)}, ожидалось 4")

cats = refs.get("equipment_categories", [])
print(f"  категорий: {len(cats)}")
if len(cats) != 8:
    warnings.append(f"refs: категорий {len(cats)}, ожидалось 8")

type_ids_set = set(type_ids)
RATINGS = {0.3, 0.5, 1, 2, 3, 4, 5, 10, 15}

# ============ DEVICES ============
print(f"\n[devices.json] приборов: {len(devs)}")

dup_devs = [i for i, c in Counter(dev_ids).items() if c > 1]
if dup_devs:
    errors.append(f"devices: дубли id: {dup_devs}")

slot_ids_set = set(node_ids)
for d in devs:
    tid = d.get("type_id")
    if tid not in type_ids_set:
        errors.append(f"devices: {d['id']} → type_id={tid} нет в refs")

    sid = d.get("slot_id")
    if sid and sid not in slot_ids_set:
        errors.append(f"devices: {d['id']} → slot_id={sid} нет в structur")

    if str(tid).startswith("FUSE_"):
        ra = d.get("props", {}).get("rating_a")
        if ra not in RATINGS:
            errors.append(f"devices: {d['id']} ({tid}) → rating_a={ra!r}, ожидалось из {sorted(RATINGS)}")
        if tid not in ("FUSE_PN_BK", "FUSE_PN_K", "FUSE_PB_BK", "FUSE_PB_K"):
            errors.append(f"devices: {d['id']} → type_id={tid}, ожидался FUSE_PN_BK/PN_K/PB_BK/PB_K")

fuse_devs = [d for d in devs if str(d.get("type_id", "")).startswith("FUSE_")]
print(f"  предохранителей: {len(fuse_devs)}")

# ============ ИТОГ ============
print("\n" + "=" * 60)
if errors:
    print(f"ОШИБКИ ({len(errors)}):")
    for e in errors:
        print(f"  ✗ {e}")
if warnings:
    print(f"\nПРЕДУПРЕЖДЕНИЯ ({len(warnings)}):")
    for w in warnings:
        print(f"  ⚠ {w}")
if not errors:
    print("✓ Данные валидны — можно переходить к коду (шаг 5)")
else:
    sys.exit(1)