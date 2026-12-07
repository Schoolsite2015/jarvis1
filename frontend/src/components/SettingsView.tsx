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
  VolumeX,
  Lock,
  Zap,
  Palette,
  Sun,
  Moon,
  Monitor,
  Check,
  Smartphone,
  PhoneCall,
} from "lucide-react";
import { AutonomyLevel, BenchmarkData, SystemMetrics, VoiceStackStatus } from "../types/hud";
import { AllowlistEditorPanel } from "./AllowlistEditorPanel";
import { SystemHealthPanel } from "./SystemHealthPanel";
import { OperatorSettingsPanel } from "./OperatorSettingsPanel";
import { api } from "../api/client";
import { DesktopPreferencesPanel } from "./DesktopPreferencesPanel";
import { BenchmarkResults } from "./BenchmarkResults";
import { CompanionPanel } from "./CompanionPanel";
import { PageHeader } from "./PageHeader";
import { Banner, Button, Card, Checkbox, Chip, Input, Modal, Select } from "./ui";
import { ACCENT_OPTIONS, AccentChoice, ThemePreference, useTheme } from "../theme/theme";
import { COPY } from "../copy";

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
  onToast?: (level: "info" | "warning" | "error" | "success", title: string, message: string) => void;
}

type SettingsSection =
  | "appearance"
  | "models"
  | "voice"
  | "autonomy"
  | "allowlists"
  | "operator"
  | "companion"
  | "health"
  | "data"
  | "weather"
  | "advanced";

