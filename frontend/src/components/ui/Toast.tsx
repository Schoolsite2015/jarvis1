import React from "react";
import { AlertCircle, AlertTriangle, CheckCircle2, Info, X } from "lucide-react";

export interface ToastItemData {
  id: string;
  level: "info" | "success" | "warning" | "error";
  title: string;
  message: string;
  actionLabel?: string;
  onAction?: () => void;
}

const LEVEL_STYLES = {
  info: { border: "border-line-strong", Icon: Info, iconCls: "text-text-2" },
  success: { border: "border-success/40", Icon: CheckCircle2, iconCls: "text-success" },
  warning: { border: "border-warning/40", Icon: AlertTriangle, iconCls: "text-warning" },
  error: { border: "border-danger/45", Icon: AlertCircle, iconCls: "text-danger" },
};

export const ToastItem: React.FC<{ item: ToastItemData; onDismiss: (id: string) => void }> = ({
  item,
  onDismiss,
}) => {
  const style = LEVEL_STYLES[item.level];
  const Icon = style.Icon;
  const isError = item.level === "error";

  return (
    <div
      role={isError ? "alert" : "status"}
      aria-live={isError ? "assertive" : "polite"}
      className={`rounded-[16px] bg-surface-2 border ${style.border} px-4 py-3 [box-shadow:var(--shadow-pop)] flex items-start gap-3 transition-[transform,opacity] duration-[200ms] [transition-timing-function:var(--ease)]`}
    >
      <Icon size={17} className={`${style.iconCls} shrink-0 mt-0.5`} aria-hidden="true" />
      <div className="flex-1 min-w-0">
        <p className="text-[13px] font-semibold text-text leading-5">{item.title}</p>
        <p className="text-xs text-text-2 mt-0.5 break-words">{item.message}</p>
        {item.actionLabel && item.onAction && (
          <button
            type="button"
            onClick={item.onAction}
            className="mt-1.5 text-xs font-medium text-text underline underline-offset-2 cursor-pointer"
          >
            {item.actionLabel}
          </button>
        )}
      </div>
      <button
        type="button"
        onClick={() => onDismiss(item.id)}
        aria-label="Dismiss notification"
        className="h-6 w-6 rounded-full flex items-center justify-center text-text-3 hover:text-text hover:bg-surface-3 cursor-pointer shrink-0"
      >
        <X size={14} />
      </button>
    </div>
  );
};
