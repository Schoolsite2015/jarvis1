import React, { useEffect } from "react";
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
  // Deduplicate notifications by unique title + message
  const uniqueNotifications = notifications.filter(
    (notif, idx, arr) => arr.findIndex((n) => n.title === notif.title && n.message === notif.message) === idx
  );

  // Auto-dismiss non-critical notifications after 4 seconds
  useEffect(() => {
    const nonCritical = uniqueNotifications.filter((n) => n.level !== "error");
    if (nonCritical.length === 0) return;

    const timer = setTimeout(() => {
      // Auto-dismiss the oldest non-critical notification
      const toDismiss = nonCritical[nonCritical.length - 1];
      if (toDismiss) {
        onDismiss(toDismiss.id);
      }
    }, 4000);

    return () => clearTimeout(timer);
  }, [uniqueNotifications, onDismiss]);

  if (uniqueNotifications.length === 0) return null;

  const iconMap: Record<HudNotification["level"], React.ReactNode> = {
    info: <Info size={16} className="text-cyanGlow" />,
    success: <CheckCircle size={16} className="text-hudSuccess" />,
    warning: <AlertTriangle size={16} className="text-amber-400" />,
    error: <AlertCircle size={16} className="text-crimsonCore" />,
  };

  const borderMap: Record<HudNotification["level"], string> = {
    info: "border-cyanGlow/40",
    success: "border-emerald-500/40",
    warning: "border-amber-500/50",
    error: "border-crimsonCore/70 shadow-[0_0_15px_rgba(255,48,72,0.3)]",
  };

  return (
    <div
      className="fixed bottom-6 right-6 flex flex-col-reverse gap-2 z-50 max-w-sm w-full pointer-events-none font-mono"
      role="region"
      aria-label="System Notifications"
    >
      {uniqueNotifications.slice(0, 4).map((notif) => (
        <div
          key={notif.id}
          className={`pointer-events-auto flex gap-3 items-start p-3 bg-panelDark/95 border rounded-lg shadow-xl backdrop-blur-md transition-all ${borderMap[notif.level]}`}
          role="alert"
        >
          <div className="mt-0.5 shrink-0">{iconMap[notif.level]}</div>
          <div className="flex-1 min-w-0">
            <div className="text-xs font-semibold text-white truncate">{notif.title}</div>
            <p className="text-xs text-steelMuted mt-0.5 leading-snug break-words">{notif.message}</p>
          </div>
          <button
            type="button"
            onClick={() => onDismiss(notif.id)}
            className="text-steelMuted hover:text-white p-1 transition cursor-pointer"
            title="Dismiss notification"
            aria-label="Dismiss notification"
          >
            <X size={14} />
          </button>
        </div>
      ))}
    </div>
  );
};
