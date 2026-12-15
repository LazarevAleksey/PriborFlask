import json
import shutil
from pathlib import Path
import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def isolated_data(tmp_path, monkeypatch):
    """Копирует фикстуры во временную папку и подменяет пути data_layer."""
    (tmp_path / "data").mkdir()
    shutil.copy(FIXTURES / "structur.json", tmp_path / "structur.json")
    shutil.copy(FIXTURES / "refs.json", tmp_path / "data" / "refs.json")
    shutil.copy(FIXTURES / "devices.json", tmp_path / "data" / "devices.json")
    (tmp_path / "data" / "events.json").write_text('{"events": []}', encoding="utf-8")
    (tmp_path / "data" / "pending.json").write_text('{"pending": []}', encoding="utf-8")

    from modules.speedometers import data as data_layer
    monkeypatch.setattr(data_layer, "STRUCTUR_PATH", str(tmp_path / "structur.json"))
    monkeypatch.setattr(data_layer, "DEVICES_PATH", str(tmp_path / "data" / "devices.json"))
    monkeypatch.setattr(data_layer, "REFS_PATH", str(tmp_path / "data" / "refs.json"))
    monkeypatch.setattr(data_layer, "EVENTS_PATH", str(tmp_path / "data" / "events.json"))
    monkeypatch.setattr(data_layer, "PENDING_PATH", str(tmp_path / "data" / "pending.json"))
    return tmp_path

@pytest.fixture
def fixture_refs():
    with (FIXTURES / "refs.json").open(encoding="utf-8") as f:
        return json.load(f)

@pytest.fixture
def fixture_structur():
    with (FIXTURES / "structur.json").open(encoding="utf-8") as f:
        return json.load(f)

@pytest.fixture
def fixture_devices():
    with (FIXTURES / "devices.json").open(encoding="utf-8") as f:
        return json.load(f)

@pytest.fixture
def tmp_data(tmp_path):
    """Копирует фикстуры во временную папку и возвращает пути."""
    shutil.copy(FIXTURES / "structur.json", tmp_path / "structur.json")
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    shutil.copy(FIXTURES / "refs.json", data_dir / "refs.json")
    shutil.copy(FIXTURES / "devices.json", data_dir / "devices.json")
    return tmp_path