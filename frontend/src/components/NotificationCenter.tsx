import React, { useEffect } from "react";
import { HudNotification } from "../types/hud";
import { ToastItem } from "./ui";

interface NotificationCenterProps {
  notifications: HudNotification[];
  onDismiss: (id: string) => void;
}

export const NotificationCenter: React.FC<NotificationCenterProps> = ({
  notifications,
  onDismiss,
}) => {
  // Deduplicate notifications by title + message
  const uniqueNotifications = notifications.filter(
    (notif, idx, arr) =>
      arr.findIndex((n) => n.title === notif.title && n.message === notif.message) === idx
  );

  // Auto-dismiss non-error toasts after 4 seconds
  useEffect(() => {
    const nonCritical = uniqueNotifications.filter((n) => n.level !== "error");
    if (nonCritical.length === 0) return;

    const timer = window.setTimeout(() => {
      const toDismiss = nonCritical[nonCritical.length - 1];
      if (toDismiss) onDismiss(toDismiss.id);
    }, 4000);

    return () => window.clearTimeout(timer);
  }, [uniqueNotifications, onDismiss]);

  if (uniqueNotifications.length === 0) return null;

  return (
    <div
      className="fixed bottom-5 right-5 flex flex-col-reverse gap-2 z-50 max-w-sm w-full pointer-events-none"
      role="region"
      aria-label="System Notifications"
    >
      {uniqueNotifications.slice(0, 3).map((notif) => (
        <div key={notif.id} className="pointer-events-auto">
          <ToastItem
            item={{
              id: notif.id,
              level: notif.level,
              title: notif.title,
              message: notif.message,
            }}
            onDismiss={onDismiss}
          />
        </div>
      ))}
    </div>
  );
};
