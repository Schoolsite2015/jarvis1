import React, { useEffect, useMemo, useState } from "react";
import {
  Bell,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  CornerDownRight,
  Lightbulb,
  MoreHorizontal,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Search,
  Trash2,
} from "lucide-react";
import { api } from "../api/client";
import { ProactiveSuggestionItem, ScheduledJobItem } from "../types/hud";
import {
  Banner,
  Button,
  Card,
  Checkbox,
  Chip,
  ConfirmDialog,
  Drawer,
  EmptyState,
  Input,
  Modal,
  Select,
} from "./ui";
import {
  formatKolkataAbsolute,
  formatKolkataRelative,
  formatRunCount,
  formatScheduleType,
  formatSentenceCaseTag,
} from "../utils/format";

const JOB_TYPE_OPTIONS = [
  { value: "reminder", label: "Reminder" },
  { value: "timer", label: "Timer" },
  { value: "alarm", label: "Alarm" },
  { value: "routine", label: "Routine" },
];

const SCHEDULE_TYPE_OPTIONS = [
  { value: "once", label: "One-time (ISO timestamp)" },
  { value: "interval", label: "Interval (seconds)" },
  { value: "cron", label: "Cron (5-field expression)" },
];

const FILTER_OPTIONS = [
  { value: "all", label: "All schedules" },
  { value: "active", label: "Active" },
  { value: "waiting", label: "Waiting for you" },
  { value: "paused", label: "Paused" },
];

const FINISHED_STATES = new Set(["completed", "expired", "cancelled", "done"]);

