import os
import json
from flask import Blueprint, render_template, request, redirect, url_for, flash, session, abort
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps

BASE = os.path.dirname(os.path.abspath(__file__))
USERS_FILE = os.path.join(BASE, "data", "users.json")

# Создаем Blueprint (это мини-приложение Flask)
users_bp = Blueprint('users_bp', __name__)

def get_users():
    if not os.path.exists(USERS_FILE):
        return []
    with open(USERS_FILE, "r", encoding="utf-8") as f:
        return json.load(f).get("users", [])

def save_users(users):
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump({"users": users}, f, ensure_ascii=False, indent=2)

def get_refs():
    path = os.path.join(BASE, "data", "refs.json")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"enterprises": [], "departments": [], "positions": [], "roles": []}

# Декоратор проверки прав (переносим сюда)
def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if session.get('role') != 'admin':
            abort(403)
        return f(*args, **kwargs)
    return wrapper

# --- МАРШРУТЫ ---

@users_bp.route("/users/", methods=["GET", "POST"])
@admin_required
def list():
    users = get_users()
    refs = get_refs()
    
    if request.method == "POST":
        login = request.form.get("login", "").strip()
        password = request.form.get("password", "")
        fio = request.form.get("fio", "").strip()
        
        if not login or not password or not fio:
            flash("Заполните все обязательные поля", "err")
        elif any(u["login"] == login for u in users):
            flash("Такой логин уже существует", "err")
        else:
            new_user = {
                "id": f"u-{len(users) + 1}",
                "login": login,
                "password_hash": generate_password_hash(password),
                "fio": fio,
                "enterprise": request.form.get("enterprise", ""),
                "department": request.form.get("department", ""),
                "position": request.form.get("position", ""),
                "role": request.form.get("role", "operation"),
                "active": True
            }
            users.append(new_user)
            save_users(users)
            flash("Пользователь добавлен", "ok")
            return redirect(url_for("users_bp.list"))
            
    return render_template("users.html", users=users, refs=refs, active="users")

@users_bp.route("/users/<user_id>/dismiss", methods=["POST"])
@admin_required
def dismiss(user_id):
    users = get_users()
    user = next((u for u in users if u["id"] == user_id), None)
    if user:
        user["active"] = False
        save_users(users)
        flash("Пользователь уволен", "ok")
    return redirect(url_for("users_bp.list"))

@users_bp.route("/users/<user_id>/restore", methods=["POST"])
@admin_required
def restore(user_id):
    users = get_users()
    user = next((u for u in users if u["id"] == user_id), None)
    if user:
        user["active"] = True
        save_users(users)
        flash("Пользователь восстановлен", "ok")
    return redirect(url_for("users_bp.list"))

@users_bp.route("/users/<user_id>/edit", methods=["GET", "POST"])
@admin_required
def edit(user_id):
    users = get_users()
    refs = get_refs()
    user = next((u for u in users if u["id"] == user_id), None)
    
    if not user: abort(404)
        
    if request.method == "POST":
        user["fio"] = request.form.get("fio", user["fio"]).strip()
        user["enterprise"] = request.form.get("enterprise", user.get("enterprise", ""))
        user["department"] = request.form.get("department", user.get("department", ""))
        user["position"] = request.form.get("position", user.get("position", ""))
        user["role"] = request.form.get("role", user.get("role", "operation"))
        
        new_password = request.form.get("password", "")
        if new_password:
            user["password_hash"] = generate_password_hash(new_password)
            
        save_users(users)
        flash("Данные пользователя обновлены", "ok")
        return redirect(url_for("users_bp.list"))
        
    return render_template("user_edit.html", user=user, refs=refs, active="users")
