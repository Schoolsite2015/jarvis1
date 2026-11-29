import React from "react";

export interface PageHeaderProps {
  title: string;
  subtitle?: string;
  chips?: React.ReactNode;
  actions?: React.ReactNode;
  tabs?: React.ReactNode;
  className?: string;
}

export const PageHeader: React.FC<PageHeaderProps> = ({
  title,
  subtitle,
  chips,
  actions,
  tabs,
  className = "",
}) => (
  <div
    className={`shrink-0 bg-bg border-b border-line px-6 pt-4 ${tabs ? "pb-2" : "pb-4"} ${className}`}
  >
    <div className="flex flex-wrap items-center justify-between gap-3 max-w-[1440px]">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2.5">
          <h1 className="font-display text-[24px] leading-7 font-bold text-text m-0">
            {title}
          </h1>
          {chips && <div className="flex flex-wrap items-center gap-1.5">{chips}</div>}
        </div>
        {subtitle && (
          <p className="text-[13px] leading-5 text-text-2 mt-0.5 truncate">{subtitle}</p>
        )}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2 shrink-0">{actions}</div>}
    </div>
    {tabs && <div className="mt-3 max-w-[1440px]">{tabs}</div>}
  </div>
);
