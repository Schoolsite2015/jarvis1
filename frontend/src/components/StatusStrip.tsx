import React from "react";
import { Activity, Cpu, HardDrive, Shield, Wifi, WifiOff } from "lucide-react";
import { AutonomyLevel, SystemMetrics } from "../types/hud";

interface StatusStripProps {
  connectionStatus: "connected" | "connecting" | "disconnected";
  metrics: SystemMetrics;
  autonomyLevel: AutonomyLevel;
  onOpenSettings: () => void;
}

export const StatusStrip: React.FC<StatusStripProps> = ({
  connectionStatus,
  metrics,
  autonomyLevel,
  onOpenSettings,
}) => {
  const isOnline = connectionStatus === "connected";

  return (
    <div
      className="hud-panel"
      style={{
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        padding: "0.5rem 1.25rem",
        fontSize: "0.8rem",
        color: "#94a3b8",
        flexWrap: "wrap",
        gap: "1rem",
        marginBottom: "1rem",
      }}
    >
      {/* Network / WebSocket Link */}
      <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
        {isOnline ? (
          <Wifi size={14} color="#10b981" />
        ) : (
          <WifiOff size={14} color="#ef4444" />
        )}
        <span style={{ fontWeight: 600, color: isOnline ? "#10b981" : "#ef4444" }}>
          {connectionStatus === "connected"
            ? "127.0.0.1:8000 (SECURE)"
            : connectionStatus === "connecting"
            ? "RECONNECTING..."
            : "DISCONNECTED"}
        </span>
      </div>

      {/* Hardware Telemetry */}
      <div style={{ display: "flex", alignItems: "center", gap: "1.5rem" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "0.35rem" }}>
          <Cpu size={14} color="#00f0ff" />
          <span>CPU:</span>
          <strong style={{ color: "#e2e8f0" }}>{metrics.cpu_percent.toFixed(1)}%</strong>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: "0.35rem" }}>
          <HardDrive size={14} color="#00f0ff" />
          <span>RAM:</span>
          <strong style={{ color: "#e2e8f0" }}>
            {metrics.ram_used_gb} / {metrics.ram_total_gb} GB
          </strong>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: "0.35rem" }}>
          <Activity size={14} color="#00d2b4" />
          <span>INFERENCE:</span>
          <strong style={{ color: "#e2e8f0" }}>CPU-ONLY</strong>
        </div>
      </div>

      {/* Autonomy Badge */}
      <div style={{ display: "flex", alignItems: "center", gap: "1rem" }}>
        <div
          onClick={onOpenSettings}
          style={{
            display: "flex",
            alignItems: "center",
            gap: "0.35rem",
            cursor: "pointer",
            padding: "0.2rem 0.6rem",
            borderRadius: "4px",
            backgroundColor: "rgba(0, 240, 255, 0.1)",
            border: "1px solid rgba(0, 240, 255, 0.3)",
          }}
          title="Click to change autonomy level"
        >
          <Shield size={13} color="#00f0ff" />
          <span style={{ color: "#00f0ff", fontWeight: 600 }}>{autonomyLevel}</span>
        </div>
      </div>
    </div>
  );
};
export default StatusStrip;
