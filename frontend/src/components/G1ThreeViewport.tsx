import React, { useEffect, useRef, useState, useCallback } from "react";
import * as THREE from "three";
import { STLLoader } from "three/examples/jsm/loaders/STLLoader.js";
import { ShieldAlert, Sparkles, AlertTriangle } from "lucide-react";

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
}

interface GeomSpec {
  mesh_name: string;
  file: string;
  pos: [number, number, number];
  quat: [number, number, number, number]; // [w, x, y, z]
  rgba?: [number, number, number, number];
}

interface BodySpec {
  id: number;
  name: string;
  geoms: GeomSpec[];
  init_pos: [number, number, number];
  init_quat: [number, number, number, number];
}

interface G1ModelSpec {
  model_name: string;
  license: string;
  attribution: string;
  bodies: BodySpec[];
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
  const bodyGroupsRef = useRef<{ [name: string]: THREE.Group }>({});

  const [realFps, setRealFps] = useState<number>(0);
  const [isOrbiting, setIsOrbiting] = useState<boolean>(false);
  const [modelLoaded, setModelLoaded] = useState<boolean>(false);
  const [loadProgress, setLoadProgress] = useState<string>("Loading meshes...");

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
    const ambient = new THREE.AmbientLight(0xffffff, 0.75);
    scene.add(ambient);

    const dirLight = new THREE.DirectionalLight(0xe0f2fe, 1.4);
    dirLight.position.set(2, 4, 3);
    dirLight.castShadow = true;
    dirLight.shadow.mapSize.width = 1024;
    dirLight.shadow.mapSize.height = 1024;
    scene.add(dirLight);

    const fillLight = new THREE.DirectionalLight(0x0284c7, 0.5);
    fillLight.position.set(-2, 2, -2);
    scene.add(fillLight);

    // Robot Root Group with Z-up coordinate alignment (MuJoCo frame to Three.js)
    const robotRoot = new THREE.Group();
    robotRoot.rotation.x = -Math.PI / 2;
    robotRootRef.current = robotRoot;
    scene.add(robotRoot);

    // Load authentic Unitree G1 Menagerie model spec and STL meshes
    const stlLoader = new STLLoader();
    const geometryCache = new Map<string, THREE.BufferGeometry>();

    // Shared realistic materials
    const darkLinkMat = new THREE.MeshStandardMaterial({
      color: 0x242d3d,
      roughness: 0.45,
      metalness: 0.75,
    });
    const slateLinkMat = new THREE.MeshStandardMaterial({
      color: 0x3b4a63,
      roughness: 0.4,
      metalness: 0.65,
    });
    const cyanAccentMat = new THREE.MeshStandardMaterial({
      color: 0x00d8f6,
      roughness: 0.25,
      metalness: 0.5,
    });

    let isDisposed = false;

    fetch("/models/g1/g1_spec.json")
      .then((res) => res.json())
      .then(async (spec: G1ModelSpec) => {
        if (isDisposed) return;
        const groups: { [name: string]: THREE.Group } = {};

        let loadedCount = 0;
        const totalGeoms = spec.bodies.reduce((acc, b) => acc + b.geoms.length, 0);

        for (const body of spec.bodies) {
          const bodyGroup = new THREE.Group();
          bodyGroup.name = body.name;

          // Set initial MuJoCo resting pose
          if (body.init_pos) {
            bodyGroup.position.set(body.init_pos[0], body.init_pos[1], body.init_pos[2]);
          }
          if (body.init_quat) {
            bodyGroup.quaternion.set(
              body.init_quat[1],
              body.init_quat[2],
              body.init_quat[3],
              body.init_quat[0]
            );
          }

          robotRoot.add(bodyGroup);
          groups[body.name] = bodyGroup;

          // Attach all visual geoms for this body
          for (const geom of body.geoms) {
            let geometry = geometryCache.get(geom.file);
            if (!geometry) {
              try {
                geometry = await stlLoader.loadAsync(`/models/g1/${geom.file}`);
                geometry.computeVertexNormals();
                geometryCache.set(geom.file, geometry);
              } catch (loadErr) {
                console.warn(`Could not load STL mesh ${geom.file}:`, loadErr);
                continue;
              }
            }

            if (isDisposed) return;

            // Pick visual material based on body link role
            let mat = darkLinkMat;
            const nameLower = body.name.toLowerCase();
            if (nameLower.includes("ankle") || nameLower.includes("hand") || nameLower.includes("logo")) {
              mat = cyanAccentMat;
            } else if (nameLower.includes("torso") || nameLower.includes("head") || nameLower.includes("knee")) {
              mat = slateLinkMat;
            }

            const mesh = new THREE.Mesh(geometry, mat);
            mesh.position.set(geom.pos[0], geom.pos[1], geom.pos[2]);
            mesh.quaternion.set(geom.quat[1], geom.quat[2], geom.quat[3], geom.quat[0]);
            mesh.castShadow = true;
            mesh.receiveShadow = true;
            bodyGroup.add(mesh);

            loadedCount++;
            setLoadProgress(`Loading genuine G1 meshes: ${loadedCount} / ${totalGeoms}`);
          }
        }

        bodyGroupsRef.current = groups;
        setModelLoaded(true);
      })
      .catch((err) => {
        console.error("Failed to load G1 model spec:", err);
        setLoadProgress("Failed loading meshes (check public/models/g1)");
      });

    // Render loop with client FPS tracking
    let frameCount = 0;
    let lastTime = performance.now();
    let animId: number;

