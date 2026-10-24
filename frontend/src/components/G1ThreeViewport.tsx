import React, { useEffect, useRef, useState, useCallback } from "react";
import * as THREE from "three";
import {
  ShieldAlert,
  Sparkles,
  AlertTriangle,
  Compass,
  Grid,
  Layers,
  Crosshair,
  Footprints,
  Camera,
  Play,
  Pause,
  RotateCcw,
  Eye,
  Maximize2,
  MapPin,
} from "lucide-react";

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
  init_quat: [number, number, number, number];
}

interface CompiledG1ModelSpec {
  model_name: string;
  description: string;
  license: string;
  total_visual_geoms: number;
  total_bin_bytes: number;
  geoms: CompiledGeomSpec[];
}

interface FallFrameSnapshot {
  step: number;
  time_s: number;
  torso_pos: [number, number, number];
  torso_euler_deg: [number, number, number];
  geom_poses: Record<number, { pos: [number, number, number]; quat: [number, number, number, number] }>;
}

interface G1ThreeViewportProps {
  telemetry: G1Telemetry | null;
  qualityFps: number;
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
  const pipContainerRef = useRef<HTMLCanvasElement | null>(null);
  const rendererRef = useRef<THREE.WebGLRenderer | null>(null);
  const pipRendererRef = useRef<THREE.WebGLRenderer | null>(null);
  const sceneRef = useRef<THREE.Scene | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const headCameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const robotRootRef = useRef<THREE.Group | null>(null);
  const geomMeshesRef = useRef<Map<number, THREE.Mesh>>(new Map());

  // Overlay Three.js object references
  const axesGroupRef = useRef<THREE.Group | null>(null);
  const gridHelperRef = useRef<THREE.GridHelper | null>(null);
  const planesGroupRef = useRef<THREE.Group | null>(null);
  const comMarkerRef = useRef<THREE.Group | null>(null);
  const supportPolyRef = useRef<THREE.LineLoop | null>(null);
  const leftContactRef = useRef<THREE.Mesh | null>(null);
  const rightContactRef = useRef<THREE.Mesh | null>(null);
  const fallPinRef = useRef<THREE.Group | null>(null);

  // UI state toggles (Viewer v2)
  const [realFps, setRealFps] = useState<number>(0);
  const [isOrbiting, setIsOrbiting] = useState<boolean>(false);
  const [modelLoaded, setModelLoaded] = useState<boolean>(false);
  const [loadProgress, setLoadProgress] = useState<string>("Loading compiled robot meshes...");

  const [showAxes, setShowAxes] = useState<boolean>(true);
  const [showGrid, setShowGrid] = useState<boolean>(true);
  const [showPlanes, setShowPlanes] = useState<boolean>(false);
  const [showCoM, setShowCoM] = useState<boolean>(true);
  const [showContacts, setShowContacts] = useState<boolean>(true);
  const [showFallPin, setShowFallPin] = useState<boolean>(true);
  const [showHeadPip, setShowHeadPip] = useState<boolean>(true);
  const [followPelvis, setFollowPelvis] = useState<boolean>(false);
  const [gridMode, setGridMode] = useState<boolean>(false);

  // Fall Recording & Replay State
  const fallBufferRef = useRef<FallFrameSnapshot[]>([]);
  const [recordedFall, setRecordedFall] = useState<FallFrameSnapshot[] | null>(null);
  const [isReplaying, setIsReplaying] = useState<boolean>(false);
  const [replayFrameIdx, setReplayFrameIdx] = useState<number>(0);
  const [replaySpeed, setReplaySpeed] = useState<number>(0.5); // 0.25x, 0.5x, 1x
  const [replayPlaying, setReplayPlaying] = useState<boolean>(false);
  const [lastFallLocation, setLastFallLocation] = useState<[number, number, number] | null>(null);

  // Orbit camera parameters
  const orbitRef = useRef({ theta: Math.PI / 4, phi: Math.PI / 3, radius: 2.3, lookAt: new THREE.Vector3(0, 0.75, 0) });
  const pointerStartRef = useRef({ x: 0, y: 0, theta: 0, phi: 0, isRightClick: false });

  const updateCameraPosition = useCallback(() => {
    if (!cameraRef.current) return;
    const { theta, phi, radius, lookAt } = orbitRef.current;
    const clampedPhi = Math.max(0.05, Math.min(Math.PI / 2 - 0.02, phi));
    const x = lookAt.x + radius * Math.sin(clampedPhi) * Math.cos(theta);
    const y = lookAt.y + radius * Math.cos(clampedPhi);
    const z = lookAt.z + radius * Math.sin(clampedPhi) * Math.sin(theta);
    cameraRef.current.position.set(x, y, z);
    cameraRef.current.lookAt(lookAt);
  }, []);

