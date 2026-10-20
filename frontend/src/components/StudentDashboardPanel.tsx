import React, { useState, useEffect } from "react";
import {
  BookOpen,
  CheckCircle2,
  Clock,
  Download,
  GraduationCap,
  Play,
  Plus,
  RefreshCw,
  Square,
  Timer,
  Trash2,
  Upload,
} from "lucide-react";
import { api, getSessionToken } from "../api/client";
import { StudentAssignmentItem } from "../types/hud";

export const StudentDashboardPanel: React.FC = () => {
  const [assignments, setAssignments] = useState<StudentAssignmentItem[]>([]);
  const [filterDueThisWeek, setFilterDueThisWeek] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Assignment Modal State
  const [showAddModal, setShowAddModal] = useState(false);
  const [newCourse, setNewCourse] = useState("");
  const [newTitle, setNewTitle] = useState("");
  const [newDueAt, setNewDueAt] = useState("");
  const [newItemType, setNewItemType] = useState<"assignment" | "exam" | "project" | "quiz">("assignment");
  const [newPriority, setNewPriority] = useState<"low" | "medium" | "high">("medium");
  const [newWeight, setNewWeight] = useState(0);

  // Pomodoro Study Timer State
  const [studyCourse, setStudyCourse] = useState("CS301");
  const [studyTopic, setStudyTopic] = useState("Distributed Consensus");
  const [studyDurationMin, setStudyDurationMin] = useState(25);
  const [isStudying, setIsStudying] = useState(false);
  const [studySecondsRemaining, setStudySecondsRemaining] = useState(25 * 60);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [todayFocusMinutes, setTodayFocusMinutes] = useState(0);

  // ICS Import Modal State
  const [showIcsModal, setShowIcsModal] = useState(false);
  const [icsInput, setIcsInput] = useState("");
  const [importStatus, setImportStatus] = useState<string | null>(null);

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [asgns, todayStats] = await Promise.all([
        filterDueThisWeek ? api.getDueThisWeek() : api.getStudentAssignments(),
        api.getTodayStudyStats().catch(() => ({ total_minutes: 0 })),
      ]);
      setAssignments(asgns);
      setTodayFocusMinutes(todayStats.total_minutes || 0);
    } catch (err: any) {
      setError(err.message || "Failed to load student life data.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [filterDueThisWeek]);

  // Pomodoro Tick Effect
  useEffect(() => {
    let timer: NodeJS.Timeout | null = null;
    if (isStudying && studySecondsRemaining > 0) {
      timer = setInterval(() => {
        setStudySecondsRemaining((prev) => prev - 1);
      }, 1000);
    } else if (isStudying && studySecondsRemaining === 0) {
      handleStopStudy(true);
    }
    return () => {
      if (timer) clearInterval(timer);
    };
  }, [isStudying, studySecondsRemaining]);

  const handleStartStudy = async () => {
    try {
      const res = await api.startStudySession(studyCourse, studyTopic, studyDurationMin);
      setActiveSessionId(res.id);
      setStudySecondsRemaining(studyDurationMin * 60);
      setIsStudying(true);
    } catch (err: any) {
      setError(err.message || "Failed to start study session.");
    }
  };

  const handleStopStudy = async (completed: boolean = false) => {
    if (!activeSessionId) return;
    try {
      const actualSec = studyDurationMin * 60 - studySecondsRemaining;
      await api.stopStudySession(activeSessionId, completed, actualSec);
      setIsStudying(false);
      setActiveSessionId(null);
      loadData();
    } catch (err: any) {
      setError(err.message || "Failed to stop study session.");
    }
  };

  const handleCreateAssignment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newCourse.trim() || !newTitle.trim() || !newDueAt.trim()) return;

    try {
      await api.createStudentAssignment({
        course: newCourse.trim(),
        title: newTitle.trim(),
        due_at: newDueAt.trim(),
        item_type: newItemType,
        priority: newPriority,
        weight_pct: Number(newWeight) || 0,
      });
      setShowAddModal(false);
      setNewCourse("");
      setNewTitle("");
      setNewDueAt("");
      loadData();
    } catch (err: any) {
      setError(err.message || "Failed to create assignment.");
    }
  };

  const handleToggleStatus = async (item: StudentAssignmentItem) => {
    const nextStatus = item.status === "pending" ? "submitted" : "pending";
    try {
      await api.updateStudentAssignment(item.id, { status: nextStatus });
      loadData();
    } catch (err: any) {
      setError(err.message || "Failed to update assignment status.");
    }
  };

  const handleDeleteAssignment = async (id: string) => {
    try {
      await api.deleteStudentAssignment(id);
      loadData();
    } catch (err: any) {
      setError(err.message || "Failed to delete assignment.");
    }
  };

  const handleExportIcs = () => {
    const token = getSessionToken();
    const url = `http://127.0.0.1:8000/student/calendar/export.ics`;
    // Fetch with Bearer auth and trigger download
    fetch(url, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((res) => res.blob())
      .then((blob) => {
        const downloadUrl = window.URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = downloadUrl;
        a.download = "jarvis_schedule.ics";
        document.body.appendChild(a);
        a.click();
        a.remove();
      })
      .catch((err) => setError("Failed to export ICS: " + err.message));
  };

  const handleImportIcs = async () => {
    if (!icsInput.trim()) return;
    try {
      const res = await api.importCalendarIcs(icsInput);
      setImportStatus(`Imported ${res.total_imported} events successfully.`);
      setIcsInput("");
      loadData();
      setTimeout(() => {
        setShowIcsModal(false);
        setImportStatus(null);
      }, 1500);
    } catch (err: any) {
      setImportStatus("Import failed: " + err.message);
    }
  };

  const formatTimer = (seconds: number) => {
    const m = Math.floor(seconds / 60);
    const s = seconds % 60;
    return `${m.toString().padStart(2, "0")}:${s.toString().padStart(2, "0")}`;
  };

  return (
    <div className="flex flex-col h-full bg-slate-900 text-slate-100 p-6 overflow-y-auto">
      {/* Header */}
      <div className="flex items-center justify-between pb-4 border-b border-slate-800 mb-6">
        <div className="flex items-center space-x-3">
          <div className="p-2 bg-purple-500/10 rounded-lg border border-purple-500/20 text-purple-400">
            <GraduationCap className="w-6 h-6" />
          </div>
          <div>
            <h2 className="text-xl font-bold tracking-wider text-slate-100 uppercase">
              Student Life & Academic Tracker
            </h2>
            <p className="text-xs text-slate-400">
              Assignments, exams, Pomodoro focus timer & RFC 5545 iCalendar sync
            </p>
          </div>
        </div>

        {/* Controls */}
        <div className="flex items-center space-x-2">
          <button
            onClick={() => setFilterDueThisWeek(!filterDueThisWeek)}
            className={`px-3 py-1.5 rounded text-xs font-medium border transition ${
              filterDueThisWeek
                ? "bg-purple-600 text-white border-purple-500 shadow"
                : "bg-slate-800 border-slate-700 text-slate-300 hover:text-white"
            }`}
          >
            Due This Week
          </button>
          <button
            onClick={handleExportIcs}
            className="flex items-center space-x-1 px-3 py-1.5 rounded bg-slate-800 border border-slate-700 hover:border-slate-600 text-slate-200 text-xs font-medium transition"
            title="Download RFC 5545 .ics Calendar"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Export ICS</span>
          </button>
          <button
            onClick={() => setShowIcsModal(true)}
            className="flex items-center space-x-1 px-3 py-1.5 rounded bg-slate-800 border border-slate-700 hover:border-slate-600 text-slate-200 text-xs font-medium transition"
          >
            <Upload className="w-3.5 h-3.5" />
            <span>Import ICS</span>
          </button>
          <button
            onClick={loadData}
            disabled={loading}
            className="p-1.5 rounded bg-slate-800 border border-slate-700 text-slate-300 hover:text-white transition"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
          </button>
          <button
            onClick={() => setShowAddModal(true)}
            className="flex items-center space-x-1.5 px-3 py-1.5 rounded bg-purple-600 hover:bg-purple-500 text-white text-xs font-semibold shadow transition"
          >
            <Plus className="w-4 h-4" />
            <span>Add Item</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="mb-4 p-3 bg-red-950/50 border border-red-500/30 rounded text-red-200 text-xs flex items-center justify-between">
          <span>{error}</span>
          <button onClick={() => setError(null)} className="text-red-400 hover:text-white">✕</button>
        </div>
      )}

      {/* Grid: Pomodoro Focus Timer on Top/Side */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-6">
        {/* Pomodoro Timer Card */}
        <div className="p-5 bg-slate-800/50 border border-purple-500/30 rounded-xl flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center space-x-2 text-purple-400 font-bold text-xs uppercase tracking-wider">
                <Timer className="w-4 h-4" />
                <span>Pomodoro Focus Timer</span>
              </div>
              <span className="text-[11px] text-slate-400">
                Today: <strong className="text-purple-300">{todayFocusMinutes} min</strong>
              </span>
            </div>

            {/* Timer Display */}
            <div className="text-center py-4 bg-slate-900/80 rounded-xl border border-slate-700/60 mb-4">
              <span className="text-4xl font-mono font-extrabold tracking-wider text-purple-300">
                {formatTimer(studySecondsRemaining)}
              </span>
              <p className="text-[11px] text-slate-400 mt-1">
                {isStudying ? `Focusing on ${studyCourse}: ${studyTopic}` : "Ready to study"}
              </p>
            </div>

            {!isStudying ? (
              <div className="space-y-2 text-xs">
                <div>
                  <label className="block text-slate-400 text-[10px] uppercase font-mono mb-1">Course Code</label>
                  <input
                    type="text"
                    value={studyCourse}
                    onChange={(e) => setStudyCourse(e.target.value)}
                    className="w-full px-2.5 py-1.5 bg-slate-900 border border-slate-700 rounded text-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-slate-400 text-[10px] uppercase font-mono mb-1">Topic / Chapter</label>
                  <input
                    type="text"
                    value={studyTopic}
                    onChange={(e) => setStudyTopic(e.target.value)}
                    className="w-full px-2.5 py-1.5 bg-slate-900 border border-slate-700 rounded text-slate-100 mb-2"
                  />
                </div>
                <div>
                  <label className="block text-slate-400 text-[10px] uppercase font-mono mb-1">Duration Preset</label>
                  <div className="flex items-center space-x-1.5">
                    {[15, 25, 45, 60].map((mins) => (
                      <button
                        key={mins}
                        type="button"
                        onClick={() => {
                          setStudyDurationMin(mins);
                          setStudySecondsRemaining(mins * 60);
                        }}
                        className={`flex-1 py-1 rounded text-[10px] font-mono border transition ${
                          studyDurationMin === mins
                            ? "bg-purple-600 text-white border-purple-500 font-bold"
                            : "bg-slate-900 border-slate-700 text-slate-400 hover:text-white"
                        }`}
                      >
                        {mins}m
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            ) : null}
          </div>

          <div className="mt-4 flex space-x-2">
            {!isStudying ? (
              <button
                onClick={handleStartStudy}
                className="flex-1 flex items-center justify-center space-x-2 py-2 rounded bg-purple-600 hover:bg-purple-500 text-white font-semibold text-xs shadow transition"
              >
                <Play className="w-4 h-4" />
                <span>Start Session ({studyDurationMin} min)</span>
              </button>
            ) : (
              <button
                onClick={() => handleStopStudy(false)}
                className="flex-1 flex items-center justify-center space-x-2 py-2 rounded bg-red-600 hover:bg-red-500 text-white font-semibold text-xs shadow transition"
              >
                <Square className="w-4 h-4" />
                <span>Stop & Record Focus</span>
              </button>
            )}
          </div>
        </div>

        {/* Academic Overview Summary */}
        <div className="lg:col-span-2 p-5 bg-slate-800/40 border border-slate-700/60 rounded-xl flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-3">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-300">
                Deadlines & Curriculum Overview
              </span>
              <span className="text-[10px] px-2 py-0.5 rounded bg-slate-700 text-slate-300 font-mono">
                {assignments.length} Total Tracked
              </span>
            </div>
            <p className="text-xs text-slate-400 leading-relaxed">
              Track assignments, midterm exams, problem sets, and term projects. Reminders and morning briefings
              automatically synthesize your upcoming deadlines and flag high-priority exams due in under 48 hours.
            </p>
          </div>

          <div className="grid grid-cols-3 gap-3 mt-4 text-center">
            <div className="p-3 bg-slate-900/60 rounded-lg border border-slate-800">
              <span className="text-2xl font-bold text-amber-400">
                {assignments.filter((a) => a.status === "pending").length}
              </span>
              <p className="text-[10px] text-slate-400 uppercase font-mono mt-0.5">Pending</p>
            </div>
            <div className="p-3 bg-slate-900/60 rounded-lg border border-slate-800">
              <span className="text-2xl font-bold text-emerald-400">
                {assignments.filter((a) => a.status === "submitted").length}
              </span>
              <p className="text-[10px] text-slate-400 uppercase font-mono mt-0.5">Submitted</p>
            </div>
            <div className="p-3 bg-slate-900/60 rounded-lg border border-slate-800">
              <span className="text-2xl font-bold text-purple-400">
                {assignments.filter((a) => a.item_type === "exam").length}
              </span>
              <p className="text-[10px] text-slate-400 uppercase font-mono mt-0.5">Exams</p>
            </div>
          </div>
        </div>
      </div>

      {/* Assignments Table */}
      <div className="space-y-3">
        <h3 className="text-xs font-bold text-slate-400 uppercase tracking-wider">
          {filterDueThisWeek ? "Deadlines Due This Week (< 7 Days)" : "All Tracked Assignments & Exams"}
        </h3>

        {assignments.length === 0 ? (
          <div className="text-center py-12 text-slate-500 border border-dashed border-slate-800 rounded-xl">
            <BookOpen className="w-10 h-10 mx-auto mb-2 opacity-30" />
            <p className="text-sm">No academic items recorded.</p>
            <p className="text-xs text-slate-600 mt-1">Use "Add Item" or import your schedule via ICS.</p>
          </div>
        ) : (
          assignments.map((item) => (
            <div
              key={item.id}
              className="p-4 bg-slate-800/40 border border-slate-700/60 rounded-xl flex flex-col md:flex-row md:items-center justify-between gap-3 hover:border-slate-600 transition"
            >
              <div className="flex-1 min-w-0">
                <div className="flex items-center space-x-2 mb-1">
                  <span className="font-bold text-xs px-2 py-0.5 rounded bg-purple-500/10 text-purple-300 border border-purple-500/30">
                    {item.course}
                  </span>
                  <span className="font-semibold text-sm text-slate-100 truncate">{item.title}</span>
                  <span className="text-[10px] px-1.5 py-0.5 rounded uppercase font-mono bg-slate-700 text-slate-300">
                    {item.item_type}
                  </span>
                  <span
                    className={`text-[10px] px-1.5 py-0.5 rounded uppercase font-mono ${
                      item.priority === "high"
                        ? "bg-red-500/10 text-red-400 border border-red-500/30"
                        : "bg-slate-700 text-slate-400"
                    }`}
                  >
                    {item.priority}
                  </span>
                  <span
                    className={`text-[10px] px-2 py-0.5 rounded font-mono ${
                      item.status === "submitted"
                        ? "bg-emerald-500/10 text-emerald-400 border border-emerald-500/30"
                        : "bg-amber-500/10 text-amber-400 border border-amber-500/30"
                    }`}
                  >
                    {item.status}
                  </span>
                </div>
                <div className="text-xs text-slate-400 flex items-center space-x-4">
                  <span className="flex items-center space-x-1">
                    <Clock className="w-3.5 h-3.5 text-slate-500" />
                    <span>Due: {new Date(item.due_at).toLocaleString()}</span>
                  </span>
                  {item.weight_pct > 0 && <span>Weight: {item.weight_pct}%</span>}
                  {item.grade && <span className="text-emerald-300 font-bold">Grade: {item.grade}</span>}
                </div>
              </div>

              {/* Action Buttons */}
              <div className="flex items-center space-x-2 shrink-0">
                <button
                  onClick={() => handleToggleStatus(item)}
                  className={`flex items-center space-x-1 px-2.5 py-1 rounded text-xs font-medium transition ${
                    item.status === "submitted"
                      ? "bg-slate-700 text-slate-300 hover:bg-slate-600"
                      : "bg-emerald-600 hover:bg-emerald-500 text-white"
                  }`}
                >
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  <span>{item.status === "submitted" ? "Mark Pending" : "Mark Done"}</span>
                </button>
                <button
                  onClick={() => handleDeleteAssignment(item.id)}
                  className="p-1.5 rounded bg-red-950/40 hover:bg-red-900/60 text-red-400 border border-red-500/20 transition"
                  title="Delete"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            </div>
          ))
        )}
      </div>

      {/* Add Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
          <div className="bg-slate-800 border border-slate-700 rounded-xl w-full max-w-lg p-6 shadow-2xl">
            <h3 className="text-lg font-bold text-slate-100 mb-4">Add Academic Item</h3>
            <form onSubmit={handleCreateAssignment} className="space-y-4 text-xs">
              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="block text-slate-300 font-medium mb-1">Course Code</label>
                  <input
                    type="text"
                    value={newCourse}
                    onChange={(e) => setNewCourse(e.target.value)}
                    placeholder="e.g. CS301"
                    className="w-full px-3 py-2 bg-slate-900 border border-slate-700 rounded text-slate-100 focus:outline-none focus:border-purple-500"
                    required
                  />
                </div>
                <div className="col-span-2">
                  <label className="block text-slate-300 font-medium mb-1">Title</label>
                  <input
                    type="text"
                    value={newTitle}
                    onChange={(e) => setNewTitle(e.target.value)}
                    placeholder="e.g. Operating Systems Lab 4"
                    className="w-full px-3 py-2 bg-slate-900 border border-slate-700 rounded text-slate-100 focus:outline-none focus:border-purple-500"
                    required
                  />
                </div>
              </div>

              <div>
                <label className="block text-slate-300 font-medium mb-1">Due Date & Time (ISO format)</label>
                <input
                  type="datetime-local"
                  value={newDueAt}
                  onChange={(e) => setNewDueAt(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-900 border border-slate-700 rounded text-slate-100 focus:outline-none focus:border-purple-500"
                  required
                />
              </div>

              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="block text-slate-300 font-medium mb-1">Type</label>
                  <select
                    value={newItemType}
                    onChange={(e: any) => setNewItemType(e.target.value)}
                    className="w-full px-3 py-2 bg-slate-900 border border-slate-700 rounded text-slate-100 focus:outline-none focus:border-purple-500"
                  >
                    <option value="assignment">Assignment</option>
                    <option value="exam">Exam</option>
                    <option value="project">Project</option>
                    <option value="quiz">Quiz</option>
                  </select>
                </div>
                <div>
                  <label className="block text-slate-300 font-medium mb-1">Priority</label>
                  <select
                    value={newPriority}
                    onChange={(e: any) => setNewPriority(e.target.value)}
                    className="w-full px-3 py-2 bg-slate-900 border border-slate-700 rounded text-slate-100 focus:outline-none focus:border-purple-500"
                  >
                    <option value="low">Low</option>
                    <option value="medium">Medium</option>
                    <option value="high">High</option>
                  </select>
                </div>
                <div>
                  <label className="block text-slate-300 font-medium mb-1">Weight (%)</label>
                  <input
                    type="number"
                    min="0"
                    max="100"
                    value={newWeight}
                    onChange={(e) => setNewWeight(Number(e.target.value))}
                    className="w-full px-3 py-2 bg-slate-900 border border-slate-700 rounded text-slate-100 focus:outline-none focus:border-purple-500"
                  />
                </div>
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
                  className="px-4 py-2 rounded bg-purple-600 hover:bg-purple-500 text-white font-medium transition"
                >
                  Save Item
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ICS Import Modal */}
      {showIcsModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
          <div className="bg-slate-800 border border-slate-700 rounded-xl w-full max-w-lg p-6 shadow-2xl">
            <h3 className="text-lg font-bold text-slate-100 mb-2">Import iCalendar (.ics)</h3>
            <p className="text-xs text-slate-400 mb-4">
              Paste the contents of an RFC 5545 <code>.ics</code> file from your university portal or calendar app.
            </p>
            <textarea
              rows={8}
              value={icsInput}
              onChange={(e) => setIcsInput(e.target.value)}
              placeholder="BEGIN:VCALENDAR&#10;VERSION:2.0&#10;BEGIN:VEVENT&#10;SUMMARY:CS301 Midterm&#10;...&#10;END:VCALENDAR"
              className="w-full px-3 py-2 bg-slate-900 border border-slate-700 rounded text-slate-100 font-mono text-xs focus:outline-none focus:border-purple-500 mb-3"
            />
            {importStatus && <p className="text-xs font-semibold text-purple-300 mb-3">{importStatus}</p>}
            <div className="flex justify-end space-x-2">
              <button
                type="button"
                onClick={() => {
                  setShowIcsModal(false);
                  setImportStatus(null);
                }}
                className="px-4 py-2 rounded bg-slate-700 hover:bg-slate-600 text-slate-300 text-xs transition"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={handleImportIcs}
                className="px-4 py-2 rounded bg-purple-600 hover:bg-purple-500 text-white font-medium text-xs transition"
              >
                Import Events
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};