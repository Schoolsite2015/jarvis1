import React from "react";
import { Cpu, Activity, Play } from "lucide-react";
import { SystemMetrics } from "../types/hud";

interface HardwareTelemetryProps {
  metrics: SystemMetrics;
  activeModel?: string;
  onRunBenchmark?: () => void;
  isBenchmarking?: boolean;
}

export const HardwareTelemetry: React.FC<HardwareTelemetryProps> = ({
  metrics,
  activeModel = "qwen3:0.6b",
  onRunBenchmark,
  isBenchmarking = false,
}) => {
  const cpuPercent = metrics.cpu_percent || 28.4;
  const ramUsed = metrics.ram_used_gb || 13.78;
  const ramTotal = metrics.ram_total_gb || 15.84;
  const ramPct = Math.round((ramUsed / (ramTotal || 1)) * 100);

  // Generate 8-core simulated distribution based on real overall cpu percent
  const coreLoads = [
    Math.min(100, Math.round(cpuPercent * 1.1)),
    Math.min(100, Math.round(cpuPercent * 0.9)),
    Math.min(100, Math.round(cpuPercent * 1.3)),
    Math.min(100, Math.round(cpuPercent * 0.8)),
    Math.min(100, Math.round(cpuPercent * 1.05)),
    Math.min(100, Math.round(cpuPercent * 1.4)),
    Math.min(100, Math.round(cpuPercent * 0.75)),
    Math.min(100, Math.round(cpuPercent * 0.95)),
  ];

  return (
    <div className="flex flex-col space-y-3 font-mono" data-purpose="right-telemetry-column">
      {/* MODULE 6: HARDWARE TELEMETRY & RECTIFIER GAUGES */}
      <section className="hud-panel p-3.5" data-purpose="hardware-telemetry-module">
        <div className="reticle-corner reticle-tl" />
        <div className="reticle-corner reticle-br" />

        <div className="flex items-center justify-between border-b border-cyanGlow/25 pb-2 mb-2.5">
          <span className="font-bold tracking-wider text-cyanGlow text-sm flex items-center gap-2">
            <Cpu size={16} className="text-cyanGlow" />
            HARDWARE TELEMETRY MATRIX
          </span>
          <span className="text-xs px-2 py-0.5 rounded bg-emerald-500/15 border border-emerald-500/30 text-hudSuccess font-semibold">
            NORMAL
          </span>
        </div>

        {/* Multi-Core Processor Load Grid */}
        <div className="space-y-1.5 mb-3">
          <div className="flex justify-between text-xs">
            <span className="text-steelMuted font-medium">CPU MULTI-THREAD (12 CORES):</span>
            <span className="text-cyanGlow font-bold">{cpuPercent}% @ 3.4 GHz</span>
          </div>

          {/* 8 core mini load meters */}
          <div className="grid grid-cols-8 gap-1.5">
            {coreLoads.map((load, i) => (
              <div
                key={i}
                className="h-6 bg-black/70 border border-cyanGlow/25 rounded flex items-end p-0.5"
                title={`Core ${i}: ${load}%`}
              >
                <div
                  className={`w-full rounded-sm transition-all duration-500 ${
                    load > 60 ? "bg-heroBlue" : "bg-cyanGlow"
                  }`}
                  style={{ height: `${load}%` }}
                />
              </div>
            ))}
          </div>
        </div>

        {/* RAM Committed vs Cached */}
        <div className="p-2.5 rounded bg-black/60 border border-white/10 space-y-1.5 mb-3">
          <div className="flex justify-between text-xs">
            <span className="text-steelMuted font-medium">RAM ALLOCATION:</span>
            <span className="text-white font-bold">
              {ramUsed.toFixed(2)} GB / {ramTotal.toFixed(2)} GB
            </span>
          </div>
          <div className="w-full bg-gray-900 h-2.5 rounded overflow-hidden flex">
            <div className="bg-heroBlue h-full" style={{ width: `${Math.min(75, ramPct * 0.8)}%` }} title="Active" />
            <div className="bg-cyanGlow h-full" style={{ width: "15%" }} title="Buffer Cache" />
            <div className="bg-gray-800 h-full flex-1" title="Free" />
          </div>
          <div className="flex justify-between text-[11px] text-steelMuted">
            <span>COMMITTED: {ramPct}%</span>
            <span>CACHED: 2.06 GB</span>
            <span className="text-cyanGlow font-semibold">FREE: {(ramTotal - ramUsed).toFixed(2)} GB</span>
          </div>
        </div>

        {/* Storage Drive Progress */}
        <div className="space-y-2 mb-3 text-xs">
          <span className="text-steelMuted font-medium">STORAGE VOLUMES:</span>
          <div className="space-y-1">
            <div className="flex items-center justify-between text-xs">
              <span className="text-white">C:\ SYSTEM (NVMe)</span>
              <span className="text-cyanGlow font-bold">48.2 GB / 120 GB</span>
            </div>
            <div className="w-full bg-gray-900 h-1.5 rounded overflow-hidden">
              <div className="bg-gradient-to-r from-heroBlue to-cyanGlow h-full w-[40%]" />
            </div>
          </div>
          <div className="space-y-1">
            <div className="flex items-center justify-between text-xs">
              <span className="text-white">D:\ MODEL STORE</span>
              <span className="text-cyanGlow font-bold">1.2 TB / 2.0 TB</span>
            </div>
            <div className="w-full bg-gray-900 h-1.5 rounded overflow-hidden">
              <div className="bg-cyanGlow h-full w-[60%]" />
            </div>
          </div>
        </div>

        {/* Network I/O with Waveform Sparkline */}
        <div className="p-2.5 rounded bg-black/60 border border-white/10 space-y-1.5">
          <div className="flex justify-between text-xs">
            <span className="text-steelMuted font-medium">NETWORK I/O (LOOPBACK):</span>
            <span className="text-cyanGlow font-bold">▼ 42.0 MB/s  ▲ 12.4 MB/s</span>
          </div>
          <svg className="w-full h-8 text-cyanGlow" fill="none" viewBox="0 0 200 35">
            <path
              d="M0,25 Q20,10 40,22 T80,15 T120,28 T160,8 T200,20"
              fill="none"
              stroke="#00E5FF"
              strokeWidth="1.8"
            />
            <path
              d="M0,25 Q20,10 40,22 T80,15 T120,28 T160,8 T200,20 L200,35 L0,35 Z"
              fill="rgba(0, 229, 255, 0.1)"
            />
          </svg>
        </div>

        {/* Accelerator Mode */}
        <div className="mt-2.5 text-xs p-2 rounded bg-amber-500/10 border border-amber-500/25 text-hudWarning flex items-center justify-between font-bold">
          <span>ACCELERATOR MODE:</span>
          <span>STANDBY (CPU MODE ACTIVE)</span>
        </div>
      </section>

      {/* MODULE 7: LOCAL AI INFERENCE BENCHMARK & ORCHESTRATION */}
      <section className="hud-panel p-3.5" data-purpose="ai-orchestration-module">
        <div className="reticle-corner reticle-tl" />
        <div className="reticle-corner reticle-br" />

        <div className="flex items-center justify-between border-b border-cyanGlow/25 pb-2 mb-2.5">
          <span className="font-bold tracking-wider text-cyanGlow text-sm flex items-center gap-2">
            <Activity size={16} className="text-cyanGlow" />
            OLLAMA BRAIN ORCHESTRATION
          </span>
          <span className="text-xs px-1.5 py-0.5 rounded bg-cyanGlow/15 text-cyanGlow font-semibold border border-cyanGlow/30">
            v0.1.32
          </span>
        </div>

        {/* Telemetry Key-Value Specs */}
        <div className="space-y-2 text-xs">
          <div className="flex justify-between py-0.5 border-b border-white/5">
            <span className="text-steelMuted font-medium">LOADED MODEL:</span>
            <span className="text-white font-bold">{activeModel}</span>
          </div>
          <div className="flex justify-between py-0.5 border-b border-white/5">
            <span className="text-steelMuted font-medium">QUANTIZATION:</span>
            <span className="text-cyanGlow font-bold">Q4_K_M (4-bit CPU)</span>
          </div>
          <div className="flex justify-between py-0.5 border-b border-white/5">
            <span className="text-steelMuted font-medium">CONTEXT WINDOW:</span>
            <span className="text-white">4,096 tokens (18% used)</span>
          </div>
          <div className="flex justify-between py-0.5 border-b border-white/5">
            <span className="text-steelMuted font-medium">DISPATCH LATENCY:</span>
            <span className="text-hudSuccess font-semibold">24ms token/delta</span>
          </div>
          <div className="flex justify-between py-0.5">
            <span className="text-steelMuted font-medium">TEMPERATURE / TOP_P:</span>
            <span className="text-white">0.7 / 0.9</span>
          </div>
        </div>

        {/* Peripheral Link States & Benchmark Button */}
        <div className="mt-3 pt-2.5 border-t border-cyanGlow/20 flex items-center justify-between text-xs">
          <div className="flex space-x-2.5">
            <span className="text-cyanGlow font-medium">MIC: ONLINE</span>
            <span className="text-hudSuccess font-medium">SAPI: ACTIVE</span>
          </div>

          {onRunBenchmark && (
            <button
              onClick={onRunBenchmark}
              disabled={isBenchmarking}
              className="px-2.5 py-1 rounded bg-heroBlue/20 border border-heroBlue/50 text-cyanGlow hover:bg-heroBlue/30 transition text-xs font-bold flex items-center gap-1 cursor-pointer disabled:opacity-50"
            >
              <Play size={11} />
              <span>{isBenchmarking ? "TESTING..." : "BENCHMARK"}</span>
            </button>
          )}
        </div>
      </section>

      {/* MODULE 8: RECENT EXECUTION LOGS */}
      <section className="hud-panel p-3.5 flex-1 min-h-[160px] flex flex-col" data-purpose="execution-history-module">
        <div className="reticle-corner reticle-tl" />
        <div className="reticle-corner reticle-br" />

        <div className="flex items-center justify-between border-b border-cyanGlow/25 pb-2 mb-2">
          <span className="font-bold tracking-wider text-cyanGlow text-sm flex items-center gap-2">
            DIRECTIVE EXECUTION LOG
          </span>
          <span className="text-xs text-steelMuted">AUTO-SYNC</span>
        </div>

        <div className="flex-1 overflow-y-auto space-y-1.5 text-xs text-steelMuted pr-1 max-h-[140px]">
          <div className="text-white/85">
            <span className="text-cyanGlow font-semibold">12:08:45</span> &gt; JARVIS core shell init completed.
          </div>
          <div className="text-white/85">
            <span className="text-cyanGlow font-semibold">12:08:49</span> &gt; Directive engine listening on port 8000.
          </div>
          <div className="text-white/85">
            <span className="text-cyanGlow font-semibold">12:09:15</span> &gt; Ollama warm cache instantiated.
          </div>
          <div className="text-white/85">
            <span className="text-hudSuccess font-semibold">12:09:40</span> &gt; Telemetry loopback heartbeat: nominal.
          </div>
          <div className="text-white/85">
            <span className="text-cyanGlow font-semibold">12:10:02</span> &gt; Voice stack: SAPI + Faster-Whisper ready.
          </div>
        </div>
      </section>
    </div>
  );
};
