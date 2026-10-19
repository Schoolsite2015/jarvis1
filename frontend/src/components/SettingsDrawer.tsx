import React from "react";
import { X, Shield, Cpu, Mic, Key, Monitor, Activity, Play, RotateCw } from "lucide-react";
import { AutonomyLevel, BenchmarkData } from "../types/hud";

interface SettingsDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  autonomyLevel: AutonomyLevel;
  onAutonomyChange: (level: AutonomyLevel) => void;
  installedModels?: string[];
  activeModel?: string;
  onSelectModel?: (model: string) => void;
  isBenchmarking?: boolean;
  benchmarkResults?: BenchmarkData[];
  onRunBenchmark?: (model?: string) => void;
}

export const SettingsDrawer: React.FC<SettingsDrawerProps> = ({
  isOpen,
  onClose,
  autonomyLevel,
  onAutonomyChange,
  installedModels = [],
  activeModel = "qwen3:0.6b",
  onSelectModel,
  isBenchmarking = false,
  benchmarkResults = [],
  onRunBenchmark,
}) => {
  if (!isOpen) return null;

  const modelsToDisplay = installedModels.length > 0 ? installedModels : ["qwen3:0.6b", "dolphin3:8b"];

  return (
    <div
      style={{
        position: "fixed",
        top: 0,
        left: 0,
        width: "100vw",
        height: "100vh",
        backgroundColor: "rgba(0, 0, 0, 0.7)",
        backdropFilter: "blur(6px)",
        zIndex: 100,
        display: "flex",
        justifyContent: "flex-end",
      }}
      onClick={onClose}
    >
      <div
        className="hud-panel"
        style={{
          width: "440px",
          maxWidth: "92vw",
          height: "100%",
          backgroundColor: "#0d131f",
          borderLeft: "1px solid rgba(0, 240, 255, 0.3)",
          padding: "1.5rem",
          display: "flex",
          flexDirection: "column",
          gap: "1.5rem",
          overflowY: "auto",
        }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Drawer Header */}
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div>
            <h2 style={{ fontSize: "1.1rem", margin: 0, color: "#00f0ff", letterSpacing: "1px" }}>
              SYSTEM CONFIGURATION
            </h2>
            <p style={{ margin: "0.2rem 0 0 0", fontSize: "0.75rem", color: "#64748b" }}>
              JARVIS Core Runtime Preferences
            </p>
          </div>
          <button
            onClick={onClose}
            style={{
              background: "transparent",
              border: "none",
              color: "#94a3b8",
              cursor: "pointer",
              padding: "0.25rem",
            }}
            aria-label="Close Settings"
          >
            <X size={20} />
          </button>
        </div>

        {/* 1. Autonomy Level Selection */}
        <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", color: "#e2e8f0", fontSize: "0.85rem", fontWeight: 600 }}>
            <Shield size={16} color="#00f0ff" />
            <span>AUTONOMY MODE</span>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
            {(["Ask-Everything", "Balanced", "Turbo"] as AutonomyLevel[]).map((level) => {
              const isSelected = autonomyLevel === level;
              return (
                <div
                  key={level}
                  onClick={() => onAutonomyChange(level)}
                  style={{
                    padding: "0.75rem",
                    borderRadius: "6px",
                    cursor: "pointer",
                    backgroundColor: isSelected ? "rgba(0, 240, 255, 0.12)" : "rgba(15, 23, 42, 0.5)",
                    border: isSelected ? "1px solid #00f0ff" : "1px solid rgba(255, 255, 255, 0.08)",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <strong style={{ color: isSelected ? "#00f0ff" : "#e2e8f0", fontSize: "0.85rem" }}>
                      {level} {level === "Balanced" && "(Default)"}
                    </strong>
                    {isSelected && <span style={{ fontSize: "0.7rem", color: "#00f0ff", fontWeight: 700 }}>ACTIVE</span>}
                  </div>
                  <p style={{ margin: "0.3rem 0 0 0", fontSize: "0.75rem", color: "#94a3b8" }}>
                    {level === "Ask-Everything"
                      ? "Requires user confirmation for all actions beyond T0 read-only."
                      : level === "Balanced"
                      ? "Auto-executes safe T1 local tools; prompts for T2 data edits, T3 side effects, and T4 destructive operations."
                      : "Temporarily reduces confirmation for scoped T1-T2 operations. T3 and T4 always remain strictly confirmed."}
                  </p>
                </div>
              );
            })}
          </div>
        </div>

        {/* 2. Brain / LLM Integration (Phase 2 Real Local Ollama) */}
        <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem" }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", color: "#e2e8f0", fontSize: "0.85rem", fontWeight: 600 }}>
              <Cpu size={16} color="#00f0ff" />
              <span>LOCAL AI BRAIN (OLLAMA)</span>
            </div>
            <span style={{ fontSize: "0.65rem", color: "#00f0ff", backgroundColor: "rgba(0, 240, 255, 0.12)", border: "1px solid rgba(0, 240, 255, 0.3)", padding: "0.15rem 0.4rem", borderRadius: "3px" }}>
              LIVE (127.0.0.1:11434)
            </span>
          </div>

          <div style={{ backgroundColor: "rgba(15, 23, 42, 0.6)", padding: "0.85rem", borderRadius: "6px", border: "1px solid rgba(0, 240, 255, 0.15)", fontSize: "0.8rem", color: "#94a3b8", display: "flex", flexDirection: "column", gap: "0.6rem" }}>
            <div>
              <span style={{ color: "#e2e8f0", fontWeight: 600 }}>Active Fast-Chat Model:</span>
              <div style={{ display: "flex", gap: "0.4rem", marginTop: "0.35rem", flexWrap: "wrap" }}>
                {modelsToDisplay.map((m) => {
                  const isCurrent = activeModel === m;
                  return (
                    <button
                      key={m}
                      onClick={() => onSelectModel && onSelectModel(m)}
                      style={{
                        background: isCurrent ? "rgba(0, 240, 255, 0.2)" : "rgba(30, 41, 59, 0.5)",
                        border: isCurrent ? "1px solid #00f0ff" : "1px solid rgba(255, 255, 255, 0.1)",
                        borderRadius: "4px",
                        padding: "0.35rem 0.65rem",
                        color: isCurrent ? "#00f0ff" : "#94a3b8",
                        fontSize: "0.75rem",
                        fontFamily: "var(--font-mono, monospace)",
                        cursor: "pointer",
                      }}
                    >
                      {m} {isCurrent && "✓"}
                    </button>
                  );
                })}
              </div>
            </div>

            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", paddingTop: "0.4rem", borderTop: "1px solid rgba(255, 255, 255, 0.06)" }}>
              <span style={{ fontSize: "0.75rem", color: "#cbd5e1" }}>Hardware Benchmark:</span>
              <button
                onClick={() => onRunBenchmark && onRunBenchmark(activeModel)}
                disabled={isBenchmarking}
                style={{
                  background: isBenchmarking ? "rgba(245, 158, 11, 0.2)" : "rgba(0, 240, 255, 0.15)",
                  border: isBenchmarking ? "1px solid #f59e0b" : "1px solid #00f0ff",
                  borderRadius: "4px",
                  padding: "0.35rem 0.75rem",
                  color: isBenchmarking ? "#f59e0b" : "#00f0ff",
                  fontSize: "0.75rem",
                  fontWeight: 600,
                  cursor: isBenchmarking ? "not-allowed" : "pointer",
                  display: "flex",
                  alignItems: "center",
                  gap: "0.35rem",
                }}
              >
                {isBenchmarking ? (
                  <>
                    <RotateCw size={12} className="spin" />
                    <span>BENCHMARKING...</span>
                  </>
                ) : (
                  <>
                    <Play size={12} fill="#00f0ff" />
                    <span>RUN BENCHMARK</span>
                  </>
                )}
              </button>
            </div>

            {/* Benchmark Results Display */}
            {benchmarkResults.length > 0 && (
              <div style={{ marginTop: "0.5rem", backgroundColor: "rgba(10, 14, 23, 0.7)", borderRadius: "4px", padding: "0.6rem", border: "1px solid rgba(0, 240, 255, 0.1)" }}>
                <div style={{ display: "flex", alignItems: "center", gap: "0.4rem", marginBottom: "0.4rem", color: "#00f0ff", fontSize: "0.75rem", fontWeight: 700 }}>
                  <Activity size={13} />
                  <span>CPU INFERENCE BENCHMARK METRICS</span>
                </div>
                {benchmarkResults.map((b, idx) => (
                  <div key={idx} style={{ fontSize: "0.72rem", display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.35rem", color: "#e2e8f0" }}>
                    <div>Model: <strong style={{ color: "#00f0ff" }}>{b.model_name}</strong></div>
                    <div>Quality: <span style={{ color: "#10b981", fontWeight: 700 }}>{b.quality_score}</span></div>
                    <div>TTFT: <strong>{b.ttft_sec}s</strong></div>
                    <div>Throughput: <strong style={{ color: "#38bdf8" }}>{b.tokens_per_sec} tok/s</strong></div>
                    <div>Peak RAM: <strong>{b.ram_peak_gb} GB</strong></div>
                    <div style={{ gridColumn: "span 2", color: "#94a3b8", fontSize: "0.68rem", marginTop: "0.2rem" }}>
                      Rating: {b.recommendation}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* 3. Voice & Speech Stack (Phase 4) */}
        <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem" }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", color: "#e2e8f0", fontSize: "0.85rem", fontWeight: 600 }}>
              <Mic size={16} color="#00d2b4" />
              <span>VOICE & SPEECH STACK</span>
            </div>
            <span style={{ fontSize: "0.65rem", color: "#fbbf24", backgroundColor: "rgba(245, 158, 11, 0.1)", padding: "0.15rem 0.4rem", borderRadius: "3px" }}>
              NOT CONNECTED YET
            </span>
          </div>

          <div style={{ backgroundColor: "rgba(15, 23, 42, 0.5)", padding: "0.75rem", borderRadius: "6px", border: "1px solid rgba(255, 255, 255, 0.08)", fontSize: "0.8rem", color: "#94a3b8" }}>
            <p>STT: Faster-Whisper (CPU) • Push-to-Talk</p>
            <p style={{ marginTop: "0.25rem" }}>TTS: Piper / Windows Speech • Streaming Audio</p>
            <p style={{ marginTop: "0.25rem" }}>Wake Word: OpenWakeWord "Hey JARVIS" (Opt-in)</p>
          </div>
        </div>

        {/* 4. Security & Isolation */}
        <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", color: "#e2e8f0", fontSize: "0.85rem", fontWeight: 600 }}>
            <Monitor size={16} color="#00f0ff" />
            <span>LOCAL NETWORK ISOLATION</span>
          </div>

          <div style={{ backgroundColor: "rgba(15, 23, 42, 0.5)", padding: "0.75rem", borderRadius: "6px", border: "1px solid rgba(255, 255, 255, 0.08)", fontSize: "0.8rem", color: "#94a3b8" }}>
            <p>Interface: <strong>127.0.0.1 (Strict Loopback Only)</strong></p>
            <p style={{ marginTop: "0.25rem" }}>External Telemetry: <strong>DISABLED (Zero Telemetry)</strong></p>
            <div style={{ display: "flex", alignItems: "center", gap: "0.4rem", marginTop: "0.35rem" }}>
              <Key size={13} color="#60a5fa" />
              <span>Token Authenticated Session</span>
            </div>
          </div>
        </div>

        <div style={{ marginTop: "auto", paddingTop: "1rem", borderTop: "1px solid rgba(255, 255, 255, 0.1)", textAlign: "center", color: "#64748b", fontSize: "0.75rem" }}>
          JARVIS Core v0.1.0 • Phase 2 Verified
        </div>
      </div>
    </div>
  );
};
export default SettingsDrawer;
