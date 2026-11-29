import React from "react";
import { AlertCircle, CheckCircle2, Circle, Loader2, WifiOff } from "lucide-react";

export type PillStatus = "online" | "working" | "offline" | "error" | "warning" | "neutral";

export interface StatusPillProps {
  status: PillStatus;
  label: string;
  title?: string;
  onClick?: () => void;
  compact?: boolean;
  responsiveLabel?: boolean;
  className?: string;
}

const STATUS_STYLE: Record<PillStatus, { dot: string; text: string; bg: string }> = {
  online: { dot: "bg-success", text: "text-text-2", bg: "bg-surface-2" },
  working: { dot: "bg-accent", text: "text-text", bg: "bg-surface-2" },
  offline: { dot: "bg-text-3", text: "text-text-3", bg: "bg-surface-2" },
  error: { dot: "bg-danger", text: "text-danger", bg: "bg-danger-soft" },
  warning: { dot: "bg-warning", text: "text-warning", bg: "bg-warning-soft" },
  neutral: { dot: "bg-text-3", text: "text-text-2", bg: "bg-surface-2" },
};

export function statusIcon(status: PillStatus): React.ReactNode {
  switch (status) {
    case "online":
      return <CheckCircle2 size={12} className="text-success shrink-0" aria-hidden="true" />;
    case "working":
      return <Loader2 size={12} className="text-text animate-spin shrink-0" aria-hidden="true" />;
    case "error":
      return <AlertCircle size={12} className="text-danger shrink-0" aria-hidden="true" />;
    case "offline":
      return <WifiOff size={12} className="text-text-3 shrink-0" aria-hidden="true" />;
    default:
      return <Circle size={10} className="text-text-3 shrink-0" aria-hidden="true" />;
  }
}

export const StatusPill: React.FC<StatusPillProps> = ({
  status,
  label,
  title,
  onClick,
  compact = false,
  responsiveLabel = false,
  className = "",
}) => {
  const s = STATUS_STYLE[status];
  const baseCls = `inline-flex items-center h-6 rounded-full border border-line px-2.5 gap-1.5 text-xs font-medium select-none transition-colors ${s.bg} ${s.text} ${className}`;
  const inner = (
    <>
      <span
        aria-hidden="true"
        className={`h-2 w-2 rounded-full shrink-0 ${s.dot} ${status === "working" ? "animate-pulse" : ""}`}
      />
      {compact ? (
        <span className="sr-only">{label}</span>
      ) : (
        <span className={`truncate max-w-[200px] ${responsiveLabel ? "hidden min-[1180px]:inline" : ""}`}>
          {label}
        </span>
      )}
    </>
  );

  if (onClick) {
    return (
      <button
        type="button"
        onClick={onClick}
        title={title || label}
        aria-label={label}
        className={`${baseCls} hover:bg-surface-3 cursor-pointer`}
      >
        {inner}
      </button>
    );
  }

  return (
    <span title={title || label} className={baseCls}>
      {inner}
    </span>
  );
};
