# modules/speedometers/data.py
"""
Слой данных для модуля speedometers.
Отвечает за чтение/запись JSON, аудит, pending-правки.
"""

import json
from datetime import datetime
from pathlib import Path

# Пути (относительно корня проекта — рабочая директория Flask)
STRUCTUR_PATH = "structur.json"
DEVICES_PATH = "data/devices.json"
REFS_PATH = "data/refs.json"
EVENTS_PATH = "data/events.json"
PENDING_PATH = "data/pending.json"


# ===== ЧТЕНИЕ =====

def load(path):
    """Прочитать JSON-файл."""
    with Path(path).open(encoding="utf-8") as f:
        return json.load(f)


def save(path, data):
    """Записать JSON-файл."""
    with Path(path).open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_structur():
    return load(STRUCTUR_PATH)


def load_devices():
    return load(DEVICES_PATH)


def load_refs():
    return load(REFS_PATH)


# ===== СОХРАНЕНИЕ =====

def save_devices(data):
    save(DEVICES_PATH, data)


# ===== АУДИТ =====

def append_event(kind, device_id, user, **extra):
    """Добавить событие в events.json."""
    events_data = {"events": []}
    if Path(EVENTS_PATH).exists():
        events_data = load(EVENTS_PATH)
    events_data.setdefault("events", []).append({
        "kind": kind,
        "device_id": device_id,
        "user": user,
        "ts": datetime.now().isoformat(),
        **extra,
    })
    save(EVENTS_PATH, events_data)


# ===== PENDING =====

def load_pending():
    if not Path(PENDING_PATH).exists():
        return {"pending": []}
    return load(PENDING_PATH)


def save_pending(data):
    save(PENDING_PATH, data)


# ===== ПОИСК ПРИБОРА =====
def find_device(device_id):
    data = load_devices()
    for d in data.get("devices", []):
        if d["id"] == device_id:
            return d, data   # ← возвращается ссылка на элемент (не копия)
    return None, data