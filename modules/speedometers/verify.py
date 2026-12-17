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
    dev["verify_result"] = "ok"

    data_layer.save_devices(data)
    data_layer.append_event("verify_ok", device_id, user)
    return {"ok": True, "msg": f"Прибор {device_id} подтверждён"}


def do_verify_mismatch(device_id, changes, user, role,
                       replacement_id=None, serial_manual=None,
                       tag_status=None, comment=None):
    """
    Обработать расхождения.
    - kip/admin: применяется сразу.
    - operation: любое изменение → pending.
    """
    dev, data = data_layer.find_device(device_id)
    if not dev:
        return {"ok": False, "msg": "Прибор не найден", "applied": False}

    now = datetime.now().strftime("%Y-%m-%d")

    # Собираем «пакет изменений» для применения
    # (что именно сделать — замена / ручной ввод / правка полей)
    action = None
    if replacement_id:
        action = {"type": "replace", "replacement_id": replacement_id}
    elif serial_manual:
        action = {"type": "manual", "serial": serial_manual}
        dev["verify_result"] = "mismatch"   # <-- добавить

    # Для operation — всё в pending (кроме случаев «нет изменений»)
    if role not in ("kip", "admin"):
        if not action and not changes and not tag_status and not comment:
            return {"ok": True, "msg": "Нет изменений", "applied": False}

        pending_data = data_layer.load_pending()
        pending_data.setdefault("pending", []).append({
            "id": f"pend-{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "device_id": device_id,
            "action": action,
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
            "msg": "Изменения отправлены на подтверждение",
            "applied": False,
        }

    # --- kip / admin: применяем сразу ---

    # Замена прибора
    if replacement_id:
        new_dev = None
        for d in data.get("devices", []):
            if d["id"] == replacement_id:
                new_dev = d
                break
        if not new_dev:
            return {"ok": False, "msg": "Прибор для замены не найден", "applied": False}

        old_slot_id = dev.get("slot_id")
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

    # Ручной ввод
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
            "slot_id": dev.get("slot_id"),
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

    # Правка полей
    if tag_status == "unreadable":
        changes = {k: v for k, v in (changes or {}).items() if k != "kip_last"}

    if not changes and not tag_status and not comment:
        return {"ok": True, "msg": "Нет изменений", "applied": False}

    for field, vals in (changes or {}).items():
        dev[field] = vals["new"]
    dev["last_modified_at"] = now
    dev["last_modified_by"] = user

    if tag_status is not None:
        dev["tag_status"] = tag_status
    if comment:
        dev["note"] = comment

    dev["last_verified_at"] = now
    dev["last_verified_by"] = user
    data_layer.save_devices(data)
    data_layer.append_event(
        "verify_mismatch", device_id, user,
        applied=True, changes=changes or {},
        tag_status=tag_status or dev.get("tag_status", "ok"),
        comment=comment or "",
    )
    return {"ok": True, "msg": "Изменения применены", "applied": True}


def do_verify_not_found(device_id, user):
    """Пометить прибор как «Не найден»."""
    dev, data = data_layer.find_device(device_id)
    if not dev:
        return {"ok": False, "msg": "Прибор не найден"}

    dev["verify_status"] = "not_found"
    dev["last_verified_at"] = datetime.now().strftime("%Y-%m-%d")
    dev["last_verified_by"] = user
    dev["verify_result"] = "not_found"
    data_layer.save_devices(data)
    data_layer.append_event("verify_not_found", device_id, user)
    return {"ok": True, "msg": f"Прибор {device_id} помечен как «Не найден»"}


# ===== PENDING =====

def get_pending_list():
    data = data_layer.load_pending()
    return data.get("pending", [])


def do_pending_approve(pending_id, user):
    """Подтвердить pending-правку (включая замену / ручной ввод)."""
    data = data_layer.load_pending()
    item = next((p for p in data.get("pending", []) if p["id"] == pending_id), None)
    if not item:
        return {"ok": False, "msg": "Правка не найдена"}

    dev, devices_data = data_layer.find_device(item["device_id"])
    if not dev:
        data["pending"] = [p for p in data["pending"] if p["id"] != pending_id]
        data_layer.save_pending(data)
        return {"ok": False, "msg": "Прибор не найден"}

    now = datetime.now().strftime("%Y-%m-%d")
    action = item.get("action") or {}

    # --- Замена прибора ---
    if action.get("type") == "replace":
        replacement_id = action.get("replacement_id")
        new_dev = None
        for d in devices_data.get("devices", []):
            if d["id"] == replacement_id:
                new_dev = d
                break
        if new_dev:
            old_slot_id = dev.get("slot_id")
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

            data_layer.save_devices(devices_data)
            data_layer.append_event("pending_approved", item["device_id"], user,
                                    replacement_id=replacement_id, changes=item.get("changes", {}))
            data["pending"] = [p for p in data["pending"] if p["id"] != pending_id]
            data_layer.save_pending(data)
            return {"ok": True, "msg": "Замена применена"}

    # --- Ручной ввод ---
    if action.get("type") == "manual":
        serial_manual = action.get("serial")
        new_id = f"dev-{datetime.now().strftime('%Y%m%d%H%M%S')}"
        new_dev = {
            "id": new_id,
            "type_id": dev.get("type_id"),
            "serial": serial_manual,
            "year": dev.get("year"),
            "kip_last": "",
            "rep_last": "",
            "state": "Ожидает КИП",
            "slot_id": dev.get("slot_id"),
            "pilot": False,
            "note": "",
            "props": {},
            "pending_kip": True,
            "tag_status": "ok",
            "last_modified_at": now,
            "last_modified_by": user,
        }
        devices_data["devices"].append(new_dev)

        dev["state"] = "Не оказался на нужном месте"
        dev["loc"] = "KIP"
        dev["slot_id"] = None
        dev["last_modified_at"] = now
        dev["last_modified_by"] = user

        data_layer.save_devices(devices_data)
        data_layer.append_event("pending_approved", item["device_id"], user,
                                manual=True, new_serial=serial_manual)
        data["pending"] = [p for p in data["pending"] if p["id"] != pending_id]
        data_layer.save_pending(data)
        return {"ok": True, "msg": "Новый прибор создан"}

    # --- Правка полей ---
    for field, vals in (item.get("changes") or {}).items():
        dev[field] = vals["new"]
    dev["last_modified_at"] = now
    dev["last_modified_by"] = user

    if item.get("tag_status") is not None:
        dev["tag_status"] = item["tag_status"]
    if item.get("comment"):
        dev["note"] = item["comment"]

    dev["last_verified_at"] = now
    dev["last_verified_by"] = user

    data_layer.save_devices(devices_data)
    data_layer.append_event("pending_approved", item["device_id"], user,
                            changes=item.get("changes", {}))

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