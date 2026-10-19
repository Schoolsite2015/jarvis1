import React, { useEffect } from "react";
import { AlertOctagon, ShieldAlert } from "lucide-react";

interface KillSwitchProps {
  active: boolean;
  onToggle: (forced?: boolean) => void;
}

export const KillSwitch: React.FC<KillSwitchProps> = ({ active, onToggle }) => {
  // Listen for global keyboard shortcut: Ctrl+Shift+K
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.ctrlKey && e.shiftKey && (e.key === "K" || e.key === "k")) {
        e.preventDefault();
        onToggle();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onToggle]);

  return (
    <button
      onClick={() => onToggle()}
      className={`kill-switch-btn ${active ? "kill-switch-active" : ""}`}
      style={{
        display: "flex",
        alignItems: "center",
        gap: "0.5rem",
        padding: "0.4rem 0.9rem",
        borderRadius: "6px",
        cursor: "pointer",
        fontWeight: 700,
        fontSize: "0.75rem",
        letterSpacing: "1px",
        textTransform: "uppercase",
        border: active ? "1px solid #ef4444" : "1px solid rgba(239, 68, 68, 0.4)",
        backgroundColor: active ? "rgba(239, 68, 68, 0.3)" : "rgba(239, 68, 68, 0.08)",
        color: active ? "#ffffff" : "#fca5a5",
        boxShadow: active ? "0 0 16px rgba(239, 68, 68, 0.6)" : "none",
        transition: "all 0.2s ease",
      }}
      title="Emergency Kill Switch (Shortcut: Ctrl+Shift+K)"
      aria-pressed={active}
      aria-label="Global Kill Switch"
    >
      {active ? (
        <>
          <ShieldAlert size={16} color="#ef4444" />
          <span>EMERGENCY HALT (ACTIVE)</span>
        </>
      ) : (
        <>
          <AlertOctagon size={16} color="#f87171" />
          <span>KILL SWITCH [Ctrl+Shift+K]</span>
        </>
      )}
    </button>
  );
};
export default KillSwitch;
