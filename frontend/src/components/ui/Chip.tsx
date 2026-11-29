import React from "react";

export type ChipTone = "neutral" | "accent" | "warning" | "success" | "danger" | "sticker";

export interface ChipProps {
  children: React.ReactNode;
  icon?: React.ReactNode;
  tone?: ChipTone;
  title?: string;
  className?: string;
}

const CHIP_CLS: Record<ChipTone, string> = {
  neutral: "bg-surface-3 border-line text-text-2",
  accent: "bg-accent border-transparent text-accent-ink font-semibold",
  warning: "bg-warning-soft border-warning/30 text-warning",
  success: "bg-success-soft border-success/30 text-success",
  danger: "bg-danger-soft border-danger/30 text-danger",
  sticker: "bg-accent border-transparent text-accent-ink font-semibold -rotate-2 inline-flex shadow-sm",
};

export const Chip: React.FC<ChipProps> = ({
  children,
  icon,
  tone = "neutral",
  title,
  className = "",
}) => (
  <span
    title={title}
    className={`inline-flex items-center gap-1.5 whitespace-nowrap shrink-0 rounded-full border px-2.5 py-0.5 text-xs leading-5 ${CHIP_CLS[tone]} ${className}`}
  >
    {icon && <span className="shrink-0" aria-hidden="true">{icon}</span>}
    <span>{children}</span>
  </span>
);
