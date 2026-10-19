import React, { useEffect, useState } from "react";
import { AlertTriangle, ShieldAlert } from "lucide-react";

interface KillSwitchProps {
  active: boolean;
  onToggle: (forced?: boolean) => void;
}

export const KillSwitch: React.FC<KillSwitchProps> = ({ active, onToggle }) => {
  const [showModal, setShowModal] = useState(false);

  // Global shortcut: Ctrl+Shift+K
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
        onClick={() => {
          if (active) {
            onToggle();
          } else {
            setShowModal(true);
          }
        }}
        className={`px-3.5 py-2 rounded border font-mono font-bold text-xs tracking-wider transition flex items-center gap-2 cursor-pointer ${
          active
            ? "border-crimsonCore bg-crimsonCore text-white shadow-[0_0_20px_#FF3048] animate-pulse"
            : "border-crimsonCore/80 bg-crimsonCore/15 text-crimsonCore hover:bg-crimsonCore hover:text-white shadow-[0_0_15px_rgba(255,48,72,0.3)]"
        }`}
        title="Emergency Kill Switch (Shortcut: Ctrl+Shift+K)"
        aria-pressed={active}
        aria-label="Global Kill Switch"
      >
        {active ? (
          <>
            <ShieldAlert size={16} className="text-white" />
            <span>HALTED // ENGAGED</span>
          </>
        ) : (
          <>
            <AlertTriangle size={16} />
            <span>[CTRL+SHIFT+K] KILL SWITCH</span>
          </>
        )}
      </button>

      {/* Emergency Kill Confirmation Modal */}
      {showModal && (
        <div className="fixed inset-0 z-50 bg-black/85 backdrop-blur-md flex items-center justify-center p-4">
          <div className="w-full max-w-md bg-panelDark border-2 border-crimsonCore p-5 rounded font-mono shadow-[0_0_40px_rgba(255,48,72,0.6)] relative">
            <div className="flex items-center space-x-3 mb-3 text-crimsonCore">
              <AlertTriangle size={32} className="animate-bounce shrink-0" />
              <div>
                <h3 className="text-base font-bold tracking-widest text-white">
                  CONFIRM EMERGENCY OVERRIDE
                </h3>
                <p className="text-xs text-crimsonCore font-bold">
                  TACTICAL PROTOCOL LEVEL 0: TOTAL SHUTDOWN
                </p>
              </div>
            </div>

            <p className="text-steelMuted text-xs mb-5 leading-relaxed">
              Initiating the Emergency Kill Switch will immediately abort active background inference pipelines, drop the local loopback server, and purge in-flight directives.
            </p>

            <div className="flex justify-end space-x-3">
              <button
                onClick={() => setShowModal(false)}
                className="px-4 py-2 rounded border border-cyanGlow/40 text-steelMuted hover:text-white transition text-xs font-semibold cursor-pointer"
              >
                CANCEL DISMISS
              </button>
              <button
                onClick={handleConfirmHalt}
                className="px-4 py-2 rounded bg-crimsonCore text-white font-bold text-xs hover:bg-red-700 transition shadow-[0_0_15px_#FF3048] cursor-pointer"
              >
                ENGAGE IMMEDIATE KILL
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
};
