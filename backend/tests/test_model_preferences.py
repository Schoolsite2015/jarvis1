"""Real SQLite preference tests plus explicitly mocked REST/WebSocket failures."""

import asyncio
import sqlite3
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from backend.brain import router as router_module
from backend.brain.router import ModelRole, ModelRoleConfig, ModelRouter, ModelSafetyViolationError
from backend.core.config import get_settings
from backend.storage.database import DatabaseManager
from backend.storage.settings_store import SettingsStore


@pytest.fixture
def store(tmp_path):
    return SettingsStore(DatabaseManager(tmp_path / "preferences.db"))


def test_rest_and_websocket_use_one_model_router():
    from backend.api.websocket import model_router

    assert model_router is router_module.model_router


async def test_selected_roles_survive_new_router_and_discovery(store):
    selected = ModelRouter()
    await selected.save_role_models({ModelRole.FAST_CHAT: "qwen2.5:3b", ModelRole.VISION: "llava:7b"}, store)
    restarted = ModelRouter()
    assert await restarted.restore_saved_roles(store) == {"fast_chat": "qwen2.5:3b", "vision": "llava:7b"}
    restarted.auto_assign_from_installed(["qwen3:0.6b", "llama3.2:3b", "qwen2.5:3b"])
    assert restarted.config.fast_chat == "qwen2.5:3b"
    assert restarted.config.reasoning == "qwen3:0.6b"
    assert restarted.config.vision == "llava:7b"


async def test_legacy_keys_and_unavailable_preferences_are_preserved(store):
    await store.set("model_fast_chat", "not-installed:local-test")
    restored = ModelRouter()
    await restored.restore_saved_roles(store)
    restored.auto_assign_from_installed(["qwen3:0.6b"])
    assert restored.config.fast_chat == "not-installed:local-test"
    assert await store.get("model_fast_chat") == "not-installed:local-test"


async def test_restore_revalidates_saved_policy_and_malformed_names(store):
    await store.set_many({"model_reasoning": "dolphin3:8b", "model_tool_calling": "dolphin3:8b",
                          "model_fast_chat": "qwen2.5:3b", "model_vision": "bad\nmodel"})
    restored = ModelRouter()
    before = restored.config.model_dump()
    result = await restored.restore_saved_roles(store)
    assert result == {"fast_chat": "qwen2.5:3b"}
    assert restored.config.reasoning == before["reasoning"]
    assert restored.config.tool_calling == before["tool_calling"]
    assert restored.config.vision == before["vision"]
    assert await store.get("model_reasoning") == "dolphin3:8b"  # Existing data is not deleted.


async def test_one_blocked_role_cannot_partially_save_other_roles(store):
    router = ModelRouter()
    before = router.config.model_dump()
    with pytest.raises(ModelSafetyViolationError):
        await router.save_role_models({ModelRole.FAST_CHAT: "qwen2.5:3b", ModelRole.REASONING: "dolphin3:8b"}, store)
    assert router.config.model_dump() == before
    assert await store.get_many(["model_fast_chat", "model_reasoning"]) == {}


async def test_real_database_failure_rolls_back_every_role_and_cache(store):
    router = ModelRouter()
    await router.save_role_models({ModelRole.FAST_CHAT: "old:1"}, store)
    await store.db.execute_query("CREATE TRIGGER reject_reasoning BEFORE INSERT ON settings "
                                 "WHEN NEW.key='model_reasoning' BEGIN SELECT RAISE(ABORT, 'test write refusal'); END")
    with pytest.raises(sqlite3.IntegrityError):
        await router.save_role_models({ModelRole.FAST_CHAT: "new:1", ModelRole.REASONING: "safe:1"}, store)
    assert router.config.fast_chat == "old:1"
    assert await store.get("model_fast_chat") == "old:1"
    assert await store.get("model_reasoning") is None


async def test_concurrent_saves_leave_memory_and_database_consistent(store):
    router = ModelRouter()
    await asyncio.gather(router.save_role_models({ModelRole.FAST_CHAT: "first:1"}, store),
                         router.save_role_models({ModelRole.FAST_CHAT: "second:1"}, store))
    assert router.config.fast_chat == await store.get("model_fast_chat")


@pytest.mark.parametrize("model", ["", "  ", "model\nname", "a" * 257])
async def test_invalid_names_do_not_write_preferences(store, model):
    with pytest.raises(ValueError):
        await ModelRouter().save_role_models({ModelRole.FAST_CHAT: model}, store)
    assert await store.get("model_fast_chat") is None


@pytest.fixture
def protocol_client(monkeypatch, store):
    from backend.api import websocket
    from backend.api.app import create_app

    router = ModelRouter(ModelRoleConfig(fast_chat="old:1"))
    monkeypatch.setattr(router_module, "model_router", router)
    monkeypatch.setattr(router_module, "SettingsStore", lambda: store)
    monkeypatch.setattr(websocket, "model_router", router)
    monkeypatch.setattr(websocket.ollama_provider, "is_reachable", AsyncMock(return_value=False))
    client = TestClient(create_app())
    return client, router, {"Authorization": f"Bearer {get_settings().security.session_token}"}


def test_rest_batch_validates_before_publishing(protocol_client):
    client, router, headers = protocol_client
    assert client.post("/brain/router/config", json={"fast_chat": "chosen:1"}).status_code == 401
    response = client.post("/brain/router/config", json={"fast_chat": "chosen:1", "reasoning": "dolphin3:8b"}, headers=headers)
    assert response.status_code == 400
    assert router.config.fast_chat == "old:1"
    good = client.post("/brain/router/config", json={"fast_chat": "chosen:1"}, headers=headers)
    assert good.status_code == 200
    assert good.json()["config"]["fast_chat"] == "chosen:1"


def test_failed_websocket_save_is_not_acknowledged_and_connection_stays_open(protocol_client, monkeypatch):
    client, router, headers = protocol_client
    monkeypatch.setattr(router, "save_role_models", AsyncMock(side_effect=sqlite3.OperationalError("test locked database")))
    with client.websocket_connect("/ws", headers=headers) as socket:
        assert socket.receive_json()["type"] == "connection_ack"
        socket.send_json({"type": "select_model", "model": "chosen:1"})
        error = socket.receive_json()
        assert error["type"] == "error"
        assert "could not be saved" in error["message"]
        assert router.config.fast_chat == "old:1"
        socket.send_json({"type": "ping"})
        assert socket.receive_json()["type"] == "pong"


def test_websocket_save_ack_is_durable_and_invalid_selection_keeps_session(protocol_client, store):
    client, router, headers = protocol_client
    with client.websocket_connect("/ws", headers=headers) as socket:
        assert socket.receive_json()["type"] == "connection_ack"
        socket.send_json({"type": "select_model", "model": "  chosen:1  "})
        ack = socket.receive_json()
        assert ack["type"] == "model_selected" and ack["persisted"] is True
        assert ack["model"] == "chosen:1"
        with sqlite3.connect(str(store.db.db_path)) as connection:
            assert connection.execute("SELECT value FROM settings WHERE key='model_fast_chat'").fetchone()[0] == "chosen:1"
        socket.send_json({"type": "select_model", "model": 123})
        assert socket.receive_json()["type"] == "error"
        assert router.config.fast_chat == "chosen:1"
