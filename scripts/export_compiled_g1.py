"""Export compiled mesh geometries and metadata directly from MuJoCo MjModel.

By construction, MuJoCo transforms and recenters STL vertices into each geom's
local reference frame at compile time. This script exports the COMPILED vertex
and face buffers (model.mesh_vert, model.mesh_face) along with geom metadata
(geom_dataid, geom_rgba, geom_group) so Three.js renders each geom at its exact
streamed world pose (geom_xpos, geom_xmat -> quaternion).
"""

from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import mujoco
import numpy as np

from robotics.simulation.engine import SimulationEngine

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = ROOT / "frontend" / "public" / "models" / "g1"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def mat2quat_wxyz(mat_row_major: np.ndarray) -> list[float]:
    """Convert 9-element row-major 3x3 rotation matrix to MuJoCo quaternion [w, x, y, z]."""
    quat = np.zeros(4, dtype=np.float64)
    mat = np.ascontiguousarray(mat_row_major, dtype=np.float64)
    mujoco.mju_mat2Quat(quat, mat)
    return [float(x) for x in quat]


def main():
    print("Loading unitree_g1 simulation engine...")
    sim = SimulationEngine("unitree_g1")
    model = sim.model
    data = sim.data
    mujoco.mj_forward(model, data)

    spec_geoms = []
    bin_bytes = bytearray()

    visual_geom_indices = [
        i for i in range(model.ngeom)
        if model.geom_group[i] == 2 and model.geom_type[i] == mujoco.mjtGeom.mjGEOM_MESH
    ]

    print(f"Found {len(visual_geom_indices)} visual mesh geoms (group=2, type=mjGEOM_MESH).")

    # Header and spec data
    for gid in visual_geom_indices:
        dataid = int(model.geom_dataid[gid])
        bodyid = int(model.geom_bodyid[gid])
        body_name = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_BODY, bodyid) or f"body_{bodyid}"
        geom_name = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_GEOM, gid) or f"geom_{gid}"
        mesh_name = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_MESH, dataid) or f"mesh_{dataid}"

        vadr = int(model.mesh_vertadr[dataid])
        vnum = int(model.mesh_vertnum[dataid])
        verts = np.array(model.mesh_vert[vadr : vadr + 3 * vnum], dtype=np.float32).reshape(-1, 3)

        fadr = int(model.mesh_faceadr[dataid])
        fnum = int(model.mesh_facenum[dataid])
        faces = np.array(model.mesh_face[fadr : fadr + 3 * fnum], dtype=np.uint32).reshape(-1, 3)

        rgba = [float(x) for x in model.geom_rgba[gid]]
        init_pos = [round(float(x), 5) for x in data.geom_xpos[gid]]
        init_quat = [round(float(x), 5) for x in mat2quat_wxyz(data.geom_xmat[gid])]

        # Align byte offset to 4-byte boundary
        while len(bin_bytes) % 4 != 0:
            bin_bytes.append(0)

        vert_offset = len(bin_bytes)
        bin_bytes.extend(verts.tobytes())

        while len(bin_bytes) % 4 != 0:
            bin_bytes.append(0)

        face_offset = len(bin_bytes)
        bin_bytes.extend(faces.tobytes())

        spec_geoms.append({
            "geom_id": gid,
            "geom_name": geom_name,
            "mesh_name": mesh_name,
            "body_name": body_name,
            "vert_num": vnum,
            "face_num": fnum,
            "vert_offset": vert_offset,
            "face_offset": face_offset,
            "vert_bytes": verts.nbytes,
            "face_bytes": faces.nbytes,
            "rgba": rgba,
            "init_pos": init_pos,
            "init_quat": init_quat,  # [w, x, y, z]
        })

    spec = {
        "model_name": "unitree_g1",
        "description": "Compiled Unitree G1 Menagerie visual mesh assembly exported from MjModel",
        "license": "BSD-3-Clause (Unitree / DeepMind MuJoCo Menagerie)",
        "total_visual_geoms": len(spec_geoms),
        "total_bin_bytes": len(bin_bytes),
        "geoms": spec_geoms,
    }

    # Write spec JSON
    spec_path = OUTPUT_DIR / "g1_compiled_spec.json"
    with open(spec_path, "w", encoding="utf-8") as f:
        json.dump(spec, f, indent=2)
    print(f"Wrote compiled spec: {spec_path} ({spec_path.stat().st_size} bytes)")

    # Write binary buffer
    bin_path = OUTPUT_DIR / "g1_compiled_meshes.bin"
    with open(bin_path, "wb") as f:
        f.write(bin_bytes)
    print(f"Wrote compiled binary meshes: {bin_path} ({len(bin_bytes) / 1024 / 1024:.2f} MB)")

    # Build standard GLTF 2.0 GLB binary
    glb_path = OUTPUT_DIR / "g1_compiled.glb"
    export_glb(spec_geoms, bin_bytes, glb_path)
    print(f"Wrote compiled GLB: {glb_path} ({glb_path.stat().st_size / 1024 / 1024:.2f} MB)")


