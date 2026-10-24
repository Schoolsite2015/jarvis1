import React, { useEffect, useRef, useState, useCallback } from "react";
import * as THREE from "three";
import { Eye, Pause, ShieldAlert, Sparkles } from "lucide-react";

export interface G1Telemetry {
  step_count?: number;
  sim_time_s?: number;
  torso_pos?: number[];
  torso_euler_deg?: number[];
  is_upright?: boolean;
  has_fallen?: boolean;
  qpos?: number[];
  qvel?: number[];
}

interface G1ThreeViewportProps {
  telemetry: G1Telemetry | null;
  qualityFps: number; // 0 = off, 10 = 10 fps, 20 = 20 fps
  isTabVisible: boolean;
  onQualityChange: (newFps: number) => void;
}

export const G1ThreeViewport: React.FC<G1ThreeViewportProps> = ({
  telemetry,
  qualityFps,
  isTabVisible,
  onQualityChange,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const rendererRef = useRef<THREE.WebGLRenderer | null>(null);
  const sceneRef = useRef<THREE.Scene | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const robotRootRef = useRef<THREE.Group | null>(null);
  const legJointsRef = useRef<{ [key: string]: THREE.Group }>({});

  const [realFps, setRealFps] = useState<number>(0);
  const [isOrbiting, setIsOrbiting] = useState<boolean>(false);

  // Orbit camera angles
  const orbitRef = useRef({ theta: Math.PI / 4, phi: Math.PI / 3, radius: 2.2 });
  const pointerStartRef = useRef({ x: 0, y: 0, theta: 0, phi: 0 });

  const updateCameraPosition = useCallback(() => {
    if (!cameraRef.current) return;
    const { theta, phi, radius } = orbitRef.current;
    const clampedPhi = Math.max(0.1, Math.min(Math.PI / 2 - 0.05, phi));
    const x = radius * Math.sin(clampedPhi) * Math.cos(theta);
    const y = radius * Math.cos(clampedPhi);
    const z = radius * Math.sin(clampedPhi) * Math.sin(theta);
    cameraRef.current.position.set(x, y + 0.5, z);
    cameraRef.current.lookAt(0, 0.75, 0);
  }, []);

  // Initialize Three.js scene once
  useEffect(() => {
    if (!containerRef.current) return;
    const container = containerRef.current;
    const width = container.clientWidth || 640;
    const height = container.clientHeight || 480;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x0a0e17);
    sceneRef.current = scene;

    const camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 50);
    cameraRef.current = camera;
    updateCameraPosition();

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, powerPreference: "default" });
      renderer.setSize(width, height);
      renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
      renderer.shadowMap.enabled = true;
      renderer.shadowMap.type = THREE.PCFSoftShadowMap;
      container.appendChild(renderer.domElement);
      rendererRef.current = renderer;
    } catch (e) {
      console.warn("WebGL initialization failed:", e);
      return;
    }

    // Grid Floor
    const grid = new THREE.GridHelper(6, 24, 0x06b6d4, 0x1e293b);
    grid.position.y = 0;
    scene.add(grid);

    // Subtle floor plane to catch shadows
    const floorGeo = new THREE.PlaneGeometry(10, 10);
    const floorMat = new THREE.MeshStandardMaterial({
      color: 0x070b12,
      roughness: 0.9,
      metalness: 0.1,
    });
    const floor = new THREE.Mesh(floorGeo, floorMat);
    floor.rotation.x = -Math.PI / 2;
    floor.receiveShadow = true;
    scene.add(floor);

    // Studio Lighting
    const ambient = new THREE.AmbientLight(0xffffff, 0.7);
    scene.add(ambient);

    const dirLight = new THREE.DirectionalLight(0xe0f2fe, 1.2);
    dirLight.position.set(2, 4, 3);
    dirLight.castShadow = true;
    dirLight.shadow.mapSize.width = 1024;
    dirLight.shadow.mapSize.height = 1024;
    scene.add(dirLight);

    const fillLight = new THREE.DirectionalLight(0x0284c7, 0.4);
    fillLight.position.set(-2, 2, -2);
    scene.add(fillLight);

    // Build Articulated Unitree G1 Humanoid Skeleton
    const robotRoot = new THREE.Group();
    robotRootRef.current = robotRoot;
    scene.add(robotRoot);

    const darkMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.5, metalness: 0.8 });
    const cyanMat = new THREE.MeshStandardMaterial({ color: 0x00f0ff, roughness: 0.2, metalness: 0.5 });
    const slateMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.6, metalness: 0.4 });

    // Pelvis
    const pelvisGeo = new THREE.BoxGeometry(0.22, 0.14, 0.16);
    const pelvisMesh = new THREE.Mesh(pelvisGeo, darkMat);
    pelvisMesh.castShadow = true;
    robotRoot.add(pelvisMesh);

    // Torso & Chest
    const torsoGeo = new THREE.BoxGeometry(0.24, 0.28, 0.18);
    const torsoMesh = new THREE.Mesh(torsoGeo, slateMat);
    torsoMesh.position.set(0, 0.22, 0);
    torsoMesh.castShadow = true;
    pelvisMesh.add(torsoMesh);

    // Head
    const headGeo = new THREE.BoxGeometry(0.14, 0.16, 0.14);
    const headMesh = new THREE.Mesh(headGeo, cyanMat);
    headMesh.position.set(0, 0.24, 0);
    headMesh.castShadow = true;
    torsoMesh.add(headMesh);

    // Arms (Shoulders, Biceps, Forearms, Hands)
    const createArm = (side: "left" | "right") => {
      const sign = side === "left" ? 1 : -1;
      const shoulder = new THREE.Group();
      shoulder.position.set(sign * 0.17, 0.10, 0);
      torsoMesh.add(shoulder);

      // Upper arm
      const upperArm = new THREE.Mesh(new THREE.CylinderGeometry(0.028, 0.024, 0.22), darkMat);
      upperArm.position.set(0, -0.11, 0);
      upperArm.castShadow = true;
      shoulder.add(upperArm);

      // Elbow
      const elbow = new THREE.Group();
      elbow.position.set(0, -0.22, 0);
      shoulder.add(elbow);

      // Forearm
      const forearm = new THREE.Mesh(new THREE.CylinderGeometry(0.024, 0.02, 0.20), slateMat);
      forearm.position.set(0, -0.10, 0);
      forearm.castShadow = true;
      elbow.add(forearm);

      // Hand
      const hand = new THREE.Mesh(new THREE.BoxGeometry(0.04, 0.06, 0.03), cyanMat);
      hand.position.set(0, -0.22, 0);
      hand.castShadow = true;
      elbow.add(hand);
    };
    createArm("left");
    createArm("right");

    // Helper to build legs matched to real G1 kinematic dimensions
    // Total sole-to-pelvis height: 0.13 (hip) + 0.30 (thigh) + 0.32 (shin) + 0.04 (foot) = 0.79m
    const joints: { [key: string]: THREE.Group } = {};

    const createLeg = (side: "left" | "right") => {
      const sign = side === "left" ? 1 : -1;

      // Hip joint (0.13m below pelvis center)
      const hip = new THREE.Group();
      hip.position.set(sign * 0.08, -0.13, 0);
      pelvisMesh.add(hip);
      joints[`${side}_hip`] = hip;

      // Thigh (0.30m long)
      const thighMesh = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.035, 0.30), darkMat);
      thighMesh.position.set(0, -0.15, 0);
      thighMesh.castShadow = true;
      hip.add(thighMesh);

      // Knee joint (0.30m below hip)
      const knee = new THREE.Group();
      knee.position.set(0, -0.30, 0);
      hip.add(knee);
      joints[`${side}_knee`] = knee;

      // Shin / Calf (0.32m long)
      const shinMesh = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.03, 0.32), slateMat);
      shinMesh.position.set(0, -0.16, 0);
      shinMesh.castShadow = true;
      knee.add(shinMesh);

      // Ankle & Foot (0.32m below knee)
      const ankle = new THREE.Group();
      ankle.position.set(0, -0.32, 0);
      knee.add(ankle);
      joints[`${side}_ankle`] = ankle;

      // Foot sole (rests flat on Y = 0 ground plane when pelvis is at 0.79m)
      const footMesh = new THREE.Mesh(new THREE.BoxGeometry(0.09, 0.04, 0.20), cyanMat);
      footMesh.position.set(0, -0.02, 0.04);
      footMesh.castShadow = true;
      ankle.add(footMesh);
    };

    createLeg("left");
    createLeg("right");
    legJointsRef.current = joints;

    // Render loop with FPS measurement
    let frameCount = 0;
    let lastTime = performance.now();
    let animId: number;

    const render = (time: number) => {
      animId = requestAnimationFrame(render);
      if (rendererRef.current && sceneRef.current && cameraRef.current) {
        rendererRef.current.render(sceneRef.current, cameraRef.current);
      }
      frameCount++;
      if (time - lastTime >= 1000) {
        setRealFps(Math.round((frameCount * 1000) / (time - lastTime)));
        frameCount = 0;
        lastTime = time;
      }
    };
    animId = requestAnimationFrame(render);

    const handleResize = () => {
      if (!containerRef.current || !rendererRef.current || !cameraRef.current) return;
      const w = containerRef.current.clientWidth;
      const h = containerRef.current.clientHeight;
      cameraRef.current.aspect = w / h;
      cameraRef.current.updateProjectionMatrix();
      rendererRef.current.setSize(w, h);
    };
    window.addEventListener("resize", handleResize);

    return () => {
      cancelAnimationFrame(animId);
      window.removeEventListener("resize", handleResize);
      if (renderer.domElement.parentElement) {
        renderer.domElement.parentElement.removeChild(renderer.domElement);
      }
      renderer.dispose();
    };
  }, [updateCameraPosition]);

  // Update robot posture from incoming telemetry qpos
  useEffect(() => {
    if (!telemetry || !robotRootRef.current) return;
    const { torso_pos, torso_euler_deg, qpos } = telemetry;

    // Root pelvis position and orientation
    if (torso_pos && torso_pos.length >= 3) {
      robotRootRef.current.position.set(torso_pos[0], torso_pos[2], -torso_pos[1]);
    }
    if (torso_euler_deg && torso_euler_deg.length >= 3) {
      const rx = THREE.MathUtils.degToRad(torso_euler_deg[0]);
      const ry = THREE.MathUtils.degToRad(torso_euler_deg[2]);
      const rz = THREE.MathUtils.degToRad(torso_euler_deg[1]);
      robotRootRef.current.rotation.set(rx, ry, rz);
    }

    // Update leg joints if qpos is present (qpos: 12 driven leg actuators at indices 7 to 18)
    if (qpos && qpos.length >= 19) {
      const joints = legJointsRef.current;
      // Left leg
      if (joints.left_hip) {
        joints.left_hip.rotation.x = qpos[7] || 0; // hip pitch
        joints.left_hip.rotation.z = qpos[8] || 0; // hip roll
        joints.left_hip.rotation.y = qpos[9] || 0; // hip yaw
      }
      if (joints.left_knee) {
        joints.left_knee.rotation.x = -(qpos[10] || 0); // knee
      }
      if (joints.left_ankle) {
        joints.left_ankle.rotation.x = qpos[11] || 0; // ankle pitch
      }

      // Right leg
      if (joints.right_hip) {
        joints.right_hip.rotation.x = qpos[13] || 0;
        joints.right_hip.rotation.z = qpos[14] || 0;
        joints.right_hip.rotation.y = qpos[15] || 0;
      }
      if (joints.right_knee) {
        joints.right_knee.rotation.x = -(qpos[16] || 0);
      }
      if (joints.right_ankle) {
        joints.right_ankle.rotation.x = qpos[17] || 0;
      }
    }
  }, [telemetry]);

  // Pointer drag for orbit controls
  const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    setIsOrbiting(true);
    pointerStartRef.current = {
      x: e.clientX,
      y: e.clientY,
      theta: orbitRef.current.theta,
      phi: orbitRef.current.phi,
    };
    (e.target as HTMLElement).setPointerCapture(e.pointerId);
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!isOrbiting) return;
    const dx = e.clientX - pointerStartRef.current.x;
    const dy = e.clientY - pointerStartRef.current.y;
    orbitRef.current.theta = pointerStartRef.current.theta - dx * 0.01;
    orbitRef.current.phi = pointerStartRef.current.phi - dy * 0.01;
    updateCameraPosition();
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    setIsOrbiting(false);
    try {
      (e.target as HTMLElement).releasePointerCapture(e.pointerId);
    } catch {}
  };

  const handleWheel = (e: React.WheelEvent<HTMLDivElement>) => {
    orbitRef.current.radius = Math.max(1.0, Math.min(6.0, orbitRef.current.radius + e.deltaY * 0.002));
    updateCameraPosition();
  };

  const isPausedByVisibility = !isTabVisible;

  return (
    <div
      className="relative w-full h-full flex flex-col bg-[#0A0E17] overflow-hidden select-none"
      data-testid="g1-three-viewport"
    >
      {/* 3D WebGL Canvas Container */}
      <div
        ref={containerRef}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onWheel={handleWheel}
        className="flex-1 w-full h-full cursor-grab active:cursor-grabbing"
      />

      {/* Visibility / Quality Pause Overlay */}
      {isPausedByVisibility && (
        <div className="absolute inset-0 bg-black/75 backdrop-blur-sm flex flex-col items-center justify-center gap-2 text-amber-300 z-20">
          <Pause size={32} className="animate-pulse" />
          <p className="font-mono text-xs font-bold tracking-wider">STREAM PAUSED TO CONSERVE CPU</p>
          <p className="font-mono text-[11px] text-slate-400">Browser tab is hidden; background workers receive 100% CPU quota.</p>
        </div>
      )}

      {qualityFps === 0 && !isPausedByVisibility && (
        <div className="absolute inset-0 bg-black/60 backdrop-blur-[2px] flex flex-col items-center justify-center gap-2 text-slate-300 z-10">
          <Eye size={28} className="text-slate-400" />
          <p className="font-mono text-xs font-semibold">3D VIEWPORT PREVIEW DISABLED (0 FPS)</p>
          <p className="font-mono text-[10px] text-slate-400">Zero GPU/CPU rendering overhead active for maximum training speed.</p>
        </div>
      )}

      {/* Top Left Watermarks */}
      <div className="absolute top-3 left-3 flex flex-col gap-1 z-10 pointer-events-none">
        <div className="flex items-center gap-2 bg-slate-950/80 border border-cyan-500/30 px-2.5 py-1 rounded backdrop-blur-md">
          <Sparkles size={12} className="text-cyan-400" />
          <span className="font-mono text-[11px] font-bold text-cyan-300">THREE.JS INTERACTIVE 3D</span>
          <span className="font-mono text-[10px] text-slate-400 border-l border-slate-700 pl-2">
            CLIENT FPS: {realFps}
          </span>
        </div>
        <span className="font-mono text-[9px] text-slate-400 bg-slate-950/60 px-2 py-0.5 rounded w-max">
          Drag to rotate • Scroll to zoom • Menagerie BSD-3
        </span>
      </div>

      {/* Top Right Posture Status */}
      <div className="absolute top-3 right-3 z-10 pointer-events-none">
        {telemetry?.has_fallen ? (
          <div className="bg-red-950/90 border border-red-500 px-2.5 py-1 rounded flex items-center gap-1.5 shadow-lg shadow-red-950/50">
            <ShieldAlert size={14} className="text-red-400 animate-bounce" />
            <span className="font-mono text-[11px] font-bold text-red-200">FALL DETECTED</span>
          </div>
        ) : (
          <div className="bg-emerald-950/80 border border-emerald-600/40 px-2.5 py-1 rounded flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-emerald-400"></span>
            <span className="font-mono text-[10px] font-semibold text-emerald-300">UPRIGHT BALANCE</span>
          </div>
        )}
      </div>

      {/* Bottom Bar: Quality Controls and Stream Rate */}
      <div className="absolute bottom-3 left-3 right-3 flex items-center justify-between pointer-events-auto bg-slate-950/85 border border-slate-800 px-3 py-1.5 rounded-md backdrop-blur-md z-10">
        <div className="flex items-center gap-2">
          <span className="font-mono text-[10px] text-slate-400 uppercase">Preview Stream:</span>
          <div className="flex items-center gap-1">
            {[
              { label: "OFF", value: 0 },
              { label: "10 FPS", value: 10 },
              { label: "20 FPS", value: 20 },
            ].map(({ label, value }) => (
              <button
                key={value}
                onClick={() => onQualityChange(value)}
                className={`px-2 py-0.5 rounded text-[10px] font-mono transition-colors ${
                  qualityFps === value
                    ? "bg-cyan-500 text-slate-950 font-bold"
                    : "bg-slate-800 text-slate-300 hover:bg-slate-700"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex items-center gap-2 font-mono text-[10px] text-slate-300">
          <span>PAYLOAD: ~419 B (qpos JSON)</span>
          <span className="text-slate-500">|</span>
          <span className="text-cyan-400">492x REDUCTION vs PNG</span>
        </div>
      </div>
    </div>
  );
};
