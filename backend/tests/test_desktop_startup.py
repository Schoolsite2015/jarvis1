"""Desktop startup inventory must never block the chat/API event loop."""

import asyncio
import os
import sys
import time
from types import SimpleNamespace
from unittest.mock import Mock

import httpx

from backend.api.app import create_app
from backend.computer_use.uia import UIAController, uia_controller
from backend.core.config import get_settings


async def test_window_inventory_does_not_block_health_or_chat_loop(monkeypatch):
    def slow_inventory():
        time.sleep(0.8)
        return []

    monkeypatch.setattr(uia_controller, "list_windows", slow_inventory)
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver",
                                headers={"Authorization": f"Bearer {get_settings().security.session_token}"}) as client:
        started = time.perf_counter()
        inventory = asyncio.create_task(client.get("/computer-use/windows"))
        await asyncio.sleep(0.03)
        health = await client.get("/health")
        assert health.status_code == 200
        assert time.perf_counter() - started < 0.5
        assert (await inventory).status_code == 200


def test_inventory_uses_window_metadata_and_never_inspects_own_webview(monkeypatch):
    own = Mock()
    own.process_id.return_value = os.getpid()
    other = Mock()
    other.process_id.return_value = os.getpid() + 1
    other.window_text.return_value = "Inventory protocol fixture"
    other.is_visible.return_value = True
    other.handle = 123
    other.rectangle.return_value = SimpleNamespace(left=1, top=2, width=lambda: 100, height=lambda: 80)
    desktop = Mock(return_value=SimpleNamespace(windows=lambda: [own, other]))
    monkeypatch.setitem(sys.modules, "pywinauto", SimpleNamespace(Desktop=desktop))
    result = UIAController().list_windows()
    desktop.assert_called_once_with(backend="win32")
    own.window_text.assert_not_called()
    assert result == [{"title": "Inventory protocol fixture", "handle": 123,
                       "process_id": os.getpid() + 1,
                       "bounds": {"left": 1, "top": 2, "width": 100, "height": 80}}]
