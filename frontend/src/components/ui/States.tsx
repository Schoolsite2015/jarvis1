import React, { useState } from "react";
import { AlertCircle, ChevronDown, RotateCcw } from "lucide-react";
import { Button } from "./Button";

export interface EmptyStateProps {
  icon: React.ReactNode;
  title: string;
  help: string;
  action?: React.ReactNode;
  className?: string;
}

export const EmptyState: React.FC<EmptyStateProps> = ({
  icon,
  title,
  help,
  action,
  className = "",
}) => (
  <div
    className={`rounded-[20px] bg-surface-1 border border-line px-6 py-10 flex flex-col items-center justify-center text-center gap-2.5 ${className}`}
  >
    <div className="h-11 w-11 rounded-[14px] bg-surface-3 border border-line flex items-center justify-center text-text-2">
      {icon}
    </div>
    <p className="text-sm font-semibold text-text">{title}</p>
    <p className="text-[13px] text-text-3 max-w-sm">{help}</p>
    {action && <div className="pt-2">{action}</div>}
  </div>
);

export const LoadingSkeleton: React.FC<{ rows?: number; className?: string }> = ({
  rows = 3,
  className = "",
}) => (
  <div className={`space-y-3 ${className}`} aria-busy="true" aria-label="Loading">
    {Array.from({ length: rows }).map((_, idx) => (
      <div
        key={idx}
        className="h-14 rounded-[14px] bg-surface-2 border border-line px-4 flex items-center justify-between gap-4"
      >
        <div className="space-y-2 flex-1">
          <div className="h-3.5 w-1/3 rounded-full bg-surface-3" />
          <div className="h-2.5 w-1/2 rounded-full bg-surface-3 opacity-70" />
        </div>
        <div className="h-6 w-20 rounded-full bg-surface-3" />
      </div>
    ))}
  </div>
);

export interface ErrorBannerProps {
  message: string;
  details?: string;
  onRetry?: () => void;
  className?: string;
}

export const ErrorBanner: React.FC<ErrorBannerProps> = ({
  message,
  details,
  onRetry,
  className = "",
}) => {
  const [showDetails, setShowDetails] = useState(false);

  return (
    <div
      role="alert"
      className={`rounded-[14px] bg-danger-soft border border-danger/35 p-4 space-y-2 text-[13px] ${className}`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-start gap-2.5 text-text">
          <AlertCircle size={18} className="text-danger shrink-0 mt-0.5" aria-hidden="true" />
          <span>{message}</span>
        </div>
        {onRetry && (
          <Button variant="secondary" size="sm" onClick={onRetry}>
            <RotateCcw size={14} />
            <span>Retry</span>
          </Button>
        )}
      </div>
      {details && (
        <div>
          <button
            type="button"
            onClick={() => setShowDetails((v) => !v)}
            className="inline-flex items-center gap-1 text-xs text-text-2 hover:text-text cursor-pointer"
          >
            <ChevronDown
              size={14}
              className={`transition-transform ${showDetails ? "rotate-180" : ""}`}
            />
            <span>Technical details</span>
          </button>
          {showDetails && (
            <pre className="mt-2 rounded-[10px] bg-surface-1 border border-line p-2.5 font-mono text-xs text-text-2 whitespace-pre-wrap break-all">
              {details}
            </pre>
          )}
        </div>
      )}
    </div>
  );
};
