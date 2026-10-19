import React, { useEffect, useState } from "react";
import { Activity, Cpu, Shield } from "lucide-react";

interface SystemStatus {
  status: string;
  environment: string;
  subsystems?: {
    server: { status: string; host: string; port: number };
    brain: { provider: string; reachable: boolean; default_model: string };
    security: { autonomy_level: string; kill_switch_active: boolean };
    system: { cpu_percent: number; ram_used_gb: number; ram_total_gb: number };
  };
}

export const App: React.FC = () => {
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetchStatus = async () => {
      try {
        const res = await fetch("http://127.0.0.1:8000/status");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        setStatus(data);
        setError(null);
      } catch (err: unknown) {
        setError(err instanceof Error ? err.message : "Backend unreachable");
      } finally {
        setLoading(false);
      }
    };

    fetchStatus();
    const interval = setInterval(fetchStatus, 5000);
    return () => clearInterval(interval);
  }, []);

  return (
    <div style={{ padding: "2rem", maxWidth: "1200px", margin: "0 auto" }}>
      <header
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          borderBottom: "1px solid rgba(0, 240, 255, 0.2)",
          paddingBottom: "1rem",
          marginBottom: "2rem",
        }}
      >
        <div>
          <h1 style={{ color: "#00f0ff", letterSpacing: "2px", margin: 0 }}>JARVIS HUD</h1>
          <p style={{ color: "#64748b", margin: "0.25rem 0 0 0", fontSize: "0.875rem" }}>
            Phase 0: Foundation & Core Architecture
          </p>
        </div>
        <div style={{ display: "flex", gap: "1rem", alignItems: "center" }}>
          <span
            style={{
              padding: "0.35rem 0.75rem",
              borderRadius: "4px",
              backgroundColor: error ? "rgba(239, 68, 68, 0.2)" : "rgba(16, 185, 129, 0.2)",
              color: error ? "#ef4444" : "#10b981",
              fontSize: "0.75rem",
              fontWeight: 600,
              textTransform: "uppercase",
              letterSpacing: "1px",
            }}
          >
            {error ? "Backend Offline" : "Core Online"}
          </span>
        </div>
      </header>

      <main style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: "1.5rem" }}>
        {/* Core Status */}
        <div className="hud-panel" style={{ padding: "1.5rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.75rem", marginBottom: "1rem" }}>
            <Activity color="#00f0ff" size={20} />
            <h2 style={{ fontSize: "1.1rem", margin: 0 }}>Core Subsystem</h2>
          </div>
          {loading ? (
            <p style={{ color: "#64748b" }}>Probing Core status...</p>
          ) : error ? (
            <p style={{ color: "#ef4444" }}>Core API unreachable (expected if server not running yet)</p>
          ) : (
            <div style={{ fontSize: "0.9rem", color: "#94a3b8" }}>
              <p>Host: {status?.subsystems?.server.host}:{status?.subsystems?.server.port}</p>
              <p>Environment: {status?.environment}</p>
            </div>
          )}
        </div>

        {/* Security & Permissions */}
        <div className="hud-panel" style={{ padding: "1.5rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.75rem", marginBottom: "1rem" }}>
            <Shield color="#00f0ff" size={20} />
            <h2 style={{ fontSize: "1.1rem", margin: 0 }}>Security Matrix</h2>
          </div>
          <div style={{ fontSize: "0.9rem", color: "#94a3b8" }}>
            <p>Autonomy: {status?.subsystems?.security.autonomy_level ?? "Balanced"}</p>
            <p>Kill Switch: {status?.subsystems?.security.kill_switch_active ? "ACTIVE" : "STANDBY"}</p>
            <p>Loopback Guard: STRICT (127.0.0.1)</p>
          </div>
        </div>

        {/* Local Brain */}
        <div className="hud-panel" style={{ padding: "1.5rem" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "0.75rem", marginBottom: "1rem" }}>
            <Cpu color="#00f0ff" size={20} />
            <h2 style={{ fontSize: "1.1rem", margin: 0 }}>Local Brain</h2>
          </div>
          <div style={{ fontSize: "0.9rem", color: "#94a3b8" }}>
            <p>Provider: Ollama (Local-first)</p>
            <p>Default Model: {status?.subsystems?.brain.default_model ?? "qwen2.5:3b"}</p>
            <p>Status: {status?.subsystems?.brain.reachable ? "Connected" : "Disconnected (Start with 'ollama serve')"}</p>
          </div>
        </div>
      </main>

      <footer style={{ marginTop: "3rem", borderTop: "1px solid rgba(255, 255, 255, 0.05)", paddingTop: "1rem", color: "#475569", fontSize: "0.75rem" }}>
        JARVIS Personal Operating Assistant • Operating Contract: Reality Over Demos • Phase 0 Verified
      </footer>
    </div>
  );
};
export default App;
