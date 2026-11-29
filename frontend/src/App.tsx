import React, { useEffect, useState } from "react";
import {
  Activity,
  Bot,
  Brain,
  Clock,
  Database,
  FileText,
  GraduationCap,
  Monitor,
  Settings2,
  ShieldAlert,
  Sun,
  Volume2,
  VolumeX,
  Zap,
} from "lucide-react";
import { useJarvisWebSocket } from "./hooks/useJarvisWebSocket";
import { KillSwitch } from "./components/KillSwitch";
import { ChatPanel } from "./components/ChatPanel";
import { NavigationSidebar, HudSection } from "./components/NavigationSidebar";
import { PageHeader } from "./components/PageHeader";
import { CommandPalette } from "./components/CommandPalette";
import { Button, Chip, StatusPill, Tabs, Tooltip } from "./components/ui";
import { COPY } from "./copy";
import { SIDEBAR_KEY, readStoredString, useTheme, writeStoredString } from "./theme/theme";
import { HomeApprovalCard } from "./components/HomeApprovalCard";
import { ActiveRunCard } from "./components/ActiveRunCard";
import { TodaySidebar } from "./components/TodaySidebar";
import { SetupConnectionCard } from "./components/SetupConnectionCard";
import { NotificationCenter } from "./components/NotificationCenter";
import { ApprovalQueuePanel } from "./components/ApprovalQueuePanel";
import { AuditViewerPanel } from "./components/AuditViewerPanel";
import { MemoryManagerPanel } from "./components/MemoryManagerPanel";
import { PersonalCenterPanel } from "./components/PersonalCenterPanel";
import { VaultPanel } from "./components/VaultPanel";
import { FormReviewPanel } from "./components/FormReviewPanel";
import { FormCommandTask } from "./components/FormCommandTask";
import type { FormRequest } from "./components/LiveFormAssistant";
import { KnowledgeBasePanel } from "./components/KnowledgeBasePanel";
import { SnapshotsPanel } from "./components/SnapshotsPanel";
import { ResearchPanel } from "./components/ResearchPanel";
import { AgentExecutionPanel } from "./components/AgentExecutionPanel";
import { ComputerUsePanel } from "./components/ComputerUsePanel";
import { RemindersSchedulerPanel } from "./components/RemindersSchedulerPanel";
import { BriefingPanel } from "./components/BriefingPanel";
import { StudentDashboardPanel } from "./components/StudentDashboardPanel";
import { DesktopOperatorPanel } from "./components/DesktopOperatorPanel";
import { SettingsView } from "./components/SettingsView";
import { WorkspaceOverview } from "./components/WorkspaceOverview";
import { CallCenterPanel } from "./components/CallCenterPanel";
import { api, getBaseUrl } from "./api/client";
import {
  AgentExecution,
  AllowlistState,
  ComputerUseStatus,
  HudNotification,
  MemoryItem,
  PageMonitor,
  ResearchQuery,
  SafetySnapshot,
  ScheduledJobItem,
} from "./types/hud";

const LazyTrainingStudioPanel = React.lazy(() => import("./components/TrainingStudioPanel").then((module) => ({ default: module.TrainingStudioPanel })));
const TrainingStudioPanel = (props: React.ComponentProps<typeof LazyTrainingStudioPanel>) => <React.Suspense fallback={<div className="p-8 text-text-2">Loading robotics workspace…</div>}><LazyTrainingStudioPanel {...props} /></React.Suspense>;
const LazyDevGallery = import.meta.env.DEV
  ? React.lazy(() => import("./components/ui/DevGallery").then((module) => ({ default: module.DevGallery })))
  : null;

