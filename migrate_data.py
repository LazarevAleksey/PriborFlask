import json
import os
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
OLD_FILE = os.path.join(BASE, "data", "alpha-data.json")
DEVICES_FILE = os.path.join(BASE, "data", "devices.json")
EVENTS_FILE = os.path.join(BASE, "data", "events.json")
REFS_FILE = os.path.join(BASE, "data", "refs.json")
USERS_FILE = os.path.join(BASE, "data", "users.json")

def load_json(path):
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"Сохранено: {path}")

def main():
    print("Загрузка старого файла...")
    old_data = load_json(OLD_FILE)
    
    if not old_data:
        print("Старый файл не найден или пуст. Миграция не требуется.")
        return

    # 1. ФОРМИРУЕМ devices.json (только приборы)
    devices_data = {
        "meta": old_data.get("meta", {"schema_version": "7.0", "revision": 0}),
        "devices": old_data.get("devices", [])
    }
    save_json(DEVICES_FILE, devices_data)

    # 2. ФОРМИРУЕМ events.json (события и аудит)
    events_data = {
        "events": old_data.get("events", []),
        "audit_log": old_data.get("audit_log", [])
    }
    save_json(EVENTS_FILE, events_data)

    # 3. ОБНОВЛЯЕМ refs.json (аккуратно, чтобы не затереть ваши настройки)
    existing_refs = load_json(REFS_FILE) or {}
    
    # Добавляем device_types, если их там еще нет
    if "device_types" not in existing_refs:
        existing_refs["device_types"] = old_data.get("device_types", [])
    
    # Добавляем locations, если их там еще нет (на всякий случай)
    if "locations" not in existing_refs:
        existing_refs["locations"] = old_data.get("locations", [])
        
    save_json(REFS_FILE, existing_refs)

    # 4. users.json мы не трогаем, он уже есть.

    # 5. Переименовываем старый файл в бэкап
    backup_name = f"alpha-data-backup-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
    backup_path = os.path.join(BASE, "data", backup_name)
    os.rename(OLD_FILE, backup_path)
    print(f"Старый файл переименован в: {backup_name}")

    print("\nМиграция завершена успешно!")

if __name__ == "__main__":
    main()