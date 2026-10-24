"""Interactive JSON-lines worker process for simulation and model management."""

from __future__ import annotations

import json
import sys
from typing import Any

from robotics.models.inspector import ModelInspector
from robotics.models.loader import ModelLoader
from robotics.simulation.engine import SimulationEngine
from robotics.simulation.renderer import OffscreenRenderer
from robotics.simulation.viewer_manager import ViewerManager


def main() -> None:
    loader = ModelLoader()
    current_model_name = "unitree_g1"
    sim: SimulationEngine | None = None
    renderer: OffscreenRenderer | None = None
    viewer_mgr = ViewerManager()

    def get_or_create_sim(model_name: str = "unitree_g1") -> tuple[SimulationEngine, OffscreenRenderer]:
        nonlocal sim, renderer, current_model_name
        if sim is None or current_model_name != model_name:
            if renderer is not None:
                renderer.close()
            sim = SimulationEngine(model_name)
            renderer = OffscreenRenderer(sim.model, width=640, height=480)
            current_model_name = model_name
        assert sim is not None
        assert renderer is not None
        return sim, renderer

    # Initialize default Unitree G1 simulation
    try:
        sim, renderer = get_or_create_sim("unitree_g1")
    except Exception as exc:  # noqa: BLE001 - Worker top-level resilient catch-all
        sys.stderr.write(f"Initial model load error: {exc}\n")
        sys.stderr.flush()

    while True:
        line = sys.stdin.readline()
        if not line:
            break
        line = line.strip()
        if not line:
            continue

        try:
            req = json.loads(line)
            cmd = req.get("cmd")

            if cmd == "status":
                import gymnasium
                import mujoco

                try:
                    import stable_baselines3
                    sb3_ver = stable_baselines3.__version__
                except ImportError:
                    sb3_ver = "not_installed"

                try:
                    import torch
                    torch_ver = torch.__version__
                except ImportError:
                    torch_ver = "not_installed"

                res: dict[str, Any] = {
                    "status": "ok",
                    "mujoco_version": mujoco.__version__,
                    "gymnasium_version": gymnasium.__version__,
                    "sb3_version": sb3_ver,
                    "torch_version": torch_ver,
                    "current_model": current_model_name,
                    "sim_running": sim is not None,
                    "viewer_active": viewer_mgr.is_running,
                }

            elif cmd == "list_models":
                presets = loader.list_presets()
                res = {
                    "status": "ok",
                    "models": [
                        {
                            "name": p.name,
                            "file_path": str(p.file_path),
                            "source": p.source,
                            "license": p.license,
                            "description": p.description,
                            "is_preset": p.is_preset,
                        }
                        for p in presets
                    ],
                }

            elif cmd == "inspect":
                name = req.get("name", "humanoid")
                model, info = loader.load(name)
                report = ModelInspector.inspect(model, source_path=str(info.file_path))
                res = {"status": "ok", "report": report.to_dict()}

            elif cmd == "reset":
                model_name = req.get("model_name", "unitree_g1")
                seed = req.get("seed")
                sim, renderer = get_or_create_sim(model_name)
                state = sim.reset(seed=seed)
                res = {"status": "ok", "state": state.to_dict()}

            elif cmd == "step":
                if sim is None:
                    sim, renderer = get_or_create_sim("unitree_g1")
                action = req.get("action")
                steps = int(req.get("steps", 1))
                state = sim.step_n(steps, action=action)
                if viewer_mgr.is_running:
                    viewer_mgr.sync()
                res = {"status": "ok", "state": state.to_dict()}

            elif cmd == "state":
                if sim is None:
                    sim, renderer = get_or_create_sim("unitree_g1")
                state = sim.get_state()
                res = {"status": "ok", "state": state.to_dict()}

            elif cmd == "render_frame":
                if sim is None or renderer is None:
                    sim, renderer = get_or_create_sim("unitree_g1")
                camera = req.get("camera")
                data_url = renderer.render_base64_data_url(sim.data, camera_name=camera)
                res = {"status": "ok", "frame_base64": data_url}

            elif cmd == "launch_viewer":
                if sim is None:
                    sim, renderer = get_or_create_sim("unitree_g1")
                success = viewer_mgr.launch(sim.model, sim.data)
                res = {"status": "ok", "launched": success, "is_running": viewer_mgr.is_running}

            elif cmd == "close_viewer":
                viewer_mgr.close()
                res = {"status": "ok", "is_running": False}

            elif cmd == "quit":
                res = {"status": "ok", "message": "terminating"}
                sys.stdout.write(json.dumps(res) + "\n")
                sys.stdout.flush()
                break

            else:
                res = {"status": "error", "message": f"Unknown command: '{cmd}'"}

        except Exception as exc:  # noqa: BLE001 - Dispatch loop resilience
            res = {"status": "error", "message": str(exc), "error_type": type(exc).__name__}

        sys.stdout.write(json.dumps(res) + "\n")
        sys.stdout.flush()

    viewer_mgr.close()
    if renderer is not None:
        renderer.close()


if __name__ == "__main__":
    main()
