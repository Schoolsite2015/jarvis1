"""Test script for G1 acrobatic backflip kinematics and phase dynamics."""
import math
import mujoco
import numpy as np
from robotics.models.loader import ModelLoader

def quat_to_pitch(q):
    w, x, y, z = q[0], q[1], q[2], q[3]
    sinp = 2.0 * (w * y - z * x)
    return math.asin(np.clip(sinp, -1.0, 1.0))

def main():
    loader = ModelLoader()
    model, info = loader.load("unitree_g1")
    data = mujoco.MjData(model)
    mujoco.mj_resetDataKeyframe(model, data, 0)
    mujoco.mj_forward(model, data)

    dt = model.opt.timestep
    print(f"Physics dt: {dt:.4f} s")

    # Target keyframe postures (29 actuators)
    stand_ctrl = np.zeros(29, dtype=np.float64)
    stand_ctrl[15] = 0.20
    stand_ctrl[16] = 0.20
    stand_ctrl[18] = 1.28
    stand_ctrl[22] = 0.20
    stand_ctrl[23] = -0.20
    stand_ctrl[25] = 1.28

    # Phase 1: Deep crouch (low center of mass, store spring energy)
    crouch_ctrl = np.copy(stand_ctrl)
    crouch_ctrl[0] = -0.95   # L hip pitch (flex)
    crouch_ctrl[6] = -0.95   # R hip pitch
    crouch_ctrl[3] = 1.70    # L knee (deep bend)
    crouch_ctrl[9] = 1.70    # R knee
    crouch_ctrl[4] = -0.75   # L ankle pitch (dorsiflex)
    crouch_ctrl[10] = -0.75  # R ankle pitch
    crouch_ctrl[15] = 1.80   # L shoulder swing back
    crouch_ctrl[22] = 1.80   # R shoulder swing back

    # Phase 2: Explosive takeoff (full extension + rearward angular impulse)
    jump_ctrl = np.copy(stand_ctrl)
    jump_ctrl[0] = 0.70     # Hip extension (push back)
    jump_ctrl[6] = 0.70
    jump_ctrl[3] = 0.05     # Knee snap extend
    jump_ctrl[9] = 0.05
    jump_ctrl[4] = 0.45     # Ankle plantarflexion (toe push)
    jump_ctrl[10] = 0.45
    jump_ctrl[14] = -0.30   # Waist arch back
    jump_ctrl[15] = -2.20   # Shoulders whip overhead
    jump_ctrl[22] = -2.20

    # Phase 3: Aerial tuck (minimize inertia I_yy to accelerate 360 deg spin)
    tuck_ctrl = np.copy(stand_ctrl)
    tuck_ctrl[0] = -2.00    # Hips flex tight to chest
    tuck_ctrl[6] = -2.00
    tuck_ctrl[3] = 2.40     # Knees flex tight
    tuck_ctrl[9] = 2.40
    tuck_ctrl[4] = 0.0
    tuck_ctrl[10] = 0.0
    tuck_ctrl[14] = 0.40    # Waist crunch forward
    tuck_ctrl[15] = -0.80   # Arms grab around knees
    tuck_ctrl[22] = -0.80
    tuck_ctrl[18] = 1.80
    tuck_ctrl[25] = 1.80

    # Phase 4: Landing extension & absorption
    land_ctrl = np.copy(stand_ctrl)
    land_ctrl[0] = -0.40    # Hips prepare for touchdown
    land_ctrl[6] = -0.40
    land_ctrl[3] = 0.85     # Knees ready to damp shock
    land_ctrl[9] = 0.85
    land_ctrl[4] = -0.35    # Ankles level
    land_ctrl[10] = -0.35

    print("Executing backflip trajectory sequence...")
    max_z = 0.0
    total_pitch_rad = 0.0
    prev_pitch = 0.0

    # Step through sequence
    total_steps = 700  # 1.4 seconds at 500 Hz
    trajectory = []

    for step in range(total_steps):
        t = step * dt

        if t < 0.20:
            target = stand_ctrl
            phase = "STAND"
        elif t < 0.45:
            # Linear interpolate to crouch
            alpha = (t - 0.20) / 0.25
            target = (1 - alpha) * stand_ctrl + alpha * crouch_ctrl
            phase = "CROUCH"
        elif t < 0.60:
            # Rapid explosive jump extension
            alpha = (t - 0.45) / 0.15
            target = (1 - alpha) * crouch_ctrl + alpha * jump_ctrl
            phase = "EXPLOSIVE_JUMP"
        elif t < 1.05:
            # Tuck in mid-air
            alpha = min(1.0, (t - 0.60) / 0.10)
            target = (1 - alpha) * jump_ctrl + alpha * tuck_ctrl
            phase = "AERIAL_TUCK"
        else:
            # Landing untuck
            alpha = min(1.0, (t - 1.05) / 0.15)
            target = (1 - alpha) * tuck_ctrl + alpha * land_ctrl
            phase = "LANDING"

        data.ctrl[:] = target
        mujoco.mj_step(model, data)

        z = float(data.qpos[2])
        if z > max_z:
            max_z = z

        # Accumulate pitch rotation using gyro vyaw
        omega_pitch = float(data.qvel[4])  # pitch angular velocity
        total_pitch_rad += omega_pitch * dt

        if step % 50 == 0 or step == total_steps - 1:
            print(f"t={t:.2f}s [{phase:<14}] Z={z:.3f}m | omega_y={omega_pitch:+.2f} rad/s | pitch_rot={math.degrees(total_pitch_rad):+.1f} deg")

    print(f"\nBackflip Result: Max Apex Height = {max_z:.3f} m, Total Rotation = {math.degrees(total_pitch_rad):.1f} deg")

if __name__ == "__main__":
    main()
