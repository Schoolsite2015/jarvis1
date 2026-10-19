import React, { useState } from "react";
import { Settings as SettingsIcon } from "lucide-react";
import { useJarvisWebSocket } from "./hooks/useJarvisWebSocket";
import { CoreOrb } from "./components/CoreOrb";
import { StatusStrip } from "./components/StatusStrip";
import { KillSwitch } from "./components/KillSwitch";
import { ChatPanel } from "./components/ChatPanel";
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

  // Cycle states on orb click for demonstration
  const handleOrbCycle = () => {
    const states: OrbState[] = ["idle", "listening", "thinking", "speaking", "error"];
    const nextIdx = (states.indexOf(orbState) + 1) % states.length;
    triggerTestState(states[nextIdx]);
  };

  const handleMicToggle = () => {
    if (orbState === "listening") {
      triggerTestState("idle");
    } else {
      triggerTestState("listening");
    }
  };

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        height: "100vh",
        maxHeight: "100vh",
        padding: "1rem 1.5rem",
        gap: "0.75rem",
        boxSizing: "border-box",
      }}
    >
      {/* Top Header */}
      <header
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "1rem",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: "1rem" }}>
          <div>
            <h1
              style={{
                margin: 0,
                fontSize: "1.35rem",
                letterSpacing: "3px",
                color: "#00f0ff",
                fontWeight: 800,
                textShadow: "0 0 12px rgba(0, 240, 255, 0.5)",
              }}
            >
              JARVIS HUD
            </h1>
            <p style={{ margin: 0, fontSize: "0.75rem", color: "#64748b" }}>
              Operating Interface • Phase 4 Voice In / Voice Out
            </p>
          </div>
        </div>

        {/* Global Controls */}
        <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
          <KillSwitch active={killSwitchActive} onToggle={toggleKillSwitch} />
          <button
            onClick={() => setIsSettingsOpen(true)}
            style={{
              background: "rgba(15, 23, 42, 0.6)",
              border: "1px solid rgba(0, 240, 255, 0.3)",
              borderRadius: "6px",
              padding: "0.45rem",
              color: "#00f0ff",
              cursor: "pointer",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
            }}
            title="Open Configuration Drawer"
            aria-label="Settings"
          >
            <SettingsIcon size={18} />
          </button>
        </div>
      </header>

      {/* Live System Telemetry Strip */}
      <StatusStrip
        connectionStatus={connectionStatus}
        metrics={metrics}
        autonomyLevel={autonomyLevel}
        onOpenSettings={() => setIsSettingsOpen(true)}
      />

      {/* Main Grid View */}
      <div
        style={{
          flex: 1,
          display: "grid",
          gridTemplateColumns: "360px 1fr",
          gap: "1rem",
          overflow: "hidden",
        }}
      >
        {/* Left Column: Core Orb + Audit + Tasks */}
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            gap: "0.75rem",
            overflowY: "auto",
            height: "100%",
          }}
        >
          {/* Central Orb Widget */}
          <div className="hud-panel">
            <CoreOrb
              state={orbState}
              onStateCycle={handleOrbCycle}
              isRecording={isRecording}
              micLevel={micLevel}
              onStartRecording={startRecording}
              onStopRecording={stopRecording}
            />
          </div>

          {/* Audit Trail */}
          <div style={{ flex: 1, minHeight: "220px" }}>
            <AuditPanel entries={auditLogs} />
          </div>

          {/* Tasks & Routines */}
          <div style={{ flex: 1, minHeight: "220px" }}>
            <TasksPanel
              tasks={tasks}
              onCreateTask={createTask}
              onToggleTask={toggleTask}
              onDeleteTask={deleteTask}
            />
          </div>
        </div>

        {/* Right Column: Streaming Console & Chat */}
        <div style={{ height: "100%", overflow: "hidden" }}>
          <ChatPanel
            messages={messages}
            onSendMessage={sendUserMessage}
            onMicToggle={handleMicToggle}
            isListening={orbState === "listening"}
            isKillSwitchActive={killSwitchActive}
            isStreaming={isStreaming}
            onStopGeneration={stopGeneration}
            activeModel={activeModel}
          />
        </div>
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
