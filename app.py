import os
import json
from datetime import date, datetime
from flask import Flask, render_template, request, redirect, url_for, flash, abort, jsonify, session
from storage import Storage
import rules
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from users_logic import users_bp, get_users
from auth import login_required, role_required, init_auth
from modules.speedometers import speedometers_bp
from modules.fuses import fuses_bp


BASE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE, "data")
BACKUP_DIR = os.path.join(BASE, "backup")
ATTACH_DIR = os.path.join(BASE, "attachments")

app = Flask(__name__, static_folder='static')
app.secret_key = "alpha-secret-key-change-me"
app.register_blueprint(users_bp)
app.register_blueprint(fuses_bp)
store = Storage(DATA_DIR, BACKUP_DIR, ATTACH_DIR)
init_auth(app)
# --- Регистрация Blueprint'ов ---

app.register_blueprint(speedometers_bp)

# ---------- ХЕЛПЕРЫ ДЛЯ ЧТЕНИЯ/ЗАПИСИ ----------
def get_devices():
    return store.read("devices").get("devices", [])

def save_devices(devices_list):
    data = store.read("devices")
    data["devices"] = devices_list
    store.write("devices", data)

def get_events():
    return store.read("events")

def save_events(data):
    store.write("events", data)

def get_refs():
    return store.read("refs")

@app.context_processor
def inject_globals():
    return {
        "now_iso": datetime.now().strftime("%Y-%m-%d"),
        "kind_names": {} # Оставили для совместимости, если где-то используется
    }

# ---------- СВОДКА ----------
@app.route("/")
@login_required
def summary():
    devices = get_devices()
    refs = get_refs()
    s = rules.summary(devices, refs)
    
    # Считаем статистику по зонам
    nodes = get_structure()
    zone_stats = {}
    for n in nodes:
        if n["type"] == "slot_speed":
            zone = n.get("props", {}).get("zone", "unknown")
            if zone not in zone_stats:
                zone_stats[zone] = {"total": 0, "occupied": 0}
            zone_stats[zone]["total"] += 1
            if any(d.get("slot_id") == n["id"] for d in devices):
                zone_stats[zone]["occupied"] += 1
                
    s["zone_stats"] = zone_stats
    return render_template("summary.html", devices=devices, refs=refs, s=s, active="summary")
# @app.route("/")
# @login_required
# def summary():
    # devices = get_devices()
    # refs = get_refs()
    # s = rules.summary(devices, refs)
    # return render_template("summary.html", devices=devices, refs=refs, s=s, active="summary")

# ---------- РЕЕСТР ----------
@app.route("/registry")
@login_required
def registry():
    devices = get_devices()
    refs = get_refs()
    ftype = request.args.get("type", "")
    fstate = request.args.get("state", "")
    fpilot = request.args.get("pilot", "")
    rows = rules.filter_devices(devices, refs, ftype, fstate, fpilot)
    
    # Загрузка слотов для отображения имён
    nodes = get_structure()
    slot_names = {n["id"]: n.get("name", n["id"]) for n in nodes}
    
    return render_template("registry.html", devices=devices, refs=refs, rows=rows,
                           ftype=ftype, fstate=fstate, fpilot=fpilot, 
                           slot_names=slot_names, active="registry")

# ---------- ЗАМЕНА ----------
@app.route("/swap", methods=["GET", "POST"])
@login_required
def swap():
    devices = get_devices()
    events_data = get_events()
    
    if request.method == "POST":
        who = session.get('fio', 'Неизвестный')
        try:
            rules.do_swap(devices, events_data, request.form, who)
            save_devices(devices)
            save_events(events_data)
            flash("Замена проведена", "ok")
            return redirect(url_for("registry"))
        except rules.RuleError as e:
            flash(str(e), "err")
            
    return render_template("swap_form.html", devices=devices, active="swap",
                           today=date.today().isoformat())

# ---------- КИП: ОТПРАВКА ----------
@app.route("/devices/<dev_id>/kip", methods=["POST"])
@login_required
def kip_send(dev_id):
    devices = get_devices()
    events_data = get_events()
    who = session.get('fio', 'Неизвестный')
    try:
        rules.kip_send(devices, events_data, dev_id, request.form.get("date") or date.today().isoformat(), who)
        save_devices(devices)
        save_events(events_data)
        flash("Прибор отправлен в КИП", "ok")
    except rules.RuleError as e:
        flash(str(e), "err")
    return redirect(request.referrer or url_for("registry"))

