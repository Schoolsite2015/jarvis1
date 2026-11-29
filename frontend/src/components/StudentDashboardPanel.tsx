import React, { useEffect, useState } from "react";
import {
  BookOpen,
  CheckCircle2,
  Clock,
  Download,
  GraduationCap,
  MoreHorizontal,
  Play,
  Plus,
  RefreshCw,
  Square,
  Timer,
  Trash2,
  Upload,
} from "lucide-react";
import { api, getBaseUrl, getSessionToken } from "../api/client";
import { StudentAssignmentItem } from "../types/hud";
import {
  Banner,
  Button,
  Card,
  Chip,
  ConfirmDialog,
  Drawer,
  EmptyState,
  Input,
  Modal,
  NumberInput,
  Select,
  Textarea,
} from "./ui";
import { formatKolkataAbsolute, formatSentenceCaseTag } from "../utils/format";

const ITEM_TYPE_OPTIONS = [
  { value: "assignment", label: "Assignment" },
  { value: "exam", label: "Exam" },
  { value: "project", label: "Project" },
  { value: "quiz", label: "Quiz" },
];

const PRIORITY_OPTIONS = [
  { value: "low", label: "Low" },
  { value: "medium", label: "Medium" },
  { value: "high", label: "High" },
];

export const StudentDashboardPanel: React.FC = () => {
  const [assignments, setAssignments] = useState<StudentAssignmentItem[]>([]);
  const [filterDueThisWeek, setFilterDueThisWeek] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedItem, setSelectedItem] = useState<StudentAssignmentItem | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<StudentAssignmentItem | null>(null);

  // Assignment Modal State
  const [showAddModal, setShowAddModal] = useState(false);
  const [newCourse, setNewCourse] = useState("");
  const [newTitle, setNewTitle] = useState("");
  const [newDueAt, setNewDueAt] = useState("");
  const [newItemType, setNewItemType] = useState<"assignment" | "exam" | "project" | "quiz">("assignment");
  const [newPriority, setNewPriority] = useState<"low" | "medium" | "high">("medium");
  const [newWeight, setNewWeight] = useState("0");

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
    let timer: ReturnType<typeof setInterval> | null = null;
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
      setNewWeight("0");
      loadData();
    } catch (err: any) {
      setError(err.message || "Failed to create assignment.");
    }
  };

  const handleToggleStatus = async (item: StudentAssignmentItem) => {
    const nextStatus = item.status === "pending" ? "submitted" : "pending";
    try {
      await api.updateStudentAssignment(item.id, { status: nextStatus });
      if (selectedItem?.id === item.id) {
        setSelectedItem({ ...item, status: nextStatus });
      }
      loadData();
    } catch (err: any) {
      setError(err.message || "Failed to update assignment status.");
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    try {
      await api.deleteStudentAssignment(deleteTarget.id);
      if (selectedItem?.id === deleteTarget.id) setSelectedItem(null);
      setDeleteTarget(null);
      loadData();
    } catch (err: any) {
      setError(err.message || "Failed to delete assignment.");
    }
  };

  const handleExportIcs = () => {
    const token = getSessionToken();
    const url = `${getBaseUrl()}/student/calendar/export.ics`;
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
    <div className="flex flex-col h-full overflow-y-auto space-y-5 p-1">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="p-2.5 rounded-[12px] bg-surface-2 border border-line text-text">
            <GraduationCap className="w-5 h-5" aria-hidden="true" />
          </div>
          <div>
            <h2 className="font-display text-lg font-bold text-text">
              Student schedule & assignments
            </h2>
            <p className="text-xs text-text-3">
              Assignments, exams, Pomodoro focus timer, and RFC 5545 iCalendar sync
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant={filterDueThisWeek ? "primary" : "secondary"}
            size="sm"
            onClick={() => setFilterDueThisWeek(!filterDueThisWeek)}
          >
            Due this week
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={handleExportIcs}
            title="Download RFC 5545 .ics calendar"
            className="gap-1.5"
          >
            <Download size={14} aria-hidden="true" />
            Export ICS
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => setShowIcsModal(true)}
            className="gap-1.5"
          >
            <Upload size={14} aria-hidden="true" />
            Import ICS
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={loadData}
            disabled={loading}
            aria-label="Refresh student items"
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
            Add item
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

      {/* Bento top row: Pomodoro + Curriculum overview */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <Card className="flex flex-col justify-between space-y-4">
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-text">
                <Timer size={15} aria-hidden="true" />
                Pomodoro focus timer
              </span>
              <span className="text-xs text-text-3">
                Today: <strong className="text-text">{todayFocusMinutes} min</strong>
              </span>
            </div>

            <div className="text-center py-4 bg-surface-2 rounded-[14px] border border-line">
              <span className="font-mono text-4xl font-bold tracking-wider text-text tabular-nums">
                {formatTimer(studySecondsRemaining)}
              </span>
              <p className="text-xs text-text-3 mt-1">
                {isStudying ? `Focusing on ${studyCourse}: ${studyTopic}` : "Ready to study"}
              </p>
            </div>

            {!isStudying && (
              <div className="space-y-2.5">
                <Input
                  label="Course code"
                  value={studyCourse}
                  onChange={(e) => setStudyCourse(e.target.value)}
                />
                <Input
                  label="Topic or chapter"
                  value={studyTopic}
                  onChange={(e) => setStudyTopic(e.target.value)}
                />
                <div className="space-y-1.5">
                  <span className="block text-[13px] font-medium text-text-2">Duration preset</span>
                  <div className="grid grid-cols-4 gap-1.5">
                    {[15, 25, 45, 60].map((mins) => (
                      <button
                        key={mins}
                        type="button"
                        onClick={() => {
                          setStudyDurationMin(mins);
                          setStudySecondsRemaining(mins * 60);
                        }}
                        className={`py-1.5 rounded-[10px] text-xs font-mono border transition cursor-pointer ${
                          studyDurationMin === mins
                            ? "bg-[var(--btn-primary-bg)] text-[var(--btn-primary-ink)] border-transparent font-semibold"
                            : "bg-surface-3 border-line text-text-2 hover:text-text hover:border-line-strong"
                        }`}
                      >
                        {mins}m
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </div>

          <div>
            {!isStudying ? (
              <Button variant="primary" onClick={handleStartStudy} className="w-full gap-2">
                <Play size={15} aria-hidden="true" />
                Start session ({studyDurationMin} min)
              </Button>
            ) : (
              <Button
                variant="dangerSolid"
                onClick={() => handleStopStudy(false)}
                className="w-full gap-2"
              >
                <Square size={15} aria-hidden="true" />
                Stop and record focus
              </Button>
            )}
          </div>
        </Card>

        <Card className="lg:col-span-2 flex flex-col justify-between space-y-4">
          <div className="space-y-2">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-text">Deadlines & curriculum overview</h3>
              <Chip>{assignments.length} tracked</Chip>
            </div>
            <p className="text-xs text-text-2 leading-relaxed">
              Track assignments, midterm exams, problem sets, and term projects. Reminders and
              daily briefings synthesize upcoming deadlines and flag items due within 48 hours.
            </p>
          </div>

          <div className="grid grid-cols-3 gap-3 text-center">
            <div className="p-3.5 bg-surface-2 rounded-[14px] border border-line">
              <span className="font-mono text-2xl font-bold text-warning tabular-nums">
                {assignments.filter((a) => a.status === "pending").length}
              </span>
              <p className="text-xs text-text-3 mt-1">Pending</p>
            </div>
            <div className="p-3.5 bg-surface-2 rounded-[14px] border border-line">
              <span className="font-mono text-2xl font-bold text-success tabular-nums">
                {assignments.filter((a) => a.status === "submitted").length}
              </span>
              <p className="text-xs text-text-3 mt-1">Submitted</p>
            </div>
            <div className="p-3.5 bg-surface-2 rounded-[14px] border border-line">
              <span className="font-mono text-2xl font-bold text-text tabular-nums">
                {assignments.filter((a) => a.item_type === "exam").length}
              </span>
              <p className="text-xs text-text-3 mt-1">Exams</p>
            </div>
          </div>
        </Card>
      </div>

      {/* Assignments list */}
      <div className="space-y-3">
        <h3 className="text-sm font-semibold text-text">
          {filterDueThisWeek ? "Deadlines due this week" : "All tracked assignments & exams"}
        </h3>

        {assignments.length === 0 ? (
          <EmptyState
            icon={<BookOpen size={22} />}
            title="No academic items recorded"
            help='Use "Add item" or import your schedule via ICS.'
          />
        ) : (
          assignments.map((item) => (
            <Card
              key={item.id}
              interactive
              onClick={() => setSelectedItem(item)}
              className="p-4 flex flex-col md:flex-row md:items-center justify-between gap-3"
            >
              <div className="flex-1 min-w-0 space-y-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <Chip tone="accent">{item.course}</Chip>
                  <span className="font-semibold text-sm text-text truncate">{item.title}</span>
                  <Chip>{formatSentenceCaseTag(item.item_type)}</Chip>
                  <Chip tone={item.priority === "high" ? "danger" : "neutral"}>
                    {formatSentenceCaseTag(item.priority)}
                  </Chip>
                  <Chip tone={item.status === "submitted" ? "success" : "warning"}>
                    {formatSentenceCaseTag(item.status)}
                  </Chip>
                </div>
                <div className="text-xs text-text-2 flex flex-wrap items-center gap-4">
                  <span className="inline-flex items-center gap-1">
                    <Clock size={13} className="text-text-3" aria-hidden="true" />
                    <span>Due: {formatKolkataAbsolute(item.due_at)}</span>
                  </span>
                  {item.weight_pct > 0 && <span>Weight: {item.weight_pct}%</span>}
                  {item.grade && <span className="text-success font-medium">Grade: {item.grade}</span>}
                </div>
              </div>

              <div
                className="flex items-center gap-2 shrink-0"
                onClick={(e) => e.stopPropagation()}
              >
                <Button
                  variant={item.status === "submitted" ? "secondary" : "primary"}
                  size="sm"
                  onClick={() => handleToggleStatus(item)}
                  className="gap-1.5"
                >
                  <CheckCircle2 size={14} aria-hidden="true" />
                  {item.status === "submitted" ? "Mark pending" : "Mark done"}
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setSelectedItem(item)}
                  aria-label={`Details for ${item.title}`}
                  title="Inspect & manage"
                >
                  <MoreHorizontal size={15} />
                </Button>
              </div>
            </Card>
          ))
        )}
      </div>

      {/* Item Detail Drawer */}
      <Drawer
        open={!!selectedItem}
        onClose={() => setSelectedItem(null)}
        title={selectedItem?.title || "Academic item"}
      >
        {selectedItem && (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <Chip tone="accent">{selectedItem.course}</Chip>
              <Chip>{formatSentenceCaseTag(selectedItem.item_type)}</Chip>
              <Chip tone={selectedItem.status === "submitted" ? "success" : "warning"}>
                {formatSentenceCaseTag(selectedItem.status)}
              </Chip>
            </div>
            <Card className="space-y-2 text-xs">
              <div className="flex justify-between gap-2">
                <span className="text-text-3">Due date</span>
                <span className="text-text font-medium">{formatKolkataAbsolute(selectedItem.due_at)}</span>
              </div>
              <div className="flex justify-between gap-2">
                <span className="text-text-3">Priority</span>
                <span className="text-text">{formatSentenceCaseTag(selectedItem.priority)}</span>
              </div>
              <div className="flex justify-between gap-2">
                <span className="text-text-3">Weight</span>
                <span className="text-text">{selectedItem.weight_pct}%</span>
              </div>
              {selectedItem.grade && (
                <div className="flex justify-between gap-2">
                  <span className="text-text-3">Grade</span>
                  <span className="text-success font-medium">{selectedItem.grade}</span>
                </div>
              )}
            </Card>
            <div className="flex flex-wrap gap-2 pt-2 border-t border-line">
              <Button variant="primary" size="sm" onClick={() => handleToggleStatus(selectedItem)}>
                {selectedItem.status === "submitted" ? "Mark pending" : "Mark done"}
              </Button>
              <Button
                variant="danger"
                size="sm"
                onClick={() => setDeleteTarget(selectedItem)}
                className="gap-1.5 ml-auto"
              >
                <Trash2 size={14} aria-hidden="true" />
                Delete item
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
        title="Delete academic item"
        description="This removes the assignment or exam from your local student schedule."
        targetName={deleteTarget ? `${deleteTarget.course}: ${deleteTarget.title}` : undefined}
        confirmLabel="Delete item"
      />

      {/* Add Assignment Modal */}
      <Modal open={showAddModal} onClose={() => setShowAddModal(false)} title="Add academic item" size="md">
        <form onSubmit={handleCreateAssignment} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <Input
              label="Course code"
              value={newCourse}
              onChange={(e) => setNewCourse(e.target.value)}
              placeholder="e.g. CS301"
              required
            />
            <div className="sm:col-span-2">
              <Input
                label="Title"
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
                placeholder="e.g. Operating Systems Lab 4"
                required
              />
            </div>
          </div>

          <Input
            label="Due date & time"
            type="datetime-local"
            value={newDueAt}
            onChange={(e) => setNewDueAt(e.target.value)}
            required
          />

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <Select
              label="Type"
              ariaLabel="Academic item type"
              value={newItemType}
              onChange={(val) => setNewItemType(val as any)}
              options={ITEM_TYPE_OPTIONS}
            />
            <Select
              label="Priority"
              ariaLabel="Academic item priority"
              value={newPriority}
              onChange={(val) => setNewPriority(val as any)}
              options={PRIORITY_OPTIONS}
            />
            <NumberInput
              label="Weight (%)"
              ariaLabel="Grade weight percentage"
              value={newWeight}
              onChange={setNewWeight}
              min={0}
              max={100}
            />
          </div>

          <div className="flex justify-end gap-2 pt-3 border-t border-line">
            <Button type="button" variant="secondary" onClick={() => setShowAddModal(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary">
              Save item
            </Button>
          </div>
        </form>
      </Modal>

      {/* ICS Import Modal */}
      <Modal
        open={showIcsModal}
        onClose={() => {
          setShowIcsModal(false);
          setImportStatus(null);
        }}
        title="Import iCalendar (.ics)"
        size="md"
      >
        <div className="space-y-4">
          <p className="text-xs text-text-2">
            Paste the contents of an RFC 5545 <code className="font-mono">.ics</code> file from your
            university portal or calendar app.
          </p>
          <Textarea
            rows={8}
            value={icsInput}
            onChange={(e) => setIcsInput(e.target.value)}
            placeholder={"BEGIN:VCALENDAR\nVERSION:2.0\nBEGIN:VEVENT\nSUMMARY:CS301 Midterm\n...\nEND:VCALENDAR"}
            className="font-mono text-xs"
          />
          {importStatus && <Banner tone="neutral">{importStatus}</Banner>}
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="secondary"
              onClick={() => {
                setShowIcsModal(false);
                setImportStatus(null);
              }}
            >
              Cancel
            </Button>
            <Button type="button" variant="primary" onClick={handleImportIcs}>
              Import events
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
};
