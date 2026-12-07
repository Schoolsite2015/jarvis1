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

# Cache environment versions once at worker startup
try:
    import mujoco
    MUJOCO_VER = mujoco.__version__
except Exception:
    MUJOCO_VER = "not_installed"

try:
    import gymnasium
    GYMNASIUM_VER = gymnasium.__version__
except Exception:
    GYMNASIUM_VER = "not_installed"

try:
    import stable_baselines3
    SB3_VER = stable_baselines3.__version__
except Exception:
    SB3_VER = "not_installed"

try:
    import torch
    TORCH_VER = torch.__version__
except Exception:
    TORCH_VER = "not_installed"


def main() -> None:
    try:
        sys.stdin.reconfigure(line_buffering=True)
        sys.stdout.reconfigure(line_buffering=True, write_through=True)
    except Exception:
        pass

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

        req_id: str | None = None
        try:
            req = json.loads(line)
            req_id = req.get("id")
            cmd = req.get("cmd")

            if cmd == "status":
                res: dict[str, Any] = {
                    "status": "ok",
                    "mujoco_version": MUJOCO_VER,
                    "gymnasium_version": GYMNASIUM_VER,
                    "sb3_version": SB3_VER,
                    "torch_version": TORCH_VER,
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

            elif cmd == "perturb":
                if sim is None:
                    sim, renderer = get_or_create_sim("unitree_g1")
                force = req.get("force_vector", [0.0, 0.0, 0.0])
                duration = int(req.get("duration_steps", 10))
                body_id = req.get("body_id")
                if isinstance(body_id, str):
                    sim.apply_perturbation(force, duration_steps=duration, body_name=body_id)
                else:
                    sim.apply_perturbation(force, duration_steps=duration, body_id=body_id)
                res = {"status": "ok", "message": "perturbation applied"}

            elif cmd == "quit":
                res = {"status": "ok", "message": "terminating"}
                if req_id is not None:
                    res["id"] = req_id
                sys.stdout.write(json.dumps(res) + "\n")
                sys.stdout.flush()
                break

            else:
                res = {"status": "error", "message": f"Unknown command: '{cmd}'"}

        except Exception as exc:  # noqa: BLE001 - Dispatch loop resilience
            res = {"status": "error", "message": str(exc), "error_type": type(exc).__name__}

        if req_id is not None:
            res["id"] = req_id
        sys.stdout.write(json.dumps(res) + "\n")
        sys.stdout.flush()

    viewer_mgr.close()
    if renderer is not None:
        renderer.close()


if __name__ == "__main__":
    main()
