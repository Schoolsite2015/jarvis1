import React, { useId } from "react";
import { Check } from "lucide-react";

export interface CheckboxProps {
  checked: boolean;
  onChange: (checked: boolean) => void;
  label?: React.ReactNode;
  ariaLabel?: string;
  disabled?: boolean;
  id?: string;
  className?: string;
}

export const Checkbox: React.FC<CheckboxProps> = ({
  checked,
  onChange,
  label,
  ariaLabel,
  disabled = false,
  id,
  className = "",
}) => {
  const autoId = useId();
  const boxId = id || autoId;
  return (
    <label
      htmlFor={boxId}
      className={`inline-flex items-start gap-2.5 select-none ${
        disabled ? "opacity-45 cursor-not-allowed" : "cursor-pointer"
      } ${className}`}
    >
      <span className="relative inline-flex items-center justify-center shrink-0 mt-0.5">
        <input
          id={boxId}
          type="checkbox"
          aria-label={ariaLabel}
          checked={checked}
          disabled={disabled}
          onChange={(e) => onChange(e.target.checked)}
          className="peer sr-only"
        />
        <span
          aria-hidden="true"
          className={`h-5 w-5 rounded-[6px] border flex items-center justify-center transition-colors peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-[var(--focus)] peer-focus-visible:outline-offset-2 ${
            checked
              ? "bg-[var(--btn-primary-bg)] border-transparent text-[var(--btn-primary-ink)]"
              : "bg-surface-3 border-line-strong text-transparent hover:border-text-2"
          }`}
        >
          <Check size={14} strokeWidth={2.4} />
        </span>
      </span>
      {label && <span className="text-[13px] leading-5 text-text">{label}</span>}
    </label>
  );
};

export interface ConsentCardProps {
  checked: boolean;
  onChange: (checked: boolean) => void;
  label: React.ReactNode;
  helperText?: React.ReactNode;
  ariaLabel?: string;
  disabled?: boolean;
  tone?: "neutral" | "warning";
}

export const ConsentCard: React.FC<ConsentCardProps> = ({
  checked,
  onChange,
  label,
  helperText,
  ariaLabel,
  disabled = false,
  tone = "neutral",
}) => {
  const id = useId();
  return (
    <label
      htmlFor={id}
      className={`flex items-start gap-3 rounded-[14px] border p-3.5 transition-colors select-none ${
        disabled ? "opacity-45 cursor-not-allowed" : "cursor-pointer"
      } ${
        checked
          ? "bg-accent-soft border-line-strong"
          : tone === "warning"
          ? "bg-warning-soft border-warning/30 hover:border-warning/50"
          : "bg-surface-3 border-line hover:border-line-strong"
      }`}
    >
      <span className="relative inline-flex items-center justify-center shrink-0 mt-0.5">
        <input
          id={id}
          type="checkbox"
          aria-label={ariaLabel}
          checked={checked}
          disabled={disabled}
          onChange={(e) => onChange(e.target.checked)}
          className="peer sr-only"
        />
        <span
          aria-hidden="true"
          className={`h-5 w-5 rounded-[6px] border flex items-center justify-center transition-colors peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-[var(--focus)] peer-focus-visible:outline-offset-2 ${
            checked
              ? "bg-[var(--btn-primary-bg)] border-transparent text-[var(--btn-primary-ink)]"
              : "bg-surface-2 border-line-strong text-transparent"
          }`}
        >
          <Check size={14} strokeWidth={2.4} />
        </span>
      </span>
      <div className="space-y-1 text-[13px] leading-5 text-text min-w-0">
        <div>{label}</div>
        {helperText && <p className="text-xs text-text-3">{helperText}</p>}
      </div>
    </label>
  );
};

export interface SwitchProps {
  checked: boolean;
  onChange: (checked: boolean) => void;
  ariaLabel: string;
  disabled?: boolean;
}

export const Switch: React.FC<SwitchProps> = ({
  checked,
  onChange,
  ariaLabel,
  disabled = false,
}) => (
  <button
    type="button"
    role="switch"
    aria-checked={checked}
    aria-label={ariaLabel}
    disabled={disabled}
    onClick={() => onChange(!checked)}
    className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded-full border transition-colors cursor-pointer disabled:opacity-45 disabled:pointer-events-none ${
      checked
        ? "bg-[var(--btn-primary-bg)] border-transparent"
        : "bg-surface-3 border-line-strong"
    }`}
  >
    <span
      className={`inline-block h-4 w-4 rounded-full transition-transform duration-150 ${
        checked
          ? "translate-x-6 bg-[var(--btn-primary-ink)]"
          : "translate-x-1 bg-text-2"
      }`}
    />
  </button>
);
