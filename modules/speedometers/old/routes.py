# modules/speedometers/routes.py
import json
import os
import re
from pathlib import Path
from flask import jsonify, render_template, request
from . import speedometers_bp
from .logic import build_slots_view
from datetime import datetime
from flask import flash, redirect, url_for, session
from auth import login_required, role_required

PENDING_PATH = "data/pending.json"
EVENTS_PATH = "data/events.json"


def _load(path):
    with Path(path).open(encoding="utf-8") as f:
        return json.load(f)


def _get_zone_labels(refs):
    """Возвращает словарь {zone_id: human_name} из refs."""
    sf = refs.get("slot_filters", {}).get("zone", {})
    return sf.get("options", {})


def _natural_sort_key(s):
    """Разбивает строку на числа и текст для натуральной сортировки."""
    if not s:
        return []
    # Ищем все числа в строке (например, из speed_stp_05 достанет 05)
    return [int(text) if text.isdigit() else text.lower() for text in re.split(r'(\d+)', str(s))]


def _collect_rows():
    nodes = _load("structur.json").get("nodes", [])
    devices = _load("data/devices.json").get("devices", [])
    refs = _load("data/refs.json")
    device_types = refs.get("device_types", [])
    categories = {c["id"]: c["name"] for c in refs.get("equipment_categories", [])}

    rows = build_slots_view(nodes, devices, device_types)

    for r in rows:
        dtype = r.get("device_type")
        if dtype:
            r["category_name"] = categories.get(dtype.get("category_id"))
        else:
            r["category_name"] = None

    return rows, nodes, devices, refs


def _collect_filter_options(rows, refs, view="tree"):
    zones, bunches, tracks, models, devices = set(), set(), set(), set(), set()
    zone_labels = _get_zone_labels(refs)

    for r in rows:
        place = r.get("place") or {}
        props = place.get("props") or {}

        # Зоны, пучки, пути (для скоростемеров и пустых мест)
        if r["row_type"] in ("device", "empty"):
            if props.get("zone"):
                zones.add(zone_labels.get(props["zone"], props["zone"]))
            if props.get("bunch") is not None:
                bunches.add(props["bunch"])
            if props.get("track") is not None:
                tracks.add(props["track"])

        # Модели приборов
        dtype = r.get("device_type")
        if dtype and dtype.get("name"):
            # В режиме "дерево" показываем только модели скоростемеров.
            # В режиме "плоская" — все модели (и скоростемеры, и предохранители).
            if view == "tree":
                if dtype.get("category_id") == "speedometers":
                    models.add(dtype["name"])
            else:
                models.add(dtype["name"])

        # Имена устройств (скоростемеров)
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
        # Сортируем числовые значения как числа (с приведением к int, если это возможно)
        "bunch": sorted([b for b in bunches if b is not None], key=lambda x: int(x) if str(x).isdigit() else 999),
        "track": sorted([t for t in tracks if t is not None], key=lambda x: int(x) if str(x).isdigit() else 999),
        "model": sorted(models),
        "device": sorted(devices),
    }


def _apply_filters(rows, query_params, filters_def, refs, view="tree"):
    active = {}
    for key in filters_def:
        vals = query_params.getlist(key)
        if vals:
            active[key] = vals

    if not active:
        return rows

    result = []
    current_parent_visible = True
    zone_labels = _get_zone_labels(refs)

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
        
        # Фильтр по модели
        if "model" in active:
            # Если мы в плоском режиме, проверяем модель у КАЖДОЙ строки
            if view == "flat":
                if dtype.get("name") not in active["model"]:
                    return False
            else:
                # В режиме дерева проверяем только у скоростемеров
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
                # В дереве — если родитель виден И ребёнок проходит фильтр
                if current_parent_visible and row_matches(r):
                    result.append(r)
                    
        # elif r["row_type"] == "fuse":
            # if view == "flat":
                ##В плоском режиме предохранители независимы от родителя
                # if row_matches(r):
                    # result.append(r)
            # else:
                ##В режиме дерева — только если родитель виден
                # if current_parent_visible:
                    # result.append(r)

    return result


