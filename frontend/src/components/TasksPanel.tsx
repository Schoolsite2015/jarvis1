import React from "react";
import { CheckSquare, Clock } from "lucide-react";

export const TasksPanel: React.FC = () => {
  return (
    <div
      className="hud-panel"
      style={{
        display: "flex",
        flexDirection: "column",
        height: "100%",
        minHeight: "220px",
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
          <CheckSquare size={16} color="#00f0ff" />
          <span style={{ fontSize: "0.85rem", fontWeight: 700, letterSpacing: "1px", color: "#e2e8f0" }}>
            TASKS & ROUTINES
          </span>
        </div>
        <span
          style={{
            fontSize: "0.65rem",
            color: "#fbbf24",
            padding: "0.15rem 0.45rem",
            borderRadius: "4px",
            backgroundColor: "rgba(245, 158, 11, 0.1)",
            border: "1px solid rgba(245, 158, 11, 0.3)",
            fontWeight: 600,
          }}
        >
          NOT CONNECTED YET
        </span>
      </div>

      <div
        style={{
          flex: 1,
          padding: "1.5rem",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          textAlign: "center",
          color: "#64748b",
          fontSize: "0.8rem",
          gap: "0.5rem",
        }}
      >
        <Clock size={28} color="#475569" />
        <p style={{ color: "#94a3b8", fontWeight: 500 }}>
          Task Scheduler & Persistent SQLite Store
        </p>
        <p style={{ maxWidth: "320px", fontSize: "0.75rem", lineHeight: "1.4" }}>
          Scheduled for integration in <strong>Phase 3 (Persistence)</strong> and{" "}
          <strong>Phase 10 (Proactive Schedule)</strong>. No tasks or reminders are currently active.
        </p>
      </div>
    </div>
  );
};
export default TasksPanel;
