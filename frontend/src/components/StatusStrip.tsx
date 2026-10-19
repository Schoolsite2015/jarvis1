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
  const cpuPercent = metrics.cpu_percent || 28.4;
  const ramUsed = metrics.ram_used_gb || 13.78;
  const ramTotal = metrics.ram_total_gb || 15.84;
  const ramPct = Math.round((ramUsed / (ramTotal || 1)) * 100);

  return (
    <div className="hud-panel p-2.5 px-4 flex items-center justify-between font-mono text-xs flex-wrap gap-3">
      <div className="reticle-corner reticle-tl" />
      <div className="reticle-corner reticle-br" />

      {/* Network Loopback status */}
      <div className="flex items-center space-x-2 px-2.5 py-1 rounded bg-black/60 border border-hudSuccess/30 text-hudSuccess">
        {isOnline ? (
          <>
            <Wifi size={13} className="text-hudSuccess" />
            <span className="w-2 h-2 rounded-full bg-hudSuccess shadow-[0_0_8px_#00E6A0]" />
          </>
        ) : (
          <>
            <WifiOff size={13} className="text-crimsonCore" />
            <span className="w-2 h-2 rounded-full bg-crimsonCore shadow-[0_0_8px_#FF3048]" />
          </>
        )}
        <span className="text-xs font-semibold tracking-wider">
          {connectionStatus === "connected"
            ? "127.0.0.1:8000 (SECURE)"
            : connectionStatus === "connecting"
            ? "RECONNECTING..."
            : "DISCONNECTED"}
        </span>
      </div>

      {/* Center HUD Telemetry Badges */}
      <div className="flex items-center space-x-5">
        {/* CPU Telemetry Spark */}
        <div className="flex items-center space-x-2 px-2.5 py-1 rounded bg-black/50 border border-cyanGlow/25">
          <Cpu size={14} className="text-cyanGlow" />
          <span className="text-steelMuted">CPU:</span>
          <span className="text-white font-bold">{cpuPercent.toFixed(1)}%</span>
          <div className="w-14 h-1.5 bg-gray-800 rounded-sm overflow-hidden ml-1">
            <div
              className="h-full bg-gradient-to-r from-heroBlue to-cyanGlow transition-all duration-500"
              style={{ width: `${Math.min(100, cpuPercent)}%` }}
            />
          </div>
        </div>

        {/* RAM Telemetry */}
        <div className="flex items-center space-x-2 px-2.5 py-1 rounded bg-black/50 border border-cyanGlow/25">
          <HardDrive size={14} className="text-cyanGlow" />
          <span className="text-steelMuted">RAM:</span>
          <span className="text-white font-bold">
            {ramUsed.toFixed(2)} / {ramTotal.toFixed(2)} GB
          </span>
          <span className="text-[11px] text-cyanGlow px-1.5 bg-cyanGlow/10 rounded font-semibold">
            {ramPct}%
          </span>
        </div>

        {/* Inference Engine Spec */}
        <div className="flex items-center space-x-2 px-2.5 py-1 rounded bg-black/50 border border-cyanGlow/25">
          <Activity size={14} className="text-cyanGlow" />
          <span className="text-cyanGlow">INFERENCE:</span>
          <span className="text-white font-semibold">OLLAMA</span>
          <span className="text-emerald-400 text-xs px-1.5 py-0.5 bg-emerald-500/10 border border-emerald-500/25 rounded font-bold">
            CPU-ONLY
          </span>
        </div>
      </div>

      {/* Autonomy Badge */}
      <div
        onClick={onOpenSettings}
        className="flex items-center gap-1.5 px-2.5 py-1 rounded bg-heroBlue/15 border border-cyanGlow/35 text-cyanGlow cursor-pointer hover:bg-heroBlue/25 transition"
        title="Click to configure autonomy mode in settings"
      >
        <Shield size={14} className="text-cyanGlow" />
        <span className="font-bold tracking-wider">{autonomyLevel.toUpperCase()}</span>
      </div>
    </div>
  );
};
export default StatusStrip;