  // Camera Presets
  const setCameraPreset = useCallback((preset: "front" | "back" | "left" | "right" | "top" | "iso" | "reset") => {
    const o = orbitRef.current;
    if (preset === "reset" || preset === "iso") {
      o.theta = Math.PI / 4;
      o.phi = Math.PI / 3;
      o.radius = 2.3;
      o.lookAt.set(0, 0.75, 0);
    } else if (preset === "front") {
      o.theta = Math.PI / 2;
      o.phi = Math.PI / 2.2;
    } else if (preset === "back") {
      o.theta = -Math.PI / 2;
      o.phi = Math.PI / 2.2;
    } else if (preset === "left") {
      o.theta = Math.PI;
      o.phi = Math.PI / 2.2;
    } else if (preset === "right") {
      o.theta = 0;
      o.phi = Math.PI / 2.2;
    } else if (preset === "top") {
      o.theta = 0;
      o.phi = 0.05;
      o.radius = 3.0;
    }
    updateCameraPosition();
  }, [updateCameraPosition]);

  // Expose dev-only debug hook for scene-graph transform verification
  useEffect(() => {
    if (typeof window === "undefined") return;

    (window as any).__G1_SCENE_DEBUG = () => {
      const getGeomWorldPos = (id: number): [number, number, number] => {
        const mesh = geomMeshesRef.current.get(id);
        if (!mesh) return [0, 0, 0];
        const v = new THREE.Vector3();
        mesh.getWorldPosition(v);
        return [v.x, v.y, v.z];
      };

      const threeToMujoco = (p: [number, number, number]): [number, number, number] => {
        return [Number(p[0].toFixed(3)), Number((-p[2]).toFixed(3)), Number(p[1].toFixed(3))];
      };

      const p_three = getGeomWorldPos(1);
      const t_three = getGeomWorldPos(36);
      const h_three = getGeomWorldPos(40);
      const lh_three = getGeomWorldPos(56);
      const rh_three = getGeomWorldPos(71);
      const lf_three = getGeomWorldPos(14);
      const rf_three = getGeomWorldPos(29);

      const box = new THREE.Box3();
      geomMeshesRef.current.forEach((m) => box.expandByObject(m));
      const size = new THREE.Vector3();
      box.getSize(size);

      return {
        mujoco_world: {
          pelvis: threeToMujoco(p_three),
          torso: threeToMujoco(t_three),
          head: threeToMujoco(h_three),
          left_hand: threeToMujoco(lh_three),
          right_hand: threeToMujoco(rh_three),
          left_foot: threeToMujoco(lf_three),
          right_foot: threeToMujoco(rf_three),
        },
        bounding_box: {
          height_m: Number(size.y.toFixed(3)),
          width_m: Number(size.z.toFixed(3)),
          depth_m: Number(size.x.toFixed(3)),
        },
      };
    };

    (window as any).__SET_MATCHED_CAMERA = () => {
      if (!cameraRef.current) return;
      cameraRef.current.position.set(1.67268, 1.39173, 1.3665);
      cameraRef.current.lookAt(0, 0.6, 0);
      cameraRef.current.updateProjectionMatrix();
    };

    return () => {
      delete (window as any).__G1_SCENE_DEBUG;
      delete (window as any).__SET_MATCHED_CAMERA;
    };
  }, []);

  // Expose dev-only viewer state debug hook for automated acceptance tests
  useEffect(() => {
    if (typeof window === "undefined") return;

    (window as any).__G1_VIEWER_DEBUG = () => {
      const camPos = cameraRef.current
        ? [
            Number(cameraRef.current.position.x.toFixed(3)),
            Number(cameraRef.current.position.y.toFixed(3)),
            Number(cameraRef.current.position.z.toFixed(3)),
          ]
        : [0, 0, 0];
      return {
        camera: {
          position: camPos,
          theta: Number(orbitRef.current.theta.toFixed(3)),
          phi: Number(orbitRef.current.phi.toFixed(3)),
          radius: Number(orbitRef.current.radius.toFixed(3)),
          lookAt: [
            Number(orbitRef.current.lookAt.x.toFixed(3)),
            Number(orbitRef.current.lookAt.y.toFixed(3)),
            Number(orbitRef.current.lookAt.z.toFixed(3)),
          ],
        },
        overlays: {
          axes: showAxes,
          grid: showGrid,
          planes: showPlanes,
          com: showCoM,
          contacts: showContacts,
          fallPin: showFallPin,
          headPip: showHeadPip,
          gridMode: gridMode,
          followPelvis: followPelvis,
        },
        replay: {
          isReplaying,
          replayFrameIdx,
          replaySpeed,
          replayPlaying,
          recordedCount: recordedFall?.length ?? 0,
        },
        lastFallLocation,
      };
    };

    return () => {
      delete (window as any).__G1_VIEWER_DEBUG;
    };
  }, [
    showAxes,
    showGrid,
    showPlanes,
    showCoM,
    showContacts,
    showFallPin,
    showHeadPip,
    gridMode,
    followPelvis,
    isReplaying,
    replayFrameIdx,
    replaySpeed,
    replayPlaying,
    recordedFall,
    lastFallLocation,
  ]);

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

    // Head camera for PiP egocentric view
    const headCam = new THREE.PerspectiveCamera(65, 160 / 120, 0.05, 20);
    headCameraRef.current = headCam;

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

