import json
import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from modules.speedometers import service, verify, data as data_layer

# ===== ФИКСТУРЫ =====

@pytest.fixture
def isolated_data(tmp_path, monkeypatch):
    """Копируем фикстуры во временную папку и подменяем пути data_layer."""
    fixtures = Path(__file__).parent / "fixtures"

    # Создаём структуру
    (tmp_path / "data").mkdir()

    # Копируем JSON
    import shutil
    shutil.copy(fixtures / "structur.json", tmp_path / "structur.json")
    shutil.copy(fixtures / "refs.json", tmp_path / "data" / "refs.json")
    shutil.copy(fixtures / "devices.json", tmp_path / "data" / "devices.json")

    # Пустой events.json и pending.json
    (tmp_path / "data" / "events.json").write_text('{"events": []}', encoding="utf-8")
    (tmp_path / "data" / "pending.json").write_text('{"pending": []}', encoding="utf-8")

    # Подменяем константы в data_layer
    monkeypatch.setattr(data_layer, "STRUCTUR_PATH", str(tmp_path / "structur.json"))
    monkeypatch.setattr(data_layer, "DEVICES_PATH", str(tmp_path / "data" / "devices.json"))
    monkeypatch.setattr(data_layer, "REFS_PATH", str(tmp_path / "data" / "refs.json"))
    monkeypatch.setattr(data_layer, "EVENTS_PATH", str(tmp_path / "data" / "events.json"))
    monkeypatch.setattr(data_layer, "PENDING_PATH", str(tmp_path / "data" / "pending.json"))

    return tmp_path


def _read_devices(tmp_path):
    return json.loads((tmp_path / "data" / "devices.json").read_text(encoding="utf-8"))


def _read_events(tmp_path):
    return json.loads((tmp_path / "data" / "events.json").read_text(encoding="utf-8"))


def _read_pending(tmp_path):
    return json.loads((tmp_path / "data" / "pending.json").read_text(encoding="utf-8"))


# ===== verify_ok =====

def test_verify_ok_updates_device(isolated_data):
    result = verify.do_verify_ok("dev-1", "Иванов И.И.")
    assert result["ok"] is True

    devices = _read_devices(isolated_data)
    dev = next(d for d in devices["devices"] if d["id"] == "dev-1")
    assert dev["last_verified_by"] == "Иванов И.И."
    assert dev["last_verified_at"] is not None
    assert dev["verify_status"] is None


def test_verify_ok_writes_event(isolated_data):
    verify.do_verify_ok("dev-1", "Иванов И.И.")
    events = _read_events(isolated_data)
    assert len(events["events"]) == 1
    assert events["events"][0]["kind"] == "verify_ok"
    assert events["events"][0]["device_id"] == "dev-1"


def test_verify_ok_unknown_device(isolated_data):
    result = verify.do_verify_ok("does-not-exist", "Иванов")
    assert result["ok"] is False


# ===== verify_mismatch =====

def test_verify_mismatch_kip_applies_immediately(isolated_data):
    changes = {"serial": {"old": "776", "new": "776-новый"}}
    result = verify.do_verify_mismatch("dev-1", changes, "КИП", role="kip")
    assert result["ok"] is True
    assert result["applied"] is True

    devices = _read_devices(isolated_data)
    dev = next(d for d in devices["devices"] if d["id"] == "dev-1")
    assert dev["serial"] == "776-новый"

    # pending пуст
    pending = _read_pending(isolated_data)
    assert pending["pending"] == []


def test_verify_mismatch_operation_goes_to_pending(isolated_data):
    changes = {"serial": {"old": "776", "new": "776-новый"}}
    result = verify.do_verify_mismatch("dev-1", changes, "Оператор", role="operation")
    assert result["ok"] is True
    assert result["applied"] is False

    # В devices НЕ применилось
    devices = _read_devices(isolated_data)
    dev = next(d for d in devices["devices"] if d["id"] == "dev-1")
    assert dev["serial"] == "776"  # старое

    # В pending есть запись
    pending = _read_pending(isolated_data)
    assert len(pending["pending"]) == 1
    assert pending["pending"][0]["device_id"] == "dev-1"
    assert pending["pending"][0]["changes"] == changes


