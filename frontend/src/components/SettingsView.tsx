import React, { useEffect, useState } from "react";
import {
  Cpu,
  Volume2,
  Shield,
  ListFilter,
  Activity,
  Database,
  CloudSun,
  Sliders,
  Play,
  RotateCw,
  AlertTriangle,
  VolumeX,
  Lock,
  Zap,
} from "lucide-react";
import { AutonomyLevel, BenchmarkData, SystemMetrics, VoiceStackStatus } from "../types/hud";
import { AllowlistEditorPanel } from "./AllowlistEditorPanel";
import { SystemHealthPanel } from "./SystemHealthPanel";
import { OperatorSettingsPanel } from "./OperatorSettingsPanel";
import { api } from "../api/client";
import { DesktopPreferencesPanel } from "./DesktopPreferencesPanel";
import { BenchmarkResults } from "./BenchmarkResults";
import { CompanionPanel } from "./CompanionPanel";

interface SettingsViewProps {
  autonomyLevel: AutonomyLevel;
  onAutonomyChange: (level: AutonomyLevel) => void;
  installedModels: string[];
  activeModel: string;
  onSelectModel: (model: string) => void;
  isBenchmarking: boolean;
  benchmarkResults?: BenchmarkData[];
  onRunBenchmark: (model?: string) => void;
  voiceStackStatus?: VoiceStackStatus;
  onSelectVoice?: (voice: string) => void;
  onSetSpeechRate?: (rate: number) => void;
  onSetMuted?: (muted: boolean) => void;
  onToggleWakeWord?: (enabled: boolean) => void;
  metrics: SystemMetrics;
  connectionStatus: "connected" | "connecting" | "disconnected" | "error";
  allowlist: any;
  onAddApp: (name: string, executables: string[]) => Promise<void>;
  onRemoveApp: (name: string) => Promise<void>;
  onAddFolder: (path: string) => Promise<void>;
  onRemoveFolder: (path: string) => Promise<void>;
  onAddDomain: (domain: string) => Promise<void>;
  onRemoveDomain: (domain: string) => Promise<void>;
  onWipeData: (scope: "memories_only" | "everything", deleteBackups: boolean) => Promise<void>;
}

type SettingsSection =
  | "companion"
  | "models"
  | "voice"
  | "autonomy"
  | "allowlists"
  | "operator"
  | "health"
  | "data"
  | "weather"
  | "advanced";

