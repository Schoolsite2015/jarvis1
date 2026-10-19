import React from "react";
import { X, Shield, Cpu, Mic, Key, Monitor } from "lucide-react";
import { AutonomyLevel } from "../types/hud";

interface SettingsDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  autonomyLevel: AutonomyLevel;
  onAutonomyChange: (level: AutonomyLevel) => void;
}

export const SettingsDrawer: React.FC<SettingsDrawerProps> = ({
  isOpen,
  onClose,
  autonomyLevel,
  onAutonomyChange,
}) => {
  if (!isOpen) return null;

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
          width: "420px",
          maxWidth: "90vw",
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

        {/* 2. Brain / LLM Integration (Phase 2) */}
        <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem" }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", color: "#e2e8f0", fontSize: "0.85rem", fontWeight: 600 }}>
              <Cpu size={16} color="#00f0ff" />
              <span>LOCAL AI BRAIN</span>
            </div>
            <span style={{ fontSize: "0.65rem", color: "#fbbf24", backgroundColor: "rgba(245, 158, 11, 0.1)", padding: "0.15rem 0.4rem", borderRadius: "3px" }}>
              PHASE 2
            </span>
          </div>

          <div style={{ backgroundColor: "rgba(15, 23, 42, 0.5)", padding: "0.75rem", borderRadius: "6px", border: "1px solid rgba(255, 255, 255, 0.08)", fontSize: "0.8rem", color: "#94a3b8" }}>
            <p>Provider: <strong>Ollama (Localhost 11434)</strong></p>
            <p style={{ marginTop: "0.25rem" }}>Default Candidate: <code>qwen2.5:3b</code> (CPU-quantized)</p>
            <p style={{ marginTop: "0.25rem" }}>Benchmark harness and streaming router will be activated in Phase 2.</p>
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
          JARVIS Core v0.1.0 • Phase 1 Verified
        </div>
      </div>
    </div>
  );
};
export default SettingsDrawer;
