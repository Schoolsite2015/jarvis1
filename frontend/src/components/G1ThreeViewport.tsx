import React, { useEffect, useRef, useState, useCallback, useImperativeHandle, forwardRef } from "react";
import * as THREE from "three";
import {
  Compass,
  Layers,
  Camera,
  Eye,
  ChevronDown,
  ChevronUp,
  HelpCircle,
  X,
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

export interface FallFrameSnapshot {
  step: number;
  time_s: number;
  torso_pos: [number, number, number];
  torso_euler_deg: [number, number, number];
  geom_poses: Record<number, { pos: [number, number, number]; quat: [number, number, number, number] }>;
}

export interface G1ThreeViewportHandle {
  takeScreenshot: () => void;
  toggleRecording: () => void;
  isRecording: boolean;
  recordedFall: FallFrameSnapshot[] | null;
  isReplaying: boolean;
  setIsReplaying: (replaying: boolean) => void;
  replayFrameIdx: number;
  setReplayFrameIdx: (idx: number) => void;
  replaySpeed: number;
  setReplaySpeed: (spd: number) => void;
  replayPlaying: boolean;
  setReplayPlaying: (playing: boolean) => void;
  autoFrame: () => void;
  resetFallState: () => void;
}

export interface G1ThreeViewportProps {
  telemetry: G1Telemetry | null;
  qualityFps: number;
  isTabVisible: boolean;
  onQualityChange: (newFps: number) => void;
  onTogglePause?: () => void;
  isReplayingExternal?: boolean;
  recordedFallExternal?: FallFrameSnapshot[] | null;
  onFallDetected?: (fallBuffer: FallFrameSnapshot[]) => void;
}

// Reusable dedicated scratch vectors to avoid per-frame GC allocations
const _lfPos = new THREE.Vector3();
const _rfPos = new THREE.Vector3();
const _headPos = new THREE.Vector3();
const _forwardDir = new THREE.Vector3();
const _upDir = new THREE.Vector3();
const _eyePos = new THREE.Vector3();
const _lookTarget = new THREE.Vector3();

export const G1ThreeViewport = forwardRef<G1ThreeViewportHandle, G1ThreeViewportProps>(
  (
    {
      telemetry,
      qualityFps,
      isTabVisible,
      onQualityChange,
      onTogglePause,
      isReplayingExternal,
      recordedFallExternal,
      onFallDetected,
    },
    ref
  ) => {
    const containerRef = useRef<HTMLDivElement | null>(null);
    const pipContainerRef = useRef<HTMLCanvasElement | null>(null);
    const rendererRef = useRef<THREE.WebGLRenderer | null>(null);
    const pipRendererRef = useRef<THREE.WebGLRenderer | null>(null);
    const sceneRef = useRef<THREE.Scene | null>(null);
    const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
    const headCameraRef = useRef<THREE.PerspectiveCamera | null>(null);
    const robotRootRef = useRef<THREE.Group | null>(null);
    const geomMeshesRef = useRef<Map<number, THREE.Mesh>>(new Map());
    const dirLightRef = useRef<THREE.DirectionalLight | null>(null);

    // Overlay Three.js object references
    const axesGroupRef = useRef<THREE.Group | null>(null);
    const gridHelperRef = useRef<THREE.GridHelper | null>(null);
    const floorRef = useRef<THREE.Mesh | null>(null);
    const planesGroupRef = useRef<THREE.Group | null>(null);
    const comMarkerRef = useRef<THREE.Group | null>(null);
    const supportPolyRef = useRef<THREE.LineLoop | null>(null);
    const leftContactRef = useRef<THREE.Mesh | null>(null);
    const rightContactRef = useRef<THREE.Mesh | null>(null);
    const leftForceArrowRef = useRef<THREE.ArrowHelper | null>(null);
    const rightForceArrowRef = useRef<THREE.ArrowHelper | null>(null);
    const velocityArrowRef = useRef<THREE.ArrowHelper | null>(null);
    const cmdVelocityArrowRef = useRef<THREE.ArrowHelper | null>(null);
    const pokeArrowRef = useRef<THREE.ArrowHelper | null>(null);
    const fallPinRef = useRef<THREE.Group | null>(null);

    // Performance & direct telemetry refs
    const telemetryRef = useRef<G1Telemetry | null>(telemetry);
    telemetryRef.current = telemetry;
    const realFpsRef = useRef<number>(qualityFps > 0 ? qualityFps : 30);
    const fpsTextRef = useRef<HTMLSpanElement | null>(null);

    // POSE direct text refs for zero-re-render telemetry
    const poseXRef = useRef<HTMLSpanElement | null>(null);
    const poseYRef = useRef<HTMLSpanElement | null>(null);
    const poseZRef = useRef<HTMLSpanElement | null>(null);
    const poseRollRef = useRef<HTMLSpanElement | null>(null);
    const posePitchRef = useRef<HTMLSpanElement | null>(null);
    const poseYawRef = useRef<HTMLSpanElement | null>(null);
    const pelvisChipZRef = useRef<HTMLSpanElement | null>(null);

    // UI state toggles
    const [realFps] = useState<number>(qualityFps > 0 ? qualityFps : 30);
    const [isOrbiting, setIsOrbiting] = useState<boolean>(false);
    const [modelLoaded, setModelLoaded] = useState<boolean>(false);
    const [loadProgress, setLoadProgress] = useState<string>("Loading compiled robot meshes...");

    // Overlay state
    const [showAxes, setShowAxes] = useState<boolean>(true);
    const [showGrid, setShowGrid] = useState<boolean>(true);
    const [showPlanes, setShowPlanes] = useState<boolean>(false);
    const [showCoM, setShowCoM] = useState<boolean>(true);
    const [showContacts, setShowContacts] = useState<boolean>(true);
    const [showFallPin, setShowFallPin] = useState<boolean>(true);
    const [showHeadPip, setShowHeadPip] = useState<boolean>(false); // OFF by default as requested
    const [showShadows, setShowShadows] = useState<boolean>(false); // OFF by default for performance
    const [followPelvis, setFollowPelvis] = useState<boolean>(false);
    const followPelvisRef = useRef<boolean>(false);
    const toggleFollowPelvis = useCallback(() => {
      followPelvisRef.current = !followPelvisRef.current;
      setFollowPelvis(followPelvisRef.current);
    }, []);
    const [gridMode, setGridMode] = useState<boolean>(false);

    // Dropdown & drawer navigation states
    const [openMenu, setOpenMenu] = useState<"view" | "overlays" | null>(null);
    const [showTelemetryDrawer, setShowTelemetryDrawer] = useState<boolean>(false); // Closed by default
    const [showHelpModal, setShowHelpModal] = useState<boolean>(false);

    // Camera Bookmarks & Capture state
    const bookmarkRef = useRef<{ theta: number; phi: number; radius: number; lookAt: THREE.Vector3 } | null>(null);
    const [hasBookmark, setHasBookmark] = useState<boolean>(false);
    const [isRecording, setIsRecording] = useState<boolean>(false);
    const mediaRecorderRef = useRef<MediaRecorder | null>(null);
    const recordedChunksRef = useRef<Blob[]>([]);

    // Fall Recording & Replay State
    const fallBufferRef = useRef<FallFrameSnapshot[]>([]);
    const [recordedFallInternal, setRecordedFallInternal] = useState<FallFrameSnapshot[] | null>(null);
    const [isReplayingInternal, setIsReplayingInternal] = useState<boolean>(false);
    const [replayFrameIdx, setReplayFrameIdx] = useState<number>(0);
    const [replaySpeed, setReplaySpeed] = useState<number>(0.5); // 0.25x, 0.5x, 1x
    const [replayPlaying, setReplayPlaying] = useState<boolean>(false);
    const [lastFallLocation, setLastFallLocation] = useState<[number, number, number] | null>(null);

    const isReplaying = isReplayingExternal !== undefined ? isReplayingExternal : isReplayingInternal;
    const recordedFall = recordedFallExternal !== undefined ? recordedFallExternal : recordedFallInternal;

    // Orbit camera parameters
    const orbitRef = useRef({
      theta: Math.PI / 4,
      phi: Math.PI / 2.6,
      radius: 2.15,
      lookAt: new THREE.Vector3(0, 0.66, 0),
    });
    const pointerStartRef = useRef({ x: 0, y: 0, theta: 0, phi: 0, isRightClick: false });

    // Update main camera position from spherical orbit coordinates
    const updateCameraPosition = useCallback(() => {
      if (!cameraRef.current) return;
      const { theta, phi, radius, lookAt } = orbitRef.current;
      const clampedPhi = Math.max(0.05, Math.min(Math.PI - 0.05, phi));
      const x = lookAt.x + radius * Math.sin(clampedPhi) * Math.cos(theta);
      const y = lookAt.y + radius * Math.cos(clampedPhi);
      const z = lookAt.z + radius * Math.sin(clampedPhi) * Math.sin(theta);
      cameraRef.current.position.set(x, y, z);
      cameraRef.current.lookAt(lookAt);
    }, []);

    // AUTO-FRAME: Fit camera to robot bounding box with a 3/4 view
    // Ensures robot is centered and occupies at least 65% of viewport height
    const autoFrameRobot = useCallback(() => {
      const o = orbitRef.current;
      // Three-quarter ISO view (theta = 45 deg, phi = ~69 deg)
      o.theta = Math.PI / 4;
      o.phi = Math.PI / 2.6;

      if (!cameraRef.current) return;
      const box = new THREE.Box3();
      geomMeshesRef.current.forEach((m) => box.expandByObject(m));
      if (!box.isEmpty()) {
        const size = new THREE.Vector3();
        box.getSize(size);
        const center = new THREE.Vector3();
        box.getCenter(center);
        o.lookAt.set(center.x, center.y, center.z);
        const camera = cameraRef.current;
        const fovRad = (camera.fov * Math.PI) / 180;
        const targetFraction = 0.70;
        const distance = size.y / (targetFraction * 2 * Math.tan(fovRad / 2));
        o.radius = Math.max(1.4, Math.min(3.5, distance));
      }

      updateCameraPosition();
    }, [updateCameraPosition]);

    // Camera Presets
    const setCameraPreset = useCallback(
      (preset: "front" | "back" | "left" | "right" | "top" | "bottom" | "iso" | "reset") => {
        const o = orbitRef.current;
        if (preset === "reset") {
          autoFrameRobot();
          return;
        } else if (preset === "iso") {
          o.theta = Math.PI / 4;
          o.phi = Math.PI / 2.6;
          autoFrameRobot();
          return;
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
          o.radius = 2.8;
        } else if (preset === "bottom") {
          o.theta = 0;
          o.phi = Math.PI - 0.05;
          o.radius = 2.8;
        }
        updateCameraPosition();
      },
      [updateCameraPosition, autoFrameRobot]
    );

    const saveBookmark = useCallback(() => {
      bookmarkRef.current = {
        theta: orbitRef.current.theta,
        phi: orbitRef.current.phi,
        radius: orbitRef.current.radius,
        lookAt: orbitRef.current.lookAt.clone(),
      };
      setHasBookmark(true);
    }, []);

    const restoreBookmark = useCallback(() => {
      if (!bookmarkRef.current) return;
      orbitRef.current.theta = bookmarkRef.current.theta;
      orbitRef.current.phi = bookmarkRef.current.phi;
      orbitRef.current.radius = bookmarkRef.current.radius;
      orbitRef.current.lookAt.copy(bookmarkRef.current.lookAt);
      updateCameraPosition();
    }, [updateCameraPosition]);

    const handleTakeScreenshot = useCallback(() => {
      if (!rendererRef.current) return;
      const canvas = rendererRef.current.domElement;
      const dataUrl = canvas.toDataURL("image/png");
      const a = document.createElement("a");
      a.download = `g1_viewport_${Date.now()}.png`;
      a.href = dataUrl;
      a.click();
    }, []);

    const toggleRecording = useCallback(() => {
      if (!rendererRef.current) return;
      if (isRecording) {
        if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
          mediaRecorderRef.current.stop();
        }
        setIsRecording(false);
      } else {
        try {
          const stream = (rendererRef.current.domElement as any).captureStream(30);
          recordedChunksRef.current = [];
          const recorder = new MediaRecorder(stream, { mimeType: "video/webm" });
          recorder.ondataavailable = (e) => {
            if (e.data.size > 0) recordedChunksRef.current.push(e.data);
          };
          recorder.onstop = () => {
            const blob = new Blob(recordedChunksRef.current, { type: "video/webm" });
            const url = URL.createObjectURL(blob);
            const a = document.createElement("a");
            a.download = `g1_recording_${Date.now()}.webm`;
            a.href = url;
            a.click();
            URL.revokeObjectURL(url);
          };
          recorder.start();
          mediaRecorderRef.current = recorder;
          setIsRecording(true);
        } catch (err) {
          console.warn("MediaRecorder canvas capture failed:", err);
        }
      }
    }, [isRecording]);

    // Expose handle for parent control bar
    useImperativeHandle(
      ref,
      () => ({
        takeScreenshot: handleTakeScreenshot,
        toggleRecording,
        isRecording,
        recordedFall,
        isReplaying,
        setIsReplaying: setIsReplayingInternal,
        replayFrameIdx,
        setReplayFrameIdx,
        replaySpeed,
        setReplaySpeed,
        replayPlaying,
        setReplayPlaying,
        autoFrame: autoFrameRobot,
        resetFallState: () => {
          setLastFallLocation(null);
          setRecordedFallInternal(null);
          if (fallPinRef.current) fallPinRef.current.visible = false;
        },
      }),
      [
        handleTakeScreenshot,
        toggleRecording,
        isRecording,
        recordedFall,
        isReplaying,
        replayFrameIdx,
        replaySpeed,
        replayPlaying,
        autoFrameRobot,
      ]
    );

    const setCameraPresetRef = useRef(setCameraPreset);
    setCameraPresetRef.current = setCameraPreset;
    const onTogglePauseRef = useRef(onTogglePause);
    onTogglePauseRef.current = onTogglePause;

    // Keyboard Shortcuts: 1-7 (views), F (follow), R (reset), Space (pause), ? (help), Esc (close menus)
    useEffect(() => {
      (window as any).__SHORTCUTS_ATTACH_COUNT = ((window as any).__SHORTCUTS_ATTACH_COUNT || 0) + 1;
      const handleKeyDown = (e: KeyboardEvent) => {
        (window as any).__LAST_KEY = {
          key: e.key,
          code: e.code,
          targetTag: (e.target as any)?.tagName,
          isInput: e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement,
        };
        if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) {
          return;
        }

        if (e.key === "1" || e.code === "Digit1") {
          setCameraPresetRef.current("front");
        } else if (e.key === "2" || e.code === "Digit2") {
          setCameraPresetRef.current("back");
        } else if (e.key === "3" || e.code === "Digit3") {
          setCameraPresetRef.current("left");
        } else if (e.key === "4" || e.code === "Digit4") {
          setCameraPresetRef.current("right");
        } else if (e.key === "5" || e.code === "Digit5") {
          setCameraPresetRef.current("top");
        } else if (e.key === "6" || e.code === "Digit6") {
          setCameraPresetRef.current("bottom");
        } else if (e.key === "7" || e.code === "Digit7") {
          setCameraPresetRef.current("iso");
        } else if (e.key === "f" || e.key === "F" || e.code === "KeyF") {
          toggleFollowPelvis();
        } else if (e.key === "r" || e.key === "R" || e.code === "KeyR") {
          setCameraPresetRef.current("reset");
        } else if (e.key === " " || e.code === "Space") {
          e.preventDefault();
          onTogglePauseRef.current?.();
        } else if (e.key === "?" || e.key === "/" || e.code === "Slash") {
          setShowHelpModal((prev) => !prev);
        } else if (e.key === "Escape" || e.code === "Escape") {
          setOpenMenu(null);
          setShowHelpModal(false);
          setShowTelemetryDrawer(false);
        }
      };

      window.addEventListener("keydown", handleKeyDown);
      return () => {
        (window as any).__SHORTCUTS_DETACH_COUNT = ((window as any).__SHORTCUTS_DETACH_COUNT || 0) + 1;
        (window as any).__DETACH_TRACE = new Error("SHORTCUTS_DETACHED").stack;
        window.removeEventListener("keydown", handleKeyDown);
      };
    }, [toggleFollowPelvis]);

    // Close dropdowns on outside click
    useEffect(() => {
      if (!openMenu && !showHelpModal) return;

      const handleOutsideClick = (e: MouseEvent) => {
        const target = e.target as HTMLElement;
        if (!target.closest("[data-dropdown-container]")) {
          setOpenMenu(null);
          setShowHelpModal(false);
        }
      };

      document.addEventListener("mousedown", handleOutsideClick);
      return () => document.removeEventListener("mousedown", handleOutsideClick);
    }, [openMenu, showHelpModal]);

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
        setShowAxes(false);
        setShowGrid(false);
        setShowPlanes(false);
        setShowCoM(false);
        setShowContacts(false);
        setShowFallPin(false);
        setShowHeadPip(false);
        setShowShadows(false);
        orbitRef.current.lookAt.set(0.0, 0.597, -0.037);
        orbitRef.current.radius = 2.32367;
        orbitRef.current.phi = 1.22173;
        orbitRef.current.theta = 0.69813;
        followPelvisRef.current = false;
        updateCameraPosition();
        cameraRef.current.updateProjectionMatrix();
        if (gridHelperRef.current) gridHelperRef.current.visible = false;
        if (floorRef.current) floorRef.current.visible = false;
        if (axesGroupRef.current) axesGroupRef.current.visible = false;
        if (planesGroupRef.current) planesGroupRef.current.visible = false;
        if (sceneRef.current) sceneRef.current.background = new THREE.Color(0x00ff00);
      };

      (window as any).__RESTORE_MATCHED_CAMERA = () => {
        if (sceneRef.current) sceneRef.current.background = new THREE.Color(0x0a0e17);
        if (gridHelperRef.current) gridHelperRef.current.visible = true;
        if (floorRef.current) floorRef.current.visible = true;
        if (axesGroupRef.current) axesGroupRef.current.visible = true;
      };

      // Programmatic on-screen bounding box verification for automated tests
      (window as any).__G1_GET_ROBOT_SCREEN_BBOX = () => {
        if (!cameraRef.current || !rendererRef.current) return null;
        const camera = cameraRef.current;
        const canvas = rendererRef.current.domElement;
        const rect = canvas.getBoundingClientRect();

        const box = new THREE.Box3();
        geomMeshesRef.current.forEach((m) => box.expandByObject(m));
        if (box.isEmpty()) return null;

        const corners = [
          new THREE.Vector3(box.min.x, box.min.y, box.min.z),
          new THREE.Vector3(box.min.x, box.min.y, box.max.z),
          new THREE.Vector3(box.min.x, box.max.y, box.min.z),
          new THREE.Vector3(box.min.x, box.max.y, box.max.z),
          new THREE.Vector3(box.max.x, box.min.y, box.min.z),
          new THREE.Vector3(box.max.x, box.min.y, box.max.z),
          new THREE.Vector3(box.max.x, box.max.y, box.min.z),
          new THREE.Vector3(box.max.x, box.max.y, box.max.z),
        ];

        let minX = Infinity,
          maxX = -Infinity;
        let minY = Infinity,
          maxY = -Infinity;

        corners.forEach((pt) => {
          pt.project(camera);
          const screenX = rect.left + ((pt.x + 1) / 2) * rect.width;
          const screenY = rect.top + ((-pt.y + 1) / 2) * rect.height;
          minX = Math.min(minX, screenX);
          maxX = Math.max(maxX, screenX);
          minY = Math.min(minY, screenY);
          maxY = Math.max(maxY, screenY);
        });

        return {
          left: minX,
          top: minY,
          right: maxX,
          bottom: maxY,
          width: maxX - minX,
          height: maxY - minY,
          viewportRect: {
            left: rect.left,
            top: rect.top,
            right: rect.right,
            bottom: rect.bottom,
            width: rect.width,
            height: rect.height,
          },
          heightFraction: (maxY - minY) / rect.height,
          widthFraction: (maxX - minX) / rect.width,
        };
      };

      return () => {
        // Retain debug hooks across renders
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
            followPelvis: followPelvisRef.current,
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
            followPelvis: followPelvisRef.current,
            shadows: showShadows,
          },
          replay: {
            isReplaying,
            replayFrameIdx,
            replaySpeed,
            replayPlaying,
            recordedCount: recordedFall?.length ?? 0,
            rawBufferLength: fallBufferRef.current.length,
          },
          features: {
            hasBookmark,
            isRecording,
          },
          lastFallLocation,
          fps: realFpsRef.current,
        };
      };

      return () => {
        // Retain debug hook across component state updates
      };
    }, [
      showAxes,
      showGrid,
      showPlanes,
      showCoM,
      showContacts,
      showFallPin,
      showHeadPip,
      showShadows,
      gridMode,
      followPelvis,
      isReplaying,
      replayFrameIdx,
      replaySpeed,
      replayPlaying,
      recordedFall,
      lastFallLocation,
      hasBookmark,
      isRecording,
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

      // Head camera for PiP egocentric forward-looking view
      const headCam = new THREE.PerspectiveCamera(65, 176 / 120, 0.05, 20);
      headCameraRef.current = headCam;

      let renderer: THREE.WebGLRenderer;
      try {
        renderer = new THREE.WebGLRenderer({
          antialias: false,
          alpha: false,
          powerPreference: "high-performance",
        });
        renderer.setSize(width, height);
        // Cap devicePixelRatio at 1.5 for performance
        renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.25));
        // Shadows OFF by default for low CPU use
        renderer.shadowMap.enabled = false;
        container.appendChild(renderer.domElement);
        rendererRef.current = renderer;
      } catch (e) {
        console.warn("WebGL initialization failed:", e);
        return;
      }

      // Grid Floor
      const grid = new THREE.GridHelper(8, 40, 0x06b6d4, 0x1e293b);
      grid.position.y = 0;
      scene.add(grid);
      gridHelperRef.current = grid;

      // Floor plane
      const floorGeo = new THREE.PlaneGeometry(12, 12);
      const floorMat = new THREE.MeshLambertMaterial({
        color: 0x070b12,
      });
      const floor = new THREE.Mesh(floorGeo, floorMat);
      floorRef.current = floor;
      floor.rotation.x = -Math.PI / 2;
      scene.add(floor);

      // 1. World Axes Gizmo
      const axesGroup = new THREE.Group();
      const createAxisArrow = (dir: THREE.Vector3, color: number, len: number = 0.8) => {
        return new THREE.ArrowHelper(dir, new THREE.Vector3(0, 0.005, 0), len, color, 0.1, 0.04);
      };
      axesGroup.add(createAxisArrow(new THREE.Vector3(1, 0, 0), 0xef4444)); // X = Red (Forward)
      axesGroup.add(createAxisArrow(new THREE.Vector3(0, 1, 0), 0x22c55e)); // Y = Green (Up)
      axesGroup.add(createAxisArrow(new THREE.Vector3(0, 0, 1), 0x3b82f6)); // Z = Blue
      scene.add(axesGroup);
      axesGroupRef.current = axesGroup;

      // 2. Reference Planes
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

      // Force Reaction & Velocity Indicators
      const leftForceArrow = new THREE.ArrowHelper(
        new THREE.Vector3(0, 1, 0),
        new THREE.Vector3(0.12, 0.01, 0),
        0.15,
        0x10b981,
        0.04,
        0.02
      );
      scene.add(leftForceArrow);
      leftForceArrowRef.current = leftForceArrow;

      const rightForceArrow = new THREE.ArrowHelper(
        new THREE.Vector3(0, 1, 0),
        new THREE.Vector3(-0.12, 0.01, 0),
        0.15,
        0x10b981,
        0.04,
        0.02
      );
      scene.add(rightForceArrow);
      rightForceArrowRef.current = rightForceArrow;

      const velocityArrow = new THREE.ArrowHelper(
        new THREE.Vector3(1, 0, 0),
        new THREE.Vector3(0, 0.75, 0),
        0.2,
        0x10b981,
        0.05,
        0.025
      );
      scene.add(velocityArrow);
      velocityArrowRef.current = velocityArrow;

      const cmdVelocityArrow = new THREE.ArrowHelper(
        new THREE.Vector3(1, 0, 0),
        new THREE.Vector3(0, 0.75, 0),
        0.2,
        0x06b6d4,
        0.05,
        0.025
      );
      scene.add(cmdVelocityArrow);
      cmdVelocityArrowRef.current = cmdVelocityArrow;

      const pokeArrow = new THREE.ArrowHelper(
        new THREE.Vector3(1, 0, 0),
        new THREE.Vector3(0, 0.75, 0),
        0.35,
        0xef4444,
        0.08,
        0.04
      );
      pokeArrow.visible = false;
      scene.add(pokeArrow);
      pokeArrowRef.current = pokeArrow;

      // 6. 3D Fall Marker Pin
      const fallPinGroup = new THREE.Group();
      const pinDiamond = new THREE.Mesh(
        new THREE.OctahedronGeometry(0.08, 0),
        new THREE.MeshStandardMaterial({ color: 0xef4444, roughness: 0.3 })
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
      const ambient = new THREE.AmbientLight(0xffffff, 0.9);
      scene.add(ambient);
      const dirLight = new THREE.DirectionalLight(0xe0f2fe, 1.4);
      dirLight.position.set(2, 4, 3);
      scene.add(dirLight);
      dirLightRef.current = dirLight;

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
          const sharedRobotMaterial = new THREE.MeshLambertMaterial({
            color: 0x94a3b8,
            emissive: 0x0f172a,
          });

          for (const geom of spec.geoms) {
            const vertArray = new Float32Array(binBuffer, geom.vert_offset, geom.vert_num * 3);
            const faceArray = new Uint32Array(binBuffer, geom.face_offset, geom.face_num * 3);

            const geometry = new THREE.BufferGeometry();
            geometry.setAttribute("position", new THREE.BufferAttribute(vertArray, 3));
            geometry.setIndex(new THREE.BufferAttribute(faceArray, 1));
            geometry.computeVertexNormals();

            const mesh = new THREE.Mesh(geometry, sharedRobotMaterial);
            mesh.name = `geom_${geom.geom_id}`;

            mesh.position.set(geom.init_pos[0], geom.init_pos[1], geom.init_pos[2]);
            mesh.quaternion.set(geom.init_quat[1], geom.init_quat[2], geom.init_quat[3], geom.init_quat[0]);

            geomMap.set(geom.geom_id, mesh);
            robotRoot.add(mesh);
          }

          geomMeshesRef.current = geomMap;
          setModelLoaded(true);
          setLoadProgress("Model ready");

          // Auto-frame immediately on model load
          setTimeout(() => {
            if (!isDisposed) autoFrameRobot();
          }, 50);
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

      // Active render loop with throttled target FPS (default 30)
      let animationFrameId: number;
      let lastTime = performance.now();
      let frameCount = 0;
      let fpsTimer = performance.now();

      const renderLoop = (now: number) => {
        animationFrameId = requestAnimationFrame(renderLoop);
        if (qualityFps === 0 || !isTabVisible) return;

        const elapsed = now - lastTime;
        const targetInterval = qualityFps > 0 ? (1000 / qualityFps) - 6 : 1000;
        if (elapsed >= targetInterval) {
          lastTime = now;

          // Render main camera
          renderer.render(scene, camera);

          // Render egocentric head camera PiP ONLY when open
          if (pipContainerRef.current && headCameraRef.current && showHeadPip) {
            if (!pipRendererRef.current) {
              pipRendererRef.current = new THREE.WebGLRenderer({
                canvas: pipContainerRef.current,
                antialias: false,
                powerPreference: "low-power",
              });
              pipRendererRef.current.setSize(176, 120);
            }
            pipRendererRef.current.render(scene, headCameraRef.current);
          }

          frameCount++;
        }

        if (now - fpsTimer >= 1000) {
          realFpsRef.current = frameCount;
          if (fpsTextRef.current) {
            fpsTextRef.current.textContent = `${frameCount} FPS`;
          }
          // setRealFps avoided to eliminate React re-render per second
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
    }, [updateCameraPosition, autoFrameRobot, qualityFps, isTabVisible, showHeadPip]);

    // Sync Overlay Visibility & Shadows
    useEffect(() => {
      if (axesGroupRef.current) axesGroupRef.current.visible = showAxes;
      if (gridHelperRef.current) gridHelperRef.current.visible = showGrid;
      if (planesGroupRef.current) planesGroupRef.current.visible = showPlanes;
      if (comMarkerRef.current) comMarkerRef.current.visible = showCoM;
      if (supportPolyRef.current) supportPolyRef.current.visible = showCoM;
      if (leftContactRef.current) leftContactRef.current.visible = showContacts;
      if (rightContactRef.current) rightContactRef.current.visible = showContacts;
      if (fallPinRef.current) fallPinRef.current.visible = showFallPin && !!lastFallLocation;

      if (rendererRef.current && dirLightRef.current) {
        rendererRef.current.shadowMap.enabled = showShadows;
        dirLightRef.current.castShadow = showShadows;
      }
    }, [showAxes, showGrid, showPlanes, showCoM, showContacts, showFallPin, showShadows, lastFallLocation]);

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

        // Direct DOM updates for POSE readout
        const pHeight = telemetry.torso_pos?.[2] ?? 0.793;
        if (pelvisChipZRef.current) pelvisChipZRef.current.textContent = `${pHeight.toFixed(3)} m`;
        if (poseXRef.current) poseXRef.current.textContent = (telemetry.torso_pos?.[0] || 0).toFixed(2);
        if (poseYRef.current) poseYRef.current.textContent = (telemetry.torso_pos?.[1] || 0).toFixed(2);
        if (poseZRef.current) poseZRef.current.textContent = pHeight.toFixed(3);
        if (poseRollRef.current) poseRollRef.current.textContent = (telemetry.torso_euler_deg?.[0] || 0).toFixed(1);
        if (posePitchRef.current) posePitchRef.current.textContent = (telemetry.torso_euler_deg?.[1] || 0).toFixed(1);
        if (poseYawRef.current) poseYawRef.current.textContent = (telemetry.torso_euler_deg?.[2] || 0).toFixed(1);

        // Update Center of Mass & Plumb Line position
        if (comMarkerRef.current && telemetry.torso_pos) {
          const tx = telemetry.torso_pos[0];
          const ty = telemetry.torso_pos[1];
          const tz = telemetry.torso_pos[2];
          comMarkerRef.current.position.set(tx, tz, -ty);
        }

        // Update Support Polygon & Foot Contact Indicators (Zero allocation)
        const lfMesh = geomMeshesRef.current.get(14);
        const rfMesh = geomMeshesRef.current.get(29);
        if (lfMesh && rfMesh) {
          const lfPos = _lfPos;
          const rfPos = _rfPos;
          lfMesh.getWorldPosition(lfPos);
          rfMesh.getWorldPosition(rfPos);

          if (leftContactRef.current) {
            leftContactRef.current.position.set(lfPos.x, 0.005, lfPos.z);
            (leftContactRef.current.material as THREE.MeshBasicMaterial).color.setHex(
              lfPos.y < 0.035 ? 0x10b981 : 0x64748b
            );
          }
          if (rightContactRef.current) {
            rightContactRef.current.position.set(rfPos.x, 0.005, rfPos.z);
            (rightContactRef.current.material as THREE.MeshBasicMaterial).color.setHex(
              rfPos.y < 0.035 ? 0x10b981 : 0x64748b
            );
          }

          if (leftForceArrowRef.current) {
            leftForceArrowRef.current.position.set(lfPos.x, 0.005, lfPos.z);
            const isLContact = lfPos.y < 0.035;
            leftForceArrowRef.current.setLength(isLContact ? 0.18 : 0.001, 0.04, 0.02);
            leftForceArrowRef.current.visible = showContacts && isLContact;
          }
          if (rightForceArrowRef.current) {
            rightForceArrowRef.current.position.set(rfPos.x, 0.005, rfPos.z);
            const isRContact = rfPos.y < 0.035;
            rightForceArrowRef.current.setLength(isRContact ? 0.18 : 0.001, 0.04, 0.02);
            rightForceArrowRef.current.visible = showContacts && isRContact;
          }

          if (supportPolyRef.current) {
            const attr = supportPolyRef.current.geometry.attributes.position as THREE.BufferAttribute;
            if (attr && attr.array) {
              const arr = attr.array as Float32Array;
              arr[0] = lfPos.x + 0.06; arr[1] = 0.004; arr[2] = lfPos.z - 0.1;
              arr[3] = rfPos.x - 0.06; arr[4] = 0.004; arr[5] = rfPos.z - 0.1;
              arr[6] = rfPos.x - 0.06; arr[7] = 0.004; arr[8] = rfPos.z + 0.1;
              arr[9] = lfPos.x + 0.06; arr[10] = 0.004; arr[11] = lfPos.z + 0.1;
              attr.needsUpdate = true;
            }
          }
        }

        // Follow Pelvis camera tracking
        if (followPelvis && telemetry.torso_pos) {
          orbitRef.current.lookAt.set(telemetry.torso_pos[0], telemetry.torso_pos[2], -telemetry.torso_pos[1]);
          updateCameraPosition();
        }

        // Update Velocity Vector Arrows
        if (velocityArrowRef.current && telemetry.torso_pos) {
          const tx = telemetry.torso_pos[0];
          const ty = telemetry.torso_pos[1];
          const tz = telemetry.torso_pos[2];
          velocityArrowRef.current.position.set(tx, tz, -ty);
          velocityArrowRef.current.visible = showContacts;
        }
        if (cmdVelocityArrowRef.current && telemetry.torso_pos) {
          const tx = telemetry.torso_pos[0];
          const ty = telemetry.torso_pos[1];
          const tz = telemetry.torso_pos[2];
          cmdVelocityArrowRef.current.position.set(tx, tz + 0.02, -ty);
          cmdVelocityArrowRef.current.visible = showContacts;
        }

        // Update Egocentric Head Camera looking FORWARD from the head link
        const headMesh = geomMeshesRef.current.get(40);
        if (headMesh && headCameraRef.current) {
          headMesh.updateMatrixWorld(true);
          const headPos = _headPos;
          headMesh.getWorldPosition(headPos);

          // In MuJoCo geom 40 (head_link), local X is forward, local Z is up.
          const forwardDir = _forwardDir.set(1, 0, 0).transformDirection(headMesh.matrixWorld).normalize();
          const upDir = _upDir.set(0, 0, 1).transformDirection(headMesh.matrixWorld).normalize();

          // Camera eye point placed in front of head mesh (+0.08m forward)
          const eyePos = _eyePos.copy(headPos).addScaledVector(forwardDir, 0.08);
          const lookTarget = _lookTarget.copy(eyePos).add(forwardDir);

          headCameraRef.current.position.copy(eyePos);
          headCameraRef.current.up.copy(upDir);
          headCameraRef.current.lookAt(lookTarget);
        }

        // If robot is restored upright, clear fall marker
        if (telemetry.torso_pos && telemetry.torso_pos[2] > 0.70 && !telemetry.has_fallen) {
          if (lastFallLocation) setLastFallLocation(null);
          if (fallPinRef.current) fallPinRef.current.visible = false;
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

          if (pokeArrowRef.current) {
            pokeArrowRef.current.position.set(fallX, fallY, fallZ);
            pokeArrowRef.current.visible = true;
          }

          // Snapshot recorded buffer for one-click replay
          const snapshotBuffer = [...fallBufferRef.current];
          setRecordedFallInternal(snapshotBuffer);
          onFallDetected?.(snapshotBuffer);
        }
      }
    }, [telemetry, modelLoaded, isReplaying, followPelvis, updateCameraPosition, lastFallLocation, showContacts, onFallDetected]);

    // Replay frame scrub and playback loop
    useEffect(() => {
      if (!isReplaying || !recordedFall || recordedFall.length === 0) return;

      let timeoutId: number;
      if (replayPlaying) {
        const interval = Math.round(1000 / 20 / replaySpeed);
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
      containerRef.current?.focus();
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
        const panSpeed = 0.002 * orbitRef.current.radius;
        orbitRef.current.lookAt.x -= dx * panSpeed * Math.sin(orbitRef.current.theta);
        orbitRef.current.lookAt.z += dx * panSpeed * Math.cos(orbitRef.current.theta);
        orbitRef.current.lookAt.y += dy * panSpeed;
      } else {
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
        tabIndex={0}
        aria-label="3D Robotics Viewport"
        className={`relative w-full h-full min-h-[460px] bg-[#0A0E17] select-none cursor-grab active:cursor-grabbing overflow-hidden touch-none outline-none ${
          gridMode ? "ring-2 ring-cyan-500/50" : ""
        }`}
        style={{ touchAction: "none", overscrollBehavior: "none" }}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onContextMenu={(e) => e.preventDefault()}
        data-testid="g1-three-viewport"
      >
        {/* 1. SLIM TOP STRIP: ONE Mode Chip (left) & Menus (right) - Zero Robot Overlap */}
        <div className="absolute top-2 left-2 right-2 flex items-center justify-between z-10 pointer-events-none">
          {/* Top-Left: ONE Single Truthful Mode Chip */}
          <div
            data-testid="viewport-mode-banner"
            className="flex items-center gap-2.5 px-3 py-1.5 rounded-lg bg-black/85 backdrop-blur-md border border-slate-800 shadow-lg pointer-events-auto text-xs font-mono"
          >
            <span
              className={`w-2 h-2 rounded-full ${
                isReplaying
                  ? "bg-red-400 animate-pulse"
                  : hasFallen
                  ? "bg-red-400 animate-pulse"
                  : isUpright
                  ? "bg-emerald-400"
                  : "bg-amber-400 animate-pulse"
              }`}
            />
            <span
              data-testid="viewport-overlay-banner"
              className="font-bold text-slate-200 tracking-wide"
            >
              {isReplaying ? "REPLAY: Recorded Fall Trajectory" : "VIEWPORT: PD hold, no policy yet"}
            </span>
            <div className="w-[1px] h-3 bg-slate-700" />
            <span className="text-slate-400">
              PELVIS Z:{" "}
              <span
                ref={pelvisChipZRef}
                className={hasFallen ? "text-red-400 font-bold" : "text-cyan-300 font-bold"}
              >
                {pelvisHeight.toFixed(3)} m
              </span>
            </span>
          </div>

          {/* Top-Right: Dropdowns "View" & "Overlays" + FPS + Help "?" */}
          <div data-dropdown-container className="flex items-center gap-1.5 pointer-events-auto">
            {/* Real-time FPS Readout */}
            <span
              ref={fpsTextRef}
              data-testid="viewport-fps-chip"
              className="px-2 py-1 bg-black/85 backdrop-blur-md border border-slate-800 text-[11px] font-mono text-cyan-400 rounded-md shadow-sm"
              title="Real-time measured frame rate"
            >
              {realFps} FPS
            </span>

            {/* Dropdown 1: "View" */}
            <div className="relative">
              <button
                onClick={() => setOpenMenu(openMenu === "view" ? null : "view")}
                data-testid="dropdown-btn-view"
                aria-label="Camera view presets menu"
                aria-expanded={openMenu === "view"}
                className={`flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-black/85 backdrop-blur-md border text-xs font-mono transition-colors shadow-sm ${
                  openMenu === "view"
                    ? "border-cyan-500 text-cyan-200 bg-cyan-950/40"
                    : "border-slate-800 hover:border-slate-700 text-slate-200 hover:text-white"
                }`}
                title="Camera Views & Presets (Shortcuts 1-7, F, R)"
              >
                <Camera size={13} className="text-cyan-400" />
                <span>View</span>
                <ChevronDown
                  size={11}
                  className={`text-slate-400 transition-transform ${openMenu === "view" ? "rotate-180" : ""}`}
                />
              </button>

              {openMenu === "view" && (
                <div
                  role="menu"
                  aria-label="Camera Presets"
                  className="absolute right-0 mt-1.5 w-48 rounded-lg bg-black/95 backdrop-blur-md border border-slate-700 shadow-2xl p-1.5 flex flex-col gap-0.5 text-xs font-mono z-30"
                >
                  <div className="px-2 py-1 text-[10px] text-slate-400 uppercase font-semibold">
                    Camera Presets
                  </div>
                  {[
                    { id: "camera-preset-front", name: "FRONT", key: "1", preset: "front" as const },
                    { id: "camera-preset-back", name: "BACK", key: "2", preset: "back" as const },
                    { id: "camera-preset-left", name: "LEFT", key: "3", preset: "left" as const },
                    { id: "camera-preset-right", name: "RIGHT", key: "4", preset: "right" as const },
                    { id: "camera-preset-top", name: "TOP", key: "5", preset: "top" as const },
                    { id: "camera-preset-bottom", name: "BOTTOM", key: "6", preset: "bottom" as const },
                    { id: "camera-preset-iso", name: "ISO (3/4)", key: "7", preset: "iso" as const },
                  ].map((p) => (
                    <button
                      key={p.id}
                      onClick={() => {
                        setCameraPreset(p.preset);
                        setOpenMenu(null);
                      }}
                      data-testid={p.id}
                      aria-label={`${p.name} camera preset`}
                      className="flex items-center justify-between px-2 py-1 rounded hover:bg-slate-800 text-slate-200 hover:text-cyan-300 transition-colors text-left"
                    >
                      <span>{p.name}</span>
                      <span className="text-[10px] text-slate-500 font-mono">{p.key}</span>
                    </button>
                  ))}

                  <div className="h-[1px] bg-slate-800 my-1" />

                  <button
                    onClick={() => {
                      toggleFollowPelvis();
                      setOpenMenu(null);
                    }}
                    data-testid="camera-toggle-follow"
                    aria-label="Keep camera centered on robot pelvis"
                    className={`flex items-center justify-between px-2 py-1 rounded transition-colors ${
                      followPelvis
                        ? "bg-cyan-950/80 text-cyan-300 border border-cyan-500/40"
                        : "hover:bg-slate-800 text-slate-200 hover:text-cyan-300"
                    }`}
                  >
                    <span>FOLLOW PELVIS</span>
                    <span className="text-[10px] text-slate-500 font-mono">F</span>
                  </button>

                  <button
                    onClick={() => {
                      setCameraPreset("reset");
                      setOpenMenu(null);
                    }}
                    data-testid="camera-preset-reset"
                    aria-label="Reset Camera View to auto-framed bounding box"
                    className="flex items-center justify-between px-2 py-1 rounded hover:bg-slate-800 text-slate-200 hover:text-cyan-300 transition-colors text-left"
                  >
                    <span>RESET (Auto-frame)</span>
                    <span className="text-[10px] text-slate-500 font-mono">R</span>
                  </button>

                  <div className="h-[1px] bg-slate-800 my-1" />
                  <div className="px-2 py-1 text-[10px] text-slate-400 uppercase font-semibold">
                    Bookmarks
                  </div>
                  <button
                    onClick={() => {
                      saveBookmark();
                      setOpenMenu(null);
                    }}
                    data-testid="camera-bookmark-save-btn"
                    aria-label="Save current camera bookmark"
                    className="flex items-center justify-between px-2 py-1 rounded hover:bg-slate-800 text-slate-200 hover:text-amber-300 transition-colors text-left"
                  >
                    <span>SAVE BOOKMARK</span>
                    <span className="text-[10px] text-amber-400/80">BM+</span>
                  </button>
                  <button
                    onClick={() => {
                      restoreBookmark();
                      setOpenMenu(null);
                    }}
                    disabled={!hasBookmark}
                    data-testid="camera-bookmark-restore-btn"
                    aria-label="Restore camera bookmark"
                    className={`flex items-center justify-between px-2 py-1 rounded transition-colors text-left ${
                      hasBookmark
                        ? "hover:bg-slate-800 text-amber-300"
                        : "opacity-40 text-slate-600 cursor-not-allowed"
                    }`}
                  >
                    <span>RECALL BOOKMARK</span>
                    <span className="text-[10px] text-amber-400/80">BM</span>
                  </button>
                </div>
              )}
            </div>

            {/* Dropdown 2: "Overlays" */}
            <div className="relative">
              <button
                onClick={() => setOpenMenu(openMenu === "overlays" ? null : "overlays")}
                data-testid="dropdown-btn-overlays"
                aria-label="Visual overlays and scene settings menu"
                aria-expanded={openMenu === "overlays"}
                className={`flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-black/85 backdrop-blur-md border text-xs font-mono transition-colors shadow-sm ${
                  openMenu === "overlays"
                    ? "border-cyan-500 text-cyan-200 bg-cyan-950/40"
                    : "border-slate-800 hover:border-slate-700 text-slate-200 hover:text-white"
                }`}
                title="Toggle Overlays & Quality Settings"
              >
                <Layers size={13} className="text-cyan-400" />
                <span>Overlays</span>
                <ChevronDown
                  size={11}
                  className={`text-slate-400 transition-transform ${openMenu === "overlays" ? "rotate-180" : ""}`}
                />
              </button>

              <div
                role="menu"
                aria-label="Overlays and Quality Settings"
                className={`absolute right-0 mt-1.5 w-56 rounded-lg bg-black/95 backdrop-blur-md border border-slate-700 shadow-2xl p-2 flex flex-col gap-1 text-xs font-mono z-30 ${
                  openMenu === "overlays" ? "block" : "hidden"
                }`}
              >
                  <div className="px-1 text-[10px] text-slate-400 uppercase font-semibold">
                    Visual Overlays
                  </div>
                  {[
                    { id: "overlay-toggle-axes", label: "World Axes Gizmo", state: showAxes, set: setShowAxes },
                    { id: "overlay-toggle-grid", label: "Ground Grid Floor", state: showGrid, set: setShowGrid },
                    { id: "overlay-toggle-planes", label: "Reference Planes", state: showPlanes, set: setShowPlanes },
                    { id: "overlay-toggle-com", label: "Center of Mass (CoM)", state: showCoM, set: setShowCoM },
                    { id: "overlay-toggle-contacts", label: "Foot Contacts & Forces", state: showContacts, set: setShowContacts },
                    { id: "overlay-toggle-fallpin", label: "Fall Marker Pin", state: showFallPin, set: setShowFallPin },
                    { id: "overlay-toggle-headpip", label: "Head Camera (PiP)", state: showHeadPip, set: setShowHeadPip },
                    { id: "overlay-toggle-gridmode", label: "Multi-Env Grid Mode", state: gridMode, set: setGridMode },
                    { id: "overlay-toggle-shadows", label: "Shadow Maps (GPU)", state: showShadows, set: setShowShadows },
                  ].map((o) => (
                    <button
                      key={o.id}
                      onClick={() => o.set(!o.state)}
                      data-testid={o.id}
                      aria-label={`Toggle ${o.label}`}
                      className="flex items-center justify-between px-2 py-1 rounded hover:bg-slate-800 text-slate-200 transition-colors text-left"
                    >
                      <span className="truncate mr-2">{o.label}</span>
                      <span
                        className={`text-[10px] font-bold ${
                          o.state ? "text-cyan-400" : "text-slate-600"
                        }`}
                      >
                        {o.state ? "ON" : "OFF"}
                      </span>
                    </button>
                  ))}

                  <div className="h-[1px] bg-slate-800 my-1" />

                  <div className="px-1 text-[10px] text-slate-400 uppercase font-semibold">
                    Target Render FPS
                  </div>
                  <select
                    value={qualityFps}
                    onChange={(e) => onQualityChange(Number(e.target.value))}
                    data-testid="viewport-fps-selector"
                    aria-label="Viewport Render Quality"
                    className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1 text-xs font-mono text-slate-200 focus:outline-none focus:border-cyan-500"
                  >
                    <option value={30}>30 FPS (Smooth Target)</option>
                    <option value={20}>20 FPS (Default)</option>
                    <option value={10}>10 FPS (Low CPU)</option>
                    <option value={0}>OFF (Paused)</option>
                  </select>
              </div>
            </div>

            {/* Snapshot Button */}
            <button
              onClick={handleTakeScreenshot}
              data-testid="viewport-snapshot-btn"
              aria-label="Capture high-resolution viewport snapshot"
              className="p-1 rounded-md bg-black/85 backdrop-blur-md border border-slate-800 hover:border-slate-700 text-slate-300 hover:text-cyan-400 transition-colors shadow-sm"
              title="Capture PNG Snapshot (S)"
            >
              <Camera size={15} />
            </button>



            {/* Help Button "?" */}
            <div className="relative">
              <button
                onClick={() => setShowHelpModal(!showHelpModal)}
                data-testid="viewport-btn-help"
                aria-label="Keyboard shortcuts and navigation help"
                aria-expanded={showHelpModal}
                className="p-1 rounded-md bg-black/85 backdrop-blur-md border border-slate-800 hover:border-slate-700 text-slate-300 hover:text-white transition-colors shadow-sm"
                title="Keyboard Shortcuts & Controls (?)"
              >
                <HelpCircle size={15} />
              </button>

              {showHelpModal && (
                <div
                  role="dialog"
                  data-testid="viewport-help-modal"
                  aria-label="Keyboard Shortcuts"
                  className="absolute right-0 mt-1.5 w-72 rounded-lg bg-black/95 backdrop-blur-md border border-slate-700 shadow-2xl p-3 flex flex-col gap-2 text-xs font-mono z-30"
                >
                  <div className="flex items-center justify-between pb-1 border-b border-slate-800 text-slate-200 font-bold">
                    <span className="flex items-center gap-1.5">
                      <HelpCircle size={13} className="text-cyan-400" />
                      KEYBOARD SHORTCUTS
                    </span>
                    <button
                      onClick={() => setShowHelpModal(false)}
                      aria-label="Close shortcuts modal"
                      className="text-slate-400 hover:text-white p-0.5"
                    >
                      <X size={12} />
                    </button>
                  </div>
                  <div className="grid grid-cols-2 gap-y-1.5 text-slate-300 text-[11px]">
                    <div><kbd className="px-1 py-0.5 bg-slate-800 rounded border border-slate-700 text-cyan-300">1</kbd>–<kbd className="px-1 py-0.5 bg-slate-800 rounded border border-slate-700 text-cyan-300">7</kbd></div>
                    <div className="text-slate-400">View Presets</div>
                    <div><kbd className="px-1 py-0.5 bg-slate-800 rounded border border-slate-700 text-cyan-300">F</kbd></div>
                    <div className="text-slate-400">Toggle Follow Pelvis</div>
                    <div><kbd className="px-1 py-0.5 bg-slate-800 rounded border border-slate-700 text-cyan-300">R</kbd></div>
                    <div className="text-slate-400">Reset View (Auto-frame)</div>
                    <div><kbd className="px-1 py-0.5 bg-slate-800 rounded border border-slate-700 text-cyan-300">Space</kbd></div>
                    <div className="text-slate-400">Pause / Resume</div>
                    <div><kbd className="px-1 py-0.5 bg-slate-800 rounded border border-slate-700 text-cyan-300">?</kbd></div>
                    <div className="text-slate-400">Toggle Help</div>
                    <div><kbd className="px-1 py-0.5 bg-slate-800 rounded border border-slate-700 text-cyan-300">Esc</kbd></div>
                    <div className="text-slate-400">Close Menus</div>
                  </div>
                  <div className="pt-2 border-t border-slate-800 text-[10px] text-slate-400">
                    <div>• Left Drag: Orbit camera</div>
                    <div>• Right Drag: Pan camera</div>
                    <div>• Wheel: Zoom in / out</div>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* 2. COLLAPSIBLE TELEMETRY DRAWER (Bottom-Left) — Closed by Default */}
        <div className="absolute bottom-3 left-3 z-10 pointer-events-auto flex flex-col gap-1.5">
          {!showTelemetryDrawer ? (
            <button
              onClick={() => setShowTelemetryDrawer(true)}
              data-testid="telemetry-drawer-toggle"
              aria-label="Open robot pose telemetry drawer"
              className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-black/85 backdrop-blur-md border border-slate-800 hover:border-slate-700 text-[11px] font-mono text-slate-300 hover:text-cyan-300 transition-colors shadow-md"
              title="Expand Real-time Telemetry Readout"
            >
              <Compass size={12} className="text-cyan-400" />
              <span>TELEMETRY</span>
              <ChevronUp size={12} className="text-slate-400" />
            </button>
          ) : (
            <div
              data-testid="telemetry-drawer"
              role="region"
              aria-label="Robot Pose Telemetry"
              className="flex flex-col gap-1.5 p-3 rounded-lg bg-black/90 backdrop-blur-md border border-slate-700/80 shadow-2xl text-[11px] font-mono max-w-xs z-20 animate-in fade-in duration-150"
            >
              <div className="flex items-center justify-between pb-1 border-b border-slate-800 text-slate-400">
                <span className="font-bold text-slate-200 flex items-center gap-1.5">
                  <Compass size={12} className="text-cyan-400" /> POSE TELEMETRY
                </span>
                <button
                  onClick={() => setShowTelemetryDrawer(false)}
                  aria-label="Collapse telemetry drawer"
                  className="text-slate-400 hover:text-white p-0.5"
                >
                  <ChevronDown size={12} />
                </button>
              </div>
              <div className="grid grid-cols-3 gap-1 text-slate-300">
                <div>
                  X: <span ref={poseXRef}>{(telemetry?.torso_pos?.[0] || 0).toFixed(2)}</span>m
                </div>
                <div>
                  Y: <span ref={poseYRef}>{(telemetry?.torso_pos?.[1] || 0).toFixed(2)}</span>m
                </div>
                <div>
                  Z:{" "}
                  <span
                    ref={poseZRef}
                    className={hasFallen ? "text-red-400 font-bold" : "text-emerald-400 font-bold"}
                  >
                    {pelvisHeight.toFixed(3)}
                  </span>
                  m
                </div>
              </div>
              <div className="grid grid-cols-3 gap-1 text-slate-400 text-[10px]">
                <div>
                  R: <span ref={poseRollRef}>{(telemetry?.torso_euler_deg?.[0] || 0).toFixed(1)}</span>°
                </div>
                <div>
                  P: <span ref={posePitchRef}>{(telemetry?.torso_euler_deg?.[1] || 0).toFixed(1)}</span>°
                </div>
                <div>
                  Y: <span ref={poseYawRef}>{(telemetry?.torso_euler_deg?.[2] || 0).toFixed(1)}</span>°
                </div>
              </div>
              <div className="pt-1 text-[10px] text-slate-500 border-t border-slate-800/80">
                Left drag: Orbit • Right drag: Pan • Wheel: Zoom
              </div>
            </div>
          )}
        </div>

        {/* 3. HEAD CAMERA PiP INSET (Bottom-Right) — OFF by default, Forward-looking */}
        {showHeadPip && (
          <div
            data-testid="head-camera-pip-container"
            className="absolute bottom-3 right-3 w-44 h-32 rounded-lg border border-cyan-500/50 bg-black/95 shadow-2xl overflow-hidden z-10 flex flex-col pointer-events-auto"
          >
            <div className="flex items-center justify-between px-2 py-0.5 bg-cyan-950/80 border-b border-cyan-500/30 text-[10px] font-mono text-cyan-300">
              <span className="flex items-center gap-1 font-bold">
                <Eye size={10} /> HEAD CAMERA (PiP)
              </span>
              <div className="flex items-center gap-1.5">
                <span className="text-[9px] text-cyan-400/80">65° FOV</span>
                <button
                  onClick={() => setShowHeadPip(false)}
                  data-testid="head-pip-close-btn"
                  aria-label="Close head camera PiP"
                  className="text-cyan-400 hover:text-white p-0.5"
                >
                  <X size={10} />
                </button>
              </div>
            </div>
            <canvas ref={pipContainerRef} width={176} height={120} className="w-full flex-1 object-cover bg-black" />
          </div>
        )}

        {/* 4. Loading Indicator */}
        {!modelLoaded && (
          <div className="absolute inset-0 flex flex-col items-center justify-center bg-black/60 backdrop-blur z-20">
            <div className="w-8 h-8 border-2 border-cyan-400 border-t-transparent rounded-full animate-spin mb-3" />
            <span className="font-mono text-xs text-cyan-300 tracking-wide">{loadProgress}</span>
          </div>
        )}
      </div>
    );
  }
);
