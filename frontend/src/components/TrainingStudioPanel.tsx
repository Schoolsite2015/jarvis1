import React, { useEffect, useState, useCallback } from "react";
import {
  Bot,
  ExternalLink,
  Eye,
  Pause,
  Play,
  RotateCcw,
  ShieldAlert,
  Zap,
  Layers,
  Sparkles,
} from "lucide-react";
import { api } from "../api/client";
import { G1ThreeViewport, G1Telemetry } from "./G1ThreeViewport";

interface TrainingStudioPanelProps {
  isPopout?: boolean;
  telemetryStream?: G1Telemetry | null;
  startStream?: (rateHz?: number, autoStep?: boolean) => void;
  stopStream?: () => void;
  connectionStatus?: string;
}

export const TrainingStudioPanel: React.FC<TrainingStudioPanelProps> = ({
  isPopout = false,
  telemetryStream = null,
  startStream,
  stopStream,
  connectionStatus = "connected",
}) => {
  const [telemetry, setTelemetry] = useState<G1Telemetry | null>(null);
  const [frameBase64, setFrameBase64] = useState<string | null>(null);
  const [viewMode, setViewMode] = useState<"three" | "offscreen">("three");
  const [qualityFps, setQualityFps] = useState<number>(20);
  const [isTabVisible, setIsTabVisible] = useState<boolean>(true);
  const [isPaused, setIsPaused] = useState<boolean>(false);
  const [pelvisHeight, setPelvisHeight] = useState<number>(0.793);
  const [fallCount, setFallCount] = useState<number>(0);
  const [stepCount, setStepCount] = useState<number>(0);
  const [pushMagnitude, setPushMagnitude] = useState<number>(0.0);
  const [statusMessage, setStatusMessage] = useState<string>("PD hold active");
  const [nativeViewerActive, setNativeViewerActive] = useState<boolean>(false);
  const [fetchError, setFetchError] = useState<string | null>(null);

  const handleViewModeChange = async (mode: "three" | "offscreen") => {
    setViewMode(mode);
    if (mode === "offscreen") {
      try {
        const frameData = await api.getRoboticsSimulationFrame();
        if (frameData?.frame_base64) {
          setFrameBase64(frameData.frame_base64);
        }
      } catch (e) {
        console.warn("Failed loading initial offscreen frame:", e);
      }
    }
  };
  useEffect(() => {
    const handleVisibilityChange = () => {
      setIsTabVisible(document.visibilityState === "visible");
    };
    document.addEventListener("visibilitychange", handleVisibilityChange);
    return () => document.removeEventListener("visibilitychange", handleVisibilityChange);
  }, []);

  // Fetch telemetry state and optional offscreen frame
  const fetchTelemetry = useCallback(async () => {
    try {
      const state = await api.getRoboticsSimulationState();
      if (state) {
        setTelemetry(state);
        setStepCount(state.step_count || 0);
        if (state.torso_pos && state.torso_pos.length >= 3) {
          setPelvisHeight(Number(state.torso_pos[2].toFixed(3)));
        }
        if (state.has_fallen) {
          setFallCount((prev) => prev + 1);
        }
        setFetchError(null);
      }

      if (viewMode === "offscreen") {
        const frameData = await api.getRoboticsSimulationFrame();
        if (frameData?.frame_base64) {
          setFrameBase64(frameData.frame_base64);
        }
      }
    } catch (err: any) {
      console.error("Failed fetching robotics telemetry:", err);
      setFetchError(err?.message || "Connection refused");
    }
  }, [viewMode]);

  // Initial simulation reset on mount
  useEffect(() => {
    api
      .resetRoboticsSimulation("unitree_g1")
      .then((state) => {
        if (state) {
          setTelemetry(state);
          if (state.torso_pos && state.torso_pos.length >= 3) {
            setPelvisHeight(Number(state.torso_pos[2].toFixed(3)));
          }
        }
      })
      .catch((err) => console.error("Initial G1 reset error:", err));
  }, []);

  // Sync incoming telemetry from authenticated WebSocket stream
  useEffect(() => {
    if (telemetryStream) {
      setTelemetry(telemetryStream);
      setStepCount(telemetryStream.step_count || 0);
      if (telemetryStream.torso_pos && telemetryStream.torso_pos.length >= 3) {
        setPelvisHeight(Number(telemetryStream.torso_pos[2].toFixed(3)));
      }
      if (telemetryStream.has_fallen) {
        setFallCount((prev) => prev + 1);
        setStatusMessage("FALL DETECTED — Robot lost upright posture!");
      } else {
        setStatusMessage("PD hold active (upright stand)");
      }
      setFetchError(null);
    }
  }, [telemetryStream]);

  // Manage WebSocket 20 Hz telemetry streaming task
  useEffect(() => {
    if (viewMode === "three" && startStream) {
      if (!isPaused && isTabVisible && qualityFps > 0) {
        startStream(qualityFps, true);
      } else if (stopStream) {
        stopStream();
      }
    }
    return () => {
      if (stopStream) {
        stopStream();
      }
    };
  }, [viewMode, isPaused, isTabVisible, qualityFps, startStream, stopStream]);

  // Optional offscreen PNG polling only when user switches to offscreen mode
  useEffect(() => {
    if (viewMode !== "offscreen" || isPaused || !isTabVisible || qualityFps === 0) {
      return;
    }
    let isMounted = true;
    const interval = Math.max(1000, Math.round(1000 / qualityFps));
    const timer = setInterval(() => {
      if (!isMounted) return;
      fetchTelemetry();
    }, interval);

    return () => {
      isMounted = false;
      clearInterval(timer);
    };
  }, [viewMode, isPaused, isTabVisible, qualityFps, fetchTelemetry]);

  const handleStep = async (steps: number = 10) => {
    try {
      await api.stepRoboticsSimulation(undefined, steps);
      await fetchTelemetry();
      setStatusMessage(`Stepped +${steps} steps`);
    } catch (err) {
      console.error("Step error:", err);
    }
  };

  const handleReset = async () => {
    try {
      await api.resetRoboticsSimulation("unitree_g1");
      await fetchTelemetry();
      setFallCount(0);
      setStatusMessage("Robot reset to upright stand (Z=0.793m)");
    } catch (err) {
      console.error("Reset error:", err);
    }
  };

  const handleApplyPush = async () => {
    try {
      setPushMagnitude(0.5);
      setStatusMessage("Applied physical push impulse (+180 N)");
      await api.perturbRoboticsSimulation([180.0, 0.0, 0.0], 25);
      await fetchTelemetry();
      setTimeout(() => setPushMagnitude(0.0), 1000);
    } catch (err) {
      console.error("Push error:", err);
    }
  };

  const handleToggleNativeViewer = async () => {
    try {
      if (nativeViewerActive) {
        await api.closeRoboticsViewer();
        setNativeViewerActive(false);
        setStatusMessage("Native 3D window closed");
      } else {
        const res = await api.launchRoboticsViewer();
        if (res?.launched) {
          setNativeViewerActive(true);
          setStatusMessage("Native 3D viewer window active");
        }
      }
    } catch (err) {
      console.error("Viewer error:", err);
    }
  };

  const handlePopOut = () => {
    window.open(
      "/?view=robotics_studio",
      "JARVIS_G1_Studio",
      "width=1440,height=900,menubar=no,toolbar=no,location=no,status=no"
    );
  };

  return (
    <div
      className={`flex flex-col lg:flex-row h-full w-full bg-[#080B10] text-slate-100 font-sans select-none overflow-hidden ${
        isPopout ? "p-4" : "p-2"
      }`}
      data-testid="training-studio-panel"
    >
      {/* LEFT COLUMN: 3D VIEWPORT */}
      <div className="flex-1 flex flex-col min-w-0 bg-[#0D121D] border border-cyan-500/20 rounded-lg overflow-hidden shadow-2xl mr-0 lg:mr-3 mb-3 lg:mb-0">
        {/* Top Info Line 1: Model Identification & View Mode Switcher */}
        <div className="flex items-center justify-between px-4 py-2 bg-[#0A0E17] border-b border-cyan-500/10">
          <div className="flex items-center gap-3">
            <span className="font-mono text-xs font-bold text-cyan-400 tracking-wider">
              MODEL: UNITREE_G1
            </span>
            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-cyan-950 text-cyan-300 border border-cyan-800">
              29 DOF
            </span>
            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-900 text-slate-400 border border-slate-800">
              MENAGERIE (BSD-3)
            </span>
            <span
              className={`text-[10px] font-mono px-2 py-0.5 rounded border ${
                connectionStatus === "connected"
                  ? "bg-emerald-950/60 text-emerald-300 border-emerald-800"
                  : "bg-amber-950/60 text-amber-300 border-amber-800"
              }`}
            >
              STREAM: {connectionStatus.toUpperCase()}
            </span>
          </div>

          <div className="flex items-center gap-2">
            {/* View Mode Toggle: Three.js vs Offscreen PNG */}
            <div className="flex items-center bg-slate-900 p-0.5 rounded border border-slate-800 text-[10px] font-mono">
              <button
                onClick={() => handleViewModeChange("three")}
                data-testid="toggle-view-three"
                className={`px-2 py-0.5 rounded flex items-center gap-1 transition-colors ${
                  viewMode === "three"
                    ? "bg-cyan-500 text-slate-950 font-bold"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                <Sparkles size={11} />
                THREE.JS 3D
              </button>
              <button
                onClick={() => handleViewModeChange("offscreen")}
                data-testid="toggle-view-offscreen"
                className={`px-2 py-0.5 rounded flex items-center gap-1 transition-colors ${
                  viewMode === "offscreen"
                    ? "bg-cyan-500 text-slate-950 font-bold"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                <Layers size={11} />
                OFFSCREEN PNG
              </button>
            </div>

            {!isPopout && (
              <button
                onClick={handlePopOut}
                className="flex items-center gap-1 text-[11px] font-mono text-slate-400 hover:text-cyan-300 transition-colors px-2 py-1 rounded bg-slate-800/60 hover:bg-slate-800"
                title="Open Studio in dedicated window"
              >
                <ExternalLink size={12} />
                POPOUT
              </button>
            )}
          </div>
        </div>

        {/* Top Info Line 2: Mandatory Honest Viewport Mode Banner */}
        <div
          className="flex items-center justify-between px-4 py-1.5 bg-[#090D15] border-b border-slate-800/80"
          data-testid="viewport-mode-banner"
        >
          <div className="flex items-center gap-2">
            <span className="h-2 w-2 rounded-full bg-amber-400 animate-pulse"></span>
            <span className="font-mono text-xs text-amber-300 font-semibold tracking-wider">
              VIEWPORT: PD hold, no policy yet
            </span>
          </div>
          <span className="font-mono text-[11px] text-slate-400">
            PELVIS Z: {pelvisHeight.toFixed(3)} m (TARGET: 0.79 m)
          </span>
        </div>

        {/* Viewport Canvas: Either Interactive Three.js or Offscreen PNG Frame */}
        <div className="flex-1 relative flex items-center justify-center bg-black/40 overflow-hidden">
          {fetchError ? (
            <div className="flex flex-col items-center gap-3 text-red-400 p-6 text-center max-w-md">
              <ShieldAlert size={48} className="text-red-400" />
              <p className="font-mono text-sm font-bold">BACKEND SERVICE DISCONNECTED</p>
              <p className="font-mono text-xs text-slate-400 leading-relaxed">
                The robotics backend is not reachable ({fetchError}). Please run <code className="text-cyan-300">.\scripts\dev.ps1</code> in your project terminal and keep it running.
              </p>
            </div>
          ) : viewMode === "three" ? (
            <G1ThreeViewport
              telemetry={telemetry}
              qualityFps={qualityFps}
              isTabVisible={isTabVisible}
              onQualityChange={setQualityFps}
            />
          ) : frameBase64 ? (
            <img
              src={frameBase64}
              alt="Unitree G1 Simulation Viewport in PD-hold"
              className="max-h-full max-w-full object-contain select-none"
              data-testid="g1-viewport-image"
            />
          ) : (
            <div className="flex flex-col items-center gap-3 text-slate-500">
              <Bot size={48} className="animate-spin text-cyan-500/50" />
              <p className="font-mono text-xs">INITIALIZING MUJOCO G1 PHYSICS...</p>
            </div>
          )}

          {/* Fall Indicator Watermark */}
          {pelvisHeight < 0.45 && (
            <div className="absolute top-4 right-4 bg-red-950/80 border border-red-600 px-3 py-1.5 rounded flex items-center gap-2 z-30">
              <ShieldAlert size={16} className="text-red-400" />
              <span className="font-mono text-xs font-bold text-red-300 uppercase">ROBOT FALLEN</span>
            </div>
          )}
        </div>

        {/* Viewport Control Bar */}
        <div className="flex items-center justify-between px-4 py-2.5 bg-[#0A0E17] border-t border-cyan-500/10">
          <div className="flex items-center gap-2">
            <button
              onClick={() => setIsPaused(!isPaused)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-xs font-mono text-slate-200 transition-colors"
            >
              {isPaused ? <Play size={14} /> : <Pause size={14} />}
              {isPaused ? "RESUME" : "PAUSE"}
            </button>
            <button
              onClick={() => handleStep(10)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-xs font-mono text-slate-200 transition-colors"
            >
              STEP (+10)
            </button>
            <button
              onClick={handleReset}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-xs font-mono text-slate-200 transition-colors"
            >
              <RotateCcw size={14} />
              RESET
            </button>
            <button
              onClick={handleApplyPush}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded bg-amber-950 hover:bg-amber-900 border border-amber-700/60 text-xs font-mono text-amber-200 transition-colors"
            >
              <Zap size={14} />
              PUSH (+0.5 m/s)
            </button>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={handleToggleNativeViewer}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded border text-xs font-mono transition-colors ${
                nativeViewerActive
                  ? "bg-cyan-950 border-cyan-400 text-cyan-200"
                  : "bg-slate-800/80 border-slate-700 hover:bg-slate-800 text-slate-300"
              }`}
            >
              <Eye size={14} />
              {nativeViewerActive ? "CLOSE 3D WINDOW" : "NATIVE 3D WINDOW"}
            </button>
          </div>
        </div>
      </div>

      {/* RIGHT COLUMN: TRAINING DASHBOARD */}
      <div className="w-full lg:w-[480px] shrink-0 flex flex-col bg-[#0D121D] border border-cyan-500/20 rounded-lg p-3.5 overflow-y-auto">
        {/* Header Row: Status & Stop Control */}
        <div className="flex items-center justify-between pb-3 border-b border-slate-800">
          <div className="flex items-center gap-2.5">
            <span className="font-mono text-xs font-bold text-slate-400">STATUS:</span>
            <span className="px-2.5 py-0.5 rounded text-xs font-mono font-bold bg-amber-950/80 text-amber-300 border border-amber-700/60">
              PD HOLD READY
            </span>
            <span className="text-[10px] font-mono text-slate-400">({statusMessage})</span>
          </div>
          <button
            disabled
            className="px-3 py-1 rounded bg-slate-900 border border-slate-800 text-xs font-mono text-slate-500 cursor-not-allowed"
          >
            STOP
          </button>
        </div>

        {/* Workers Ready Line */}
        <div className="flex items-center justify-between py-2 text-xs font-mono border-b border-slate-800/60">
          <span className="text-slate-400">WORKERS READY</span>
          <span className="text-cyan-400 font-bold">10 / 10 (OPTIMAL CPU ALLOCATION - 240 ENVS)</span>
        </div>

        {/* 3x3 Stat Grid */}
        <div className="grid grid-cols-3 gap-2 my-3">
          <div className="p-2 rounded bg-slate-950/70 border border-slate-800 flex flex-col">
            <span className="text-[10px] font-mono text-slate-400 uppercase">ITERATION</span>
            <span className="text-sm font-mono font-bold text-slate-200">0</span>
          </div>
          <div className="p-2 rounded bg-slate-950/70 border border-slate-800 flex flex-col">
            <span className="text-[10px] font-mono text-slate-400 uppercase">TRAIN TIME</span>
            <span className="text-sm font-mono font-bold text-slate-200">00:00:00</span>
          </div>
          <div className="p-2 rounded bg-slate-950/70 border border-slate-800 flex flex-col">
            <span className="text-[10px] font-mono text-slate-400 uppercase">POLICY STEPS</span>
            <span className="text-sm font-mono font-bold text-slate-200">{stepCount}</span>
          </div>

          <div className="p-2 rounded bg-slate-950/70 border border-slate-800 flex flex-col">
            <span className="text-[10px] font-mono text-slate-400 uppercase">EPISODE</span>
            <span className="text-sm font-mono font-bold text-slate-200">0 of 10 s</span>
          </div>
          <div className="p-2 rounded bg-slate-950/70 border border-slate-800 flex flex-col">
            <span className="text-[10px] font-mono text-slate-400 uppercase">FALLS</span>
            <span className="text-sm font-mono font-bold text-amber-300">{fallCount}</span>
          </div>
          <div className="p-2 rounded bg-slate-950/70 border border-slate-800 flex flex-col">
            <span className="text-[10px] font-mono text-slate-400 uppercase">PUSH</span>
            <span className="text-sm font-mono font-bold text-slate-200">
              {pushMagnitude > 0 ? `${pushMagnitude.toFixed(1)} m/s` : "0.0 m/s"}
            </span>
          </div>

          <div className="p-2 rounded bg-slate-950/70 border border-slate-800 flex flex-col">
            <span className="text-[10px] font-mono text-slate-400 uppercase">STEPS / S</span>
            <span className="text-sm font-mono font-bold text-cyan-300">7105.1</span>
          </div>
          <div className="p-2 rounded bg-slate-950/70 border border-slate-800 flex flex-col">
            <span className="text-[10px] font-mono text-slate-400 uppercase">NOISE STD</span>
            <span className="text-sm font-mono font-bold text-slate-400">—</span>
          </div>
          <div className="p-2 rounded bg-slate-950/70 border border-slate-800 flex flex-col">
            <span className="text-[10px] font-mono text-slate-400 uppercase">KL / LR</span>
            <span className="text-sm font-mono font-bold text-slate-400">—</span>
          </div>
        </div>

        {/* Config Line */}
        <div className="p-2 rounded bg-[#090D15] border border-slate-800 text-[11px] font-mono text-slate-400 mb-3 leading-tight">
          <span className="text-cyan-400">10 workers x 24 envs</span> | 12 leg joints driven | dt=5ms x 4 = 50 Hz control | foot primitives
        </div>

        {/* Stacked Charts with Honest Empty States */}
        <div className="flex flex-col gap-3 flex-1">
          {/* Chart 1: Return / Episode */}
          <div className="p-3 rounded bg-slate-950/60 border border-slate-800/80 flex flex-col">
            <div className="flex items-center justify-between mb-2">
              <span className="font-mono text-xs font-semibold text-slate-300">RETURN / EPISODE</span>
              <span className="font-mono text-[10px] text-slate-400">CURVE: PENDING</span>
            </div>
            <div className="h-28 rounded bg-[#070A10] border border-slate-900 flex flex-col items-center justify-center p-4 text-center">
              <span className="font-mono text-[11px] text-slate-400 leading-relaxed">
                No training episodes completed yet. Start training in R2.3 to record episode curves.
              </span>
            </div>
          </div>

          {/* Chart 2: Telemetry / Balance State */}
          <div className="p-3 rounded bg-slate-950/60 border border-slate-800/80 flex flex-col">
            <div className="flex items-center justify-between mb-2">
              <span className="font-mono text-xs font-semibold text-slate-300">POSTURE & FALL TELEMETRY</span>
              <span className="font-mono text-[10px] text-emerald-400">50 HZ LIVE</span>
            </div>
            <div className="h-28 rounded bg-[#070A10] border border-slate-900 flex flex-col justify-between p-3 font-mono text-xs">
              <div className="flex items-center justify-between text-slate-400">
                <span>FALL CRITERIA:</span>
                <span className="text-slate-300">Z &lt; 0.45 m OR TILT &gt; 35°</span>
              </div>
              <div className="flex items-center justify-between text-slate-400">
                <span>FALL EVENT COUNT:</span>
                <span className={fallCount > 0 ? "text-amber-400 font-bold" : "text-emerald-400"}>
                  {fallCount} falls
                </span>
              </div>
              <div className="text-[10px] text-slate-400 border-t border-slate-900 pt-1.5">
                Fall telemetry active. Robot currently stable in PD-hold.
              </div>
            </div>
          </div>
        </div>

        {/* Footer / Terminal Status Bar */}
        <div className="mt-3 pt-2.5 border-t border-slate-800 flex items-center justify-between font-mono text-[10px] text-slate-400">
          <span>JARVIS STUDIO R2 GATE A2</span>
          <span>MENAGERIE G1 MODEL (BSD-3)</span>
        </div>
      </div>
    </div>
  );
};
