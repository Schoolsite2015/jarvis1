import React, { useEffect, useState } from "react";
import {
  Activity,
  Archive,
  BookOpen,
  Bot,
  Brain,
  Clock,
  Globe,
  GraduationCap,
  LayoutDashboard,
  Monitor,
  Settings as SettingsIcon,
  Shield,
  ShieldAlert,
  Sun,
  Volume2,
  VolumeX,
} from "lucide-react";
import { useJarvisWebSocket } from "./hooks/useJarvisWebSocket";
import { CoreOrb } from "./components/CoreOrb";
import { StatusStrip } from "./components/StatusStrip";
import { KillSwitch } from "./components/KillSwitch";
import { ChatPanel } from "./components/ChatPanel";
import { TacticalRadar } from "./components/TacticalRadar";
import { HardwareTelemetry } from "./components/HardwareTelemetry";
import { AuditPanel } from "./components/AuditPanel";
import { TasksPanel } from "./components/TasksPanel";
import { SettingsDrawer } from "./components/SettingsDrawer";
import { NotificationCenter } from "./components/NotificationCenter";
import { ApprovalQueuePanel } from "./components/ApprovalQueuePanel";
import { AuditViewerPanel } from "./components/AuditViewerPanel";
import { AllowlistEditorPanel } from "./components/AllowlistEditorPanel";
import { MemoryManagerPanel } from "./components/MemoryManagerPanel";
import { KnowledgeBasePanel } from "./components/KnowledgeBasePanel";
import { SnapshotsPanel } from "./components/SnapshotsPanel";
import { ResearchPanel } from "./components/ResearchPanel";
import { AgentExecutionPanel } from "./components/AgentExecutionPanel";
import { ComputerUsePanel } from "./components/ComputerUsePanel";
import { RemindersSchedulerPanel } from "./components/RemindersSchedulerPanel";
import { BriefingPanel } from "./components/BriefingPanel";
import { StudentDashboardPanel } from "./components/StudentDashboardPanel";
import { api } from "./api/client";
import {
  AgentExecution,
  AllowlistState,
  ComputerUseStatus,
  MemoryItem,
  OrbState,
  PageMonitor,
  ResearchQuery,
  SafetySnapshot,
} from "./types/hud";

type HudTab =
  | "cockpit"
  | "scheduler"
  | "briefing"
  | "student"
  | "approvals"
  | "agent"
  | "computer_use"
  | "research"
  | "memories"
  | "knowledge"
  | "snapshots"
  | "audit"
  | "allowlist";

