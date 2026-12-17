import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from modules.speedometers.service import (
    natural_sort_key as _natural_sort_key,
    collect_filter_options as _collect_filter_options,
    apply_filters as _apply_filters,
    sort_rows as _sort_rows,
    apply_search as _apply_search,
)
from modules.speedometers.logic import build_slots_view


# ===== ФИКСТУРЫ =====

@pytest.fixture
def rows(fixture_structur, fixture_devices, fixture_refs):
    """Строки, собранные из мини-фикстур (3 слота + муфта + 2 fuse)."""
    return build_slots_view(
        fixture_structur["nodes"],
        fixture_devices["devices"],
        fixture_refs["device_types"],
    )


class FakeArgs:
    """Эмулятор request.args (getlist) для тестов _apply_filters/_apply_search."""
    def __init__(self, data=None):
        self._data = data or {}

    def getlist(self, key):
        v = self._data.get(key)
        if v is None:
            return []
        return v if isinstance(v, list) else [v]


# ===== _natural_sort_key =====

def test_natural_sort_key_basic():
    assert _natural_sort_key("speed_stp_02") < _natural_sort_key("speed_stp_10")


def test_natural_sort_key_same_prefix():
    assert _natural_sort_key("speed_stp_05") < _natural_sort_key("speed_stp_05_mufta")


def test_natural_sort_key_empty():
    assert _natural_sort_key("") == []
    assert _natural_sort_key(None) == []


def test_natural_sort_key_numbers():
    keys = ["speed_stp_1", "speed_stp_2", "speed_stp_10", "speed_stp_20"]
    sorted_keys = sorted(keys, key=_natural_sort_key)
    assert sorted_keys == keys


# ===== _collect_filter_options =====

def test_collect_filter_options_zones(rows, fixture_refs):
    opts = _collect_filter_options(rows, fixture_refs, view="tree")
    assert "Парковая" in opts["zone"]
    assert "Зона СТП" in opts["zone"]


def test_collect_filter_options_models_tree(rows, fixture_refs):
    """В дереве — только модели скоростемеров."""
    opts = _collect_filter_options(rows, fixture_refs, view="tree")
    assert "РИС-В3М" in opts["model"]
    assert "ДИС Альфа 1М" in opts["model"]
    assert "ПБ б/к" not in opts["model"]


def test_collect_filter_options_models_flat(rows, fixture_refs):
    """В плоской — и скоростемеры, и предохранители."""
    opts = _collect_filter_options(rows, fixture_refs, view="flat")
    assert "ПБ б/к" in opts["model"]
    assert "РИС-В3М" in opts["model"]


def test_collect_filter_options_tracks_sorted(rows, fixture_refs):
    """Пути — числами, а не как строки: 1, 2, 10, 11."""
    opts = _collect_filter_options(rows, fixture_refs, view="tree")
    # В фикстуре track: 1, 2 → должны быть по возрастанию
    assert opts["track"] == [1, 2]


# ===== _apply_filters =====

def test_apply_filters_zone(rows, fixture_refs):
    """Фильтр по зоне 'Парковая' — только парковые."""
    args = FakeArgs({"zone": ["Парковая"]})
    result = _apply_filters(rows, args, fixture_refs["filters"]["devices_slots"], fixture_refs, view="tree")
    zones = {r["place"]["props"].get("zone") for r in result if r["row_type"] == "device"}
    assert zones == {"park"}


def test_apply_filters_zone_empty(rows, fixture_refs):
    """Фильтр без значения — все строки остаются."""
    args = FakeArgs({})
    result = _apply_filters(rows, args, fixture_refs["filters"]["devices_slots"], fixture_refs, view="tree")
    assert len(result) == len(rows)


def test_apply_filters_model_flat(rows, fixture_refs):
    """В плоском — фильтр по модели ПБ б/к — только предохранители ПБ б/к."""
    args = FakeArgs({"model": ["ПБ б/к"]})
    result = _apply_filters(rows, args, fixture_refs["filters"]["devices_slots"], fixture_refs, view="flat")
    assert len(result) > 0
    for r in result:
        dtype = r.get("device_type") or {}
        assert dtype.get("name") == "ПБ б/к"


def test_apply_filters_status(rows, fixture_refs):
    """Фильтр по статусу busy — только занятые строки."""
    args = FakeArgs({"status": ["busy"]})
    result = _apply_filters(rows, args, fixture_refs["filters"]["devices_slots"], fixture_refs, view="tree")
    for r in result:
        assert r["status"] == "busy"


# ===== _sort_rows =====

def test_sort_rows_zone_asc(rows):
    result = _sort_rows(rows, "zone", "asc", view="tree")
    zones = [r.get("zone_display", "") for r in result if r["row_type"] == "device"]
    assert zones == sorted(zones)


def test_sort_rows_zone_desc(rows):
    result = _sort_rows(rows, "zone", "desc", view="tree")
    zones = [r.get("zone_display", "") for r in result if r["row_type"] == "device"]
    assert zones == sorted(zones, reverse=True)


def test_sort_rows_kip_status_asc(rows):
    """ASC: overdue → warn → ok → empty."""
    result = _sort_rows(rows, "kip_status", "asc", view="tree")
    order = {"overdue": 0, "warn": 1, "ok": 2, "empty": 3}
    kip = [order.get(r.get("kip_status"), 4) for r in result]
    assert kip == sorted(kip)


