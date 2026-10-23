"""Robust MuJoCo robot model loader and registry."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import mujoco


class ModelLoaderError(Exception):
    """Base exception for model loading failures."""


class ModelNotFoundError(ModelLoaderError):
    """Raised when the specified model file or preset cannot be located."""


class ModelParseError(ModelLoaderError):
    """Raised when the model XML is invalid or fails MuJoCo compilation."""


@dataclass
class RobotModelInfo:
    """Metadata describing a loaded or registered robot model."""

    name: str
    file_path: Path
    source: str
    license: str
    description: str
    is_preset: bool = False


class ModelLoader:
    """Discovers, validates, and compiles MuJoCo robot models."""

    def __init__(self, custom_assets_dir: Path | str | None = None) -> None:
        self.package_dir = Path(__file__).resolve().parent
        self.assets_dir = self.package_dir / "assets"
        self.custom_assets_dir = Path(custom_assets_dir) if custom_assets_dir else None

        self._presets: dict[str, RobotModelInfo] = {
            "humanoid": RobotModelInfo(
                name="humanoid",
                file_path=self.assets_dir / "humanoid.xml",
                source="Gymnasium / DeepMind MuJoCo standard benchmark",
                license="Apache 2.0 / Open Source",
                description="3D articulated humanoid robot with 17 torque-controlled actuators and 14 bodies.",
                is_preset=True,
            ),
            "test_humanoid": RobotModelInfo(
                name="test_humanoid",
                file_path=self.assets_dir / "test_humanoid.xml",
                source="JARVIS Robotics Platform",
                license="MIT",
                description="Lightweight articulated humanoid model with 6 motorized joints for rapid testing.",
                is_preset=True,
            ),
            "unitree_g1": RobotModelInfo(
                name="unitree_g1",
                file_path=self.assets_dir / "unitree_g1" / "scene.xml",
                source="Google DeepMind MuJoCo Menagerie (unitree_g1, commit cda5236f)",
                license="BSD-3-Clause (Unitree Robotics)",
                description="29-DOF Unitree G1 Humanoid in MuJoCo groundplane simulation scene.",
                is_preset=True,
            ),
            "unitree_g1_raw": RobotModelInfo(
                name="unitree_g1_raw",
                file_path=self.assets_dir / "unitree_g1" / "g1.xml",
                source="Google DeepMind MuJoCo Menagerie (unitree_g1, commit cda5236f)",
                license="BSD-3-Clause (Unitree Robotics)",
                description="Raw 29-DOF Unitree G1 Humanoid kinematics and collision model.",
                is_preset=True,
            ),
        }

    def list_presets(self) -> list[RobotModelInfo]:
        """Return metadata for all registered built-in preset models."""
        return list(self._presets.values())

    def resolve_path(self, model_identifier: str | Path) -> tuple[Path, RobotModelInfo | None]:
        """Resolve a model name, preset key, or file path to an absolute path."""
        ident_str = str(model_identifier).strip()

        # Check built-in preset
        if ident_str in self._presets:
            info = self._presets[ident_str]
            return info.file_path, info

        # Check as path relative to assets_dir
        candidate = self.assets_dir / ident_str
        if candidate.is_file():
            return candidate, None

        # Check as path relative to custom_assets_dir if configured
        if self.custom_assets_dir:
            candidate = self.custom_assets_dir / ident_str
            if candidate.is_file():
                return candidate, None

        # Check as direct absolute/relative path
        direct_path = Path(ident_str).resolve()
        if direct_path.is_file():
            return direct_path, None

        raise ModelNotFoundError(
            f"Robot model '{model_identifier}' was not found. "
            f"Available presets: {list(self._presets.keys())}. "
            f"Checked assets directory: '{self.assets_dir}'."
        )

    def load(self, model_identifier: str | Path) -> tuple[mujoco.MjModel, RobotModelInfo]:
        """Compile and return an MjModel instance and its metadata."""
        path, info = self.resolve_path(model_identifier)

        if not path.exists():
            raise ModelNotFoundError(f"Model file does not exist at resolved path: {path}")

        try:
            model = mujoco.MjModel.from_xml_path(str(path))
        except Exception as exc:
            raise ModelParseError(
                f"MuJoCo compilation failed for model '{path.name}': {exc}"
            ) from exc

        if info is None:
            info = RobotModelInfo(
                name=path.stem,
                file_path=path,
                source="Local filesystem",
                license="Unknown / Unspecified",
                description=f"User-provided model loaded from {path.name}",
                is_preset=False,
            )

        return model, info

    def load_from_xml_string(
        self, xml_string: str, name: str = "dynamic_model"
    ) -> tuple[mujoco.MjModel, RobotModelInfo]:
        """Compile and return an MjModel instance from an in-memory XML string."""
        if not xml_string or not xml_string.strip():
            raise ModelParseError("Cannot compile model from empty XML string.")

        try:
            model = mujoco.MjModel.from_xml_string(xml_string)
        except Exception as exc:
            raise ModelParseError(
                f"MuJoCo compilation failed for in-memory model '{name}': {exc}"
            ) from exc

        info = RobotModelInfo(
            name=name,
            file_path=Path("<memory>"),
            source="In-memory XML",
            license="Custom / Generated",
            description=f"Dynamically generated model '{name}'",
            is_preset=False,
        )
        return model, info
