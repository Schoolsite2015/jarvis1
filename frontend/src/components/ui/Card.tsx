import React from "react";

export interface CardProps extends Omit<React.HTMLAttributes<HTMLElement>, "title"> {
  title?: React.ReactNode;
  subtitle?: React.ReactNode;
  action?: React.ReactNode;
  interactive?: boolean;
  as?: "section" | "div" | "article";
  padding?: "sm" | "md" | "lg";
}

const PAD_CLS = {
  sm: "p-4",
  md: "p-5",
  lg: "p-6",
};

export const Card: React.FC<CardProps> = ({
  title,
  subtitle,
  action,
  interactive = false,
  as = "section",
  padding = "md",
  className = "",
  children,
  ...rest
}) => {
  const Tag = as;
  return (
    <Tag
      className={`rounded-[20px] bg-surface-2 border border-line [box-shadow:var(--shadow-card)] ${PAD_CLS[padding]} ${
        interactive ? "transition-transform duration-[200ms] [transition-timing-function:var(--ease)] hover:-translate-y-0.5" : ""
      } ${className}`}
      {...rest}
    >
      {(title || subtitle || action) && (
        <div className="flex items-start justify-between gap-3 mb-4">
          <div className="min-w-0">
            {title && <h3 className="text-[18px] leading-[24px] font-semibold text-text">{title}</h3>}
            {subtitle && <p className="text-xs text-text-3 mt-0.5">{subtitle}</p>}
          </div>
          {action && <div className="shrink-0 flex items-center gap-2">{action}</div>}
        </div>
      )}
      {children}
    </Tag>
  );
};
