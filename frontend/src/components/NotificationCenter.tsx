import React from "react";
import { AlertCircle, AlertTriangle, CheckCircle, Info, X } from "lucide-react";
import { HudNotification } from "../types/hud";

interface NotificationCenterProps {
  notifications: HudNotification[];
  onDismiss: (id: string) => void;
}

export const NotificationCenter: React.FC<NotificationCenterProps> = ({
  notifications,
  onDismiss,
}) => {
  if (notifications.length === 0) return null;

  const iconMap: Record<HudNotification["level"], React.ReactNode> = {
    info: <Info size={16} color="#00f0ff" />,
    success: <CheckCircle size={16} color="#10b981" />,
    warning: <AlertTriangle size={16} color="#fbbf24" />,
    error: <AlertCircle size={16} color="#ef4444" />,
  };

  const borderMap: Record<HudNotification["level"], string> = {
    info: "rgba(0, 240, 255, 0.4)",
    success: "rgba(16, 185, 129, 0.4)",
    warning: "rgba(245, 158, 11, 0.4)",
    error: "rgba(239, 68, 68, 0.6)",
  };

  return (
    <div
      style={{
        position: "fixed",
        bottom: "1.5rem",
        right: "1.5rem",
        display: "flex",
        flexDirection: "column-reverse",
        gap: "0.5rem",
        zIndex: 90,
        maxWidth: "340px",
        width: "100%",
        pointerEvents: "none",
      }}
    >
      {notifications.slice(0, 4).map((notif) => (
        <div
          key={notif.id}
          className="hud-panel"
          style={{
            pointerEvents: "auto",
            display: "flex",
            gap: "0.75rem",
            alignItems: "flex-start",
            padding: "0.75rem 1rem",
            backgroundColor: "rgba(13, 19, 31, 0.95)",
            border: `1px solid ${borderMap[notif.level]}`,
            borderRadius: "6px",
            boxShadow: "0 8px 24px rgba(0, 0, 0, 0.5)",
            animation: "slideIn 0.25s ease-out",
          }}
        >
          <div style={{ marginTop: "2px", flexShrink: 0 }}>
            {iconMap[notif.level]}
          </div>
          <div style={{ flex: 1 }}>
            <div style={{ margin: 0, fontSize: "0.8rem", color: "#e2e8f0", fontWeight: 600 }}>
              {notif.title}
            </div>
            <p style={{ margin: "0.2rem 0 0 0", fontSize: "0.75rem", color: "#94a3b8", lineHeight: "1.3" }}>
              {notif.message}
            </p>
          </div>
          <button
            onClick={() => onDismiss(notif.id)}
            style={{
              background: "transparent",
              border: "none",
              color: "#64748b",
              cursor: "pointer",
              padding: "2px",
              marginLeft: "4px",
            }}
            aria-label="Dismiss notification"
          >
            <X size={14} />
          </button>
        </div>
      ))}
    </div>
  );
};
export default NotificationCenter;
