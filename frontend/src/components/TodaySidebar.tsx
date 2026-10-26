import React, { useState } from "react";
import {
  Calendar,
  Clock,
  GraduationCap,
  Sun,
  ChevronRight,
  ChevronLeft,
  Sparkles,
  ExternalLink,
} from "lucide-react";
import { ScheduledJobItem, TaskItem } from "../types/hud";

interface TodaySidebarProps {
  tasks: TaskItem[];
  scheduledJobs?: ScheduledJobItem[];
  assignments?: any[];
  briefing?: any;
  onGenerateBriefing: () => Promise<void>;
  onNavigateSection: (section: string, subTab?: string) => void;
  isCollapsed: boolean;
  onToggleCollapse: () => void;
}

export const TodaySidebar: React.FC<TodaySidebarProps> = ({
  tasks,
  scheduledJobs = [],
  assignments = [],
  briefing,
  onGenerateBriefing,
  onNavigateSection,
  isCollapsed,
  onToggleCollapse,
}) => {
  const [isGenerating, setIsGenerating] = useState(false);

  const handleGenerate = async () => {
    setIsGenerating(true);
    try {
      await onGenerateBriefing();
    } finally {
      setIsGenerating(false);
    }
  };

  if (isCollapsed) {
    return (
      <div className="w-10 bg-panelDark/80 border-l border-cyanGlow/20 flex flex-col items-center py-4 space-y-4">
        <button
          onClick={onToggleCollapse}
          className="p-1.5 rounded hover:bg-cyanGlow/20 text-cyanGlow transition cursor-pointer"
          title="Expand Today Sidebar"
          aria-label="Expand Today Column"
        >
          <ChevronLeft size={18} />
        </button>
        <span className="text-[11px] font-mono text-steelMuted tracking-widest uppercase [writing-mode:vertical-lr] rotate-180">
          TODAY
        </span>
      </div>
    );
  }

  // Active / upcoming reminders
  const upcomingReminders = [
    ...scheduledJobs.filter((job) => job.state === "active").map((job) => ({id: job.id, title: job.name, due_at: job.next_run_at})),
    ...tasks.filter((t) => t.status === "pending"),
  ].slice(0, 4);

  // Due this week assignments
  const dueThisWeek = assignments.filter((a) => a.status === "pending").slice(0, 4);

  return (
    <aside
      className="w-72 bg-panelDark/95 border-l border-cyanGlow/20 flex flex-col h-full font-mono text-xs select-none p-4 space-y-5 overflow-y-auto shrink-0"
      aria-label="Today Overview"
    >
      {/* Header */}
      <div className="flex items-center justify-between border-b border-cyanGlow/20 pb-2.5">
        <div className="flex items-center gap-2">
          <Calendar size={16} className="text-cyanGlow" />
          <h2 className="text-sm font-bold text-white tracking-wider uppercase">Today</h2>
        </div>
        <button
          onClick={onToggleCollapse}
          className="p-1 rounded hover:bg-cyanGlow/20 text-steelMuted hover:text-cyanGlow transition cursor-pointer"
          title="Collapse Sidebar"
          aria-label="Collapse Today Column"
        >
          <ChevronRight size={16} />
        </button>
      </div>

      {/* Morning Briefing Widget */}
      <div className="p-3 rounded-lg bg-black/60 border border-cyanGlow/25 space-y-2.5">
        <div className="flex items-center justify-between">
          <span className="font-semibold text-white flex items-center gap-1.5 text-xs">
            <Sun size={14} className="text-amber-400" />
            Daily Briefing
          </span>
          <button
            onClick={handleGenerate}
            disabled={isGenerating}
            className="px-2 py-0.5 rounded bg-cyanGlow/20 border border-cyanGlow/40 text-cyanGlow hover:bg-cyanGlow/30 text-[11px] font-semibold flex items-center gap-1 transition cursor-pointer disabled:opacity-50"
          >
            <Sparkles size={11} className={isGenerating ? "animate-spin" : ""} />
            <span>{isGenerating ? "Synthesizing..." : "Generate"}</span>
          </button>
        </div>

        {briefing?.sections?.weather ? (
          <div className="space-y-1 text-steelMuted text-xs">
            <div className="text-white font-medium">{briefing.sections.weather.content}</div>
            <div className="text-[10px] text-cyanGlow/80 truncate">
              {briefing.sections.weather.source}
            </div>
          </div>
        ) : (
          <p className="text-[11px] text-steelMuted leading-relaxed">
            Generate your morning synthesis of weather, pending tasks, and academic deadlines.
          </p>
        )}
      </div>

      {/* Next Reminders */}
      <div className="space-y-2">
        <div className="flex items-center justify-between text-xs text-steelMuted">
          <span className="font-semibold text-white flex items-center gap-1.5">
            <Clock size={13} className="text-cyanGlow" />
            Next Reminders
          </span>
          <button
            onClick={() => onNavigateSection("tasks", "scheduler")}
            className="text-[11px] text-cyanGlow hover:underline flex items-center gap-0.5 cursor-pointer"
          >
            <span>View All</span>
            <ExternalLink size={10} />
          </button>
        </div>

        {upcomingReminders.length > 0 ? (
          <div className="space-y-1.5">
            {upcomingReminders.map((r) => (
              <div
                key={r.id}
                className="p-2 rounded bg-black/50 border border-white/5 space-y-0.5"
              >
                <div className="text-white text-xs font-medium truncate">{r.title}</div>
                {r.due_at && (
                  <div className="text-[10px] text-steelMuted">
                    Due: {new Date(r.due_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                  </div>
                )}
              </div>
            ))}
          </div>
        ) : (
          <div className="p-3 rounded bg-black/40 border border-dashed border-white/10 text-center text-steelMuted text-xs">
            No upcoming reminders
          </div>
        )}
      </div>

      {/* Due This Week */}
      <div className="space-y-2">
        <div className="flex items-center justify-between text-xs text-steelMuted">
          <span className="font-semibold text-white flex items-center gap-1.5">
            <GraduationCap size={14} className="text-cyanGlow" />
            Due This Week
          </span>
          <button
            onClick={() => onNavigateSection("tasks", "student")}
            className="text-[11px] text-cyanGlow hover:underline flex items-center gap-0.5 cursor-pointer"
          >
            <span>Tracker</span>
            <ExternalLink size={10} />
          </button>
        </div>

        {dueThisWeek.length > 0 ? (
          <div className="space-y-1.5">
            {dueThisWeek.map((a) => (
              <div
                key={a.id}
                className="p-2 rounded bg-black/50 border border-white/5 space-y-0.5"
              >
                <div className="flex items-center justify-between">
                  <span className="text-white text-xs font-medium truncate">{a.title}</span>
                  <span className="text-[10px] px-1 rounded bg-heroBlue/20 text-heroBlue uppercase">
                    {a.course || "Course"}
                  </span>
                </div>
                {a.due_at && (
                  <div className="text-[10px] text-steelMuted">
                    {new Date(a.due_at).toLocaleDateString()}
                  </div>
                )}
              </div>
            ))}
          </div>
        ) : (
          <div className="p-3 rounded bg-black/40 border border-dashed border-white/10 text-center text-steelMuted text-xs">
            No assignments due this week
          </div>
        )}
      </div>
    </aside>
  );
};
