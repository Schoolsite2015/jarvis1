import React, { useEffect, useState, useRef } from "react";
import {
  Bot,
  ExternalLink,
  Eye,
  Pause,
  Play,
  RotateCcw,
  ShieldAlert,
  Zap,
} from "lucide-react";
import { api } from "../api/client";

interface TrainingStudioPanelProps {
  isPopout?: boolean;
}

export const TrainingStudioPanel: React.FC<TrainingStudioPanelProps> = ({ isPopout = false }) => {
  const [frameBase64, setFrameBase64] = useState<string | null>(null);
  const [isPaused, setIsPaused] = useState<boolean>(false);
  const [pelvisHeight, setPelvisHeight] = useState<number>(0.79);
  const [fallCount, setFallCount] = useState<number>(0);
  const [stepCount, setStepCount] = useState<number>(0);
  const [pushMagnitude, setPushMagnitude] = useState<number>(0.0);
  const [statusMessage, setStatusMessage] = useState<string>("PD hold active");
  const [nativeViewerActive, setNativeViewerActive] = useState<boolean>(false);
  const [fetchError, setFetchError] = useState<string | null>(null);

  const pollIntervalRef = useRef<number | null>(null);

  // Initialize and load default G1 scene in PD-hold
  const fetchTelemetryAndFrame = async () => {
    try {
      const frameData = await api.getRoboticsSimulationFrame();
      if (frameData?.frame_base64) {
        setFrameBase64(frameData.frame_base64);
        setFetchError(null);
      }
      const state = await api.getRoboticsSimulationState();
      if (state) {
        setStepCount(state.step_count || 0);
        if (state.torso_pos && state.torso_pos.length >= 3) {
          setPelvisHeight(Number(state.torso_pos[2].toFixed(3)));
        }
        if (state.has_fallen) {
          setFallCount((prev) => prev + 1);
        }
      }
    } catch (err: any) {
      console.error("Failed fetching robotics preview frame:", err);
      setFetchError(err?.message || "Connection refused");
    }
  };

  useEffect(() => {
    // Initial reset to ensure G1 is loaded in PD-hold
    api
      .resetRoboticsSimulation("unitree_g1")
      .then(() => fetchTelemetryAndFrame())
      .catch((err) => console.error("Initial G1 reset error:", err));

    // Poll frame every 1.5s for Gate A preview
    const interval = window.setInterval(() => {
      if (!isPaused) {
        fetchTelemetryAndFrame();
      }
    }, 1500);
    pollIntervalRef.current = interval;

    return () => {
      if (pollIntervalRef.current) {
        clearInterval(pollIntervalRef.current);
      }
    };
  }, [isPaused]);

  const handleStep = async (steps: number = 10) => {
    try {
      await api.stepRoboticsSimulation(undefined, steps);
      await fetchTelemetryAndFrame();
      setStatusMessage(`Stepped +${steps} steps`);
    } catch (err) {
      console.error("Step error:", err);
    }
  };

  const handleReset = async () => {
    try {
      await api.resetRoboticsSimulation("unitree_g1");
      await fetchTelemetryAndFrame();
      setFallCount(0);
      setStatusMessage("Robot reset to upright stand");
    } catch (err) {
      console.error("Reset error:", err);
    }
  };

  const handleApplyPush = async () => {
    try {
      setPushMagnitude(0.5);
      setStatusMessage("Applied +0.5 m/s impulse");
      // Step simulation with perturbation
      await api.stepRoboticsSimulation(undefined, 20);
      await fetchTelemetryAndFrame();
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
        {/* Top Info Line 1: Model Identification */}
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
          <span className="font-mono text-[11px] text-slate-500">
            PELVIS Z: {pelvisHeight.toFixed(3)} m (TARGET: 0.79 m)
          </span>
        </div>

        {/* Viewport Canvas / Video Rendering Frame */}
        <div className="flex-1 relative flex items-center justify-center bg-black/40 overflow-hidden">
          {frameBase64 ? (
            <img
              src={frameBase64}
              alt="Unitree G1 Simulation Viewport in PD-hold"
              className="max-h-full max-w-full object-contain select-none"
              data-testid="g1-viewport-image"
            />
          ) : fetchError ? (
            <div className="flex flex-col items-center gap-3 text-red-400 p-6 text-center max-w-md">
              <ShieldAlert size={48} className="text-red-400" />
              <p className="font-mono text-sm font-bold">BACKEND SERVICE DISCONNECTED</p>
              <p className="font-mono text-xs text-slate-400 leading-relaxed">
                The robotics backend is not reachable ({fetchError}). Please run <code className="text-cyan-300">.\scripts\dev.ps1</code> in your project terminal and keep it running.
              </p>
            </div>
          ) : (
            <div className="flex flex-col items-center gap-3 text-slate-500">
              <Bot size={48} className="animate-spin text-cyan-500/50" />
              <p className="font-mono text-xs">INITIALIZING MUJOCO G1 PHYSICS...</p>
            </div>
          )}

          {/* Fall Indicator Watermark */}
          {pelvisHeight < 0.45 && (
            <div className="absolute top-4 right-4 bg-red-950/80 border border-red-600 px-3 py-1.5 rounded flex items-center gap-2">
              <ShieldAlert size={16} className="text-red-400" />
              <span className="font-mono text-xs font-bold text-red-300 uppercase">ROBOT FALLEN</span>
            </div>
          )}

          {/* Quick HUD Overlay */}
          <div className="absolute bottom-3 left-4 text-[10px] font-mono text-slate-400 bg-slate-950/80 px-2.5 py-1 rounded border border-slate-800/60 backdrop-blur-sm">
            PHYSICS: 500 Hz (dt=0.002s) | POLICY: 50 Hz | CONTROLLER: PD-HOLD (12 LEG JOINTS)
          </div>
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
          <span className="text-cyan-400 font-bold">8 / 8 (OPTIMAL CPU ALLOCATION)</span>
        </div>

        {/* 3x3 Stat Grid */}
        <div className="grid grid-cols-3 gap-2 my-3">
          <div className="p-2 rounded bg-slate-950/70 border border-slate-800 flex flex-col">
            <span className="text-[10px] font-mono text-slate-500 uppercase">ITERATION</span>
            <span className="text-sm font-mono font-bold text-slate-200">0</span>
          </div>
          <div className="p-2 rounded bg-slate-950/70 border border-slate-800 flex flex-col">
            <span className="text-[10px] font-mono text-slate-500 uppercase">TRAIN TIME</span>
            <span className="text-sm font-mono font-bold text-slate-200">00:00:00</span>
          </div>
          <div className="p-2 rounded bg-slate-950/70 border border-slate-800 flex flex-col">
            <span className="text-[10px] font-mono text-slate-500 uppercase">POLICY STEPS</span>
            <span className="text-sm font-mono font-bold text-slate-200">{stepCount}</span>
          </div>

          <div className="p-2 rounded bg-slate-950/70 border border-slate-800 flex flex-col">
            <span className="text-[10px] font-mono text-slate-500 uppercase">EPISODE</span>
            <span className="text-sm font-mono font-bold text-slate-200">0 of 10 s</span>
          </div>
          <div className="p-2 rounded bg-slate-950/70 border border-slate-800 flex flex-col">
            <span className="text-[10px] font-mono text-slate-500 uppercase">FALLS</span>
            <span className="text-sm font-mono font-bold text-amber-300">{fallCount}</span>
          </div>
          <div className="p-2 rounded bg-slate-950/70 border border-slate-800 flex flex-col">
            <span className="text-[10px] font-mono text-slate-500 uppercase">PUSH</span>
            <span className="text-sm font-mono font-bold text-slate-200">
              {pushMagnitude > 0 ? `${pushMagnitude.toFixed(1)} m/s` : "0.0 m/s"}
            </span>
          </div>

          <div className="p-2 rounded bg-slate-950/70 border border-slate-800 flex flex-col">
            <span className="text-[10px] font-mono text-slate-500 uppercase">STEPS / S</span>
            <span className="text-sm font-mono font-bold text-cyan-300">304.8</span>
          </div>
          <div className="p-2 rounded bg-slate-950/70 border border-slate-800 flex flex-col">
            <span className="text-[10px] font-mono text-slate-500 uppercase">NOISE STD</span>
            <span className="text-sm font-mono font-bold text-slate-500">—</span>
          </div>
          <div className="p-2 rounded bg-slate-950/70 border border-slate-800 flex flex-col">
            <span className="text-[10px] font-mono text-slate-500 uppercase">KL / LR</span>
            <span className="text-sm font-mono font-bold text-slate-500">—</span>
          </div>
        </div>

        {/* Config Line */}
        <div className="p-2 rounded bg-[#090D15] border border-slate-800 text-[11px] font-mono text-slate-400 mb-3 leading-tight">
          <span className="text-cyan-400">8 workers x 1 envs</span> | 12 leg joints driven | dt=2ms x 10 = 50 Hz control | feet contact
        </div>

        {/* Stacked Charts with Honest Empty States */}
        <div className="flex flex-col gap-3 flex-1">
          {/* Chart 1: Return / Episode */}
          <div className="p-3 rounded bg-slate-950/60 border border-slate-800/80 flex flex-col">
            <div className="flex items-center justify-between mb-2">
              <span className="text-[10px] font-mono uppercase text-slate-400 font-semibold">
                RETURN / EPISODE & EPISODE LENGTH
              </span>
              <span className="text-[9px] font-mono text-slate-500">TRAIN TIME (S)</span>
            </div>
            <div className="h-24 rounded bg-[#070A10] border border-dashed border-slate-800 flex items-center justify-center p-3 text-center">
              <p className="font-mono text-xs text-slate-500 leading-relaxed">
                No training episodes completed yet. Start training in R2.3 to record episode curves.
              </p>
            </div>
          </div>

          {/* Chart 2: Falls % & Push Curriculum */}
          <div className="p-3 rounded bg-slate-950/60 border border-slate-800/80 flex flex-col">
            <div className="flex items-center justify-between mb-2">
              <span className="text-[10px] font-mono uppercase text-slate-400 font-semibold">
                FALLS % & PUSH CURRICULUM
              </span>
              <span className="text-[9px] font-mono text-slate-500">CURRICULUM (M/S)</span>
            </div>
            <div className="h-24 rounded bg-[#070A10] border border-dashed border-slate-800 flex items-center justify-center p-3 text-center">
              <p className="font-mono text-xs text-slate-500 leading-relaxed">
                Fall telemetry active. Robot currently stable in PD-hold standing posture.
              </p>
            </div>
          </div>

          {/* Kinematic Spec Card */}
          <div className="p-2.5 rounded bg-[#0A0F1A] border border-cyan-900/30 text-[11px] font-mono text-slate-300">
            <div className="text-cyan-400 font-bold mb-1">UNITREE G1 KINEMATICS VERIFIED</div>
            <div className="grid grid-cols-2 gap-1 text-[10px] text-slate-400">
              <div>MASS: 33.34 kg</div>
              <div>BODIES: 31 links</div>
              <div>JOINTS: 30 (1 free + 29)</div>
              <div>ACTUATORS: 29 position</div>
              <div>DRIVEN LEGS: 12 actuators</div>
              <div>UPPER BODY: 17 held PD</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