def export_glb(spec_geoms: list[dict], bin_bytes: bytearray, glb_path: Path) -> None:
    """Pack compiled visual geoms and binary buffer into valid glTF 2.0 GLB container."""
    buffer_views = []
    accessors = []
    meshes = []
    nodes = []

    # 1. Align bin_bytes to 4 bytes
    padded_bin = bytearray(bin_bytes)
    while len(padded_bin) % 4 != 0:
        padded_bin.append(0)

    for idx, geom in enumerate(spec_geoms):
        vnum = geom["vert_num"]
        fnum = geom["face_num"]
        v_offset = geom["vert_offset"]
        f_offset = geom["face_offset"]
        v_bytes = geom["vert_bytes"]
        f_bytes = geom["face_bytes"]

        # BufferView 0 for this geom: Positions (ARRAY_BUFFER = 34962)
        bv_pos_idx = len(buffer_views)
        buffer_views.append({
            "buffer": 0,
            "byteOffset": v_offset,
            "byteLength": v_bytes,
            "target": 34962,
        })

        # BufferView 1 for this geom: Indices (ELEMENT_ARRAY_BUFFER = 34963)
        bv_idx_idx = len(buffer_views)
        buffer_views.append({
            "buffer": 0,
            "byteOffset": f_offset,
            "byteLength": f_bytes,
            "target": 34963,
        })

        # Accessor for Positions (FLOAT = 5126, VEC3)
        acc_pos_idx = len(accessors)
        accessors.append({
            "bufferView": bv_pos_idx,
            "byteOffset": 0,
            "componentType": 5126,
            "count": vnum,
            "type": "VEC3",
        })

        # Accessor for Indices (UNSIGNED_INT = 5125, SCALAR)
        acc_idx_idx = len(accessors)
        accessors.append({
            "bufferView": bv_idx_idx,
            "byteOffset": 0,
            "componentType": 5125,
            "count": fnum * 3,
            "type": "SCALAR",
        })

        # Mesh
        mesh_idx = len(meshes)
        meshes.append({
            "name": f"mesh_{geom['geom_name']}",
            "primitives": [{
                "attributes": {"POSITION": acc_pos_idx},
                "indices": acc_idx_idx,
                "mode": 4,  # TRIANGLES
            }],
        })

        # Node
        node_idx = len(nodes)
        nodes.append({
            "name": f"geom_{geom['geom_id']}",
            "mesh": mesh_idx,
            "translation": geom["init_pos"],
            # GLTF quaternion is [x, y, z, w]
            "rotation": [
                geom["init_quat"][1],
                geom["init_quat"][2],
                geom["init_quat"][3],
                geom["init_quat"][0],
            ],
        })

    gltf = {
        "asset": {"version": "2.0", "generator": "JARVIS MuJoCo Compiled Mesh Exporter"},
        "scene": 0,
        "scenes": [{"name": "DefaultScene", "nodes": list(range(len(nodes)))}],
        "nodes": nodes,
        "meshes": meshes,
        "accessors": accessors,
        "bufferViews": buffer_views,
        "buffers": [{"byteLength": len(padded_bin)}],
    }

    json_str = json.dumps(gltf, separators=(",", ":"))
    json_bytes = json_str.encode("utf-8")
    while len(json_bytes) % 4 != 0:
        json_bytes += b" "

    # GLB Header: 12 bytes
    # magic 0x46546C67 ("glTF"), version 2, total_length
    total_len = 12 + 8 + len(json_bytes) + 8 + len(padded_bin)
    header = struct.pack("<4sII", b"glTF", 2, total_len)

    # Chunk 0: JSON (0x4E4F534A = "JSON")
    chunk0_hdr = struct.pack("<II", len(json_bytes), 0x4E4F534A)
    # Chunk 1: BIN (0x004E4942 = "BIN\0")
    chunk1_hdr = struct.pack("<II", len(padded_bin), 0x004E4942)

    with open(glb_path, "wb") as f:
        f.write(header)
        f.write(chunk0_hdr)
        f.write(json_bytes)
        f.write(chunk1_hdr)
        f.write(padded_bin)


if __name__ == "__main__":
    main()
