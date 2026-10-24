import React, { useEffect, useRef, useState, useCallback } from "react";
import * as THREE from "three";
import { ShieldAlert, Sparkles, AlertTriangle } from "lucide-react";

export interface GeomPose {
  pos: [number, number, number];
  quat: [number, number, number, number]; // [w, x, y, z] from MuJoCo
}

export interface BodyPose {
  pos: [number, number, number];
  quat: [number, number, number, number]; // [w, x, y, z] from MuJoCo
}

export interface G1Telemetry {
  step_count?: number;
  sim_time_s?: number;
  torso_pos?: number[];
  torso_euler_deg?: number[];
  is_upright?: boolean;
  has_fallen?: boolean;
  qpos?: number[];
  qvel?: number[];
  body_poses?: Record<string, BodyPose>;
  geom_poses?: Record<string, GeomPose>;
}

interface CompiledGeomSpec {
  geom_id: number;
  geom_name: string;
  mesh_name: string;
  body_name: string;
  vert_num: number;
  face_num: number;
  vert_offset: number;
  face_offset: number;
  vert_bytes: number;
  face_bytes: number;
  rgba: [number, number, number, number];
  init_pos: [number, number, number];
  init_quat: [number, number, number, number]; // [w, x, y, z]
}

interface CompiledG1ModelSpec {
  model_name: string;
  description: string;
  license: string;
  total_visual_geoms: number;
  total_bin_bytes: number;
  geoms: CompiledGeomSpec[];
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
  const geomMeshesRef = useRef<Map<number, THREE.Mesh>>(new Map());

  const [realFps, setRealFps] = useState<number>(0);
  const [isOrbiting, setIsOrbiting] = useState<boolean>(false);
  const [modelLoaded, setModelLoaded] = useState<boolean>(false);
  const [loadProgress, setLoadProgress] = useState<string>("Loading compiled robot meshes...");

  // Orbit camera angles
  const orbitRef = useRef({ theta: Math.PI / 4, phi: Math.PI / 3, radius: 2.3 });
  const pointerStartRef = useRef({ x: 0, y: 0, theta: 0, phi: 0 });

  const updateCameraPosition = useCallback(() => {
    if (!cameraRef.current) return;
    const { theta, phi, radius } = orbitRef.current;
    const clampedPhi = Math.max(0.1, Math.min(Math.PI / 2 - 0.05, phi));
    const x = radius * Math.sin(clampedPhi) * Math.cos(theta);
    const y = radius * Math.cos(clampedPhi);
    const z = radius * Math.sin(clampedPhi) * Math.sin(theta);
    cameraRef.current.position.set(x, y + 0.6, z);
    cameraRef.current.lookAt(0, 0.75, 0);
  }, []);

