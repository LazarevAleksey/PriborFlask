import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from modules.speedometers.logic import (
    compute_kip_status,
    compute_kip_next,
    format_date,
    build_slots_view,
)


def test_format_date():
    assert format_date("2026-06-09") == "09.06.2026"
    assert format_date("") == ""
    assert format_date(None) is None
    assert format_date("bad") == "bad"


def test_compute_kip_status_ok():
    dev = {"kip_last": "2027-02-06"}
    ref = {"kip": 12, "warn": 30}
    assert compute_kip_status(dev, ref, today=date(2026, 12, 14)) == "ok"


def test_compute_kip_status_warn():
    dev = {"kip_last": "2026-01-01"}
    ref = {"kip": 12, "warn": 30}
    # due = 2027-01-01, today = 2026-12-14 -> 18 дней -> warn
    assert compute_kip_status(dev, ref, today=date(2026, 12, 14)) == "warn"


def test_compute_kip_status_overdue():
    dev = {"kip_last": "2025-01-01"}
    ref = {"kip": 12, "warn": 30}
    assert compute_kip_status(dev, ref, today=date(2026, 12, 14)) == "overdue"


def test_compute_kip_status_empty():
    assert compute_kip_status(None, {"kip": 12}) == "empty"
    assert compute_kip_status({"kip_last": ""}, {"kip": 12}) == "empty"
    assert compute_kip_status({"kip_last": "2026-01-01"}, {"kip": 0}) == "empty"


# def test_compute_kip_next():
    # dev = {"kip_last": "2026-01-01"}
    # ref = {"kip": 12}
    # assert compute_kip_next(dev, ref) == "2026-12-28"  # 360 дней
    
def test_compute_kip_next():
    dev = {"kip_last": "2026-01-01"}
    ref = {"kip": 12}
    assert compute_kip_next(dev, ref) == "2027-01-01"  # ровно 1 год


def test_compute_kip_next_input():
    dev = {"kip_last": "2026-01-01"}
    ref = {"kip": 0, "kip_mode": "input"}
    assert compute_kip_next(dev, ref) is None


def test_build_slots_view_counts(fixture_structur, fixture_devices, fixture_refs):
    rows = build_slots_view(
        fixture_structur["nodes"],
        fixture_devices["devices"],
        fixture_refs["device_types"],
    )
    # 3 slot_speed + 2 fuse = 5 строк
    assert len(rows) == 5
    types = [r["row_type"] for r in rows]
    assert types.count("device") == 2   # dev-1, dev-2
    assert types.count("fuse") == 2     # dev-3 + пустое гнездо
    assert types.count("empty") == 1    # speed_stp_01


def test_build_slots_view_fuse_status(fixture_structur, fixture_devices, fixture_refs):
    rows = build_slots_view(
        fixture_structur["nodes"],
        fixture_devices["devices"],
        fixture_refs["device_types"],
    )
    fuse_rows = [r for r in rows if r["row_type"] == "fuse"]
    # Элемент 1 занят (dev-3), Элемент 2 пуст
    busy = [r for r in fuse_rows if r["status"] == "busy"]
    free = [r for r in fuse_rows if r["status"] == "free"]
    assert len(busy) == 1
    assert len(free) == 1