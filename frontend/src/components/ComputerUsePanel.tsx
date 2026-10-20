import React, { useState } from "react";
import { AppWindow, Camera, Eye, Layers, Monitor, Octagon, Terminal } from "lucide-react";
import { ComputerUseAction, ComputerUseStatus } from "../types/hud";

interface ComputerUsePanelProps {
  status: ComputerUseStatus;
  onEmergencyStop: () => Promise<void>;
  onTriggerScreenshot: () => Promise<void>;
}

export const ComputerUsePanel: React.FC<ComputerUsePanelProps> = ({
  status,
  onEmergencyStop,
  onTriggerScreenshot,
}) => {
  const [selectedAction, setSelectedAction] = useState<ComputerUseAction | null>(
    status.recent_actions[0] || null
  );

  const getStrategyBadge = (strat: string) => {
    switch (strat) {
      case "api":
        return {
          label: "TIER 1: DIRECT API / CLI (HIGHEST DETERMINISM)",
          color: "bg-emerald-500/20 text-emerald-400 border-emerald-500/50",
          icon: <Terminal className="w-3.5 h-3.5" />,
        };
      case "uia":
        return {
          label: "TIER 2: ACCESSIBILITY TREE / UI AUTOMATION",
          color: "bg-cyanGlow/20 text-cyanGlow border-cyanGlow/50",
          icon: <Layers className="w-3.5 h-3.5" />,
        };
      default:
        return {
          label: "TIER 3: VISUAL OCR / DIRECT INPUT (FALLBACK)",
          color: "bg-amber-500/20 text-amber-400 border-amber-500/50",
          icon: <Eye className="w-3.5 h-3.5" />,
        };
    }
  };

  const badge = getStrategyBadge(status.active_strategy);

  return (
    <div className="flex flex-col h-full bg-panelDark/80 border border-cyanGlow/30 rounded p-4 font-mono space-y-4">
      {/* Header & Emergency Stop */}
      <div className="flex items-center justify-between border-b border-cyanGlow/20 pb-3">
        <div className="flex items-center gap-2">
          <Monitor className="w-5 h-5 text-cyanGlow" />
          <h2 className="text-sm font-bold tracking-widest text-white uppercase">
            Computer-Use Subsystem // OS Desktop & Browser Automation
          </h2>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={onTriggerScreenshot}
            className="flex items-center gap-1.5 px-3 py-1 bg-black/60 border border-cyanGlow/40 rounded text-cyanGlow hover:bg-cyanGlow/20 text-xs transition cursor-pointer"
          >
            <Camera className="w-3.5 h-3.5" /> CAPTURE SCREEN
          </button>
          <button
            onClick={onEmergencyStop}
            className="flex items-center gap-1.5 px-4 py-1.5 bg-crimsonCore hover:bg-crimsonCore/80 text-white rounded text-xs font-bold shadow-[0_0_12px_rgba(255,48,72,0.6)] transition cursor-pointer"
          >
            <Octagon className="w-4 h-4" /> EMERGENCY STOP
          </button>
        </div>
      </div>

      {/* Active Strategy Hierarchy Strip */}
      <div className="p-3 bg-black/50 border border-cyanGlow/25 rounded flex items-center justify-between">
        <div className="space-y-1">
          <span className="text-[10px] text-steelMuted uppercase tracking-widest">
            Hierarchy Strategy Selector:
          </span>
          <div className={`px-2.5 py-1 rounded border text-xs font-bold inline-flex items-center gap-1.5 ${badge.color}`}>
            {badge.icon}
            <span>{badge.label}</span>
          </div>
        </div>
        <div className="text-right text-[11px] text-steelMuted">
          1. Direct API &gt; 2. UI Automation &gt; 3. Vision Coordinates
        </div>
      </div>

      {/* Main Grid: Actions Timeline & Screenshots Inspector */}
      <div className="flex-1 grid grid-cols-12 gap-3 overflow-hidden">
        {/* Actions Timeline */}
        <div className="col-span-5 flex flex-col space-y-2 overflow-y-auto pr-1">
          <span className="text-[10px] text-steelMuted uppercase tracking-widest">
            Recent Actions ({status.recent_actions.length}):
          </span>
          {status.recent_actions.length === 0 ? (
            <div className="p-4 text-center text-steelMuted text-xs bg-black/30 rounded border border-cyanGlow/10">
              Zero desktop actions recorded in this session.
            </div>
          ) : (
            status.recent_actions.map((act) => (
              <div
                key={act.id}
                onClick={() => setSelectedAction(act)}
                className={`p-2.5 rounded border cursor-pointer transition ${
                  selectedAction?.id === act.id
                    ? "bg-cyanGlow/10 border-cyanGlow"
                    : "bg-black/40 border-cyanGlow/20 hover:border-cyanGlow/40"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-white uppercase">{act.action_type}</span>
                  <span className="text-[10px] text-steelMuted">
                    {new Date(act.timestamp).toLocaleTimeString()}
                  </span>
                </div>
                <div className="text-[11px] text-cyanGlow truncate mt-0.5">{act.target}</div>
                <div className="text-[10px] text-steelMuted truncate mt-0.5">{act.intent}</div>
              </div>
            ))
          )}

          {/* Open Windows List */}
          <div className="pt-2 border-t border-cyanGlow/20 space-y-1">
            <span className="text-[10px] text-steelMuted uppercase tracking-widest">
              Visible OS Windows ({status.open_windows.length}):
            </span>
            <div className="space-y-1 max-h-36 overflow-y-auto">
              {status.open_windows.map((w, idx) => (
                <div
                  key={idx}
                  className="p-1.5 rounded bg-black/60 border border-cyanGlow/15 text-[11px] text-hudText truncate flex items-center gap-1.5"
                >
                  <AppWindow className="w-3 h-3 text-cyanGlow/60 shrink-0" />
                  <span className="truncate">{w.title || "Untitled Window"}</span>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Before / After Audit Thumbnails Inspector */}
        <div className="col-span-7 flex flex-col bg-black/50 border border-cyanGlow/25 rounded p-3 overflow-y-auto space-y-3">
          {selectedAction ? (
            <>
              <div className="border-b border-cyanGlow/20 pb-2">
                <span className="text-[10px] text-steelMuted uppercase">Inspected Action</span>
                <div className="text-xs font-bold text-white mt-0.5">
                  {selectedAction.action_type}: {selectedAction.target}
                </div>
                <div className="text-[11px] text-steelMuted font-mono mt-0.5">{selectedAction.intent}</div>
              </div>

              {/* Before/After Screenshot Panels */}
              <div className="grid grid-cols-2 gap-3 flex-1">
                {/* Before Screenshot */}
                <div className="flex flex-col space-y-1">
                  <span className="text-[10px] text-steelMuted uppercase tracking-wider">Before Execution:</span>
                  <div className="flex-1 bg-black/70 border border-cyanGlow/20 rounded flex items-center justify-center p-2 min-h-[160px]">
                    {selectedAction.before_screenshot_path ? (
                      <div className="text-center text-[10px] text-cyanGlow font-mono">
                        <Camera className="w-6 h-6 mx-auto mb-1 text-cyanGlow/60" />
                        <span>Audit Snapshot</span>
                        <div className="text-[9px] text-steelMuted truncate max-w-[150px]">
                          {selectedAction.before_screenshot_path.split(/[\\/]/).pop()}
                        </div>
                      </div>
                    ) : (
                      <span className="text-steelMuted text-xs">No Before Snapshot</span>
                    )}
                  </div>
                </div>

                {/* After Screenshot */}
                <div className="flex flex-col space-y-1">
                  <span className="text-[10px] text-steelMuted uppercase tracking-wider">After Execution:</span>
                  <div className="flex-1 bg-black/70 border border-cyanGlow/20 rounded flex items-center justify-center p-2 min-h-[160px]">
                    {selectedAction.after_screenshot_path ? (
                      <div className="text-center text-[10px] text-cyanGlow font-mono">
                        <Camera className="w-6 h-6 mx-auto mb-1 text-cyanGlow/60" />
                        <span>Audit Snapshot</span>
                        <div className="text-[9px] text-steelMuted truncate max-w-[150px]">
                          {selectedAction.after_screenshot_path.split(/[\\/]/).pop()}
                        </div>
                      </div>
                    ) : (
                      <span className="text-steelMuted text-xs">No After Snapshot</span>
                    )}
                  </div>
                </div>
              </div>
            </>
          ) : (
            <div className="flex-1 flex items-center justify-center text-steelMuted text-xs">
              Select an action from the timeline to view before/after audit captures.
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
