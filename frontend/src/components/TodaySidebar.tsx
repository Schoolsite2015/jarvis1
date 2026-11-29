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
import { Button, Chip } from "./ui";
import { formatKolkataRelative } from "../utils/format";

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
      <div className="w-10 bg-surface-1 border-l border-line flex flex-col items-center py-4 space-y-4">
        <button
          onClick={onToggleCollapse}
          className="p-1.5 rounded-md hover:bg-surface-2 text-text-2 transition cursor-pointer"
          title="Expand Today Sidebar"
          aria-label="Expand Today Column"
        >
          <ChevronLeft size={18} />
        </button>
        <span className="text-xs font-sans font-semibold text-text-3 tracking-widest [writing-mode:vertical-lr] rotate-180">
          Today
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
      className="w-72 bg-surface-1 border-l border-line flex flex-col h-full text-xs select-none p-4 space-y-5 overflow-y-auto shrink-0"
      aria-label="Today Overview"
    >
      {/* Header */}
      <div className="flex items-center justify-between border-b border-line pb-2.5">
        <div className="flex items-center gap-2">
          <Calendar size={16} className="text-text-2" />
          <h2 className="text-sm font-semibold text-text">Today</h2>
        </div>
        <button
          onClick={onToggleCollapse}
          className="p-1 rounded-md hover:bg-surface-2 text-text-3 hover:text-text-2 transition cursor-pointer"
          title="Collapse Sidebar"
          aria-label="Collapse Today Column"
        >
          <ChevronRight size={16} />
        </button>
      </div>

      {/* Morning Briefing Widget */}
      <div className="p-3 rounded-lg bg-surface-2 border border-line space-y-2.5">
        <div className="flex items-center justify-between">
          <span className="font-semibold text-text flex items-center gap-1.5 text-xs">
            <Sun size={14} className="text-warning" />
            Daily Briefing
          </span>
          <Button
            variant="ghost"
            size="sm"
            onClick={handleGenerate}
            disabled={isGenerating}
            className="text-xs gap-1"
          >
            <Sparkles size={11} className={isGenerating ? "animate-spin" : ""} />
            {isGenerating ? "Synthesizing..." : "Generate"}
          </Button>
        </div>

        {briefing?.sections?.weather ? (
          <div className="space-y-1 text-text-2 text-xs">
            <div className="text-text font-medium">{briefing.sections.weather.content}</div>
            <div className="text-xs text-text-3 truncate">
              {briefing.sections.weather.source}
            </div>
          </div>
        ) : (
          <p className="text-xs text-text-3 leading-relaxed">
            Generate your morning synthesis of weather, pending tasks, and academic deadlines.
          </p>
        )}
      </div>

      {/* Next Reminders */}
      <div className="space-y-2">
        <div className="flex items-center justify-between text-xs text-text-2">
          <span className="font-semibold text-text flex items-center gap-1.5">
            <Clock size={13} className="text-text-2" />
            Next reminders
          </span>
          <button
            onClick={() => onNavigateSection("tasks", "scheduler")}
            className="text-xs text-text-2 hover:text-text hover:underline flex items-center gap-0.5 cursor-pointer"
          >
            <span>View all</span>
            <ExternalLink size={10} />
          </button>
        </div>

        {upcomingReminders.length > 0 ? (
          <div className="space-y-1.5">
            {upcomingReminders.map((r) => (
              <div
                key={r.id}
                className="p-2 rounded-md bg-surface-2 border border-line space-y-0.5"
              >
                <div className="text-text text-xs font-medium truncate">{r.title}</div>
                {r.due_at && (
                  <div className="text-xs text-text-3">
                    Due: {formatKolkataRelative(r.due_at)}
                  </div>
                )}
              </div>
            ))}
          </div>
        ) : (
          <div className="p-3 rounded-md bg-surface-2 border border-dashed border-line text-center text-text-3 text-xs">
            No upcoming reminders
          </div>
        )}
      </div>

      {/* Due This Week */}
      <div className="space-y-2">
        <div className="flex items-center justify-between text-xs text-text-2">
          <span className="font-semibold text-text flex items-center gap-1.5">
            <GraduationCap size={14} className="text-text-2" />
            Due this week
          </span>
          <button
            onClick={() => onNavigateSection("tasks", "student")}
            className="text-xs text-text-2 hover:text-text hover:underline flex items-center gap-0.5 cursor-pointer"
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
                className="p-2 rounded-md bg-surface-2 border border-line space-y-0.5"
              >
                <div className="flex items-center justify-between">
                  <span className="text-text text-xs font-medium truncate">{a.title}</span>
                  <Chip>
                    {a.course || "Course"}
                  </Chip>
                </div>
                {a.due_at && (
                  <div className="text-xs text-text-3">
                    {formatKolkataRelative(a.due_at)}
                  </div>
                )}
              </div>
            ))}
          </div>
        ) : (
          <div className="p-3 rounded-md bg-surface-2 border border-dashed border-line text-center text-text-3 text-xs">
            No assignments due this week
          </div>
        )}
      </div>
    </aside>
  );
};
