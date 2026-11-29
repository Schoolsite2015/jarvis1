import React, { useEffect, useId, useMemo, useRef, useState } from "react";
import { Check, ChevronDown } from "lucide-react";

export interface SelectOption {
  value: string;
  label: string;
  disabled?: boolean;
}

export interface SelectProps {
  label?: string;
  ariaLabel?: string;
  value: string;
  options: SelectOption[];
  onChange: (value: string) => void;
  placeholder?: string;
  disabled?: boolean;
  helperText?: string;
  id?: string;
  className?: string;
}

export const Select: React.FC<SelectProps> = ({
  label,
  ariaLabel,
  value,
  options,
  onChange,
  placeholder = "Select an option",
  disabled = false,
  helperText,
  id,
  className = "",
}) => {
  const autoId = useId();
  const triggerId = id || autoId;
  const listboxId = `${triggerId}-listbox`;
  const [open, setOpen] = useState(false);
  const [highlightIndex, setHighlightIndex] = useState<number>(-1);
  const [typeQuery, setTypeQuery] = useState("");
  const containerRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);

  const selectedOption = useMemo(
    () => options.find((o) => o.value === value),
    [options, value]
  );

  useEffect(() => {
    if (!open) return;
    const onOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onOutside);
    return () => document.removeEventListener("mousedown", onOutside);
  }, [open]);

  useEffect(() => {
    if (!typeQuery) return;
    const timer = window.setTimeout(() => setTypeQuery(""), 700);
    return () => window.clearTimeout(timer);
  }, [typeQuery]);

  const enabledIndices = useMemo(
    () => options.map((opt, idx) => (!opt.disabled ? idx : -1)).filter((i) => i >= 0),
    [options]
  );

  const openMenu = () => {
    if (disabled) return;
    const currentIdx = options.findIndex((o) => o.value === value && !o.disabled);
    setHighlightIndex(currentIdx >= 0 ? currentIdx : (enabledIndices[0] ?? -1));
    setOpen(true);
  };

  const choose = (opt: SelectOption) => {
    if (opt.disabled) return;
    onChange(opt.value);
    setOpen(false);
    triggerRef.current?.focus();
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (disabled) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!open) {
        openMenu();
        return;
      }
      if (!enabledIndices.length) return;
      const pos = enabledIndices.indexOf(highlightIndex);
      const nextPos =
        e.key === "ArrowDown"
          ? (pos + 1) % enabledIndices.length
          : (pos - 1 + enabledIndices.length) % enabledIndices.length;
      setHighlightIndex(enabledIndices[nextPos]);
    } else if (e.key === "Home" && open && enabledIndices.length) {
      e.preventDefault();
      setHighlightIndex(enabledIndices[0]);
    } else if (e.key === "End" && open && enabledIndices.length) {
      e.preventDefault();
      setHighlightIndex(enabledIndices[enabledIndices.length - 1]);
    } else if (e.key === "Escape" && open) {
      e.preventDefault();
      setOpen(false);
      triggerRef.current?.focus();
    } else if ((e.key === "Enter" || e.key === " ") && open) {
      e.preventDefault();
      const target = options[highlightIndex];
      if (target && !target.disabled) choose(target);
      else setOpen(false);
    } else if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) {
      const nextQuery = typeQuery + e.key.toLowerCase();
      setTypeQuery(nextQuery);
      const foundIdx = options.findIndex(
        (o) => !o.disabled && o.label.toLowerCase().startsWith(nextQuery)
      );
      if (foundIdx >= 0) {
        if (!open) onChange(options[foundIdx].value);
        setHighlightIndex(foundIdx);
      }
    }
  };

  const accessibleName = ariaLabel || label;

  return (
    <div ref={containerRef} className={`relative space-y-1.5 ${className}`}>
      {label && (
        <label htmlFor={triggerId} className="block text-[13px] font-medium text-text-2">
          {label}
        </label>
      )}
      <button
        ref={triggerRef}
        id={triggerId}
        type="button"
        role="combobox"
        aria-label={accessibleName}
        aria-expanded={open}
        aria-haspopup="listbox"
        aria-controls={listboxId}
        disabled={disabled}
        onClick={() => (open ? setOpen(false) : openMenu())}
        onKeyDown={handleKeyDown}
        className="w-full h-10 rounded-[12px] bg-surface-3 border border-line hover:border-line-strong px-3 flex items-center justify-between gap-2 text-sm text-text transition-colors cursor-pointer disabled:opacity-45 disabled:pointer-events-none"
      >
        <span className={`truncate ${selectedOption ? "text-text" : "text-text-3"}`}>
          {selectedOption ? selectedOption.label : placeholder}
        </span>
        <ChevronDown
          size={16}
          className={`text-text-3 shrink-0 transition-transform duration-150 ${open ? "rotate-180" : ""}`}
          aria-hidden="true"
        />
      </button>

      {open && (
        <ul
          id={listboxId}
          role="listbox"
          aria-label={accessibleName}
          tabIndex={-1}
          onKeyDown={handleKeyDown}
          className="absolute z-50 mt-1 w-full max-h-60 overflow-y-auto rounded-[14px] bg-surface-3 border border-line-strong p-1.5 [box-shadow:var(--shadow-pop)] space-y-0.5"
        >
          {options.map((opt, idx) => {
            const isSelected = opt.value === value;
            const isHighlighted = idx === highlightIndex;
            return (
              <li
                key={`${opt.value}-${idx}`}
                role="option"
                aria-selected={isSelected}
                aria-disabled={opt.disabled || undefined}
                onMouseEnter={() => !opt.disabled && setHighlightIndex(idx)}
                onClick={() => choose(opt)}
                className={`flex items-center justify-between gap-2 rounded-[10px] px-2.5 py-2 text-[13px] transition-colors ${
                  opt.disabled
                    ? "opacity-45 cursor-not-allowed text-text-3"
                    : "cursor-pointer"
                } ${
                  isSelected
                    ? "bg-accent-soft text-text font-medium"
                    : isHighlighted
                    ? "bg-surface-2 text-text"
                    : "text-text-2 hover:bg-surface-2 hover:text-text"
                }`}
              >
                <span className="truncate">{opt.label}</span>
                {isSelected && <Check size={14} className="text-text shrink-0" aria-hidden="true" />}
              </li>
            );
          })}
        </ul>
      )}
      {helperText && <p className="text-xs text-text-3">{helperText}</p>}
    </div>
  );
};
