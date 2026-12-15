import os
import json
from datetime import date, datetime
from flask import Flask, render_template, request, redirect, url_for, flash, abort, jsonify, session
from storage import Storage
import rules
from rules import KIND_NAMES, ALLOWED_PARENTS
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from users_logic import users_bp, get_users
from auth import login_required, role_required, init_auth


BASE = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE, "data", "alpha-data.json")
BACKUP_DIR = os.path.join(BASE, "backup")
ATTACH_DIR = os.path.join(BASE, "attachments")
USERS_FILE = os.path.join(BASE, "data", "users.json")

app = Flask(__name__)
app.secret_key = "alpha-secret-key-change-me"
# Регистрируем Blueprint
app.register_blueprint(users_bp)
store = Storage(DATA_FILE, BACKUP_DIR, ATTACH_DIR)
init_auth(app) # <-- Подключаем маршруты логина

@app.context_processor
def inject_globals():
    data = db()
    return {
        "data": data,  # <-- Добавьте эту строку
        "now_iso": datetime.now().strftime("%Y-%m-%d"),
        "kind_names": KIND_NAMES,
    }

def db():
    return store.read()

def save(data, user, note=""):
    store.write(data)
    # аудит сохраняется внутри data при вызовах rules

# ---------- СВОДКА ----------
@app.route("/")
@login_required
def summary():
    data = db()
    s = rules.summary(data)
    return render_template("summary.html", data=data, s=s, active="summary")

# ---------- РЕЕСТР ----------
@app.route("/registry")
@login_required
def registry():
    data = db()
    ftype = request.args.get("type", "")
    fstate = request.args.get("state", "")
    fpilot = request.args.get("pilot", "")
    rows = rules.filter_devices(data, ftype, fstate, fpilot)
    
    # --- ДОБАВЛЯЕМ ЗАГРУЗКУ СЛОТОВ ---
    nodes = get_structure()
    slot_names = {}
    for n in nodes:
        slot_names[n["id"]] = n.get("name", n["id"]) # Словарь {id: name}
    # ---------------------------------
    
    return render_template("registry.html", data=data, rows=rows,
                           ftype=ftype, fstate=fstate, fpilot=fpilot, 
                           slot_names=slot_names, active="registry")

# ---------- ЗАМЕНА ----------
@app.route("/swap", methods=["GET", "POST"])
@login_required
def swap():
    data = db()
    if request.method == "POST":
        who = session.get('fio', 'Неизвестный')  # <-- Вместо current_user()
        try:
            rules.do_swap(data, request.form, who)
            save(data, who)
            flash("Замена проведена", "ok")
            return redirect(url_for("registry"))
        except rules.RuleError as e:
            flash(str(e), "err")
    return render_template("swap_form.html", data=data, active="swap",
                           today=date.today().isoformat())

# ---------- КИП: ОТПРАВКА ----------
@app.route("/devices/<dev_id>/kip", methods=["POST"])
def kip_send(dev_id):
    data = db()
    who = session.get('fio', 'Неизвестный')  # <-- Вместо current_user()
    try:
        rules.kip_send(data, dev_id, request.form.get("date") or date.today().isoformat(), who)
        save(data, who)
        flash("Прибор отправлен в КИП", "ok")
    except rules.RuleError as e:
        flash(str(e), "err")
    return redirect(request.referrer or url_for("registry"))

# ---------- КИП: ВОЗВРАТ ----------
@app.route("/devices/<dev_id>/kip/return", methods=["GET", "POST"])
def kip_return(dev_id):
    data = db()
    if request.method == "POST":
        who = session.get('fio', 'Неизвестный')  # <-- Вместо current_user()
        try:
            rules.kip_return(data, dev_id, request.form, who)
            save(data, who)
            flash("Прибор возвращён из КИП", "ok")
            return redirect(url_for("registry"))
        except rules.RuleError as e:
            flash(str(e), "err")
    dev = rules.dev_of(data, dev_id)
    if not dev:
        abort(404)
    return render_template("kip_return_form.html", data=data, dev=dev, active="registry",
                           today=date.today().isoformat())

