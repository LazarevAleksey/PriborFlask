# auth.py
from functools import wraps
from flask import session, redirect, url_for, abort, flash, request, render_template
from werkzeug.security import check_password_hash

# Импортируем функцию получения пользователей из нашего users_logic
from users_logic import get_users

def role_required(allowed_roles):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            if session.get('role') not in allowed_roles:
                abort(403)
            return f(*args, **kwargs)
        return wrapper
    return decorator

def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get('user_id'):
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return wrapper

def init_auth(app):
    """Функция для подключения маршрутов авторизации к приложению"""
    
    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            login_val = request.form.get("login", "").strip()
            password = request.form.get("password", "")
            
            users = get_users()
            user = next((u for u in users if u["login"] == login_val and u.get("active")), None)
            
            if user and check_password_hash(user["password_hash"], password):
                session['user_id'] = user["id"]
                session['role'] = user["role"]
                session['fio'] = user["fio"]
                flash(f"Добро пожаловать, {user['fio']}", "ok")
                return redirect(url_for("summary"))
            else:
                flash("Неверный логин или пароль", "err")
                
        return render_template("login.html")

    @app.route("/logout")
    def logout():
        session.clear()
        flash("Вы вышли из системы", "ok")
        return redirect(url_for('login'))