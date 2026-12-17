import json
import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from modules.speedometers import verify, data as data_layer


# ===== ВСПОМОГАТЕЛЬНЫЕ =====

def _read_devices(tmp_path):
    return json.loads((tmp_path / "data" / "devices.json").read_text(encoding="utf-8"))


def _read_events(tmp_path):
    return json.loads((tmp_path / "data" / "events.json").read_text(encoding="utf-8"))


def _read_pending(tmp_path):
    return json.loads((tmp_path / "data" / "pending.json").read_text(encoding="utf-8"))


def _dev_by_id(devices, dev_id):
    return next(d for d in devices["devices"] if d["id"] == dev_id)


# ===== 1. «Всё верно» =====

def test_verify_ok_sets_date_and_user(isolated_data):
    result = verify.do_verify_ok("dev-1", "Иванов И.И.")
    assert result["ok"] is True
    dev = _dev_by_id(_read_devices(isolated_data), "dev-1")
    assert dev["last_verified_at"] is not None
    assert dev["last_verified_by"] == "Иванов И.И."
    assert dev["verify_status"] is None


def test_verify_ok_writes_event(isolated_data):
    verify.do_verify_ok("dev-1", "Иванов И.И.")
    events = _read_events(isolated_data)
    assert events["events"][-1]["kind"] == "verify_ok"


# ===== 2. «Не найден» =====

def test_verify_not_found_sets_status(isolated_data):
    result = verify.do_verify_not_found("dev-1", "Иванов И.И.")
    assert result["ok"] is True
    dev = _dev_by_id(_read_devices(isolated_data), "dev-1")
    assert dev["verify_status"] == "not_found"
    assert dev["last_verified_by"] == "Иванов И.И."


# ===== 3. «Есть расхождения» — «Данные не те» =====

def test_verify_mismatch_year_change(isolated_data):
    """Правка года: year меняется, last_modified_at обновляется."""
    changes = {"year": {"old": 2018, "new": 2019}}
    result = verify.do_verify_mismatch("dev-1", changes, "КИП", role="kip")
    assert result["ok"] is True
    dev = _dev_by_id(_read_devices(isolated_data), "dev-1")
    assert dev["year"] == 2019
    assert dev["last_modified_at"] is not None
    assert dev["last_modified_by"] == "КИП"


def test_verify_mismatch_kip_change(isolated_data):
    """Правка даты КИП."""
    changes = {"kip_last": {"old": "2027-02-06", "new": "2027-03-01"}}
    result = verify.do_verify_mismatch("dev-1", changes, "КИП", role="kip")
    assert result["ok"] is True
    dev = _dev_by_id(_read_devices(isolated_data), "dev-1")
    assert dev["kip_last"] == "2027-03-01"


def test_verify_mismatch_operation_goes_to_pending(isolated_data):
    """Для operation — pending."""
    changes = {"year": {"old": 2018, "new": 2019}}
    result = verify.do_verify_mismatch("dev-1", changes, "Оператор", role="operation")
    assert result["ok"] is True
    assert result["applied"] is False
    # В devices НЕ применено
    dev = _dev_by_id(_read_devices(isolated_data), "dev-1")
    assert dev["year"] == 2018
    # В pending — запись
    pending = _read_pending(isolated_data)
    assert len(pending["pending"]) == 1
    assert pending["pending"][0]["device_id"] == "dev-1"


# ===== 3. «Есть расхождения» — «Прибор не тот» (замена) =====

def test_verify_mismatch_replacement_from_registry(isolated_data):
    """Замена: старый → «Не оказался на нужном месте» (КИП), новый → на слот."""
    # Добавим второй RIS_V3M в запас
    devices_path = isolated_data / "data" / "devices.json"
    devices = json.loads(devices_path.read_text(encoding="utf-8"))
    devices["devices"].append({
        "id": "dev-ris-2", "type_id": "RIS_V3M", "serial": "999", "year": 2020,
        "kip_last": "", "state": "Запас участка", "slot_id": "",
    })
    devices_path.write_text(json.dumps(devices, ensure_ascii=False), encoding="utf-8")

    result = verify.do_verify_mismatch("dev-1", {}, "КИП", role="kip",
                                       replacement_id="dev-ris-2")
    assert result["ok"] is True
    assert result["applied"] is True

    data = _read_devices(isolated_data)
    old = _dev_by_id(data, "dev-1")
    new = _dev_by_id(data, "dev-ris-2")
    assert old["state"] == "Не оказался на нужном месте"
    assert old["loc"] == "KIP"
    assert old["slot_id"] is None
    assert new["state"] == "Эксплуатация"
    assert new["slot_id"] == "speed_ntp_01"


# ===== 3. «Есть расхождения» — «Другой» (ручной ввод) =====

