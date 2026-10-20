import React, { useState } from "react";
import { Settings as SettingsIcon, Volume2, VolumeX } from "lucide-react";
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
import { OrbState } from "./types/hud";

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
  } = useJarvisWebSocket();

  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [soundEnabled, setSoundEnabled] = useState(true);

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
          {/* Angular Geometric Superman/Stark Crest */}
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
              Operating Interface • Phase 4 Voice In / Voice Out • STARK INDUSTRIES COCKPIT TELEMETRY
            </p>
          </div>
        </div>

        {/* Operating Mode Selector, Audio FX, Settings & Kill Switch */}
        <div className="flex items-center space-x-3.5 font-mono">
          {/* Autonomy Mode toggles (LOCAL = balanced, ONLINE = ask-everything, TURBO = turbo) */}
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

          {/* Sound Synthesizer Feedback Toggle */}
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

          {/* Settings Drawer Button */}
          <button
            onClick={() => setIsSettingsOpen(true)}
            className="p-2 rounded border border-cyanGlow/30 bg-black/50 text-cyanGlow hover:border-cyanGlow transition cursor-pointer flex items-center justify-center"
            title="Open Configuration Drawer"
            aria-label="Settings"
          >
            <SettingsIcon size={16} />
          </button>

          {/* Global Kill Switch */}
          <KillSwitch active={killSwitchActive} onToggle={toggleKillSwitch} />
        </div>
      </header>
      {/* END: TopSystemBar */}

      {/* Main Content Area */}
      <div className="flex-1 p-3 flex flex-col space-y-3 overflow-hidden">
        {/* Live System Telemetry Strip */}
        <StatusStrip
          connectionStatus={connectionStatus}
          metrics={metrics}
          autonomyLevel={autonomyLevel}
          onOpenSettings={() => setIsSettingsOpen(true)}
        />

        {/* BEGIN: MainCommandCockpit (3-Column Layout) */}
        <main className="flex-1 grid grid-cols-12 gap-3.5 overflow-hidden">
          {/* ========================================== */}
          {/* LEFT COLUMN: ARC REACTOR, AUDIT & TASKS   */}
          {/* ========================================== */}
          <aside
            className="col-span-12 xl:col-span-3 flex flex-col space-y-3 overflow-y-auto pr-0.5 h-full"
            data-purpose="left-tactical-column"
          >
            {/* MODULE 1: THE JARVIS ARC REACTOR CORE */}
            <CoreOrb
              state={orbState}
              onStateCycle={handleOrbCycle}
              isRecording={isRecording}
              micLevel={micLevel}
              onStartRecording={startRecording}
              onStopRecording={stopRecording}
            />

            {/* MODULE 2: SECURITY & AUDIT EVENT STREAM */}
            <AuditPanel entries={auditLogs} />

            {/* MODULE 3: DIRECTIVES & TASK QUEUE */}
            <TasksPanel
              tasks={tasks}
              onCreateTask={createTask}
              onToggleTask={toggleTask}
              onDeleteTask={deleteTask}
            />
          </aside>

          {/* ========================================== */}
          {/* CENTER COLUMN: TACTICAL RADAR & CONSOLE    */}
          {/* ========================================== */}
          <section
            className="col-span-12 xl:col-span-6 flex flex-col space-y-3 h-full overflow-hidden"
            data-purpose="center-command-column"
          >
            {/* MODULE 4: HOLOGRAPHIC TACTICAL RADAR & HUD VIEWFINDER */}
            <TacticalRadar
              onQuickAction={handleQuickAction}
              activeModel={activeModel}
              onSelectModel={selectModel}
              installedModels={installedModels}
            />

            {/* MODULE 5: COMMAND CONSOLE & INTERACTIVE STREAM */}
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

          {/* ========================================== */}
          {/* RIGHT COLUMN: HARDWARE MATRIX & TELEMETRY  */}
          {/* ========================================== */}
          <aside
            className="col-span-12 xl:col-span-3 flex flex-col space-y-3 overflow-y-auto pl-0.5 h-full"
            data-purpose="right-telemetry-column"
          >
            {/* MODULE 6, 7, 8: HARDWARE TELEMETRY, OLLAMA SPECS, EXEC LOG */}
            <HardwareTelemetry
              metrics={metrics}
              activeModel={activeModel}
              onRunBenchmark={() => runBenchmark(activeModel)}
              isBenchmarking={isBenchmarking}
            />
          </aside>
        </main>
      </div>

      {/* Floating Notifications */}
      <NotificationCenter
        notifications={notifications}
        onDismiss={dismissNotification}
      />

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
