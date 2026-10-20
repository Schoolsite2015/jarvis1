import React, { useState } from "react";
import { AlertCircle, Bot, CheckCircle2, Cpu, Pause, Play, RefreshCw, XCircle, Zap } from "lucide-react";
import { AgentExecution } from "../types/hud";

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
  const [selectedExecutionId, setSelectedExecutionId] = useState<string | null>(
    propActiveExecution?.id || executions[0]?.id || null
  );

  const activeExecution =
    executions.find((e) => e.id === selectedExecutionId) || propActiveExecution || executions[0];

  const handleGoalSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!goalInput.trim()) return;
    try {
      await onExecuteGoal(goalInput.trim());
      setGoalInput("");
    } catch (err: any) {
      alert(`Agent dispatch failed: ${err.message}`);
    }
  };

  const getStepStatusIcon = (status: string) => {
    switch (status) {
      case "verified":
      case "completed":
        return <CheckCircle2 className="w-4 h-4 text-emerald-400" />;
      case "running":
      case "executing":
        return <RefreshCw className="w-4 h-4 text-cyanGlow animate-spin" />;
      case "awaiting_approval":
        return <AlertCircle className="w-4 h-4 text-amber-400 animate-pulse" />;
      case "failed":
      case "denied":
        return <XCircle className="w-4 h-4 text-crimsonCore" />;
      default:
        return <div className="w-3.5 h-3.5 rounded-full border border-steelMuted/60" />;
    }
  };

  return (
    <div className="flex flex-col h-full bg-panelDark/80 border border-cyanGlow/30 rounded p-4 font-mono space-y-4">
      {/* Header & Controls */}
      <div className="flex items-center justify-between border-b border-cyanGlow/20 pb-3">
        <div className="flex items-center gap-2">
          <Bot className="w-5 h-5 text-cyanGlow" />
          <h2 className="text-sm font-bold tracking-widest text-white uppercase">
            Autonomous Agent Core // Multi-Step Execution Loop
          </h2>
        </div>
        {activeExecution && (
          <div className="flex items-center gap-2">
            {activeExecution.status === "executing" ? (
              <button
                onClick={() => onPause(activeExecution.id)}
                className="flex items-center gap-1 px-3 py-1 bg-amber-500/20 border border-amber-500/40 text-amber-400 rounded text-xs transition cursor-pointer"
              >
                <Pause className="w-3 h-3" /> PAUSE
              </button>
            ) : (
              <button
                onClick={() => onResume(activeExecution.id)}
                className="flex items-center gap-1 px-3 py-1 bg-cyanGlow/20 border border-cyanGlow/40 text-cyanGlow rounded text-xs transition cursor-pointer"
              >
                <Play className="w-3 h-3" /> RESUME
              </button>
            )}
            <button
              onClick={() => onRetry(activeExecution.id)}
              className="flex items-center gap-1 px-3 py-1 bg-black/60 border border-cyanGlow/40 text-cyanGlow rounded text-xs transition cursor-pointer"
            >
              <RefreshCw className="w-3 h-3" /> RETRY
            </button>
            <button
              onClick={() => onCancel(activeExecution.id)}
              className="flex items-center gap-1 px-3 py-1 bg-crimsonCore/20 border border-crimsonCore/40 text-crimsonCore rounded text-xs transition cursor-pointer"
            >
              <XCircle className="w-3 h-3" /> ABORT
            </button>
          </div>
        )}
      </div>

      {/* Goal Dispatch Form */}
      <form onSubmit={handleGoalSubmit} className="flex gap-2">
        <input
          type="text"
          placeholder="Dispatch autonomous goal (e.g. 'Organize Desktop downloads, summarize recent files, and draft report')..."
          value={goalInput}
          onChange={(e) => setGoalInput(e.target.value)}
          className="flex-1 bg-black/60 border border-cyanGlow/30 rounded px-3 py-1.5 text-xs text-white"
          required
        />
        <button
          type="submit"
          className="px-4 py-1.5 bg-cyanGlow/20 hover:bg-cyanGlow/30 border border-cyanGlow text-cyanGlow rounded text-xs font-bold transition cursor-pointer flex items-center gap-1"
        >
          <Zap className="w-3.5 h-3.5" /> DISPATCH GOAL
        </button>
      </form>

      {/* Main Execution View */}
      <div className="flex-1 grid grid-cols-12 gap-3 overflow-hidden">
        {/* Left Executions Sidebar */}
        <div className="col-span-4 flex flex-col space-y-2 overflow-y-auto pr-1">
          <span className="text-[10px] text-steelMuted uppercase tracking-widest">Executions History:</span>
          {executions.length === 0 ? (
            <div className="p-4 text-center text-steelMuted text-xs bg-black/30 rounded border border-cyanGlow/10">
              No executions yet dispatched.
            </div>
          ) : (
            executions.map((ex) => (
              <div
                key={ex.id}
                onClick={() => setSelectedExecutionId(ex.id)}
                className={`p-2.5 rounded border cursor-pointer transition ${
                  activeExecution?.id === ex.id
                    ? "bg-cyanGlow/10 border-cyanGlow"
                    : "bg-black/40 border-cyanGlow/20 hover:border-cyanGlow/40"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-[10px] font-bold uppercase text-cyanGlow">{ex.status}</span>
                  <span className="text-[10px] text-steelMuted">
                    {new Date(ex.created_at).toLocaleTimeString()}
                  </span>
                </div>
                <div className="text-xs text-white font-semibold truncate mt-1">{ex.goal}</div>
                <div className="text-[10px] text-steelMuted mt-0.5">
                  {ex.steps.length} steps • {ex.planner_source}
                </div>
              </div>
            ))
          )}
        </div>

        {/* Right Active Plan Details */}
        <div className="col-span-8 flex flex-col bg-black/50 border border-cyanGlow/25 rounded p-3 overflow-y-auto space-y-3">
          {activeExecution ? (
            <>
              {/* Header Info */}
              <div className="flex items-center justify-between border-b border-cyanGlow/20 pb-2">
                <div>
                  <span className="text-[10px] text-steelMuted uppercase">Active Directive</span>
                  <h3 className="text-sm font-bold text-white mt-0.5">{activeExecution.goal}</h3>
                </div>

                {/* Honest Planner Source Indicator */}
                <div className="text-right">
                  <span className="text-[10px] text-steelMuted uppercase">Planner Engine</span>
                  <div className="flex items-center gap-1.5 mt-0.5">
                    {activeExecution.planner_source === "model" ? (
                      <span className="px-2 py-0.5 rounded bg-heroBlue/20 border border-heroBlue/50 text-cyanGlow text-[10px] font-bold flex items-center gap-1">
                        <Cpu className="w-3 h-3" />
                        Planned by reasoning model
                      </span>
                    ) : (
                      <span className="px-2 py-0.5 rounded bg-amber-500/20 border border-amber-500/50 text-amber-300 text-[10px] font-bold flex items-center gap-1">
                        <Zap className="w-3 h-3" />
                        Planned by heuristic fallback, not by the model.
                      </span>
                    )}
                  </div>
                </div>
              </div>

              {/* Steps Progress Checklist */}
              <div className="space-y-2">
                <span className="text-[10px] text-steelMuted uppercase tracking-wider">
                  Plan Steps ({activeExecution.steps.length}):
                </span>
                {activeExecution.steps.map((st) => (
                  <div
                    key={st.id}
                    className={`p-2.5 rounded border text-xs space-y-1.5 ${
                      st.status === "running"
                        ? "bg-cyanGlow/10 border-cyanGlow shadow-[0_0_8px_rgba(0,229,255,0.2)]"
                        : st.status === "awaiting_approval"
                        ? "bg-amber-500/10 border-amber-500/60"
                        : "bg-black/60 border-cyanGlow/20"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        {getStepStatusIcon(st.status)}
                        <span className="font-bold text-white">
                          Step {st.step_number}: {st.tool_name}
                        </span>
                        <span className="px-1.5 py-0.2 rounded bg-black/60 border border-cyanGlow/30 text-[9px] text-cyanGlow">
                          {st.tier}
                        </span>
                      </div>
                      <span className="text-[10px] uppercase font-bold tracking-wider text-steelMuted">
                        {st.status}
                      </span>
                    </div>

                    <div className="text-[11px] text-hudText pl-6 font-mono">{st.description}</div>

                    {/* Independent Verification Feedback */}
                    {st.verification_result && (
                      <div className="ml-6 p-2 rounded bg-panelDark border border-cyanGlow/15 text-[10px] font-mono text-emerald-300">
                        <strong>Verification:</strong> {st.verification_result}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </>
          ) : (
            <div className="flex-1 flex items-center justify-center text-steelMuted text-xs">
              Select an execution from the sidebar or dispatch a new goal above.
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
