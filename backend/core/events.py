"""Typed asynchronous event bus with trace ID propagation."""

import asyncio
import uuid
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from backend.core.logging import current_trace_id, get_logger

logger = get_logger("event_bus")


@dataclass
class Event:
    """Base event payload carrying trace information."""

    name: str
    payload: dict[str, object] = field(default_factory=dict)
    trace_id: str = field(default_factory=lambda: current_trace_id.get())
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))


EventHandler = Callable[[Event], Awaitable[None]]


class EventBus:
    """In-process asynchronous event bus."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[EventHandler]] = defaultdict(list)

    def subscribe(self, event_name: str, handler: EventHandler) -> None:
        """Register an async handler for a given event name."""
        self._subscribers[event_name].append(handler)

    def unsubscribe(self, event_name: str, handler: EventHandler) -> None:
        """Remove a handler."""
        if handler in self._subscribers[event_name]:
            self._subscribers[event_name].remove(handler)

    async def publish(self, event: Event) -> None:
        """Publish an event to all subscribers concurrently."""
        token = current_trace_id.set(event.trace_id)
        handlers = self._subscribers.get(event.name, []) + self._subscribers.get("*", [])

        if not handlers:
            logger.debug("No subscribers for event: %s", event.name)
            current_trace_id.reset(token)
            return

        tasks = [asyncio.create_task(self._safe_execute(handler, event)) for handler in handlers]
        await asyncio.gather(*tasks, return_exceptions=True)
        current_trace_id.reset(token)

    async def _safe_execute(self, handler: EventHandler, event: Event) -> None:
        try:
            await handler(event)
        except Exception as exc:
            logger.error("Error executing handler %s for event %s: %s", handler, event.name, exc)


# Singleton event bus instance
event_bus = EventBus()
