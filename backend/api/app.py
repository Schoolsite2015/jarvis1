"""FastAPI application for JARVIS Core."""

from contextlib import asynccontextmanager
from typing import Any

import httpx
import psutil
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.websocket import router as ws_router
from backend.api.websocket import ws_manager
from backend.core.config import get_settings
from backend.core.logging import get_logger, setup_logging

logger = get_logger("api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle startup and shutdown context."""
    settings = get_settings()
    setup_logging(settings.server.log_level)
    logger.info("Initializing JARVIS Core v0.1.0...")
    logger.info("Host: %s, Port: %d", settings.server.host, settings.server.port)
    logger.info("Autonomy Level: %s", settings.security.autonomy_level)
    yield
    logger.info("Shutting down JARVIS Core...")
    # Gracefully notify all WebSocket clients
    await ws_manager.broadcast({
        "type": "server_shutdown",
        "message": "JARVIS Core is shutting down gracefully.",
    })


def create_app() -> FastAPI:
    """Application factory for FastAPI service."""
    settings = get_settings()

    app = FastAPI(
        title="JARVIS Core API",
        version="0.1.0",
        description="Local-first AI Operating Assistant Core Backend",
        lifespan=lifespan,
    )

    # Restrict CORS strictly to loopback / local dev origins
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            f"http://127.0.0.1:{settings.server.frontend_port}",
            f"http://localhost:{settings.server.frontend_port}",
        ],
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    app.include_router(ws_router)

    @app.get("/health")
    async def health_check() -> dict[str, str]:
        """Liveness check for JARVIS Core."""
        return {"status": "ok", "app": "jarvis-core", "version": "0.1.0"}

    @app.get("/status")
    async def system_status() -> dict[str, Any]:
        """Readiness and subsystem status probe."""
        cfg = get_settings()

        # Check Ollama connectivity
        ollama_reachable = False
        try:
            async with httpx.AsyncClient(timeout=1.0) as client:
                res = await client.get(f"{cfg.brain.ollama_url}/api/version")
                ollama_reachable = res.status_code == 200
        except Exception:
            ollama_reachable = False

        memory_info = psutil.virtual_memory()

        return {
            "status": "ready",
            "environment": cfg.jarvis_env,
            "subsystems": {
                "server": {"status": "online", "host": cfg.server.host, "port": cfg.server.port},
                "brain": {
                    "provider": cfg.brain.provider,
                    "url": cfg.brain.ollama_url,
                    "reachable": ollama_reachable,
                    "default_model": cfg.brain.default_model,
                },
                "security": {
                    "autonomy_level": cfg.security.autonomy_level,
                    "kill_switch_active": cfg.security.kill_switch_active,
                },
                "system": {
                    "cpu_percent": psutil.cpu_percent(),
                    "ram_used_gb": round(memory_info.used / (1024**3), 2),
                    "ram_total_gb": round(memory_info.total / (1024**3), 2),
                },
            },
        }

    return app


app = create_app()