  // Expose dev-only debug hook for scene-graph transform verification
  useEffect(() => {
    if (typeof window === "undefined") return;

    (window as any).__G1_SCENE_DEBUG = () => {
      const getGeomWorldPos = (id: number): [number, number, number] => {
        const mesh = geomMeshesRef.current.get(id);
        if (!mesh) return [0, 0, 0];
        const v = new THREE.Vector3();
        mesh.getWorldPosition(v);
        return [Number(v.x.toFixed(4)), Number(v.y.toFixed(4)), Number(v.z.toFixed(4))];
      };

      // In Three.js world frame, robotRoot has rotation.x = -Math.PI / 2
      // MuJoCo X (forward) -> Three.js X
      // MuJoCo Y (left)    -> Three.js -Z
      // MuJoCo Z (up)      -> Three.js Y
      const threeToMujoco = ([tx, ty, tz]: [number, number, number]): [number, number, number] => {
        return [Number(tx.toFixed(4)), Number((-tz).toFixed(4)), Number(ty.toFixed(4))];
      };

      const p_three = getGeomWorldPos(1);   // pelvis
      const t_three = getGeomWorldPos(36);  // torso_link
      const h_three = getGeomWorldPos(40);  // head_link
      const lh_three = getGeomWorldPos(56); // left_rubber_hand
      const rh_three = getGeomWorldPos(71); // right_rubber_hand
      const lf_three = getGeomWorldPos(14); // left_ankle_roll_link
      const rf_three = getGeomWorldPos(29); // right_ankle_roll_link

      let bbox = { min: [0, 0, 0], max: [0, 0, 0], size: [0, 0, 0], height_m: 0, width_m: 0, depth_m: 0 };
      if (robotRootRef.current) {
        const box = new THREE.Box3().setFromObject(robotRootRef.current);
        const sz = new THREE.Vector3();
        box.getSize(sz);
        bbox = {
          min: [Number(box.min.x.toFixed(3)), Number(box.min.y.toFixed(3)), Number(box.min.z.toFixed(3))],
          max: [Number(box.max.x.toFixed(3)), Number(box.max.y.toFixed(3)), Number(box.max.z.toFixed(3))],
          size: [Number(sz.x.toFixed(3)), Number(sz.y.toFixed(3)), Number(sz.z.toFixed(3))],
          height_m: Number(sz.y.toFixed(3)), // Three.js Y is UP
          width_m: Number(sz.z.toFixed(3)),  // Three.js Z is lateral
          depth_m: Number(sz.x.toFixed(3)),  // Three.js X is frontal
        };
      }

      return {
        three_world: {
          pelvis: p_three,
          torso: t_three,
          head: h_three,
          left_hand: lh_three,
          right_hand: rh_three,
          left_foot: lf_three,
          right_foot: rf_three,
        },
        mujoco_world: {
          pelvis: threeToMujoco(p_three),
          torso: threeToMujoco(t_three),
          head: threeToMujoco(h_three),
          left_hand: threeToMujoco(lh_three),
          right_hand: threeToMujoco(rh_three),
          left_foot: threeToMujoco(lf_three),
          right_foot: threeToMujoco(rf_three),
        },
        bounding_box: bbox,
      };
    };

    (window as any).__SET_MATCHED_CAMERA = () => {
      if (!cameraRef.current) return;
      cameraRef.current.position.set(1.67268, 1.39173, 1.36650);
      cameraRef.current.lookAt(0, 0.6, 0);
      cameraRef.current.updateProjectionMatrix();
    };

    return () => {
      delete (window as any).__G1_SCENE_DEBUG;
      delete (window as any).__SET_MATCHED_CAMERA;
    };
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
      renderer.shadowMap.type = THREE.PCFShadowMap;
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

    // Floor plane to catch real shadows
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
    const ambient = new THREE.AmbientLight(0xffffff, 0.85);
    scene.add(ambient);

    const dirLight = new THREE.DirectionalLight(0xe0f2fe, 1.4);
    dirLight.position.set(2, 4, 3);
    dirLight.castShadow = true;
    dirLight.shadow.mapSize.width = 1024;
    dirLight.shadow.mapSize.height = 1024;
    scene.add(dirLight);

    const fillLight = new THREE.DirectionalLight(0x0284c7, 0.6);
    fillLight.position.set(-2, 2, -2);
    scene.add(fillLight);

    // Robot Root Group with Z-up coordinate alignment (MuJoCo frame to Three.js)
    const robotRoot = new THREE.Group();
    robotRoot.rotation.x = -Math.PI / 2;
    robotRootRef.current = robotRoot;
    scene.add(robotRoot);

    let isDisposed = false;

    // Load COMPILED mesh data exported directly from MjModel
    Promise.all([
      fetch("/models/g1/g1_compiled_spec.json").then((r) => r.json()),
      fetch("/models/g1/g1_compiled_meshes.bin").then((r) => r.arrayBuffer()),
    ])
      .then(([spec, binBuffer]: [CompiledG1ModelSpec, ArrayBuffer]) => {
        if (isDisposed) return;
        const geomMap = new Map<number, THREE.Mesh>();

        for (const geom of spec.geoms) {
          const vertArray = new Float32Array(binBuffer, geom.vert_offset, geom.vert_num * 3);
          const faceArray = new Uint32Array(binBuffer, geom.face_offset, geom.face_num * 3);

          const geometry = new THREE.BufferGeometry();
          geometry.setAttribute("position", new THREE.BufferAttribute(vertArray, 3));
          geometry.setIndex(new THREE.BufferAttribute(faceArray, 1));
          geometry.computeVertexNormals();

          // Standard material with exact geom RGBA
          const [r, g, b] = geom.rgba;
          const material = new THREE.MeshStandardMaterial({
            color: new THREE.Color(r, g, b),
            roughness: 0.45,
            metalness: 0.65,
          });

          const mesh = new THREE.Mesh(geometry, material);
          mesh.name = `geom_${geom.geom_id}`;
          mesh.castShadow = true;
          mesh.receiveShadow = true;

          // Set initial resting world pose from MuJoCo compiled spec
          mesh.position.set(geom.init_pos[0], geom.init_pos[1], geom.init_pos[2]);
          // MuJoCo quaternion is [w, x, y, z] -> Three.js is [x, y, z, w]
          mesh.quaternion.set(
            geom.init_quat[1],
            geom.init_quat[2],
            geom.init_quat[3],
            geom.init_quat[0]
          );

          geomMap.set(geom.geom_id, mesh);
          robotRoot.add(mesh);
        }

        geomMeshesRef.current = geomMap;
        setModelLoaded(true);
        setLoadProgress("Model ready");
      })
      .catch((err) => {
        console.error("Failed to load compiled G1 robot meshes:", err);
        setLoadProgress("Failed loading meshes");
      });

    // Resize observer
    const resizeObserver = new ResizeObserver(() => {
      if (!container || !renderer || !camera) return;
      const w = container.clientWidth || 640;
      const h = container.clientHeight || 480;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    });
    resizeObserver.observe(container);

    // Active render loop with FPS counter
    let animationFrameId: number;
    let lastTime = performance.now();
    let frameCount = 0;
    let fpsTimer = performance.now();

    const renderLoop = (now: number) => {
      animationFrameId = requestAnimationFrame(renderLoop);
      if (qualityFps === 0 || !isTabVisible) return;

      const elapsed = now - lastTime;
      const targetInterval = 1000 / qualityFps;
      if (elapsed >= targetInterval) {
        lastTime = now - (elapsed % targetInterval);
        renderer.render(scene, camera);
        frameCount++;
      }

      if (now - fpsTimer >= 1000) {
        setRealFps(frameCount);
        frameCount = 0;
        fpsTimer = now;
      }
    };
    animationFrameId = requestAnimationFrame(renderLoop);

    // Attach non-passive wheel listener directly to container DOM element
    // Resolves: "Unable to preventDefault inside passive event listener invocation"
    const handleNonPassiveWheel = (e: WheelEvent) => {
      e.preventDefault();
      orbitRef.current.radius = Math.max(0.8, Math.min(6.0, orbitRef.current.radius + e.deltaY * 0.002));
      updateCameraPosition();
    };
    container.addEventListener("wheel", handleNonPassiveWheel, { passive: false });

    return () => {
      isDisposed = true;
      cancelAnimationFrame(animationFrameId);
      container.removeEventListener("wheel", handleNonPassiveWheel);
      resizeObserver.disconnect();
      if (renderer.domElement && container.contains(renderer.domElement)) {
        container.removeChild(renderer.domElement);
      }
      renderer.dispose();
      rendererRef.current = null;
      geomMeshesRef.current.clear();
    };
  }, [updateCameraPosition, qualityFps, isTabVisible]);