export const RemindersSchedulerPanel: React.FC = () => {
  const [jobs, setJobs] = useState<ScheduledJobItem[]>([]);
  const [suggestions, setSuggestions] = useState<ProactiveSuggestionItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [searchQuery, setSearchQuery] = useState("");
  const [stateFilter, setStateFilter] = useState("all");
  const [completedOpen, setCompletedOpen] = useState(false);
  const [selectedJob, setSelectedJob] = useState<ScheduledJobItem | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<ScheduledJobItem | null>(null);

  // New Job Form State
  const [showAddModal, setShowAddModal] = useState(false);
  const [newName, setNewName] = useState("");
  const [newJobType, setNewJobType] = useState<"reminder" | "timer" | "alarm" | "routine">("reminder");
  const [newScheduleType, setNewScheduleType] = useState<"once" | "interval" | "cron">("once");
  const [newScheduleExpr, setNewScheduleExpr] = useState("");
  const [newMessage, setNewMessage] = useState("");
  const [newChannels] = useState<string[]>(["hud", "toast"]);
  const [newFollowUp, setNewFollowUp] = useState(true);

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [fetchedJobs, fetchedSuggestions] = await Promise.all([
        api.getSchedulerJobs(),
        api.getProactiveSuggestions(),
      ]);
      setJobs(fetchedJobs);
      setSuggestions(fetchedSuggestions);
    } catch (err: any) {
      setError(err.message || "Failed to load scheduler data.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
    const interval = setInterval(loadData, 10000);
    return () => clearInterval(interval);
  }, []);

  const handleCreateJob = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim() || !newScheduleExpr.trim()) return;

    try {
      await api.createSchedulerJob({
        name: newName.trim(),
        job_type: newJobType,
        schedule_type: newScheduleType,
        schedule_expr: newScheduleExpr.trim(),
        timezone: "Asia/Kolkata",
        message: newMessage.trim(),
        channels: newChannels,
        requires_follow_up: newFollowUp,
      });
      setShowAddModal(false);
      setNewName("");
      setNewScheduleExpr("");
      setNewMessage("");
      loadData();
    } catch (err: any) {
      setError(err.message || "Failed to create scheduled job.");
    }
  };

  const handlePauseResume = async (job: ScheduledJobItem) => {
    try {
      if (job.state === "active") {
        await api.pauseSchedulerJob(job.id);
      } else {
        await api.resumeSchedulerJob(job.id);
      }
      loadData();
    } catch (err: any) {
      setError(err.message || "Failed to toggle job state.");
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    try {
      await api.deleteSchedulerJob(deleteTarget.id);
      if (selectedJob?.id === deleteTarget.id) setSelectedJob(null);
      setDeleteTarget(null);
      loadData();
    } catch (err: any) {
      setError(err.message || "Failed to delete job.");
    }
  };

  const handleSnooze = async (jobId: string, minutes: number) => {
    try {
      await api.snoozeSchedulerJob(jobId, minutes);
      loadData();
    } catch (err: any) {
      setError(err.message || "Failed to snooze job.");
    }
  };

  const handleAcknowledge = async (jobId: string) => {
    try {
      await api.acknowledgeSchedulerJob(jobId);
      loadData();
    } catch (err: any) {
      setError(err.message || "Failed to acknowledge job.");
    }
  };

  const handleTriggerSweep = async () => {
    try {
      await api.triggerProactiveSweep();
      loadData();
    } catch (err: any) {
      setError(err.message || "Failed to trigger proactive sweep.");
    }
  };

  const filteredJobs = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return jobs.filter((job) => {
      if (stateFilter === "active" && job.state !== "active") return false;
      if (stateFilter === "paused" && job.state !== "paused") return false;
      if (
        stateFilter === "waiting" &&
        job.follow_up_state !== "waiting_user_done" &&
        job.follow_up_state !== "snoozed"
      ) {
        return false;
      }
      if (q) {
        const hay = `${job.name} ${job.job_type} ${job.payload?.message || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [jobs, searchQuery, stateFilter]);

  const activeJobs = filteredJobs.filter((j) => !FINISHED_STATES.has(j.state));
  const completedJobs = filteredJobs.filter((j) => FINISHED_STATES.has(j.state));

  const totalActive = jobs.filter((j) => j.state === "active").length;
  const totalWaiting = jobs.filter(
    (j) => j.follow_up_state === "waiting_user_done" || j.follow_up_state === "snoozed"
  ).length;
  const totalCompleted = jobs.filter((j) => FINISHED_STATES.has(j.state)).length;

  const renderJobRow = (job: ScheduledJobItem) => (
    <Card
      key={job.id}
      interactive
      onClick={() => setSelectedJob(job)}
      className="p-4 flex flex-col md:flex-row md:items-center justify-between gap-4"
    >
      <div className="flex-1 min-w-0 space-y-1.5">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-semibold text-sm text-text truncate">{job.name}</span>
          <Chip>{formatSentenceCaseTag(job.job_type)}</Chip>
          <Chip
            tone={
              job.state === "active"
                ? "success"
                : job.state === "paused"
                ? "warning"
                : "neutral"
            }
          >
            {formatSentenceCaseTag(job.state)}
          </Chip>
          {job.follow_up_state === "waiting_user_done" && (
            <Chip tone="warning">Waiting for you</Chip>
          )}
          {job.follow_up_state === "snoozed" && <Chip tone="neutral">Snoozed</Chip>}
        </div>

        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-text-2">
          <span>
            {formatScheduleType(job.schedule_type)}:{" "}
            <code className="font-mono text-text">{job.schedule_expr}</code>
          </span>
          <span title={job.next_run_at ? formatKolkataAbsolute(job.next_run_at) : undefined}>
            Next run:{" "}
            <span className="text-text font-medium">
              {job.next_run_at ? formatKolkataAbsolute(job.next_run_at) : "No next run"}
            </span>
          </span>
          <span className="text-text-3">{formatRunCount(job.fire_count)}</span>
        </div>

        {job.payload?.message && (
          <p className="text-text-2 text-xs italic">“{job.payload.message}”</p>
        )}
        {job.linked_workflow_id && (
          <Chip>Workflow: {job.linked_workflow_id}</Chip>
        )}
      </div>

      <div
        className="flex items-center gap-2 shrink-0"
        onClick={(e) => e.stopPropagation()}
      >
        {job.follow_up_state === "waiting_user_done" || job.follow_up_state === "snoozed" ? (
          <>
            <Button
              variant="primary"
              size="sm"
              onClick={() => handleAcknowledge(job.id)}
              className="gap-1.5"
            >
              <CheckCircle2 size={14} aria-hidden="true" />
              Mark done
            </Button>
            <Button variant="secondary" size="sm" onClick={() => handleSnooze(job.id, 15)}>
              Snooze 15m
            </Button>
          </>
        ) : (
          <Button
            variant="secondary"
            size="sm"
            onClick={() => handlePauseResume(job)}
            title={job.state === "active" ? "Pause" : "Resume"}
            aria-label={job.state === "active" ? `Pause ${job.name}` : `Resume ${job.name}`}
            className="gap-1.5"
          >
            {job.state === "active" ? <Pause size={14} /> : <Play size={14} />}
            {job.state === "active" ? "Pause" : "Resume"}
          </Button>
        )}
        <Button
          variant="ghost"
          size="sm"
          onClick={() => setSelectedJob(job)}
          aria-label={`Details for ${job.name}`}
          title="Inspect & manage"
        >
          <MoreHorizontal size={15} />
        </Button>
      </div>
    </Card>
  );

  return (
    <div className="flex flex-col h-full overflow-y-auto space-y-5 p-1">
      {/* Header strip */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="p-2.5 rounded-[12px] bg-surface-2 border border-line text-text">
            <Clock className="w-5 h-5" aria-hidden="true" />
          </div>
          <div>
            <h2 className="font-display text-lg font-bold text-text">
              Scheduled reminders & routines
            </h2>
            <p className="text-xs text-text-3">
              Persistent cron, timers, and reminders (Asia/Kolkata timezone)
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button variant="secondary" size="sm" onClick={handleTriggerSweep} className="gap-1.5">
            <Lightbulb size={14} aria-hidden="true" />
            Proactive sweep
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={loadData}
            disabled={loading}
            aria-label="Refresh schedules"
            title="Refresh schedules"
          >
            <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
          </Button>
          <Button
            variant="primary"
            size="sm"
            onClick={() => setShowAddModal(true)}
            className="gap-1.5"
          >
            <Plus size={14} aria-hidden="true" />
            New schedule
          </Button>
        </div>
      </div>

      {error && (
        <Banner
          tone="danger"
          action={
            <Button variant="ghost" size="sm" onClick={() => setError(null)}>
              Dismiss
            </Button>
          }
        >
          {error}
        </Banner>
      )}

      {/* Summary strip */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <Card className="p-3.5 space-y-1">
          <span className="text-xs text-text-3">Active schedules</span>
          <div className="font-mono text-2xl font-semibold text-text tabular-nums">
            {totalActive}
          </div>
        </Card>
        <Card className="p-3.5 space-y-1">
          <span className="text-xs text-text-3">Waiting for follow-up</span>
          <div className="font-mono text-2xl font-semibold text-warning tabular-nums">
            {totalWaiting}
          </div>
        </Card>
        <Card className="p-3.5 space-y-1">
          <span className="text-xs text-text-3">Completed or archived</span>
          <div className="font-mono text-2xl font-semibold text-text-2 tabular-nums">
            {totalCompleted}
          </div>
        </Card>
      </div>

      {/* Filter bar */}
      <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-center">
        <div className="md:col-span-8">
          <Input
            aria-label="Search schedules"
            placeholder="Filter reminders, routines, or messages..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            leadingIcon={<Search size={15} />}
          />
        </div>
        <div className="md:col-span-4">
          <Select
            ariaLabel="Filter schedules by status"
            value={stateFilter}
            onChange={setStateFilter}
            options={FILTER_OPTIONS}
          />
        </div>
      </div>

      {/* Proactive Suggestions */}
      {suggestions.length > 0 && (
        <Banner tone="warning" title={`Proactive intelligence (${suggestions.length} suggestions)`}>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 mt-2">
            {suggestions.map((sug) => (
              <div
                key={sug.id}
                className="p-3 rounded-[12px] bg-surface-1 border border-line text-xs space-y-1"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-text">{sug.title}</span>
                  <Chip>{formatSentenceCaseTag(sug.category)}</Chip>
                </div>
                <p className="text-text-2">{sug.message}</p>
                <div className="flex items-center gap-1 text-text-3">
                  <CornerDownRight size={12} className="text-warning shrink-0" />
                  <span>Recommendation: {sug.suggested_action}</span>
                </div>
              </div>
            ))}
          </div>
        </Banner>
      )}

      {/* Jobs list */}
      <div className="space-y-3">
        {filteredJobs.length === 0 ? (
          <EmptyState
            icon={<Bell size={22} />}
            title="No scheduled routines or reminders active"
            help="Create a one-time reminder, interval timer, or cron routine using New schedule above."
          />
        ) : (
          <>
            {activeJobs.map(renderJobRow)}

            {completedJobs.length > 0 && (
              <div className="pt-2 space-y-2">
                <button
                  type="button"
                  aria-expanded={completedOpen}
                  onClick={() => setCompletedOpen(!completedOpen)}
                  className="inline-flex items-center gap-1.5 text-xs font-medium text-text-2 hover:text-text cursor-pointer"
                >
                  {completedOpen ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
                  <span>Completed ({completedJobs.length})</span>
                </button>
                {completedOpen && <div className="space-y-2.5">{completedJobs.map(renderJobRow)}</div>}
              </div>
            )}
          </>
        )}
      </div>

      {/* Detail Drawer */}
      <Drawer
        open={!!selectedJob}
        onClose={() => setSelectedJob(null)}
        title={selectedJob?.name || "Schedule details"}
      >
        {selectedJob && (
          <div className="space-y-4 text-sm">
            <div className="flex flex-wrap gap-2">
              <Chip>{formatSentenceCaseTag(selectedJob.job_type)}</Chip>
              <Chip tone={selectedJob.state === "active" ? "success" : "neutral"}>
                {formatSentenceCaseTag(selectedJob.state)}
              </Chip>
              {selectedJob.follow_up_state && (
                <Chip tone="warning">{formatSentenceCaseTag(selectedJob.follow_up_state)}</Chip>
              )}
            </div>

            <Card className="space-y-2.5 text-xs">
              <div className="flex justify-between gap-2">
                <span className="text-text-3">Recurrence</span>
                <span className="text-text font-medium">
                  {formatScheduleType(selectedJob.schedule_type)} ({selectedJob.schedule_expr})
                </span>
              </div>
              <div className="flex justify-between gap-2">
                <span className="text-text-3">Next run</span>
                <span className="text-text">
                  {selectedJob.next_run_at
                    ? `${formatKolkataAbsolute(selectedJob.next_run_at)} (${formatKolkataRelative(selectedJob.next_run_at)})`
                    : "No next run"}
                </span>
              </div>
              <div className="flex justify-between gap-2">
                <span className="text-text-3">History</span>
                <span className="text-text">{formatRunCount(selectedJob.fire_count)}</span>
              </div>
              <div className="flex justify-between gap-2">
                <span className="text-text-3">Timezone</span>
                <span className="text-text">{selectedJob.timezone || "Asia/Kolkata"}</span>
              </div>
            </Card>

            {selectedJob.payload?.message && (
              <div className="space-y-1">
                <span className="text-xs font-medium text-text-3">Reminder message</span>
                <p className="rounded-[12px] bg-surface-2 border border-line p-3 text-xs text-text">
                  {selectedJob.payload.message}
                </p>
              </div>
            )}

            <div className="flex flex-wrap gap-2 pt-2 border-t border-line">
              {selectedJob.follow_up_state === "waiting_user_done" ||
              selectedJob.follow_up_state === "snoozed" ? (
                <>
                  <Button variant="primary" size="sm" onClick={() => handleAcknowledge(selectedJob.id)}>
                    Mark done
                  </Button>
                  <Button variant="secondary" size="sm" onClick={() => handleSnooze(selectedJob.id, 15)}>
                    Snooze 15m
                  </Button>
                </>
              ) : (
                <Button variant="secondary" size="sm" onClick={() => handlePauseResume(selectedJob)}>
                  {selectedJob.state === "active" ? "Pause schedule" : "Resume schedule"}
                </Button>
              )}
              <Button
                variant="danger"
                size="sm"
                onClick={() => setDeleteTarget(selectedJob)}
                className="gap-1.5 ml-auto"
              >
                <Trash2 size={14} aria-hidden="true" />
                Delete schedule
              </Button>
            </div>
          </div>
        )}
      </Drawer>

      {/* Delete Confirmation */}
      <ConfirmDialog
        open={!!deleteTarget}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={handleConfirmDelete}
        title="Delete scheduled item"
        description="This permanently removes the schedule from the Asia/Kolkata job queue."
        targetName={deleteTarget?.name}
        confirmLabel="Delete schedule"
      />

      {/* Create Schedule Modal */}
      <Modal open={showAddModal} onClose={() => setShowAddModal(false)} title="Create new schedule" size="md">
        <form onSubmit={handleCreateJob} className="space-y-4">
          <Input
            label="Name"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="e.g. Study break or morning review"
            required
          />

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Select
              label="Type"
              ariaLabel="Schedule item type"
              value={newJobType}
              onChange={(val) => setNewJobType(val as any)}
              options={JOB_TYPE_OPTIONS}
            />
            <Select
              label="Schedule recurrence"
              ariaLabel="Schedule recurrence"
              value={newScheduleType}
              onChange={(val) => setNewScheduleType(val as any)}
              options={SCHEDULE_TYPE_OPTIONS}
            />
          </div>

          <Input
            label={`Expression (${
              newScheduleType === "once"
                ? "YYYY-MM-DDTHH:MM:SS"
                : newScheduleType === "interval"
                ? "seconds"
                : "*/15 * * * *"
            })`}
            value={newScheduleExpr}
            onChange={(e) => setNewScheduleExpr(e.target.value)}
            placeholder={
              newScheduleType === "once"
                ? new Date(Date.now() + 3600000).toISOString().slice(0, 19)
                : newScheduleType === "interval"
                ? "1800"
                : "0 8 * * 1-5"
            }
            className="font-mono"
            required
          />

          <Input
            label="Alert message"
            value={newMessage}
            onChange={(e) => setNewMessage(e.target.value)}
            placeholder="Notification text displayed when due"
          />

          <Checkbox
            id="followUp"
            checked={newFollowUp}
            onChange={setNewFollowUp}
            label="Require follow-up until you mark it done"
          />

          <div className="flex justify-end gap-2 pt-3 border-t border-line">
            <Button type="button" variant="secondary" onClick={() => setShowAddModal(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary">
              Create schedule
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
