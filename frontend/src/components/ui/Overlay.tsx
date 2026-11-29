import React, { useEffect, useRef } from "react";
import { X } from "lucide-react";
import { Button } from "./Button";

function getFocusable(container: HTMLElement): HTMLElement[] {
  return Array.from(
    container.querySelectorAll<HTMLElement>(
      'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
    )
  ).filter((el) => !el.hasAttribute("aria-hidden"));
}

function useDialogFocusTrap(
  open: boolean,
  onClose: () => void,
  initialFocusRef?: React.RefObject<HTMLElement | null>
) {
  const panelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const previousFocus = document.activeElement as HTMLElement | null;
    const frame = window.requestAnimationFrame(() => {
      if (initialFocusRef?.current) {
        initialFocusRef.current.focus();
      } else if (panelRef.current) {
        const focusables = getFocusable(panelRef.current);
        (focusables[0] || panelRef.current).focus();
      }
    });

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
        return;
      }
      if (e.key === "Tab" && panelRef.current) {
        const focusables = getFocusable(panelRef.current);
        if (!focusables.length) return;
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };

    document.addEventListener("keydown", onKeyDown);
    return () => {
      window.cancelAnimationFrame(frame);
      document.removeEventListener("keydown", onKeyDown);
      previousFocus?.focus?.();
    };
  }, [open, onClose, initialFocusRef]);

  return panelRef;
}

export interface ModalProps {
  open: boolean;
  onClose: () => void;
  title: React.ReactNode;
  subtitle?: React.ReactNode;
  size?: "sm" | "md";
  ariaLabel?: string;
  initialFocusRef?: React.RefObject<HTMLElement | null>;
  children: React.ReactNode;
}

export const Modal: React.FC<ModalProps> = ({
  open,
  onClose,
  title,
  subtitle,
  size = "sm",
  ariaLabel,
  initialFocusRef,
  children,
}) => {
  const panelRef = useDialogFocusTrap(open, onClose, initialFocusRef);
  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[var(--scrim)]"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-label={ariaLabel || (typeof title === "string" ? title : "Dialog")}
        tabIndex={-1}
        className={`w-full ${
          size === "md" ? "max-w-[640px]" : "max-w-[480px]"
        } rounded-[24px] bg-surface-2 border border-line-strong [box-shadow:var(--shadow-pop)] p-6 space-y-4 max-h-[88vh] overflow-y-auto transition-[transform,opacity] duration-[200ms] [transition-timing-function:var(--ease)]`}
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="text-[18px] leading-6 font-semibold text-text">{title}</h2>
            {subtitle && <p className="text-xs text-text-3 mt-1">{subtitle}</p>}
          </div>
          <Button variant="ghost" size="sm" iconOnly onClick={onClose} aria-label="Close dialog">
            <X size={16} />
          </Button>
        </div>
        {children}
      </div>
    </div>
  );
};

export interface DrawerProps {
  open: boolean;
  onClose: () => void;
  title: React.ReactNode;
  subtitle?: React.ReactNode;
  width?: "sm" | "md";
  ariaLabel?: string;
  children: React.ReactNode;
}

export const Drawer: React.FC<DrawerProps> = ({
  open,
  onClose,
  title,
  subtitle,
  width = "sm",
  ariaLabel,
  children,
}) => {
  const panelRef = useDialogFocusTrap(open, onClose);
  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-[var(--scrim)]"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-label={ariaLabel || (typeof title === "string" ? title : "Details")}
        tabIndex={-1}
        className={`h-full w-full ${
          width === "md" ? "max-w-[560px]" : "max-w-[420px]"
        } bg-surface-1 border-l border-line-strong [box-shadow:var(--shadow-pop)] flex flex-col`}
      >
        <div className="flex items-start justify-between gap-3 px-6 py-5 border-b border-line">
          <div>
            <h2 className="text-[18px] leading-6 font-semibold text-text">{title}</h2>
            {subtitle && <p className="text-xs text-text-3 mt-1">{subtitle}</p>}
          </div>
          <Button variant="ghost" size="sm" iconOnly onClick={onClose} aria-label="Close panel">
            <X size={16} />
          </Button>
        </div>
        <div className="flex-1 overflow-y-auto p-6 space-y-4">{children}</div>
      </div>
    </div>
  );
};

export interface ConfirmDialogProps {
  open: boolean;
  onCancel: () => void;
  onConfirm: () => void;
  title: string;
  description: React.ReactNode;
  targetName?: string;
  confirmLabel: string;
  cancelLabel?: string;
  destructive?: boolean;
  busy?: boolean;
}

export const ConfirmDialog: React.FC<ConfirmDialogProps> = ({
  open,
  onCancel,
  onConfirm,
  title,
  description,
  targetName,
  confirmLabel,
  cancelLabel = "Cancel",
  destructive = true,
  busy = false,
}) => {
  const cancelRef = useRef<HTMLButtonElement>(null);

  return (
    <Modal open={open} onClose={onCancel} title={title} size="sm" initialFocusRef={cancelRef}>
      <div className="space-y-3 text-sm text-text-2">
        <div>{description}</div>
        {targetName && (
          <div className="rounded-[12px] bg-surface-3 border border-line px-3 py-2 font-mono text-xs text-text">
            {targetName}
          </div>
        )}
      </div>
      <div className="flex items-center justify-end gap-2 pt-2">
        <Button ref={cancelRef} variant="secondary" size="md" onClick={onCancel} disabled={busy}>
          {cancelLabel}
        </Button>
        <Button
          variant={destructive ? "dangerSolid" : "primary"}
          size="md"
          onClick={onConfirm}
          disabled={busy}
        >
          {confirmLabel}
        </Button>
      </div>
    </Modal>
  );
};
