import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from modules.speedometers import service, data as data_layer


def test_collect_rows_contract(isolated_data):
    """collect_rows возвращает ровно 5 значений (rows, nodes, devices, refs, serials_by_type)."""
    result = service.collect_rows()
    assert len(result) == 5, f"Контракт нарушен: {len(result)} значений вместо 5"
    rows, nodes, devices, refs, serials_by_type = result
    assert isinstance(rows, list)
    assert isinstance(nodes, list)
    assert isinstance(devices, list)
    assert isinstance(refs, dict)
    assert isinstance(serials_by_type, dict)


def test_collect_rows_serials_by_type(isolated_data):
    """serials_by_type — словарь {type_id: [serial, ...]}."""
    rows, nodes, devices, refs, serials_by_type = service.collect_rows()
    assert "RIS_V3M" in serials_by_type
    assert "776" in serials_by_type["RIS_V3M"]
    assert "882" in serials_by_type["DIS_ALFA_1M"]


def test_collect_rows_compatible_types(isolated_data):
    """У каждой строки есть compatible_types."""
    rows, *_ = service.collect_rows()
    device_rows = [r for r in rows if r["row_type"] == "device"]
    assert len(device_rows) > 0
    for r in device_rows:
        assert "compatible_types" in r
        ids = [t["id"] for t in r["compatible_types"]]
        assert "DIS_ALFA_1M" in ids
        assert "RIS_V3M" in ids


def test_collect_rows_available_for_replace(isolated_data):
    """У строк с прибором есть available_for_replace (того же типа)."""
    rows, *_ = service.collect_rows()
    device_rows = [r for r in rows if r["row_type"] == "device" and r.get("device")]
    assert len(device_rows) > 0
    for r in device_rows:
        assert "available_for_replace" in r
        # available — список (может быть пустым, если других приборов того же типа нет)
        assert isinstance(r["available_for_replace"], list)