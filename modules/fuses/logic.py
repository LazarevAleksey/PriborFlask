# modules/fuses/logic.py
"""
Сборка плоского списка для вкладки «Реестр → Предохранители».
Строка = прибор-предохранитель. Плюс цепочка (ancestor → mufta → slot).
"""

def find_node_by_id(nodes, node_id):
    for n in nodes:
        if n["id"] == node_id:
            return n
    return None

def build_fuses_registry(devices, structur_nodes, device_types, categories):
    type_by_id = {t["id"]: t for t in device_types}
    node_by_id = {n["id"]: n for n in structur_nodes}
    fuse_type_ids = {tid for tid in type_by_id if tid.startswith("FUSE_")}

    result = []
    for dev in devices:
        tid = dev.get("type_id")
        if tid not in fuse_type_ids:
            continue

        dtype = type_by_id.get(tid, {})
        slot_id = dev.get("slot_id")
        
        chain = []
        ancestor_id = None
        zone = None

        if slot_id:
            slot = node_by_id.get(slot_id)
            if slot:
                chain.append(slot.get("name", slot_id))
                current = slot
                while current:
                    pid = current.get("parent_id") or current.get("props", {}).get("parent_id")
                    if not pid:
                        break
                    parent = node_by_id.get(pid)
                    if not parent:
                        break
                    chain.append(parent.get("name", pid))
                    current = parent
                    if parent.get("type") in ("slot_speed", "slot_stock"):
                        ancestor_id = parent["id"]
                        zone = parent.get("props", {}).get("zone")
                        break
            chain.reverse()

        form = "ПН" if "PN" in tid else ("ПБ" if "PB" in tid else "—")
        control = "с" if tid.endswith("_K") else "без"
        rating = dev.get("props", {}).get("rating_a")

        # Сразу формируем плоскую строку для шаблона и JSON
        result.append({
            "device_id": dev["id"],
            "type_id": tid,
            "type_name": dtype.get("name", "—"),
            "category_name": categories.get(dtype.get("category_id")),
            "serial": dev.get("serial"),
            "form": form,
            "rating": rating,
            "control": control,
            "chain": chain,
            "zone": zone,
            "status": dev.get("state", "free"),
        })

    result.sort(key=lambda r: (r["chain"][0] if r["chain"] else "", r["chain"][-1] if r["chain"] else "", r["serial"] or ""))
    return result