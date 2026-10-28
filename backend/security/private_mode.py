"""Conservative display latch: only the owning HUD may acknowledge clearing it."""

import threading
from collections.abc import Callable, Coroutine
from functools import wraps
from typing import Any, ParamSpec, TypeVar

mutex = threading.RLock()
clients: set[str] = set()
active_browser_operations = 0
storage_unavailable = False
P = ParamSpec("P")
R = TypeVar("R")


class PrivateDisplayError(RuntimeError):
    pass


def refuse() -> None:
    raise PrivateDisplayError("Screen/UI automation paused while a private vault display is open")


def browser_shield(function: Callable[P, Coroutine[Any, Any, R]]) -> Callable[P, Coroutine[Any, Any, R]]:
    @wraps(function)
    async def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
        global active_browser_operations
        with mutex:
            if protected():
                refuse()
            active_browser_operations += 1
        try:
            return await function(*args, **kwargs)
        finally:
            with mutex:
                active_browser_operations -= 1
    return wrapped


def protected() -> bool:
    with mutex:
        return bool(clients) or storage_unavailable


def shield(fallback: Any) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Serialize capture/inspection against opening the private display."""
    def decorate(function: Callable[P, R]) -> Callable[P, R]:
        @wraps(function)
        def wrapped(*args: P.args, **kwargs: P.kwargs) -> Any:
            with mutex:
                if protected():
                    return fallback() if callable(fallback) else fallback
                return function(*args, **kwargs)
        return wrapped
    return decorate
