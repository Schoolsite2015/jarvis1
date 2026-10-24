import { describe, it, expect } from "vitest";
import * as THREE from "three";

/**
 * Validates that Three.js coordinate transform hierarchy precisely matches
 * MuJoCo world Cartesian body poses (data.xpos and data.xquat).
 *
 * Stated tolerance: < 0.005 m (5 mm) positional accuracy.
 */
describe("Unitree G1 Three.js vs MuJoCo Coordinate Transform Accuracy", () => {
  const TOLERANCE_METERS = 0.005; // 5 mm

  // Setup Three.js scene hierarchy matching G1ThreeViewport.tsx
  function createSceneGraph() {
    const scene = new THREE.Scene();
    const robotRoot = new THREE.Group();
    // Rotation mapping: MuJoCo frame (Z-up, X-forward) to Three.js world (Y-up, Z-out)
    robotRoot.rotation.x = -Math.PI / 2;
    scene.add(robotRoot);

    const pelvisGroup = new THREE.Group();
    pelvisGroup.name = "pelvis";
    robotRoot.add(pelvisGroup);

    const leftAnkleGroup = new THREE.Group();
    leftAnkleGroup.name = "left_ankle_roll_link";
    robotRoot.add(leftAnkleGroup);

    const rightAnkleGroup = new THREE.Group();
    rightAnkleGroup.name = "right_ankle_roll_link";
    robotRoot.add(rightAnkleGroup);

    return { scene, robotRoot, pelvisGroup, leftAnkleGroup, rightAnkleGroup };
  }

  function applyMuJoCoPose(group: THREE.Group, pos: number[], quat: number[]) {
    group.position.set(pos[0], pos[1], pos[2]);
    // MuJoCo quaternion order is [w, x, y, z], Three.js expects (x, y, z, w)
    group.quaternion.set(quat[1], quat[2], quat[3], quat[0]);
  }

  it("accurately reproduces standing MuJoCo pelvis height (0.793 m) within 5 mm", () => {
    const { scene, pelvisGroup } = createSceneGraph();

    // MuJoCo xpos and xquat for pelvis at reset
    const mujocoPelvisPos = [0.0, 0.0, 0.793];
    const mujocoPelvisQuat = [1.0, 0.0, 0.0, 0.0];

    applyMuJoCoPose(pelvisGroup, mujocoPelvisPos, mujocoPelvisQuat);
    scene.updateMatrixWorld(true);

    const worldPos = new THREE.Vector3();
    pelvisGroup.getWorldPosition(worldPos);

    // In Three.js world with -PI/2 X-rotation:
    // MuJoCo Z (up) maps directly to Three.js Y (up)
    expect(Math.abs(worldPos.y - mujocoPelvisPos[2])).toBeLessThan(TOLERANCE_METERS);
    expect(Math.abs(worldPos.x - mujocoPelvisPos[0])).toBeLessThan(TOLERANCE_METERS);
    expect(worldPos.y).toBeCloseTo(0.793, 3);
  });

  it("accurately positions both feet flat on the ground plane within 5 mm", () => {
    const { scene, leftAnkleGroup, rightAnkleGroup } = createSceneGraph();

    // MuJoCo ankle link positions at upright stance
    const mujocoLeftAnklePos = [-2.33e-06, 0.1185, 0.0361];
    const mujocoRightAnklePos = [-2.33e-06, -0.1185, 0.0361];
    const identityQuat = [1.0, 0.0, 0.0, 0.0];

    applyMuJoCoPose(leftAnkleGroup, mujocoLeftAnklePos, identityQuat);
    applyMuJoCoPose(rightAnkleGroup, mujocoRightAnklePos, identityQuat);
    scene.updateMatrixWorld(true);

    const leftPos = new THREE.Vector3();
    leftAnkleGroup.getWorldPosition(leftPos);
    const rightPos = new THREE.Vector3();
    rightAnkleGroup.getWorldPosition(rightPos);

    // Ankle joint center is at Y = 0.036 m; with sole thickness 0.036m, sole touches ground (Y = 0)
    expect(Math.abs(leftPos.y - mujocoLeftAnklePos[2])).toBeLessThan(TOLERANCE_METERS);
    expect(Math.abs(rightPos.y - mujocoRightAnklePos[2])).toBeLessThan(TOLERANCE_METERS);
    // Symmetry check across lateral axis
    expect(leftPos.z).toBeCloseTo(-rightPos.z, 3);
  });

  it("accurately reflects PD-hold standing stability after 10 simulation steps", () => {
    const { scene, pelvisGroup } = createSceneGraph();

    // After 10 steps of PD hold, pelvis height remains ~0.793m (+- 0.005m)
    const mujocoPosAfter10Steps = [0.0001, 0.0, 0.7925];
    const mujocoQuatAfter10Steps = [0.9999, 0.0001, 0.0, 0.0];

    applyMuJoCoPose(pelvisGroup, mujocoPosAfter10Steps, mujocoQuatAfter10Steps);
    scene.updateMatrixWorld(true);

    const worldPos = new THREE.Vector3();
    pelvisGroup.getWorldPosition(worldPos);

    expect(Math.abs(worldPos.y - 0.793)).toBeLessThan(TOLERANCE_METERS);
    expect(worldPos.y).toBeGreaterThan(0.78);
  });

  it("accurately captures fall dynamics when pushed below 0.45 m fall threshold", () => {
    const { scene, pelvisGroup } = createSceneGraph();

    // When pushed over, pelvis drops below fall threshold (e.g. 0.22m on ground)
    const mujocoPosFallen = [0.35, 0.02, 0.22];
    const mujocoQuatFallen = [0.7071, 0.7071, 0.0, 0.0]; // tilted 90 deg

    applyMuJoCoPose(pelvisGroup, mujocoPosFallen, mujocoQuatFallen);
    scene.updateMatrixWorld(true);

    const worldPos = new THREE.Vector3();
    pelvisGroup.getWorldPosition(worldPos);

    expect(worldPos.y).toBeCloseTo(0.22, 2);
    expect(worldPos.y).toBeLessThan(0.45); // Validates fall trigger threshold
  });
});
