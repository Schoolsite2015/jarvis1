import React, { useState } from "react";
import { CheckSquare, Square, Trash2, Plus, Clock } from "lucide-react";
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
        return {
          color: "#f87171",
          border: "1px solid rgba(239, 68, 68, 0.4)",
          background: "rgba(239, 68, 68, 0.12)",
        };
      case "low":
        return {
          color: "#38bdf8",
          border: "1px solid rgba(56, 189, 248, 0.3)",
          background: "rgba(56, 189, 248, 0.1)",
        };
      case "medium":
      default:
        return {
          color: "#fbbf24",
          border: "1px solid rgba(245, 158, 11, 0.3)",
          background: "rgba(245, 158, 11, 0.1)",
        };
    }
  };

  return (
    <div
      className="hud-panel"
      style={{
        display: "flex",
        flexDirection: "column",
        height: "100%",
        minHeight: "260px",
        overflow: "hidden",
      }}
    >
      {/* Panel Header */}
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          padding: "0.75rem 1.25rem",
          borderBottom: "1px solid rgba(0, 240, 255, 0.15)",
          backgroundColor: "rgba(10, 14, 23, 0.6)",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
          <CheckSquare size={16} color="#00f0ff" />
          <span style={{ fontSize: "0.85rem", fontWeight: 700, letterSpacing: "1px", color: "#e2e8f0" }}>
            DIRECTIVES & TASKS
          </span>
        </div>
        <span
          style={{
            fontSize: "0.65rem",
            color: pendingCount > 0 ? "#00f0ff" : "#10b981",
            padding: "0.2rem 0.5rem",
            borderRadius: "4px",
            backgroundColor: pendingCount > 0 ? "rgba(0, 240, 255, 0.1)" : "rgba(16, 185, 129, 0.1)",
            border: `1px solid ${pendingCount > 0 ? "rgba(0, 240, 255, 0.3)" : "rgba(16, 185, 129, 0.3)"}`,
            fontWeight: 600,
            letterSpacing: "0.5px",
          }}
        >
          {pendingCount} PENDING / {tasks.length} TOTAL
        </span>
      </div>

      {/* Quick Add Form */}
      <form
        onSubmit={handleSubmit}
        style={{
          display: "flex",
          gap: "0.5rem",
          padding: "0.75rem 1rem",
          borderBottom: "1px solid rgba(0, 240, 255, 0.1)",
          backgroundColor: "rgba(15, 23, 42, 0.4)",
        }}
      >
        <input
          type="text"
          value={newTitle}
          onChange={(e) => setNewTitle(e.target.value)}
          placeholder="Add new directive or task..."
          style={{
            flex: 1,
            backgroundColor: "rgba(0, 0, 0, 0.4)",
            border: "1px solid rgba(0, 240, 255, 0.2)",
            borderRadius: "4px",
            padding: "0.4rem 0.75rem",
            color: "#e2e8f0",
            fontSize: "0.8rem",
            outline: "none",
          }}
        />
        <select
          value={newPriority}
          onChange={(e) => setNewPriority(e.target.value as "low" | "medium" | "high")}
          style={{
            backgroundColor: "rgba(0, 0, 0, 0.4)",
            border: "1px solid rgba(0, 240, 255, 0.2)",
            borderRadius: "4px",
            padding: "0.4rem 0.5rem",
            color: "#94a3b8",
            fontSize: "0.75rem",
            outline: "none",
            cursor: "pointer",
          }}
        >
          <option value="low">LOW</option>
          <option value="medium">MED</option>
          <option value="high">HIGH</option>
        </select>
        <button
          type="submit"
          disabled={!newTitle.trim()}
          style={{
            backgroundColor: newTitle.trim() ? "rgba(0, 240, 255, 0.15)" : "rgba(100, 116, 139, 0.1)",
            border: `1px solid ${newTitle.trim() ? "#00f0ff" : "rgba(100, 116, 139, 0.3)"}`,
            borderRadius: "4px",
            padding: "0.4rem 0.75rem",
            color: newTitle.trim() ? "#00f0ff" : "#64748b",
            fontSize: "0.75rem",
            fontWeight: 600,
            cursor: newTitle.trim() ? "pointer" : "not-allowed",
            display: "flex",
            alignItems: "center",
            gap: "0.3rem",
            transition: "all 0.2s ease",
          }}
        >
          <Plus size={14} />
          <span>ADD</span>
        </button>
      </form>

      {/* Task List */}
      <div
        style={{
          flex: 1,
          overflowY: "auto",
          padding: "0.5rem",
          display: "flex",
          flexDirection: "column",
          gap: "0.4rem",
        }}
      >
        {tasks.length === 0 ? (
          <div
            style={{
              padding: "2rem 1rem",
              textAlign: "center",
              color: "#64748b",
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              gap: "0.5rem",
            }}
          >
            <Clock size={28} color="#334155" />
            <span style={{ fontSize: "0.8rem", color: "#94a3b8", fontWeight: 500 }}>
              No directives pending
            </span>
            <span style={{ fontSize: "0.7rem", maxWidth: "260px" }}>
              Add a directive above or ask JARVIS directly to schedule reminders and tasks.
            </span>
          </div>
        ) : (
          tasks.map((task) => {
            const isCompleted = task.status === "completed";
            const pStyle = getPriorityStyle(task.priority);

            return (
              <div
                key={task.id}
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  padding: "0.5rem 0.75rem",
                  backgroundColor: isCompleted ? "rgba(15, 23, 42, 0.25)" : "rgba(15, 23, 42, 0.6)",
                  border: `1px solid ${isCompleted ? "rgba(255, 255, 255, 0.05)" : "rgba(0, 240, 255, 0.15)"}`,
                  borderRadius: "4px",
                  transition: "all 0.15s ease",
                  opacity: isCompleted ? 0.6 : 1,
                }}
              >
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: "0.6rem",
                    flex: 1,
                    minWidth: 0,
                    cursor: "pointer",
                  }}
                  onClick={() => onToggleTask(task.id)}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      onToggleTask(task.id);
                    }
                  }}
                >
                  {isCompleted ? (
                    <CheckSquare size={16} color="#10b981" />
                  ) : (
                    <Square size={16} color="#64748b" />
                  )}
                  <span
                    style={{
                      fontSize: "0.8rem",
                      color: isCompleted ? "#64748b" : "#e2e8f0",
                      textDecoration: isCompleted ? "line-through" : "none",
                      whiteSpace: "nowrap",
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                    }}
                  >
                    {task.title}
                  </span>
                </div>

                <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                  <span
                    style={{
                      fontSize: "0.6rem",
                      fontWeight: 700,
                      padding: "0.15rem 0.35rem",
                      borderRadius: "3px",
                      textTransform: "uppercase",
                      ...pStyle,
                    }}
                  >
                    {task.priority}
                  </span>
                  <button
                    onClick={() => onDeleteTask(task.id)}
                    title="Delete Task"
                    style={{
                      background: "transparent",
                      border: "none",
                      color: "#64748b",
                      cursor: "pointer",
                      padding: "0.2rem",
                      display: "flex",
                      alignItems: "center",
                      borderRadius: "3px",
                    }}
                    onMouseEnter={(e) => (e.currentTarget.style.color = "#f87171")}
                    onMouseLeave={(e) => (e.currentTarget.style.color = "#64748b")}
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};

export default TasksPanel;
