import React from "react";

export interface ListRowProps {
  children: React.ReactNode;
  actions?: React.ReactNode;
  selected?: boolean;
  onClick?: () => void;
  className?: string;
}

export const ListRow: React.FC<ListRowProps> = ({
  children,
  actions,
  selected = false,
  onClick,
  className = "",
}) => (
  <div
    onClick={onClick}
    className={`group flex items-center justify-between gap-3 min-h-[56px] px-4 py-2.5 rounded-[14px] border transition-colors ${
      onClick ? "cursor-pointer" : ""
    } ${
      selected
        ? "bg-accent-soft border-line-strong"
        : "bg-surface-2 border-line hover:bg-surface-3"
    } ${className}`}
  >
    <div className="flex-1 min-w-0">{children}</div>
    {actions && (
      <div
        onClick={(e) => e.stopPropagation()}
        className="flex items-center gap-1.5 shrink-0 opacity-75 group-hover:opacity-100 group-focus-within:opacity-100 transition-opacity"
      >
        {actions}
      </div>
    )}
  </div>
);