export const SettingsView: React.FC<SettingsViewProps> = ({
  autonomyLevel,
  onAutonomyChange,
  installedModels,
  activeModel,
  onSelectModel,
  isBenchmarking,
  benchmarkResults = [],
  onRunBenchmark,
  voiceStackStatus = {
    active_voice: "Microsoft David Desktop",
    speech_rate: 1.0,
    is_muted: false,
    wake_word_enabled: false,
    wake_word_sensitivity: 0.5,
  },
  onSelectVoice,
  onSetSpeechRate,
  onSetMuted,
  onToggleWakeWord,
  metrics,
  connectionStatus,
  allowlist,
  onAddApp,
  onRemoveApp,
  onAddFolder,
  onRemoveFolder,
  onAddDomain,
  onRemoveDomain,
  onWipeData,
}) => {
  const [activeSection, setActiveSection] = useState<SettingsSection>("models");
  const [storedBenchmarks, setStoredBenchmarks] = useState<BenchmarkData[]>([]);
  const displayedBenchmarks = benchmarkResults.length ? benchmarkResults : storedBenchmarks;

  // Weather Location State
  const [weatherLoc, setWeatherLoc] = useState({
    location_name: "Varanasi, India",
    latitude: 25.3176,
    longitude: 82.9739,
  });
  const [weatherSavedMsg, setWeatherSavedMsg] = useState(false);
  const [weatherError, setWeatherError] = useState<string | null>(null);

  // Role Mapping State
  const [roleMapping, setRoleMapping] = useState<Record<string, string> | null>(null);
  const refreshRoleMapping = () => api.getModelRoleConfig().then(setRoleMapping).catch(() => setRoleMapping(null));

  // Diagnostics State
  const [diagnosticsRunning, setDiagnosticsRunning] = useState(false);
  const [diagnosticsResult, setDiagnosticsResult] = useState<string | null>(null);

  // Backup State
  const [backupMsg, setBackupMsg] = useState<string | null>(null);
  const [backupRunning, setBackupRunning] = useState(false);
  const [backupFailed, setBackupFailed] = useState(false);

  // Wipe Modal State
  const [showWipeModal, setShowWipeModal] = useState(false);
  const [wipeScope, setWipeScope] = useState<"memories_only" | "everything">("memories_only");
  const [deleteBackups, setDeleteBackups] = useState(true);

  useEffect(() => {
    api.getLatestBenchmark().then((results) => {
      if (Array.isArray(results)) setStoredBenchmarks(results);
    }).catch(() => {});
    // Fetch current weather settings
    api
      .getWeatherSettings()
      .then((res) => {
        if (res && res.location_name) {
          setWeatherLoc({
            location_name: res.location_name,
            latitude: res.latitude,
            longitude: res.longitude,
          });
        }
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    let current = true;
    api.getModelRoleConfig().then((roles) => {
      if (current) setRoleMapping(roles);
    }).catch(() => { if (current) setRoleMapping(null); });
    return () => { current = false; };
  }, [activeModel, installedModels]);

  const handleSaveWeather = async (e: React.FormEvent) => {
    e.preventDefault();
    setWeatherError(null);
    try {
      await api.updateWeatherSettings(
        weatherLoc.location_name,
        Number(weatherLoc.latitude),
        Number(weatherLoc.longitude)
      );
      setWeatherSavedMsg(true);
      setTimeout(() => setWeatherSavedMsg(false), 2500);
    } catch (err: any) {
      setWeatherError(err.message || "Failed to update weather location");
    }
  };

  const handleRunDiagnostics = async () => {
    setDiagnosticsRunning(true);
    setDiagnosticsResult(null);
    try {
      const result = await api.getStatus();
      const { server, brain, security, system } = result.subsystems;
      setDiagnosticsResult(
        `Live backend status: ${result.status}\n` +
        `Core: ${server.status} at ${server.host}:${server.port}\n` +
        `AI provider: ${brain.provider} (${brain.reachable ? "reachable" : "unavailable"})\n` +
        `Autonomy: ${security.autonomy_level}; emergency stop: ${security.kill_switch_active ? "active" : "inactive"}\n` +
        `Memory: ${system.ram_used_gb} / ${system.ram_total_gb} GB; CPU: ${system.cpu_percent}%\n` +
        `Database integrity and inference quality require their separate checks.`
      );
    } catch (error) {
      setDiagnosticsResult(`Diagnostics unavailable: ${error instanceof Error ? error.message : String(error)}`);
    } finally {
      setDiagnosticsRunning(false);
    }
  };

  const handleCreateBackup = async () => {
    setBackupRunning(true);
    setBackupFailed(false);
    setBackupMsg(null);
    try {
      const result = await api.createBackup();
      if (!result.backup_path) throw new Error("Backend did not return a snapshot path");
      setBackupMsg(`Database snapshot created: ${result.backup_path}`);
    } catch (error) {
      setBackupFailed(true);
      setBackupMsg(`Snapshot failed: ${error instanceof Error ? error.message : String(error)}`);
    } finally {
      setBackupRunning(false);
    }
  };

  const handleExecuteWipe = async () => {
    try {
      await onWipeData(wipeScope, deleteBackups);
      setShowWipeModal(false);
    } catch (err: any) {
      alert(`Wipe failed: ${err.message}`);
    }
  };

  const navButtons: { id: SettingsSection; label: string; icon: React.ReactNode }[] = [
    { id: "companion", label: "Android Companion", icon: <Shield size={16} /> },
    { id: "models", label: "Models & Brain", icon: <Cpu size={16} /> },
    { id: "voice", label: "Voice & Speech", icon: <Volume2 size={16} /> },
    { id: "autonomy", label: "Autonomy & Trust", icon: <Shield size={16} /> },
    { id: "allowlists", label: "Allowlists", icon: <ListFilter size={16} /> },
    { id: "operator", label: "Operator & Integrations", icon: <Zap size={16} /> },
    { id: "health", label: "System Health", icon: <Activity size={16} /> },
    { id: "data", label: "Data & Privacy", icon: <Database size={16} /> },
    { id: "weather", label: "Weather Location", icon: <CloudSun size={16} /> },
    { id: "advanced", label: "Advanced", icon: <Sliders size={16} /> },
  ];

  return (
    <div className="flex flex-col h-full bg-panelDark/80 border border-cyanGlow/30 rounded-lg p-5 font-mono overflow-hidden">
      {/* Top Header */}
      <div className="flex items-center justify-between border-b border-cyanGlow/20 pb-4 mb-4">
        <div>
          <h2 className="text-base font-bold text-white tracking-wider uppercase flex items-center gap-2">
            <Sliders size={18} className="text-cyanGlow" />
            System Configuration &amp; Settings
          </h2>
          <p className="text-xs text-steelMuted mt-0.5">
            Local engine settings, role mappings, speech synthesis, and permission tiers.
          </p>
        </div>
      </div>

      {/* Main Settings Body */}
      <div className="flex-1 flex gap-6 overflow-hidden">
        {/* Left Sub-Nav */}
        <div className="w-56 shrink-0 flex flex-col space-y-1 pr-2 border-r border-cyanGlow/15 overflow-y-auto">
          {navButtons.map((btn) => (
            <button
              key={btn.id}
              onClick={() => setActiveSection(btn.id)}
              className={`flex items-center gap-2.5 px-3 py-2 rounded-md text-xs font-semibold transition cursor-pointer text-left ${
                activeSection === btn.id
                  ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 shadow-[0_0_10px_rgba(0,229,255,0.2)] font-bold"
                  : "text-steelMuted hover:text-white hover:bg-white/5"
              }`}
            >
              <span className={activeSection === btn.id ? "text-cyanGlow" : "text-steelMuted"}>
                {btn.icon}
              </span>
              <span>{btn.label}</span>
            </button>
          ))}
        </div>

        {/* Right Section Content */}
        <div className="flex-1 overflow-y-auto pr-2 space-y-6">
          {/* 1. MODELS & AI BRAIN */}
          {activeSection === "companion" && <CompanionPanel />}
          {activeSection === "models" && (
            <div className="space-y-6">
              <div className="border-b border-cyanGlow/15 pb-2">
                <h3 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
                  <Cpu size={16} className="text-cyanGlow" />
                  Local AI Brain &amp; Model Routing
                </h3>
                <p className="text-xs text-steelMuted mt-1">
                  Ollama local loopback inference. All models run CPU-only on your machine.
                </p>
              </div>

              {/* Hardware Baseline Reminder */}
              <div className="p-3 rounded-lg bg-black/60 border border-cyanGlow/30 space-y-1 text-xs">
                <span className="font-bold text-cyanGlow uppercase tracking-wider">
                  Hardware Baseline (CPU-Only)
                </span>
                <p className="text-steelMuted leading-relaxed">
                  System uses Intel Core i5-12400F (6 physical cores, 12 threads) and 16 GB DDR4.
                  GPU is legacy Fermi (GT 610) without modern compute support. Inference runs CPU-only
                  via installed Ollama models. Benchmark the selected model for actual performance.
                </p>
              </div>

              {/* Active Model Selector */}
              <div className="p-4 rounded-lg bg-black/60 border border-cyanGlow/25 space-y-3">
                <label className="text-xs font-bold text-white uppercase tracking-wider flex items-center justify-between">
                  <span>Primary Active Model</span>
                  <span className="text-cyanGlow text-[11px] font-semibold">{activeModel}</span>
                </label>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  {installedModels.map(
                    (m) => (
                      <button
                        key={m}
                        type="button"
                        onClick={() => onSelectModel(m)}
                        className={`p-3 rounded border text-left transition cursor-pointer ${
                          activeModel === m
                            ? "bg-cyanGlow/20 border-cyanGlow text-white shadow-[0_0_10px_rgba(0,229,255,0.2)]"
                            : "bg-panelDark/80 border-white/10 text-steelMuted hover:text-white hover:border-cyanGlow/40"
                        }`}
                      >
                        <div className="font-bold text-xs">{m}</div>
                        <div className={`text-[11px] mt-0.5 ${m === activeModel ? "text-cyan-200 font-semibold" : "text-steelMuted"}`}>
                          {m === activeModel ? "● Active Primary" : "Click to select"}
                        </div>
                      </button>
                    )
                  )}
                  {installedModels.length === 0 && <p className="text-xs text-steelMuted">Installed model list unavailable. Wait for the local provider connection.</p>}
                </div>
                <p className="text-xs text-steelMuted">Your choice is saved locally for the next launch.</p>
                {!installedModels.includes(activeModel) && <p role="status" className="text-xs text-amber-300">Selected model unavailable. Check the local provider or choose an installed model.</p>}
              </div>

              {/* Role Mapping */}
              <div className="p-4 rounded-lg bg-black/60 border border-cyanGlow/25 space-y-3">
                <span className="text-xs font-bold text-white uppercase tracking-wider block">
                  Model role configuration (read-only)
                </span>
                {roleMapping ? <dl aria-label="Model role assignments" className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                  {Object.entries(roleMapping).map(([role, model]) => <div key={role}>
                    <dt className="text-steelMuted">{role.replace(/_/g, " ")}</dt>
                    <dd className="text-white break-all">{model}{!installedModels.includes(model) && <span className="text-steelMuted"> · not in installed model list</span>}</dd>
                  </div>)}
                </dl> : <p className="text-xs text-steelMuted">Role configuration unavailable.</p>}
                <button type="button" className="text-xs text-cyanGlow underline" onClick={refreshRoleMapping}>Refresh role mappings</button>
              </div>

              {/* Benchmark Runner */}
              <div className="p-4 rounded-lg bg-black/60 border border-cyanGlow/25 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-white uppercase tracking-wider">
                    Hardware Benchmark Runner
                  </span>
                  <button
                    type="button"
                    onClick={() => onRunBenchmark(activeModel)}
                    disabled={isBenchmarking}
                    className="px-3 py-1.5 rounded bg-cyanGlow/20 border border-cyanGlow/40 text-cyanGlow hover:bg-cyanGlow/30 text-xs font-bold transition flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
                  >
                    <Play size={12} />
                    <span>{isBenchmarking ? "Benchmarking..." : "Run TTFT & Speed Benchmark"}</span>
                  </button>
                </div>
                {displayedBenchmarks.length > 0 && (
                  <BenchmarkResults results={displayedBenchmarks} />
                )}
              </div>
            </div>
          )}

          {/* 2. VOICE & SPEECH */}
          {activeSection === "voice" && (
            <div className="space-y-6">
              <div className="border-b border-cyanGlow/15 pb-2">
                <h3 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
                  <Volume2 size={16} className="text-cyanGlow" />
                  Voice Synthesizer &amp; Speech Recognition
                </h3>
                <p className="text-xs text-steelMuted mt-1">
                  Local Windows Speech API (SAPI5) TTS and offline speech recognition.
                </p>
              </div>

              <div className="p-4 rounded-lg bg-black/60 border border-cyanGlow/25 space-y-4">
                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-white uppercase tracking-wider">
                    Active TTS Voice
                  </label>
                  <select
                    aria-label="Active TTS Voice"
                    value={voiceStackStatus.active_voice}
                    onChange={(e) => onSelectVoice?.(e.target.value)}
                    className="w-full bg-panelDark border border-cyanGlow/30 rounded p-2 text-xs text-white"
                  >
                    <option value="Microsoft David Desktop">Microsoft David Desktop (English US - Male)</option>
                    <option value="Microsoft Zira Desktop">Microsoft Zira Desktop (English US - Female)</option>
                  </select>
                </div>

                <div className="space-y-1.5">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-bold text-white uppercase tracking-wider">Speech Rate</span>
                    <span className="text-cyanGlow font-bold">{voiceStackStatus.speech_rate}x</span>
                  </div>
                  <input
                    type="range"
                    min="0.5"
                    max="2.0"
                    step="0.1"
                    value={voiceStackStatus.speech_rate}
                    onChange={(e) => onSetSpeechRate?.(parseFloat(e.target.value))}
                    className="w-full accent-cyanGlow cursor-pointer"
                  />
                </div>

                <div className="flex items-center justify-between pt-2 border-t border-white/10">
                  <div className="space-y-0.5">
                    <span className="text-xs font-bold text-white">Voice Audio Output</span>
                    <p className="text-[11px] text-steelMuted">Mute or enable synthesized audio responses</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => onSetMuted?.(!voiceStackStatus.is_muted)}
                    className={`px-3 py-1.5 rounded border text-xs font-bold flex items-center gap-1.5 cursor-pointer ${
                      voiceStackStatus.is_muted
                        ? "bg-crimsonCore/20 border-crimsonCore text-crimsonCore"
                        : "bg-hudSuccess/20 border-hudSuccess text-hudSuccess"
                    }`}
                  >
                    {voiceStackStatus.is_muted ? <VolumeX size={14} /> : <Volume2 size={14} />}
                    <span>{voiceStackStatus.is_muted ? "MUTED" : "ENABLED"}</span>
                  </button>
                </div>

                <div className="flex items-center justify-between pt-2 border-t border-white/10">
                  <div className="space-y-0.5">
                    <span className="text-xs font-bold text-white">Wake Word ("Hey JARVIS")</span>
                    <p className="text-[11px] text-steelMuted">Local openWakeWord engine (CPU-optimized)</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => onToggleWakeWord?.(!voiceStackStatus.wake_word_enabled)}
                    className={`px-3 py-1.5 rounded border text-xs font-bold flex items-center gap-1.5 cursor-pointer ${
                      voiceStackStatus.wake_word_enabled
                        ? "bg-cyanGlow/20 border-cyanGlow text-cyanGlow"
                        : "bg-black/60 border-white/20 text-steelMuted"
                    }`}
                  >
                    <span>{voiceStackStatus.wake_word_enabled ? "ON" : "OFF"}</span>
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* 3. AUTONOMY & TRUST GRANTS */}
          {activeSection === "autonomy" && (
            <div className="space-y-6">
              <div className="border-b border-cyanGlow/15 pb-2">
                <h3 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
                  <Shield size={16} className="text-cyanGlow" />
                  Autonomy Level &amp; Security Permissions
                </h3>
                <p className="text-xs text-steelMuted mt-1">
                  Enforce strict human-in-the-loop confirmation before executing system actions.
                </p>
              </div>

              <div className="space-y-3">
                {/* Balanced */}
                <div
                  onClick={() => onAutonomyChange("Balanced")}
                  className={`p-4 rounded-lg border transition cursor-pointer space-y-2 ${
                    autonomyLevel === "Balanced"
                      ? "bg-cyanGlow/15 border-cyanGlow shadow-[0_0_15px_rgba(0,229,255,0.15)]"
                      : "bg-black/60 border-white/10 hover:border-cyanGlow/40"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-white flex items-center gap-2">
                      <span className="w-2.5 h-2.5 rounded-full bg-cyanGlow" />
                      Balanced (Default Recommended)
                    </span>
                    {autonomyLevel === "Balanced" && (
                      <span className="text-xs font-bold text-cyanGlow">ACTIVE</span>
                    )}
                  </div>
                  <p className="text-xs text-steelMuted leading-relaxed">
                    Auto-allows harmless read-only queries (T0) and low-risk local actions (T1).
                    Requires explicit confirmation preview for file modifications (T2), external side effects (T3), and deletions (T4).
                  </p>
                </div>

                {/* Ask-Everything */}
                <div
                  onClick={() => onAutonomyChange("Ask-Everything")}
                  className={`p-4 rounded-lg border transition cursor-pointer space-y-2 ${
                    autonomyLevel === "Ask-Everything"
                      ? "bg-heroBlue/20 border-heroBlue shadow-[0_0_15px_rgba(8,120,249,0.2)]"
                      : "bg-black/60 border-white/10 hover:border-heroBlue/40"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-white flex items-center gap-2">
                      <span className="w-2.5 h-2.5 rounded-full bg-heroBlue" />
                      Ask-Everything (Strict Paranoia)
                    </span>
                    {autonomyLevel === "Ask-Everything" && (
                      <span className="text-xs font-bold text-heroBlue">ACTIVE</span>
                    )}
                  </div>
                  <p className="text-xs text-steelMuted leading-relaxed">
                    Prompts for operator confirmation on every single tool invocation beyond pure internal status queries. Maximum oversight.
                  </p>
                </div>

                {/* Turbo */}
                <div
                  onClick={() => onAutonomyChange("Turbo")}
                  className={`p-4 rounded-lg border transition cursor-pointer space-y-2 ${
                    autonomyLevel === "Turbo"
                      ? "bg-crimsonCore/20 border-crimsonCore shadow-[0_0_15px_rgba(255,48,72,0.25)]"
                      : "bg-black/60 border-white/10 hover:border-crimsonCore/40"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-white flex items-center gap-2">
                      <span className="w-2.5 h-2.5 rounded-full bg-crimsonCore" />
                      Turbo (Timed Developer Acceleration)
                    </span>
                    {autonomyLevel === "Turbo" && (
                      <span className="text-xs font-bold text-crimsonCore">ACTIVE</span>
                    )}
                  </div>
                  <p className="text-xs text-steelMuted leading-relaxed">
                    Temporarily permits T1/T2 actions within strictly allowlisted project folders.
                    Never bypasses T3 external communications, T4 destructive actions, or forbidden categories.
                  </p>
                </div>
              </div>
            </div>
          )}

          {/* 4. ALLOWLISTS */}
          {activeSection === "allowlists" && (
            <div className="h-full">
              <AllowlistEditorPanel
                allowlist={allowlist}
                onAddApp={onAddApp}
                onRemoveApp={onRemoveApp}
                onAddFolder={onAddFolder}
                onRemoveFolder={onRemoveFolder}
                onAddDomain={onAddDomain}
                onRemoveDomain={onRemoveDomain}
              />
            </div>
          )}

          {/* 5. OPERATOR & INTEGRATIONS */}
          {activeSection === "operator" && (
            <div className="h-full">
              <OperatorSettingsPanel />
            </div>
          )}

          {/* 6. SYSTEM HEALTH & DIAGNOSTICS */}
          {activeSection === "health" && (
            <div className="space-y-6">
              <SystemHealthPanel
                metrics={metrics}
                connectionStatus={connectionStatus}
                activeModel={activeModel}
                onRunBenchmark={() => onRunBenchmark(activeModel)}
                isBenchmarking={isBenchmarking}
                benchmarkResults={benchmarkResults}
              />

              <div className="p-4 rounded-lg bg-black/60 border border-cyanGlow/25 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-white uppercase tracking-wider">
                    Live Backend Diagnostics
                  </span>
                  <button
                    type="button"
                    onClick={handleRunDiagnostics}
                    disabled={diagnosticsRunning}
                    className="px-3 py-1.5 rounded bg-cyanGlow/20 border border-cyanGlow/40 text-cyanGlow hover:bg-cyanGlow/30 text-xs font-bold transition flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
                  >
                    <RotateCw size={13} className={diagnosticsRunning ? "animate-spin" : ""} />
                    <span>{diagnosticsRunning ? "Running Diagnostics..." : "Run Diagnostics"}</span>
                  </button>
                </div>
                {diagnosticsResult && (
                  <pre className="p-3 rounded bg-panelDark border border-white/10 text-xs text-cyanGlow whitespace-pre-wrap leading-relaxed">
                    {diagnosticsResult}
                  </pre>
                )}
              </div>
            </div>
          )}

          {/* 6. DATA & PRIVACY */}
          {activeSection === "data" && (
            <div className="space-y-6">
              <div className="border-b border-cyanGlow/15 pb-2">
                <h3 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
                  <Database size={16} className="text-cyanGlow" />
                  Data Storage, Snapshots &amp; Privacy
                </h3>
                <p className="text-xs text-steelMuted mt-1">
                  Local SQLite database, snapshots, and privacy controls.
                </p>
              </div>

              {/* Data Location & OneDrive Warning */}
              <div className="p-4 rounded-lg bg-black/60 border border-cyanGlow/25 space-y-2">
                <span className="text-xs font-bold text-white uppercase tracking-wider flex items-center gap-2">
                  <Lock size={14} className="text-cyanGlow" />
                  Data Directory &amp; Sync Isolation
                </span>
                <p className="text-xs text-steelMuted leading-relaxed">
                  The default runtime data location is:
                </p>
                <code className="block p-2 rounded bg-panelDark text-cyanGlow text-xs">
                  %LOCALAPPDATA%\JARVIS\data
                </code>
                <div className="p-2.5 rounded bg-amber-500/10 border border-amber-500/30 text-amber-400 text-xs flex items-start gap-2">
                  <AlertTriangle size={15} className="shrink-0 mt-0.5" />
                  <span>
                    Keep runtime data outside cloud-synced folders. A completed snapshot reports its
                    actual location below; custom backend configurations may use another local path.
                  </span>
                </div>
              </div>

              {/* Backup & Snapshot */}
              <div className="p-4 rounded-lg bg-black/60 border border-cyanGlow/25 space-y-3">
                <div className="flex items-center justify-between">
                  <div>
                    <span className="text-xs font-bold text-white uppercase tracking-wider block">
                      Atomic Database Snapshot
                    </span>
                    <span className="text-[11px] text-steelMuted">
                      Create an online SQLite backup in the backend's local backup directory.
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={handleCreateBackup}
                    disabled={backupRunning}
                    className="px-3 py-1.5 rounded bg-cyanGlow/20 border border-cyanGlow/40 text-cyanGlow hover:bg-cyanGlow/30 text-xs font-bold transition flex items-center gap-1.5 cursor-pointer"
                  >
                    <Database size={13} />
                    <span>{backupRunning ? "Creating snapshot..." : "Snapshot Now"}</span>
                  </button>
                </div>
                {backupMsg && (
                  <p role="status" className={`text-xs font-semibold break-all ${backupFailed ? "text-red-300" : "text-hudSuccess"}`}>{backupMsg}</p>
                )}
              </div>

              {/* True Wipe / Forget Everything */}
              <div className="p-4 rounded-lg bg-crimsonCore/10 border border-crimsonCore/40 space-y-3">
                <div className="flex items-center justify-between">
                  <div>
                    <span className="text-xs font-bold text-crimsonCore uppercase tracking-wider block">
                      Forget-Everything &amp; True Wipe (T4)
                    </span>
                    <span className="text-[11px] text-steelMuted">
                      Permanently delete memories, conversation history, and optionally backup files.
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => setShowWipeModal(true)}
                    className="px-3.5 py-1.5 rounded bg-crimsonCore text-white hover:bg-crimsonCore/80 text-xs font-bold shadow-[0_0_12px_rgba(255,48,72,0.4)] transition cursor-pointer"
                  >
                    Purge Data
                  </button>
                </div>
              </div>

              {/* Wipe Modal */}
              {showWipeModal && (
                <div
                  className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-void/90 backdrop-blur-sm"
                  role="dialog"
                  aria-labelledby="wipe-modal-title"
                >
                  <div className="w-full max-w-md p-5 rounded-lg bg-panelDark border border-crimsonCore/60 shadow-[0_0_25px_rgba(255,48,72,0.3)] space-y-4 font-mono text-xs">
                    <div className="flex items-center gap-2 text-crimsonCore border-b border-crimsonCore/30 pb-3">
                      <AlertTriangle size={18} />
                      <h4 id="wipe-modal-title" className="text-sm font-bold text-white uppercase tracking-wider">
                        Confirm Permanent Data Wipe
                      </h4>
                    </div>
                    <p className="text-steelMuted leading-relaxed">
                      This action will irreversibly delete stored records. This is a Tier 4 destructive operation.
                    </p>
                    <div className="space-y-2">
                      <label className="text-white font-bold block">Scope:</label>
                      <div className="flex gap-4">
                        <label className="flex items-center gap-2 cursor-pointer text-steelMuted">
                          <input
                            type="radio"
                            name="wipeScope"
                            checked={wipeScope === "memories_only"}
                            onChange={() => setWipeScope("memories_only")}
                            className="accent-crimsonCore"
                          />
                          <span>Memories Only</span>
                        </label>
                        <label className="flex items-center gap-2 cursor-pointer text-steelMuted">
                          <input
                            type="radio"
                            name="wipeScope"
                            checked={wipeScope === "everything"}
                            onChange={() => setWipeScope("everything")}
                            className="accent-crimsonCore"
                          />
                          <span>Everything (All Records)</span>
                        </label>
                      </div>
                    </div>
                    <div className="pt-2">
                      <label className="flex items-center gap-2 cursor-pointer text-steelMuted">
                        <input
                          type="checkbox"
                          checked={deleteBackups}
                          onChange={(e) => setDeleteBackups(e.target.checked)}
                          className="accent-crimsonCore"
                        />
                        <span>Also purge database backup snapshots in data/backups/</span>
                      </label>
                    </div>
                    <div className="flex justify-end gap-3 pt-4 border-t border-white/10">
                      <button
                        type="button"
                        onClick={() => setShowWipeModal(false)}
                        className="px-3 py-1.5 rounded border border-white/20 text-steelMuted hover:text-white"
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        onClick={handleExecuteWipe}
                        className="px-4 py-1.5 rounded bg-crimsonCore text-white font-bold hover:bg-crimsonCore/80"
                      >
                        Confirm Wipe
                      </button>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* 7. WEATHER LOCATION */}
          {activeSection === "weather" && (
            <div className="space-y-6">
              <div className="border-b border-cyanGlow/15 pb-2">
                <h3 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
                  <CloudSun size={16} className="text-cyanGlow" />
                  Weather Location Configuration
                </h3>
                <p className="text-xs text-steelMuted mt-1">
                  Configures the coordinates used for morning briefing and schedule weather forecasts.
                </p>
              </div>

              <div className="p-3 rounded-lg bg-panelDark border border-cyanGlow/25 text-xs text-steelMuted space-y-1">
                <span className="text-cyanGlow font-bold">
                  [Outbound External Request Notice]
                </span>
                <p>
                  Weather forecasts query the Open-Meteo public API without authentication. Coordinates leave your machine when briefings generate.
                </p>
              </div>

              <form onSubmit={handleSaveWeather} className="p-4 rounded-lg bg-black/60 border border-cyanGlow/25 space-y-4">
                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-white uppercase tracking-wider">
                    City / Location Name
                  </label>
                  <input
                    type="text"
                    value={weatherLoc.location_name}
                    onChange={(e) => setWeatherLoc({ ...weatherLoc, location_name: e.target.value })}
                    className="w-full bg-panelDark border border-cyanGlow/30 rounded p-2 text-xs text-white"
                    placeholder="e.g. Varanasi, India"
                    required
                  />
                </div>

                <div className="grid grid-cols-2 gap-4">
                  <div className="space-y-1.5">
                    <label className="text-xs font-bold text-white uppercase tracking-wider">
                      Latitude
                    </label>
                    <input
                      type="number"
                      step="any"
                      value={weatherLoc.latitude}
                      onChange={(e) => setWeatherLoc({ ...weatherLoc, latitude: parseFloat(e.target.value) || 0 })}
                      className="w-full bg-panelDark border border-cyanGlow/30 rounded p-2 text-xs text-white"
                      required
                    />
                  </div>

                  <div className="space-y-1.5">
                    <label className="text-xs font-bold text-white uppercase tracking-wider">
                      Longitude
                    </label>
                    <input
                      type="number"
                      step="any"
                      value={weatherLoc.longitude}
                      onChange={(e) => setWeatherLoc({ ...weatherLoc, longitude: parseFloat(e.target.value) || 0 })}
                      className="w-full bg-panelDark border border-cyanGlow/30 rounded p-2 text-xs text-white"
                      required
                    />
                  </div>
                </div>

                {weatherError && (
                  <p className="text-xs text-crimsonCore font-semibold">{weatherError}</p>
                )}
                {weatherSavedMsg && (
                  <p className="text-xs text-hudSuccess font-semibold">Weather location updated!</p>
                )}

                <div className="flex justify-end pt-2">
                  <button
                    type="submit"
                    className="px-4 py-2 rounded bg-cyanGlow text-black font-bold text-xs hover:bg-cyanGlow/90 transition shadow-[0_0_10px_rgba(0,229,255,0.3)] cursor-pointer"
                  >
                    Save Weather Location
                  </button>
                </div>
              </form>
            </div>
          )}

          {/* 8. ADVANCED */}
          {activeSection === "advanced" && (
            <div className="space-y-6">
              <DesktopPreferencesPanel />
              <div className="border-b border-cyanGlow/15 pb-2">
                <h3 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
                  <Sliders size={16} className="text-cyanGlow" />
                  Advanced Developer Settings &amp; Security
                </h3>
                <p className="text-xs text-steelMuted mt-1">
                  Token rotation, log verbosity, and local host security invariants.
                </p>
              </div>

              <div className="p-4 rounded-lg bg-black/60 border border-cyanGlow/25 space-y-3">
                <span className="text-xs font-bold text-white uppercase tracking-wider block">
                  Session Token Rotation
                </span>
                <p className="text-xs text-steelMuted leading-relaxed">
                  Session credentials are stored outside the project in your local JARVIS secrets directory.
                  Use the explicit token rotation script when rotation is needed; a normal restart preserves your session.
                </p>
              </div>

              <div className="p-4 rounded-lg bg-black/60 border border-cyanGlow/25 space-y-3">
                <span className="text-xs font-bold text-white uppercase tracking-wider block">
                  Network Invariants
                </span>
                <ul className="text-xs text-steelMuted space-y-1.5 list-disc list-inside">
                  <li>Backend strictly bound to loopback: <code className="text-white">127.0.0.1:8000</code></li>
                  <li>Zero CORS wildcard access; Origin header strictly validated.</li>
                  <li>All REST and WebSocket routes require bearer token authentication.</li>
                  <li>Zero external web requests except user-configured search and weather endpoints.</li>
                </ul>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
export default SettingsView;
