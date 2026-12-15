# tests/test_routes_smoke.py
import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))


@pytest.fixture
def client_logged_in(monkeypatch):
    """Test client с авторизованной сессией (замоканной)."""
    from app import app
    app.config["TESTING"] = True
    
    # Подменяем данные на фикстуры
    from modules.speedometers import data as data_layer
    fixtures = Path(__file__).parent / "fixtures"
    # (или isolated_data — если вынесете в conftest)
    
    with app.test_client() as client:
        with client.session_transaction() as sess:
            sess["user_id"] = "test-user"
            sess["role"] = "kip"
            sess["fio"] = "Тестовый Пользователь"
        yield client


def test_slots_view_returns_200(client_logged_in):
    """GET /speedometers/slots — должен вернуть 200 (без 500)."""
    resp = client_logged_in.get("/speedometers/slots")
    assert resp.status_code == 200, f"Ожидался 200, получен {resp.status_code}"


def test_slots_view_flat_returns_200(client_logged_in):
    """GET /speedometers/slots?view=flat — 200."""
    resp = client_logged_in.get("/speedometers/slots?view=flat")
    assert resp.status_code == 200