def _sort_rows(rows, sort_field, sort_dir, view="tree"):
    """Сортирует строки по выбранному полю, сохраняя группировку в плоском режиме."""
    if not sort_field or sort_dir not in ("asc", "desc"):
        return rows

    def get_value(r):
        """Возвращает значение для сортировки для одной строки."""
        # Для empty — специальные значения для каждого поля
        if r["row_type"] == "empty":
            if sort_field == "kip_status":
                return 4  # в конец
            if sort_field == "kip_last":
                return "0000-00-00"
            if sort_field == "kip_next":
                return "9999-99-99"
            if sort_field == "place":
                return _natural_sort_key(r.get("place", {}).get("id", ""))
            return ""

        place = r.get("place") or {}
        dtype = r.get("device_type") or {}
        if sort_field == "zone":
            return r.get("zone_display", "")
        elif sort_field == "model":
            return dtype.get("name", "")
        elif sort_field == "status":
            return r.get("status", "")
        elif sort_field == "place":
            return _natural_sort_key(place.get("id", ""))
        elif sort_field == "kip_status":
            order = {"overdue": 0, "warn": 1, "ok": 2, "empty": 3}
            return order.get(r.get("kip_status"), 4)
        elif sort_field == "kip_last":
            return r.get("device", {}).get("kip_last", "0000-00-00") if r.get("device") else "0000-00-00"
        elif sort_field == "kip_next":
            kip_next = r.get("kip_next")
            if kip_next and "." in kip_next:
                parts = kip_next.split(".")
                return f"{parts[2]}-{parts[1]}-{parts[0]}"
            return kip_next or "9999-99-99"
        return ""

    # def get_value(r):
        # """Возвращает значение для сортировки для одной строки."""
        # if r["row_type"] == "empty":
            # return ""
        # place = r.get("place") or {}
        # dtype = r.get("device_type") or {}
        # if sort_field == "zone":
            # return r.get("zone_display", "")
        # elif sort_field == "model":
            # return dtype.get("name", "")
        # elif sort_field == "status":
            # return r.get("status", "")
        # elif sort_field == "place":
            # return _natural_sort_key(place.get("id", ""))
        # elif sort_field == "kip_status":
            # order = {"overdue": 0, "warn": 1, "ok": 2, "empty": 3}
            # return order.get(r.get("kip_status"), 4)
        # elif sort_field == "kip_last":
            # return r.get("device", {}).get("kip_last", "0000-00-00") if r.get("device") else "0000-00-00"
        # elif sort_field == "kip_next":
            # kip_next = r.get("kip_next")
            # if kip_next and "." in kip_next:
                # parts = kip_next.split(".")
                # return f"{parts[2]}-{parts[1]}-{parts[0]}"
            # return kip_next or "9999-99-99"
        # return ""

    if view == "flat":
        # 1. Отделяем "родителей" (device, empty) и "детей" (fuse)
        parents = [r for r in rows if r["row_type"] in ("device", "empty")]
        children = [r for r in rows if r["row_type"] == "fuse"]
        
        # 2. Сортируем родителей по выбранному полю
        parents.sort(key=get_value, reverse=(sort_dir == "desc"))
        
        # 3. Собираем результат: для каждого родителя добавляем его детей (из исходного списка, в исходном порядке)
        result = []
        for p in parents:
            result.append(p)
            pid = p["place"]["id"]
            # Ищем детей этого родителя среди всех детей
            for c in children:
                if c.get("parent_place_id") == pid:
                    result.append(c)
        return result
    else:
        # В режиме дерева просто сортируем все строки по значению
        return sorted(rows, key=get_value, reverse=(sort_dir == "desc"))


@speedometers_bp.route("/speedometers/slots", methods=["GET"])
def slots_view():
    rows, nodes, devices, refs = _collect_rows()
    filters_def = refs.get("filters", {}).get("devices_slots", {})

    view = request.args.get("view", "tree")
    filter_options = _collect_filter_options(rows, refs, view)

    zone_labels = _get_zone_labels(refs)
    for r in rows:
        zone_id = r["place"].get("props", {}).get("zone")
        r["zone_display"] = zone_labels.get(zone_id, zone_id) if zone_id else "—"

    # Применяем фильтры
    rows = _apply_filters(rows, request.args, filters_def, refs, view)
    search_query = request.args.get("q", "").strip()
    rows = _apply_search(rows, search_query, view)
    
    # --- СОРТИРОВКА ---
    sort_field = request.args.get("sort", "")
    sort_dir = request.args.get("dir", "asc")
    # rows = _sort_rows(rows, sort_field, sort_dir)
    rows = _sort_rows(rows, sort_field, sort_dir, view)

    # Сборка цепочки для плоского вида
    if view == "flat":
        node_by_id = {n["id"]: n for n in nodes}
        for r in rows:
            if r["row_type"] == "fuse":
                chain = []
                current = r["place"]
                while current:
                    chain.append(current.get("name", current["id"]))
                    pid = current.get("parent_id") or current.get("props", {}).get("parent_id")
                    if not pid: break
                    current = node_by_id.get(pid)
                chain.reverse()
                r["chain"] = chain

    current_filters = {k: request.args.getlist(k) for k in filters_def}

    return render_template(
        "speedometers_slots.html",
        rows=rows,
        total_count=len(rows),
        filters_def=filters_def,
        current_filters=current_filters,
        filter_options=filter_options,
        view=view,
        sort_field=sort_field,
        sort_dir=sort_dir      
    )
    