export const App: React.FC = () => {
  const {
    connectionStatus,
    orbState,
    autonomyLevel,
    killSwitchActive,
    installedModels,
    activeModel,
    isStreaming,
    isBenchmarking,
    benchmarkResults,
    metrics,
    messages,
    auditLogs,
    notifications,
    tasks,
    isRecording,
    micLevel,
    voiceStackStatus,
    sendUserMessage,
    stopGeneration,
    selectModel,
    runBenchmark,
    toggleKillSwitch,
    updateAutonomy,
    triggerTestState,
    dismissNotification,
    createTask,
    toggleTask,
    deleteTask,
    startRecording,
    stopRecording,
    selectVoice,
    setSpeechRate,
    setMuted,
    toggleWakeWord,
    pendingApprovals,
    decideApproval,
  } = useJarvisWebSocket();

  const [activeTab, setActiveTab] = useState<HudTab>("cockpit");
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [soundEnabled, setSoundEnabled] = useState(true);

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

  // Initial Data Fetching from Hardened Authenticated Endpoints
  const refreshAllData = async () => {
    try {
      const [al, mems, kStat, snaps, mons, exes, cuStat, cuWins] = await Promise.allSettled([
        api.getAllowlist(),
        api.getMemories(),
        api.getKnowledgeStatus(),
        api.getSnapshots(),
        api.getMonitors(),
        api.getAgentExecutions(),
        api.getComputerUseStatus(),
        api.getComputerUseWindows(),
      ]);

      if (al.status === "fulfilled" && al.value) setAllowlist(al.value);
      if (mems.status === "fulfilled" && Array.isArray(mems.value)) setMemories(mems.value);
      if (kStat.status === "fulfilled" && kStat.value) {
        const val = kStat.value;
        setKnowledgeStatus({
          status: val.status || (val.is_indexing ? "indexing" : (val.is_paused ? "paused" : "idle")),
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
    await api.deleteMemory(id);
    setMemories((prev) => prev.filter((m) => m.id !== id));
  };

  const handleWipeData = async (scope: "memories_only" | "everything", deleteBackups: boolean) => {
    await api.wipeData(scope, deleteBackups);
    setMemories([]);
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

  // Cycle states on orb click: dev-only testing flag, disabled in production
  const handleOrbCycle = () => {
    if (!import.meta.env.DEV) return;
    const states: OrbState[] = ["idle", "listening", "thinking", "speaking", "error"];
    const nextIdx = (states.indexOf(orbState) + 1) % states.length;
    triggerTestState(states[nextIdx]);
  };

  const handleMicToggle = () => {
    if (orbState === "listening" || isRecording) {
      stopRecording();
      triggerTestState("idle");
    } else {
      startRecording();
    }
  };

  const handleQuickAction = (actionText: string) => {
    sendUserMessage(actionText);
  };

  return (
    <div className="flex flex-col min-h-screen text-xs select-none bg-void text-hudText">
      {/* Scanlines overlay for filmic Iron Man / Sci-Fi tactile visual */}
      <div className="fixed inset-0 hud-scanlines z-50 pointer-events-none opacity-40" />

      {/* BEGIN: TopSystemBar */}
      <header
        className="w-full bg-panelDark/95 border-b border-cyanGlow/25 px-5 py-2.5 flex items-center justify-between sticky top-0 z-40 backdrop-blur-md"
        data-purpose="top-hud-bar"
      >
        {/* Branding & Shield Crest */}
        <div className="flex items-center space-x-3.5">
          <div className="relative w-8 h-8 flex items-center justify-center shrink-0">
            <svg
              className="w-8 h-8 text-cyanGlow filter drop-shadow-[0_0_8px_rgba(0,229,255,0.7)]"
              viewBox="0 0 100 100"
            >
              <polygon
                fill="rgba(8,120,249,0.18)"
                points="50,5 92,26 80,82 50,96 20,82 8,26"
                stroke="#00E5FF"
                strokeLinejoin="round"
                strokeWidth="3"
              />
              <polygon
                fill="none"
                points="50,18 78,34 68,74 50,83 32,74 22,34"
                stroke="#FF3048"
                strokeWidth="2.5"
              />
              <path
                d="M42,35 L58,35 L58,45 L44,57 L58,57 L58,67 L40,67"
                fill="none"
                stroke="#00E5FF"
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth="3"
              />
            </svg>
          </div>

          <div>
            <div className="flex items-baseline space-x-2">
              <h1 className="text-base font-bold tracking-widest text-white font-mono flex items-center gap-2">
                JARVIS HUD
                <span className="text-cyanGlow font-black text-sm">J.A.R.V.I.S.</span>
                <span className="inline-block w-2 h-2 rounded-full bg-cyanGlow animate-ping" />
              </h1>
              <span className="text-xs tracking-widest uppercase text-cyanGlow font-mono font-semibold">
                TACTICAL OPERATING SYSTEM // V4.2 PROT
              </span>
            </div>
            <p className="text-xs text-steelMuted tracking-wider font-mono">
              Operating Interface • Phase 4 Voice In / Voice Out • Phase 9.5 Hardened Core
            </p>
          </div>
        </div>

        {/* Operating Mode Selector, Audio FX, Settings & Kill Switch */}
        <div className="flex items-center space-x-3.5 font-mono">
          <div className="inline-flex p-0.5 rounded border border-cyanGlow/30 bg-black/60 text-xs" id="mode-selector">
            <button
              onClick={() => updateAutonomy("Balanced")}
              className={`px-3 py-1 rounded font-bold transition-all cursor-pointer ${
                autonomyLevel === "Balanced"
                  ? "bg-cyanGlow text-black shadow-[0_0_10px_rgba(0,229,255,0.4)]"
                  : "text-steelMuted hover:text-white"
              }`}
            >
              LOCAL
            </button>
            <button
              onClick={() => updateAutonomy("Ask-Everything")}
              className={`px-3 py-1 rounded font-bold transition-all cursor-pointer ${
                autonomyLevel === "Ask-Everything"
                  ? "bg-heroBlue text-white shadow-[0_0_10px_rgba(8,120,249,0.5)]"
                  : "text-steelMuted hover:text-white"
              }`}
            >
              ONLINE
            </button>
            <button
              onClick={() => updateAutonomy("Turbo")}
              className={`px-3 py-1 rounded font-bold transition-all flex items-center gap-1 cursor-pointer ${
                autonomyLevel === "Turbo"
                  ? "bg-crimsonCore text-white shadow-[0_0_12px_rgba(255,48,72,0.6)]"
                  : "text-steelMuted hover:text-cyanGlow"
              }`}
            >
              <span>⬡ TURBO</span>
            </button>
          </div>

          <button
            onClick={() => {
              const next = !soundEnabled;
              setSoundEnabled(next);
              setMuted(!next);
            }}
            className="p-2 rounded border border-cyanGlow/30 bg-black/50 text-cyanGlow hover:border-cyanGlow transition cursor-pointer"
            title="Toggle Voice Synthesizer Audio"
          >
            {soundEnabled ? <Volume2 size={16} /> : <VolumeX size={16} className="text-steelMuted" />}
          </button>

          <button
            onClick={() => setIsSettingsOpen(true)}
            className="p-2 rounded border border-cyanGlow/30 bg-black/50 text-cyanGlow hover:border-cyanGlow transition cursor-pointer flex items-center justify-center"
            title="Open Configuration Drawer"
            aria-label="Settings"
          >
            <SettingsIcon size={16} />
          </button>

          <KillSwitch active={killSwitchActive} onToggle={toggleKillSwitch} />
        </div>
      </header>

      {/* Floating Pending Approval Alert Pill */}
      {pendingApprovals.length > 0 && activeTab !== "approvals" && (
        <aside aria-label="Action Approvals Required" className="fixed top-16 right-6 z-50 animate-bounce">
          <button
            onClick={() => setActiveTab("approvals")}
            className="flex items-center gap-2 px-4 py-2 rounded-full bg-crimsonCore/90 text-white font-mono font-bold text-xs shadow-[0_0_16px_rgba(255,48,72,0.8)] border border-white cursor-pointer"
          >
            <ShieldAlert className="w-4 h-4 animate-spin" />
            <span>{pendingApprovals.length} ACTION(S) AWAITING APPROVAL</span>
          </button>
        </aside>
      )}

      {/* Tactical Subsystem Navigation Bar */}
      <nav aria-label="Tactical Subsystem Navigation" className="w-full bg-black/70 border-b border-cyanGlow/20 px-4 py-1.5 flex items-center space-x-1 font-mono text-xs overflow-x-auto">
        <button
          onClick={() => setActiveTab("cockpit")}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
            activeTab === "cockpit"
              ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 shadow-[0_0_8px_rgba(0,229,255,0.3)] font-bold"
              : "text-steelMuted hover:text-white"
          }`}
        >
          <LayoutDashboard className="w-3.5 h-3.5" />
          <span>COCKPIT</span>
        </button>

        <button
          onClick={() => setActiveTab("scheduler")}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
            activeTab === "scheduler"
              ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 shadow-[0_0_8px_rgba(0,229,255,0.3)] font-bold"
              : "text-steelMuted hover:text-white"
          }`}
        >
          <Clock className="w-3.5 h-3.5" />
          <span>SCHEDULER</span>
        </button>

        <button
          onClick={() => setActiveTab("briefing")}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
            activeTab === "briefing"
              ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 shadow-[0_0_8px_rgba(0,229,255,0.3)] font-bold"
              : "text-steelMuted hover:text-white"
          }`}
        >
          <Sun className="w-3.5 h-3.5" />
          <span>BRIEFING</span>
        </button>

        <button
          onClick={() => setActiveTab("student")}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
            activeTab === "student"
              ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 shadow-[0_0_8px_rgba(0,229,255,0.3)] font-bold"
              : "text-steelMuted hover:text-white"
          }`}
        >
          <GraduationCap className="w-3.5 h-3.5" />
          <span>STUDENT LIFE</span>
        </button>

        <button
          onClick={() => setActiveTab("approvals")}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer relative ${
            activeTab === "approvals"
              ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 shadow-[0_0_8px_rgba(0,229,255,0.3)] font-bold"
              : "text-steelMuted hover:text-white"
          }`}
        >
          <ShieldAlert className="w-3.5 h-3.5" />
          <span>APPROVALS</span>
          {pendingApprovals.length > 0 && (
            <span className="px-1.5 py-0.2 rounded-full bg-crimsonCore text-white text-[10px] font-bold">
              {pendingApprovals.length}
            </span>
          )}
        </button>

        <button
          onClick={() => setActiveTab("agent")}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
            activeTab === "agent"
              ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 shadow-[0_0_8px_rgba(0,229,255,0.3)] font-bold"
              : "text-steelMuted hover:text-white"
          }`}
        >
          <Bot className="w-3.5 h-3.5" />
          <span>AGENT LOOP</span>
        </button>

        <button
          onClick={() => setActiveTab("computer_use")}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
            activeTab === "computer_use"
              ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 shadow-[0_0_8px_rgba(0,229,255,0.3)] font-bold"
              : "text-steelMuted hover:text-white"
          }`}
        >
          <Monitor className="w-3.5 h-3.5" />
          <span>COMPUTER USE</span>
        </button>

        <button
          onClick={() => setActiveTab("research")}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
            activeTab === "research"
              ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 shadow-[0_0_8px_rgba(0,229,255,0.3)] font-bold"
              : "text-steelMuted hover:text-white"
          }`}
        >
          <Globe className="w-3.5 h-3.5" />
          <span>RESEARCH</span>
        </button>

        <button
          onClick={() => setActiveTab("memories")}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
            activeTab === "memories"
              ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 shadow-[0_0_8px_rgba(0,229,255,0.3)] font-bold"
              : "text-steelMuted hover:text-white"
          }`}
        >
          <Brain className="w-3.5 h-3.5" />
          <span>MEMORIES</span>
        </button>

        <button
          onClick={() => setActiveTab("knowledge")}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
            activeTab === "knowledge"
              ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 shadow-[0_0_8px_rgba(0,229,255,0.3)] font-bold"
              : "text-steelMuted hover:text-white"
          }`}
        >
          <BookOpen className="w-3.5 h-3.5" />
          <span>KNOWLEDGE</span>
        </button>

        <button
          onClick={() => setActiveTab("snapshots")}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
            activeTab === "snapshots"
              ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 shadow-[0_0_8px_rgba(0,229,255,0.3)] font-bold"
              : "text-steelMuted hover:text-white"
          }`}
        >
          <Archive className="w-3.5 h-3.5" />
          <span>SNAPSHOTS</span>
        </button>

        <button
          onClick={() => setActiveTab("audit")}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
            activeTab === "audit"
              ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 shadow-[0_0_8px_rgba(0,229,255,0.3)] font-bold"
              : "text-steelMuted hover:text-white"
          }`}
        >
          <Activity className="w-3.5 h-3.5" />
          <span>AUDIT LEDGER</span>
        </button>

        <button
          onClick={() => setActiveTab("allowlist")}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
            activeTab === "allowlist"
              ? "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/40 shadow-[0_0_8px_rgba(0,229,255,0.3)] font-bold"
              : "text-steelMuted hover:text-white"
          }`}
        >
          <Shield className="w-3.5 h-3.5" />
          <span>ALLOWLIST</span>
        </button>
      </nav>

      {/* Main Content Area */}
      <main className="flex-1 p-3 flex flex-col space-y-3 overflow-hidden">
        {/* Live System Telemetry Strip */}
        <StatusStrip
          connectionStatus={connectionStatus}
          metrics={metrics}
          autonomyLevel={autonomyLevel}
          onOpenSettings={() => setIsSettingsOpen(true)}
        />

        {/* View Routing */}
        <div className="flex-1 overflow-hidden">
          {activeTab === "cockpit" && (
            <div className="h-full grid grid-cols-12 gap-3.5 overflow-hidden">
              {/* LEFT COLUMN: ARC REACTOR, AUDIT & TASKS */}
              <aside
                className="col-span-12 xl:col-span-3 flex flex-col space-y-3 overflow-y-auto pr-0.5 h-full"
                data-purpose="left-tactical-column"
              >
                <CoreOrb
                  state={orbState}
                  onStateCycle={handleOrbCycle}
                  isRecording={isRecording}
                  micLevel={micLevel}
                  onStartRecording={startRecording}
                  onStopRecording={stopRecording}
                />
                <AuditPanel entries={auditLogs} />
                <TasksPanel
                  tasks={tasks}
                  onCreateTask={createTask}
                  onToggleTask={toggleTask}
                  onDeleteTask={deleteTask}
                />
              </aside>

              {/* CENTER COLUMN: TACTICAL RADAR & CHAT */}
              <section
                className="col-span-12 xl:col-span-6 flex flex-col space-y-3 h-full overflow-hidden"
                data-purpose="center-command-column"
              >
                <TacticalRadar
                  onQuickAction={handleQuickAction}
                  activeModel={activeModel}
                  onSelectModel={selectModel}
                  installedModels={installedModels}
                />
                <ChatPanel
                  messages={messages}
                  onSendMessage={sendUserMessage}
                  onMicToggle={handleMicToggle}
                  isListening={orbState === "listening" || isRecording}
                  isKillSwitchActive={killSwitchActive}
                  isStreaming={isStreaming}
                  onStopGeneration={stopGeneration}
                  activeModel={activeModel}
                />
              </section>

              {/* RIGHT COLUMN: HARDWARE MATRIX */}
              <aside
                className="col-span-12 xl:col-span-3 flex flex-col space-y-3 overflow-y-auto pl-0.5 h-full"
                data-purpose="right-telemetry-column"
              >
                <HardwareTelemetry
                  metrics={metrics}
                  activeModel={activeModel}
                  onRunBenchmark={() => runBenchmark(activeModel)}
                  isBenchmarking={isBenchmarking}
                />
              </aside>
            </div>
          )}

          {activeTab === "scheduler" && <RemindersSchedulerPanel />}

          {activeTab === "briefing" && <BriefingPanel />}

          {activeTab === "student" && <StudentDashboardPanel />}

          {activeTab === "approvals" && (
            <ApprovalQueuePanel
              approvals={pendingApprovals}
              onDecide={async (id, decision, reason) => {
                decideApproval(id, decision, reason);
              }}
            />
          )}

          {activeTab === "agent" && (
            <AgentExecutionPanel
              executions={agentExecutions}
              onExecuteGoal={handleExecuteAgentGoal}
              onPause={handlePauseAgent}
              onResume={handleResumeAgent}
              onCancel={handleCancelAgent}
              onRetry={handleRetryAgent}
            />
          )}

          {activeTab === "computer_use" && (
            <ComputerUsePanel
              status={computerUseStatus}
              onEmergencyStop={handleEmergencyStopComputerUse}
              onTriggerScreenshot={handleCaptureScreenshot}
            />
          )}

          {activeTab === "research" && (
            <ResearchPanel
              queries={researchQueries}
              monitors={pageMonitors}
              onExecuteSearch={handleExecuteSearch}
              onCreateMonitor={handleCreateMonitor}
            />
          )}

          {activeTab === "memories" && (
            <MemoryManagerPanel
              memories={memories}
              onCreateMemory={handleCreateMemory}
              onDeleteMemory={handleDeleteMemory}
              onWipeData={handleWipeData}
            />
          )}

          {activeTab === "knowledge" && (
            <KnowledgeBasePanel
              status={knowledgeStatus}
              onIndexFolder={handleIndexKnowledge}
              onPause={handlePauseKnowledge}
              onResume={handleResumeKnowledge}
            />
          )}

          {activeTab === "snapshots" && (
            <SnapshotsPanel
              snapshots={snapshots}
              onRestoreSnapshot={handleRestoreSnapshot}
            />
          )}

          {activeTab === "audit" && <AuditViewerPanel entries={auditLogs} />}

          {activeTab === "allowlist" && (
            <AllowlistEditorPanel
              allowlist={allowlist}
              onAddApp={handleAddApp}
              onRemoveApp={handleRemoveApp}
              onAddFolder={handleAddFolder}
              onRemoveFolder={handleRemoveFolder}
              onAddDomain={handleAddDomain}
              onRemoveDomain={handleRemoveDomain}
            />
          )}
        </div>
      </main>

      {/* Floating Notifications */}
      <aside aria-label="System Notifications">
        <NotificationCenter
          notifications={notifications}
          onDismiss={dismissNotification}
        />
      </aside>

      {/* Settings Drawer */}
      <SettingsDrawer
        isOpen={isSettingsOpen}
        onClose={() => setIsSettingsOpen(false)}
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
      />
    </div>
  );
};
export default App;