# ---------- ДОБАВИТЬ ПРИБОР ----------
@app.route("/devices/new", methods=["GET", "POST"])
def device_new():
    data = db()
    if request.method == "POST":
        who = session.get('fio', 'Неизвестный')  # <-- Вместо current_user()
        try:
            rules.add_device(data, request.form, who)
            save(data, who)
            flash("Прибор добавлен", "ok")
            return redirect(url_for("registry"))
        except rules.RuleError as e:
            flash(str(e), "err")
    return render_template("device_form.html", data=data, active="registry")

# ---------- СПИСАНИЕ ----------
@app.route("/devices/<dev_id>/writeoff", methods=["GET", "POST"])
def writeoff(dev_id):
    data = db()
    if request.method == "POST":
        who = session.get('fio', 'Неизвестный')  # <-- Вместо current_user()
        try:
            rules.write_off(data, dev_id, request.form, who)
            save(data, who)
            flash("Прибор списан", "ok")
            return redirect(url_for("registry"))
        except rules.RuleError as e:
            flash(str(e), "err")
    dev = rules.dev_of(data, dev_id)
    if not dev:
        abort(404)
    return render_template("writeoff_form.html", data=data, dev=dev, active="registry",
                           today=date.today().isoformat())

# ---------- СОБЫТИЯ ----------
@app.route("/events")
def events():
    data = db()
    fkind = request.args.get("kind", "")
    rows = [e for e in data["events"] if not fkind or e["kind"] == fkind]
    rows = list(reversed(rows))
    return render_template("events.html", data=data, rows=rows, fkind=fkind, active="events")

# ---------- ОПЫТНАЯ ЭКСПЛУАТАЦИЯ ----------
@app.route("/pilot")
def pilot():
    data = db()
    return render_template("pilot.html", data=data, active="pilot")

@app.route("/pilot/<run_id>/note", methods=["POST"])
def pilot_note(run_id):
    data = db()
    who = session.get('fio', 'Неизвестный')  # <-- Вместо current_user()
    try:
        rules.pilot_add_note(data, run_id, request.form.get("text", ""), who)
        save(data, who)
        flash("Заметка добавлена", "ok")
    except rules.RuleError as e:
        flash(str(e), "err")
    return redirect(url_for("pilot"))

@app.route("/pilot/<run_id>/close", methods=["POST"])
def pilot_close(run_id):
    data = db()
    who = session.get('fio', 'Неизвестный')  # <-- Вместо current_user()
    try:
        rules.pilot_close(data, run_id, request.form, who)
        save(data, who)
        flash("Опытная эксплуатация закрыта", "ok")
    except rules.RuleError as e:
        flash(str(e), "err")
    return redirect(url_for("pilot"))

@app.route("/pilot/start/<dev_id>", methods=["POST"])
def pilot_start(dev_id):
    data = db()
    who = session.get('fio', 'Неизвестный')  # <-- Вместо current_user()
    try:
        rules.pilot_start(data, dev_id, request.form.get("date") or date.today().isoformat(), who)
        save(data, who)
        flash("Опытная эксплуатация начата", "ok")
    except rules.RuleError as e:
        flash(str(e), "err")
    return redirect(url_for("pilot"))

# ---------- АУДИТ ----------
@app.route("/audit")
def audit():
    data = db()
    rows = list(reversed(data.get("audit_log", [])))
    return render_template("audit.html", data=data, rows=rows, active="audit")

# ---------- СПРАВОЧНИКИ ----------
@app.route("/refs")
def refs():
    data = db()
    return render_template("refs.html", data=data, active="refs")

@app.route("/infrastructure")
def infrastructure():
    data = db()
    return render_template("infrastructure.html", data=data, active="infrastructure")

