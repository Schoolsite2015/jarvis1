import React, { useState } from "react";
import { CheckSquare, Trash2 } from "lucide-react";
import { TaskItem } from "../types/hud";

interface TasksPanelProps {
  tasks: TaskItem[];
  onCreateTask: (title: string, description?: string, priority?: "low" | "medium" | "high") => void;
  onToggleTask: (taskId: string) => void;
  onDeleteTask: (taskId: string) => void;
}

export const TasksPanel: React.FC<TasksPanelProps> = ({
  tasks,
  onCreateTask,
  onToggleTask,
  onDeleteTask,
}) => {
  const [newTitle, setNewTitle] = useState("");
  const [newPriority, setNewPriority] = useState<"low" | "medium" | "high">("medium");

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim()) return;
    onCreateTask(newTitle.trim(), "", newPriority);
    setNewTitle("");
  };

  const pendingCount = tasks.filter((t) => t.status === "pending").length;

  const getPriorityStyle = (priority: string) => {
    switch (priority.toLowerCase()) {
      case "high":
        return "bg-crimsonCore/20 text-crimsonCore border-crimsonCore/40";
      case "low":
        return "bg-heroBlue/20 text-cyanGlow border-heroBlue/40";
      case "medium":
      default:
        return "bg-amber-500/20 text-hudWarning border-amber-500/30";
    }
  };

  return (
    <div className="hud-panel p-4 font-mono flex flex-col min-h-[260px]">
      <div className="reticle-corner reticle-tl" />
      <div className="reticle-corner reticle-br" />

      {/* Header */}
      <div className="flex items-center justify-between border-b border-cyanGlow/25 pb-2.5 mb-2.5">
        <span className="font-bold tracking-wider text-cyanGlow text-sm flex items-center gap-2">
          <CheckSquare size={16} className="text-cyanGlow" />
          DIRECTIVES &amp; TASKS
        </span>
        <span
          className="text-xs px-2 py-0.5 rounded bg-cyanGlow/10 text-cyanGlow border border-cyanGlow/30 font-semibold"
          id="directive-count-badge"
        >
          {pendingCount} PENDING / {tasks.length} TOTAL
        </span>
      </div>

      {/* Task Item List */}
      <div className="space-y-2 mb-3 max-h-[160px] overflow-y-auto pr-1 flex-1" id="directives-list">
        {tasks.length === 0 ? (
          <div className="text-center py-5 text-steelMuted text-xs">
            No active directives. Add one below to guide JARVIS.
          </div>
        ) : (
          tasks.map((task, idx) => {
            const isCompleted = task.status === "completed";
            return (
              <div
                key={task.id}
                className="p-2.5 rounded bg-black/60 border border-white/10 flex flex-col space-y-1.5 hover:border-cyanGlow/30 transition group"
              >
                <div className="flex items-center justify-between text-xs">
                  <div className="flex items-center gap-2 flex-1 overflow-hidden">
                    <button
                      onClick={() => onToggleTask(task.id)}
                      className={`w-3.5 h-3.5 rounded border flex items-center justify-center shrink-0 cursor-pointer ${
                        isCompleted
                          ? "bg-cyanGlow border-cyanGlow text-black"
                          : "border-cyanGlow/50 bg-black/50"
                      }`}
                    >
                      {isCompleted && "✓"}
                    </button>
                    <span
                      onClick={() => onToggleTask(task.id)}
                      className={`font-medium cursor-pointer truncate ${
                        isCompleted ? "line-through text-steelMuted" : "text-white"
                      }`}
                    >
                      #{String(idx + 1).padStart(2, "0")}: {task.title}
                    </span>
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    <span
                      className={`text-[10px] px-1.5 py-0.5 rounded border uppercase font-bold ${getPriorityStyle(
                        task.priority
                      )}`}
                    >
                      PRIO: {task.priority.toUpperCase()}
                    </span>
                    <button
                      onClick={() => onDeleteTask(task.id)}
                      className="text-steelMuted hover:text-crimsonCore transition p-0.5 opacity-60 group-hover:opacity-100 cursor-pointer"
                      title="Delete directive"
                    >
                      <Trash2 size={12} />
                    </button>
                  </div>
                </div>

                {/* Progress bar line */}
                <div className="w-full bg-gray-900 h-1.5 rounded overflow-hidden">
                  <div
                    className={`h-full transition-all duration-300 ${
                      isCompleted ? "bg-cyanGlow w-full" : "bg-heroBlue w-2/3 animate-pulse"
                    }`}
                  />
                </div>
              </div>
            );
          })
        )}
      </div>

      {/* Quick Add Directive Input */}
      <form onSubmit={handleSubmit} className="flex gap-2 pt-2 border-t border-white/5">
        <input
          type="text"
          value={newTitle}
          onChange={(e) => setNewTitle(e.target.value)}
          placeholder="Add new directive or task..."
          className="flex-1 bg-black/70 border border-cyanGlow/35 rounded px-2.5 py-1.5 text-xs text-white placeholder-steelMuted/60 focus:outline-none focus:border-cyanGlow"
        />
        <select
          value={newPriority}
          onChange={(e) => setNewPriority(e.target.value as "low" | "medium" | "high")}
          className="bg-black/70 border border-cyanGlow/35 rounded px-2 py-1.5 text-xs text-cyanGlow font-bold focus:outline-none cursor-pointer"
        >
          <option value="low">LOW</option>
          <option value="medium">MED</option>
          <option value="high">HIGH</option>
        </select>
        <button
          type="submit"
          className="px-3 py-1.5 bg-cyanGlow text-black rounded text-xs font-bold hover:bg-white transition shadow-[0_0_10px_rgba(0,229,255,0.4)] cursor-pointer"
        >
          + ADD
        </button>
      </form>
    </div>
  );
};
