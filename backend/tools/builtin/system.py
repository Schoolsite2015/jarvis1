import datetime
import zoneinfo
from typing import Any, cast

import psutil

from backend.security.permissions import PermissionTier
from backend.tools.base import BaseTool


class CurrentTimeTool(BaseTool):
    """Returns current system date, time, and timezone."""

    name = "get_current_time"
    description = "Retrieve current system time, date, day of the week, and timezone."
    tier = PermissionTier.T0
    parameters_schema = {
        "type": "object",
        "properties": {
            "timezone": {
                "type": "string",
                "description": "Optional IANA timezone (e.g. 'UTC'). Defaults to local.",
            }
        },
        "required": [],
    }

    async def execute(self, timezone: str | None = None, **kwargs: Any) -> dict[str, Any]:
        now = datetime.datetime.now()
        tz_name = "Local"

        if timezone:
            if timezone.upper() in ("UTC", "Z"):
                now = datetime.datetime.now(datetime.UTC)
                tz_name = "UTC"
            else:
                try:
                    tz = zoneinfo.ZoneInfo(timezone)
                    now = datetime.datetime.now(tz)
                    tz_name = timezone
                except Exception:
                    tz_name = f"Local (Unknown '{timezone}')"

        return {
            "iso": now.isoformat(),
            "formatted": now.strftime("%A, %B %d, %Y %I:%M:%S %p"),
            "date": now.strftime("%Y-%m-%d"),
            "time": now.strftime("%H:%M:%S"),
            "day": now.strftime("%A"),
            "timezone": tz_name,
        }


class SystemInfoTool(BaseTool):
    """Returns system hardware resource utilization (CPU, RAM, disk, battery)."""

    name = "get_system_info"
    description = (
        "Inspect real hardware metrics: CPU load, RAM allocation, disk capacity, and battery."
    )
    tier = PermissionTier.T0
    parameters_schema = {
        "type": "object",
        "properties": {},
        "required": [],
    }

    async def execute(self, **kwargs: Any) -> dict[str, Any]:
        cpu_pct = psutil.cpu_percent(interval=0.1)
        cpu_count = psutil.cpu_count(logical=True)
        cpu_physical = psutil.cpu_count(logical=False)
        vm = psutil.virtual_memory()

        disk = psutil.disk_usage(psutil.disk_partitions()[0].mountpoint)
        battery = psutil.sensors_battery()

        return {
            "cpu": {
                "usage_percent": cpu_pct,
                "logical_cores": cpu_count,
                "physical_cores": cpu_physical,
            },
            "memory": {
                "used_gb": round(vm.used / (1024**3), 2),
                "total_gb": round(vm.total / (1024**3), 2),
                "percent": vm.percent,
            },
            "disk": {
                "used_gb": round(disk.used / (1024**3), 2),
                "total_gb": round(disk.total / (1024**3), 2),
                "percent": disk.percent,
            },
            "battery": {
                "percent": battery.percent if battery else None,
                "power_plugged": battery.power_plugged if battery else True,
            },
        }


class ListProcessesTool(BaseTool):
    """Lists currently running system processes sorted by CPU or memory usage."""

    name = "list_running_processes"
    description = (
        "List top running applications and system processes with PID, CPU %, and RAM usage."
    )
    tier = PermissionTier.T0
    parameters_schema = {
        "type": "object",
        "properties": {
            "limit": {
                "type": "integer",
                "description": "Maximum number of processes to return (default 10, max 25).",
                "default": 10,
            },
            "sort_by": {
                "type": "string",
                "enum": ["cpu", "memory"],
                "description": "Metric to sort by: 'cpu' or 'memory' (default 'cpu').",
                "default": "cpu",
            },
        },
        "required": [],
    }

    async def execute(
        self, limit: int = 10, sort_by: str = "cpu", **kwargs: Any
    ) -> list[dict[str, Any]]:
        clamped_limit = max(1, min(25, limit))
        procs: list[dict[str, Any]] = []

        for p in psutil.process_iter(["pid", "name", "cpu_percent", "memory_info"]):
            try:
                info = p.info
                mem_mb = round(
                    (info["memory_info"].rss if info["memory_info"] else 0) / (1024**2), 1
                )
                procs.append(
                    {
                        "pid": info["pid"],
                        "name": info["name"] or "unknown",
                        "cpu_percent": info["cpu_percent"] or 0.0,
                        "memory_mb": mem_mb,
                    }
                )
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        sort_key = "cpu_percent" if sort_by == "cpu" else "memory_mb"
        procs.sort(key=lambda x: x[sort_key], reverse=True)
        return procs[:clamped_limit]


class GetCapabilitiesTool(BaseTool):
    """Answers 'What can you do?' from the real tool registry."""

    name = "get_capabilities"
    description = (
        "List registered JARVIS tools with permission tiers, descriptions, and enabled status."
    )
    tier = PermissionTier.T0
    parameters_schema = {
        "type": "object",
        "properties": {},
        "required": [],
    }

    def __init__(self, registry_getter: Any = None) -> None:
        self.registry_getter = registry_getter

    async def execute(self, **kwargs: Any) -> list[dict[str, Any]]:
        if self.registry_getter:
            registry = self.registry_getter()
            return cast(list[dict[str, Any]], registry.get_capabilities())
        return [{"status": "registry_not_bound"}]


class GetWeatherTool(BaseTool):
    """Retrieves current weather report without requiring paid external API keys."""

    name = "get_weather"
    description = "Get current weather condition, temperature, and wind speed for a location."
    tier = PermissionTier.T0
    parameters_schema = {
        "type": "object",
        "properties": {
            "city": {
                "type": "string",
                "description": "City name (e.g. 'Mumbai', 'London', 'New York').",
            }
        },
        "required": ["city"],
    }

    async def execute(self, city: str = "", **kwargs: Any) -> dict[str, Any]:
        if not city:
            return {"error": "City parameter is required."}
        import httpx

        # Use free Open-Meteo geocoding + weather API (zero auth key required)
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                geo_res = await client.get(
                    "https://geocoding-api.open-meteo.com/v1/search",
                    params={"name": city, "count": 1},
                )
                if geo_res.status_code == 200:
                    data = geo_res.json()
                    if data.get("results"):
                        lat = data["results"][0]["latitude"]
                        lon = data["results"][0]["longitude"]
                        city_name = data["results"][0]["name"]
                        country = data["results"][0].get("country", "")

                        w_res = await client.get(
                            "https://api.open-meteo.com/v1/forecast",
                            params={"latitude": lat, "longitude": lon, "current_weather": True},
                        )
                        if w_res.status_code == 200:
                            cw = w_res.json().get("current_weather", {})
                            return {
                                "city": f"{city_name}, {country}",
                                "temperature_c": cw.get("temperature"),
                                "wind_speed_kmh": cw.get("windspeed"),
                                "status": "nominal",
                            }
        except Exception:
            pass

        # Honest unavailable report on failure - never return invented/fake weather
        return {
            "city": city,
            "status": "unavailable",
            "temperature_c": None,
            "wind_speed_kmh": None,
            "error": "Weather data is currently unavailable: external network request did not complete.",
        }