def _apply_search(rows, query, view="tree"):
    """Фильтрует строки по текстовому запросу."""
    if not query:
        return rows
    
    query = query.lower().strip()
    result = []
    current_parent_visible = True

    for r in rows:
        place = r.get("place") or {}
        device = r.get("device") or {}
        dtype = r.get("device_type") or {}
        chain = r.get("chain", [])
        
        # Собираем все текстовые поля для поиска
        search_str = " ".join(filter(None, [
            place.get("name", ""),
            device.get("serial", ""),
            dtype.get("name", ""),
            " ".join(chain) if chain else "",
            r.get("zone_display", ""),
        ])).lower()
    
        is_match = query in search_str

        if r["row_type"] in ("device", "empty"):
            if is_match:
                current_parent_visible = True
                result.append(r)
            else:
                current_parent_visible = False
        elif r["row_type"] == "fuse":
            # В плоском режиме предохранитель ищется сам по себе
            if view == "flat":
                if is_match:
                    result.append(r)
            else:
                # В дереве: если родитель найден — показываем, или если сам предохранитель подходит
                if current_parent_visible or is_match:
                    result.append(r)

    return result
    
 
def _load_pending():
    with Path(PENDING_PATH).open(encoding="utf-8") as f:
        return json.load(f)


def _save_pending(data):
    with Path(PENDING_PATH).open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _append_event(kind, device_id, user, **extra):
    """Добавить событие в events.json."""
    events_data = {"events": []}
    if Path(EVENTS_PATH).exists():
        with Path(EVENTS_PATH).open(encoding="utf-8") as f:
            events_data = json.load(f)
    events_data.setdefault("events", []).append({
        "kind": kind,
        "device_id": device_id,
        "user": user,
        "ts": datetime.now().isoformat(),
        **extra
    })
    with Path(EVENTS_PATH).open("w", encoding="utf-8") as f:
        json.dump(events_data, f, ensure_ascii=False, indent=2)


def _save_devices(data):
    with Path("data/devices.json").open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _find_device(device_id):
    data = _load("data/devices.json")
    for d in data.get("devices", []):
        if d["id"] == device_id:
            return d, data
    return None, data


# ===== СВЕРКА =====

@speedometers_bp.route("/speedometers/verify/<device_id>", methods=["GET"])
@login_required
def verify_form(device_id):
    """Страница сверки (модалка будет открываться через JS, но на всякий случай — страница)."""
    dev, _ = _find_device(device_id)
    if not dev:
        flash("Прибор не найден", "error")
        return redirect(url_for("speedometers.slots_view"))
    
    refs = _load("data/refs.json")
    dtype = next((t for t in refs.get("device_types", []) if t["id"] == dev.get("type_id")), None)
    
    return render_template(
        "speedometers_verify.html",
        device=dev,
        device_type=dtype,
    )


@speedometers_bp.route("/speedometers/verify_ok", methods=["POST"])
@login_required
def verify_ok():
    device_id = request.form.get("device_id")
    dev, data = _find_device(device_id)
    if not dev:
        flash("Прибор не найден", "error")
        return redirect(url_for("speedometers.slots_view"))
    
    user = session.get("fio", "unknown")
    dev["last_verified_at"] = datetime.now().strftime("%Y-%m-%d")
    dev["last_verified_by"] = user
    dev["verify_status"] = None  # сбрасываем «не найден», если был
    
    _save_devices(data)
    _append_event("verify_ok", device_id, user)
    flash(f"Прибор {device_id} подтверждён", "success")
    # return redirect(url_for("speedometers.slots_view"))
    return_url = request.form.get("return_url")
    return redirect(request.referrer or url_for("speedometers.slots_view"))