export const App: React.FC = () => {
  const {
    connectionStatus,
    orbState,
    autonomyLevel,
    killSwitchActive,
    installedModels,
    activeModel,
    isOllamaOnline,
    isStreaming,
    isBenchmarking,
    benchmarkResults,
    metrics,
    messages,
    auditLogs,
    notifications,
    tasks,
    isRecording,
    voiceStackStatus,
    sendUserMessage,
    stopGeneration,
    selectModel,
    runBenchmark,
    toggleKillSwitch,
    updateAutonomy,
    dismissNotification,
    startRecording,
    stopRecording,
    selectVoice,
    setSpeechRate,
    setMuted,
    toggleWakeWord,
    pendingApprovals,
    decideApproval,
    activeOperatorRun,
    deviceTask,
    setActiveOperatorRun,
    roboticsTelemetry,
    startRoboticsStream,
    stopRoboticsStream,
  } = useJarvisWebSocket();

  // Popout mode & dev-only component gallery checks
  const isDevGallery = import.meta.env.DEV && typeof window !== "undefined" && window.location.search.includes("gallery=1");
  const isStudioPopout = typeof window !== "undefined" && window.location.search.includes("view=robotics_studio");

  // Navigation & Sub-Tabs State
  const [activeSection, setActiveSection] = useState<HudSection>("home");
  const [tasksSubTab, setTasksSubTab] = useState<"reminders" | "student" | "briefing">("reminders");
  const [activitySubTab, setActivitySubTab] = useState<"approvals" | "audit" | "agent" | "computer_use" | "operator">("approvals");
  const [memorySubTab, setMemorySubTab] = useState<"personal" | "forms" | "vault" | "memories" | "knowledge" | "snapshots">("personal");
  const [formsSubTab, setFormsSubTab] = useState<"assistant" | "intake">("assistant");
  const [formCommand, setFormCommand] = useState<FormRequest | null>(null);
  useEffect(() => {
    const openForm = (event: Event) => {
      const detail = (event as CustomEvent).detail;
      if (detail?.state === "close") { setFormCommand(null); return; }
      if (typeof detail?.request_id !== "string" || typeof detail?.url !== "string") return;
      setActiveSection("home");
      setFormCommand(previous => previous?.request_id === detail.request_id ? previous : detail);
    };
    window.addEventListener("jarvis-live-form-request", openForm);
    return () => window.removeEventListener("jarvis-live-form-request", openForm);
  }, []);

  // Sidebar, Theme & Command Palette State
  const { resolvedTheme, setThemePref } = useTheme();
  const [commandOpen, setCommandOpen] = useState(false);
  const [isNavCollapsed, setIsNavCollapsed] = useState<boolean>(() => {
    const saved = readStoredString(SIDEBAR_KEY);
    if (saved === "true") return true;
    if (saved === "false") return false;
    return typeof window !== "undefined" ? window.innerWidth < 1100 : false;
  });
  const [isTodayCollapsed, setIsTodayCollapsed] = useState(false);
  const [localToasts, setLocalToasts] = useState<HudNotification[]>([]);

  const addLocalToast = (
    level: "info" | "warning" | "error" | "success",
    title: string,
    message: string
  ) => {
    setLocalToasts((prev) => [
      {
        id: `local-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        level,
        title,
        message,
        timestamp: new Date().toISOString(),
      },
      ...prev.slice(0, 4),
    ]);
  };

  const handleDismissNotification = (id: string) => {
    if (id.startsWith("local-")) {
      setLocalToasts((prev) => prev.filter((item) => item.id !== id));
      return;
    }
    dismissNotification(id);
  };

  const toggleSidebarCollapsed = () => {
    setIsNavCollapsed((prev) => {
      const next = !prev;
      writeStoredString(SIDEBAR_KEY, String(next));
      return next;
    });
  };

  useEffect(() => {
    const onResize = () => {
      if (readStoredString(SIDEBAR_KEY) === null && window.innerWidth < 1100) {
        setIsNavCollapsed(true);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCommandOpen((prev) => !prev);
      }
    };
    window.addEventListener("resize", onResize);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("resize", onResize);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  // Subsystem Backend States
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [allowlist, setAllowlist] = useState<AllowlistState>({
    apps: {
      notepad: ["notepad.exe"],
      calculator: ["calc.exe"],
      paint: ["mspaint.exe"],
      explorer: ["explorer.exe"],
    },
    folders: [],
    domains: ["python.org", "wikipedia.org", "github.com", "huggingface.co", "arxiv.org"],
    schemes: ["http", "https"],
  });
  const [knowledgeStatus, setKnowledgeStatus] = useState<any>({
    status: "idle",
    indexed_folders: [],
    total_documents: 0,
    total_chunks: 0,
  });
  const [snapshots, setSnapshots] = useState<SafetySnapshot[]>([]);
  const [researchQueries, setResearchQueries] = useState<ResearchQuery[]>([]);
  const [pageMonitors, setPageMonitors] = useState<PageMonitor[]>([]);
  const [agentExecutions, setAgentExecutions] = useState<AgentExecution[]>([]);
  const [computerUseStatus, setComputerUseStatus] = useState<ComputerUseStatus>({
    active_strategy: "api",
    recent_actions: [],
    open_windows: [],
  });

  // Today Sidebar Briefing & Assignment State
  const [todayBriefing, setTodayBriefing] = useState<any>(null);
  const [dueAssignments, setDueAssignments] = useState<any[]>([]);
  const [scheduledJobs, setScheduledJobs] = useState<ScheduledJobItem[]>([]);

  useEffect(() => {
    if (connectionStatus !== "connected") return;
    const refreshSchedule = () => { api.getSchedulerJobs().then(setScheduledJobs).catch(() => {}); };
    refreshSchedule();
    const interval = setInterval(refreshSchedule, 10000);
    return () => clearInterval(interval);
  }, [connectionStatus, messages.length]);

  // Authenticated Data Refresh
  const refreshAllData = async () => {
    try {
      const [al, mems, kStat, snaps, mons, exes, cuStat, cuWins, brf, asgns] =
        await Promise.allSettled([
          api.getAllowlist(),
          api.getMemories(),
          api.getKnowledgeStatus(),
          api.getSnapshots(),
          api.getMonitors(),
          api.getAgentExecutions(),
          api.getComputerUseStatus(),
          api.getComputerUseWindows(),
          api.getMorningBriefing(),
          api.getDueThisWeek(),
        ]);

      if (al.status === "fulfilled" && al.value) setAllowlist(al.value);
      if (mems.status === "fulfilled" && Array.isArray(mems.value)) setMemories(mems.value);
      if (kStat.status === "fulfilled" && kStat.value) {
        const val = kStat.value;
        setKnowledgeStatus({
          status: val.status || (val.is_indexing ? "indexing" : val.is_paused ? "paused" : "idle"),
          indexed_folders: Array.isArray(val.indexed_folders) ? val.indexed_folders : [],
          total_documents: val.total_documents ?? val.indexed_files ?? 0,
          total_chunks: val.total_chunks ?? 0,
          last_indexed_at: val.last_indexed_at,
        });
      }
      if (snaps.status === "fulfilled" && Array.isArray(snaps.value)) setSnapshots(snaps.value);
      if (mons.status === "fulfilled" && Array.isArray(mons.value)) setPageMonitors(mons.value);
      if (exes.status === "fulfilled" && Array.isArray(exes.value)) setAgentExecutions(exes.value);
      if (cuStat.status === "fulfilled" && cuStat.value) {
        setComputerUseStatus((prev) => ({
          ...prev,
          active_strategy: cuStat.value.active_strategy || "api",
          recent_actions: cuStat.value.recent_actions || [],
        }));
      }
      if (cuWins.status === "fulfilled" && Array.isArray(cuWins.value)) {
        setComputerUseStatus((prev) => ({ ...prev, open_windows: cuWins.value }));
      }
      if (brf.status === "fulfilled" && brf.value) {
        setTodayBriefing(brf.value);
      }
      if (asgns.status === "fulfilled" && Array.isArray(asgns.value)) {
        setDueAssignments(asgns.value);
      }
    } catch {
      // Backend maybe offline during initial boot
    }
  };

  useEffect(() => {
    refreshAllData();
  }, []);

  // Handlers for Panels
  const handleAddApp = async (name: string, executables: string[]) => {
    await api.addAllowlistApp(name, executables);
    const updated = await api.getAllowlist();
    setAllowlist(updated);
  };

  const handleRemoveApp = async (name: string) => {
    await api.removeAllowlistApp(name);
    const updated = await api.getAllowlist();
    setAllowlist(updated);
  };

  const handleAddFolder = async (path: string) => {
    await api.addAllowlistFolder(path);
    const updated = await api.getAllowlist();
    setAllowlist(updated);
  };

  const handleRemoveFolder = async (path: string) => {
    await api.removeAllowlistFolder(path);
    const updated = await api.getAllowlist();
    setAllowlist(updated);
  };

  const handleAddDomain = async (domain: string) => {
    await api.addAllowlistDomain(domain);
    const updated = await api.getAllowlist();
    setAllowlist(updated);
  };

  const handleRemoveDomain = async (domain: string) => {
    await api.removeAllowlistDomain(domain);
    const updated = await api.getAllowlist();
    setAllowlist(updated);
  };

  const handleCreateMemory = async (content: string, category: string) => {
    await api.createMemory(content, category);
    const updated = await api.getMemories();
    setMemories(updated);
  };

  const handleDeleteMemory = async (id: string) => {
    const result = await api.deleteMemory(id);
    if (!result.requires_confirmation) setMemories(await api.getMemories());
  };

  const handleWipeData = async (scope: "memories_only" | "everything", deleteBackups: boolean) => {
    const result = await api.wipeData(scope, deleteBackups);
    if (!result.requires_approval) setMemories(await api.getMemories());
  };

  const handleIndexKnowledge = async (path: string) => {
    await api.indexKnowledgeFolder(path);
    const updated = await api.getKnowledgeStatus();
    setKnowledgeStatus(updated);
  };

  const handlePauseKnowledge = async () => {
    await api.pauseKnowledge();
    setKnowledgeStatus((prev: any) => ({ ...prev, status: "paused" }));
  };

  const handleResumeKnowledge = async () => {
    await api.resumeKnowledge();
    setKnowledgeStatus((prev: any) => ({ ...prev, status: "indexing" }));
  };

  const handleRestoreSnapshot = async (id: string) => {
    await api.restoreSnapshot(id);
  };

  const handleExecuteSearch = async (
    query: string,
    type: "search" | "deep" | "summarize" | "youtube"
  ) => {
    let res: any;
    if (type === "deep") res = await api.deepResearch(query);
    else if (type === "summarize") res = await api.summarizePage(query);
    else if (type === "youtube") res = await api.youtubeTranscript(query);
    else res = await api.searchResearch(query);

    const newQuery: ResearchQuery = {
      id: `res-${Date.now()}`,
      query,
      type,
      citations: res.citations || [],
      summary: res.summary || res.report || JSON.stringify(res, null, 2),
      left_machine: true,
      timestamp: new Date().toISOString(),
    };
    setResearchQueries((prev) => [newQuery, ...prev]);
  };

  const handleCreateMonitor = async (url: string, selector?: string, intervalSeconds: number = 300) => {
    const res = await api.createMonitor(url, selector, intervalSeconds);
    setPageMonitors((prev) => [res, ...prev]);
  };

  const handleExecuteAgentGoal = async (goal: string) => {
    const res = await api.executeAgentGoal(goal);
    if (res.execution) {
      setAgentExecutions((prev) => [res.execution, ...prev]);
    }
  };

  const handlePauseAgent = async (id: string) => {
    await api.pauseAgent(id);
    const updated = await api.getAgentExecutions();
    setAgentExecutions(updated);
  };

  const handleResumeAgent = async (id: string) => {
    await api.resumeAgent(id);
    const updated = await api.getAgentExecutions();
    setAgentExecutions(updated);
  };

  const handleCancelAgent = async (id: string) => {
    await api.cancelAgent(id);
    const updated = await api.getAgentExecutions();
    setAgentExecutions(updated);
  };

  const handleRetryAgent = async (id: string) => {
    await api.retryAgent(id);
    const updated = await api.getAgentExecutions();
    setAgentExecutions(updated);
  };

  const handleEmergencyStopComputerUse = async () => {
    await api.emergencyStopComputerUse();
    toggleKillSwitch();
  };

  const handleCaptureScreenshot = async () => {
    await api.captureScreenshot();
    const updated = await api.getComputerUseStatus();
    setComputerUseStatus((prev) => ({ ...prev, ...updated }));
  };

  const handleMicToggle = () => {
    if (orbState === "listening" || isRecording) {
      stopRecording();
    } else {
      startRecording();
    }
  };

  const handleGenerateBriefing = async () => {
    const res = await api.generateBriefing("morning");
    setTodayBriefing(res);
  };

  const getConnectionLabel = () => {
    switch (connectionStatus) {
      case "connected": {
        const url = getBaseUrl();
        return url.replace(/^https?:\/\//, "");
      }
      case "connecting":
        return "Connecting...";
      default:
        return "Disconnected";
    }
  };

  // Find active agent execution
  const activeAgentRun = agentExecutions.find(
    (e) => e.status === "executing" || e.status === "planning" || e.status === "paused"
  );

  if (isDevGallery && LazyDevGallery) {
    return (
      <React.Suspense fallback={<div className="p-8 text-text-2">Loading component gallery…</div>}>
        <LazyDevGallery />
      </React.Suspense>
    );
  }

  if (isStudioPopout) {
    return (
      <div className="h-screen w-screen bg-bg overflow-hidden" data-testid="training-studio-popout">
        <TrainingStudioPanel
          isPopout={true}
          telemetryStream={roboticsTelemetry}
          startStream={startRoboticsStream}
          stopStream={stopRoboticsStream}
          connectionStatus={connectionStatus}
        />
      </div>
    );
  }

  const corePillStatus =
    connectionStatus === "connected" ? "online" : connectionStatus === "connecting" ? "working" : "offline";
  const corePillLabel =
    connectionStatus === "connected" ? "Core connected" : getConnectionLabel();
  const ollamaPillStatus =
    isOllamaOnline === true ? "online" : isOllamaOnline === false ? "error" : "working";
  const ollamaPillLabel =
    isOllamaOnline === true
      ? "Ollama: Online (CPU-only)"
      : isOllamaOnline === false
      ? "Ollama: Offline"
      : "Ollama: Checking…";
  const micPillStatus = isRecording ? "working" : voiceStackStatus?.is_muted ? "offline" : "neutral";
  const micPillLabel = isRecording ? "Listening" : voiceStackStatus?.is_muted ? "Muted" : "Mic off";

  return (
    <div className="flex flex-col h-screen text-sm bg-bg text-text overflow-hidden font-sans">
      {/* 1. COMPACT 52px TOP BAR */}
      <header
        className="h-[52px] bg-surface-1 border-b border-line px-4 flex items-center justify-between gap-3 shrink-0 z-40"
        data-purpose="top-hud-bar"
      >
        <div className="flex items-center gap-2.5 min-w-0">
          <span className="font-dot text-[19px] font-bold tracking-tight text-text select-none shrink-0">
            {COPY.brand}
            <span className="text-text dark:text-accent">.</span>
          </span>

          <StatusPill
            status={corePillStatus}
            label={corePillLabel}
            title={
              connectionStatus === "connected"
                ? `Connected to ${getBaseUrl()} via WebSocket`
                : `Core state: ${getConnectionLabel()}`
            }
          />

          <StatusPill
            status="neutral"
            label={activeModel}
            onClick={() => setActiveSection("settings")}
            title={`Active model: ${activeModel}. Click to change in Settings.`}
            className="font-mono"
          />

          <StatusPill
            responsiveLabel
            status={ollamaPillStatus}
            label={ollamaPillLabel}
            onClick={() => setActiveSection("settings")}
            title={
              isOllamaOnline === true
                ? "Local Ollama runtime is reachable (CPU-only inference)"
                : isOllamaOnline === false
                ? "Ollama offline — start local Ollama or configure in Settings"
                : "Checking local Ollama connectivity"
            }
          />
          <StatusPill
            responsiveLabel
            status={micPillStatus}
            label={micPillLabel}
            title={
              isRecording
                ? "Microphone actively capturing voice input"
                : voiceStackStatus?.is_muted
                ? "Speech synthesizer muted"
                : "Microphone idle"
            }
          />
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {autonomyLevel === "Turbo" && (
            <Chip
              tone="warning"
              title="Turbo Mode Active: T1/T2 actions permitted within allowlisted paths."
            >
              Turbo active
            </Chip>
          )}

          <Tooltip content={voiceStackStatus?.is_muted ? "Unmute voice output" : "Mute voice output"}>
            <Button
              variant="ghost"
              size="sm"
              iconOnly
              onClick={() => setMuted(!voiceStackStatus?.is_muted)}
              aria-label="Toggle Voice Audio"
            >
              {voiceStackStatus?.is_muted ? (
                <VolumeX size={16} strokeWidth={1.75} className="text-text-3" />
              ) : (
                <Volume2 size={16} strokeWidth={1.75} className="text-text" />
              )}
            </Button>
          </Tooltip>

          <Tooltip content="Open Settings">
            <Button
              variant={activeSection === "settings" ? "secondary" : "ghost"}
              size="sm"
              iconOnly
              onClick={() => setActiveSection("settings")}
              aria-label="Open Settings"
            >
              <Settings2 size={16} strokeWidth={1.75} />
            </Button>
          </Tooltip>

          <KillSwitch active={killSwitchActive} onToggle={toggleKillSwitch} />
        </div>
      </header>

      {/* 2. MAIN SHELL WITH SIDEBAR & CONTENT AREA */}
      <div className="flex-1 flex overflow-hidden">
        <NavigationSidebar
          activeSection={activeSection}
          onSelectSection={(sec) => setActiveSection(sec)}
          pendingApprovalsCount={pendingApprovals.length}
          isCollapsed={isNavCollapsed}
          onToggleCollapse={toggleSidebarCollapsed}
        />

        <main className="flex-1 flex flex-col overflow-hidden bg-bg min-w-0">
          {activeSection === "calls" && <CallCenterPanel />}
          {activeSection === "forms" && (
            <div className="flex-1 flex flex-col overflow-hidden" aria-label="Dedicated Form Filling Workspace">
              <PageHeader
                title={COPY.pages.forms.title}
                subtitle={COPY.pages.forms.subtitle}
                tabs={
                  <Tabs
                    activeId={formsSubTab}
                    onChange={setFormsSubTab}
                    ariaLabel="Form filling sub-sections"
                    items={[
                      { id: "assistant", label: "Live Form Filling" },
                      { id: "intake", label: "Personal Vault Intake" },
                    ]}
                  />
                }
              />
              <div className="flex-1 overflow-hidden p-5">
                {formsSubTab === "assistant" ? (
                  <VaultPanel workflow halted={killSwitchActive || connectionStatus !== "connected"} command={formCommand || undefined} />
                ) : (
                  <VaultPanel initialTab="intake" halted={killSwitchActive || connectionStatus !== "connected"} />
                )}
              </div>
            </div>
          )}
          {activeSection === "home" && (
            <div className="flex-1 flex flex-col overflow-hidden">
              <PageHeader
                title={COPY.pages.home.title}
                subtitle={COPY.pages.home.subtitle}
              />
              <div className="flex-1 flex overflow-hidden gap-4 p-5">
              {/* Center Column: Chat & Stream */}
              <div className="flex-1 flex flex-col space-y-2.5 overflow-hidden min-w-0">
                <WorkspaceOverview
                  connected={connectionStatus === "connected"}
                  online={isOllamaOnline === true && installedModels.includes(activeModel)}
                  metrics={metrics}
                  onCommand={sendUserMessage}
                  nextUp={
                    pendingApprovals.length > 0
                      ? `${pendingApprovals.length} pending approval${pendingApprovals.length === 1 ? "" : "s"}`
                      : tasks.find((t) => t.status === "pending")?.title ||
                        dueAssignments.find((a: any) => a.status === "pending")?.title
                  }
                />
                {/* Prominent Pending Approval Card at the top */}
                {pendingApprovals.length > 0 && (
                  <HomeApprovalCard
                    approvals={pendingApprovals}
                    onDecide={async (id, decision, reason) => {
                      await decideApproval(id, decision, reason);
                      refreshAllData();
                    }}
                  />
                )}

                {/* Active Agent or Operator Run Progress Card */}
                {(activeAgentRun || computerUseStatus.recent_actions.length > 0 || activeOperatorRun) && (
                  <ActiveRunCard
                    activeAgent={activeAgentRun}
                    computerUseStatus={computerUseStatus}
                    activeOperatorRun={activeOperatorRun}
                    onPauseAgent={handlePauseAgent}
                    onResumeAgent={handleResumeAgent}
                    onCancelAgent={handleCancelAgent}
                    onEmergencyStopCU={handleEmergencyStopComputerUse}
                    onCancelOperatorRun={() => setActiveOperatorRun(null)}
                  />
                )}

                {/* Primary Chat Stream & Input */}
                <ChatPanel
                  messages={messages}
                  onSendMessage={sendUserMessage}
                  onMicToggle={handleMicToggle}
                  isListening={orbState === "listening" || isRecording}
                  isKillSwitchActive={killSwitchActive}
                  isStreaming={isStreaming}
                  onStopGeneration={stopGeneration}
                  activeModel={activeModel}
                  orbState={orbState}
                  deviceTask={deviceTask}
                />
              </div>

              {/* Right Column: Collapsible Today Sidebar */}
              {formCommand ? <FormCommandTask command={formCommand} halted={killSwitchActive || connectionStatus !== "connected"} onClose={() => { setFormCommand(null); sendUserMessage("Cancel form filling"); }} /> : <TodaySidebar
                tasks={tasks}
                scheduledJobs={scheduledJobs}
                assignments={dueAssignments}
                briefing={todayBriefing}
                onGenerateBriefing={handleGenerateBriefing}
                onNavigateSection={(sec, subTab) => {
                  setActiveSection(sec as HudSection);
                  if (sec === "tasks" && subTab) setTasksSubTab(subTab === "scheduler" ? "reminders" : subTab as any);
                  if (sec === "activity" && subTab) setActivitySubTab(subTab as any);
                }}
                isCollapsed={isTodayCollapsed}
                onToggleCollapse={() => setIsTodayCollapsed(!isTodayCollapsed)}
              />}
              </div>
            </div>
          )}

          {/* SECTION 2: TASKS */}
          {activeSection === "tasks" && (
            <div className="flex-1 flex flex-col overflow-hidden">
              <PageHeader
                title={COPY.pages.tasks.title}
                subtitle={COPY.pages.tasks.subtitle}
                tabs={
                  <Tabs
                    activeId={tasksSubTab}
                    onChange={setTasksSubTab}
                    ariaLabel="Tasks sections"
                    items={[
                      { id: "reminders", label: "Reminders & Scheduler", icon: <Clock size={14} /> },
                      { id: "student", label: "Student Life", icon: <GraduationCap size={14} /> },
                      { id: "briefing", label: "Briefings", icon: <Sun size={14} /> },
                    ]}
                  />
                }
              />
              <div className="flex-1 overflow-hidden p-5">
                {tasksSubTab === "reminders" && <RemindersSchedulerPanel />}
                {tasksSubTab === "student" && <StudentDashboardPanel />}
                {tasksSubTab === "briefing" && <BriefingPanel />}
              </div>
            </div>
          )}

          {/* SECTION 3: ACTIVITY */}
          {activeSection === "activity" && (
            <div className="flex-1 flex flex-col overflow-hidden">
              <PageHeader
                title={COPY.pages.activity.title}
                subtitle={COPY.pages.activity.subtitle}
                tabs={
                  <Tabs
                    activeId={activitySubTab}
                    onChange={setActivitySubTab}
                    ariaLabel="Activity sections"
                    items={[
                      {
                        id: "approvals",
                        label: "Approvals Queue",
                        icon: <ShieldAlert size={14} />,
                        badge: pendingApprovals.length > 0 ? pendingApprovals.length : undefined,
                      },
                      { id: "audit", label: "Audit Ledger", icon: <Activity size={14} /> },
                      { id: "agent", label: "Agent Loop", icon: <Bot size={14} /> },
                      { id: "computer_use", label: "Computer Use", icon: <Monitor size={14} /> },
                      { id: "operator", label: "Operator Workflows", icon: <Zap size={14} /> },
                    ]}
                  />
                }
              />
              <div className="flex-1 overflow-hidden p-5">
                {activitySubTab === "approvals" && (
                  <ApprovalQueuePanel
                    approvals={pendingApprovals}
                    onDecide={async (id, decision, reason) => {
                      await decideApproval(id, decision, reason);
                      refreshAllData();
                    }}
                  />
                )}
                {activitySubTab === "audit" && <AuditViewerPanel entries={auditLogs} />}
                {activitySubTab === "agent" && (
                  <AgentExecutionPanel
                    executions={agentExecutions}
                    onExecuteGoal={handleExecuteAgentGoal}
                    onPause={handlePauseAgent}
                    onResume={handleResumeAgent}
                    onCancel={handleCancelAgent}
                    onRetry={handleRetryAgent}
                  />
                )}
                {activitySubTab === "computer_use" && (
                  <ComputerUsePanel
                    status={computerUseStatus}
                    onEmergencyStop={handleEmergencyStopComputerUse}
                    onTriggerScreenshot={handleCaptureScreenshot}
                  />
                )}
                {activitySubTab === "operator" && (
                  <DesktopOperatorPanel
                    onSelectApprovalTab={() => setActivitySubTab("approvals")}
                  />
                )}
              </div>
            </div>
          )}

          {/* SECTION 4: MEMORY & FILES */}
          {activeSection === "memory" && (
            <div className="flex-1 flex flex-col overflow-hidden">
              <PageHeader
                title={COPY.pages.memory.title}
                subtitle={COPY.pages.memory.subtitle}
                tabs={
                  <Tabs
                    activeId={memorySubTab}
                    onChange={setMemorySubTab}
                    ariaLabel="Memory and file sections"
                    items={[
                      { id: "personal", label: "Memory Center" },
                      { id: "vault", label: "Private Vault" },
                      { id: "forms", label: "Form Review" },
                      { id: "memories", label: "Memories", icon: <Brain size={14} /> },
                      { id: "knowledge", label: "Knowledge Base", icon: <FileText size={14} /> },
                      { id: "snapshots", label: "Snapshots", icon: <Database size={14} /> },
                    ]}
                  />
                }
              />
              <div className="flex-1 overflow-hidden p-5">
                {memorySubTab === "personal" && <PersonalCenterPanel />}
                {memorySubTab === "forms" && <FormReviewPanel halted={killSwitchActive || connectionStatus !== "connected"} />}
                {memorySubTab === "vault" && <VaultPanel halted={killSwitchActive || connectionStatus !== "connected"} />}
                {memorySubTab === "memories" && (
                  <MemoryManagerPanel
                    memories={memories}
                    onCreateMemory={handleCreateMemory}
                    onDeleteMemory={handleDeleteMemory}
                    onWipeData={handleWipeData}
                  />
                )}
                {memorySubTab === "knowledge" && (
                  <KnowledgeBasePanel
                    status={knowledgeStatus}
                    onIndexFolder={handleIndexKnowledge}
                    onPause={handlePauseKnowledge}
                    onResume={handleResumeKnowledge}
                  />
                )}
                {memorySubTab === "snapshots" && (
                  <SnapshotsPanel
                    snapshots={snapshots}
                    onRestoreSnapshot={handleRestoreSnapshot}
                  />
                )}
              </div>
            </div>
          )}

          {/* SECTION 5: RESEARCH */}
          {activeSection === "research" && (
            <div className="flex-1 overflow-hidden">
              <ResearchPanel
                queries={researchQueries}
                monitors={pageMonitors}
                onExecuteSearch={handleExecuteSearch}
                onCreateMonitor={handleCreateMonitor}
              />
            </div>
          )}

          {/* SECTION 7: ROBOTICS TRAINING STUDIO */}
          {activeSection === "robotics" && (
            <div className="flex-1 overflow-hidden h-full">
              <TrainingStudioPanel
                isPopout={false}
                telemetryStream={roboticsTelemetry}
                startStream={startRoboticsStream}
                stopStream={stopRoboticsStream}
                connectionStatus={connectionStatus}
              />
            </div>
          )}

          {/* SECTION 6: SETTINGS */}
          {activeSection === "settings" && (
            <div className="flex-1 overflow-hidden">
              <SettingsView
                autonomyLevel={autonomyLevel}
                onAutonomyChange={updateAutonomy}
                installedModels={installedModels}
                activeModel={activeModel}
                onSelectModel={selectModel}
                isBenchmarking={isBenchmarking}
                benchmarkResults={benchmarkResults}
                onRunBenchmark={runBenchmark}
                voiceStackStatus={voiceStackStatus}
                onSelectVoice={selectVoice}
                onSetSpeechRate={setSpeechRate}
                onSetMuted={setMuted}
                onToggleWakeWord={toggleWakeWord}
                metrics={metrics}
                connectionStatus={connectionStatus}
                allowlist={allowlist}
                onAddApp={handleAddApp}
                onRemoveApp={handleRemoveApp}
                onAddFolder={handleAddFolder}
                onRemoveFolder={handleRemoveFolder}
                onAddDomain={handleAddDomain}
                onRemoveDomain={handleRemoveDomain}
                onWipeData={handleWipeData}
                onToast={addLocalToast}
              />
            </div>
          )}
        </main>
      </div>

      {/* 3. DISCONNECTED SETUP MODAL CARD */}
      {connectionStatus === "disconnected" && (
        <SetupConnectionCard
          onRetry={() => window.location.reload()}
          isConnecting={false}
        />
      )}

      {/* 4. DEDUPLICATED TOAST NOTIFICATIONS */}
      <aside aria-label="System Notifications">
        <NotificationCenter
          notifications={[...localToasts, ...notifications]}
          onDismiss={handleDismissNotification}
        />
      </aside>

      {/* 5. CTRL+K COMMAND PALETTE */}
      <CommandPalette
        open={commandOpen}
        onClose={() => setCommandOpen(false)}
        onSelectSection={(sec) => setActiveSection(sec)}
        resolvedTheme={resolvedTheme}
        onSetTheme={setThemePref}
      />
    </div>
  );
};

export default App;
