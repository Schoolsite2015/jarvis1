import React from "react";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger" | "dangerSolid";
export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  iconOnly?: boolean;
  disabledReason?: string;
}

const SIZE_CLASSES: Record<ButtonSize, { normal: string; icon: string }> = {
  sm: { normal: "h-8 px-3 text-[13px] gap-1.5", icon: "h-8 w-8 p-0 justify-center" },
  md: { normal: "h-9 px-4 text-[13px] gap-2", icon: "h-9 w-9 p-0 justify-center" },
  lg: { normal: "h-11 px-5 text-sm gap-2", icon: "h-11 w-11 p-0 justify-center" },
};

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    "bg-[var(--btn-primary-bg)] text-[var(--btn-primary-ink)] border border-transparent font-semibold hover:brightness-95",
  secondary:
    "bg-surface-3 text-text border border-line-strong font-medium hover:bg-surface-2",
  ghost:
    "bg-transparent text-text-2 border border-transparent font-medium hover:bg-surface-3 hover:text-text",
  danger:
    "bg-transparent text-danger border border-line-strong font-medium hover:bg-danger-soft hover:border-danger/40",
  dangerSolid:
    "bg-danger text-white border border-transparent font-semibold hover:brightness-95",
};

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  (
    {
      variant = "secondary",
      size = "md",
      iconOnly = false,
      disabledReason,
      disabled,
      className = "",
      type = "button",
      title,
      children,
      ...rest
    },
    ref
  ) => {
    const sizeCls = iconOnly ? SIZE_CLASSES[size].icon : SIZE_CLASSES[size].normal;
    const effectiveTitle = disabled && disabledReason ? disabledReason : title;

    return (
      <button
        ref={ref}
        type={type}
        disabled={disabled}
        title={effectiveTitle}
        className={`inline-flex items-center justify-center rounded-full whitespace-nowrap transition-[transform,background-color,border-color,color,opacity] duration-[120ms] [transition-timing-function:var(--ease)] active:scale-[0.98] disabled:opacity-45 disabled:pointer-events-none cursor-pointer ${sizeCls} ${VARIANT_CLASSES[variant]} ${className}`}
        {...rest}
      >
        {children}
      </button>
    );
  }
);

Button.displayName = "Button";