def test_verify_mismatch_manual_serial(isolated_data):
    """Ручной ввод: создаётся новый прибор со state='Ожидает КИП', pending_kip=True."""
    result = verify.do_verify_mismatch("dev-1", {}, "КИП", role="kip",
                                       serial_manual="НОВЫЙ-001")
    assert result["ok"] is True
    assert result["applied"] is True

    data = _read_devices(isolated_data)
    old = _dev_by_id(data, "dev-1")
    assert old["state"] == "Не оказался на нужном месте"
    assert old["loc"] == "KIP"

    new = next(d for d in data["devices"] if d.get("serial") == "НОВЫЙ-001")
    assert new["state"] == "Ожидает КИП"
    assert new["pending_kip"] is True
    assert new["slot_id"] == "speed_ntp_01"


# ===== 4. Бирка =====

def test_verify_mismatch_tag_unreadable(isolated_data):
    """Бирка нечитаема: kip_last не меняется, tag_status = unreadable."""
    changes = {
        "kip_last": {"old": "2027-02-06", "new": "2027-03-01"},
        "year": {"old": 2018, "new": 2019},
    }
    result = verify.do_verify_mismatch(
        "dev-1", changes, "КИП", role="kip",
        tag_status="unreadable", comment="Бирка нечитаема",
    )
    assert result["ok"] is True

    dev = _dev_by_id(_read_devices(isolated_data), "dev-1")
    assert dev["kip_last"] == "2027-02-06"   # НЕ изменился
    assert dev["year"] == 2019              # изменился
    assert dev["tag_status"] == "unreadable"
    assert dev["note"] == "Бирка нечитаема"


def test_verify_mismatch_tag_ok_resets_unreadable(isolated_data):
    """Если бирка была unreadable, а при сверке отмечена как ok — сбрасывается."""
    verify.do_verify_mismatch("dev-1", {}, "КИП", role="kip", tag_status="unreadable")
    dev = _dev_by_id(_read_devices(isolated_data), "dev-1")
    assert dev["tag_status"] == "unreadable"

    verify.do_verify_mismatch("dev-1", {}, "КИП", role="kip", tag_status="ok")
    dev = _dev_by_id(_read_devices(isolated_data), "dev-1")
    assert dev["tag_status"] == "ok"


# ===== 5. Комментарий =====

def test_verify_mismatch_comment_in_event(isolated_data):
    """Комментарий попадает в events.json."""
    changes = {"year": {"old": 2018, "new": 2019}}
    verify.do_verify_mismatch(
        "dev-1", changes, "КИП", role="kip",
        tag_status="ok", comment="Год не совпадал",
    )
    events = _read_events(isolated_data)
    last = events["events"][-1]
    assert last["kind"] == "verify_mismatch"
    assert last["comment"] == "Год не совпадал"


# ===== 6. last_modified_at =====

def test_verify_mismatch_updates_last_modified(isolated_data):
    """last_modified_at / last_modified_by обновляются при любом изменении."""
    changes = {"year": {"old": 2018, "new": 2019}}
    verify.do_verify_mismatch("dev-1", changes, "Петров П.П.", role="kip")
    dev = _dev_by_id(_read_devices(isolated_data), "dev-1")
    assert dev["last_modified_at"] is not None
    assert dev["last_modified_by"] == "Петров П.П."


# ===== 7. Поля для колонки «Сверка» (через build_slots_view) =====

def test_build_slots_view_verify_fields(fixture_structur, fixture_devices, fixture_refs):
    """build_slots_view заполняет last_verified_at, verify_status, tag_status, pending_kip."""
    from modules.speedometers.logic import build_slots_view

    rows = build_slots_view(
        fixture_structur["nodes"],
        fixture_devices["devices"],
        fixture_refs["device_types"],
    )
    device_rows = [r for r in rows if r["row_type"] == "device"]
    assert len(device_rows) > 0
    for r in device_rows:
        # Поля должны быть (могут быть None / False)
        assert "last_verified_at" in r
        assert "last_verified_by" in r
        assert "verify_status" in r
        assert "pending_kip" in r
        assert "tag_status" in r
        
def test_verify_mismatch_replacement_unknown(isolated_data):
    """replacement_id не существует → ok=False."""
    result = verify.do_verify_mismatch("dev-1", {}, "КИП", role="kip",
                                       replacement_id="does-not-exist")
    assert result["ok"] is False
    assert result["applied"] is False


def test_verify_mismatch_replacement_self(isolated_data):
    """Замена на самого себя — не должна менять (или ошибка)."""
    result = verify.do_verify_mismatch("dev-1", {}, "КИП", role="kip",
                                       replacement_id="dev-1")
    # по логике: dev и new_dev — один и тот же → state станет «Не оказался»,
    # а потом сразу «Эксплуатация» — результат непредсказуем.
    # Тест должен проверить: либо ошибка, либо dev остаётся в эксплуатации.
    assert result["ok"] is False or _dev_by_id(_read_devices(isolated_data), "dev-1")["state"] == "Эксплуатация"
    
    
def test_verify_mismatch_replacement_unknown(isolated_data):
    """replacement_id не существует → ok=False."""
    result = verify.do_verify_mismatch("dev-1", {}, "КИП", role="kip",
                                       replacement_id="does-not-exist")
    assert result["ok"] is False
    assert result["applied"] is False


