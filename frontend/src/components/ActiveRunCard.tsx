import React from "react";
import { Bot, Monitor, Pause, Play, X, ShieldAlert } from "lucide-react";
import { AgentExecution, ComputerUseStatus } from "../types/hud";

interface ActiveRunCardProps {
  activeAgent?: AgentExecution;
  computerUseStatus?: ComputerUseStatus;
  onPauseAgent?: (id: string) => void;
  onResumeAgent?: (id: string) => void;
  onCancelAgent?: (id: string) => void;
  onEmergencyStopCU?: () => void;
}

export const ActiveRunCard: React.FC<ActiveRunCardProps> = ({
  activeAgent,
  computerUseStatus,
  onPauseAgent,
  onResumeAgent,
  onCancelAgent,
  onEmergencyStopCU,
}) => {
  const isAgentActive = activeAgent && (activeAgent.status === "executing" || activeAgent.status === "planning" || activeAgent.status === "paused");
  const isCUActive = computerUseStatus && computerUseStatus.recent_actions.length > 0;

  if (!isAgentActive && !isCUActive) {
    return null;
  }

  return (
    <div
      className="p-3 rounded-lg bg-panelDark/95 border border-cyanGlow/40 shadow-[0_0_15px_rgba(0,229,255,0.08)] font-mono flex items-center justify-between gap-4 text-xs"
      role="region"
      aria-label="Active Autonomous Run Progress"
    >
      <div className="flex items-center gap-3 overflow-hidden">
        <div className="p-2 rounded bg-cyanGlow/15 text-cyanGlow shrink-0">
          {activeAgent ? <Bot size={18} className="animate-pulse" /> : <Monitor size={18} />}
        </div>
        <div className="space-y-0.5 truncate">
          <div className="flex items-center gap-2">
            <span className="font-bold text-white text-xs uppercase tracking-wide">
              {activeAgent ? "Autonomous Agent Run Active" : "Computer-Use Automation Active"}
            </span>
            {activeAgent && (
              <span className="px-1.5 py-0.2 rounded bg-cyanGlow/20 text-cyanGlow text-[10px] font-semibold">
                Step {activeAgent.current_step_index + 1}/{activeAgent.steps?.length || "—"}
              </span>
            )}
          </div>
          <p className="text-steelMuted text-xs truncate">
            {activeAgent
              ? activeAgent.goal
              : `Active Strategy: ${computerUseStatus?.active_strategy || "API"}`}
          </p>
        </div>
      </div>

      <div className="flex items-center gap-2 shrink-0">
        {activeAgent && (
          <>
            {activeAgent.status === "paused" ? (
              <button
                type="button"
                onClick={() => onResumeAgent?.(activeAgent.id)}
                className="px-2.5 py-1 rounded bg-hudSuccess/20 border border-hudSuccess/40 text-hudSuccess hover:bg-hudSuccess/30 text-xs font-semibold flex items-center gap-1 cursor-pointer"
              >
                <Play size={12} />
                <span>Resume</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={() => onPauseAgent?.(activeAgent.id)}
                className="px-2.5 py-1 rounded bg-cyanGlow/20 border border-cyanGlow/40 text-cyanGlow hover:bg-cyanGlow/30 text-xs font-semibold flex items-center gap-1 cursor-pointer"
              >
                <Pause size={12} />
                <span>Pause</span>
              </button>
            )}
            <button
              type="button"
              onClick={() => onCancelAgent?.(activeAgent.id)}
              className="px-2.5 py-1 rounded bg-crimsonCore/20 border border-crimsonCore/40 text-crimsonCore hover:bg-crimsonCore/30 text-xs font-semibold flex items-center gap-1 cursor-pointer"
            >
              <X size={12} />
              <span>Cancel</span>
            </button>
          </>
        )}

        {isCUActive && onEmergencyStopCU && (
          <button
            type="button"
            onClick={onEmergencyStopCU}
            className="px-2.5 py-1 rounded bg-crimsonCore/20 border border-crimsonCore/60 text-crimsonCore hover:bg-crimsonCore/30 text-xs font-bold flex items-center gap-1 cursor-pointer"
          >
            <ShieldAlert size={12} />
            <span>Stop CU</span>
          </button>
        )}
      </div>
    </div>
  );
};