# ---------- КИП: ВОЗВРАТ ----------
@app.route("/devices/<dev_id>/kip/return", methods=["GET", "POST"])
@login_required
def kip_return(dev_id):
    devices = get_devices()
    events_data = get_events()
    
    if request.method == "POST":
        who = session.get('fio', 'Неизвестный')
        try:
            rules.kip_return(devices, events_data, dev_id, request.form, who)
            save_devices(devices)
            save_events(events_data)
            flash("Прибор возвращён из КИП", "ok")
            return redirect(url_for("registry"))
        except rules.RuleError as e:
            flash(str(e), "err")
            
    dev = rules.dev_of(devices, dev_id)
    if not dev: abort(404)
    
    return render_template("kip_return_form.html", devices=devices, dev=dev, active="registry",
                           today=date.today().isoformat())

# ---------- ДОБАВИТЬ ПРИБОР ----------
@app.route("/devices/new", methods=["GET", "POST"])
@login_required
def device_new():
    devices = get_devices()
    refs = get_refs()
    events_data = get_events()
    
    if request.method == "POST":
        who = session.get('fio', 'Неизвестный')
        try:
            rules.add_device(devices, events_data, refs, request.form, who)
            save_devices(devices)
            save_events(events_data)
            flash("Прибор добавлен", "ok")
            return redirect(url_for("registry"))
        except rules.RuleError as e:
            flash(str(e), "err")
            
    return render_template("device_form.html", devices=devices, refs=refs, active="registry")

# ---------- СПИСАНИЕ ----------
@app.route("/devices/<dev_id>/writeoff", methods=["GET", "POST"])
@login_required
def writeoff(dev_id):
    devices = get_devices()
    events_data = get_events()
    
    if request.method == "POST":
        who = session.get('fio', 'Неизвестный')
        try:
            rules.write_off(devices, events_data, dev_id, request.form, who)
            save_devices(devices)
            save_events(events_data)
            flash("Прибор списан", "ok")
            return redirect(url_for("registry"))
        except rules.RuleError as e:
            flash(str(e), "err")
            
    dev = rules.dev_of(devices, dev_id)
    if not dev: abort(404)
    return render_template("writeoff_form.html", dev=dev, active="registry",
                           today=date.today().isoformat())

# ---------- СОБЫТИЯ ----------
@app.route("/events")
@login_required
def events():
    events_data = get_events()
    devices = get_devices()
    fkind = request.args.get("kind", "")
    
    rows = [e for e in events_data.get("events", []) if not fkind or e["kind"] == fkind]
    rows = list(reversed(rows))
    
    return render_template("events.html", devices=devices, rows=rows, fkind=fkind, active="events")

# ---------- ОПЫТНАЯ ЭКСПЛУАТАЦИЯ ----------
@app.route("/pilot")
@login_required
def pilot():
    devices = get_devices()
    events_data = get_events()
    return render_template("pilot.html", devices=devices, pilot_runs=events_data.get("pilot_runs", []), active="pilot")

@app.route("/pilot/start", methods=["POST"])
@login_required
def pilot_start():
    devices = get_devices()
    events_data = get_events()
    who = session.get('fio', 'Неизвестный')
    dev_id = request.form.get("dev_id")
    try:
        rules.pilot_start(devices, events_data, dev_id, request.form.get("date") or date.today().isoformat(), who)
        save_devices(devices)
        save_events(events_data)
        flash("Опытная эксплуатация начата", "ok")
    except rules.RuleError as e:
        flash(str(e), "err")
    return redirect(url_for("pilot"))

@app.route("/pilot/<run_id>/note", methods=["POST"])
@login_required
def pilot_note(run_id):
    events_data = get_events()
    who = session.get('fio', 'Неизвестный')
    try:
        rules.pilot_add_note(events_data, run_id, request.form.get("text", ""), who)
        save_events(events_data)
        flash("Заметка добавлена", "ok")
    except rules.RuleError as e:
        flash(str(e), "err")
    return redirect(url_for("pilot"))

