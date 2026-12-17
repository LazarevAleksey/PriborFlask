# modules/speedometers/service.py
"""
Сервисный слой модуля speedometers.
Отвечает за сборку строк, фильтры, сортировку, поиск.
Не знает про HTTP (request, session).
"""

import re

from .logic import build_slots_view
from . import data as data_layer


def get_zone_labels(refs):
    """Возвращает словарь {zone_id: human_name} из refs."""
    sf = refs.get("slot_filters", {}).get("zone", {})
    return sf.get("options", {})


def natural_sort_key(s):
    """Разбивает строку на числа и текст для натуральной сортировки."""
    if not s:
        return []
    return [int(text) if text.isdigit() else text.lower()
            for text in re.split(r'(\d+)', str(s))]


def _device_location(d):
    """Человекочитаемое местоположение прибора."""
    state = d.get("state")
    if state == "Запас участка":
        return "запас"
    if state == "В КИП":
        return "КИП"
    if state == "Эксплуатация":
        return f"установлен ({d.get('slot_id', '')})"
    return state or "—"


def collect_rows():
    nodes = data_layer.load_structur().get("nodes", [])
    devices = data_layer.load_devices().get("devices", [])
    refs = data_layer.load_refs()
    device_types = refs.get("device_types", [])
    categories = {c["id"]: c["name"] for c in refs.get("equipment_categories", [])}
    zone_labels = get_zone_labels(refs)

    rows = build_slots_view(nodes, devices, device_types, zone_labels=zone_labels)

    # Серийники по типам (для select в модалке)
    serials_by_type = {}
    for d in devices:
        tid = d.get("type_id")
        s = d.get("serial")
        if tid and s:
            serials_by_type.setdefault(tid, []).append(s)
    for tid in serials_by_type:
        serials_by_type[tid] = sorted(set(serials_by_type[tid]))

    for r in rows:
        dtype = r.get("device_type")
        if dtype:
            r["category_name"] = categories.get(dtype.get("category_id"))
        else:
            r["category_name"] = None

        # Совместимые типы для слота
        slot_type = r["place"].get("type")
        compatible = [
            {"id": t["id"], "name": t["name"]}
            for t in device_types
            if slot_type in (t.get("allowed_slot_types") or [])
        ]
        r["compatible_types"] = compatible

        # Доступные приборы для замены (того же типа, кроме текущего)
        dev = r.get("device")
        current_type = dev.get("type_id") if dev else None
        available = []
        if current_type:
            for d in devices:
                if d.get("type_id") != current_type:
                    continue
                if dev and d["id"] == dev["id"]:
                    continue
                available.append({
                    "id": d["id"],
                    "serial": d.get("serial") or "",
                    "location": _device_location(d),
                    "state": d.get("state"),
                })
            available.sort(key=lambda x: natural_sort_key(x["serial"]))
        r["available_for_replace"] = available

    return rows, nodes, devices, refs, serials_by_type


# def collect_rows():
    # nodes = data_layer.load_structur().get("nodes", [])
    # devices = data_layer.load_devices().get("devices", [])
    # refs = data_layer.load_refs()
    # device_types = refs.get("device_types", [])
    # categories = {c["id"]: c["name"] for c in refs.get("equipment_categories", [])}
    # zone_labels = get_zone_labels(refs)

    # rows = build_slots_view(nodes, devices, device_types, zone_labels=zone_labels)
    
    ##Индекс типов: id → type
    # type_by_id = {t["id"]: t for t in device_types}

    # for r in rows:
        # dtype = r.get("device_type")
        # if dtype:
            # r["category_name"] = categories.get(dtype.get("category_id"))
        # else:
            # r["category_name"] = None

        ##Совместимые типы для слота
        # slot_type = r["place"].get("type")  # slot_speed / slot_fuse / ...
        # compatible = [
            # {"id": t["id"], "name": t["name"]}
            # for t in device_types
            # if slot_type in (t.get("allowed_slot_types") or [])
        # ]
        # r["compatible_types"] = compatible
        
    # all_serials = sorted({d.get("serial") for d in devices if d.get("serial")})
    ##Серийники по типам: {type_id: [serial, ...]}
    # serials_by_type = {}
    # for d in devices:
        # tid = d.get("type_id")
        # s = d.get("serial")
        # if tid and s:
            # serials_by_type.setdefault(tid, []).append(s)
    # for tid in serials_by_type:
        # serials_by_type[tid] = sorted(set(serials_by_type[tid]))
        
    # return rows, nodes, devices, refs, serials_by_type


def collect_filter_options(rows, refs, view="tree"):
    """Собрать доступные значения для фильтров."""
    zones, bunches, tracks, models, devices = set(), set(), set(), set(), set()
    zone_labels = get_zone_labels(refs)

    for r in rows:
        place = r.get("place") or {}
        props = place.get("props") or {}

        if r["row_type"] in ("device", "empty"):
            if props.get("zone"):
                zones.add(zone_labels.get(props["zone"], props["zone"]))
            if props.get("bunch") is not None:
                bunches.add(props["bunch"])
            if props.get("track") is not None:
                tracks.add(props["track"])

        dtype = r.get("device_type")
        if dtype and dtype.get("name"):
            if view == "tree":
                if dtype.get("category_id") == "speedometers":
                    models.add(dtype["name"])
            else:
                models.add(dtype["name"])

        if r["row_type"] == "device":
            devices.add(place.get("name"))
        elif r["row_type"] == "fuse":
            parent_id = r.get("parent_place_id")
            if parent_id:
                for r2 in rows:
                    if r2["row_type"] == "device" and r2["place"]["id"] == parent_id:
                        devices.add(r2["place"].get("name"))
                        break

    return {
        "zone": sorted(zones, key=lambda x: str(x)),
        "bunch": sorted([b for b in bunches if b is not None],
                        key=lambda x: int(x) if str(x).isdigit() else 999),
        "track": sorted([t for t in tracks if t is not None],
                        key=lambda x: int(x) if str(x).isdigit() else 999),
        "model": sorted(models),
        "device": sorted(devices),
    }


