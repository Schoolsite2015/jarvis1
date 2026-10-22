import React, { useState, useEffect } from "react";
import {
  AlertTriangle,
  Bell,
  CheckCircle2,
  Clock,
  CornerDownRight,
  Lightbulb,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Trash2,
} from "lucide-react";
import { api } from "../api/client";
import { ScheduledJobItem, ProactiveSuggestionItem } from "../types/hud";

export const RemindersSchedulerPanel: React.FC = () => {
  const [jobs, setJobs] = useState<ScheduledJobItem[]>([]);
  const [suggestions, setSuggestions] = useState<ProactiveSuggestionItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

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

  const handleDelete = async (jobId: string) => {
    try {
      await api.deleteSchedulerJob(jobId);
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

  return (
    <div className="flex flex-col h-full bg-slate-900 text-slate-100 p-6 overflow-y-auto">
      {/* Header */}
      <div className="flex items-center justify-between pb-4 border-b border-slate-800 mb-6">
        <div className="flex items-center space-x-3">
          <div className="p-2 bg-indigo-500/10 rounded-lg border border-indigo-500/20 text-indigo-400">
            <Clock className="w-6 h-6" />
          </div>
          <div>
            <h2 className="text-xl font-bold tracking-wider text-slate-100 uppercase">
              Autonomous Scheduler & Routines
            </h2>
            <p className="text-xs text-slate-400">
              Persistent cron, timers & reminders (Asia/Kolkata timezone)
            </p>
          </div>
        </div>
        <div className="flex items-center space-x-2">
          <button
            onClick={handleTriggerSweep}
            className="flex items-center space-x-1.5 px-3 py-1.5 rounded bg-amber-500/10 border border-amber-500/30 text-amber-300 hover:bg-amber-500/20 text-xs font-medium transition"
          >
            <Lightbulb className="w-3.5 h-3.5" />
            <span>Proactive Sweep</span>
          </button>
          <button
            onClick={loadData}
            disabled={loading}
            aria-label="Refresh schedules"
            title="Refresh schedules"
            className="p-1.5 rounded bg-slate-800 border border-slate-700 text-slate-300 hover:text-white transition cursor-pointer"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
          </button>
          <button
            onClick={() => setShowAddModal(true)}
            className="flex items-center space-x-1.5 px-3 py-1.5 rounded bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold shadow-lg shadow-indigo-600/20 transition"
          >
            <Plus className="w-4 h-4" />
            <span>New Schedule</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="mb-4 p-3 bg-red-950/50 border border-red-500/30 rounded text-red-200 text-xs flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <AlertTriangle className="w-4 h-4 text-red-400" />
            <span>{error}</span>
          </div>
          <button onClick={() => setError(null)} className="text-red-400 hover:text-white">✕</button>
        </div>
      )}

      {/* Proactive Suggestions Section */}
      {suggestions.length > 0 && (
        <div className="mb-6 p-4 bg-amber-950/20 border border-amber-500/30 rounded-xl">
          <div className="flex items-center justify-between mb-2">
            <div className="flex items-center space-x-2 text-amber-400 font-semibold text-xs uppercase tracking-wider">
              <Lightbulb className="w-4 h-4" />
              <span>Proactive Intelligence ({suggestions.length} suggestions)</span>
            </div>
            <span className="text-[10px] text-amber-500/70">Read-Only Advisory</span>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2 mt-2">
            {suggestions.map((sug) => (
              <div
                key={sug.id}
                className="p-2.5 bg-slate-800/80 border border-amber-500/20 rounded-lg text-xs"
              >
                <div className="flex items-center justify-between mb-1">
                  <span className="font-semibold text-amber-300">{sug.title}</span>
                  <span className="text-[10px] px-1.5 py-0.5 rounded uppercase tracking-wider bg-slate-700 text-slate-300">
                    {sug.category}
                  </span>
                </div>
                <p className="text-slate-300 text-[11px] mb-1.5">{sug.message}</p>
                <div className="flex items-center space-x-1 text-[10px] text-slate-400 italic">
                  <CornerDownRight className="w-3 h-3 text-amber-400" />
                  <span>Recommendation: {sug.suggested_action}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Jobs List */}
      <div className="space-y-3">
        {jobs.length === 0 ? (
          <div className="text-center py-12 text-slate-300 border border-dashed border-slate-700 rounded-xl">
            <Bell className="w-10 h-10 mx-auto mb-2 opacity-50" />
            <p className="text-sm font-medium">No scheduled routines or reminders active.</p>
            <p className="text-xs text-slate-400 mt-1">Create one using the button above.</p>
          </div>
        ) : (
          jobs.map((job) => (
            <div
              key={job.id}
              className="p-4 bg-slate-800/40 border border-slate-700/60 rounded-xl flex flex-col md:flex-row md:items-center justify-between gap-4 hover:border-slate-600 transition"
            >
              <div className="flex-1 min-w-0">
                <div className="flex items-center space-x-2 mb-1">
                  <span className="font-semibold text-sm text-slate-100 truncate">{job.name}</span>
                  <span className="text-[10px] px-2 py-0.5 rounded uppercase font-mono tracking-wider bg-slate-700 text-slate-300">
                    {job.job_type}
                  </span>
                  <span
                    className={`text-[10px] px-2 py-0.5 rounded uppercase font-mono tracking-wider ${
                      job.state === "active"
                        ? "bg-emerald-500/10 text-emerald-400 border border-emerald-500/30"
                        : job.state === "paused"
                        ? "bg-amber-500/10 text-amber-400 border border-amber-500/30"
                        : "bg-slate-700 text-slate-400"
                    }`}
                  >
                    {job.state}
                  </span>
                  {job.follow_up_state === "waiting_user_done" && (
                    <span className="text-[10px] px-2 py-0.5 rounded font-bold uppercase bg-amber-500/20 text-amber-300 border border-amber-500/40 animate-pulse">
                      Waiting for you
                    </span>
                  )}
                  {job.follow_up_state === "snoozed" && (
                    <span className="text-[10px] px-2 py-0.5 rounded uppercase bg-blue-500/20 text-blue-300 border border-blue-500/40">
                      Snoozed
                    </span>
                  )}
                </div>

                <div className="text-xs text-slate-400 space-y-0.5">
                  <div className="flex items-center space-x-4">
                    <span>
                      Schedule: <code className="text-indigo-300 font-mono">{job.schedule_type} ({job.schedule_expr})</code>
                    </span>
                    <span>
                      Next Run: <span className="text-slate-200 font-mono">{job.next_run_at ? new Date(job.next_run_at).toLocaleString() : "None"}</span>
                    </span>
                    <span>Fired: {job.fire_count} times</span>
                  </div>
                  {job.payload?.message && (
                    <p className="text-slate-300 text-xs italic mt-1">"{job.payload.message}"</p>
                  )}
                  {job.linked_workflow_id && (
                    <span className="inline-block mt-1 text-[10px] px-1.5 py-0.5 rounded bg-indigo-950 text-indigo-300 border border-indigo-700/50">
                      Workflow: {job.linked_workflow_id}
                    </span>
                  )}
                </div>
              </div>

              {/* Action Buttons */}
              <div className="flex items-center space-x-2 shrink-0">
                {job.follow_up_state === "waiting_user_done" || job.follow_up_state === "snoozed" ? (
                  <>
                    <button
                      onClick={() => handleAcknowledge(job.id)}
                      className="flex items-center space-x-1 px-2.5 py-1 rounded bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-medium transition"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      <span>Mark Done</span>
                    </button>
                    <button
                      onClick={() => handleSnooze(job.id, 15)}
                      className="px-2 py-1 rounded bg-slate-700 hover:bg-slate-600 text-slate-200 text-xs transition"
                    >
                      Snooze 15m
                    </button>
                  </>
                ) : (
                  <button
                    onClick={() => handlePauseResume(job)}
                    className="p-1.5 rounded bg-slate-700 hover:bg-slate-600 text-slate-200 transition"
                    title={job.state === "active" ? "Pause" : "Resume"}
                  >
                    {job.state === "active" ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4" />}
                  </button>
                )}
                <button
                  onClick={() => handleDelete(job.id)}
                  className="p-1.5 rounded bg-red-950/40 hover:bg-red-900/60 text-red-400 border border-red-500/20 transition"
                  title="Delete Job"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            </div>
          ))
        )}
      </div>

      {/* Create Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
          <div className="bg-slate-800 border border-slate-700 rounded-xl w-full max-w-lg p-6 shadow-2xl">
            <h3 className="text-lg font-bold text-slate-100 mb-4">Create New Schedule</h3>
            <form onSubmit={handleCreateJob} className="space-y-4 text-xs">
              <div>
                <label className="block text-slate-300 font-medium mb-1">Name</label>
                <input
                  type="text"
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  placeholder="e.g. Study Break or Morning Review"
                  className="w-full px-3 py-2 bg-slate-900 border border-slate-700 rounded text-slate-100 focus:outline-none focus:border-indigo-500"
                  required
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-slate-300 font-medium mb-1">Type</label>
                  <select
                    value={newJobType}
                    onChange={(e: any) => setNewJobType(e.target.value)}
                    className="w-full px-3 py-2 bg-slate-900 border border-slate-700 rounded text-slate-100 focus:outline-none focus:border-indigo-500"
                  >
                    <option value="reminder">Reminder</option>
                    <option value="timer">Timer</option>
                    <option value="alarm">Alarm</option>
                    <option value="routine">Routine</option>
                  </select>
                </div>
                <div>
                  <label className="block text-slate-300 font-medium mb-1">Schedule Recurrence</label>
                  <select
                    value={newScheduleType}
                    onChange={(e: any) => setNewScheduleType(e.target.value)}
                    className="w-full px-3 py-2 bg-slate-900 border border-slate-700 rounded text-slate-100 focus:outline-none focus:border-indigo-500"
                  >
                    <option value="once">Once (ISO Timestamp)</option>
                    <option value="interval">Interval (Seconds)</option>
                    <option value="cron">Cron (5-field expression)</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-slate-300 font-medium mb-1">
                  Expression ({newScheduleType === "once" ? "YYYY-MM-DDTHH:MM:SS" : newScheduleType === "interval" ? "seconds" : "*/15 * * * *"})
                </label>
                <input
                  type="text"
                  value={newScheduleExpr}
                  onChange={(e) => setNewScheduleExpr(e.target.value)}
                  placeholder={
                    newScheduleType === "once"
                      ? new Date(Date.now() + 3600000).toISOString().slice(0, 19)
                      : newScheduleType === "interval"
                      ? "1800"
                      : "0 8 * * 1-5"
                  }
                  className="w-full px-3 py-2 bg-slate-900 border border-slate-700 rounded text-slate-100 font-mono focus:outline-none focus:border-indigo-500"
                  required
                />
              </div>

              <div>
                <label className="block text-slate-300 font-medium mb-1">Alert Message</label>
                <input
                  type="text"
                  value={newMessage}
                  onChange={(e) => setNewMessage(e.target.value)}
                  placeholder="Notification text displayed to user"
                  className="w-full px-3 py-2 bg-slate-900 border border-slate-700 rounded text-slate-100 focus:outline-none focus:border-indigo-500"
                />
              </div>

              <div className="flex items-center space-x-2 pt-2">
                <input
                  type="checkbox"
                  id="followUp"
                  checked={newFollowUp}
                  onChange={(e) => setNewFollowUp(e.target.checked)}
                  className="rounded border-slate-700 bg-slate-900 text-indigo-600"
                />
                <label htmlFor="followUp" className="text-slate-300 select-none">
                  Require follow-up state machine (wait until user marks done)
                </label>
              </div>

              <div className="flex justify-end space-x-2 pt-4 border-t border-slate-700">
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="px-4 py-2 rounded bg-slate-700 hover:bg-slate-600 text-slate-300 transition"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 rounded bg-indigo-600 hover:bg-indigo-500 text-white font-medium transition"
                >
                  Create Schedule
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};