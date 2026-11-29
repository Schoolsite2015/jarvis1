import React, { useId } from "react";
import { AlertCircle, Minus, Plus } from "lucide-react";

export interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  helperText?: string;
  error?: string;
  leadingIcon?: React.ReactNode;
}

export const Input = React.forwardRef<HTMLInputElement, InputProps>(
  ({ label, helperText, error, leadingIcon, id, className = "", ...rest }, ref) => {
    const autoId = useId();
    const inputId = id || autoId;

    return (
      <div className="space-y-1.5">
        {label && (
          <label htmlFor={inputId} className="block text-[13px] font-medium text-text-2">
            {label}
          </label>
        )}
        <div
          className={`flex items-center h-10 rounded-[12px] bg-surface-3 border px-3 gap-2 transition-colors focus-within:border-line-strong ${
            error ? "border-danger" : "border-line"
          }`}
        >
          {leadingIcon && <span className="text-text-3 shrink-0 flex items-center">{leadingIcon}</span>}
          <input
            ref={ref}
            id={inputId}
            aria-invalid={error ? "true" : rest["aria-invalid"]}
            className={`w-full bg-transparent text-sm text-text placeholder:text-text-3 focus:outline-none disabled:opacity-50 ${className}`}
            {...rest}
          />
        </div>
        {error ? (
          <p role="alert" className="flex items-center gap-1.5 text-xs text-danger">
            <AlertCircle size={13} className="shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </p>
        ) : (
          helperText && <p className="text-xs text-text-3">{helperText}</p>
        )}
      </div>
    );
  }
);
Input.displayName = "Input";

export interface TextareaProps extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {
  label?: string;
  helperText?: string;
  error?: string;
}

export const Textarea = React.forwardRef<HTMLTextAreaElement, TextareaProps>(
  ({ label, helperText, error, id, className = "", ...rest }, ref) => {
    const autoId = useId();
    const areaId = id || autoId;

    return (
      <div className="space-y-1.5">
        {label && (
          <label htmlFor={areaId} className="block text-[13px] font-medium text-text-2">
            {label}
          </label>
        )}
        <textarea
          ref={ref}
          id={areaId}
          aria-invalid={error ? "true" : rest["aria-invalid"]}
          className={`w-full rounded-[12px] bg-surface-3 border px-3 py-2.5 text-sm text-text placeholder:text-text-3 focus:outline-none focus:border-line-strong disabled:opacity-50 ${
            error ? "border-danger" : "border-line"
          } ${className}`}
          {...rest}
        />
        {error ? (
          <p role="alert" className="flex items-center gap-1.5 text-xs text-danger">
            <AlertCircle size={13} className="shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </p>
        ) : (
          helperText && <p className="text-xs text-text-3">{helperText}</p>
        )}
      </div>
    );
  }
);
Textarea.displayName = "Textarea";

export interface NumberInputProps {
  label?: string;
  ariaLabel?: string;
  value: string;
  onChange: (next: string) => void;
  min?: number;
  max?: number;
  step?: number;
  disabled?: boolean;
  helperText?: string;
  presets?: { label: string; value: string }[];
  id?: string;
}

export const NumberInput: React.FC<NumberInputProps> = ({
  label,
  ariaLabel,
  value,
  onChange,
  min = 0,
  max = 9999,
  step = 1,
  disabled = false,
  helperText,
  presets,
  id,
}) => {
  const autoId = useId();
  const inputId = id || autoId;
  const num = Number(value);

  const nudge = (delta: number) => {
    const current = Number.isFinite(num) && value !== "" ? num : min;
    const next = Math.min(max, Math.max(min, current + delta));
    onChange(String(next));
  };

  return (
    <div className="space-y-1.5">
      {label && (
        <label htmlFor={inputId} className="block text-[13px] font-medium text-text-2">
          {label}
        </label>
      )}
      <div className="flex items-center gap-2">
        <div className="flex items-center h-10 rounded-[12px] bg-surface-3 border border-line px-1.5 flex-1">
          <button
            type="button"
            disabled={disabled || (Number.isFinite(num) && value !== "" && num <= min)}
            onClick={() => nudge(-step)}
            aria-label={`Decrease ${ariaLabel || label || "value"}`}
            className="h-7 w-7 rounded-lg flex items-center justify-center text-text-2 hover:bg-surface-2 hover:text-text disabled:opacity-40 cursor-pointer"
          >
            <Minus size={14} />
          </button>
          <input
            id={inputId}
            type="number"
            aria-label={ariaLabel || label}
            min={min}
            max={max}
            step={step}
            value={value}
            disabled={disabled}
            onChange={(e) => onChange(e.target.value)}
            className="w-full bg-transparent text-center font-mono text-sm text-text focus:outline-none [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
          />
          <button
            type="button"
            disabled={disabled || (Number.isFinite(num) && value !== "" && num >= max)}
            onClick={() => nudge(step)}
            aria-label={`Increase ${ariaLabel || label || "value"}`}
            className="h-7 w-7 rounded-lg flex items-center justify-center text-text-2 hover:bg-surface-2 hover:text-text disabled:opacity-40 cursor-pointer"
          >
            <Plus size={14} />
          </button>
        </div>
        {presets && presets.length > 0 && (
          <div className="flex items-center gap-1 shrink-0">
            {presets.map((p) => (
              <button
                key={p.value}
                type="button"
                disabled={disabled}
                onClick={() => onChange(p.value)}
                className={`h-8 px-2.5 rounded-full text-xs border transition-colors cursor-pointer ${
                  value === p.value
                    ? "bg-accent-soft border-line-strong text-text font-medium"
                    : "bg-surface-3 border-line text-text-2 hover:text-text"
                }`}
              >
                {p.label}
              </button>
            ))}
          </div>
        )}
      </div>
      {helperText && <p className="text-xs text-text-3">{helperText}</p>}
    </div>
  );
};