    const render = (time: number) => {
      animId = requestAnimationFrame(render);
      if (isTabVisible && rendererRef.current && sceneRef.current && cameraRef.current) {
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
      isDisposed = true;
      cancelAnimationFrame(animId);
      window.removeEventListener("resize", handleResize);
      if (renderer.domElement.parentElement) {
        renderer.domElement.parentElement.removeChild(renderer.domElement);
      }
      renderer.dispose();
    };
  }, [updateCameraPosition, isTabVisible]);

  // Update real robot link poses directly from MuJoCo physics (data.xpos / data.xquat)
  useEffect(() => {
    if (!telemetry || !modelLoaded) return;

    if (telemetry.body_poses) {
      const groups = bodyGroupsRef.current;
      for (const [bodyName, pose] of Object.entries(telemetry.body_poses)) {
        const grp = groups[bodyName];
        if (grp && pose.pos && pose.quat) {
          grp.position.set(pose.pos[0], pose.pos[1], pose.pos[2]);
          // MuJoCo quaternion order is [w, x, y, z], Three.js expects (x, y, z, w)
          grp.quaternion.set(pose.quat[1], pose.quat[2], pose.quat[3], pose.quat[0]);
        }
      }
    }
  }, [telemetry, modelLoaded]);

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
    orbitRef.current.theta = pointerStartRef.current.theta - dx * 0.008;
    orbitRef.current.phi = pointerStartRef.current.phi - dy * 0.008;
    updateCameraPosition();
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    setIsOrbiting(false);
    (e.target as HTMLElement).releasePointerCapture(e.pointerId);
  };

  const handleWheel = (e: React.WheelEvent<HTMLDivElement>) => {
    e.preventDefault();
    orbitRef.current.radius = Math.max(0.8, Math.min(6.0, orbitRef.current.radius + e.deltaY * 0.002));
    updateCameraPosition();
  };

  const pelvisHeight = telemetry?.torso_pos?.[2] ?? 0.793;
  const isUpright = telemetry?.is_upright ?? true;
  const hasFallen = telemetry?.has_fallen ?? false;

  return (
    <div
      ref={containerRef}
      className="relative w-full h-full min-h-[420px] bg-[#0A0E17] select-none cursor-grab active:cursor-grabbing overflow-hidden"
      onPointerDown={handlePointerDown}
      onPointerMove={handlePointerMove}
      onPointerUp={handlePointerUp}
      onWheel={handleWheel}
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
          <span className="text-slate-500">(TARGET: 0.793 m)</span>
        </div>

        {hasFallen && (
          <div className="flex items-center gap-2 px-3 py-1 rounded bg-red-950/90 border border-red-500 text-red-200 text-xs font-mono font-bold animate-pulse">
            <AlertTriangle className="w-4 h-4 text-red-400" />
            <span>FALL DETECTED — RECOVERY PENDING</span>
          </div>
        )}
      </div>

      {/* Top Right: Status & FPS */}
      <div className="absolute top-3 right-3 flex items-center gap-2 z-10">
        <div className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-black/70 backdrop-blur border border-cyan-500/30 text-cyan-300 text-xs font-mono">
          <Sparkles className="w-3.5 h-3.5 text-cyan-400" />
          <span>REAL MENAGERIE 3D</span>
        </div>
        <div className="px-2.5 py-1 rounded bg-black/70 backdrop-blur border border-slate-700 text-slate-300 text-xs font-mono">
          FPS: <span className="font-bold text-cyan-400">{realFps}</span>
        </div>
      </div>

      {/* Loading overlay if meshes are loading */}
      {!modelLoaded && (
        <div className="absolute inset-0 flex flex-col items-center justify-center bg-black/75 backdrop-blur z-20 pointer-events-none">
          <div className="w-8 h-8 border-2 border-cyan-400 border-t-transparent rounded-full animate-spin mb-3" />
          <span className="font-mono text-xs text-cyan-300">{loadProgress}</span>
          <span className="font-mono text-[10px] text-slate-500 mt-1">DeepMind MuJoCo Menagerie (BSD-3)</span>
        </div>
      )}

      {/* Bottom Center: Controls Hint */}
      <div className="absolute bottom-3 left-1/2 -translate-x-1/2 px-3 py-1 rounded-full bg-black/60 backdrop-blur border border-slate-800 text-[10px] font-mono text-slate-400 pointer-events-none">
        Drag to rotate • Scroll to zoom • Genuine Menagerie G1 Meshes (BSD-3)
      </div>

      {/* Quality FPS control bar */}
      <div className="absolute bottom-3 right-3 flex items-center gap-1 bg-black/70 backdrop-blur p-1 rounded border border-slate-800 z-10">
        <button
          onClick={() => onQualityChange(0)}
          className={`px-2 py-0.5 rounded text-[10px] font-mono transition-colors ${
            qualityFps === 0 ? "bg-red-500/20 text-red-300 border border-red-500/40" : "text-slate-400 hover:text-slate-200"
          }`}
          title="Pause stream"
        >
          PAUSE
        </button>
        <button
          onClick={() => onQualityChange(10)}
          className={`px-2 py-0.5 rounded text-[10px] font-mono transition-colors ${
            qualityFps === 10 ? "bg-cyan-500/20 text-cyan-300 border border-cyan-500/40" : "text-slate-400 hover:text-slate-200"
          }`}
        >
          10 FPS
        </button>
        <button
          onClick={() => onQualityChange(20)}
          className={`px-2 py-0.5 rounded text-[10px] font-mono transition-colors ${
            qualityFps === 20 ? "bg-cyan-500/20 text-cyan-300 border border-cyan-500/40" : "text-slate-400 hover:text-slate-200"
          }`}
        >
          20 FPS
        </button>
      </div>
    </div>
  );
};
