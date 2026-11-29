import React, { useState } from "react";
import { AlertCircle, Bot, CheckCircle2, Cpu, Pause, Play, RefreshCw, XCircle, Zap } from "lucide-react";
import { AgentExecution } from "../types/hud";
import { Banner, Button, Card, Chip, EmptyState, Input } from "./ui";
import { formatKolkataRelative, formatSentenceCaseTag } from "../utils/format";

interface AgentExecutionPanelProps {
  executions: AgentExecution[];
  activeExecution?: AgentExecution | null;
  onExecuteGoal: (goal: string) => Promise<void>;
  onPause: (executionId: string) => Promise<void>;
  onResume: (executionId: string) => Promise<void>;
  onCancel: (executionId: string) => Promise<void>;
  onRetry: (executionId: string) => Promise<void>;
}

export const AgentExecutionPanel: React.FC<AgentExecutionPanelProps> = ({
  executions,
  activeExecution: propActiveExecution,
  onExecuteGoal,
  onPause,
  onResume,
  onCancel,
  onRetry,
}) => {
  const [goalInput, setGoalInput] = useState("");
  const [dispatchError, setDispatchError] = useState("");
  const [selectedExecutionId, setSelectedExecutionId] = useState<string | null>(
    propActiveExecution?.id || executions[0]?.id || null
  );

  const activeExecution =
    executions.find((e) => e.id === selectedExecutionId) || propActiveExecution || executions[0];

  const handleGoalSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!goalInput.trim()) return;
    setDispatchError("");
    try {
      await onExecuteGoal(goalInput.trim());
      setGoalInput("");
    } catch (err: any) {
      setDispatchError(`Agent dispatch failed: ${err.message}`);
    }
  };

  const getStepStatusIcon = (status: string) => {
    switch (status) {
      case "verified":
      case "completed":
        return <CheckCircle2 className="w-4 h-4 text-success shrink-0" />;
      case "running":
      case "executing":
        return <RefreshCw className="w-4 h-4 text-text animate-spin shrink-0" />;
      case "awaiting_approval":
        return <AlertCircle className="w-4 h-4 text-warning animate-pulse shrink-0" />;
      case "failed":
      case "denied":
        return <XCircle className="w-4 h-4 text-danger shrink-0" />;
      default:
        return <div className="w-3.5 h-3.5 rounded-full border border-line-strong shrink-0" />;
    }
  };

  return (
    <div className="flex flex-col h-full overflow-hidden space-y-4">
      {/* Header & Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3 shrink-0">
        <div className="flex items-center gap-2.5">
          <Bot className="w-5 h-5 text-text-2" aria-hidden="true" />
          <div>
            <h2 className="text-sm font-semibold text-text">Autonomous agent runs</h2>
            <p className="text-xs text-text-3">Multi-step planning and independent verification</p>
          </div>
        </div>
        {activeExecution && (
          <div className="flex flex-wrap items-center gap-2">
            {activeExecution.status === "executing" ? (
              <Button variant="secondary" size="sm" onClick={() => onPause(activeExecution.id)} className="gap-1.5">
                <Pause size={13} /> Pause
              </Button>
            ) : (
              <Button variant="secondary" size="sm" onClick={() => onResume(activeExecution.id)} className="gap-1.5">
                <Play size={13} /> Resume
              </Button>
            )}
            <Button variant="secondary" size="sm" onClick={() => onRetry(activeExecution.id)} className="gap-1.5">
              <RefreshCw size={13} /> Retry
            </Button>
            <Button variant="danger" size="sm" onClick={() => onCancel(activeExecution.id)} className="gap-1.5">
              <XCircle size={13} /> Abort
            </Button>
          </div>
        )}
      </div>

      {dispatchError && (
        <Banner tone="danger" role="alert">
          {dispatchError}
        </Banner>
      )}

      {/* Goal Dispatch Form */}
      <form onSubmit={handleGoalSubmit} className="flex flex-wrap sm:flex-nowrap gap-2 shrink-0">
        <div className="flex-1 min-w-0">
          <Input
            placeholder="Dispatch autonomous goal (e.g. 'Summarize recent files and draft report')..."
            value={goalInput}
            onChange={(e) => setGoalInput(e.target.value)}
            required
          />
        </div>
        <Button type="submit" variant="primary" className="gap-1.5 shrink-0">
          <Zap size={14} aria-hidden="true" />
          Dispatch goal
        </Button>
      </form>

      {/* Main Execution View */}
      <div className="flex-1 grid grid-cols-1 lg:grid-cols-12 gap-4 overflow-hidden min-h-0">
        {/* Left Executions Sidebar */}
        <div className="lg:col-span-4 flex flex-col space-y-2 overflow-y-auto pr-1 min-h-0">
          <span className="text-xs font-medium text-text-3">Executions history</span>
          {executions.length === 0 ? (
            <EmptyState
              icon={<Bot size={20} />}
              title="No executions dispatched yet"
              help="Submit a goal above to inspect step plans and verification results."
            />
          ) : (
            executions.map((ex) => {
              const selected = activeExecution?.id === ex.id;
              return (
                <button
                  key={ex.id}
                  type="button"
                  onClick={() => setSelectedExecutionId(ex.id)}
                  className={`text-left p-3.5 rounded-[14px] border transition-colors cursor-pointer space-y-1.5 ${
                    selected
                      ? "bg-surface-2 border-line-strong"
                      : "bg-surface-1 border-line hover:bg-surface-2"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <Chip>{formatSentenceCaseTag(ex.status)}</Chip>
                    <span className="text-xs text-text-3 font-mono">
                      {formatKolkataRelative(ex.created_at)}
                    </span>
                  </div>
                  <div className="text-xs font-semibold text-text truncate">{ex.goal}</div>
                  <div className="text-xs text-text-3">
                    {ex.steps.length} steps · {ex.planner_source}
                  </div>
                </button>
              );
            })
          )}
        </div>

        {/* Right Active Plan Details */}
        {activeExecution ? (
          <Card className="lg:col-span-8 flex flex-col overflow-y-auto space-y-4 min-h-0">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
                <div>
                  <span className="text-xs text-text-3">Active directive</span>
                  <h3 className="text-sm font-semibold text-text mt-0.5">{activeExecution.goal}</h3>
                </div>

                <div className="space-y-1 text-right">
                  <span className="text-xs text-text-3 block">Planner engine</span>
                  {activeExecution.planner_source === "model" ? (
                    <Chip tone="success" icon={<Cpu size={12} />}>
                      Planned by reasoning model
                    </Chip>
                  ) : (
                    <Chip tone="warning" icon={<Zap size={12} />}>
                      Planned by heuristic fallback, not by the model.
                    </Chip>
                  )}
                </div>
              </div>

              <div className="space-y-2.5">
                <span className="text-xs font-medium text-text-3 block">
                  Plan steps ({activeExecution.steps.length})
                </span>
                {activeExecution.steps.map((st) => (
                  <div
                    key={st.id}
                    className={`p-3 rounded-[12px] border text-xs space-y-1.5 ${
                      st.status === "running"
                        ? "bg-surface-2 border-line-strong"
                        : st.status === "awaiting_approval"
                        ? "bg-warning-soft border-warning/30"
                        : "bg-surface-2 border-line"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        {getStepStatusIcon(st.status)}
                        <span className="font-semibold text-text">
                          Step {st.step_number}: {st.tool_name}
                        </span>
                        <Chip>{st.tier}</Chip>
                      </div>
                      <span className="text-xs font-medium text-text-3">
                        {formatSentenceCaseTag(st.status)}
                      </span>
                    </div>

                    <div className="text-xs text-text-2 pl-6 font-mono">{st.description}</div>

                    {st.verification_result && (
                      <div className="ml-6 p-2.5 rounded-[10px] bg-success-soft border border-success/30 text-xs font-mono text-success">
                        <strong>Verification:</strong> {st.verification_result}
                      </div>
                    )}
                  </div>
                ))}
              </div>
          </Card>
        ) : (
          <EmptyState
            icon={<Bot size={20} />}
            title="Select an execution"
            help="Choose a run from the list or dispatch a new goal above."
            className="lg:col-span-8 flex flex-col justify-center"
          />
        )}
      </div>
    </div>
  );
};