def apply_filters(rows, query_params, filters_def, refs, view="tree"):
    """Применить фильтры к строкам."""
    active = {}
    for key in filters_def:
        vals = query_params.getlist(key)
        if vals:
            active[key] = vals

    if not active:
        return rows

    result = []
    current_parent_visible = True
    zone_labels = get_zone_labels(refs)

    def row_matches(r):
        place = r.get("place") or {}
        props = place.get("props") or {}
        dtype = r.get("device_type") or {}

        if "zone" in active:
            row_zone_ru = zone_labels.get(props.get("zone"), props.get("zone"))
            if row_zone_ru not in active["zone"]:
                return False
        if "bunch" in active and str(props.get("bunch")) not in [str(v) for v in active["bunch"]]:
            return False
        if "track" in active and str(props.get("track")) not in [str(v) for v in active["track"]]:
            return False
        if "status" in active and r["status"] not in active["status"]:
            return False
        if "kip" in active and r["kip_status"] not in active["kip"]:
            return False

        if "model" in active:
            if view == "flat":
                if dtype.get("name") not in active["model"]:
                    return False
            else:
                if r["row_type"] == "device" and dtype.get("name") not in active["model"]:
                    return False

        return True

    for r in rows:
        if r["row_type"] in ("device", "empty"):
            if row_matches(r):
                current_parent_visible = True
                result.append(r)
            else:
                current_parent_visible = False
        elif r["row_type"] == "fuse":
            if view == "flat":
                if row_matches(r):
                    result.append(r)
            else:
                if current_parent_visible and row_matches(r):
                    result.append(r)

    return result


def sort_rows(rows, sort_field, sort_dir, view="tree"):
    """Сортирует строки по выбранному полю."""
    if not sort_field or sort_dir not in ("asc", "desc"):
        return rows

    def get_value(r):
        place = r.get("place") or {}
        dtype = r.get("device_type") or {}
        rt = r["row_type"]

        # Поля, которые есть у всех строк (включая empty)
        if sort_field == "zone":
            return r.get("zone_display", "")
        if sort_field == "place":
            return natural_sort_key(place.get("id", ""))
        if sort_field == "status":
            return r.get("status", "")

        # Поля, которые есть только у device/fuse (у empty — заглушки)
        if rt == "empty":
            if sort_field == "kip_status":
                return 4
            if sort_field == "kip_last":
                return "0000-00-00"
            if sort_field == "kip_next":
                return "9999-99-99"
            return ""

        if sort_field == "model":
            return dtype.get("name", "")
        if sort_field == "kip_status":
            order = {"overdue": 0, "warn": 1, "ok": 2, "empty": 3}
            return order.get(r.get("kip_status"), 4)
        if sort_field == "kip_last":
            return r.get("device", {}).get("kip_last", "0000-00-00") if r.get("device") else "0000-00-00"
        if sort_field == "kip_next":
            kip_next = r.get("kip_next")
            if kip_next and "." in kip_next:
                parts = kip_next.split(".")
                return f"{parts[2]}-{parts[1]}-{parts[0]}"
            return kip_next or "9999-99-99"
        return ""

    
    if view == "flat":
        parents = [r for r in rows if r["row_type"] in ("device", "empty")]
        children = [r for r in rows if r["row_type"] == "fuse"]

        parents.sort(key=get_value, reverse=(sort_dir == "desc"))

        result = []
        for p in parents:
            result.append(p)
            pid = p["place"]["id"]
            for c in children:
                if c.get("parent_place_id") == pid:
                    result.append(c)
        return result
    else:
        return sorted(rows, key=get_value, reverse=(sort_dir == "desc"))


def apply_search(rows, query, view="tree"):
    """Фильтрует строки по текстовому запросу."""
    if not query:
        return rows

    query = query.lower().strip()
    result = []
    current_parent_visible = True

    for r in rows:
        place = r.get("place") or {}
        props = place.get("props") or {}
        device = r.get("device") or {}
        dtype = r.get("device_type") or {}
        chain = r.get("chain", [])

        search_str = " ".join(filter(None, [
            place.get("name", ""),
            device.get("serial", ""),
            dtype.get("name", ""),
            " ".join(chain) if chain else "",
            r.get("zone_display", ""),
            str(props.get("zone", "")),
            str(props.get("bunch", "")),
            str(props.get("track", "")),
        ])).lower()

        is_match = query in search_str

        if r["row_type"] in ("device", "empty"):
            if is_match:
                current_parent_visible = True
                result.append(r)
            else:
                current_parent_visible = False
        elif r["row_type"] == "fuse":
            if view == "flat":
                if is_match:
                    result.append(r)
            else:
                if current_parent_visible or is_match:
                    result.append(r)

    return result