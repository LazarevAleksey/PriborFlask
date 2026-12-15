import json
import os
import random
from datetime import date, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE, "data")
STRUCT_FILE = os.path.join(BASE, "structur.json")
DEVICES_FILE = os.path.join(DATA_DIR, "devices.json")
REFS_FILE = os.path.join(DATA_DIR, "refs.json")

def load_json(path, default=None):
    if not os.path.exists(path):
        return default if default is not None else {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def main():
    print("Генерация тестовых данных...")
    
    # 1. Загружаем текущую структуру и приборы
    struct_data = load_json(STRUCT_FILE, {"nodes": []})
    devices_data = load_json(DEVICES_FILE, {"devices": []})
    
    nodes = struct_data.get("nodes", [])
    devices = devices_data.get("devices", [])
    
    # Очищаем старые слоты скоростемеров, чтобы не было дублей (если запускаем повторно)
    nodes = [n for n in nodes if n.get("type") != "slot_speed"]
    devices = [d for d in devices if d.get("type_id") not in ("DIS_ALFA_1M", "RIS_V3M")]
    
    # 2. Создаем слоты и приборы
    # Списки имен: (ID, Имя, Зона)
    slots_to_create = []
    
    # НТП (Парковая) 1-34
    for i in range(1, 35):
        slots_to_create.append((f"speed_ntp_{i:02d}", f"ДИС {i}НТП", "park"))
        
    # ВТП 2, 2А
    slots_to_create.append(("speed_vtp_2", "ДИС 2ВТП", "down_btp_stp"))
    slots_to_create.append(("speed_vtp_2a", "ДИС 2А ВТП", "down_btp_stp"))
    
    # СТП 5-14
    for i in range(5, 15):
        slots_to_create.append((f"speed_stp_{i:02d}", f"ДИС {i}СТП", "down_stp_path"))
        
    # Запас участка (2 слота)
    slots_to_create.append(("slot_stock_1", "Запас участка 1", "stock"))
    slots_to_create.append(("slot_stock_2", "Запас участка 2", "stock"))
    
    # 3. Генерируем ID для новых узлов
    next_id = len(nodes) + 1
    
    for slot_id, name, zone in slots_to_create:
        # Создаем слот
        new_slot = {
            "id": slot_id,
            "type": "slot_speed",
            "name": name,
            "props": {
                "equipment_type": "Скоростемер",
                "zone": zone,
                "bunch": 1 if zone == "park" else None,
                "track": int(name.split("ДИС ")[1].split("НТП")[0]) if "НТП" in name else None
            }
        }
        nodes.append(new_slot)
        
        # Создаем прибор, который стоит на этом слоте (кроме слотов запаса)
        if zone != "stock":
            # Генерируем случайные даты
            year = random.randint(2015, 2022)
            kip_days = random.randint(30, 400) # От 1 мес до 1 года+
            rep_days = random.randint(100, 800)
            
            kip_date = date.today() + timedelta(days=kip_days)
            rep_date = date.today() + timedelta(days=rep_days)
            
            # Каждый 10-й прибор — просрочен
            if random.random() < 0.1:
                kip_date = date.today() - timedelta(days=random.randint(1, 30))
                
            device = {
                "id": f"dev-speed-{next_id}",
                "type_id": random.choice(["DIS_ALFA_1M", "RIS_V3M"]),
                "serial": str(random.randint(100, 999)),
                "year": year,
                "kip_last": kip_date.isoformat(),
                "rep_last": rep_date.isoformat(),
                "state": "Эксплуатация",
                "slot_id": slot_id,
                "pilot": False,
                "note": "",
                "props": {}
            }
            devices.append(device)
            next_id += 1

    # 4. Создаем приборы в запасе (просто как список в devices.json)
    for i in range(1, 3):
        device = {
            "id": f"dev-stock-{i}",
            "type_id": "DIS_ALFA_1M",
            "serial": f"ЗАП-{i:02d}",
            "year": 2020,
            "kip_last": (date.today() - timedelta(days=10)).isoformat(),
            "rep_last": (date.today() + timedelta(days=300)).isoformat(),
            "state": "Запас участка",
            "slot_id": "",
            "pilot": False,
            "note": "",
            "props": {}
        }
        devices.append(device)

    # 5. Создаем приборы в КИП
    for i in range(1, 4):
        device = {
            "id": f"dev-kip-{i}",
            "type_id": "DIS_ALFA_1M",
            "serial": f"КИП-{i:02d}",
            "year": 2021,
            "kip_last": "",
            "rep_last": "",
            "state": "В КИП",
            "slot_id": "",
            "pilot": False,
            "note": "",
            "props": {}
        }
        devices.append(device)

    # 6. Сохраняем
    struct_data["nodes"] = nodes
    devices_data["devices"] = devices
    
    save_json(STRUCT_FILE, struct_data)
    save_json(DEVICES_FILE, devices_data)
    
    print(f"Создано слотов: {len(slots_to_create)}")
    print(f"Создано приборов: {len(devices)}")
    print("Готово!")

if __name__ == "__main__":
    main()