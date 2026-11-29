import React, { useState } from "react";
import { AppWindow, Camera, Eye, Layers, Monitor, Octagon, Terminal } from "lucide-react";
import { ComputerUseAction, ComputerUseStatus } from "../types/hud";
import { Button, Card, Chip, EmptyState } from "./ui";
import { formatKolkataRelative, formatSentenceCaseTag } from "../utils/format";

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
          label: "Tier 1: Direct API / CLI (highest determinism)",
          tone: "success" as const,
          icon: <Terminal className="w-3.5 h-3.5" />,
        };
      case "uia":
        return {
          label: "Tier 2: Accessibility tree / UI automation",
          tone: "accent" as const,
          icon: <Layers className="w-3.5 h-3.5" />,
        };
      default:
        return {
          label: "Tier 3: Visual OCR / direct input (fallback)",
          tone: "warning" as const,
          icon: <Eye className="w-3.5 h-3.5" />,
        };
    }
  };

  const badge = getStrategyBadge(status.active_strategy);

  return (
    <div className="flex flex-col h-full overflow-hidden space-y-4">
      {/* Header & Emergency Stop */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3 shrink-0">
        <div className="flex items-center gap-2.5">
          <Monitor className="w-5 h-5 text-text-2" aria-hidden="true" />
          <div>
            <h2 className="text-sm font-semibold text-text">Computer use & desktop automation</h2>
            <p className="text-xs text-text-3">OS window and browser automation audit trail</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="secondary" size="sm" onClick={onTriggerScreenshot} className="gap-1.5">
            <Camera size={14} aria-hidden="true" /> Capture screen
          </Button>
          <Button variant="dangerSolid" size="sm" onClick={onEmergencyStop} className="gap-1.5">
            <Octagon size={14} aria-hidden="true" /> Emergency stop
          </Button>
        </div>
      </div>

      {/* Strategy Selector Strip */}
      <Card className="p-3.5 flex flex-wrap items-center justify-between gap-3 shrink-0">
        <div className="space-y-1">
          <span className="text-xs text-text-3 block">Active strategy tier</span>
          <Chip tone={badge.tone} icon={badge.icon}>
            {badge.label}
          </Chip>
        </div>
        <div className="text-xs text-text-3">
          1. Direct API &gt; 2. UI Automation &gt; 3. Vision Coordinates
        </div>
      </Card>

      {/* Main Grid: Timeline + Snapshots Inspector */}
      <div className="flex-1 grid grid-cols-1 lg:grid-cols-12 gap-4 overflow-hidden min-h-0">
        <div className="lg:col-span-5 flex flex-col space-y-3 overflow-y-auto pr-1 min-h-0">
          <span className="text-xs font-medium text-text-3">
            Recent actions ({status.recent_actions.length})
          </span>
          {status.recent_actions.length === 0 ? (
            <EmptyState
              icon={<Monitor size={20} />}
              title="Zero desktop actions recorded"
              help="OS window and input actions will log here during automation runs."
            />
          ) : (
            <div className="space-y-2">
              {status.recent_actions.map((act) => {
                const selected = selectedAction?.id === act.id;
                return (
                  <button
                    key={act.id}
                    type="button"
                    onClick={() => setSelectedAction(act)}
                    className={`w-full text-left p-3 rounded-[14px] border transition-colors cursor-pointer space-y-1 ${
                      selected
                        ? "bg-surface-2 border-line-strong"
                        : "bg-surface-1 border-line hover:bg-surface-2"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-text">
                        {formatSentenceCaseTag(act.action_type)}
                      </span>
                      <span className="text-xs text-text-3 font-mono">
                        {formatKolkataRelative(act.timestamp)}
                      </span>
                    </div>
                    <div className="text-xs text-text font-medium truncate">{act.target}</div>
                    <div className="text-xs text-text-3 truncate">{act.intent}</div>
                  </button>
                );
              })}
            </div>
          )}

          {/* Open Windows List */}
          <div className="pt-3 border-t border-line space-y-2">
            <span className="text-xs font-medium text-text-3 block">
              Visible OS windows ({status.open_windows.length})
            </span>
            <div className="space-y-1 max-h-40 overflow-y-auto">
              {status.open_windows.map((w, idx) => (
                <div
                  key={idx}
                  className="px-2.5 py-1.5 rounded-[10px] bg-surface-2 border border-line text-xs text-text-2 truncate flex items-center gap-2"
                >
                  <AppWindow size={13} className="text-text-3 shrink-0" aria-hidden="true" />
                  <span className="truncate">{w.title || "Untitled window"}</span>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Before / After Snapshots Inspector */}
        {selectedAction ? (
          <Card className="lg:col-span-7 flex flex-col overflow-y-auto space-y-4 min-h-0">
              <div className="border-b border-line pb-3">
                <span className="text-xs text-text-3">Inspected action</span>
                <div className="text-sm font-semibold text-text mt-0.5">
                  {formatSentenceCaseTag(selectedAction.action_type)}: {selectedAction.target}
                </div>
                <div className="text-xs text-text-2 font-mono mt-1">{selectedAction.intent}</div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 flex-1">
                <div className="flex flex-col space-y-1.5">
                  <span className="text-xs text-text-3">Before execution</span>
                  <div className="flex-1 bg-surface-2 border border-line rounded-[12px] flex items-center justify-center p-4 min-h-[160px]">
                    {selectedAction.before_screenshot_path ? (
                      <div className="text-center text-xs text-text font-mono space-y-1">
                        <Camera size={22} className="mx-auto text-text-2" aria-hidden="true" />
                        <span>Audit snapshot</span>
                        <div className="text-xs text-text-3 truncate max-w-[160px]">
                          {selectedAction.before_screenshot_path.split(/[\\/]/).pop()}
                        </div>
                      </div>
                    ) : (
                      <span className="text-text-3 text-xs">No before snapshot</span>
                    )}
                  </div>
                </div>

                <div className="flex flex-col space-y-1.5">
                  <span className="text-xs text-text-3">After execution</span>
                  <div className="flex-1 bg-surface-2 border border-line rounded-[12px] flex items-center justify-center p-4 min-h-[160px]">
                    {selectedAction.after_screenshot_path ? (
                      <div className="text-center text-xs text-text font-mono space-y-1">
                        <Camera size={22} className="mx-auto text-text-2" aria-hidden="true" />
                        <span>Audit snapshot</span>
                        <div className="text-xs text-text-3 truncate max-w-[160px]">
                          {selectedAction.after_screenshot_path.split(/[\\/]/).pop()}
                        </div>
                      </div>
                    ) : (
                      <span className="text-text-3 text-xs">No after snapshot</span>
                    )}
                  </div>
                </div>
              </div>
          </Card>
        ) : (
          <EmptyState
            icon={<Camera size={20} />}
            title="Select an action from the timeline"
            help="View before and after audit captures for desktop actions."
            className="lg:col-span-7 flex flex-col justify-center"
          />
        )}
      </div>
    </div>
  );
};