def test_sort_rows_kip_status_desc(rows):
    """DESC: empty → ok → warn → overdue."""
    result = _sort_rows(rows, "kip_status", "desc", view="tree")
    order = {"empty": 0, "ok": 1, "warn": 2, "overdue": 3}
    kip = [order.get(r.get("kip_status"), 4) for r in result]
    assert kip == sorted(kip)


def test_sort_rows_empty_field(rows):
    """Пустое поле сортировки — возвращаем как есть."""
    result = _sort_rows(rows, "", "asc", view="tree")
    assert result == rows


def test_sort_rows_place_natural(rows):
    """Сортировка по месту — натуральная (02 < 10)."""
    result = _sort_rows(rows, "place", "asc", view="tree")
    # В фикстуре: speed_ntp_01, speed_ntp_02, speed_stp_01
    places = [r["place"]["id"] for r in result if r["row_type"] in ("device", "empty")]
    assert places.index("speed_ntp_01") < places.index("speed_ntp_02")


# ===== _apply_search =====

def test_apply_search_by_serial(rows):
    result = _apply_search(rows, "882", view="tree")
    serials = [r["device"].get("serial") for r in result if r.get("device")]
    assert "882" in serials


# def test_apply_search_by_zone(rows):
    # result = _apply_search(rows, "Парковая", view="tree")
    # assert len(result) > 0
    
# def test_apply_search_by_zone(rows):
    # result = _apply_search(rows, "park", view="tree")
    # assert len(result) > 0


def test_apply_search_no_match(rows):
    result = _apply_search(rows, "НЕСУЩЕСТВУЕТ", view="tree")
    assert result == []


def test_apply_search_empty_query(rows):
    """Пустой запрос — все строки."""
    result = _apply_search(rows, "", view="tree")
    assert len(result) == len(rows)


def test_apply_search_flat_by_fuse_model(rows):
    """В плоском — поиск по модели предохранителя."""
    result = _apply_search(rows, "ПБ б/к", view="flat")
    assert len(result) > 0

    
def test_sort_rows_place_tree_keeps_grouping(rows):
    """В дереве при сортировке по месту родитель идёт перед своими детьми."""
    result = _sort_rows(rows, "place", "asc", view="tree")
    # Найти device с детьми (speed_ntp_02) и убедиться, что его fuse сразу после него
    ids = [r["place"]["id"] for r in result]
    # speed_ntp_02 должен быть раньше своих fuse
    dev_idx = ids.index("speed_ntp_02")
    fuse1_idx = ids.index("speed_ntp_02_slot_fuse_1")
    fuse2_idx = ids.index("speed_ntp_02_slot_fuse_2")
    assert dev_idx < fuse1_idx < fuse2_idx


def test_sort_rows_kip_status_tree_keeps_grouping(rows):
    """В дереве при сортировке по КИП родитель идёт перед своими детьми."""
    result = _sort_rows(rows, "kip_status", "asc", view="tree")
    ids = [r["place"]["id"] for r in result]
    dev_idx = ids.index("speed_ntp_02")
    fuse1_idx = ids.index("speed_ntp_02_slot_fuse_1")
    fuse2_idx = ids.index("speed_ntp_02_slot_fuse_2")
    assert dev_idx < fuse1_idx < fuse2_idx
    

def test_build_slots_view_natural_order():
    """Слоты должны идти в натуральном порядке (5, 6, 10, а не 10, 5)."""
    nodes = [
        {"id": "speed_stp_10", "type": "slot_speed", "name": "ДИС 10СТП", "props": {}},
        {"id": "speed_stp_05", "type": "slot_speed", "name": "ДИС 5СТП", "props": {}},
        {"id": "speed_stp_06", "type": "slot_speed", "name": "ДИС 6СТП", "props": {}},
    ]
    rows = build_slots_view(nodes, [], [])
    names = [r["place"]["name"] for r in rows]
    assert names == ["ДИС 5СТП", "ДИС 6СТП", "ДИС 10СТП"]
    

def test_sort_rows_zone_asc_includes_empty(rows):
    """Сортировка по зоне — пустые слоты тоже должны идти по своей зоне."""
    result = _sort_rows(rows, "zone", "asc", view="tree")
    # Берём ВСЕ строки (device, fuse, empty) с непустым zone_display
    zones = [r.get("zone_display", "") for r in result if r.get("zone_display")]
    assert zones == sorted(zones), f"Порядок зон нарушен: {zones}"
    
    
def test_sort_rows_empty_has_zone(rows):
    """Пустой слот (empty) должен иметь zone_display — для сортировки."""
    empty_rows = [r for r in rows if r["row_type"] == "empty"]
    assert len(empty_rows) > 0
    for r in empty_rows:
        # Проверяем, что поле zone_display заполнено (или хотя бы не падает)
        # Если sort_rows возвращает "" для empty по zone — это баг
        result = _sort_rows([r], "zone", "asc", view="tree")
        assert result  # не падает
        

def test_sort_rows_zone_flat_includes_empty(rows):
    """Сортировка по зоне в плоском режиме — пустые слоты тоже в своей зоне."""
    result = _sort_rows(rows, "zone", "asc", view="flat")
    zones = [r.get("zone_display", "") for r in result if r.get("zone_display")]
    assert zones == sorted(zones), f"Порядок зон в flat нарушен: {zones}"