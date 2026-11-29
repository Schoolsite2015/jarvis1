import React from "react";
import { Bot, Monitor, Pause, Play, X, ShieldAlert, Zap } from "lucide-react";
import { AgentExecution, ComputerUseStatus } from "../types/hud";
import { Button, Chip } from "./ui";

export interface ActiveOperatorRun {
  id: string;
  recipe_name: string;
  status: string;
  current_step_idx: number;
  total_steps?: number;
  slots?: Record<string, any>;
}

interface ActiveRunCardProps {
  activeAgent?: AgentExecution;
  computerUseStatus?: ComputerUseStatus;
  activeOperatorRun?: ActiveOperatorRun | null;
  onPauseAgent?: (id: string) => void;
  onResumeAgent?: (id: string) => void;
  onCancelAgent?: (id: string) => void;
  onEmergencyStopCU?: () => void;
  onCancelOperatorRun?: (id: string) => void;
}

export const ActiveRunCard: React.FC<ActiveRunCardProps> = ({
  activeAgent,
  computerUseStatus,
  activeOperatorRun,
  onPauseAgent,
  onResumeAgent,
  onCancelAgent,
  onEmergencyStopCU,
  onCancelOperatorRun,
}) => {
  const isAgentActive = activeAgent && (activeAgent.status === "executing" || activeAgent.status === "planning" || activeAgent.status === "paused");
  const isCUActive = computerUseStatus && computerUseStatus.recent_actions.length > 0;
  const isOpActive = activeOperatorRun && (activeOperatorRun.status === "running" || activeOperatorRun.status === "waiting_approval" || activeOperatorRun.status === "waiting_user");

  if (!isAgentActive && !isCUActive && !isOpActive) {
    return null;
  }

  const title = isOpActive
    ? `Operator: ${activeOperatorRun.recipe_name.replace(/_/g, " ")}`
    : activeAgent
    ? "Autonomous agent run active"
    : "Computer-use automation active";

  const subtitle = isOpActive
    ? activeOperatorRun.slots?.file_name
      ? `Target file: ${activeOperatorRun.slots.file_name}`
      : activeOperatorRun.slots?.contact
      ? `WhatsApp: ${activeOperatorRun.slots.contact}`
      : `Run ID: ${activeOperatorRun.id}`
    : activeAgent
    ? activeAgent.goal
    : `Active strategy: ${computerUseStatus?.active_strategy || "API"}`;

  return (
    <div
      className="p-3 rounded-xl bg-surface-1 border border-line-strong flex items-center justify-between gap-4 text-xs"
      role="region"
      aria-label="Active Autonomous Run Progress"
    >
      <div className="flex items-center gap-3 overflow-hidden">
        <div className="p-2 rounded-lg bg-accent text-accent-ink shrink-0">
          {isOpActive ? (
            <Zap size={18} className="animate-pulse" />
          ) : activeAgent ? (
            <Bot size={18} className="animate-pulse" />
          ) : (
            <Monitor size={18} />
          )}
        </div>
        <div className="space-y-0.5 truncate">
          <div className="flex items-center gap-2">
            <span className="font-semibold text-text text-xs">
              {title}
            </span>
            {isOpActive && (
              <Chip>
                Step {activeOperatorRun.current_step_idx + 1}/{activeOperatorRun.total_steps || "—"} ({activeOperatorRun.status})
              </Chip>
            )}
            {activeAgent && (
              <Chip>
                Step {activeAgent.current_step_index + 1}/{activeAgent.steps?.length || "—"}
              </Chip>
            )}
          </div>
          <p className="text-text-3 text-xs truncate">{subtitle}</p>
        </div>
      </div>

      <div className="flex items-center gap-2 shrink-0">
        {isOpActive && onCancelOperatorRun && (
          <Button
            variant="danger"
            size="sm"
            onClick={() => onCancelOperatorRun(activeOperatorRun.id)}
            className="gap-1"
          >
            <X size={12} />
            Cancel
          </Button>
        )}

        {activeAgent && (
          <>
            {activeAgent.status === "paused" ? (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => onResumeAgent?.(activeAgent.id)}
                className="gap-1 text-success"
              >
                <Play size={12} />
                Resume
              </Button>
            ) : (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => onPauseAgent?.(activeAgent.id)}
                className="gap-1"
              >
                <Pause size={12} />
                Pause
              </Button>
            )}
            <Button
              variant="danger"
              size="sm"
              onClick={() => onCancelAgent?.(activeAgent.id)}
              className="gap-1"
            >
              <X size={12} />
              Cancel
            </Button>
          </>
        )}

        {isCUActive && onEmergencyStopCU && (
          <Button
            variant="danger"
            size="sm"
            onClick={onEmergencyStopCU}
            className="gap-1 font-bold"
          >
            <ShieldAlert size={12} />
            Stop CU
          </Button>
        )}
      </div>
    </div>
  );
};
