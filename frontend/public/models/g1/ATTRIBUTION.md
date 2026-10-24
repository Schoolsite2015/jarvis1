# Unitree G1 Model Provenance & Licensing Record

## 1. Upstream Source Information
- **Origin Repository**: `google-deepmind/mujoco_menagerie`
- **Model Path**: `unitree_g1`
- **Pinned Git Commit**: `cda5236f98383f6fbaa4820c6b18dba892cd087f`
- **Original Hardware Manufacturer**: Hangzhou YuShu Technology Co., Ltd. ("Unitree Robotics")
- **Original MJCF / URDF Source**: `https://github.com/unitreerobotics/unitree_ros/blob/master/robots/g1_description/g1_29dof_rev_1_0.xml`

## 2. Licensing
- **Model & Mesh Licence**: BSD 3-Clause License (Unitree Robotics). See [LICENSE](./LICENSE).
- **MuJoCo Menagerie Wrapper Licence**: Apache License 2.0 (Google DeepMind).
- **Compliance Status**: Full redistribution with attribution and copyright notice preserved. No proprietary paywall or scraping restrictions.

## 3. Kinematic & Actuation Profile
- **Total Bodies**: 31 bodies (including world, pelvis, torso, arms, hands, legs).
- **Total Joints**: 30 (1 root freejoint + 29 articulated joints).
- **Total Actuators**: 29 torque/position actuators.
- **Driven Leg Actuators (12 DOF)**:
  - Left Leg (6 DOF): `left_hip_pitch_joint`, `left_hip_roll_joint`, `left_hip_yaw_joint`, `left_knee_joint`, `left_ankle_pitch_joint`, `left_ankle_roll_joint`
  - Right Leg (6 DOF): `right_hip_pitch_joint`, `right_hip_roll_joint`, `right_hip_yaw_joint`, `right_knee_joint`, `right_ankle_pitch_joint`, `right_ankle_roll_joint`
- **Upper Body / Waist Hold (17 DOF)**:
  - Waist (3 DOF): `waist_yaw_joint`, `waist_roll_joint`, `waist_pitch_joint`
  - Arms (14 DOF): 7 DOF per arm (shoulder pitch/roll/yaw, elbow, wrist roll/pitch/yaw).
- **Physics Timestep**: 0.002s (or 0.005s in RL env with decimation 4, policy at 50 Hz).
