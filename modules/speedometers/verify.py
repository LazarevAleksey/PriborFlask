# modules/speedometers/verify.py
"""
Логика сверки приборов (verify) и работы с pending-правками.
Не знает про HTTP. Возвращает словари-результаты.
"""

from datetime import datetime

from . import data as data_layer


# ===== СВЕРКА =====

def do_verify_ok(device_id, user):
    """
    Подтвердить, что данные верны.
    Возвращает: {"ok": bool, "msg": str}
    """
    dev, data = data_layer.find_device(device_id)
    if not dev:
        return {"ok": False, "msg": "Прибор не найден"}

    dev["last_verified_at"] = datetime.now().strftime("%Y-%m-%d")
    dev["last_verified_by"] = user
    dev["verify_status"] = None

    data_layer.save_devices(data)
    data_layer.append_event("verify_ok", device_id, user)
    return {"ok": True, "msg": f"Прибор {device_id} подтверждён"}


def do_verify_mismatch(device_id, changes, user, role,
                       replacement_id=None, serial_manual=None,
                       tag_status=None, comment=None):
    """
    Обработать расхождения.
    - replacement_id: прибор из реестра (замена).
    - serial_manual: ручной ввод (новый прибор).
    - changes: правка полей (если без замены).
    - tag_status: "ok" | "unreadable" (по умолчанию None — не менять).
    - comment: текстовый комментарий (необязательно).
    """
    dev, data = data_layer.find_device(device_id)
    if not dev:
        return {"ok": False, "msg": "Прибор не найден", "applied": False}

    now = datetime.now().strftime("%Y-%m-%d")
    old_slot_id = dev.get("slot_id")

    # --- Случай 1: замена из реестра ---
    if replacement_id:
        new_dev = None
        for d in data.get("devices", []):
            if d["id"] == replacement_id:
                new_dev = d
                break
        if not new_dev:
            return {"ok": False, "msg": "Прибор для замены не найден", "applied": False}

        dev["state"] = "Не оказался на нужном месте"
        dev["loc"] = "KIP"
        dev["slot_id"] = None
        dev["last_modified_at"] = now
        dev["last_modified_by"] = user

        new_dev["slot_id"] = old_slot_id
        new_dev["state"] = "Эксплуатация"
        new_dev["loc"] = ""
        new_dev["last_modified_at"] = now
        new_dev["last_modified_by"] = user

        data_layer.save_devices(data)
        data_layer.append_event(
            "verify_mismatch", device_id, user,
            applied=True, replacement_id=replacement_id,
            comment=comment or "",
        )
        return {
            "ok": True,
            "msg": f"Замена: {dev.get('serial')} → {new_dev.get('serial')}",
            "applied": True,
        }

    # --- Случай 2: ручной ввод (новый прибор) ---
    if serial_manual:
        new_id = f"dev-{datetime.now().strftime('%Y%m%d%H%M%S')}"
        new_dev = {
            "id": new_id,
            "type_id": dev.get("type_id"),
            "serial": serial_manual,
            "year": dev.get("year"),
            "kip_last": "",
            "rep_last": "",
            "state": "Ожидает КИП",
            "slot_id": old_slot_id,
            "pilot": False,
            "note": "",
            "props": {},
            "pending_kip": True,
            "tag_status": "ok",
            "last_modified_at": now,
            "last_modified_by": user,
        }
        data["devices"].append(new_dev)

        dev["state"] = "Не оказался на нужном месте"
        dev["loc"] = "KIP"
        dev["slot_id"] = None
        dev["last_modified_at"] = now
        dev["last_modified_by"] = user

        data_layer.save_devices(data)
        data_layer.append_event(
            "verify_mismatch", device_id, user,
            applied=True, manual=True, new_serial=serial_manual,
            comment=comment or "",
        )
        return {
            "ok": True,
            "msg": f"Создан новый прибор {serial_manual}, ожидает проверки КИП",
            "applied": True,
        }

    # --- Случай 3: правка полей ---
    # Если бирка нечитаема — не трогаем kip_last
    if tag_status == "unreadable":
        changes = {k: v for k, v in (changes or {}).items() if k != "kip_last"}

    if not changes and not tag_status and not comment:
        return {"ok": True, "msg": "Нет изменений", "applied": False}

    for field, vals in (changes or {}).items():
        dev[field] = vals["new"]
    dev["last_modified_at"] = now
    dev["last_modified_by"] = user

    if tag_status:
        dev["tag_status"] = tag_status
    if comment:
        dev["note"] = comment

    if role in ("kip", "admin"):
        dev["last_verified_at"] = now
        dev["last_verified_by"] = user
        data_layer.save_devices(data)
        data_layer.append_event(
            "verify_mismatch", device_id, user,
            applied=True, changes=changes or {},
            tag_status=tag_status or dev.get("tag_status", "ok"),
            comment=comment or "",
        )
        return {
            "ok": True,
            "msg": f"Изменения применены",
            "applied": True,
        }

    # Для operation — pending
    pending_data = data_layer.load_pending()
    pending_data.setdefault("pending", []).append({
        "id": f"pend-{datetime.now().strftime('%Y%m%d%H%M%S')}",
        "device_id": device_id,
        "changes": changes or {},
        "tag_status": tag_status,
        "comment": comment,
        "by": user,
        "ts": datetime.now().isoformat(),
    })
    data_layer.save_pending(pending_data)
    data_layer.append_event(
        "verify_mismatch", device_id, user,
        applied=False, changes=changes or {},
        tag_status=tag_status or dev.get("tag_status", "ok"),
        comment=comment or "",
    )
    return {
        "ok": True,
        "msg": f"Изменения отправлены на подтверждение",
        "applied": False,
    }