const VOICE_OPTIONS = [
  { value: "Microsoft David Desktop", label: "Microsoft David Desktop (English US - Male)" },
  { value: "Microsoft Zira Desktop", label: "Microsoft Zira Desktop (English US - Female)" },
];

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
  onToast,
}) => {
  const [activeSection, setActiveSection] = useState<SettingsSection>("models");
  const [storedBenchmarks, setStoredBenchmarks] = useState<BenchmarkData[]>([]);
  const displayedBenchmarks = benchmarkResults.length ? benchmarkResults : storedBenchmarks;

  const { themePref, resolvedTheme, setThemePref, accent, setAccent } = useTheme();
  const [appearanceSaved, setAppearanceSaved] = useState(false);

  const [weatherLoc, setWeatherLoc] = useState({
    location_name: "Varanasi, India",
    latitude: 25.3176,
    longitude: 82.9739,
  });
  const [weatherSavedMsg, setWeatherSavedMsg] = useState(false);
  const [weatherError, setWeatherError] = useState<string | null>(null);

  const [roleMapping, setRoleMapping] = useState<Record<string, string> | null>(null);
  const refreshRoleMapping = () =>
    api
      .getModelRoleConfig()
      .then(setRoleMapping)
      .catch(() => setRoleMapping(null));

  const [diagnosticsRunning, setDiagnosticsRunning] = useState(false);
  const [diagnosticsResult, setDiagnosticsResult] = useState<string | null>(null);

  const [backupMsg, setBackupMsg] = useState<string | null>(null);
  const [backupRunning, setBackupRunning] = useState(false);
  const [backupFailed, setBackupFailed] = useState(false);

  const [showWipeModal, setShowWipeModal] = useState(false);
  const [wipeScope, setWipeScope] = useState<"memories_only" | "everything">("memories_only");
  const [deleteBackups, setDeleteBackups] = useState(true);
  const [wipeError, setWipeError] = useState<string | null>(null);

  // Call Center realtime voice provider settings
  const [callProvider, setCallProvider] = useState("gemini_live");
  const [callModel, setCallModel] = useState("gemini-3.8-live");
  const [callVoiceName, setCallVoiceName] = useState("Kore");
  const [callApiVersion, setCallApiVersion] = useState("v1beta");
  const [callApiKeyInput, setCallApiKeyInput] = useState("");
  const [callKeyConfigured, setCallKeyConfigured] = useState(false);
  const [callKeyHint, setCallKeyHint] = useState<string | null>(null);
  const [callSuggestedModels, setCallSuggestedModels] = useState<string[]>([
    "gemini-3.8-live",
    "gemini-3.1-flash-live-preview",
    "gemini-2.5-flash-native-audio-preview-12-2025",
  ]);
  const [callProviderSaving, setCallProviderSaving] = useState(false);
  const [callProviderMsg, setCallProviderMsg] = useState<string | null>(null);
  const [callProviderErr, setCallProviderErr] = useState<string | null>(null);

  const loadCallProviderSettings = () => {
    api
      .receptionistSettings?.()
      .then((cfg) => {
        if (!cfg) return;
        if (cfg.provider) setCallProvider(cfg.provider);
        if (cfg.model) setCallModel(cfg.model);
        if (cfg.voice_name) setCallVoiceName(cfg.voice_name);
        if (cfg.api_version) setCallApiVersion(cfg.api_version);
        setCallKeyConfigured(Boolean(cfg.api_key_configured));
        setCallKeyHint(cfg.api_key_hint || null);
        if (Array.isArray(cfg.suggested_models) && cfg.suggested_models.length) {
          setCallSuggestedModels(cfg.suggested_models);
        }
      })
      .catch(() => {});
  };

  useEffect(() => {
    loadCallProviderSettings();
    api
      .getLatestBenchmark()
      .then((results) => {
        if (Array.isArray(results)) setStoredBenchmarks(results);
      })
      .catch(() => {});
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
    api
      .getModelRoleConfig()
      .then((roles) => {
        if (current) setRoleMapping(roles);
      })
      .catch(() => {
        if (current) setRoleMapping(null);
      });
    return () => {
      current = false;
    };
  }, [activeModel, installedModels]);

  const markAppearanceSaved = () => {
    setAppearanceSaved(true);
    onToast?.("success", "Saved", COPY.toasts.appearanceUpdated);
    window.setTimeout(() => setAppearanceSaved(false), 2200);
  };

  const handleSaveCallProvider = async (e: React.FormEvent, clearKey = false) => {
    e.preventDefault();
    setCallProviderSaving(true);
    setCallProviderErr(null);
    setCallProviderMsg(null);
    try {
      const updated = await api.updateReceptionistSettings({
        provider: callProvider,
        model: callModel.trim() || "gemini-3.8-live",
        voice_name: callVoiceName.trim() || "Kore",
        api_version: callApiVersion.trim() || "v1beta",
        ...(clearKey
          ? { clear_api_key: true }
          : callApiKeyInput.trim()
          ? { api_key: callApiKeyInput.trim() }
          : {}),
      });
      setCallKeyConfigured(Boolean(updated.api_key_configured));
      setCallKeyHint(updated.api_key_hint || null);
      setCallApiKeyInput("");
      setCallProviderMsg(
        clearKey
          ? "Gemini API key cleared from secure storage."
          : "Call Center voice provider settings saved."
      );
      onToast?.("success", "Saved", COPY.toasts.saved);
    } catch (err: any) {
      setCallProviderErr(err?.message || "Failed to save Call Center voice provider settings");
    } finally {
      setCallProviderSaving(false);
    }
  };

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
      onToast?.("success", "Saved", COPY.toasts.saved);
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
          `Autonomy: ${security.autonomy_level}; emergency stop: ${
            security.kill_switch_active ? "active" : "inactive"
          }\n` +
          `Memory: ${system.ram_used_gb} / ${system.ram_total_gb} GB; CPU: ${system.cpu_percent}%\n` +
          `Database integrity and inference quality require their separate checks.`
      );
    } catch (error) {
      setDiagnosticsResult(
        `Diagnostics unavailable: ${error instanceof Error ? error.message : String(error)}`
      );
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
      onToast?.("success", "Saved", "Database snapshot saved locally.");
    } catch (error) {
      setBackupFailed(true);
      setBackupMsg(
        `Snapshot failed: ${error instanceof Error ? error.message : String(error)}`
      );
    } finally {
      setBackupRunning(false);
    }
  };

  const handleExecuteWipe = async () => {
    setWipeError(null);
    try {
      await onWipeData(wipeScope, deleteBackups);
      setShowWipeModal(false);
    } catch (err: any) {
      setWipeError(`Wipe failed: ${err.message}`);
    }
  };

  const navButtons: { id: SettingsSection; label: string; icon: React.ReactNode }[] = [
    { id: "appearance", label: "Appearance", icon: <Palette size={16} /> },
    { id: "models", label: "Models & Brain", icon: <Cpu size={16} /> },
    { id: "voice", label: "Voice & Speech", icon: <Volume2 size={16} /> },
    { id: "autonomy", label: "Autonomy & Trust", icon: <Shield size={16} /> },
    { id: "allowlists", label: "Allowlists", icon: <ListFilter size={16} /> },
    { id: "operator", label: "Operator & Integrations", icon: <Zap size={16} /> },
    { id: "companion", label: "Android Companion", icon: <Smartphone size={16} /> },
    { id: "health", label: "System Health", icon: <Activity size={16} /> },
    { id: "data", label: "Data & Privacy", icon: <Database size={16} /> },
    { id: "weather", label: "Weather Location", icon: <CloudSun size={16} /> },
    { id: "advanced", label: "Advanced", icon: <Sliders size={16} /> },
  ];

  const themeChoices: { id: ThemePreference; label: string; help: string; icon: React.ReactNode }[] = [
    { id: "night", label: "Night", help: "Warm carbon surface", icon: <Moon size={16} /> },
    { id: "day", label: "Day", help: "Warm paper & crisp black ink", icon: <Sun size={16} /> },
    {
      id: "system",
      label: "System",
      help: `Follows Windows (${resolvedTheme === "day" ? "Day" : "Night"})`,
      icon: <Monitor size={16} />,
    },
  ];

  return (
    <div className="flex flex-col h-full overflow-hidden">
      <PageHeader
        title={COPY.pages.settings.title}
        subtitle={`System configuration & settings — ${COPY.pages.settings.subtitle}`}
      />

      <div className="flex-1 overflow-y-auto px-6 py-5">
        <div className="max-w-[1440px] mx-auto flex flex-col md:flex-row gap-6 items-start">
          {/* Left Category Rail */}
          <nav
            aria-label="Settings categories"
            className="w-full md:w-60 shrink-0 rounded-[18px] bg-surface-1 border border-line p-2 space-y-1"
          >
            {navButtons.map((btn) => {
              const active = activeSection === btn.id;
              return (
                <button
                  key={btn.id}
                  type="button"
                  onClick={() => setActiveSection(btn.id)}
                  className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-[12px] text-[13px] font-medium transition-colors cursor-pointer text-left ${
                    active
                      ? "bg-surface-3 text-text border border-line-strong"
                      : "text-text-2 hover:text-text hover:bg-surface-2 border border-transparent"
                  }`}
                >
                  <span className={active ? "text-text" : "text-text-3"}>{btn.icon}</span>
                  <span>{btn.label}</span>
                </button>
              );
            })}
          </nav>

          {/* Right Content Canvas */}
          <div className="flex-1 min-w-0 w-full space-y-5">
            {/* APPEARANCE */}
            {activeSection === "appearance" && (
              <div className="space-y-5 max-w-3xl">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-3">
                  <div>
                    <h2 className="font-display text-base font-semibold text-text flex items-center gap-2">
                      <Palette size={16} className="text-text-2" aria-hidden="true" />
                      Theme &amp; accent appearance
                    </h2>
                    <p className="text-xs text-text-2 mt-1">
                      Applies immediately in your browser and persists locally across restarts.
                    </p>
                  </div>
                  {appearanceSaved && (
                    <span role="status">
                      <Chip tone="success">
                        <Check size={12} />
                        Saved
                      </Chip>
                    </span>
                  )}
                </div>

                <Card className="space-y-4">
                  <div>
                    <h3 className="text-sm font-semibold text-text">Theme mode</h3>
                    <p className="text-xs text-text-2 mt-0.5">
                      Choose between Night, Day, or following your Windows color scheme.
                    </p>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    {themeChoices.map((choice) => {
                      const selected = themePref === choice.id;
                      return (
                        <button
                          key={choice.id}
                          type="button"
                          onClick={() => {
                            setThemePref(choice.id);
                            markAppearanceSaved();
                          }}
                          className={`rounded-[14px] border p-3.5 text-left transition-colors cursor-pointer space-y-1.5 ${
                            selected
                              ? "bg-surface-3 border-line-strong"
                              : "bg-surface-1 border-line hover:bg-surface-2"
                          }`}
                        >
                          <div className="flex items-center justify-between">
                            <span className="inline-flex items-center gap-2 text-sm font-semibold text-text">
                              {choice.icon}
                              {choice.label}
                            </span>
                            {selected && <Check size={15} className="text-text" />}
                          </div>
                          <p className="text-xs text-text-2">{choice.help}</p>
                        </button>
                      );
                    })}
                  </div>
                </Card>

                <Card className="space-y-4">
                  <div>
                    <h3 className="text-sm font-semibold text-text">Accent highlight</h3>
                    <p className="text-xs text-text-2 mt-0.5">
                      Colors primary highlights, active navigation pills, and Night-mode primary buttons.
                    </p>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    {ACCENT_OPTIONS.map((opt) => {
                      const selected = accent === opt.id;
                      return (
                        <button
                          key={opt.id}
                          type="button"
                          onClick={() => {
                            setAccent(opt.id as AccentChoice);
                            markAppearanceSaved();
                          }}
                          className={`rounded-[14px] border p-3 text-left transition-colors cursor-pointer flex items-center justify-between gap-2 ${
                            selected
                              ? "bg-surface-3 border-line-strong"
                              : "bg-surface-1 border-line hover:bg-surface-2"
                          }`}
                        >
                          <div className="flex items-center gap-2.5">
                            <span
                              className="w-5 h-5 rounded-full border border-line-strong shrink-0"
                              style={{ backgroundColor: opt.swatch }}
                              aria-hidden="true"
                            />
                            <span className="text-sm font-medium text-text">{opt.label}</span>
                          </div>
                          {selected && <Check size={14} className="text-text" />}
                        </button>
                      );
                    })}
                  </div>
                </Card>
              </div>
            )}

            {/* COMPANION */}
            {activeSection === "companion" && <CompanionPanel />}

            {/* MODELS & BRAIN */}
            {activeSection === "models" && (
              <div className="space-y-5 max-w-4xl">
                <div className="border-b border-line pb-3">
                  <h2 className="font-display text-base font-semibold text-text flex items-center gap-2">
                    <Cpu size={16} className="text-text-2" aria-hidden="true" />
                    Local AI brain &amp; model routing
                  </h2>
                  <p className="text-xs text-text-2 mt-1">
                    Ollama local loopback inference. All models run CPU-only on your machine.
                  </p>
                </div>

                <Banner tone="neutral" title="Hardware baseline (CPU-only)">
                  System uses Intel Core i5-12400F (6 physical cores, 12 threads) and 16 GB DDR4.
                  GPU is legacy Fermi (GT 610) without modern compute support. Inference runs CPU-only
                  via installed Ollama models. Benchmark the selected model for actual performance.
                </Banner>

                <Card className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-sm font-semibold text-text">Primary active model</span>
                    <Chip>{activeModel}</Chip>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    {installedModels.map((m) => {
                      const active = activeModel === m;
                      return (
                        <button
                          key={m}
                          type="button"
                          onClick={() => onSelectModel(m)}
                          className={`p-3.5 rounded-[14px] border text-left transition-colors cursor-pointer ${
                            active
                              ? "bg-surface-3 border-line-strong"
                              : "bg-surface-1 border-line hover:bg-surface-2"
                          }`}
                        >
                          <div className="font-semibold text-sm text-text font-mono">{m}</div>
                          <div className="text-xs mt-1 text-text-2">
                            {active ? "Active primary" : "Click to select"}
                          </div>
                        </button>
                      );
                    })}
                    {installedModels.length === 0 && (
                      <p className="text-xs text-text-2 col-span-full">
                        Installed model list unavailable. Wait for the local provider connection.
                      </p>
                    )}
                  </div>

                  <p className="text-xs text-text-3">Your choice is saved locally for the next launch.</p>
                  {!installedModels.includes(activeModel) && (
                    <Banner tone="warning" role="status">
                      Selected model unavailable. Check the local provider or choose an installed model.
                    </Banner>
                  )}
                </Card>

                <Card className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-sm font-semibold text-text">
                      Model role configuration (read-only)
                    </span>
                    <Button type="button" variant="secondary" size="sm" onClick={refreshRoleMapping}>
                      Refresh role mappings
                    </Button>
                  </div>
                  {roleMapping ? (
                    <dl
                      aria-label="Model role assignments"
                      className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs"
                    >
                      {Object.entries(roleMapping).map(([role, model]) => (
                        <div
                          key={role}
                          className="rounded-[12px] bg-surface-1 border border-line p-3 space-y-0.5"
                        >
                          <dt className="text-text-3">{role.replace(/_/g, " ")}</dt>
                          <dd className="text-text font-mono font-medium break-all">
                            {model}
                            {!installedModels.includes(model) && (
                              <span className="text-text-3 font-sans">
                                {" "}
                                · not in installed model list
                              </span>
                            )}
                          </dd>
                        </div>
                      ))}
                    </dl>
                  ) : (
                    <p className="text-xs text-text-3">Role configuration unavailable.</p>
                  )}
                </Card>

                <Card className="space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <h3 className="text-sm font-semibold text-text">Hardware benchmark runner</h3>
                      <p className="text-xs text-text-2 mt-0.5">
                        Measures real token throughput and TTFT on your CPU baseline.
                      </p>
                    </div>
                    <Button
                      type="button"
                      variant="primary"
                      onClick={() => onRunBenchmark(activeModel)}
                      disabled={isBenchmarking}
                      className="gap-1.5"
                    >
                      <Play size={13} />
                      <span>{isBenchmarking ? "Benchmarking..." : "Run TTFT & Speed Benchmark"}</span>
                    </Button>
                  </div>
                  {displayedBenchmarks.length > 0 && (
                    <BenchmarkResults results={displayedBenchmarks} />
                  )}
                </Card>
              </div>
            )}

            {/* VOICE & SPEECH */}
            {activeSection === "voice" && (
              <div className="space-y-5 max-w-3xl">
                <div className="border-b border-line pb-3">
                  <h2 className="font-display text-base font-semibold text-text flex items-center gap-2">
                    <Volume2 size={16} className="text-text-2" aria-hidden="true" />
                    Voice synthesizer &amp; speech recognition
                  </h2>
                  <p className="text-xs text-text-2 mt-1">
                    Local Windows Speech API (SAPI5) TTS and offline speech recognition.
                  </p>
                </div>

                <Card className="space-y-5">
                  <Select
                    label="Active TTS Voice"
                    ariaLabel="Active TTS Voice"
                    value={voiceStackStatus.active_voice}
                    onChange={(val) => onSelectVoice?.(val)}
                    options={VOICE_OPTIONS}
                  />

                  <div className="space-y-2">
                    <div className="flex items-center justify-between text-xs">
                      <label htmlFor="settings-speech-rate" className="font-medium text-text">
                        Speech rate
                      </label>
                      <span className="font-mono font-semibold tabular-nums text-text">
                        {voiceStackStatus.speech_rate}x
                      </span>
                    </div>
                    <input
                      id="settings-speech-rate"
                      type="range"
                      min="0.5"
                      max="2.0"
                      step="0.1"
                      value={voiceStackStatus.speech_rate}
                      onChange={(e) => onSetSpeechRate?.(parseFloat(e.target.value))}
                      className="w-full accent-[var(--accent)] cursor-pointer"
                    />
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-line">
                    <div className="space-y-0.5">
                      <span className="text-sm font-medium text-text">Voice audio output</span>
                      <p className="text-xs text-text-2">Mute or enable synthesized audio responses</p>
                    </div>
                    <Button
                      type="button"
                      variant={voiceStackStatus.is_muted ? "danger" : "secondary"}
                      size="sm"
                      onClick={() => onSetMuted?.(!voiceStackStatus.is_muted)}
                      className="gap-1.5"
                    >
                      {voiceStackStatus.is_muted ? <VolumeX size={14} /> : <Volume2 size={14} />}
                      <span>{voiceStackStatus.is_muted ? "Muted" : "Enabled"}</span>
                    </Button>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-line">
                    <div className="space-y-0.5">
                      <span className="text-sm font-medium text-text">Wake word ("Hey JARVIS")</span>
                      <p className="text-xs text-text-2">Local openWakeWord engine (CPU-optimized)</p>
                    </div>
                    <Button
                      type="button"
                      variant={voiceStackStatus.wake_word_enabled ? "primary" : "secondary"}
                      size="sm"
                      onClick={() => onToggleWakeWord?.(!voiceStackStatus.wake_word_enabled)}
                    >
                      {voiceStackStatus.wake_word_enabled ? "On" : "Off"}
                    </Button>
                  </div>
                </Card>

                <Card className="space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h3 className="text-sm font-semibold text-text flex items-center gap-2">
                        <PhoneCall size={15} className="text-text-2" aria-hidden="true" />
                        Call Center realtime voice provider
                      </h3>
                      <p className="text-xs text-text-2 mt-0.5">
                        Used only for Call Center conversations. Local Ollama remains active for everything else.
                      </p>
                    </div>
                    <Chip tone={callKeyConfigured ? "success" : "warning"}>
                      {callKeyConfigured
                        ? `API key saved (${callKeyHint || "configured"})`
                        : "API key not set"}
                    </Chip>
                  </div>

                  <form onSubmit={(e) => void handleSaveCallProvider(e, false)} className="space-y-4">
                    <Select
                      label="Call Center Voice Provider"
                      ariaLabel="Call Center Voice Provider"
                      value={callProvider}
                      onChange={setCallProvider}
                      options={[
                        {
                          value: "gemini_live",
                          label: "Gemini Live API (Cloud native audio — Hindi/English/Hinglish)",
                        },
                        {
                          value: "local_offline",
                          label: "Offline fallback (Local CPU: Whisper + Ollama)",
                        },
                      ]}
                    />

                    <div className="space-y-2">
                      <Input
                        type="text"
                        label="Realtime live model name"
                        aria-label="Realtime live model name"
                        value={callModel}
                        onChange={(e) => setCallModel(e.target.value)}
                        placeholder="gemini-3.8-live"
                        helperText="Editable because Gemini Live preview model names change."
                      />
                      <div className="flex flex-wrap gap-1.5">
                        {callSuggestedModels.map((preset) => (
                          <button
                            key={preset}
                            type="button"
                            onClick={() => setCallModel(preset)}
                            className={`px-2.5 py-1 rounded-full text-xs border transition-colors cursor-pointer font-mono ${
                              callModel === preset
                                ? "bg-surface-3 border-line-strong text-text"
                                : "bg-surface-1 border-line text-text-2 hover:text-text"
                            }`}
                          >
                            {preset}
                          </button>
                        ))}
                      </div>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <Input
                        type="text"
                        label="Voice preset"
                        aria-label="Voice preset"
                        value={callVoiceName}
                        onChange={(e) => setCallVoiceName(e.target.value)}
                        placeholder="Kore"
                      />
                      <Input
                        type="text"
                        label="Live API version"
                        aria-label="Live API version"
                        value={callApiVersion}
                        onChange={(e) => setCallApiVersion(e.target.value)}
                        placeholder="v1beta"
                      />
                    </div>

                    <Input
                      type="password"
                      label="Gemini API Key (secure Windows DPAPI storage)"
                      aria-label="Gemini API Key"
                      value={callApiKeyInput}
                      onChange={(e) => setCallApiKeyInput(e.target.value)}
                      placeholder={
                        callKeyConfigured
                          ? "Enter a new key to replace saved key"
                          : "Paste your Gemini API key (stored encrypted)"
                      }
                      autoComplete="off"
                      helperText="Encrypted with CurrentUser Windows DPAPI outside Git and OneDrive. Never logged or exposed in responses."
                    />

                    {callProviderErr && (
                      <Banner tone="danger" role="alert">
                        {callProviderErr}
                      </Banner>
                    )}
                    {callProviderMsg && (
                      <Banner tone="success" role="status">
                        {callProviderMsg}
                      </Banner>
                    )}

                    <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                      {callKeyConfigured ? (
                        <Button
                          type="button"
                          variant="danger"
                          size="sm"
                          disabled={callProviderSaving}
                          onClick={(e) => void handleSaveCallProvider(e as any, true)}
                        >
                          Clear API Key
                        </Button>
                      ) : (
                        <span />
                      )}
                      <Button type="submit" variant="primary" disabled={callProviderSaving}>
                        {callProviderSaving ? "Saving..." : "Save Call Voice Settings"}
                      </Button>
                    </div>
                  </form>
                </Card>
              </div>
            )}

            {/* AUTONOMY & TRUST */}
            {activeSection === "autonomy" && (
              <div className="space-y-5 max-w-3xl">
                <div className="border-b border-line pb-3">
                  <h2 className="font-display text-base font-semibold text-text flex items-center gap-2">
                    <Shield size={16} className="text-text-2" aria-hidden="true" />
                    Autonomy level &amp; security permissions
                  </h2>
                  <p className="text-xs text-text-2 mt-1">
                    Enforce human-in-the-loop confirmation before executing system actions.
                  </p>
                </div>

                <div className="space-y-3">
                  <button
                    type="button"
                    onClick={() => onAutonomyChange("Balanced")}
                    className={`w-full text-left p-4 rounded-[16px] border transition-colors cursor-pointer space-y-1.5 ${
                      autonomyLevel === "Balanced"
                        ? "bg-surface-3 border-line-strong"
                        : "bg-surface-2 border-line hover:bg-surface-3/60"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-text flex items-center gap-2">
                        <span className="w-2.5 h-2.5 rounded-full bg-success" aria-hidden="true" />
                        Balanced (Default Recommended)
                      </span>
                      {autonomyLevel === "Balanced" && <Chip tone="success">Active</Chip>}
                    </div>
                    <p className="text-xs text-text-2 leading-relaxed">
                      Auto-allows harmless read-only queries (T0) and low-risk local actions (T1).
                      Requires explicit confirmation preview for file modifications (T2), external
                      side effects (T3), and deletions (T4).
                    </p>
                  </button>

                  <button
                    type="button"
                    onClick={() => onAutonomyChange("Ask-Everything")}
                    className={`w-full text-left p-4 rounded-[16px] border transition-colors cursor-pointer space-y-1.5 ${
                      autonomyLevel === "Ask-Everything"
                        ? "bg-surface-3 border-line-strong"
                        : "bg-surface-2 border-line hover:bg-surface-3/60"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-text flex items-center gap-2">
                        <span className="w-2.5 h-2.5 rounded-full bg-warning" aria-hidden="true" />
                        Ask-Everything (Strict Paranoia)
                      </span>
                      {autonomyLevel === "Ask-Everything" && <Chip tone="warning">Active</Chip>}
                    </div>
                    <p className="text-xs text-text-2 leading-relaxed">
                      Prompts for operator confirmation on every tool invocation beyond internal
                      status queries. Maximum oversight.
                    </p>
                  </button>

                  <button
                    type="button"
                    onClick={() => onAutonomyChange("Turbo")}
                    className={`w-full text-left p-4 rounded-[16px] border transition-colors cursor-pointer space-y-1.5 ${
                      autonomyLevel === "Turbo"
                        ? "bg-danger-soft/35 border-danger/50"
                        : "bg-surface-2 border-line hover:bg-danger-soft/15"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-text flex items-center gap-2">
                        <span className="w-2.5 h-2.5 rounded-full bg-danger" aria-hidden="true" />
                        Turbo (Timed Developer Acceleration)
                      </span>
                      {autonomyLevel === "Turbo" && <Chip tone="danger">Active</Chip>}
                    </div>
                    <p className="text-xs text-text-2 leading-relaxed">
                      Temporarily permits T1/T2 actions within strictly allowlisted project folders.
                      Never bypasses T3 external communications, T4 destructive actions, or forbidden
                      categories.
                    </p>
                  </button>
                </div>
              </div>
            )}

            {/* ALLOWLISTS */}
            {activeSection === "allowlists" && (
              <AllowlistEditorPanel
                allowlist={allowlist}
                onAddApp={onAddApp}
                onRemoveApp={onRemoveApp}
                onAddFolder={onAddFolder}
                onRemoveFolder={onRemoveFolder}
                onAddDomain={onAddDomain}
                onRemoveDomain={onRemoveDomain}
              />
            )}

            {/* OPERATOR & INTEGRATIONS */}
            {activeSection === "operator" && <OperatorSettingsPanel />}

            {/* SYSTEM HEALTH */}
            {activeSection === "health" && (
              <div className="space-y-5 max-w-4xl">
                <SystemHealthPanel
                  metrics={metrics}
                  connectionStatus={connectionStatus}
                  activeModel={activeModel}
                  onRunBenchmark={() => onRunBenchmark(activeModel)}
                  isBenchmarking={isBenchmarking}
                  benchmarkResults={benchmarkResults}
                />

                <Card className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-sm font-semibold text-text">Live backend diagnostics</span>
                    <Button
                      type="button"
                      variant="primary"
                      size="sm"
                      onClick={handleRunDiagnostics}
                      disabled={diagnosticsRunning}
                      className="gap-1.5"
                    >
                      <RotateCw size={13} className={diagnosticsRunning ? "animate-spin" : ""} />
                      <span>{diagnosticsRunning ? "Running Diagnostics..." : "Run Diagnostics"}</span>
                    </Button>
                  </div>
                  {diagnosticsResult && (
                    <pre className="p-3.5 rounded-[12px] bg-surface-1 border border-line text-xs font-mono text-text whitespace-pre-wrap leading-relaxed">
                      {diagnosticsResult}
                    </pre>
                  )}
                </Card>
              </div>
            )}

            {/* DATA & PRIVACY */}
            {activeSection === "data" && (
              <div className="space-y-5 max-w-3xl">
                <div className="border-b border-line pb-3">
                  <h2 className="font-display text-base font-semibold text-text flex items-center gap-2">
                    <Database size={16} className="text-text-2" aria-hidden="true" />
                    Data storage, snapshots &amp; privacy
                  </h2>
                  <p className="text-xs text-text-2 mt-1">
                    Local SQLite database, snapshots, and privacy controls.
                  </p>
                </div>

                <Card className="space-y-3">
                  <div className="flex items-center gap-2 text-sm font-semibold text-text">
                    <Lock size={15} className="text-text-2" aria-hidden="true" />
                    <span>Data directory &amp; sync isolation</span>
                  </div>
                  <p className="text-xs text-text-2">The default runtime data location is:</p>
                  <code className="block p-2.5 rounded-[10px] bg-surface-1 border border-line font-mono text-xs text-text">
                    %LOCALAPPDATA%\JARVIS\data
                  </code>
                  <Banner tone="warning" role="region">
                    Keep runtime data outside cloud-synced folders. A completed snapshot reports its
                    actual location below; custom backend configurations may use another local path.
                  </Banner>
                </Card>

                <Card className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <span className="text-sm font-semibold text-text block">
                        Atomic database snapshot
                      </span>
                      <span className="text-xs text-text-2">
                        Create an online SQLite backup in the backend&apos;s local backup directory.
                      </span>
                    </div>
                    <Button
                      type="button"
                      variant="primary"
                      size="sm"
                      onClick={handleCreateBackup}
                      disabled={backupRunning}
                      className="gap-1.5"
                    >
                      <Database size={13} />
                      <span>{backupRunning ? "Creating snapshot..." : "Snapshot Now"}</span>
                    </Button>
                  </div>
                  {backupMsg && (
                    <Banner tone={backupFailed ? "danger" : "success"} role="status">
                      <span className="break-all font-mono text-xs">{backupMsg}</span>
                    </Banner>
                  )}
                </Card>

                <Card className="border-danger/35 bg-danger-soft/20 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <span className="text-sm font-semibold text-danger block">
                        Forget-Everything &amp; True Wipe (T4)
                      </span>
                      <span className="text-xs text-text-2">
                        Permanently delete memories, conversation history, and optionally backup files.
                      </span>
                    </div>
                    <Button type="button" variant="danger" size="sm" onClick={() => setShowWipeModal(true)}>
                      Purge Data
                    </Button>
                  </div>
                </Card>

                <Modal
                  open={showWipeModal}
                  onClose={() => {
                    setShowWipeModal(false);
                    setWipeError(null);
                  }}
                  title="Confirm permanent data wipe"
                  size="sm"
                >
                  <div className="space-y-4 text-xs">
                    <Banner tone="danger">
                      This action will irreversibly delete stored records. This is a Tier 4 destructive
                      operation.
                    </Banner>
                    {wipeError && (
                      <Banner tone="danger" role="alert">
                        {wipeError}
                      </Banner>
                    )}
                    <div className="space-y-2">
                      <span className="text-sm font-medium text-text block">Scope:</span>
                      <div className="flex flex-col gap-2">
                        <label className="flex items-center gap-2.5 cursor-pointer text-sm text-text">
                          <input
                            type="radio"
                            name="wipeScope"
                            checked={wipeScope === "memories_only"}
                            onChange={() => setWipeScope("memories_only")}
                            className="accent-[var(--danger)] cursor-pointer"
                          />
                          <span>Memories only</span>
                        </label>
                        <label className="flex items-center gap-2.5 cursor-pointer text-sm text-text">
                          <input
                            type="radio"
                            name="wipeScope"
                            checked={wipeScope === "everything"}
                            onChange={() => setWipeScope("everything")}
                            className="accent-[var(--danger)] cursor-pointer"
                          />
                          <span>Everything (all records)</span>
                        </label>
                      </div>
                    </div>
                    <div className="pt-1">
                      <Checkbox
                        checked={deleteBackups}
                        onChange={setDeleteBackups}
                        label="Also purge database backup snapshots in data/backups/"
                      />
                    </div>
                    <div className="flex justify-end gap-2 pt-3 border-t border-line">
                      <Button type="button" variant="secondary" onClick={() => setShowWipeModal(false)}>
                        Cancel
                      </Button>
                      <Button type="button" variant="danger" onClick={handleExecuteWipe}>
                        Confirm Wipe
                      </Button>
                    </div>
                  </div>
                </Modal>
              </div>
            )}

            {/* WEATHER LOCATION */}
            {activeSection === "weather" && (
              <div className="space-y-5 max-w-3xl">
                <div className="border-b border-line pb-3">
                  <h2 className="font-display text-base font-semibold text-text flex items-center gap-2">
                    <CloudSun size={16} className="text-text-2" aria-hidden="true" />
                    Weather location configuration
                  </h2>
                  <p className="text-xs text-text-2 mt-1">
                    Configures the coordinates used for morning briefing and schedule weather forecasts.
                  </p>
                </div>

                <Banner tone="warning" title="Outbound external request notice">
                  Weather forecasts query the Open-Meteo public API without authentication. Coordinates
                  leave your machine when briefings generate.
                </Banner>

                <Card>
                  <form onSubmit={handleSaveWeather} className="space-y-4">
                    <Input
                      type="text"
                      label="City / Location Name"
                      value={weatherLoc.location_name}
                      onChange={(e) =>
                        setWeatherLoc({ ...weatherLoc, location_name: e.target.value })
                      }
                      placeholder="e.g. Varanasi, India"
                      required
                    />

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                      <Input
                        type="number"
                        step="any"
                        label="Latitude"
                        value={weatherLoc.latitude}
                        onChange={(e) =>
                          setWeatherLoc({
                            ...weatherLoc,
                            latitude: parseFloat(e.target.value) || 0,
                          })
                        }
                        required
                      />
                      <Input
                        type="number"
                        step="any"
                        label="Longitude"
                        value={weatherLoc.longitude}
                        onChange={(e) =>
                          setWeatherLoc({
                            ...weatherLoc,
                            longitude: parseFloat(e.target.value) || 0,
                          })
                        }
                        required
                      />
                    </div>

                    {weatherError && (
                      <Banner tone="danger" role="alert">
                        {weatherError}
                      </Banner>
                    )}
                    {weatherSavedMsg && (
                      <Banner tone="success" role="status">
                        Weather location updated!
                      </Banner>
                    )}

                    <div className="flex justify-end pt-2">
                      <Button type="submit" variant="primary">
                        Save Weather Location
                      </Button>
                    </div>
                  </form>
                </Card>
              </div>
            )}

            {/* ADVANCED */}
            {activeSection === "advanced" && (
              <div className="space-y-5 max-w-3xl">
                <DesktopPreferencesPanel />

                <div className="border-b border-line pb-3">
                  <h2 className="font-display text-base font-semibold text-text flex items-center gap-2">
                    <Sliders size={16} className="text-text-2" aria-hidden="true" />
                    Advanced developer settings &amp; security
                  </h2>
                  <p className="text-xs text-text-2 mt-1">
                    Token rotation, log verbosity, and local host security invariants.
                  </p>
                </div>

                <Card className="space-y-2">
                  <h3 className="text-sm font-semibold text-text">Session token rotation</h3>
                  <p className="text-xs text-text-2 leading-relaxed">
                    Session credentials are stored outside the project in your local JARVIS secrets
                    directory. Use the explicit token rotation script when rotation is needed; a normal
                    restart preserves your session.
                  </p>
                </Card>

                <Card className="space-y-2.5">
                  <h3 className="text-sm font-semibold text-text">Network invariants</h3>
                  <ul className="text-xs text-text-2 space-y-1.5 list-disc list-inside leading-relaxed">
                    <li>
                      Backend strictly bound to loopback:{" "}
                      <code className="font-mono text-text">127.0.0.1:8000</code>
                    </li>
                    <li>Zero CORS wildcard access; Origin header strictly validated.</li>
                    <li>All REST and WebSocket routes require bearer token authentication.</li>
                    <li>
                      Zero external web requests except user-configured search and weather endpoints.
                    </li>
                  </ul>
                </Card>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default SettingsView;