    // Grid Floor with major (1m) and minor (0.2m) lines
    const grid = new THREE.GridHelper(8, 40, 0x06b6d4, 0x1e293b);
    grid.position.y = 0;
    scene.add(grid);
    gridHelperRef.current = grid;

    // Floor plane
    const floorGeo = new THREE.PlaneGeometry(12, 12);
    const floorMat = new THREE.MeshStandardMaterial({
      color: 0x070b12,
      roughness: 0.9,
      metalness: 0.1,
    });
    const floor = new THREE.Mesh(floorGeo, floorMat);
    floor.rotation.x = -Math.PI / 2;
    floor.receiveShadow = true;
    scene.add(floor);

    // 1. World Axes Gizmo (X=red, Y=green, Z=blue) with high visibility
    const axesGroup = new THREE.Group();
    const createAxisArrow = (dir: THREE.Vector3, color: number, len: number = 0.8) => {
      const arrow = new THREE.ArrowHelper(dir, new THREE.Vector3(0, 0.005, 0), len, color, 0.1, 0.04);
      return arrow;
    };
    axesGroup.add(createAxisArrow(new THREE.Vector3(1, 0, 0), 0xef4444)); // X = Red
    axesGroup.add(createAxisArrow(new THREE.Vector3(0, 1, 0), 0x22c55e)); // Y = Green (Z in MuJoCo)
    axesGroup.add(createAxisArrow(new THREE.Vector3(0, 0, 1), 0x3b82f6)); // Z = Blue
    scene.add(axesGroup);
    axesGroupRef.current = axesGroup;

    // 2. Reference Planes (Sagittal & Frontal wireframe grids)
    const planesGroup = new THREE.Group();
    const sagittalGrid = new THREE.GridHelper(4, 20, 0x0284c7, 0x0f172a);
    sagittalGrid.rotation.z = Math.PI / 2;
    sagittalGrid.position.y = 1.0;
    planesGroup.add(sagittalGrid);

    const frontalGrid = new THREE.GridHelper(4, 20, 0x6366f1, 0x0f172a);
    frontalGrid.rotation.x = Math.PI / 2;
    frontalGrid.position.y = 1.0;
    planesGroup.add(frontalGrid);
    planesGroup.visible = false;
    scene.add(planesGroup);
    planesGroupRef.current = planesGroup;

    // 3. Center of Mass (CoM) Marker & Plumb Line
    const comGroup = new THREE.Group();
    const comSphere = new THREE.Mesh(
      new THREE.SphereGeometry(0.04, 16, 16),
      new THREE.MeshBasicMaterial({ color: 0xf59e0b, wireframe: false })
    );
    const comPlumbLineGeo = new THREE.BufferGeometry().setFromPoints([
      new THREE.Vector3(0, 0, 0),
      new THREE.Vector3(0, -0.8, 0),
    ]);
    const comPlumbLine = new THREE.Line(
      comPlumbLineGeo,
      new THREE.LineDashedMaterial({ color: 0xf59e0b, dashSize: 0.03, gapSize: 0.02 })
    );
    comPlumbLine.computeLineDistances();
    const comShadow = new THREE.Mesh(
      new THREE.RingGeometry(0.02, 0.05, 16),
      new THREE.MeshBasicMaterial({ color: 0xf59e0b, side: THREE.DoubleSide })
    );
    comShadow.rotation.x = -Math.PI / 2;
    comShadow.position.y = 0.002;

    comGroup.add(comSphere);
    comGroup.add(comPlumbLine);
    comGroup.add(comShadow);
    comGroup.position.set(0, 0.75, 0);
    scene.add(comGroup);
    comMarkerRef.current = comGroup;

    // 4. Dynamic Support Polygon Outline
    const polyGeo = new THREE.BufferGeometry().setFromPoints([
      new THREE.Vector3(-0.15, 0.003, -0.1),
      new THREE.Vector3(0.15, 0.003, -0.1),
      new THREE.Vector3(0.15, 0.003, 0.1),
      new THREE.Vector3(-0.15, 0.003, 0.1),
    ]);
    const polyMat = new THREE.LineBasicMaterial({ color: 0x10b981, linewidth: 2 });
    const supportPoly = new THREE.LineLoop(polyGeo, polyMat);
    scene.add(supportPoly);
    supportPolyRef.current = supportPoly;

    // 5. Foot Contact Point Indicators
    const contactGeo = new THREE.CylinderGeometry(0.05, 0.05, 0.01, 16);
    const contactMatL = new THREE.MeshBasicMaterial({ color: 0x10b981 });
    const contactMatR = new THREE.MeshBasicMaterial({ color: 0x10b981 });
    const leftContact = new THREE.Mesh(contactGeo, contactMatL);
    const rightContact = new THREE.Mesh(contactGeo, contactMatR);
    leftContact.position.set(0.12, 0.005, 0);
    rightContact.position.set(-0.12, 0.005, 0);
    scene.add(leftContact);
    scene.add(rightContact);
    leftContactRef.current = leftContact;
    rightContactRef.current = rightContact;

