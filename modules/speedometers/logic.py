# modules/speedometers/logic.py
"""
Сборка плоского списка для вкладки «Устройства → Скоростемеры».

Логика:
  1. Берём все слоты типа slot_speed (+ slot_stock).
  2. Для каждого находим прибор (device.slot_id == slot.id).
  3. Для каждого находим муфту (ребёнок, type == slot_mufta).
  4. Для муфты находим предохранители (дети, type == slot_fuse).
  5. Для каждого предохранителя находим прибор.
  6. Собираем плоский список: [строка скоростемера, строки предохранителей...].
"""

import re, calendar
from datetime import datetime, date, timedelta
from .utils import _natural_key


def _collect_issues(dev):
    """Собрать список замечаний для прибора."""
    if not dev:
        return []
    issues = []
    if dev.get("tag_status") == "unreadable":
        issues.append({"type": "tag_unreadable", "icon": "⚠", "text": "Бирка нечитаема"})
    if dev.get("pending_kip"):
        issues.append({"type": "pending_kip", "icon": "⏳", "text": "Ожидает КИП"})
    if dev.get("verify_status") == "not_found":
        issues.append({"type": "not_found", "icon": "✗", "text": "Не найден"})
    if dev.get("verify_result") == "mismatch":
        issues.append({"type": "mismatch", "icon": "!", "text": "Расхождения"})
    return issues


def find_devices_by_slot(devices, slot_id):
    """Вернуть прибор, стоящий в слоте (или None)."""
    for d in devices:
        if d.get("slot_id") == slot_id:
            return d
    return None


def find_children(nodes, parent_id, child_type):
    """Вернуть детей слота заданного типа."""
    result = []
    for n in nodes:
        if n.get("type") == child_type:
            pid = n.get("parent_id") or n.get("props", {}).get("parent_id")
            if pid == parent_id:
                result.append(n)
    return result


def compute_kip_status(device, type_ref, today=None):
    """
    Статус КИП: 'ok' | 'warn' | 'overdue' | 'empty'.
    - empty: нет kip_last или нет срока в типе.
    - overdue: дата < сегодня.
    - warn: до даты <= warn дней.
    - ok: остальное.
    """
    if not device or not type_ref:
        return "empty"
    kip_last = device.get("kip_last")
    kip_months = type_ref.get("kip", 0)
    if not kip_last or not kip_months:
        return "empty"
    today = today or date.today()
    try:
        last = datetime.strptime(kip_last, "%Y-%m-%d").date()
    except ValueError:
        return "empty"
    # Приблизительно: срок = kip_last + kip_months (30 дней на месяц)
    from datetime import timedelta
    due = last + timedelta(days=kip_months * 30)
    warn_days = type_ref.get("warn", 30)
    delta = (due - today).days
    if delta < 0:
        return "overdue"
    if delta <= warn_days:
        return "warn"
    return "ok"

    
