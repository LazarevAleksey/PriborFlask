# make_test_dates.py
import json
from pathlib import Path
from datetime import date, timedelta
import random

DEVICES = Path("data/devices.json")
if not DEVICES.exists():
    exit(f"Не найден {DEVICES}")

with DEVICES.open(encoding="utf-8") as f:
    data = json.load(f)

devices = data.get("devices", [])
today = date.today()

# 1. Находим скоростемеры (на слотах, не в запасе)
speedometers = [d for d in devices if str(d.get("type_id", "")).startswith(("DIS_", "RIS_")) and d.get("slot_id")]
# 2. Находим предохранители (на слотах, не в запасе)
fuses = [d for d in devices if str(d.get("type_id", "")).startswith("FUSE_") and d.get("slot_id")]

print(f"Найдено скоростемеров на слотах: {len(speedometers)}")
print(f"Найдено предохранителей на слотах: {len(fuses)}")

# Функция для установки даты (в прошлом)
def set_past_date(dev, days_ago):
    past_date = today - timedelta(days=days_ago)
    dev["kip_last"] = past_date.strftime("%Y-%m-%d")

# 3. Портим несколько скоростемеров (у них срок поверки 12 месяцев = 360 дней)
# Сделаем 3 просроченных (400 дней назад) и 3 "скоро" (345 дней назад)
random.seed(42)
for i, d in enumerate(speedometers[:6]):
    if i < 3:
        set_past_date(d, 400)  # Просрочено (больше 360 дней)
        print(f"  Скоростемер {d['id']} ({d.get('serial')}): просрочен")
    else:
        set_past_date(d, 345)  # Скоро (осталось ~15 дней до 360)
        print(f"  Скоростемер {d['id']} ({d.get('serial')}): скоро проверка")

# 4. Портим несколько предохранителей (у них входной контроль, но если поставить kip=12, то можно проверить)
# Для теста поставим им даты 400 и 345 дней назад.
for i, d in enumerate(fuses[:6]):
    if i < 3:
        set_past_date(d, 400)
        print(f"  Предохранитель {d['id']} ({d.get('serial')}): просрочен")
    else:
        set_past_date(d, 345)
        print(f"  Предохранитель {d['id']} ({d.get('serial')}): скоро проверка")

# Сохраняем
with DEVICES.open("w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print("\nДанные обновлены.")