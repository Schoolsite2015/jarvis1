import React from "react";

export interface KeycapProps {
  children: React.ReactNode;
  className?: string;
}

export const Keycap: React.FC<KeycapProps> = ({ children, className = "" }) => (
  <kbd
    className={`inline-flex items-center justify-center rounded-[6px] border border-line-strong bg-surface-3 px-1.5 py-0.5 font-mono text-xs leading-none text-text-2 ${className}`}
  >
    {children}
  </kbd>
);
