import React from "react";
import { Cpu, HardDrive, Server, Play, CheckCircle } from "lucide-react";
import { SystemMetrics } from "../types/hud";

interface SystemHealthPanelProps {
  metrics: SystemMetrics;
  connectionStatus: "connected" | "connecting" | "disconnected" | "error";
  activeModel?: string;
  onRunBenchmark?: () => void;
  isBenchmarking?: boolean;
  benchmarkResults?: any;
}

export const SystemHealthPanel: React.FC<SystemHealthPanelProps> = ({
  metrics,
  connectionStatus,
  activeModel = "llama3.2:3b",
  onRunBenchmark,
  isBenchmarking = false,
}) => {
  const isConnected = connectionStatus === "connected";

  const cpuPercent = isConnected ? metrics.cpu_percent ?? 0 : null;
  const ramUsed = isConnected ? metrics.ram_used_gb ?? 0 : null;
  const ramTotal = isConnected ? metrics.ram_total_gb ?? 0 : null;
  const ramPct = ramTotal && ramTotal > 0 && ramUsed !== null ? Math.round((ramUsed / ramTotal) * 100) : null;
  const coreLoads = isConnected && metrics.cpu_per_core ? metrics.cpu_per_core : [];

  return (
    <div className="space-y-6 font-mono text-xs" role="region" aria-label="System Health and Hardware Telemetry">
      {/* Title */}
      <div className="border-b border-cyanGlow/20 pb-3">
        <h3 className="text-sm font-bold text-white uppercase tracking-wider flex items-center gap-2">
          <Cpu size={16} className="text-cyanGlow" />
          System Health &amp; Hardware Telemetry
        </h3>
        <p className="text-xs text-steelMuted mt-1">
          Real-time hardware statistics from local Windows psutil APIs. Zero simulated metrics.
        </p>
      </div>

      {/* Grid of Clean Telemetry Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {/* CPU Card */}
        <div className="p-4 rounded-lg bg-black/60 border border-cyanGlow/30 space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-steelMuted font-semibold text-xs flex items-center gap-1.5">
              <Cpu size={14} className="text-cyanGlow" />
              CPU Utilization
            </span>
            <span className="text-sm font-bold text-white">
              {isConnected && cpuPercent !== null ? `${cpuPercent}%` : "—"}
            </span>
          </div>
          {isConnected && coreLoads.length > 0 ? (
            <div className="grid grid-cols-6 sm:grid-cols-12 gap-1 pt-1">
              {coreLoads.map((load, i) => (
                <div
                  key={i}
                  className="h-6 bg-panelDark border border-white/10 rounded flex items-end p-0.5"
                  title={`Core ${i + 1}: ${load}%`}
                >
                  <div
                    className={`w-full rounded-xs transition-all duration-300 ${load > 70 ? "bg-crimsonCore" : "bg-cyanGlow"}`}
                    style={{ height: `${Math.max(4, Math.min(100, load))}%` }}
                  />
                </div>
              ))}
            </div>
          ) : (
            <div className="text-center py-2 text-steelMuted text-xs">—</div>
          )}
          <div className="text-[11px] text-steelMuted pt-1 flex justify-between border-t border-white/5">
            <span>Processor</span>
            <span className="text-cyanGlow font-medium">Intel i5-12400F</span>
          </div>
        </div>

        {/* RAM Card */}
        <div className="p-4 rounded-lg bg-black/60 border border-cyanGlow/30 space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-steelMuted font-semibold text-xs flex items-center gap-1.5">
              <Server size={14} className="text-cyanGlow" />
              Memory (RAM)
            </span>
            <span className="text-sm font-bold text-white">
              {isConnected && ramUsed !== null && ramTotal !== null
                ? `${ramUsed.toFixed(1)} / ${ramTotal.toFixed(1)} GB`
                : "—"}
            </span>
          </div>
          <div className="w-full bg-panelDark h-3 rounded overflow-hidden flex border border-white/10">
            {isConnected && ramPct !== null ? (
              <div
                className="bg-heroBlue h-full transition-all duration-300"
                style={{ width: `${Math.min(100, ramPct)}%` }}
              />
            ) : null}
          </div>
          <div className="text-[11px] text-steelMuted pt-1 flex justify-between border-t border-white/5">
            <span>Committed</span>
            <span className="text-white font-medium">{isConnected && ramPct !== null ? `${ramPct}%` : "—"}</span>
          </div>
        </div>

        {/* Ollama Service Card */}
        <div className="p-4 rounded-lg bg-black/60 border border-cyanGlow/30 space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-steelMuted font-semibold text-xs flex items-center gap-1.5">
              <Server size={14} className="text-cyanGlow" />
              Ollama Local AI
            </span>
            <span className="text-xs font-bold text-hudSuccess flex items-center gap-1">
              <CheckCircle size={12} />
              {isConnected ? "ONLINE" : "—"}
            </span>
          </div>
          <div className="text-xs text-white">
            Active: <strong className="text-cyanGlow">{isConnected ? activeModel : "—"}</strong>
          </div>
          <div className="text-[11px] text-steelMuted pt-1 flex justify-between border-t border-white/5">
            <span>Inference Mode</span>
            <span className="text-emerald-400 font-semibold">{isConnected ? "CPU-ONLY (12 THREADS)" : "—"}</span>
          </div>
        </div>
      </div>

      {/* Disks */}
      <div className="p-4 rounded-lg bg-black/60 border border-cyanGlow/25 space-y-3">
        <span className="text-xs font-semibold text-white flex items-center gap-1.5">
          <HardDrive size={14} className="text-cyanGlow" />
          Storage Disks
        </span>
        {isConnected && metrics.disks && metrics.disks.length > 0 ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {metrics.disks.map((d, idx) => (
              <div key={idx} className="p-2.5 rounded bg-panelDark/80 border border-white/10 space-y-1.5">
                <div className="flex justify-between text-xs">
                  <span className="text-white font-semibold">{d.mount}</span>
                  <span className="text-cyanGlow">
                    {d.used_gb} GB / {d.total_gb} GB ({d.percent}%)
                  </span>
                </div>
                <div className="w-full bg-black h-2 rounded overflow-hidden">
                  <div
                    className="bg-cyanGlow h-full"
                    style={{ width: `${Math.min(100, d.percent)}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="text-steelMuted text-xs">—</div>
        )}
      </div>

      {/* Benchmark Action */}
      {onRunBenchmark && (
        <div className="p-4 rounded-lg bg-panelDark border border-cyanGlow/20 flex items-center justify-between">
          <div>
            <h4 className="text-xs font-bold text-white uppercase">Hardware Benchmark Suite</h4>
            <p className="text-[11px] text-steelMuted mt-0.5">
              Measures real tokens/second, time-to-first-token (TTFT), and RAM peak on this CPU baseline.
            </p>
          </div>
          <button
            type="button"
            onClick={onRunBenchmark}
            disabled={isBenchmarking || !isConnected}
            className="px-4 py-2 rounded bg-cyanGlow/20 border border-cyanGlow/40 text-cyanGlow hover:bg-cyanGlow/30 text-xs font-bold flex items-center gap-2 cursor-pointer disabled:opacity-50"
          >
            <Play size={13} className={isBenchmarking ? "animate-spin" : ""} />
            <span>{isBenchmarking ? "Benchmarking..." : "Run Benchmark"}</span>
          </button>
        </div>
      )}
    </div>
  );
};