    // 6. 3D Fall Marker Pin
    const fallPinGroup = new THREE.Group();
    const pinDiamond = new THREE.Mesh(
      new THREE.OctahedronGeometry(0.08, 0),
      new THREE.MeshStandardMaterial({ color: 0xef4444, emissive: 0xb91c1c, roughness: 0.2 })
    );
    pinDiamond.position.y = 0.5;
    const pinPole = new THREE.Mesh(
      new THREE.CylinderGeometry(0.008, 0.008, 0.5, 8),
      new THREE.MeshBasicMaterial({ color: 0xef4444 })
    );
    pinPole.position.y = 0.25;
    const pinRing = new THREE.Mesh(
      new THREE.RingGeometry(0.1, 0.15, 24),
      new THREE.MeshBasicMaterial({ color: 0xef4444, side: THREE.DoubleSide })
    );
    pinRing.rotation.x = -Math.PI / 2;
    pinRing.position.y = 0.005;

    fallPinGroup.add(pinDiamond);
    fallPinGroup.add(pinPole);
    fallPinGroup.add(pinRing);
    fallPinGroup.visible = false;
    scene.add(fallPinGroup);
    fallPinRef.current = fallPinGroup;

    // Lighting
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

    // Robot Root Group with Z-up coordinate alignment (MuJoCo to Three.js)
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

          mesh.position.set(geom.init_pos[0], geom.init_pos[1], geom.init_pos[2]);
          mesh.quaternion.set(geom.init_quat[1], geom.init_quat[2], geom.init_quat[3], geom.init_quat[0]);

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

        // Render main camera
        renderer.render(scene, camera);

        // Render egocentric head camera PiP if canvas present
        if (pipContainerRef.current && headCameraRef.current && showHeadPip) {
          if (!pipRendererRef.current) {
            pipRendererRef.current = new THREE.WebGLRenderer({
              canvas: pipContainerRef.current,
              antialias: false,
            });
            pipRendererRef.current.setSize(160, 120);
          }
          pipRendererRef.current.render(scene, headCameraRef.current);
        }

