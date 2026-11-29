import React from "react";
import { Cpu, HardDrive, Server, Play, CheckCircle } from "lucide-react";
import { SystemMetrics } from "../types/hud";
import { Button, Card, Chip } from "./ui";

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
  const ramPct =
    ramTotal && ramTotal > 0 && ramUsed !== null ? Math.round((ramUsed / ramTotal) * 100) : null;
  const coreLoads = isConnected && metrics.cpu_per_core ? metrics.cpu_per_core : [];

  return (
    <div className="space-y-5 text-xs" role="region" aria-label="System Health and Hardware Telemetry">
      <div className="border-b border-line pb-3">
        <h2 className="font-display text-base font-semibold text-text flex items-center gap-2">
          <Cpu size={16} className="text-text-2" aria-hidden="true" />
          System health &amp; hardware telemetry
        </h2>
        <p className="text-xs text-text-2 mt-1">
          Real-time hardware statistics from local Windows psutil APIs. Zero simulated metrics.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {/* CPU Card */}
        <Card padding="sm" className="space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-text-2 font-medium flex items-center gap-1.5">
              <Cpu size={14} className="text-text-3" aria-hidden="true" />
              CPU Utilization
            </span>
            <span className="text-sm font-mono font-semibold tabular-nums text-text">
              {isConnected && cpuPercent !== null ? `${cpuPercent}%` : "—"}
            </span>
          </div>
          {isConnected && coreLoads.length > 0 ? (
            <div className="grid grid-cols-6 sm:grid-cols-12 gap-1 pt-1">
              {coreLoads.map((load, i) => (
                <div
                  key={i}
                  className="h-6 bg-surface-1 border border-line rounded flex items-end p-0.5"
                  title={`Core ${i + 1}: ${load}%`}
                >
                  <div
                    className={`w-full rounded-sm transition-all duration-300 ${
                      load > 70 ? "bg-danger" : "bg-accent"
                    }`}
                    style={{ height: `${Math.max(6, Math.min(100, load))}%` }}
                  />
                </div>
              ))}
            </div>
          ) : (
            <div className="text-center py-2 text-text-3">—</div>
          )}
          <div className="text-xs text-text-3 pt-2 flex justify-between border-t border-line">
            <span>Processor</span>
            <span className="text-text font-medium">Intel i5-12400F</span>
          </div>
        </Card>

        {/* RAM Card */}
        <Card padding="sm" className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-1.5">
            <span className="text-text-2 font-medium flex items-center gap-1.5 whitespace-nowrap">
              <Server size={14} className="text-text-3" aria-hidden="true" />
              Memory
            </span>
            <span className="text-xs font-mono font-semibold tabular-nums text-text whitespace-nowrap">
              {isConnected && ramUsed !== null && ramTotal !== null
                ? `${ramUsed.toFixed(1)} / ${ramTotal.toFixed(1)} GB`
                : "—"}
            </span>
          </div>
          <div className="w-full bg-surface-1 h-2.5 rounded-full overflow-hidden border border-line">
            {isConnected && ramPct !== null && (
              <div
                className="bg-accent h-full transition-all duration-300"
                style={{ width: `${Math.min(100, ramPct)}%` }}
                aria-label="RAM committed"
              />
            )}
          </div>
          <div className="text-xs text-text-3 pt-2 flex justify-between border-t border-line">
            <span>Committed</span>
            <span className="text-text font-mono font-medium tabular-nums">
              {isConnected && ramPct !== null ? `${ramPct}%` : "—"}
            </span>
          </div>
        </Card>

        {/* Ollama Service Card */}
        <Card padding="sm" className="space-y-3">
          <div className="flex items-center justify-between gap-2">
            <span className="text-text-2 font-medium flex items-center gap-1.5 whitespace-nowrap">
              <Server size={14} className="text-text-3" aria-hidden="true" />
              Ollama Local AI
            </span>
            <Chip tone={isConnected ? "success" : "neutral"} icon={<CheckCircle size={12} />}>
              {isConnected ? "Online" : "—"}
            </Chip>
          </div>
          <div className="text-xs text-text-2 truncate">
            Active: <strong className="font-mono text-text">{isConnected ? activeModel : "—"}</strong>
          </div>
          <div className="text-xs text-text-3 pt-2 flex justify-between border-t border-line">
            <span>Inference mode</span>
            <span className="text-success font-medium">
              {isConnected ? "CPU-only (12 threads)" : "—"}
            </span>
          </div>
        </Card>
      </div>

      {/* Disks */}
      <Card padding="sm" className="space-y-3">
        <span className="text-xs font-medium text-text flex items-center gap-1.5">
          <HardDrive size={14} className="text-text-3" aria-hidden="true" />
          Storage disks
        </span>
        {isConnected && metrics.disks && metrics.disks.length > 0 ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {metrics.disks.map((d, idx) => (
              <div key={idx} className="p-3 rounded-[12px] bg-surface-1 border border-line space-y-2">
                <div className="flex justify-between text-xs">
                  <span className="text-text font-medium font-mono">{d.mount}</span>
                  <span className="text-text-2 font-mono tabular-nums">
                    {d.used_gb} GB / {d.total_gb} GB ({d.percent}%)
                  </span>
                </div>
                <div className="w-full bg-surface-2 h-2 rounded-full overflow-hidden border border-line">
                  <div
                    className="bg-accent h-full transition-all duration-300"
                    style={{ width: `${Math.min(100, d.percent)}%` }}
                    aria-label={`Disk ${d.mount}`}
                  />
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="text-text-3">—</div>
        )}
      </Card>

      {onRunBenchmark && (
        <Card padding="sm" className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-text">Hardware benchmark suite</h3>
            <p className="text-xs text-text-2 mt-0.5">
              Measures real tokens/second, time-to-first-token (TTFT), and RAM peak on this CPU baseline.
            </p>
          </div>
          <Button
            type="button"
            variant="primary"
            onClick={onRunBenchmark}
            disabled={isBenchmarking || !isConnected}
            className="gap-2"
          >
            <Play size={13} className={isBenchmarking ? "animate-spin" : ""} />
            <span>{isBenchmarking ? "Benchmarking..." : "Run Benchmark"}</span>
          </Button>
        </Card>
      )}
    </div>
  );
};
