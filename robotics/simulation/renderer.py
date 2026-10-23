"""Offscreen RGB frame renderer for headless visualization and HUD streaming."""

from __future__ import annotations

import base64
import logging
import struct
import zlib

import mujoco
import numpy as np

logger = logging.getLogger("robotics.simulation.renderer")


def encode_rgb_to_png(width: int, height: int, rgb_bytes: bytes) -> bytes:
    """Encode raw RGB bytes into standard PNG bytes without external dependencies."""

    def make_chunk(tag: bytes, data: bytes) -> bytes:
        checksum = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", checksum)

    # Each scanline starts with a filter byte (0 = None), followed by RGB data
    stride = width * 3
    scanlines = [b"\x00" + rgb_bytes[y * stride : (y + 1) * stride] for y in range(height)]
    raw_data = b"".join(scanlines)

    header = b"\x89PNG\r\n\x1a\n"
    ihdr_data = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    ihdr_chunk = make_chunk(b"IHDR", ihdr_data)
    idat_chunk = make_chunk(b"IDAT", zlib.compress(raw_data, level=6))
    iend_chunk = make_chunk(b"IEND", b"")

    return header + ihdr_chunk + idat_chunk + iend_chunk


class OffscreenRenderer:
    """Renders offscreen RGB frames and encoded PNGs from an MjModel and MjData."""

    def __init__(
        self,
        model: mujoco.MjModel,
        width: int = 640,
        height: int = 480,
    ) -> None:
        self.model = model
        self.width = width
        self.height = height
        self._renderer: mujoco.Renderer | None = None
        self._initialize_renderer()

    def _initialize_renderer(self) -> None:
        """Create the underlying MuJoCo Renderer."""
        try:
            self._renderer = mujoco.Renderer(self.model, height=self.height, width=self.width)
        except Exception as exc:
            self._renderer = None
            raise RuntimeError(f"Failed to initialize MuJoCo Renderer: {exc}") from exc

    def render_rgb(
        self,
        data: mujoco.MjData,
        camera_name: str | None = None,
    ) -> np.ndarray:
        """Render scene and return RGB numpy array of shape (height, width, 3)."""
        if self._renderer is None:
            self._initialize_renderer()

        assert self._renderer is not None

        if camera_name:
            self._renderer.update_scene(data, camera=camera_name)
        else:
            self._renderer.update_scene(data)

        pixels = self._renderer.render()
        return pixels

    def render_png_bytes(
        self,
        data: mujoco.MjData,
        camera_name: str | None = None,
    ) -> bytes:
        """Render scene and return standard PNG image bytes."""
        rgb = self.render_rgb(data, camera_name=camera_name)
        return encode_rgb_to_png(self.width, self.height, rgb.tobytes())

    def render_base64_data_url(
        self,
        data: mujoco.MjData,
        camera_name: str | None = None,
    ) -> str:
        """Render scene and return a web-ready base64 PNG data URL."""
        png_bytes = self.render_png_bytes(data, camera_name=camera_name)
        b64_str = base64.b64encode(png_bytes).decode("ascii")
        return f"data:image/png;base64,{b64_str}"

    def close(self) -> None:
        """Release renderer memory and OpenGL context."""
        if self._renderer is not None:
            try:
                self._renderer.close()
            except (RuntimeError, ValueError) as exc:
                logger.debug("MuJoCo renderer close error: %s", exc)
            finally:
                self._renderer = None
