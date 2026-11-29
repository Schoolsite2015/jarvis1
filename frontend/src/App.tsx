import React, { useEffect, useState } from "react";
import {
  Activity,
  Bot,
  Brain,
  Clock,
  Database,
  FileText,
  GraduationCap,
  Mic,
  Monitor,
  Settings as SettingsIcon,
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

  // Sidebar Layout State
  const [isNavCollapsed, setIsNavCollapsed] = useState(false);
  const [isTodayCollapsed, setIsTodayCollapsed] = useState(false);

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

  const getConnectionDotClass = () => {
    switch (connectionStatus) {
      case "connected":
        return "bg-hudSuccess shadow-[0_0_8px_#00E6A0]";
      case "connecting":
        return "bg-amber-400 animate-pulse";
      default:
        return "bg-crimsonCore";
    }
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
      <div className="h-screen w-screen bg-[#080B10] overflow-hidden" data-testid="training-studio-popout">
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

  return (
    <div className="flex flex-col h-screen text-xs select-none bg-void text-hudText overflow-hidden font-sans">
      {/* 1. TOP COMPACT SYSTEM BAR (~40px) */}
      <header
      className="app-topbar h-14 bg-panelDark/95 border-b border-cyanGlow/20 px-5 flex items-center justify-between shrink-0 z-40 backdrop-blur-md font-mono"
        data-purpose="top-hud-bar"
      >
        {/* Brand & Connection Dot */}
        <div className="flex items-center space-x-3">
          <div className="flex items-center space-x-2">
            <h1 className="text-sm font-bold tracking-[0.3em] text-white m-0">JARVIS<span className="brand-period">.</span></h1>
            <div className="flex items-center space-x-1.5 px-2 py-0.5 rounded bg-black/50 border border-white/10 text-[11px]">
              <span className={`inline-block w-2 h-2 rounded-full ${getConnectionDotClass()}`} />
              <span className="text-steelMuted font-medium">{connectionStatus === "connected" ? "CORE CONNECTED" : getConnectionLabel()}</span>
            </div>
          </div>

          {/* Model Badge */}
          <button
            onClick={() => setActiveSection("settings")}
            className="px-2 py-0.5 rounded bg-cyanGlow/10 border border-cyanGlow/30 text-cyanGlow hover:bg-cyanGlow/20 text-[11px] font-semibold transition cursor-pointer flex items-center gap-1"
            title="Active Model (Click to configure in Settings)"
          >
            <span>{activeModel}</span>
          </button>

          {/* Ollama Real-Time Status Badge */}
          <button
            onClick={() => setActiveSection("settings")}
            className="hidden sm:flex items-center space-x-1 text-[11px] px-2 py-0.5 rounded bg-black/40 border border-white/5 hover:border-cyanGlow/30 transition cursor-pointer"
            title={
              isOllamaOnline === true
                ? "Local Ollama Brain is reachable (CPU-Only)"
                : isOllamaOnline === false
                ? "Ollama Offline: Run 'ollama serve' or configure in Settings"
                : "Checking Ollama connectivity..."
            }
          >
            <span
              className={`w-1.5 h-1.5 rounded-full ${
                isOllamaOnline === true
                  ? "bg-emerald-400"
                  : isOllamaOnline === false
                  ? "bg-crimsonCore animate-pulse"
                  : "bg-steelMuted"
              }`}
            />
            <span className={isOllamaOnline === false ? "text-crimsonCore font-semibold" : "text-steelMuted"}>
              {isOllamaOnline === true
                ? "Ollama: Online [CPU-Only]"
                : isOllamaOnline === false
                ? "Ollama: Offline"
                : "Ollama: Checking..."}
            </span>
          </button>

          {/* Mic Status */}
          <div className="hidden md:flex items-center space-x-1 text-[11px] text-steelMuted px-2 py-0.5 rounded bg-black/40 border border-white/5">
            <Mic size={12} className={isRecording ? "text-crimsonCore animate-pulse" : "text-cyanGlow"} />
            <span>{isRecording ? "Listening" : voiceStackStatus?.is_muted ? "Muted" : "Mic off"}</span>
          </div>
        </div>

        {/* Right Action Controls: Turbo Chip, Settings & Kill Switch */}
        <div className="flex items-center space-x-2.5">
          {/* Turbo Chip (Rendered ONLY when Turbo is active) */}
          {autonomyLevel === "Turbo" && (
            <div
              className="px-2.5 py-0.5 rounded border border-crimsonCore/60 bg-crimsonCore/20 text-crimsonCore text-[11px] font-bold shadow-[0_0_10px_rgba(255,48,72,0.3)] animate-pulse flex items-center gap-1"
              title="Turbo Mode Active: T1/T2 actions permitted within allowlisted paths."
            >
              <span>⬡ TURBO ACTIVE</span>
            </div>
          )}

          {/* Audio Synthesizer Mute Toggle */}
          <button
            onClick={() => setMuted(!voiceStackStatus?.is_muted)}
            className="p-1.5 rounded border border-cyanGlow/30 bg-black/50 text-cyanGlow hover:border-cyanGlow transition cursor-pointer"
            title="Toggle Voice Synthesizer Audio"
            aria-label="Toggle Voice Audio"
          >
            {voiceStackStatus?.is_muted ? <VolumeX size={14} className="text-steelMuted" /> : <Volume2 size={14} />}
          </button>

          {/* Settings Shortcut */}
          <button
            onClick={() => setActiveSection("settings")}
            className={`p-1.5 rounded border transition cursor-pointer ${
              activeSection === "settings"
                ? "border-cyanGlow bg-cyanGlow/20 text-cyanGlow"
                : "border-cyanGlow/30 bg-black/50 text-steelMuted hover:text-white"
            }`}
            title="Open Settings"
            aria-label="Settings"
          >
            <SettingsIcon size={14} />
          </button>

          {/* Compact Kill Switch */}
          <KillSwitch active={killSwitchActive} onToggle={toggleKillSwitch} />
        </div>
      </header>

      {/* 2. MAIN WORKSPACE WITH SLIM LEFT NAVIGATION */}
      <div className="flex-1 flex overflow-hidden">
        {/* Slim Left Navigation Sidebar */}
        <NavigationSidebar
          activeSection={activeSection}
          onSelectSection={(sec) => setActiveSection(sec)}
          pendingApprovalsCount={pendingApprovals.length}
          isCollapsed={isNavCollapsed}
          onToggleCollapse={() => setIsNavCollapsed(!isNavCollapsed)}
        />

        {/* Central Workspace Container */}
        <main className="flex-1 flex overflow-hidden p-3 bg-void">
          {/* SECTION 1: HOME */}
          {activeSection === "calls" && <CallCenterPanel />}
          {activeSection === "forms" && (
            <div className="flex-1 flex flex-col space-y-3 overflow-hidden" aria-label="Dedicated Form Filling Workspace">
              <div className="flex items-center gap-2 border-b border-cyanGlow/20 pb-2.5 font-mono text-xs">
                <button
                  onClick={() => setFormsSubTab("assistant")}
                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
                    formsSubTab === "assistant"
                      ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 font-bold"
                      : "text-steelMuted hover:text-white"
                  }`}
                >
                  <span>Live Form Filling</span>
                </button>
                <button
                  onClick={() => setFormsSubTab("intake")}
                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
                    formsSubTab === "intake"
                      ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 font-bold"
                      : "text-steelMuted hover:text-white"
                  }`}
                >
                  <span>Personal Vault Intake</span>
                </button>
              </div>
              <div className="flex-1 overflow-hidden">
                {formsSubTab === "assistant" ? (
                  <VaultPanel workflow halted={killSwitchActive || connectionStatus !== "connected"} command={formCommand || undefined} />
                ) : (
                  <VaultPanel initialTab="intake" halted={killSwitchActive || connectionStatus !== "connected"} />
                )}
              </div>
            </div>
          )}
          {activeSection === "home" && (
            <div className="flex-1 flex overflow-hidden gap-3">
              {/* Center Column: Chat & Stream */}
              <div className="flex-1 flex flex-col space-y-2.5 overflow-hidden min-w-0">
                <WorkspaceOverview connected={connectionStatus === "connected"} online={isOllamaOnline === true && installedModels.includes(activeModel)} state={orbState} metrics={metrics} onCommand={sendUserMessage} />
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
          )}

          {/* SECTION 2: TASKS */}
          {activeSection === "tasks" && (
            <div className="flex-1 flex flex-col space-y-3 overflow-hidden">
              {/* Segmented Control Bar */}
              <div className="flex items-center gap-2 border-b border-cyanGlow/20 pb-2.5 font-mono text-xs">
                <button
                  onClick={() => setTasksSubTab("reminders")}
                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
                    tasksSubTab === "reminders"
                      ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 font-bold"
                      : "text-steelMuted hover:text-white"
                  }`}
                >
                  <Clock size={14} />
                  <span>Reminders &amp; Scheduler</span>
                </button>
                <button
                  onClick={() => setTasksSubTab("student")}
                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
                    tasksSubTab === "student"
                      ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 font-bold"
                      : "text-steelMuted hover:text-white"
                  }`}
                >
                  <GraduationCap size={14} />
                  <span>Student Life</span>
                </button>
                <button
                  onClick={() => setTasksSubTab("briefing")}
                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
                    tasksSubTab === "briefing"
                      ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 font-bold"
                      : "text-steelMuted hover:text-white"
                  }`}
                >
                  <Sun size={14} />
                  <span>Briefings</span>
                </button>
              </div>

              {/* Sub-Tab Views */}
              <div className="flex-1 overflow-hidden">
                {tasksSubTab === "reminders" && <RemindersSchedulerPanel />}
                {tasksSubTab === "student" && <StudentDashboardPanel />}
                {tasksSubTab === "briefing" && <BriefingPanel />}
              </div>
            </div>
          )}

          {/* SECTION 3: ACTIVITY */}
          {activeSection === "activity" && (
            <div className="flex-1 flex flex-col space-y-3 overflow-hidden">
              {/* Segmented Control Bar */}
              <div className="flex items-center gap-2 border-b border-cyanGlow/20 pb-2.5 font-mono text-xs overflow-x-auto">
                <button
                  onClick={() => setActivitySubTab("approvals")}
                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer relative ${
                    activitySubTab === "approvals"
                      ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 font-bold"
                      : "text-steelMuted hover:text-white"
                  }`}
                >
                  <ShieldAlert size={14} />
                  <span>Approvals Queue</span>
                  {pendingApprovals.length > 0 && (
                    <span className="px-1.5 py-0.2 rounded-full bg-crimsonCore text-white text-[10px] font-bold">
                      {pendingApprovals.length}
                    </span>
                  )}
                </button>
                <button
                  onClick={() => setActivitySubTab("audit")}
                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
                    activitySubTab === "audit"
                      ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 font-bold"
                      : "text-steelMuted hover:text-white"
                  }`}
                >
                  <Activity size={14} />
                  <span>Audit Ledger</span>
                </button>
                <button
                  onClick={() => setActivitySubTab("agent")}
                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
                    activitySubTab === "agent"
                      ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 font-bold"
                      : "text-steelMuted hover:text-white"
                  }`}
                >
                  <Bot size={14} />
                  <span>Agent Loop</span>
                </button>
                <button
                  onClick={() => setActivitySubTab("computer_use")}
                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
                    activitySubTab === "computer_use"
                      ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 font-bold"
                      : "text-steelMuted hover:text-white"
                  }`}
                >
                  <Monitor size={14} />
                  <span>Computer Use</span>
                </button>
                <button
                  onClick={() => setActivitySubTab("operator")}
                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
                    activitySubTab === "operator"
                      ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 font-bold"
                      : "text-steelMuted hover:text-white"
                  }`}
                >
                  <Zap size={14} />
                  <span>Operator Workflows</span>
                </button>
              </div>

              {/* Sub-Tab Views */}
              <div className="flex-1 overflow-hidden">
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
            <div className="flex-1 flex flex-col space-y-3 overflow-hidden">
              {/* Segmented Control Bar */}
              <div className="flex items-center gap-2 border-b border-cyanGlow/20 pb-2.5 font-mono text-xs">
                <button onClick={() => setMemorySubTab("personal")} className="px-3 py-1.5 rounded border border-amber-300/30 text-amber-200">Memory Center</button>
                <button onClick={() => setMemorySubTab("vault")} className="px-3 py-1.5 rounded border border-amber-300/30 text-amber-200">Private Vault</button>
                <button onClick={() => setMemorySubTab("forms")} className="px-3 py-1.5 rounded border border-amber-300/30 text-amber-200">Form Review</button>
                <button
                  onClick={() => setMemorySubTab("memories")}
                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
                    memorySubTab === "memories"
                      ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 font-bold"
                      : "text-steelMuted hover:text-white"
                  }`}
                >
                  <Brain size={14} />
                  <span>Memories</span>
                </button>
                <button
                  onClick={() => setMemorySubTab("knowledge")}
                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
                    memorySubTab === "knowledge"
                      ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 font-bold"
                      : "text-steelMuted hover:text-white"
                  }`}
                >
                  <FileText size={14} />
                  <span>Knowledge Base</span>
                </button>
                <button
                  onClick={() => setMemorySubTab("snapshots")}
                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
                    memorySubTab === "snapshots"
                      ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 font-bold"
                      : "text-steelMuted hover:text-white"
                  }`}
                >
                  <Database size={14} />
                  <span>Snapshots</span>
                </button>
              </div>

              {/* Sub-Tab Views */}
              <div className="flex-1 overflow-hidden">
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
          notifications={notifications}
          onDismiss={dismissNotification}
        />
      </aside>
    </div>
  );
};

export default App;
