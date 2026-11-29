import React, { useEffect, useRef, useState } from "react";
import { OctagonX, ShieldAlert } from "lucide-react";
import { Button, Keycap, Modal } from "./ui";
import { COPY } from "../copy";

export const KILL_SWITCH_SHORTCUT = "Ctrl+Shift+K";

interface KillSwitchProps {
  active: boolean;
  onToggle: (forced?: boolean) => void;
}

export const KillSwitch: React.FC<KillSwitchProps> = ({ active, onToggle }) => {
  const [showModal, setShowModal] = useState(false);
  const cancelRef = useRef<HTMLButtonElement>(null);

  // Global shortcut: Ctrl+Shift+K (kept separate from Ctrl+K)
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.ctrlKey && e.shiftKey && (e.key === "K" || e.key === "k")) {
        e.preventDefault();
        setShowModal(true);
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, []);

  const handleConfirmHalt = () => {
    setShowModal(false);
    onToggle();
  };

  return (
    <>
      <button
        type="button"
        onClick={() => {
          if (active) {
            onToggle();
          } else {
            setShowModal(true);
          }
        }}
        className={`h-9 px-3.5 rounded-full border text-[13px] font-semibold transition-colors inline-flex items-center gap-2 shrink-0 cursor-pointer active:scale-[0.98] ${
          active
            ? "border-danger bg-danger text-white"
            : "border-danger/35 bg-danger-soft text-danger hover:bg-danger hover:text-white"
        }`}
        title={`Emergency ${COPY.security.killSwitchLabel} (${KILL_SWITCH_SHORTCUT})`}
        aria-pressed={active}
        aria-label="Global Kill Switch"
      >
        {active ? (
          <>
            <ShieldAlert size={16} strokeWidth={1.9} aria-hidden="true" />
            <span>Halted · Resume</span>
          </>
        ) : (
          <>
            <OctagonX size={16} strokeWidth={1.9} aria-hidden="true" />
            <span>{COPY.security.killSwitchLabel}</span>
            <Keycap className="hidden lg:inline-flex border-danger/30 bg-surface-1/80 text-current">
              {KILL_SWITCH_SHORTCUT}
            </Keycap>
          </>
        )}
      </button>

      <Modal
        open={showModal}
        onClose={() => setShowModal(false)}
        title="Confirm emergency kill switch"
        subtitle="Immediate safety halt across all local tools and audio"
        size="sm"
        initialFocusRef={cancelRef}
      >
        <p className="text-sm text-text-2 leading-6">
          Activating the kill switch immediately stops active background AI inference, cancels queued operator tasks and voice capture, and closes controlled browser tasks.
        </p>
        <div className="flex items-center justify-end gap-2 pt-2">
          <Button ref={cancelRef} variant="secondary" size="md" onClick={() => setShowModal(false)}>
            Cancel
          </Button>
          <Button variant="dangerSolid" size="md" onClick={handleConfirmHalt}>
            Engage immediate halt
          </Button>
        </div>
      </Modal>
    </>
  );
};
