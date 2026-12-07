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


def _primary_disk_usage() -> tuple[Any | None, str | None]:
    """Return usage and mountpoint for the first accessible partition, preferring fixed drives."""
    partitions = list(psutil.disk_partitions())
    ordered = sorted(partitions, key=lambda part: "fixed" not in (part.opts or "").lower())
    for partition in ordered:
        try:
            return psutil.disk_usage(partition.mountpoint), partition.mountpoint
        except OSError:
            continue
    return None, None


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

        disk, disk_mount = _primary_disk_usage()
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
                "mount": disk_mount,
                "used_gb": round(disk.used / (1024**3), 2) if disk else None,
                "total_gb": round(disk.total / (1024**3), 2) if disk else None,
                "percent": disk.percent if disk else None,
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
                "description": "City name (e.g. 'Varanasi', 'Mumbai', 'London').",
            },
            "latitude": {
                "type": "number",
                "description": "Optional latitude override (e.g. 25.3176 for Varanasi).",
            },
            "longitude": {
                "type": "number",
                "description": "Optional longitude override (e.g. 82.9739 for Varanasi).",
            },
        },
    }

    async def execute(
        self,
        city: str = "",
        latitude: float | None = None,
        longitude: float | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        from backend.storage.settings_store import settings_store

        if not city:
            city = (
                await settings_store.get("weather_location_name", "Varanasi, India")
                or "Varanasi, India"
            )

        if latitude is None:
            lat_str = await settings_store.get("weather_latitude", "25.3176")
            try:
                latitude = float(lat_str) if lat_str else 25.3176
            except ValueError:
                latitude = 25.3176

        if longitude is None:
            lon_str = await settings_store.get("weather_longitude", "82.9739")
            try:
                longitude = float(lon_str) if lon_str else 82.9739
            except ValueError:
                longitude = 82.9739

        import httpx

        outbound_notice = (
            "[Outbound External Request: Open-Meteo Public API] (this request left your machine)"
        )

        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                lat = latitude
                lon = longitude
                display_city = city

                if "Varanasi" not in city and (latitude == 25.3176 and longitude == 82.9739):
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
                            display_city = f"{city_name}, {country}"

                w_res = await client.get(
                    "https://api.open-meteo.com/v1/forecast",
                    params={"latitude": lat, "longitude": lon, "current_weather": True},
                )
                if w_res.status_code == 200:
                    cw = w_res.json().get("current_weather", {})
                    return {
                        "city": display_city,
                        "latitude": lat,
                        "longitude": lon,
                        "temperature_c": cw.get("temperature"),
                        "wind_speed_kmh": cw.get("windspeed"),
                        "status": "nominal",
                        "outbound_request": True,
                        "outbound_notice": outbound_notice,
                    }
        except Exception:
            pass

        return {
            "city": city,
            "latitude": latitude,
            "longitude": longitude,
            "status": "unavailable",
            "temperature_c": None,
            "wind_speed_kmh": None,
            "outbound_request": True,
            "outbound_notice": outbound_notice,
            "error": "Weather data is currently unavailable: external network request did not complete.",
        }
