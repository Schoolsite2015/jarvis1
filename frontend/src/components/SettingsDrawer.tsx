import React, { useState } from "react";
import {
  X,
  Shield,
  Cpu,
  Mic,
  Key,
  Monitor,
  Activity,
  Play,
  RotateCw,
  Database,
  Trash2,
  Archive,
  AlertTriangle,
  Volume2,
  VolumeX,
} from "lucide-react";
import { AutonomyLevel, BenchmarkData, MemoryItem, VoiceStackStatus, WakeWordBenchmark } from "../types/hud";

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
  voiceStackStatus?: VoiceStackStatus;
  onSelectVoice?: (voice: string) => void;
  onSetSpeechRate?: (rate: number) => void;
  onSetMuted?: (muted: boolean) => void;
  onToggleWakeWord?: (enabled: boolean) => void;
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
}) => {
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [memoriesLoaded, setMemoriesLoaded] = useState(false);
  const [wakeBenchmark, setWakeBenchmark] = useState<WakeWordBenchmark | null>(null);
  const [isWakeBenchmarking, setIsWakeBenchmarking] = useState(false);
  const [isTestingVoice, setIsTestingVoice] = useState(false);
  const [isLoadingMemories, setIsLoadingMemories] = useState(false);
  const [newMemoryContent, setNewMemoryContent] = useState("");
  const [memoryError, setMemoryError] = useState<string | null>(null);
  const [backupMsg, setBackupMsg] = useState<string | null>(null);
  const [showWipeConfirm, setShowWipeConfirm] = useState(false);

  if (!isOpen) return null;

  const modelsToDisplay = installedModels.length > 0 ? installedModels : ["qwen3:0.6b", "dolphin3:8b"];

  const fetchMemories = async () => {
    setIsLoadingMemories(true);
    setMemoryError(null);
    try {
      const res = await fetch("http://127.0.0.1:8000/memories");
      if (res.ok) {
        const data = await res.json();
        setMemories(data);
        setMemoriesLoaded(true);
      }
    } catch (err) {
      console.error("Failed to fetch memories:", err);
      setMemoryError("Could not reach backend memory store");
    } finally {
      setIsLoadingMemories(false);
    }
  };

  const handleAddMemory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newMemoryContent.trim()) return;
    setMemoryError(null);
    try {
      const res = await fetch("http://127.0.0.1:8000/memories", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content: newMemoryContent.trim(), category: "general" }),
      });
      if (res.ok) {
        const created = await res.json();
        setMemories((prev) => [created, ...prev]);
        setNewMemoryContent("");
      } else {
        const errData = await res.json();
        setMemoryError(errData.detail || "Failed to create memory");
      }
    } catch (err) {
      setMemoryError("Connection failed");
    }
  };

  const handleDeleteMemory = async (memoryId: string) => {
    try {
      const res = await fetch(`http://127.0.0.1:8000/memories/${memoryId}`, { method: "DELETE" });
      if (res.ok) {
        setMemories((prev) => prev.filter((m) => m.id !== memoryId));
      }
    } catch (err) {
      console.error("Failed to delete memory:", err);
    }
  };

  const handleForgetEverything = async () => {
    try {
      const res = await fetch("http://127.0.0.1:8000/memories/forget-all", { method: "POST" });
      if (res.ok) {
        setMemories([]);
        setShowWipeConfirm(false);
      }
    } catch (err) {
      console.error("Failed to wipe memories:", err);
    }
  };

  const handleCreateBackup = async () => {
    try {
      const res = await fetch("http://127.0.0.1:8000/system/backup", { method: "POST" });
      if (res.ok) {
        const data = await res.json();
        setBackupMsg(`Backup snapshot created: ${data.backup_path || "saved"}`);
        setTimeout(() => setBackupMsg(null), 5000);
      }
    } catch (err) {
      setBackupMsg("Backup snapshot failed");
    }
  };

  const handleTestVoice = async () => {
    setIsTestingVoice(true);
    try {
      const res = await fetch("http://127.0.0.1:8000/voice/tts/synthesize", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text: `Voice synthesis active. Active voice: ${voiceStackStatus.active_voice}.`,
          voice: voiceStackStatus.active_voice,
          rate: voiceStackStatus.speech_rate,
        }),
      });
      if (res.ok) {
        const blob = await res.blob();
        const audioUrl = URL.createObjectURL(blob);
        const audio = new Audio(audioUrl);
        audio.play().catch((e) => console.warn("Voice test play error:", e));
      }
    } catch (e) {
      console.error("Test voice synthesis failed:", e);
    } finally {
      setIsTestingVoice(false);
    }
  };

  const handleBenchmarkWakeWord = async () => {
    setIsWakeBenchmarking(true);
    try {
      const res = await fetch("http://127.0.0.1:8000/voice/wake-word/benchmark", { method: "POST" });
      if (res.ok) {
        const data = await res.json();
        setWakeBenchmark(data);
      }
    } catch (e) {
      console.error("Wake word benchmark error:", e);
    } finally {
      setIsWakeBenchmarking(false);
    }
  };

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
          width: "460px",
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
              JARVIS Core Runtime & Memory Preferences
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
                    display: "flex",
                    flexDirection: "column",
                    padding: "0.75rem",
                    borderRadius: "6px",
                    backgroundColor: isSelected ? "rgba(0, 240, 255, 0.12)" : "rgba(15, 23, 42, 0.4)",
                    border: `1px solid ${isSelected ? "#00f0ff" : "rgba(255, 255, 255, 0.08)"}`,
                    cursor: "pointer",
                    transition: "all 0.15s ease",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <span style={{ fontWeight: 600, fontSize: "0.85rem", color: isSelected ? "#00f0ff" : "#e2e8f0" }}>
                      {level}
                    </span>
                    {isSelected && (
                      <span style={{ fontSize: "0.65rem", backgroundColor: "#00f0ff", color: "#000", fontWeight: 700, padding: "0.1rem 0.4rem", borderRadius: "3px" }}>
                        ACTIVE
                      </span>
                    )}
                  </div>
                  <p style={{ margin: "0.3rem 0 0 0", fontSize: "0.75rem", color: "#94a3b8" }}>
                    {level === "Ask-Everything" && "Requires explicit confirmation for every tool execution beyond T0 (read-only)."}
                    {level === "Balanced" && "Default mode. Auto-allows T1 low-risk tools; requires approval for T2, T3, and T4."}
                    {level === "Turbo" && "Reduces prompts for allowlisted T1/T2 tools for a timed session. Never bypasses T3/T4."}
                  </p>
                </div>
              );
            })}
          </div>
        </div>

        {/* 2. Brain & Model Routing (Phase 2) */}
        <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem" }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", color: "#e2e8f0", fontSize: "0.85rem", fontWeight: 600 }}>
              <Cpu size={16} color="#00f0ff" />
              <span>LOCAL AI BRAIN (OLLAMA)</span>
            </div>
            <span style={{ fontSize: "0.65rem", color: "#10b981", backgroundColor: "rgba(16, 185, 129, 0.1)", border: "1px solid rgba(16, 185, 129, 0.3)", padding: "0.15rem 0.4rem", borderRadius: "3px", fontWeight: 600 }}>
              ONLINE (CPU ONLY)
            </span>
          </div>

          <div style={{ backgroundColor: "rgba(15, 23, 42, 0.5)", padding: "0.75rem", borderRadius: "6px", border: "1px solid rgba(255, 255, 255, 0.08)", display: "flex", flexDirection: "column", gap: "0.75rem" }}>
            <div>
              <label style={{ fontSize: "0.75rem", color: "#94a3b8", display: "block", marginBottom: "0.3rem" }}>
                Active Fast Chat Model:
              </label>
              <div style={{ display: "flex", gap: "0.5rem" }}>
                <select
                  value={activeModel}
                  onChange={(e) => onSelectModel && onSelectModel(e.target.value)}
                  style={{
                    flex: 1,
                    backgroundColor: "rgba(10, 14, 23, 0.8)",
                    border: "1px solid rgba(0, 240, 255, 0.3)",
                    borderRadius: "4px",
                    padding: "0.4rem 0.6rem",
                    color: "#00f0ff",
                    fontSize: "0.8rem",
                    outline: "none",
                    cursor: "pointer",
                  }}
                >
                  {modelsToDisplay.map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Benchmark Action */}
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", paddingTop: "0.25rem", borderTop: "1px solid rgba(255, 255, 255, 0.05)" }}>
              <div style={{ fontSize: "0.75rem", color: "#94a3b8" }}>
                CPU Benchmark Harness
              </div>
              <button
                onClick={() => onRunBenchmark && onRunBenchmark(activeModel)}
                disabled={isBenchmarking}
                style={{
                  backgroundColor: isBenchmarking ? "rgba(100, 116, 139, 0.2)" : "rgba(0, 240, 255, 0.15)",
                  border: `1px solid ${isBenchmarking ? "rgba(100, 116, 139, 0.4)" : "#00f0ff"}`,
                  borderRadius: "4px",
                  padding: "0.35rem 0.65rem",
                  color: isBenchmarking ? "#64748b" : "#00f0ff",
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

        {/* 3. Persistence, Long-Term Memory & Privacy (Phase 3) */}
        <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem" }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", color: "#e2e8f0", fontSize: "0.85rem", fontWeight: 600 }}>
              <Database size={16} color="#00f0ff" />
              <span>PERSISTENT MEMORY & PRIVACY</span>
            </div>
            <span style={{ fontSize: "0.65rem", color: "#10b981", backgroundColor: "rgba(16, 185, 129, 0.1)", border: "1px solid rgba(16, 185, 129, 0.3)", padding: "0.15rem 0.4rem", borderRadius: "3px", fontWeight: 600 }}>
              SQLITE WAL + FTS5
            </span>
          </div>

          <div style={{ backgroundColor: "rgba(15, 23, 42, 0.5)", padding: "0.75rem", borderRadius: "6px", border: "1px solid rgba(255, 255, 255, 0.08)", display: "flex", flexDirection: "column", gap: "0.6rem", fontSize: "0.8rem", color: "#94a3b8" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span>Database Engine:</span>
              <strong style={{ color: "#e2e8f0" }}>SQLite 3 (WAL Mode, busy_timeout=5000)</strong>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span>Sensitive Filter:</span>
              <span style={{ color: "#10b981", fontWeight: 600 }}>Auto-refuses keys & credentials</span>
            </div>

            {/* Actions: View Memories & Snapshot Backup */}
            <div style={{ display: "flex", gap: "0.5rem", marginTop: "0.2rem" }}>
              <button
                onClick={fetchMemories}
                disabled={isLoadingMemories}
                style={{
                  flex: 1,
                  backgroundColor: "rgba(0, 240, 255, 0.1)",
                  border: "1px solid rgba(0, 240, 255, 0.3)",
                  borderRadius: "4px",
                  padding: "0.35rem 0.5rem",
                  color: "#00f0ff",
                  fontSize: "0.72rem",
                  cursor: "pointer",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  gap: "0.3rem",
                }}
              >
                <Database size={12} />
                <span>{isLoadingMemories ? "LOADING..." : "VIEW STORED MEMORIES"}</span>
              </button>

              <button
                onClick={handleCreateBackup}
                style={{
                  backgroundColor: "rgba(56, 189, 248, 0.1)",
                  border: "1px solid rgba(56, 189, 248, 0.3)",
                  borderRadius: "4px",
                  padding: "0.35rem 0.5rem",
                  color: "#38bdf8",
                  fontSize: "0.72rem",
                  cursor: "pointer",
                  display: "flex",
                  alignItems: "center",
                  gap: "0.3rem",
                }}
              >
                <Archive size={12} />
                <span>BACKUP</span>
              </button>
            </div>

            {backupMsg && (
              <div style={{ fontSize: "0.72rem", color: "#10b981", backgroundColor: "rgba(16, 185, 129, 0.1)", padding: "0.3rem 0.5rem", borderRadius: "3px" }}>
                {backupMsg}
              </div>
            )}

            {/* Memories List Display */}
            {memoriesLoaded && (
              <div style={{ marginTop: "0.4rem", display: "flex", flexDirection: "column", gap: "0.4rem" }}>
                <span style={{ fontSize: "0.72rem", color: "#e2e8f0", fontWeight: 600 }}>
                  Stored Long-Term Memories ({memories.length}):
                </span>
                {memories.length === 0 ? (
                  <div style={{ fontSize: "0.7rem", color: "#64748b", fontStyle: "italic" }}>
                    No memories currently stored.
                  </div>
                ) : (
                  <div style={{ maxHeight: "140px", overflowY: "auto", display: "flex", flexDirection: "column", gap: "0.3rem" }}>
                    {memories.map((m) => (
                      <div
                        key={m.id}
                        style={{
                          backgroundColor: "rgba(10, 14, 23, 0.6)",
                          padding: "0.35rem 0.5rem",
                          borderRadius: "3px",
                          display: "flex",
                          justifyContent: "space-between",
                          alignItems: "center",
                          fontSize: "0.72rem",
                          border: "1px solid rgba(255, 255, 255, 0.05)",
                        }}
                      >
                        <span style={{ color: "#e2e8f0", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", flex: 1, marginRight: "0.5rem" }}>
                          {m.content}
                        </span>
                        <button
                          onClick={() => handleDeleteMemory(m.id)}
                          style={{ background: "transparent", border: "none", color: "#64748b", cursor: "pointer", padding: "0.1rem" }}
                          title="Delete memory"
                        >
                          <Trash2 size={12} />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* Add Memory Input */}
            <form onSubmit={handleAddMemory} style={{ display: "flex", gap: "0.4rem", marginTop: "0.2rem" }}>
              <input
                type="text"
                value={newMemoryContent}
                onChange={(e) => setNewMemoryContent(e.target.value)}
                placeholder="Store user preference / fact..."
                style={{
                  flex: 1,
                  backgroundColor: "rgba(10, 14, 23, 0.8)",
                  border: "1px solid rgba(0, 240, 255, 0.2)",
                  borderRadius: "3px",
                  padding: "0.3rem 0.5rem",
                  color: "#e2e8f0",
                  fontSize: "0.72rem",
                  outline: "none",
                }}
              />
              <button
                type="submit"
                disabled={!newMemoryContent.trim()}
                style={{
                  backgroundColor: newMemoryContent.trim() ? "rgba(0, 240, 255, 0.2)" : "rgba(100, 116, 139, 0.1)",
                  border: `1px solid ${newMemoryContent.trim() ? "#00f0ff" : "rgba(100, 116, 139, 0.3)"}`,
                  color: newMemoryContent.trim() ? "#00f0ff" : "#64748b",
                  borderRadius: "3px",
                  padding: "0.3rem 0.5rem",
                  fontSize: "0.7rem",
                  fontWeight: 600,
                  cursor: newMemoryContent.trim() ? "pointer" : "not-allowed",
                }}
              >
                STORE
              </button>
            </form>

            {memoryError && (
              <div style={{ fontSize: "0.7rem", color: "#f87171", backgroundColor: "rgba(239, 68, 68, 0.1)", padding: "0.3rem 0.5rem", borderRadius: "3px", display: "flex", alignItems: "center", gap: "0.3rem" }}>
                <AlertTriangle size={12} />
                <span>{memoryError}</span>
              </div>
            )}

            {/* Emergency Forget Everything */}
            <div style={{ marginTop: "0.4rem", paddingTop: "0.5rem", borderTop: "1px solid rgba(239, 68, 68, 0.2)" }}>
              {!showWipeConfirm ? (
                <button
                  onClick={() => setShowWipeConfirm(true)}
                  style={{
                    width: "100%",
                    backgroundColor: "rgba(239, 68, 68, 0.1)",
                    border: "1px solid rgba(239, 68, 68, 0.4)",
                    borderRadius: "4px",
                    padding: "0.35rem 0.5rem",
                    color: "#f87171",
                    fontSize: "0.72rem",
                    fontWeight: 700,
                    letterSpacing: "0.5px",
                    cursor: "pointer",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    gap: "0.4rem",
                  }}
                >
                  <Trash2 size={13} />
                  <span>FORGET EVERYTHING (EMERGENCY MEMORY PURGE)</span>
                </button>
              ) : (
                <div style={{ backgroundColor: "rgba(239, 68, 68, 0.15)", border: "1px solid #ef4444", borderRadius: "4px", padding: "0.5rem", display: "flex", flexDirection: "column", gap: "0.4rem" }}>
                  <span style={{ fontSize: "0.72rem", color: "#fecaca", fontWeight: 600 }}>
                    Confirm emergency purge? All memories will be permanently deleted and search indexes rebuilt.
                  </span>
                  <div style={{ display: "flex", gap: "0.4rem" }}>
                    <button
                      onClick={handleForgetEverything}
                      style={{
                        flex: 1,
                        backgroundColor: "#ef4444",
                        border: "none",
                        color: "#fff",
                        padding: "0.3rem",
                        borderRadius: "3px",
                        fontWeight: 700,
                        fontSize: "0.72rem",
                        cursor: "pointer",
                      }}
                    >
                      CONFIRM WIPE
                    </button>
                    <button
                      onClick={() => setShowWipeConfirm(false)}
                      style={{
                        backgroundColor: "rgba(100, 116, 139, 0.3)",
                        border: "none",
                        color: "#cbd5e1",
                        padding: "0.3rem 0.6rem",
                        borderRadius: "3px",
                        fontSize: "0.72rem",
                        cursor: "pointer",
                      }}
                    >
                      CANCEL
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* 4. Voice & Speech Stack (Phase 4) */}
        <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem" }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", color: "#e2e8f0", fontSize: "0.85rem", fontWeight: 600 }}>
              <Mic size={16} color="#00d2b4" />
              <span>VOICE & SPEECH STACK</span>
            </div>
            <span style={{ fontSize: "0.65rem", color: "#10b981", backgroundColor: "rgba(16, 185, 129, 0.15)", border: "1px solid rgba(16, 185, 129, 0.3)", padding: "0.15rem 0.4rem", borderRadius: "3px", fontWeight: 600 }}>
              ONLINE (CPU / SAPI + STT)
            </span>
          </div>

          <div style={{ backgroundColor: "rgba(15, 23, 42, 0.6)", padding: "0.85rem", borderRadius: "6px", border: "1px solid rgba(255, 255, 255, 0.08)", fontSize: "0.8rem", color: "#94a3b8", display: "flex", flexDirection: "column", gap: "0.75rem" }}>
            <div>
              <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "0.3rem" }}>
                <span style={{ color: "#cbd5e1", fontSize: "0.75rem", fontWeight: 500 }}>Active TTS Voice (Windows SAPI):</span>
                <span style={{ color: "#38bdf8", fontSize: "0.72rem" }}>Sentence-Streamed</span>
              </div>
              <select
                aria-label="Active TTS Voice"
                value={voiceStackStatus.active_voice}
                onChange={(e) => onSelectVoice && onSelectVoice(e.target.value)}
                style={{
                  width: "100%",
                  backgroundColor: "rgba(30, 41, 59, 0.9)",
                  border: "1px solid rgba(255, 255, 255, 0.15)",
                  color: "#f8fafc",
                  borderRadius: "4px",
                  padding: "0.4rem 0.5rem",
                  fontSize: "0.78rem",
                  outline: "none",
                }}
              >
                <option value="Microsoft David Desktop">Microsoft David Desktop (English US, Male)</option>
                <option value="Microsoft Zira Desktop">Microsoft Zira Desktop (English US, Female)</option>
              </select>
            </div>

            {/* Speech Rate & Mute Controls */}
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "0.5rem" }}>
              <div style={{ display: "flex", alignItems: "center", gap: "0.4rem" }}>
                <span style={{ color: "#cbd5e1", fontSize: "0.75rem" }}>Rate:</span>
                {[0.75, 1.0, 1.25, 1.5].map((rate) => (
                  <button
                    key={rate}
                    onClick={() => onSetSpeechRate && onSetSpeechRate(rate)}
                    style={{
                      padding: "0.2rem 0.45rem",
                      fontSize: "0.7rem",
                      borderRadius: "3px",
                      border: "none",
                      backgroundColor: voiceStackStatus.speech_rate === rate ? "#0284c7" : "rgba(51, 65, 85, 0.6)",
                      color: voiceStackStatus.speech_rate === rate ? "#ffffff" : "#cbd5e1",
                      cursor: "pointer",
                      fontWeight: voiceStackStatus.speech_rate === rate ? 700 : 400,
                    }}
                  >
                    {rate}x
                  </button>
                ))}
              </div>

              <button
                onClick={() => onSetMuted && onSetMuted(!voiceStackStatus.is_muted)}
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: "0.3rem",
                  padding: "0.25rem 0.5rem",
                  borderRadius: "4px",
                  border: voiceStackStatus.is_muted ? "1px solid rgba(239, 68, 68, 0.5)" : "1px solid rgba(100, 116, 139, 0.4)",
                  backgroundColor: voiceStackStatus.is_muted ? "rgba(239, 68, 68, 0.15)" : "rgba(30, 41, 59, 0.6)",
                  color: voiceStackStatus.is_muted ? "#f87171" : "#94a3b8",
                  cursor: "pointer",
                  fontSize: "0.72rem",
                }}
              >
                {voiceStackStatus.is_muted ? <VolumeX size={13} /> : <Volume2 size={13} />}
                <span>{voiceStackStatus.is_muted ? "MUTED" : "VOICE ON"}</span>
              </button>
            </div>

            {/* Test Voice Button */}
            <div style={{ display: "flex", gap: "0.5rem" }}>
              <button
                onClick={handleTestVoice}
                disabled={isTestingVoice}
                style={{
                  flex: 1,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  gap: "0.4rem",
                  padding: "0.4rem",
                  borderRadius: "4px",
                  border: "1px solid rgba(56, 189, 248, 0.4)",
                  backgroundColor: "rgba(56, 189, 248, 0.1)",
                  color: "#38bdf8",
                  fontSize: "0.75rem",
                  cursor: isTestingVoice ? "not-allowed" : "pointer",
                }}
              >
                <Play size={13} />
                <span>{isTestingVoice ? "SYNTHESIZING..." : "TEST VOICE AUDIO"}</span>
              </button>
            </div>

            {/* Wake Word Opt-In & Benchmark */}
            <div style={{ borderTop: "1px solid rgba(255, 255, 255, 0.08)", paddingTop: "0.6rem", display: "flex", flexDirection: "column", gap: "0.4rem" }}>
              <label style={{ display: "flex", alignItems: "center", gap: "0.5rem", cursor: "pointer", color: "#e2e8f0", fontSize: "0.75rem" }}>
                <input
                  type="checkbox"
                  checked={voiceStackStatus.wake_word_enabled}
                  onChange={(e) => onToggleWakeWord && onToggleWakeWord(e.target.checked)}
                  style={{ cursor: "pointer", accentColor: "#00d2b4" }}
                />
                <span style={{ fontWeight: 600 }}>Enable Wake Word: "Hey JARVIS"</span>
              </label>
              <div style={{ fontSize: "0.7rem", color: "#64748b" }}>
                OpenWakeWord CPU inference. Opt-in only. Zero network audio transmission.
              </div>

              <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginTop: "0.2rem" }}>
                <button
                  onClick={handleBenchmarkWakeWord}
                  disabled={isWakeBenchmarking}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: "0.3rem",
                    padding: "0.3rem 0.6rem",
                    borderRadius: "4px",
                    border: "1px solid rgba(16, 185, 129, 0.3)",
                    backgroundColor: "rgba(16, 185, 129, 0.1)",
                    color: "#34d399",
                    fontSize: "0.72rem",
                    cursor: isWakeBenchmarking ? "not-allowed" : "pointer",
                  }}
                >
                  <Activity size={12} />
                  <span>{isWakeBenchmarking ? "BENCHMARKING CPU..." : "BENCHMARK WAKE CPU"}</span>
                </button>
              </div>

              {wakeBenchmark && (
                <div style={{ backgroundColor: "rgba(15, 23, 42, 0.8)", padding: "0.5rem", borderRadius: "4px", border: "1px solid rgba(16, 185, 129, 0.2)", fontSize: "0.7rem", color: "#94a3b8" }}>
                  <div style={{ color: "#34d399", fontWeight: 600 }}>
                    ✔ Wake Word Benchmark Complete ({wakeBenchmark.status})
                  </div>
                  <div>Idle CPU Avg: <strong>{wakeBenchmark.avg_cpu_percent}%</strong> | Processed: {wakeBenchmark.processed_chunks} chunks</div>
                  <div>RAM Delta: <strong>{wakeBenchmark.ram_delta_mb} MB</strong> | Duration: {wakeBenchmark.test_duration_sec}s</div>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* 5. Security & Isolation */}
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
          JARVIS Core v0.1.0 • Phase 4 Voice Stack Active
        </div>
      </div>
    </div>
  );
};

export default SettingsDrawer;