def do_verify_not_found(device_id, user):
    """Пометить прибор как «Не найден»."""
    dev, data = data_layer.find_device(device_id)
    if not dev:
        return {"ok": False, "msg": "Прибор не найден"}

    dev["verify_status"] = "not_found"
    dev["last_verified_at"] = datetime.now().strftime("%Y-%m-%d")
    dev["last_verified_by"] = user
    data_layer.save_devices(data)
    data_layer.append_event("verify_not_found", device_id, user)
    return {"ok": True, "msg": f"Прибор {device_id} помечен как «Не найден»"}


# ===== PENDING =====

def get_pending_list():
    data = data_layer.load_pending()
    return data.get("pending", [])


def do_pending_approve(pending_id, user):
    """Подтвердить pending-правку."""
    data = data_layer.load_pending()
    item = next((p for p in data.get("pending", []) if p["id"] == pending_id), None)
    if not item:
        return {"ok": False, "msg": "Правка не найдена"}

    dev, devices_data = data_layer.find_device(item["device_id"])
    if dev:
        for field, vals in item["changes"].items():
            dev[field] = vals["new"]
        dev["last_verified_at"] = datetime.now().strftime("%Y-%m-%d")
        dev["last_verified_by"] = user
        data_layer.save_devices(devices_data)
        data_layer.append_event("pending_approved", item["device_id"], user,
                                changes=item["changes"])

    data["pending"] = [p for p in data["pending"] if p["id"] != pending_id]
    data_layer.save_pending(data)
    return {"ok": True, "msg": "Правка применена"}


def do_pending_reject(pending_id, user):
    """Отклонить pending-правку."""
    data = data_layer.load_pending()
    item = next((p for p in data.get("pending", []) if p["id"] == pending_id), None)
    if item:
        data_layer.append_event("pending_rejected", item["device_id"], user,
                                changes=item["changes"])

    data["pending"] = [p for p in data["pending"] if p["id"] != pending_id]
    data_layer.save_pending(data)
    return {"ok": True, "msg": "Правка отклонена"}