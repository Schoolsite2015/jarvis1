import React from "react";

export interface TabItem<T extends string = string> {
  id: T;
  label: string;
  icon?: React.ReactNode;
  badge?: number | string;
}

export interface TabsProps<T extends string = string> {
  items: TabItem<T>[];
  activeId: T;
  onChange: (id: T) => void;
  variant?: "auto" | "segmented" | "underline";
  ariaLabel?: string;
  className?: string;
}

export function Tabs<T extends string = string>({
  items,
  activeId,
  onChange,
  variant = "auto",
  ariaLabel = "Section tabs",
  className = "",
}: TabsProps<T>) {
  const mode = variant === "auto" ? (items.length <= 4 ? "segmented" : "underline") : variant;

  if (mode === "segmented") {
    return (
      <div
        role="tablist"
        aria-label={ariaLabel}
        className={`inline-flex flex-wrap items-center gap-1 rounded-full bg-surface-1 border border-line p-1 ${className}`}
      >
        {items.map((item) => {
          const active = item.id === activeId;
          return (
            <button
              key={item.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => onChange(item.id)}
              className={`inline-flex items-center gap-1.5 h-8 px-3.5 rounded-full text-[13px] font-medium transition-colors cursor-pointer ${
                active
                  ? "bg-surface-3 text-text border border-line-strong"
                  : "text-text-2 hover:text-text border border-transparent"
              }`}
            >
              {item.icon && <span className="shrink-0">{item.icon}</span>}
              <span>{item.label}</span>
              {item.badge !== undefined && Number(item.badge) > 0 && (
                <span className="px-1.5 py-0.5 rounded-full bg-danger text-white text-[12px] leading-none font-semibold">
                  {item.badge}
                </span>
              )}
            </button>
          );
        })}
      </div>
    );
  }

  return (
    <div className={`relative ${className}`}>
      <div
        role="tablist"
        aria-label={ariaLabel}
        style={{ WebkitMaskImage: "linear-gradient(to right, black 95%, transparent 100%)", maskImage: "linear-gradient(to right, black 95%, transparent 100%)" }}
        className="flex items-center gap-1 overflow-x-auto no-scrollbar border-b border-line pr-6"
      >
        {items.map((item) => {
          const active = item.id === activeId;
          return (
            <button
              key={item.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => onChange(item.id)}
              className={`relative inline-flex items-center gap-1.5 px-3 py-2.5 text-[13px] font-medium whitespace-nowrap shrink-0 transition-colors cursor-pointer ${
                active ? "text-text" : "text-text-2 hover:text-text"
              }`}
            >
              {item.icon && <span className="shrink-0">{item.icon}</span>}
              <span>{item.label}</span>
              {item.badge !== undefined && Number(item.badge) > 0 && (
                <span className="px-1.5 py-0.5 rounded-full bg-danger text-white text-[12px] leading-none font-semibold">
                  {item.badge}
                </span>
              )}
              {active && (
                <span
                  aria-hidden="true"
                  className="absolute bottom-0 left-2 right-2 h-0.5 rounded-full bg-accent"
                />
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
}