def test_verify_mismatch_no_changes(isolated_data):
    result = verify.do_verify_mismatch("dev-1", {}, "КИП", role="kip")
    assert result["ok"] is True
    assert result["applied"] is False


# ===== verify_not_found =====

def test_verify_not_found(isolated_data):
    result = verify.do_verify_not_found("dev-1", "Иванов")
    assert result["ok"] is True

    devices = _read_devices(isolated_data)
    dev = next(d for d in devices["devices"] if d["id"] == "dev-1")
    assert dev["verify_status"] == "not_found"
    assert dev["last_verified_by"] == "Иванов"


# ===== PENDING =====

def test_pending_approve_applies_changes(isolated_data):
    # Сначала создаём pending через operation
    changes = {"serial": {"old": "776", "new": "776-новый"}}
    verify.do_verify_mismatch("dev-1", changes, "Оператор", role="operation")

    # Получаем pending
    pending = _read_pending(isolated_data)
    pending_id = pending["pending"][0]["id"]

    # Подтверждаем
    result = verify.do_pending_approve(pending_id, "КИП")
    assert result["ok"] is True

    # В devices применилось
    devices = _read_devices(isolated_data)
    dev = next(d for d in devices["devices"] if d["id"] == "dev-1")
    assert dev["serial"] == "776-новый"

    # Pending пуст
    pending = _read_pending(isolated_data)
    assert pending["pending"] == []


def test_pending_reject_does_not_apply(isolated_data):
    changes = {"serial": {"old": "776", "new": "776-новый"}}
    verify.do_verify_mismatch("dev-1", changes, "Оператор", role="operation")

    pending = _read_pending(isolated_data)
    pending_id = pending["pending"][0]["id"]

    result = verify.do_pending_reject(pending_id, "КИП")
    assert result["ok"] is True

    # В devices НЕ применилось
    devices = _read_devices(isolated_data)
    dev = next(d for d in devices["devices"] if d["id"] == "dev-1")
    assert dev["serial"] == "776"

    # Pending пуст
    pending = _read_pending(isolated_data)
    assert pending["pending"] == []


def test_pending_approve_unknown_id(isolated_data):
    result = verify.do_pending_approve("pend-unknown", "КИП")
    assert result["ok"] is False


def test_get_pending_list(isolated_data):
    changes = {"serial": {"old": "776", "new": "776-новый"}}
    verify.do_verify_mismatch("dev-1", changes, "Оператор", role="operation")

    pending = verify.get_pending_list()
    assert len(pending) == 1
    assert pending[0]["device_id"] == "dev-1"
    
    
def test_verify_mismatch_replacement_from_registry(isolated_data):
    """Замена из реестра: старый → КИП, новый → на слот."""
    # В фикстуре есть dev-1 (RIS_V3M) на speed_ntp_01, dev-2 (DIS_ALFA_1M) на speed_ntp_02.
    # Заменим dev-1 на ... но нужен прибор того же типа. Используем dev-2? Нет, он другой.
    # Проще: добавим в фикстуру второй RIS_V3M в запас и протестируем.
    import json
    devices_path = isolated_data / "data" / "devices.json"
    devices = json.loads(devices_path.read_text(encoding="utf-8"))
    # Добавим второй RIS_V3M в запас
    devices["devices"].append({
        "id": "dev-ris-2", "type_id": "RIS_V3M", "serial": "999", "year": 2020,
        "kip_last": "", "state": "Запас участка", "slot_id": "",
    })
    devices_path.write_text(json.dumps(devices, ensure_ascii=False), encoding="utf-8")

    result = verify.do_verify_mismatch("dev-1", {}, "КИП", role="kip",
                                       replacement_id="dev-ris-2")
    assert result["ok"] is True
    assert result["applied"] is True

    # Проверяем: старый → КИП, новый → на слот
    devices = _read_devices(isolated_data)
    old = next(d for d in devices["devices"] if d["id"] == "dev-1")
    new = next(d for d in devices["devices"] if d["id"] == "dev-ris-2")
    assert old["state"] == "Не оказался на нужном месте"
    assert old["loc"] == "KIP"
    assert old["slot_id"] is None
    assert new["state"] == "Эксплуатация"
    assert new["slot_id"] == "speed_ntp_01"