def build_slots_view(nodes, devices, device_types, zone_labels=None, slot_types=("slot_speed", "slot_stock")):
    """
    Собрать плоский список строк для вкладки «Устройства → Скоростемеры».
    ...
    """
    type_by_id = {t["id"]: t for t in device_types}
    zone_labels = zone_labels or {}
    rows = []

    speed_slots = [n for n in nodes if n.get("type") in slot_types]
    speed_slots.sort(key=lambda s: _natural_key(s.get("id", "")))

    for slot in speed_slots:
        dev = find_devices_by_slot(devices, slot["id"])
        dtype = type_by_id.get(dev.get("type_id")) if dev else None
        muftas = find_children(nodes, slot["id"], "slot_mufta")
        mufta = muftas[0] if muftas else None

        # Зона (русское название)
        zone_id = slot.get("props", {}).get("zone")
        zone_display = zone_labels.get(zone_id, zone_id) if zone_id else "—"

        rows.append({
            "row_type": "device" if dev else "empty",
            "place": slot,
            "container": mufta,
            "device": dev,
            "device_type": dtype,
            "status": "busy" if dev else "free",
            "kip_status": compute_kip_status(dev, dtype),
            "kip_last": format_date(dev.get("kip_last")) if dev else None,
            "kip_next": format_date(compute_kip_next(dev, dtype)),
            "kip_period": f"{dtype.get('kip', 0)} мес" if dtype and dtype.get('kip') else "—",
            "last_verified_at": format_date(dev.get("last_verified_at")) if dev else None,
            "last_verified_by": dev.get("last_verified_by") if dev else None,
            "verify_status": dev.get("verify_status") if dev else None,
            "pending_kip": dev.get("pending_kip", False) if dev else False,
            "last_modified_at": format_date(dev.get("last_modified_at")) if dev else None,
            "tag_status": dev.get("tag_status", "ok") if dev else None,
            "issues": _collect_issues(dev),
            "has_issues": bool(_collect_issues(dev)),
            "zone_display": zone_display,
            "tree_mark": "",
            "parent_place_id": None,
        })

        if mufta:
            fuse_slots = find_children(nodes, mufta["id"], "slot_fuse")
            fuse_slots.sort(key=lambda s: _natural_key(s.get("id", "")))
            for idx, fuse_slot in enumerate(fuse_slots):
                fuse_dev = find_devices_by_slot(devices, fuse_slot["id"])
                fuse_type = type_by_id.get(fuse_dev.get("type_id")) if fuse_dev else None
                mark = "└─" if idx == len(fuse_slots) - 1 else "├─"

                rows.append({
                    "row_type": "fuse",
                    "place": fuse_slot,
                    "container": None,
                    "device": fuse_dev,
                    "device_type": fuse_type,
                    "status": "busy" if fuse_dev else "free",
                    "kip_status": compute_kip_status(fuse_dev, fuse_type),
                    "kip_last": format_date(fuse_dev.get("kip_last")) if fuse_dev else None,
                    "kip_next": format_date(compute_kip_next(fuse_dev, fuse_type)),
                    "kip_period": f"{fuse_type.get('kip', 0)} мес" if fuse_type and fuse_type.get('kip') else "—",
                    "last_verified_at": format_date(fuse_dev.get("last_verified_at")) if fuse_dev else None,
                    "last_verified_by": fuse_dev.get("last_verified_by") if fuse_dev else None,
                    "verify_status": fuse_dev.get("verify_status") if fuse_dev else None,
                    "pending_kip": fuse_dev.get("pending_kip", False) if fuse_dev else False,
                    "last_modified_at": format_date(fuse_dev.get("last_modified_at")) if fuse_dev else None,
                    "tag_status": dev.get("tag_status", "ok") if dev else None,
                    "issues": _collect_issues(fuse_dev),
                    "has_issues": bool(_collect_issues(fuse_dev)),
                    "zone_display": zone_display,
                    "tree_mark": mark,
                    "parent_place_id": slot["id"],
                })

    return rows

def compute_kip_next(device, type_ref):
    """Возвращает дату следующей проверки КИП (строка 'YYYY-MM-DD' или None)."""
    if not device or not type_ref:
        return None
    kip_last = device.get("kip_last")
    kip_months = type_ref.get("kip", 0)
    mode = type_ref.get("kip_mode", "periodic")
    
    if mode == "input" or not kip_last or not kip_months:
        return None  # входной контроль — бессрочно, или нет данных
    
    try:
        last = datetime.strptime(kip_last, "%Y-%m-%d").date()
    except ValueError:
        return None
    
    # Прибавляем kip_months месяцев (приближённо: 30 дней на месяц)
    # next_date = last + timedelta(days=kip_months * 30)
    # return next_date.strftime("%Y-%m-%d")
    next_date = add_months(last, kip_months)
    return next_date.strftime("%Y-%m-%d")


def compute_kip_status(device, type_ref, today=None):
    """Статус КИП: 'ok' | 'warn' | 'overdue' | 'empty'."""
    if not device or not type_ref:
        return "empty"
    mode = type_ref.get("kip_mode", "periodic")
    kip_last = device.get("kip_last")
    
    if mode == "input":
        return "ok" if kip_last else "empty"
    
    kip_months = type_ref.get("kip", 0)
    if not kip_last or not kip_months:
        return "empty"
    today = today or date.today()
    try:
        last = datetime.strptime(kip_last, "%Y-%m-%d").date()
    except ValueError:
        return "empty"
    
    # due = last + timedelta(days=kip_months * 30)
    due = add_months(last, kip_months)
    warn_days = type_ref.get("warn", 30)
    delta = (due - today).days
    
    if delta < 0:
        return "overdue"
    if delta <= warn_days:
        return "warn"
    return "ok"
    
    
def format_date(date_str):
    """Преобразует '2026-06-09' в '09.06.2026'."""
    if not date_str or not isinstance(date_str, str):
        return date_str
    parts = date_str.split("-")
    if len(parts) == 3:
        return f"{parts[2]}.{parts[1]}.{parts[0]}"
    return date_str
    

def add_months(d, months):
    year = d.year + (d.month - 1 + months) // 12
    month = (d.month - 1 + months) % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return d.replace(year=year, month=month, day=day)