  // Update geom poses continuously from MuJoCo physics telemetry
  useEffect(() => {
    if (!telemetry || !modelLoaded) return;

    if (telemetry.geom_poses) {
      for (const [gidStr, pose] of Object.entries(telemetry.geom_poses)) {
        const gid = parseInt(gidStr, 10);
        const mesh = geomMeshesRef.current.get(gid);
        if (mesh && pose.pos && pose.quat) {
          mesh.position.set(pose.pos[0], pose.pos[1], pose.pos[2]);
          // MuJoCo quaternion [w, x, y, z] -> Three.js quaternion [x, y, z, w]
          mesh.quaternion.set(pose.quat[1], pose.quat[2], pose.quat[3], pose.quat[0]);
        }
      }
    }
  }, [telemetry, modelLoaded]);

  // Pointer event handlers for orbit (mouse, trackpad, touch)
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
    orbitRef.current.theta = pointerStartRef.current.theta - dx * 0.008;
    orbitRef.current.phi = pointerStartRef.current.phi - dy * 0.008;
    updateCameraPosition();
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    setIsOrbiting(false);
    (e.target as HTMLElement).releasePointerCapture(e.pointerId);
  };

  const pelvisHeight = telemetry?.torso_pos?.[2] ?? 0.793;
  const isUpright = telemetry?.is_upright ?? true;
  const hasFallen = telemetry?.has_fallen ?? false;

  return (
    <div
      ref={containerRef}
      className="relative w-full h-full min-h-[420px] bg-[#0A0E17] select-none cursor-grab active:cursor-grabbing overflow-hidden touch-none"
      style={{ touchAction: "none", overscrollBehavior: "none" }}
      onPointerDown={handlePointerDown}
      onPointerMove={handlePointerMove}
      onPointerUp={handlePointerUp}
      data-testid="g1-three-viewport"
    >
      {/* Honest Mode Banner (User Non-Negotiable Contract) */}
      <div className="absolute top-3 left-3 flex flex-col gap-1.5 z-10 pointer-events-none">
        <div className="flex items-center gap-2 px-3 py-1.5 rounded bg-black/80 backdrop-blur border border-amber-500/40 text-amber-300 shadow-lg">
          <ShieldAlert className="w-4 h-4 text-amber-400" />
          <span className="font-mono text-xs font-bold tracking-wide" data-testid="viewport-overlay-banner">
            VIEWPORT: PD hold, no policy yet
          </span>
        </div>

        <div className="flex items-center gap-2 px-2.5 py-1 rounded bg-black/60 backdrop-blur border border-slate-700/50 text-[11px] font-mono text-slate-300">
          <span>PELVIS Z:</span>
          <span
            className={`font-bold ${
              hasFallen ? "text-red-400 font-extrabold animate-pulse" : isUpright ? "text-emerald-400" : "text-amber-400"
            }`}
          >
            {pelvisHeight.toFixed(3)} m
          </span>
          <span className="text-slate-400 text-[10px]">(TARGET: 0.79 m)</span>
        </div>

        {hasFallen && (
          <div className="flex items-center gap-2 px-2.5 py-1 rounded bg-red-950/80 backdrop-blur border border-red-500/80 text-red-300 text-xs font-mono font-bold animate-pulse">
            <AlertTriangle className="w-4 h-4 text-red-400" />
            <span>FALL DETECTED — COLLAPSED (Z &lt; 0.45 m)</span>
          </div>
        )}
      </div>

      {/* Viewport HUD Controls */}
      <div className="absolute top-3 right-3 flex items-center gap-2 z-10">
        <div className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-black/70 backdrop-blur border border-slate-800 text-slate-300 font-mono text-xs">
          <Sparkles className="w-3.5 h-3.5 text-cyan-400" />
          <span>{realFps} FPS</span>
        </div>

        <select
          value={qualityFps}
          onChange={(e) => onQualityChange(Number(e.target.value))}
          className="bg-black/80 text-slate-300 border border-slate-700/60 rounded px-2 py-1 text-xs font-mono focus:outline-none focus:border-cyan-500"
          aria-label="Viewport Render Quality"
        >
          <option value={20}>20 FPS (Smooth)</option>
          <option value={10}>10 FPS (Low CPU)</option>
          <option value={0}>PAUSED</option>
        </select>
      </div>

      {/* Loading Indicator */}
      {!modelLoaded && (
        <div className="absolute inset-0 flex flex-col items-center justify-center bg-black/60 backdrop-blur z-20">
          <div className="w-8 h-8 border-2 border-cyan-400 border-t-transparent rounded-full animate-spin mb-3" />
          <span className="font-mono text-xs text-cyan-300 tracking-wide">{loadProgress}</span>
        </div>
      )}

      {/* Bottom Camera Hint */}
      <div className="absolute bottom-3 left-3 text-[11px] font-mono text-slate-400 bg-black/60 backdrop-blur px-2.5 py-1 rounded border border-slate-800/80 pointer-events-none">
        DRAG TO ORBIT • WHEEL / PINCH TO ZOOM
      </div>
    </div>
  );
};