@speedometers_bp.route("/speedometers/verify_mismatch", methods=["POST"])
@login_required
def verify_mismatch():
    device_id = request.form.get("device_id")
    dev, data = _find_device(device_id)
    if not dev:
        flash("Прибор не найден", "error")
        return redirect(url_for("speedometers.slots_view"))
    
    user = session.get("fio", "unknown")
    role = session.get("role", "")
    
    # Собираем изменения
    changes = {}
    for field in ("type_id", "serial", "year", "kip_last"):
        new_val = request.form.get(field, "").strip()
        old_val = dev.get(field)
        if new_val and str(new_val) != str(old_val):
            changes[field] = {"old": old_val, "new": new_val}
    
    if not changes:
        flash("Нет изменений", "info")
        return redirect(url_for("speedometers.slots_view"))
    
    if role in ("kip", "admin"):
        # Сразу применяем
        for field, vals in changes.items():
            dev[field] = vals["new"]
        dev["last_verified_at"] = datetime.now().strftime("%Y-%m-%d")
        dev["last_verified_by"] = user
        _save_devices(data)
        _append_event("verify_mismatch", device_id, user, applied=True, changes=changes)
        flash(f"Изменения применены ({len(changes)} шт.)", "success")
    else:
        # В pending
        pending_data = _load_pending()
        pending_data.setdefault("pending", []).append({
            "id": f"pend-{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "device_id": device_id,
            "changes": changes,
            "by": user,
            "ts": datetime.now().isoformat(),
        })
        _save_pending(pending_data)
        _append_event("verify_mismatch", device_id, user, applied=False, changes=changes)
        flash(f"Изменения отправлены на подтверждение ({len(changes)} шт.)", "warning")
    return_url = request.form.get("return_url")
    return redirect(request.referrer or url_for("speedometers.slots_view"))
    # return redirect(url_for("speedometers.slots_view"))


@speedometers_bp.route("/speedometers/verify_not_found", methods=["POST"])
@login_required
def verify_not_found():
    device_id = request.form.get("device_id")
    dev, data = _find_device(device_id)
    if not dev:
        flash("Прибор не найден", "error")
        return redirect(url_for("speedometers.slots_view"))
    
    user = session.get("fio", "unknown")
    dev["verify_status"] = "not_found"
    dev["last_verified_at"] = datetime.now().strftime("%Y-%m-%d")
    dev["last_verified_by"] = user
    _save_devices(data)
    _append_event("verify_not_found", device_id, user)
    flash(f"Прибор {device_id} помечен как «Не найден»", "warning")
    # return redirect(url_for("speedometers.slots_view"))
    return_url = request.form.get("return_url")
    return redirect(request.referrer or url_for("speedometers.slots_view"))

# ===== PENDING =====

@speedometers_bp.route("/speedometers/pending", methods=["GET"])
@login_required
@role_required(["kip", "admin"])
def pending_list():
    data = _load_pending()
    return render_template("speedometers_pending.html", pending=data.get("pending", []))


@speedometers_bp.route("/speedometers/pending/<pending_id>/approve", methods=["POST"])
@login_required
@role_required(["kip", "admin"])
def pending_approve(pending_id):
    data = _load_pending()
    user = session.get("fio", "unknown")
    
    item = next((p for p in data.get("pending", []) if p["id"] == pending_id), None)
    if not item:
        flash("Правка не найдена", "error")
        return redirect(url_for("speedometers.pending_list"))
    
    # Применяем
    dev, devices_data = _find_device(item["device_id"])
    if dev:
        for field, vals in item["changes"].items():
            dev[field] = vals["new"]
        dev["last_verified_at"] = datetime.now().strftime("%Y-%m-%d")
        dev["last_verified_by"] = user
        _save_devices(devices_data)
        _append_event("pending_approved", item["device_id"], user, changes=item["changes"])
        flash("Правка применена", "success")
    
    # Удаляем из pending
    data["pending"] = [p for p in data["pending"] if p["id"] != pending_id]
    _save_pending(data)
    return redirect(url_for("speedometers.pending_list"))


@speedometers_bp.route("/speedometers/pending/<pending_id>/reject", methods=["POST"])
@login_required
@role_required(["kip", "admin"])
def pending_reject(pending_id):
    data = _load_pending()
    user = session.get("fio", "unknown")
    
    item = next((p for p in data.get("pending", []) if p["id"] == pending_id), None)
    if item:
        _append_event("pending_rejected", item["device_id"], user, changes=item["changes"])
    
    data["pending"] = [p for p in data.get("pending", []) if p["id"] != pending_id]
    _save_pending(data)
    flash("Правка отклонена", "info")
    return redirect(url_for("speedometers.pending_list"))