@app.route("/infrastructure/add", methods=["GET", "POST"])
def infrastructure_add():
    data = db()
    if request.method == "POST":
        who = session.get('fio', 'Неизвестный')  # <-- Вместо current_user()
        try:
            rules.add_object(data, request.form, who)
            save(data, who)
            flash("Объект добавлен", "ok")
            return redirect(url_for("infrastructure"))
        except rules.RuleError as e:
            flash(str(e), "err")
     # безопасно получаем объекты, если их нет — пустой список
    objects = data.get("objects", [])
    
    parents_by_kind = {}
    for kind, allowed in rules.ALLOWED_PARENTS.items():
        parents_by_kind[kind] = [o for o in objects if o["kind"] in allowed]
        
    return render_template("infrastructure_add.html",
                           data=data,
                           parents_by_kind=parents_by_kind,
                           kind_names=rules.KIND_NAMES,
                           active="infrastructure")

# ---------- НАСТРОЙКИ ----------
@app.route("/settings", methods=["GET", "POST"])
def settings():
    data = db()
    if request.method == "POST":
        data["meta"]["backups_keep"] = int(request.form.get("backups_keep", 20))
        data["meta"]["att_max_mb"] = int(request.form.get("att_max_mb", 10))
        save(data, session.get('fio', 'Неизвестный'))
        flash("Настройки сохранены", "ok")
        return redirect(url_for("settings"))
    return render_template("settings.html", data=data, active="settings")

def get_structure():
    try:
        with open(os.path.join(BASE, "structur.json"), "r", encoding="utf-8") as f:
            return json.load(f).get("nodes", [])
    except FileNotFoundError:
        return []

@app.route('/api/free_slots')
def free_slots():
    nodes = get_structure()
    data = db()
    
    occupied = set()
    for d in data.get("devices", []):
        if d.get("slot_id"):
            occupied.add(d["slot_id"])
            
    req_type_id = request.args.get("type_id", "")
    
    category = ""
    for t in data.get("device_types", []):
        if t["id"] == req_type_id:
            category = t.get("category", "")
            break
            
    result = []
    for n in nodes:
        # 1. Определяем, можно ли ВЫБРАТЬ этот слот
        is_selectable = True
        
        # Каркас (пути и стрелки) нельзя выбирать для приборов
        if n["type"] in ("track_section", "switch"):
            is_selectable = False
        
        # Фильтрация по категории
        if category:
            slot_category = n.get("props", {}).get("equipment_type", "")
            if slot_category != category:
                is_selectable = False
                
        # 2. ЗАНЯТОСТЬ: считаем узел занятым ТОЛЬКО если он сам является слотом (не родителем)
        is_occupied = False
        if n["id"] in occupied:
            # Если это слот (в него ставят прибор) — он занят.
            # Если это просто участок пути (в него не ставят прибор) — он не считается занятым
            if n["type"] in ("slot_speed", "retarder", "signal", "slot_vupz", "slot_sep"):
                is_occupied = True
        
        result.append({
            "id": n["id"],
            "parent_id": n.get("props", {}).get("parent_id", ""),
            "name": n["name"],
            "type": n["type"],
            "is_occupied": is_occupied,  # <--- Теперь родители не блокируются
            "is_selectable": is_selectable
        })
        
    return jsonify(result)

# ---------- УСТАНОВКА НА МЕСТО ----------
@app.route("/devices/<dev_id>/install", methods=["GET", "POST"])
def device_install(dev_id):
    data = db()
    dev = rules.dev_of(data, dev_id)
    if not dev: abort(404)
    
    if request.method == "POST":
        who = session.get('fio', 'Неизвестный')
        try:
            rules.install_device(data, dev_id, request.form, who)
            save(data, who)
            flash("Прибор установлен на место", "ok")
            return redirect(url_for("registry"))
        except rules.RuleError as e:
            flash(str(e), "err")
            # Если ошибка, передаем выбранное место обратно в шаблон
            return render_template("install_form.html", data=data, dev=dev, active="registry",
                                   today=date.today().isoformat(), 
                                   selected_slot=request.form.get("work_loc"))
            
    # Для GET запроса берем из URL (если есть)
    selected_slot = request.args.get("slot", "")
    return render_template("install_form.html", data=data, dev=dev, active="registry",
                           today=date.today().isoformat(), selected_slot=selected_slot)
    
if __name__ == "__main__":
    store.ensure()
    app.run(host="0.0.0.0", port=5000, debug=True)