        frameCount++;
      }

      if (now - fpsTimer >= 1000) {
        setRealFps(frameCount);
        frameCount = 0;
        fpsTimer = now;
      }
    };
    animationFrameId = requestAnimationFrame(renderLoop);

    // Attach non-passive wheel listener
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
      if (pipRendererRef.current) {
        pipRendererRef.current.dispose();
        pipRendererRef.current = null;
      }
      geomMeshesRef.current.clear();
    };
  }, [updateCameraPosition, qualityFps, isTabVisible, showHeadPip]);

  // Sync Overlay Visibility
  useEffect(() => {
    if (axesGroupRef.current) axesGroupRef.current.visible = showAxes;
    if (gridHelperRef.current) gridHelperRef.current.visible = showGrid;
    if (planesGroupRef.current) planesGroupRef.current.visible = showPlanes;
    if (comMarkerRef.current) comMarkerRef.current.visible = showCoM;
    if (supportPolyRef.current) supportPolyRef.current.visible = showCoM;
    if (leftContactRef.current) leftContactRef.current.visible = showContacts;
    if (rightContactRef.current) rightContactRef.current.visible = showContacts;
    if (fallPinRef.current) fallPinRef.current.visible = showFallPin && !!lastFallLocation;
  }, [showAxes, showGrid, showPlanes, showCoM, showContacts, showFallPin, lastFallLocation]);

  // Update telemetry & record frames into rolling fall buffer
  useEffect(() => {
    if (!telemetry || !modelLoaded || isReplaying) return;

    if (telemetry.geom_poses) {
      const currentPoses: Record<number, { pos: [number, number, number]; quat: [number, number, number, number] }> = {};

      for (const [gidStr, pose] of Object.entries(telemetry.geom_poses)) {
        const gid = parseInt(gidStr, 10);
        const mesh = geomMeshesRef.current.get(gid);
        if (mesh && pose.pos && pose.quat) {
          mesh.position.set(pose.pos[0], pose.pos[1], pose.pos[2]);
          mesh.quaternion.set(pose.quat[1], pose.quat[2], pose.quat[3], pose.quat[0]);
          currentPoses[gid] = { pos: [...pose.pos], quat: [...pose.quat] };
        }
      }

      // Record to rolling buffer (max 150 frames = 3 seconds at 50 Hz)
      const snapshot: FallFrameSnapshot = {
        step: telemetry.step_count || 0,
        time_s: telemetry.sim_time_s || 0,
        torso_pos: (telemetry.torso_pos as [number, number, number]) || [0, 0, 0.79],
        torso_euler_deg: (telemetry.torso_euler_deg as [number, number, number]) || [0, 0, 0],
        geom_poses: currentPoses,
      };

      fallBufferRef.current.push(snapshot);
      if (fallBufferRef.current.length > 150) {
        fallBufferRef.current.shift();
      }

      // Update Center of Mass & Plumb Line position
      if (comMarkerRef.current && telemetry.torso_pos) {
        const tx = telemetry.torso_pos[0];
        const ty = telemetry.torso_pos[1];
        const tz = telemetry.torso_pos[2];
        // Convert to Three.js coordinates: (tx, tz, -ty)
        comMarkerRef.current.position.set(tx, tz, -ty);
      }

      // Update Support Polygon & Foot Contact Indicators
      const lfMesh = geomMeshesRef.current.get(14);
      const rfMesh = geomMeshesRef.current.get(29);
      if (lfMesh && rfMesh) {
        const lfPos = new THREE.Vector3();
        const rfPos = new THREE.Vector3();
        lfMesh.getWorldPosition(lfPos);
        rfMesh.getWorldPosition(rfPos);

        if (leftContactRef.current) {
          leftContactRef.current.position.set(lfPos.x, 0.005, lfPos.z);
          (leftContactRef.current.material as THREE.MeshBasicMaterial).color.setHex(lfPos.y < 0.035 ? 0x10b981 : 0x64748b);
        }
        if (rightContactRef.current) {
          rightContactRef.current.position.set(rfPos.x, 0.005, rfPos.z);
          (rightContactRef.current.material as THREE.MeshBasicMaterial).color.setHex(rfPos.y < 0.035 ? 0x10b981 : 0x64748b);
        }

        if (supportPolyRef.current) {
          const positions = new Float32Array([
            lfPos.x + 0.06, 0.004, lfPos.z - 0.1,
            rfPos.x - 0.06, 0.004, rfPos.z - 0.1,
            rfPos.x - 0.06, 0.004, rfPos.z + 0.1,
            lfPos.x + 0.06, 0.004, lfPos.z + 0.1,
          ]);
          supportPolyRef.current.geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
          supportPolyRef.current.geometry.computeVertexNormals();
        }
      }

      // Follow Pelvis camera tracking
      if (followPelvis && telemetry.torso_pos) {
        orbitRef.current.lookAt.set(telemetry.torso_pos[0], telemetry.torso_pos[2], -telemetry.torso_pos[1]);
        updateCameraPosition();
      }

      // Update Egocentric Head Camera
      const headMesh = geomMeshesRef.current.get(40);
      if (headMesh && headCameraRef.current) {
        const headPos = new THREE.Vector3();
        const headQuat = new THREE.Quaternion();
        headMesh.getWorldPosition(headPos);
        headMesh.getWorldQuaternion(headQuat);
        headCameraRef.current.position.copy(headPos);
        headCameraRef.current.quaternion.copy(headQuat);
      }

      // Fall Detection Trigger
      if (telemetry.has_fallen && !lastFallLocation && telemetry.torso_pos) {
        const fallX = telemetry.torso_pos[0];
        const fallY = telemetry.torso_pos[2];
        const fallZ = -telemetry.torso_pos[1];
        setLastFallLocation([fallX, fallY, fallZ]);

        if (fallPinRef.current) {
          fallPinRef.current.position.set(fallX, 0, fallZ);
          fallPinRef.current.visible = true;
        }

        // Snapshot recorded buffer for one-click replay
        setRecordedFall([...fallBufferRef.current]);
      }
    }
  }, [telemetry, modelLoaded, isReplaying, followPelvis, updateCameraPosition, lastFallLocation]);

  // Replay frame scrub and playback loop
  useEffect(() => {
    if (!isReplaying || !recordedFall || recordedFall.length === 0) return;

    let timeoutId: number;
    if (replayPlaying) {
      const interval = Math.round((1000 / 20) / replaySpeed);
      timeoutId = window.setTimeout(() => {
        setReplayFrameIdx((prev) => {
          if (prev >= recordedFall.length - 1) {
            setReplayPlaying(false);
            return prev;
          }
          return prev + 1;
        });
      }, interval);
    }

    // Apply poses of current replay frame to 3D meshes
    const frame = recordedFall[replayFrameIdx] || recordedFall[0];
    if (frame && frame.geom_poses) {
      for (const [gidStr, pose] of Object.entries(frame.geom_poses)) {
        const gid = parseInt(gidStr, 10);
        const mesh = geomMeshesRef.current.get(gid);
        if (mesh && pose.pos && pose.quat) {
          mesh.position.set(pose.pos[0], pose.pos[1], pose.pos[2]);
          mesh.quaternion.set(pose.quat[1], pose.quat[2], pose.quat[3], pose.quat[0]);
        }
      }
    }

    return () => clearTimeout(timeoutId);
  }, [isReplaying, replayPlaying, replayFrameIdx, recordedFall, replaySpeed]);

  // Pointer event handlers for orbit (mouse left-drag) and pan (mouse right-drag)
  const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    setIsOrbiting(true);
    pointerStartRef.current = {
      x: e.clientX,
      y: e.clientY,
      theta: orbitRef.current.theta,
      phi: orbitRef.current.phi,
      isRightClick: e.button === 2,
    };
    (e.target as HTMLElement).setPointerCapture(e.pointerId);
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!isOrbiting) return;
    const dx = e.clientX - pointerStartRef.current.x;
    const dy = e.clientY - pointerStartRef.current.y;

    if (pointerStartRef.current.isRightClick) {
      // Pan camera lookAt target
      const panSpeed = 0.002 * orbitRef.current.radius;
      orbitRef.current.lookAt.x -= dx * panSpeed * Math.sin(orbitRef.current.theta);
      orbitRef.current.lookAt.z += dx * panSpeed * Math.cos(orbitRef.current.theta);
      orbitRef.current.lookAt.y += dy * panSpeed;
    } else {
      // Orbit angles
      orbitRef.current.theta = pointerStartRef.current.theta - dx * 0.008;
      orbitRef.current.phi = pointerStartRef.current.phi - dy * 0.008;
    }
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
      className={`relative w-full h-full min-h-[460px] bg-[#0A0E17] select-none cursor-grab active:cursor-grabbing overflow-hidden touch-none ${
        gridMode ? "ring-2 ring-cyan-500/50" : ""
      }`}
      style={{ touchAction: "none", overscrollBehavior: "none" }}
      onPointerDown={handlePointerDown}
      onPointerMove={handlePointerMove}
      onPointerUp={handlePointerUp}
      onContextMenu={(e) => e.preventDefault()}
      data-testid="g1-three-viewport"
    >
      {/* 1. Top HUD: Honest Mode Banner, World Coordinates & Camera Presets */}
      <div className="absolute top-3 left-3 flex flex-col gap-1.5 z-10 pointer-events-none">
        <div className="flex items-center gap-2 px-3 py-1.5 rounded bg-black/85 backdrop-blur border border-amber-500/40 text-amber-300 shadow-lg pointer-events-auto">
          <ShieldAlert className="w-4 h-4 text-amber-400" />
          <span className="font-mono text-xs font-bold tracking-wide" data-testid="viewport-overlay-banner">
            {isReplaying ? "REPLAY: Recorded Fall Trajectory" : "VIEWPORT: PD hold, no policy yet"}
          </span>
        </div>

        {/* Real-time World Coordinate Readout */}
        <div className="flex items-center gap-3 px-2.5 py-1 rounded bg-black/75 backdrop-blur border border-slate-700/60 text-[11px] font-mono text-slate-300 pointer-events-auto">
          <span>
            POSE: X:{(telemetry?.torso_pos?.[0] || 0).toFixed(2)} Y:{(telemetry?.torso_pos?.[1] || 0).toFixed(2)} Z:
            <span
              className={`font-bold ml-1 ${
                hasFallen ? "text-red-400 font-extrabold animate-pulse" : isUpright ? "text-emerald-400" : "text-amber-400"
              }`}
            >
              {pelvisHeight.toFixed(3)}m
            </span>
          </span>
          <span className="text-slate-400 text-[10px]">
            (R:{(telemetry?.torso_euler_deg?.[0] || 0).toFixed(1)}° P:{(telemetry?.torso_euler_deg?.[1] || 0).toFixed(1)}° Y:
            {(telemetry?.torso_euler_deg?.[2] || 0).toFixed(1)}°)
          </span>
        </div>

        {/* Camera Presets Toolbar */}
        <div className="flex items-center gap-1 p-1 rounded-lg bg-black/85 backdrop-blur border border-slate-800 pointer-events-auto text-[11px] font-mono shadow-md w-fit">
          <button
            onClick={() => setCameraPreset("front")}
            data-testid="camera-preset-front"
            className="px-2 py-0.5 rounded hover:bg-slate-800 text-slate-300 transition-colors"
          >
            FRONT
          </button>
          <button
            onClick={() => setCameraPreset("left")}
            data-testid="camera-preset-left"
            className="px-2 py-0.5 rounded hover:bg-slate-800 text-slate-300 transition-colors"
          >
            SIDE
          </button>
          <button
            onClick={() => setCameraPreset("top")}
            data-testid="camera-preset-top"
            className="px-2 py-0.5 rounded hover:bg-slate-800 text-slate-300 transition-colors"
          >
            TOP
          </button>
          <button
            onClick={() => setCameraPreset("iso")}
            data-testid="camera-preset-iso"
            className="px-2 py-0.5 rounded hover:bg-slate-800 text-slate-300 transition-colors"
          >
            ISO
          </button>
          <div className="w-[1px] h-3 bg-slate-700 mx-1" />
          <button
            onClick={() => setFollowPelvis(!followPelvis)}
            data-testid="camera-toggle-follow"
            aria-label="Keep camera centered on robot pelvis"
            className={`flex items-center gap-1 px-2 py-0.5 rounded transition-colors ${
              followPelvis ? "bg-cyan-950 border border-cyan-500/50 text-cyan-300" : "hover:bg-slate-800 text-slate-400"
            }`}
            title="Keep camera centered on robot pelvis"
          >
            <Crosshair size={12} />
            FOLLOW
          </button>
          <button
            onClick={() => setCameraPreset("reset")}
            data-testid="camera-preset-reset"
            aria-label="Reset Camera View"
            className="p-1 rounded hover:bg-slate-800 text-slate-400 hover:text-slate-200 transition-colors"
            title="Reset Camera View"
          >
            <RotateCcw size={12} />
          </button>
        </div>

        {hasFallen && !isReplaying && (
          <div className="flex items-center gap-2 px-2.5 py-1 rounded bg-red-950/85 backdrop-blur border border-red-500/80 text-red-300 text-xs font-mono font-bold animate-pulse pointer-events-auto">
            <AlertTriangle className="w-4 h-4 text-red-400" />
            <span>FALL DETECTED — COLLAPSED (Z &lt; 0.45 m)</span>
          </div>
        )}
      </div>

      {/* 3. Overlays & Settings Menu (Top Right) */}
      <div className="absolute top-3 right-3 flex items-center gap-1.5 z-10">
        <div className="flex items-center gap-1 p-1 rounded-lg bg-black/75 backdrop-blur border border-slate-800 text-[11px] font-mono">
          <button
            onClick={() => setShowAxes(!showAxes)}
            data-testid="overlay-toggle-axes"
            aria-label="Toggle 3D World Axes Gizmo"
            className={`p-1.5 rounded transition-colors ${showAxes ? "bg-cyan-950 text-cyan-300" : "text-slate-500 hover:text-slate-300"}`}
            title="Toggle 3D World Axes Gizmo"
          >
            <Compass size={14} />
          </button>
          <button
            onClick={() => setShowGrid(!showGrid)}
            data-testid="overlay-toggle-grid"
            aria-label="Toggle Ground Grid"
            className={`p-1.5 rounded transition-colors ${showGrid ? "bg-cyan-950 text-cyan-300" : "text-slate-500 hover:text-slate-300"}`}
            title="Toggle Ground Grid"
          >
            <Grid size={14} />
          </button>
          <button
            onClick={() => setShowPlanes(!showPlanes)}
            data-testid="overlay-toggle-planes"
            aria-label="Toggle Reference Sagittal & Frontal Planes"
            className={`p-1.5 rounded transition-colors ${showPlanes ? "bg-cyan-950 text-cyan-300" : "text-slate-500 hover:text-slate-300"}`}
            title="Toggle Reference Sagittal & Frontal Planes"
          >
            <Layers size={14} />
          </button>
          <button
            onClick={() => setShowCoM(!showCoM)}
            data-testid="overlay-toggle-com"
            aria-label="Toggle Center of Mass & Support Polygon"
            className={`p-1.5 rounded transition-colors ${showCoM ? "bg-amber-950 text-amber-300" : "text-slate-500 hover:text-slate-300"}`}
            title="Toggle Center of Mass & Support Polygon"
          >
            <Crosshair size={14} />
          </button>
          <button
            onClick={() => setShowContacts(!showContacts)}
            data-testid="overlay-toggle-contacts"
            aria-label="Toggle Foot Ground Contacts"
            className={`p-1.5 rounded transition-colors ${showContacts ? "bg-emerald-950 text-emerald-300" : "text-slate-500 hover:text-slate-300"}`}
            title="Toggle Foot Ground Contacts"
          >
            <Footprints size={14} />
          </button>
          <button
            onClick={() => setShowFallPin(!showFallPin)}
            data-testid="overlay-toggle-fallpin"
            aria-label="Toggle 3D Fall Marker Pin"
            className={`p-1.5 rounded transition-colors ${showFallPin ? "bg-red-950 text-red-300" : "text-slate-500 hover:text-slate-300"}`}
            title="Toggle 3D Fall Marker Pin"
          >
            <MapPin size={14} />
          </button>
          <button
            onClick={() => setShowHeadPip(!showHeadPip)}
            data-testid="overlay-toggle-headpip"
            aria-label="Toggle Egocentric Head Camera Inset"
            className={`p-1.5 rounded transition-colors ${showHeadPip ? "bg-cyan-950 text-cyan-300" : "text-slate-500 hover:text-slate-300"}`}
            title="Toggle Egocentric Head Camera Inset"
          >
            <Camera size={14} />
          </button>
          <button
            onClick={() => setGridMode(!gridMode)}
            data-testid="overlay-toggle-gridmode"
            aria-label="Toggle Multi-Env Grid View"
            className={`p-1.5 rounded transition-colors ${gridMode ? "bg-purple-950 text-purple-300" : "text-slate-500 hover:text-slate-300"}`}
            title="Toggle Multi-Env Grid View"
          >
            <Maximize2 size={14} />
          </button>
        </div>

        <div className="flex items-center gap-1.5 px-2.5 py-1.5 rounded bg-black/75 backdrop-blur border border-slate-800 text-slate-300 font-mono text-xs">
          <Sparkles className="w-3.5 h-3.5 text-cyan-400" />
          <span>{realFps} FPS</span>
        </div>

        <select
          value={qualityFps}
          onChange={(e) => onQualityChange(Number(e.target.value))}
          className="bg-black/85 text-slate-300 border border-slate-700/60 rounded px-2 py-1.5 text-xs font-mono focus:outline-none focus:border-cyan-500"
          aria-label="Viewport Render Quality"
        >
          <option value={20}>20 FPS (Smooth)</option>
          <option value={10}>10 FPS (Low CPU)</option>
          <option value={0}>PAUSED</option>
        </select>
      </div>

      {/* 4. Egocentric Head-Camera Picture-in-Picture (PiP Inset) */}
      {showHeadPip && (
        <div
          data-testid="head-camera-pip-container"
          className="absolute top-16 right-3 w-40 h-30 rounded-lg border border-cyan-500/50 bg-black/90 shadow-2xl overflow-hidden z-10 flex flex-col pointer-events-auto"
        >
          <div className="flex items-center justify-between px-2 py-0.5 bg-cyan-950/80 border-b border-cyan-500/30 text-[10px] font-mono text-cyan-300">
            <span className="flex items-center gap-1">
              <Eye size={10} /> HEAD CAMERA (PiP)
            </span>
            <span className="text-[9px] text-cyan-400/80">65° FOV</span>
          </div>
          <canvas ref={pipContainerRef} width={160} height={120} className="w-full h-full object-cover" />
        </div>
      )}

      {/* 5. Fall Replay Scrubber Controls (Active when replaying or recorded fall exists) */}
      {(recordedFall || isReplaying) && (
        <div
          data-testid="fall-replay-controls"
          className="absolute bottom-3 left-1/2 -translate-x-1/2 flex items-center gap-3 px-4 py-2 rounded-xl bg-black/90 backdrop-blur border border-red-500/60 shadow-2xl z-10 text-xs font-mono text-slate-200"
        >
          <button
            onClick={() => {
              setIsReplaying(true);
              setReplayPlaying(!replayPlaying);
            }}
            data-testid="replay-play-pause-btn"
            aria-label={replayPlaying ? "Pause replay playback" : "Play replay playback"}
            className="flex items-center gap-1 px-2.5 py-1 rounded bg-red-950/80 hover:bg-red-900 border border-red-600/60 text-red-200 font-bold transition-colors"
          >
            {replayPlaying ? <Pause size={13} /> : <Play size={13} />}
            {replayPlaying ? "PAUSE" : "PLAY"}
          </button>

          <div className="flex items-center gap-2">
            <label htmlFor="replay-frame-scrubber-input" className="text-[11px] text-slate-400">
              FRAME:
            </label>
            <input
              id="replay-frame-scrubber-input"
              type="range"
              aria-label="Fall replay frame scrubber"
              min={0}
              max={Math.max(0, (recordedFall?.length || 1) - 1)}
              value={replayFrameIdx}
              onChange={(e) => {
                setIsReplaying(true);
                setReplayFrameIdx(Number(e.target.value));
              }}
              data-testid="replay-frame-scrubber"
              className="w-44 accent-red-500 cursor-pointer"
            />
            <span className="text-[11px] text-red-400 font-bold w-12 text-right">
              {replayFrameIdx + 1} / {recordedFall?.length || 0}
            </span>
          </div>

          <div className="flex items-center gap-1">
            <span className="text-[10px] text-slate-400">SPEED:</span>
            {[0.25, 0.5, 1.0].map((s) => (
              <button
                key={s}
                onClick={() => setReplaySpeed(s)}
                className={`px-1.5 py-0.5 rounded text-[10px] transition-colors ${
                  replaySpeed === s ? "bg-red-900 text-white font-bold" : "text-slate-400 hover:text-slate-200"
                }`}
              >
                {s}x
              </button>
            ))}
          </div>

          {isReplaying ? (
            <button
              onClick={() => {
                setIsReplaying(false);
                setReplayPlaying(false);
              }}
              data-testid="exit-replay-btn"
              className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 text-[11px] transition-colors"
            >
              EXIT
            </button>
          ) : (
            <button
              onClick={() => {
                setIsReplaying(true);
                setReplayFrameIdx(0);
                setReplayPlaying(true);
              }}
              data-testid="open-replay-btn"
              className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 text-[11px] transition-colors"
            >
              REPLAY FALL
            </button>
          )}
        </div>
      )}

      {/* 6. Loading Indicator */}
      {!modelLoaded && (
        <div className="absolute inset-0 flex flex-col items-center justify-center bg-black/60 backdrop-blur z-20">
          <div className="w-8 h-8 border-2 border-cyan-400 border-t-transparent rounded-full animate-spin mb-3" />
          <span className="font-mono text-xs text-cyan-300 tracking-wide">{loadProgress}</span>
        </div>
      )}

      {/* 7. Bottom Camera & Navigation Hint */}
      <div className="absolute bottom-3 left-3 text-[11px] font-mono text-slate-400 bg-black/60 backdrop-blur px-2.5 py-1 rounded border border-slate-800/80 pointer-events-none">
        LEFT DRAG: ORBIT • RIGHT DRAG: PAN • WHEEL: ZOOM
      </div>
    </div>
  );
};
