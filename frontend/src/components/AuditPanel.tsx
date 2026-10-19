import React from "react";
import { ShieldCheck, ListFilter } from "lucide-react";
import { AuditEntry } from "../types/hud";

interface AuditPanelProps {
  entries: AuditEntry[];
}

export const AuditPanel: React.FC<AuditPanelProps> = ({ entries }) => {
  const tierColorMap: Record<AuditEntry["tier"], { bg: string; text: string; border: string }> = {
    T0: { bg: "rgba(59, 130, 246, 0.15)", text: "#60a5fa", border: "rgba(59, 130, 246, 0.4)" },
    T1: { bg: "rgba(16, 185, 129, 0.15)", text: "#34d399", border: "rgba(16, 185, 129, 0.4)" },
    T2: { bg: "rgba(245, 158, 11, 0.15)", text: "#fbbf24", border: "rgba(245, 158, 11, 0.4)" },
    T3: { bg: "rgba(249, 115, 22, 0.15)", text: "#fb923c", border: "rgba(249, 115, 22, 0.4)" },
    T4: { bg: "rgba(239, 68, 68, 0.2)", text: "#f87171", border: "rgba(239, 68, 68, 0.5)" },
    FORBIDDEN: { bg: "rgba(153, 27, 27, 0.3)", text: "#fca5a5", border: "#ef4444" },
  };

  return (
    <div
      className="hud-panel"
      style={{
        display: "flex",
        flexDirection: "column",
        height: "100%",
        minHeight: "260px",
        overflow: "hidden",
      }}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          padding: "0.75rem 1.25rem",
          borderBottom: "1px solid rgba(0, 240, 255, 0.15)",
          backgroundColor: "rgba(10, 14, 23, 0.5)",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
          <ShieldCheck size={16} color="#00f0ff" />
          <span style={{ fontSize: "0.85rem", fontWeight: 700, letterSpacing: "1px", color: "#e2e8f0" }}>
            SECURITY AUDIT STREAM
          </span>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: "0.4rem", color: "#64748b", fontSize: "0.7rem" }}>
          <ListFilter size={12} />
          <span>REAL-TIME</span>
        </div>
      </div>

      <div
        style={{
          flex: 1,
          overflowY: "auto",
          padding: "0.75rem",
          display: "flex",
          flexDirection: "column",
          gap: "0.5rem",
        }}
      >
        {entries.length === 0 ? (
          <div style={{ textAlign: "center", padding: "2rem 1rem", color: "#64748b", fontSize: "0.8rem" }}>
            <p>Append-only audit trail initialized.</p>
            <p style={{ marginTop: "0.25rem" }}>Tool executions and tier actions will appear here.</p>
          </div>
        ) : (
          entries.map((entry) => {
            const colors = tierColorMap[entry.tier] || tierColorMap.T0;
            return (
              <div
                key={entry.id}
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  padding: "0.5rem 0.75rem",
                  borderRadius: "6px",
                  backgroundColor: "rgba(15, 23, 42, 0.6)",
                  border: "1px solid rgba(255, 255, 255, 0.05)",
                  fontSize: "0.8rem",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
                  <span
                    style={{
                      padding: "0.15rem 0.45rem",
                      borderRadius: "4px",
                      backgroundColor: colors.bg,
                      color: colors.text,
                      border: `1px solid ${colors.border}`,
                      fontSize: "0.65rem",
                      fontWeight: 700,
                    }}
                  >
                    {entry.tier}
                  </span>
                  <span style={{ color: "#e2e8f0", fontWeight: 500 }}>{entry.action}</span>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: "0.6rem", color: "#64748b", fontSize: "0.7rem" }}>
                  <span style={{ color: entry.status === "completed" ? "#10b981" : "#ef4444" }}>
                    {entry.status.toUpperCase()}
                  </span>
                  <span>{new Date(entry.timestamp).toLocaleTimeString()}</span>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};
export default AuditPanel;
