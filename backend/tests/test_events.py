"""Tests for event bus and asynchronous pub/sub."""

import pytest

from backend.core.events import Event, EventBus


@pytest.mark.asyncio
async def test_event_bus_publish_subscribe():
    bus = EventBus()
    received: list[Event] = []

    async def sample_handler(event: Event) -> None:
        received.append(event)

    bus.subscribe("user.input", sample_handler)

    test_event = Event(name="user.input", payload={"text": "hello jarvis"}, trace_id="trace-123")
    await bus.publish(test_event)

    assert len(received) == 1
    assert received[0].name == "user.input"
    assert received[0].payload["text"] == "hello jarvis"
    assert received[0].trace_id == "trace-123"
