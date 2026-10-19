import React, { useState } from "react";
import { ShieldCheck } from "lucide-react";
import { AuditEntry } from "../types/hud";

interface AuditPanelProps {
  entries: AuditEntry[];
}

export const AuditPanel: React.FC<AuditPanelProps> = ({ entries }) => {
  const [filter, setFilter] = useState<"ALL" | "SECURITY" | "EXEC">("ALL");

  const tierColorMap: Record<AuditEntry["tier"], { bg: string; text: string; border: string }> = {
    T0: { bg: "rgba(8, 120, 249, 0.2)", text: "#00E5FF", border: "rgba(0, 229, 255, 0.4)" },
    T1: { bg: "rgba(0, 230, 160, 0.15)", text: "#00E6A0", border: "rgba(0, 230, 160, 0.4)" },
    T2: { bg: "rgba(255, 181, 71, 0.15)", text: "#FFB547", border: "rgba(255, 181, 71, 0.4)" },
    T3: { bg: "rgba(249, 115, 22, 0.2)", text: "#fb923c", border: "rgba(249, 115, 22, 0.5)" },
    T4: { bg: "rgba(255, 48, 72, 0.25)", text: "#FF3048", border: "rgba(255, 48, 72, 0.6)" },
    FORBIDDEN: { bg: "rgba(255, 48, 72, 0.4)", text: "#ffffff", border: "#FF3048" },
  };

  const filteredEntries = entries.filter((e) => {
    if (filter === "ALL") return true;
    if (filter === "SECURITY") return e.tier === "T3" || e.tier === "T4" || e.tier === "FORBIDDEN";
    if (filter === "EXEC") return e.tier === "T0" || e.tier === "T1" || e.tier === "T2";
    return true;
  });

  return (
    <div className="hud-panel p-4 flex flex-col min-h-[250px] flex-1">
      <div className="reticle-corner reticle-tl" />
      <div className="reticle-corner reticle-br" />

      {/* Header */}
      <div className="flex items-center justify-between border-b border-cyanGlow/25 pb-2.5 mb-2 font-mono">
        <div className="flex items-center space-x-2">
          <ShieldCheck size={16} className="text-cyanGlow" />
          <span className="font-bold tracking-wider text-cyanGlow text-sm">
            SECURITY AUDIT STREAM
          </span>
        </div>
        <span className="text-xs px-2 py-0.5 rounded bg-heroBlue/20 text-cyanGlow border border-cyanGlow/35 font-semibold">
          LEVEL 1 CLEARANCE
        </span>
      </div>

      {/* Filter Tabs */}
      <div className="flex space-x-3 text-xs font-mono mb-2 text-steelMuted border-b border-white/5 pb-1">
        <button
          onClick={() => setFilter("ALL")}
          className={`pb-0.5 transition-colors cursor-pointer ${
            filter === "ALL" ? "text-cyanGlow border-b-2 border-cyanGlow font-bold" : "hover:text-white"
          }`}
        >
          ALL
        </button>
        <button
          onClick={() => setFilter("SECURITY")}
          className={`pb-0.5 transition-colors cursor-pointer ${
            filter === "SECURITY" ? "text-cyanGlow border-b-2 border-cyanGlow font-bold" : "hover:text-white"
          }`}
        >
          SECURITY
        </button>
        <button
          onClick={() => setFilter("EXEC")}
          className={`pb-0.5 transition-colors cursor-pointer ${
            filter === "EXEC" ? "text-cyanGlow border-b-2 border-cyanGlow font-bold" : "hover:text-white"
          }`}
        >
          EXEC
        </button>
      </div>

      {/* Monospace Chronological Append Stream */}
      <div className="flex-1 overflow-y-auto space-y-2 font-mono text-xs text-steelMuted pr-1 max-h-[220px]">
        {filteredEntries.length === 0 ? (
          <div className="text-center py-6 text-steelMuted">
            <p className="text-xs">Append-only audit trail initialized.</p>
            <p className="text-[11px] mt-1 text-steelMuted/80">Local loopback verified (127.0.0.1:8000)</p>
          </div>
        ) : (
          filteredEntries.map((entry) => {
            const colors = tierColorMap[entry.tier] || tierColorMap.T0;
            const timeStr = entry.timestamp
              ? new Date(entry.timestamp).toLocaleTimeString()
              : new Date().toLocaleTimeString();
            return (
              <div
                key={entry.id}
                className="p-1.5 rounded bg-black/50 border border-white/10 hover:border-cyanGlow/30 transition flex items-center justify-between gap-2"
              >
                <div className="flex items-center gap-2 flex-1 overflow-hidden">
                  <span className="text-cyanGlow shrink-0 text-[11px]">[{timeStr}]</span>
                  <span
                    className="px-1.5 py-0.5 rounded text-[10px] font-bold shrink-0 uppercase"
                    style={{
                      backgroundColor: colors.bg,
                      color: colors.text,
                      border: `1px solid ${colors.border}`,
                    }}
                  >
                    {entry.tier}
                  </span>
                  <span className="text-white truncate text-xs font-medium">{entry.action}</span>
                </div>
                <span className="text-[11px] text-steelMuted shrink-0">
                  {entry.status || "completed"}
                </span>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};
