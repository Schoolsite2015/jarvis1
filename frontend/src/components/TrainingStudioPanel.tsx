import React, { useEffect, useState, useCallback, useRef } from "react";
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
  AlertTriangle,
  Loader2,
  Camera,
  Video,
  Copy,
  Check,
} from "lucide-react";
import { api } from "../api/client";
import {
  G1ThreeViewport,
  G1Telemetry,
  G1ThreeViewportHandle,
  FallFrameSnapshot,
} from "./G1ThreeViewport";
import { Button, Chip } from "./ui";

interface TrainingStudioPanelProps {
  isPopout?: boolean;
  telemetryStream?: G1Telemetry | null;
  startStream?: (rateHz?: number, autoStep?: boolean) => void;
  stopStream?: () => void;
  connectionStatus?: string;
}

interface TelemetryEventLog {
  id: number;
  time: string;
  level: "info" | "warn" | "error";
  text: string;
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
  const [qualityFps, setQualityFps] = useState<number>(30);
  const [isTabVisible, setIsTabVisible] = useState<boolean>(true);
  const [isPaused, setIsPaused] = useState<boolean>(false);
  const [pelvisHeight, setPelvisHeight] = useState<number>(0.793);
  const [fallCount, setFallCount] = useState<number>(0);
  const [stepCount, setStepCount] = useState<number>(0);
  const [pushMagnitude, setPushMagnitude] = useState<number>(0.0);
  const [statusMessage, setStatusMessage] = useState<string>("PD hold active (upright stand)");
  const [nativeViewerActive, setNativeViewerActive] = useState<boolean>(false);
  const [fetchError, setFetchError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const [isStepping, setIsStepping] = useState<boolean>(false);
  const [isResetting, setIsResetting] = useState<boolean>(false);
  const [isPushing, setIsPushing] = useState<boolean>(false);

  const viewportRef = useRef<G1ThreeViewportHandle | null>(null);
  const [recordedFall, setRecordedFall] = useState<FallFrameSnapshot[] | null>(null);
  const [isReplaying, setIsReplaying] = useState<boolean>(false);
  const [replayFrameIdx, setReplayFrameIdx] = useState<number>(0);
  const [replaySpeed, setReplaySpeed] = useState<number>(0.5);
  const [replayPlaying, setReplayPlaying] = useState<boolean>(false);
  const [isRecording, setIsRecording] = useState<boolean>(false);

  const [events, setEvents] = useState<TelemetryEventLog[]>([]);
  const [logFilter, setLogFilter] = useState<"all" | "warn" | "error">("all");
  const [autoScrollLogs, setAutoScrollLogs] = useState<boolean>(true);
  const [copiedLogs, setCopiedLogs] = useState<boolean>(false);
  const logContainerRef = useRef<HTMLDivElement | null>(null);
  const nextEventId = useRef<number>(1);

  const appendEvent = useCallback((level: "info" | "warn" | "error", text: string) => {
    const now = new Date().toLocaleTimeString("en-IN", {
      timeZone: "Asia/Kolkata",
      hour12: false,
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
    const id = nextEventId.current++;
    setEvents((prev) => [...prev.slice(-79), { id, time: now, level, text }]);
  }, []);

  useEffect(() => {
    if (!autoScrollLogs || !logContainerRef.current) return;
    logContainerRef.current.scrollTop = logContainerRef.current.scrollHeight;
  }, [events, autoScrollLogs]);

  const refreshOffscreenFrame = async () => {
    try {
      const frameData = await api.getRoboticsSimulationFrame();
      if (frameData?.frame_base64) {
        setFrameBase64(frameData.frame_base64);
      }
    } catch (e: any) {
      console.warn("Offscreen frame refresh failed:", e);
    }
  };

  const handleViewModeChange = async (mode: "three" | "offscreen") => {
    setViewMode(mode);
    appendEvent("info", `Switched viewport renderer to ${mode === "three" ? "Three.js 3D" : "Offscreen PNG"}`);
    if (mode === "offscreen") {
      await refreshOffscreenFrame();
    }
  };

  useEffect(() => {
    const handleVisibilityChange = () => {
      setIsTabVisible(document.visibilityState === "visible");
    };
    document.addEventListener("visibilitychange", handleVisibilityChange);
    return () => document.removeEventListener("visibilitychange", handleVisibilityChange);
  }, []);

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
          appendEvent("warn", "Fall criteria exceeded (Z < 0.45 m or tilt > 45 deg)");
        }
        setFetchError(null);
      }

      if (viewMode === "offscreen") {
        await refreshOffscreenFrame();
      }
    } catch (err: any) {
      if (!telemetry) {
        setFetchError(err?.message || "Connection refused");
      }
    }
  }, [viewMode, appendEvent]);

  useEffect(() => {
    fetchTelemetry();
  }, [fetchTelemetry]);

  useEffect(() => {
    if (telemetryStream) {
      setTelemetry(telemetryStream);
      setStepCount(telemetryStream.step_count || 0);
      if (telemetryStream.torso_pos && telemetryStream.torso_pos.length >= 3) {
        setPelvisHeight(Number(telemetryStream.torso_pos[2].toFixed(3)));
      }
      if (telemetryStream.has_fallen) {
        setFallCount((prev) => prev + 1);
        setStatusMessage("FALL DETECTED — Robot lost upright posture (Z < 0.45 m)!");
        appendEvent("error", "Fall detected on live telemetry stream");
      }
      setFetchError(null);
    }
  }, [telemetryStream, appendEvent]);

  useEffect(() => {
    if (viewMode === "three" && startStream && connectionStatus === "connected") {
      if (!isPaused && isTabVisible && qualityFps > 0) {
        startStream(qualityFps, true);
      } else if (stopStream) {
        stopStream();
      }
    }
  }, [viewMode, isPaused, isTabVisible, qualityFps, startStream, stopStream, connectionStatus]);

  useEffect(() => {
    return () => {
      stopStream?.();
    };
  }, [stopStream]);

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
    setIsStepping(true);
    setActionError(null);
    try {
      const updatedState = await api.stepRoboticsSimulation(undefined, steps);
      if (updatedState) {
        setTelemetry(updatedState);
        setStepCount(updatedState.step_count || 0);
        if (updatedState.torso_pos && updatedState.torso_pos.length >= 3) {
          setPelvisHeight(Number(updatedState.torso_pos[2].toFixed(3)));
        }
      }
      if (viewMode === "offscreen") {
        await refreshOffscreenFrame();
      }
      const msg = `Stepped +${steps} steps (total: ${updatedState?.step_count || stepCount + steps})`;
      setStatusMessage(msg);
      appendEvent("info", msg);
    } catch (err: any) {
      const errTxt = `Step failed: ${err?.message || "Unknown error"}`;
      setActionError(errTxt);
      appendEvent("error", errTxt);
    } finally {
      setIsStepping(false);
    }
  };

  const handleReset = async () => {
    setIsResetting(true);
    setActionError(null);
    try {
      stopStream?.();
      const resetState = await api.resetRoboticsSimulation("unitree_g1");
      if (resetState) {
        setTelemetry(resetState);
        setStepCount(resetState.step_count || 0);
        if (resetState.torso_pos && resetState.torso_pos.length >= 3) {
          setPelvisHeight(Number(resetState.torso_pos[2].toFixed(3)));
        }
      }
      setFallCount(0);
      setRecordedFall(null);
      viewportRef.current?.resetFallState();
      setIsReplaying(false);
      setReplayPlaying(false);
      setStatusMessage("PD hold active (upright stand)");
      appendEvent("info", "Simulation reset to upright PD stand");
      if (viewMode === "offscreen") {
        await refreshOffscreenFrame();
      }
      viewportRef.current?.autoFrame();
    } catch (err: any) {
      const errTxt = `Reset failed: ${err?.message || "Unknown error"}`;
      setActionError(errTxt);
      appendEvent("error", errTxt);
    } finally {
      setIsResetting(false);
      if (!isPaused && viewMode === "three") {
        startStream?.(qualityFps, true);
      }
    }
  };

  const handleApplyPush = async () => {
    setIsPushing(true);
    setActionError(null);
    try {
      const pushVel = 0.5;
      const pushForce = 600.0;
      setPushMagnitude(pushVel);
      await api.perturbRoboticsSimulation([pushForce, 0.0, 0.0], 25);
      const pushedState = await api.stepRoboticsSimulation(undefined, 350);
      if (pushedState) {
        setTelemetry(pushedState);
        setStepCount(pushedState.step_count || 0);
        if (pushedState.torso_pos && pushedState.torso_pos.length >= 3) {
          setPelvisHeight(Number(pushedState.torso_pos[2].toFixed(3)));
        }
        if (pushedState.has_fallen) {
          setFallCount((prev) => prev + 1);
          setStatusMessage("FALL DETECTED — Robot lost upright posture (Z < 0.45 m)!");
          appendEvent("error", "Fall triggered after impulse push");
        }
      }
      setStatusMessage(`Applied physical impulse push (+${pushVel} m/s)`);
      appendEvent("warn", `Applied physical impulse push (+${pushVel} m/s)`);
      if (viewMode === "offscreen") {
        await refreshOffscreenFrame();
      }
    } catch (err: any) {
      const errTxt = `Push failed: ${err?.message || "Unknown error"}`;
      setActionError(errTxt);
      appendEvent("error", errTxt);
    } finally {
      setIsPushing(false);
    }
  };

  const handleToggleNativeViewer = async () => {
    try {
      if (nativeViewerActive) {
        await api.closeRoboticsViewer();
        setNativeViewerActive(false);
        appendEvent("info", "Closed native 3D physics viewer");
      } else {
        await api.launchRoboticsViewer();
        setNativeViewerActive(true);
        appendEvent("info", "Launched native 3D physics viewer");
      }
    } catch (err: any) {
      const errTxt = `Native viewer toggle failed: ${err?.message || "Unknown error"}`;
      setActionError(errTxt);
      appendEvent("error", errTxt);
    }
  };

  const handleTakeScreenshot = () => {
    viewportRef.current?.takeScreenshot();
    appendEvent("info", "Captured 3D viewport PNG frame");
  };

  const handleToggleRecording = () => {
    if (viewportRef.current) {
      viewportRef.current.toggleRecording();
      const next = !isRecording;
      setIsRecording(next);
      appendEvent("info", next ? "Started WebM canvas recording" : "Stopped WebM canvas recording");
    }
  };

  const handleOpenReplay = () => {
    setIsReplaying(true);
    setReplayFrameIdx(0);
    setReplayPlaying(true);
    if (viewportRef.current) {
      viewportRef.current.setIsReplaying(true);
      viewportRef.current.setReplayFrameIdx(0);
      viewportRef.current.setReplayPlaying(true);
    }
  };

  const handleExitReplay = () => {
    setIsReplaying(false);
    setReplayPlaying(false);
    if (viewportRef.current) {
      viewportRef.current.setIsReplaying(false);
      viewportRef.current.setReplayPlaying(false);
    }
  };

  const handleToggleReplayPlay = () => {
    const next = !replayPlaying;
    setReplayPlaying(next);
    viewportRef.current?.setReplayPlaying(next);
  };

  const handleScrubberChange = (val: number) => {
    setIsReplaying(true);
    setReplayFrameIdx(val);
    viewportRef.current?.setIsReplaying(true);
    viewportRef.current?.setReplayFrameIdx(val);
  };

  const handleSpeedChange = (spd: number) => {
    setReplaySpeed(spd);
    viewportRef.current?.setReplaySpeed(spd);
  };

  const handlePopOut = () => {
    window.open(
      "/?view=robotics_studio",
      "JARVIS_G1_Studio",
      "width=1440,height=900,menubar=no,toolbar=no,location=no,status=no"
    );
  };

  const handleCopyLogs = async () => {
    try {
      const text = events.map((e) => `[${e.time}] [${e.level}] ${e.text}`).join("\n");
      await navigator.clipboard.writeText(text || "No events recorded.");
      setCopiedLogs(true);
      setTimeout(() => setCopiedLogs(false), 1800);
    } catch {
      // Clipboard unavailable in test/headless environment
    }
  };

  const isWsConnected = connectionStatus === "connected";
  const runtimeState = fetchError
    ? { label: "Error", tone: "danger" as const }
    : isPaused
    ? { label: "Paused", tone: "warning" as const }
    : { label: "Idle · PD hold", tone: "success" as const };

  const visibleEvents = events.filter((ev) => logFilter === "all" || ev.level === logFilter);

  const StudioContainer = isPopout ? "main" : "section";

  return (
    <StudioContainer
      role={isPopout ? "main" : "region"}
      aria-label="Robotics Training Studio"
      className={`flex flex-col lg:flex-row h-full w-full bg-bg text-text font-sans select-none overflow-hidden gap-3 ${
        isPopout ? "p-4" : "p-3"
      }`}
      data-testid="training-studio-panel"
    >
      <h1 className="sr-only">JARVIS Robotics Self-Training Studio</h1>

      {/* LEFT / CENTER COLUMN: VIEWPORT & BOTTOM CONTROLS */}
      <div className="flex-1 flex flex-col min-w-0 bg-surface-1 border border-line rounded-[18px] overflow-hidden">
        {/* Top Metadata & Renderer Bar */}
        <div className="flex items-center justify-between px-3.5 py-2 bg-surface-2 border-b border-line shrink-0 gap-2 flex-wrap">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="font-mono text-xs font-semibold text-text tracking-wide">
              MODEL: UNITREE_G1
            </span>
            <Chip>29 DOF</Chip>
            <span className="hidden sm:inline-flex">
              <Chip>MENAGERIE (BSD-3)</Chip>
            </span>
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-mono border ${
                isWsConnected
                  ? "bg-success-soft text-success border-success/35"
                  : "bg-warning-soft text-warning border-warning/35"
              }`}
              data-testid="stream-status-badge"
            >
              STREAM: {isWsConnected ? "LIVE WEBSOCKET" : "POLLING"}
            </span>
          </div>

          <div className="flex items-center gap-2">
            {/* View Mode Toggle: Three.js vs Offscreen PNG */}
            <div className="inline-flex items-center bg-surface-1 p-0.5 rounded-full border border-line text-xs font-mono">
              <button
                type="button"
                onClick={() => handleViewModeChange("three")}
                data-testid="toggle-view-three"
                className={`px-2.5 py-1 rounded-full flex items-center gap-1.5 transition-colors cursor-pointer ${
                  viewMode === "three"
                    ? "bg-accent text-accent-ink font-semibold"
                    : "text-text-2 hover:text-text"
                }`}
              >
                <Sparkles size={12} />
                <span>THREE.JS 3D</span>
              </button>
              <button
                type="button"
                onClick={() => handleViewModeChange("offscreen")}
                data-testid="toggle-view-offscreen"
                className={`px-2.5 py-1 rounded-full flex items-center gap-1.5 transition-colors cursor-pointer ${
                  viewMode === "offscreen"
                    ? "bg-accent text-accent-ink font-semibold"
                    : "text-text-2 hover:text-text"
                }`}
              >
                <Layers size={12} />
                <span>OFFSCREEN PNG</span>
              </button>
            </div>

            {!isPopout && (
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={handlePopOut}
                title="Open Studio in dedicated window"
                className="font-mono gap-1.5"
              >
                <ExternalLink size={12} />
                <span>Popout</span>
              </Button>
            )}
          </div>
        </div>

        {/* Action Error Banner */}
        {actionError && (
          <div className="px-3.5 py-2 border-b border-danger/35 bg-danger-soft flex items-center justify-between text-xs font-mono text-danger shrink-0">
            <div className="flex items-center gap-2 min-w-0">
              <AlertTriangle size={14} className="shrink-0" />
              <span className="truncate">{actionError}</span>
            </div>
            <button
              type="button"
              onClick={() => setActionError(null)}
              className="text-danger hover:underline font-semibold ml-4 text-xs cursor-pointer shrink-0"
            >
              Dismiss
            </button>
          </div>
        )}

        {/* Viewport Canvas Container (keeps G1ThreeViewport internals untouched) */}
        <div className="flex-1 relative flex items-center justify-center bg-[#0B0C0E] overflow-hidden min-h-0">
          {fetchError && !telemetry ? (
            <div className="flex flex-col items-center gap-3 text-danger p-6 text-center max-w-md">
              <ShieldAlert size={44} className="text-danger" />
              <p className="font-mono text-sm font-semibold">Backend service disconnected</p>
              <p className="font-mono text-xs text-text-2 leading-relaxed">
                The robotics backend is not reachable ({fetchError}). Run{" "}
                <code className="text-text bg-surface-2 px-1.5 py-0.5 rounded">.\scripts\dev.ps1</code>{" "}
                in your terminal and keep it active.
              </p>
            </div>
          ) : viewMode === "three" ? (
            <G1ThreeViewport
              ref={viewportRef}
              telemetry={telemetry}
              qualityFps={qualityFps}
              isTabVisible={isTabVisible}
              onQualityChange={setQualityFps}
              onTogglePause={() => setIsPaused(!isPaused)}
              isReplayingExternal={isReplaying}
              recordedFallExternal={recordedFall}
              onFallDetected={(buf: FallFrameSnapshot[]) => {
                setRecordedFall(buf);
              }}
            />
          ) : frameBase64 ? (
            <img
              src={frameBase64}
              alt="Unitree G1 Simulation Viewport in PD-hold"
              className="max-h-full max-w-full object-contain select-none"
              data-testid="g1-viewport-image"
            />
          ) : (
            <div className="flex flex-col items-center gap-3 text-text-3">
              <Bot size={44} className="animate-spin text-text-2" />
              <p className="font-mono text-xs">Loading compiled G1 viewport...</p>
            </div>
          )}

          {/* Fall Alert Watermark */}
          {pelvisHeight < 0.45 && (
            <div className="absolute top-12 right-3 bg-danger-soft border border-danger px-3 py-1.5 rounded-full flex items-center gap-2 z-20 pointer-events-none">
              <ShieldAlert size={14} className="text-danger" />
              <span className="font-mono text-xs font-semibold text-danger">
                Fall detected (Z &lt; 0.45 m)
              </span>
            </div>
          )}
        </div>

        {/* Bottom Control Bar (always visible without scrolling) */}
        <div
          data-testid="viewport-bottom-bar"
          className="flex flex-wrap items-center justify-between px-3.5 py-2 bg-surface-2 border-t border-line gap-2 shrink-0 z-10"
        >
          <div className="flex items-center gap-1.5 flex-wrap">
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => setIsPaused(!isPaused)}
              data-testid="button-pause-resume"
              title="Pause or Resume physics simulation (Space)"
              className="font-mono gap-1.5"
            >
              {isPaused ? (
                <Play size={13} className="text-success" />
              ) : (
                <Pause size={13} className="text-warning" />
              )}
              <span>{isPaused ? "RESUME" : "PAUSE"}</span>
            </Button>

            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => handleStep(10)}
              disabled={isStepping}
              data-testid="button-step"
              title="Advance simulation by 10 physics steps"
              className="font-mono gap-1.5"
            >
              {isStepping && <Loader2 size={12} className="animate-spin" />}
              <span>STEP (+10)</span>
            </Button>

            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={handleReset}
              disabled={isResetting}
              data-testid="button-reset"
              title="Reset robot to stable upright posture"
              className="font-mono gap-1.5"
            >
              {isResetting ? <Loader2 size={12} className="animate-spin" /> : <RotateCcw size={13} />}
              <span>RESET</span>
            </Button>

            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={handleApplyPush}
              disabled={isPushing}
              data-testid="button-push"
              title="Apply physical perturbation impulse (+0.5 m/s)"
              className="font-mono gap-1.5 border-warning/45 text-warning hover:bg-warning-soft"
            >
              {isPushing ? <Loader2 size={12} className="animate-spin" /> : <Zap size={13} />}
              <span>PUSH (+0.5 m/s)</span>
            </Button>
          </div>

          {/* Center: Fall Replay Scrubber */}
          <div className="flex items-center gap-1.5">
            {isReplaying ? (
              <div
                data-testid="fall-replay-controls"
                className="flex items-center gap-2 px-3 py-1 rounded-full bg-danger-soft border border-danger/50 text-xs font-mono text-danger"
              >
                <button
                  type="button"
                  onClick={handleToggleReplayPlay}
                  data-testid="replay-play-pause-btn"
                  aria-label={replayPlaying ? "Pause replay playback" : "Play replay playback"}
                  className="p-1 rounded-full bg-danger text-white cursor-pointer"
                >
                  {replayPlaying ? <Pause size={12} /> : <Play size={12} />}
                </button>

                <div className="flex items-center gap-1.5">
                  <label htmlFor="replay-frame-scrubber-input" className="text-xs text-text-2">
                    Frame:
                  </label>
                  <input
                    id="replay-frame-scrubber-input"
                    type="range"
                    aria-label="Fall replay frame scrubber"
                    min={0}
                    max={Math.max(0, (recordedFall?.length || 1) - 1)}
                    value={replayFrameIdx}
                    onChange={(e) => handleScrubberChange(Number(e.target.value))}
                    data-testid="replay-scrubber"
                    className="w-24 sm:w-28 accent-danger cursor-pointer"
                  />
                  <span className="text-xs text-danger font-semibold tabular-nums w-14 text-right">
                    {replayFrameIdx + 1} / {recordedFall?.length || 0}
                  </span>
                </div>

                <div className="hidden sm:flex items-center gap-1">
                  {[0.25, 0.5, 1.0].map((s) => (
                    <button
                      type="button"
                      key={s}
                      onClick={() => handleSpeedChange(s)}
                      className={`px-1.5 py-0.5 rounded text-xs cursor-pointer ${
                        replaySpeed === s
                          ? "bg-danger text-white font-semibold"
                          : "text-text-2 hover:text-text"
                      }`}
                    >
                      {s}x
                    </button>
                  ))}
                </div>

                <button
                  type="button"
                  onClick={handleExitReplay}
                  data-testid="exit-replay-btn"
                  className="px-2 py-0.5 rounded-full bg-surface-3 text-text text-xs cursor-pointer"
                >
                  Exit
                </button>
              </div>
            ) : recordedFall && recordedFall.length > 0 ? (
              <Button
                type="button"
                variant="danger"
                size="sm"
                onClick={handleOpenReplay}
                data-testid="replay-fall-btn"
                title="Replay recorded fall trajectory"
                className="font-mono gap-1.5"
              >
                <RotateCcw size={12} />
                <span>Replay fall ({recordedFall.length} frames)</span>
              </Button>
            ) : null}
          </div>

          {/* Right: Capture & Window Tools */}
          <div className="flex items-center gap-1.5">
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={handleTakeScreenshot}
              data-testid="viewport-btn-screenshot"
              aria-label="Capture PNG screenshot of 3D canvas"
              title="Capture PNG Screenshot"
              className="font-mono gap-1"
            >
              <Camera size={13} />
              <span>PNG</span>
            </Button>

            <Button
              type="button"
              variant={isRecording ? "danger" : "secondary"}
              size="sm"
              onClick={handleToggleRecording}
              data-testid="viewport-record-btn"
              aria-label={isRecording ? "Stop WebM canvas recording" : "Start WebM canvas recording"}
              title="Record WebM video clip from canvas"
              className="font-mono gap-1"
            >
              <Video size={13} />
              <span>{isRecording ? "REC..." : "REC"}</span>
            </Button>

            <Button
              type="button"
              variant={nativeViewerActive ? "primary" : "secondary"}
              size="sm"
              onClick={handleToggleNativeViewer}
              data-testid="button-native-viewer"
              title="Open or close OS-native 3D physics window"
              className="font-mono gap-1"
            >
              <Eye size={13} />
              <span>{nativeViewerActive ? "CLOSE 3D" : "NATIVE 3D"}</span>
            </Button>
          </div>
        </div>
      </div>

      {/* RIGHT COLUMN: TELEMETRY, CHARTS & EVENT LOGS */}
      <div
        tabIndex={0}
        role="region"
        aria-label="Robotics telemetry and event logs"
        className="w-full lg:w-[360px] xl:w-[400px] shrink-0 flex flex-col bg-surface-1 border border-line rounded-[18px] p-3 overflow-y-auto gap-2.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        {/* Status & Stop Row */}
        <div className="flex items-center justify-between pb-2 border-b border-line flex-wrap gap-2">
          <div className="flex items-center gap-2">
            <span className="font-mono text-xs text-text-3">State</span>
            <Chip tone={runtimeState.tone}>
              {runtimeState.label}
            </Chip>
          </div>
          <Button type="button" variant="secondary" size="sm" disabled className="font-mono">
            Stop job
          </Button>
        </div>

        {/* Honest Workers Ready Line */}
        <div className="flex items-center justify-between pb-1.5 text-xs font-mono border-b border-line">
          <span className="text-text-3">WORKERS READY</span>
          <span className="text-text font-semibold tabular-nums" data-testid="workers-ready-value">
            0 (no training job)
          </span>
        </div>

        {/* 3x3 Stat Grid */}
        <div className="grid grid-cols-3 gap-1.5">
          <div className="p-1.5 rounded-[10px] bg-surface-2 border border-line flex flex-col">
            <span className="text-xs text-text-3 truncate">Iteration</span>
            <span className="text-xs font-mono font-semibold tabular-nums text-text">0</span>
          </div>
          <div className="p-1.5 rounded-[10px] bg-surface-2 border border-line flex flex-col">
            <span className="text-xs text-text-3 truncate">Train time</span>
            <span className="text-xs font-mono font-semibold tabular-nums text-text">00:00:00</span>
          </div>
          <div className="p-1.5 rounded-[10px] bg-surface-2 border border-line flex flex-col">
            <span className="text-xs text-text-3 truncate">Preview steps</span>
            <span
              className="text-xs font-mono font-semibold tabular-nums text-text"
              data-testid="preview-steps-value"
            >
              {stepCount}
            </span>
          </div>

          <div className="p-1.5 rounded-[10px] bg-surface-2 border border-line flex flex-col">
            <span className="text-xs text-text-3 truncate">Episode</span>
            <span className="text-xs font-mono font-semibold tabular-nums text-text">0 of 10s</span>
          </div>
          <div className="p-1.5 rounded-[10px] bg-surface-2 border border-line flex flex-col">
            <span className="text-xs text-text-3 truncate">Falls</span>
            <span
              className="text-xs font-mono font-semibold tabular-nums text-warning"
              data-testid="fall-count-value"
            >
              {fallCount}
            </span>
          </div>
          <div className="p-1.5 rounded-[10px] bg-surface-2 border border-line flex flex-col">
            <span className="text-xs text-text-3 truncate">Push</span>
            <span className="text-xs font-mono font-semibold tabular-nums text-text">
              {pushMagnitude > 0 ? `${pushMagnitude.toFixed(1)} m/s` : "0.0 m/s"}
            </span>
          </div>

          <div className="p-1.5 rounded-[10px] bg-surface-2 border border-line flex flex-col">
            <span className="text-xs text-text-3 truncate">Steps / s</span>
            <span
              className="text-xs font-mono font-semibold tabular-nums text-text-3"
              data-testid="steps-per-sec-value"
            >
              —
            </span>
          </div>
          <div className="p-1.5 rounded-[10px] bg-surface-2 border border-line flex flex-col">
            <span className="text-xs text-text-3 truncate">Noise std</span>
            <span className="text-xs font-mono font-semibold tabular-nums text-text-3">—</span>
          </div>
          <div className="p-1.5 rounded-[10px] bg-surface-2 border border-line flex flex-col">
            <span className="text-xs text-text-3 truncate">KL / LR</span>
            <span className="text-xs font-mono font-semibold tabular-nums text-text-3">—</span>
          </div>
        </div>

        {/* Hardware Config Line */}
        <div className="p-2 rounded-[10px] bg-surface-2 border border-line text-xs font-mono text-text-2 leading-snug">
          <div className="text-text font-semibold">Config: 4 workers × 24 envs (RAM &lt; 2 GB)</div>
          <div className="tabular-nums">Last benchmark: unitree_g1, 4w × 24e = 6,501.0 steps/s</div>
          <div className="text-text-3">12 leg joints | dt=5ms × 4 = 50 Hz</div>
        </div>

        {/* Learning Curve Honest Empty State */}
        <div className="p-2.5 rounded-[12px] bg-surface-2 border border-line space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <span className="font-mono text-xs font-semibold text-text">Return / episode</span>
            <Chip>Curve: Pending</Chip>
          </div>
          <div className="py-2.5 px-3 rounded-[10px] bg-surface-1 border border-line text-center">
            <span className="font-mono text-xs text-text-3 leading-snug">
              No training job active. RL policy training produces learning curves when launched.
            </span>
          </div>
        </div>

        {/* Posture & Fall Telemetry */}
        <div className="p-3 rounded-[14px] bg-surface-2 border border-line space-y-2">
          <div className="flex items-center justify-between gap-2">
            <span className="font-mono text-xs font-semibold text-text">
              POSTURE &amp; FALL TELEMETRY
            </span>
            <Chip tone="success">50 Hz live</Chip>
          </div>
          <div className="rounded-[10px] bg-surface-1 border border-line p-2.5 space-y-1.5 font-mono text-xs">
            <div className="flex items-center justify-between text-text-3">
              <span>Fall criteria</span>
              <span className="text-text tabular-nums">Z &lt; 0.45 m or tilt &gt; 45°</span>
            </div>
            <div className="flex items-center justify-between text-text-3">
              <span>Fall count</span>
              <span className="text-warning font-semibold tabular-nums">{fallCount}</span>
            </div>
            <div className="flex items-center justify-between text-text-3">
              <span>Pelvis height</span>
              <span
                className={`font-semibold tabular-nums ${
                  pelvisHeight < 0.45 ? "text-danger" : "text-success"
                }`}
              >
                {pelvisHeight.toFixed(3)} m
              </span>
            </div>
            <div className="flex items-center justify-between gap-2 text-text-3">
              <span>Status</span>
              <span className="text-text truncate max-w-[190px]">{statusMessage}</span>
            </div>
          </div>
        </div>

        {/* Runtime Log Strip (real telemetry events only) */}
        <div className="p-3 rounded-[14px] bg-surface-2 border border-line space-y-2 flex-1 min-h-[120px] flex flex-col">
          <div className="flex items-center justify-between gap-2">
            <span className="font-mono text-xs font-semibold text-text">Event log</span>
            <div className="flex items-center gap-1">
              {(["all", "warn", "error"] as const).map((lvl) => (
                <button
                  key={lvl}
                  type="button"
                  onClick={() => setLogFilter(lvl)}
                  className={`px-2 py-0.5 rounded-full text-xs font-mono cursor-pointer transition-colors ${
                    logFilter === lvl
                      ? "bg-surface-3 text-text border border-line-strong"
                      : "text-text-3 hover:text-text"
                  }`}
                >
                  {lvl === "all" ? "All" : lvl === "warn" ? "Warn" : "Err"}
                </button>
              ))}
              <button
                type="button"
                onClick={() => setAutoScrollLogs((v) => !v)}
                className={`px-2 py-0.5 rounded-full text-xs font-mono cursor-pointer transition-colors ${
                  autoScrollLogs ? "text-text bg-surface-3" : "text-text-3"
                }`}
                title="Toggle auto-scroll"
              >
                Auto
              </button>
              <button
                type="button"
                onClick={() => void handleCopyLogs()}
                className="p-1 rounded-full text-text-3 hover:text-text cursor-pointer"
                title="Copy event log"
                aria-label="Copy event log"
              >
                {copiedLogs ? <Check size={12} className="text-success" /> : <Copy size={12} />}
              </button>
            </div>
          </div>
          <div
            ref={logContainerRef}
            tabIndex={0}
            role="log"
            aria-label="Robotics simulation event log"
            className="flex-1 max-h-36 overflow-y-auto rounded-[10px] bg-surface-1 border border-line p-2 font-mono text-xs space-y-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            {visibleEvents.length === 0 ? (
              <p className="text-text-3">No simulation events logged in this session yet.</p>
            ) : (
              visibleEvents.map((ev) => (
                <div key={ev.id} className="flex items-start gap-2 leading-snug">
                  <span className="text-text-3 tabular-nums shrink-0">{ev.time}</span>
                  <span
                    className={
                      ev.level === "error"
                        ? "text-danger"
                        : ev.level === "warn"
                        ? "text-warning"
                        : "text-text-2"
                    }
                  >
                    {ev.text}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </StudioContainer>
  );
};
