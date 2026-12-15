# modules/fuses/routes.py
import json
from pathlib import Path
from flask import jsonify, render_template, request, redirect, url_for, flash
from . import fuses_bp
from .logic import build_fuses_registry


def _load(path):
    with Path(path).open(encoding="utf-8") as f:
        return json.load(f)


def _collect_filter_options(rows, nodes, refs):
    zones, forms, ratings, controls, states, devices = set(), set(), set(), set(), set(), set()

    # 1. Берем ВСЕ зоны из справочника (slot_filters)
    zone_options = refs.get("slot_filters", {}).get("zone", {}).get("options", {})
    for z_key, z_name in zone_options.items():
        zones.add(z_name)

    # 2. Собираем устройства из структуры
    for n in nodes:
        if n.get("type") == "slot_speed":
            devices.add(n.get("name"))
            
    # 3. Собираем остальные опции из предохранителей
    for r in rows:
        if r.get("form") and r["form"] != "—":
            forms.add(r["form"])
        if r.get("rating") is not None:
            ratings.add(r["rating"])
        if r.get("control"):
            controls.add(r["control"])
        if r.get("status"):
            states.add(r["status"])

    return {
        "zone": sorted(zones),
        "form": sorted(forms),
        "rating": sorted(ratings, key=lambda x: float(x)),
        "control": sorted(controls),
        "state": sorted(states),
        "device": sorted(devices),
    }


def _apply_filters(rows, args, filters_def):
    active = {k: args.getlist(k) for k in filters_def if args.getlist(k)}
    if not active:
        return rows

    result = []
    for r in rows:
        match = True
        
        if "zone" in active and r.get("zone") not in active["zone"]:
            match = False
        if "form" in active and r.get("form") not in active["form"]:
            match = False
        if "rating" in active and str(r.get("rating")) not in active["rating"]:
            match = False
        if "control" in active and r.get("control") not in active["control"]:
            match = False
        if "state" in active and r.get("status") not in active["state"]:
            match = False
        if "device" in active:
            chain_name = r.get("chain")[0] if r.get("chain") else None
            if chain_name not in active["device"]:
                match = False
                
        if match:
            result.append(r)

    return result


@fuses_bp.route("/registry/fuses", methods=["GET"])
def registry_fuses():
    nodes = _load("structur.json").get("nodes", [])
    devices = _load("data/devices.json").get("devices", [])
    refs = _load("data/refs.json")
    device_types = refs.get("device_types", [])
    categories = {c["id"]: c["name"] for c in refs.get("equipment_categories", [])}
    filters_def = refs.get("filters", {}).get("registry_fuses", {})

    # 1. Собираем полный список
    rows = build_fuses_registry(devices, nodes, device_types, categories)
    
    # 2. Собираем опции для выпадающих списков ДО фильтрации
    filter_options = _collect_filter_options(rows, nodes, refs) 
    
    # 3. Применяем фильтры
    rows = _apply_filters(rows, request.args, filters_def)
    
    # 4. Текущие значения для подсветки в фильтрах
    current_filters = {k: request.args.getlist(k) for k in filters_def}

    if request.args.get("format") == "json":
        return jsonify({"count": len(rows), "rows": rows})

    return render_template(
        "fuses_registry.html",
        rows=rows,
        total_count=len(rows),
        filters_def=filters_def,
        current_filters=current_filters,
        filter_options=filter_options,
    )

@fuses_bp.route("/registry/fuses/remove", methods=["POST"])
def remove_fuse():
    device_id = request.form.get("device_id")
    if not device_id:
        flash("Не передан ID прибора", "error")
        return redirect(url_for("fuses.registry_fuses"))

    # Читаем данные
    devices_data = _load("data/devices.json")
    devices = devices_data.get("devices", [])
    
    # Находим прибор
    dev = next((d for d in devices if d["id"] == device_id), None)
    if not dev:
        flash("Прибор не найден", "error")
        return redirect(url_for("fuses.registry_fuses"))

    # Меняем статус и отвязываем от слота
    dev["state"] = "Запас участка"
    dev["loc"] = "STOCK_UCH"
    dev["slot_id"] = ""

    # Сохраняем (предполагается, что в storage.py есть функция сохранения или мы пишем напрямую)
    # Если у вас есть storage.save_devices(), используйте его. Иначе:
    with Path("data/devices.json").open("w", encoding="utf-8") as f:
        json.dump(devices_data, f, ensure_ascii=False, indent=2)

    flash("Предохранитель снят и отправлен в запас", "success")
    return redirect(url_for("fuses.registry_fuses"))
    
@fuses_bp.route("/registry/fuses/install", methods=["GET"])
def install_fuse_form():
    device_id = request.args.get("device_id")
    if not device_id:
        return "Не передан ID прибора", 400

    # Загружаем данные
    devices = _load("data/devices.json").get("devices", [])
    nodes = _load("structur.json").get("nodes", [])
    
    dev = next((d for d in devices if d["id"] == device_id), None)
    if not dev:
        return "Прибор не найден", 404

    # Ищем свободные слоты для предохранителей (slot_fuse)
    occupied = {d["slot_id"] for d in devices if d.get("slot_id")}
    
    # Собираем свободные слоты
    free_slots = []
    node_by_id = {n["id"]: n for n in nodes}
    
    for n in nodes:
        if n.get("type") == "slot_fuse" and n["id"] not in occupied:
            # Поднимаемся вверх до скоростемера, чтобы показать понятный путь
            parent = node_by_id.get(n.get("parent_id") or n.get("props", {}).get("parent_id"))
            if parent and parent.get("type") == "slot_mufta":
                speed_slot = node_by_id.get(parent.get("parent_id"))
                if speed_slot:
                    free_slots.append({
                        "slot_id": n["id"],
                        "label": f"{speed_slot.get('name')} › {parent.get('name')} › {n.get('name')}"
                    })

    # Рендерим страницу выбора слота (создадим шаблон ниже)
    return render_template("fuses_install.html", device=dev, free_slots=free_slots)


@fuses_bp.route("/registry/fuses/install", methods=["POST"])
def install_fuse():
    device_id = request.form.get("device_id")
    slot_id = request.form.get("slot_id")
    
    if not device_id or not slot_id:
        flash("Не выбран прибор или слот", "error")
        return redirect(url_for("fuses.registry_fuses"))

    devices_data = _load("data/devices.json")
    devices = devices_data.get("devices", [])
    
    dev = next((d for d in devices if d["id"] == device_id), None)
    if not dev:
        flash("Прибор не найден", "error")
        return redirect(url_for("fuses.registry_fuses"))

    # Меняем статус и привязываем к слоту
    dev["state"] = "Эксплуатация"
    dev["loc"] = ""
    dev["slot_id"] = slot_id

    with Path("data/devices.json").open("w", encoding="utf-8") as f:
        json.dump(devices_data, f, ensure_ascii=False, indent=2)

    flash("Предохранитель успешно установлен", "success")
    return redirect(url_for("fuses.registry_fuses"))