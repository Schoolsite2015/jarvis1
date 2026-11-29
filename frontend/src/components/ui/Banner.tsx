import React from "react";
import { AlertCircle, AlertTriangle, CheckCircle2, Info, type LucideIcon } from "lucide-react";

export type BannerTone = "neutral" | "warning" | "danger" | "success";

export interface BannerProps {
  tone?: BannerTone;
  title?: string;
  children: React.ReactNode;
  action?: React.ReactNode;
  role?: "alert" | "status" | "region";
  className?: string;
}

const TONE_CLS: Record<BannerTone, { wrap: string; iconCls: string; Icon: LucideIcon }> = {
  neutral: {
    wrap: "bg-surface-2 border-line-strong text-text-2",
    iconCls: "text-text-2",
    Icon: Info,
  },
  warning: {
    wrap: "bg-warning-soft border-warning/30 text-text",
    iconCls: "text-warning",
    Icon: AlertTriangle,
  },
  danger: {
    wrap: "bg-danger-soft border-danger/35 text-text",
    iconCls: "text-danger",
    Icon: AlertCircle,
  },
  success: {
    wrap: "bg-success-soft border-success/30 text-text",
    iconCls: "text-success",
    Icon: CheckCircle2,
  },
};

export const Banner: React.FC<BannerProps> = ({
  tone = "neutral",
  title,
  children,
  action,
  role,
  className = "",
}) => {
  const { wrap, iconCls, Icon } = TONE_CLS[tone];
  const computedRole = role ?? (tone === "danger" ? "alert" : "status");

  return (
    <div
      role={computedRole}
      className={`rounded-[14px] border px-4 py-3 flex items-start gap-3 text-[13px] leading-5 ${wrap} ${className}`}
    >
      <Icon size={18} className={`${iconCls} shrink-0 mt-0.5`} aria-hidden="true" />
      <div className="flex-1 min-w-0 space-y-0.5">
        {title && <p className="font-semibold text-text">{title}</p>}
        <div className="text-text-2">{children}</div>
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
};