def test_verify_mismatch_replacement_self(isolated_data):
    """Замена на самого себя — не должна менять (или ошибка)."""
    result = verify.do_verify_mismatch("dev-1", {}, "КИП", role="kip",
                                       replacement_id="dev-1")
    # по логике: dev и new_dev — один и тот же → state станет «Не оказался»,
    # а потом сразу «Эксплуатация» — результат непредсказуем.
    # Тест должен проверить: либо ошибка, либо dev остаётся в эксплуатации.
    assert result["ok"] is False or _dev_by_id(_read_devices(isolated_data), "dev-1")["state"] == "Эксплуатация"
    
    
def test_verify_mismatch_operation_replacement_pending(isolated_data):
    """operation + замена → pending (не сразу)."""
    devices_path = isolated_data / "data" / "devices.json"
    devices = json.loads(devices_path.read_text(encoding="utf-8"))
    devices["devices"].append({
        "id": "dev-ris-2", "type_id": "RIS_V3M", "serial": "999", "year": 2020,
        "kip_last": "", "state": "Запас участка", "slot_id": "",
    })
    devices_path.write_text(json.dumps(devices, ensure_ascii=False), encoding="utf-8")

    result = verify.do_verify_mismatch("dev-1", {}, "Оператор", role="operation",
                                       replacement_id="dev-ris-2")
    # По текущей логике — applied=True (сразу), но по концепции должно быть pending.
    assert result["applied"] is False, "operation + замена должна уходить в pending"
    
def test_verify_ok_resets_not_found(isolated_data):
    """verify_ok после not_found — сбрасывает verify_status."""
    verify.do_verify_not_found("dev-1", "Иванов")
    dev = _dev_by_id(_read_devices(isolated_data), "dev-1")
    assert dev["verify_status"] == "not_found"

    verify.do_verify_ok("dev-1", "Петров")
    dev = _dev_by_id(_read_devices(isolated_data), "dev-1")
    assert dev["verify_status"] is None
    
def test_verify_not_found_keeps_slot(isolated_data):
    """not_found — прибор остаётся на слоте."""
    verify.do_verify_not_found("dev-1", "Иванов")
    dev = _dev_by_id(_read_devices(isolated_data), "dev-1")
    assert dev["slot_id"] == "speed_ntp_01"  # не изменился
    
    
def test_verify_mismatch_comment_overwrites_note(isolated_data):
    """comment перезаписывает note прибора."""
    devices_path = isolated_data / "data" / "devices.json"
    devices = json.loads(devices_path.read_text(encoding="utf-8"))
    for d in devices["devices"]:
        if d["id"] == "dev-1":
            d["note"] = "Старая заметка"
    devices_path.write_text(json.dumps(devices, ensure_ascii=False), encoding="utf-8")

    verify.do_verify_mismatch("dev-1", {}, "КИП", role="kip", comment="Новый комментарий")
    dev = _dev_by_id(_read_devices(isolated_data), "dev-1")
    # Сейчас — перезаписывается (note = comment). Если хотите сохранять старую — надо менять код.
    assert dev["note"] == "Новый комментарий"
    
def test_verify_mismatch_tag_none_keeps_status(isolated_data):
    """tag_status=None — не меняет tag_status прибора."""
    verify.do_verify_mismatch("dev-1", {}, "КИП", role="kip", tag_status="unreadable")
    dev = _dev_by_id(_read_devices(isolated_data), "dev-1")
    assert dev["tag_status"] == "unreadable"

    # Теперь без tag_status — не должен сбрасываться
    verify.do_verify_mismatch("dev-1", {}, "КИП", role="kip", tag_status=None)
    dev = _dev_by_id(_read_devices(isolated_data), "dev-1")
    # Если сбрасывается — это баг для повторной сверки.
    assert dev["tag_status"] == "unreadable"
    
    
def test_pending_approve_applies_replacement(isolated_data):
    """pending с заменой — approve применяет замену."""
    devices_path = isolated_data / "data" / "devices.json"
    devices = json.loads(devices_path.read_text(encoding="utf-8"))
    devices["devices"].append({
        "id": "dev-ris-2", "type_id": "RIS_V3M", "serial": "999", "year": 2020,
        "kip_last": "", "state": "Запас участка", "slot_id": "",
    })
    devices_path.write_text(json.dumps(devices, ensure_ascii=False), encoding="utf-8")

    # operation → pending
    verify.do_verify_mismatch("dev-1", {}, "Оператор", role="operation",
                              replacement_id="dev-ris-2")
    pending = _read_pending(isolated_data)
    assert len(pending["pending"]) == 1
    pid = pending["pending"][0]["id"]

    # approve
    verify.do_pending_approve(pid, "КИП")
    data = _read_devices(isolated_data)
    old = _dev_by_id(data, "dev-1")
    new = _dev_by_id(data, "dev-ris-2")
    assert old["state"] == "Не оказался на нужном месте"
    assert new["state"] == "Эксплуатация"
    
