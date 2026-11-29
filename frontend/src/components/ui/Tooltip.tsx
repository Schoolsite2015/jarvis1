import React, { useEffect, useRef, useState } from "react";

export interface TooltipProps {
  content: React.ReactNode;
  children: React.ReactElement;
  delayMs?: number;
}

export const Tooltip: React.FC<TooltipProps> = ({ content, children, delayMs = 400 }) => {
  const [visible, setVisible] = useState(false);
  const timerRef = useRef<number | null>(null);

  const scheduleShow = () => {
    if (timerRef.current) window.clearTimeout(timerRef.current);
    timerRef.current = window.setTimeout(() => setVisible(true), delayMs);
  };

  const hide = () => {
    if (timerRef.current) window.clearTimeout(timerRef.current);
    setVisible(false);
  };

  useEffect(() => () => {
    if (timerRef.current) window.clearTimeout(timerRef.current);
  }, []);

  return (
    <span
      className="relative inline-flex"
      onMouseEnter={scheduleShow}
      onMouseLeave={hide}
      onFocus={scheduleShow}
      onBlur={hide}
    >
      {children}
      {visible && content && (
        <span
          role="tooltip"
          className="pointer-events-none absolute left-1/2 -translate-x-1/2 top-full mt-2 z-50 w-max max-w-[260px] rounded-[10px] bg-surface-3 border border-line-strong px-2.5 py-1.5 text-xs text-text [box-shadow:var(--shadow-pop)]"
        >
          {content}
        </span>
      )}
    </span>
  );
};