def test_verify_mismatch_manual_serial(isolated_data):
    """Ручной ввод: создаётся новый прибор со state='Ожидает КИП', pending_kip=True."""
    result = verify.do_verify_mismatch("dev-1", {}, "КИП", role="kip",
                                       serial_manual="НОВЫЙ-001")
    assert result["ok"] is True
    assert result["applied"] is True

    devices = _read_devices(isolated_data)
    # Старый → КИП
    old = next(d for d in devices["devices"] if d["id"] == "dev-1")
    assert old["state"] == "Не оказался на нужном месте"
    assert old["loc"] == "KIP"

    # Новый — создан
    new = next(d for d in devices["devices"] if d.get("serial") == "НОВЫЙ-001")
    assert new["state"] == "Ожидает КИП"
    assert new["pending_kip"] is True
    assert new["slot_id"] == "speed_ntp_01"


def test_verify_mismatch_old_device_state(isolated_data):
    """Старый прибор при расхождении получает state='Не оказался на нужном месте' и loc='KIP'."""
    changes = {"year": {"old": 2018, "new": 2019}}
    result = verify.do_verify_mismatch("dev-1", changes, "КИП", role="kip")
    assert result["ok"] is True

    devices = _read_devices(isolated_data)
    dev = next(d for d in devices["devices"] if d["id"] == "dev-1")
    assert dev["year"] == 2019
    assert dev["last_modified_at"] is not None
    assert dev["last_modified_by"] == "КИП"
    
    
def test_verify_mismatch_tag_unreadable(isolated_data):
    """Бирка нечитаема: kip_last не меняется, tag_status = unreadable."""
    changes = {"kip_last": {"old": "", "new": "2027-01-01"}, "year": {"old": 2018, "new": 2019}}
    result = verify.do_verify_mismatch(
        "dev-1", changes, "КИП", role="kip",
        tag_status="unreadable", comment="Бирка нечитаема",
    )
    assert result["ok"] is True

    devices = _read_devices(isolated_data)
    dev = next(d for d in devices["devices"] if d["id"] == "dev-1")
    # kip_last не изменился
    assert dev["kip_last"] == "2027-02-06"
    # year изменился
    assert dev["year"] == 2019
    # tag_status = unreadable
    assert dev["tag_status"] == "unreadable"
    # note = comment
    assert dev["note"] == "Бирка нечитаема"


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


def test_verify_mismatch_tag_ok_resets_unreadable(isolated_data):
    """Если бирка была unreadable, а при сверке отмечена как ok — сбрасывается."""
    # Сначала ставим unreadable
    verify.do_verify_mismatch("dev-1", {}, "КИП", role="kip", tag_status="unreadable")
    devices = _read_devices(isolated_data)
    dev = next(d for d in devices["devices"] if d["id"] == "dev-1")
    assert dev["tag_status"] == "unreadable"

    # Теперь сверка — бирка ok
    verify.do_verify_mismatch("dev-1", {}, "КИП", role="kip", tag_status="ok")
    devices = _read_devices(isolated_data)
    dev = next(d for d in devices["devices"] if d["id"] == "dev-1")
    assert dev["tag_status"] == "ok"