@app.route("/pilot/<run_id>/close", methods=["POST"])
@login_required
def pilot_close(run_id):
    devices = get_devices()
    events_data = get_events()
    who = session.get('fio', 'Неизвестный')
    try:
        rules.pilot_close(devices, events_data, run_id, request.form, who)
        save_devices(devices)
        save_events(events_data)
        flash("Опытная эксплуатация закрыта", "ok")
    except rules.RuleError as e:
        flash(str(e), "err")
    return redirect(url_for("pilot"))


# ---------- АУДИТ ----------
@app.route("/audit")
@login_required
def audit():
    events_data = get_events()
    rows = list(reversed(events_data.get("audit_log", [])))
    return render_template("audit.html", rows=rows, active="audit")

# ---------- СПРАВОЧНИКИ ----------
@app.route("/refs")
@login_required
def refs_view():
    refs = get_refs()
    return render_template("refs.html", refs=refs, active="refs")

# ---------- НАСТРОЙКИ ----------
@app.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    if request.method == "POST":
        # Настройки можно хранить в refs или отдельном файле. Пока оставим заглушку.
        flash("Настройки сохранены", "ok")
        return redirect(url_for("settings"))
    return render_template("settings.html", active="settings")

# ---------- СТРУКТУРА (слоты) ----------
def get_structure():
    try:
        with open(os.path.join(BASE, "structur.json"), "r", encoding="utf-8") as f:
            return json.load(f).get("nodes", [])
    except FileNotFoundError:
        return []

@app.route('/api/free_slots')
@login_required
def free_slots():
    nodes = get_structure()
    devices = get_devices()
    refs = get_refs()
    
    occupied = {d["slot_id"] for d in devices if d.get("slot_id")}
    req_type_id = request.args.get("type_id", "")
    
    # Ищем тип прибора и его разрешенные слоты
    allowed_types = []
    device_type = None
    for t in refs.get("device_types", []):
        if t["id"] == req_type_id:
            device_type = t
            allowed_types = t.get("allowed_slot_types", [])
            break
            
    result = []
    for n in nodes:
        is_selectable = True
        
        # Нельзя выбирать пути и стрелки
        if n["type"] in ("track_section", "switch"):
            is_selectable = False
            
        # Если мы знаем, какие слоты разрешены для прибора
        if allowed_types:
            if n["type"] not in allowed_types:
                is_selectable = False
        else:
            # Если ограничений нет, проверяем по старому полю equipment_type
            slot_category = n.get("props", {}).get("equipment_type", "")
            if device_type and slot_category != device_type.get("category", ""):
                is_selectable = False
                
        result.append({
            "id": n["id"],
            "parent_id": n.get("props", {}).get("parent_id", ""),
            "name": n["name"],
            "type": n["type"],
            "is_occupied": n["id"] in occupied,
            "is_selectable": is_selectable
        })
    return jsonify(result)


# ---------- УСТАНОВКА НА МЕСТО ----------
@app.route("/devices/<dev_id>/install", methods=["GET", "POST"])
@login_required
def device_install(dev_id):
    devices = get_devices()
    events_data = get_events()
    dev = rules.dev_of(devices, dev_id)
    if not dev: abort(404)
    
    if request.method == "POST":
        who = session.get('fio', 'Неизвестный')
        try:
            rules.install_device(devices, events_data, dev_id, request.form, who)
            save_devices(devices)
            save_events(events_data)
            flash("Прибор установлен на место", "ok")
            return redirect(url_for("registry"))
        except rules.RuleError as e:
            flash(str(e), "err")
            return render_template("install_form.html", dev=dev, active="registry",
                                   today=date.today().isoformat(), 
                                   selected_slot=request.form.get("work_loc"))
            
    selected_slot = request.args.get("slot", "")
    return render_template("install_form.html", dev=dev, active="registry",
                           today=date.today().isoformat(), selected_slot=selected_slot)

# ---------- УСТРОЙСТВА (СЛОТЫ) ----------
@app.route("/devices_slots")
@login_required
def devices_slots_redirect():
    return redirect(url_for("speedometers.slots_view"))


if __name__ == "__main__":
    store.ensure()
    app.run(host="0.0.0.0", port=5000, debug=True)