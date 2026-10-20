import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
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
import App from "./App";

describe("Phase 9.5 Subsystem HUD Panels & Confirmation Broker Vitest Suite", () => {
  it("renders ApprovalQueuePanel and executes approve/deny actions", async () => {
    const onDecide = vi.fn();
    const mockApprovals = [
      {
        id: "appr-1",
        tool_name: "delete_file",
        tier: "T4" as const,
        preview: { path: "C:\\test\\secret.txt" },
        human_readable_preview: "Permanently delete C:\\test\\secret.txt",
        args_hash: "abcd1234efgh5678",
      },
    ];

    render(<ApprovalQueuePanel approvals={mockApprovals} onDecide={onDecide} />);

    expect(screen.getByText(/Human Confirmation Broker \/\/ Pending Queue/i)).toBeInTheDocument();
    expect(screen.getAllByText("delete_file").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("T4 RISK CLASSIFICATION")).toBeInTheDocument();
    expect(screen.getByText(/Permanently delete C:\\test\\secret.txt/i)).toBeInTheDocument();

    // Click Approve
    const approveBtn = screen.getByText(/APPROVE EXECUTION/i);
    fireEvent.click(approveBtn);
    expect(onDecide).toHaveBeenCalledWith("appr-1", "approve");

    // Click Deny
    const denyBtn = screen.getByText(/DENY ACTION/i);
    fireEvent.click(denyBtn);
    expect(onDecide).toHaveBeenCalledWith("appr-1", "deny", expect.any(String));
  });

  it("renders AuditViewerPanel with filter toolbar and export buttons", () => {
    const mockEntries = [
      {
        id: "aud-1",
        tier: "T2" as const,
        action: "create_file",
        status: "completed" as const,
        details: "Created test.txt (tainted turn)",
        timestamp: new Date().toISOString(),
      },
    ];

    render(<AuditViewerPanel entries={mockEntries} />);

    expect(screen.getByText(/Append-Only Audit Ledger/i)).toBeInTheDocument();
    expect(screen.getByText("JSON")).toBeInTheDocument();
    expect(screen.getByText("CSV")).toBeInTheDocument();
    expect(screen.getByText("create_file")).toBeInTheDocument();
    expect(screen.getByText("TAINTED")).toBeInTheDocument();
  });

  it("renders AllowlistEditorPanel with tabs for apps, folders, and domains", () => {
    const mockAllowlist = {
      apps: { notepad: ["notepad.exe"] },
      folders: ["C:\\Users\\pc\\Desktop"],
      domains: ["python.org"],
      schemes: ["http", "https"],
    };

    render(
      <AllowlistEditorPanel
        allowlist={mockAllowlist}
        onAddApp={vi.fn()}
        onRemoveApp={vi.fn()}
        onAddFolder={vi.fn()}
        onRemoveFolder={vi.fn()}
        onAddDomain={vi.fn()}
        onRemoveDomain={vi.fn()}
      />
    );

    expect(screen.getByText(/Security Allowlist Manager/i)).toBeInTheDocument();
    expect(screen.getByText(/Approved Applications/i)).toBeInTheDocument();
    expect(screen.getByText(/Authorized Directories/i)).toBeInTheDocument();
    expect(screen.getByText(/Approved Web Domains/i)).toBeInTheDocument();
    expect(screen.getByText("notepad")).toBeInTheDocument();
  });

  it("renders MemoryManagerPanel and triggers True Wipe modal", () => {
    const mockMemories = [
      {
        id: "mem-1",
        category: "preferences",
        content: "User prefers concise answers",
        sensitivity: "safe",
        user_approved: true,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      },
    ];

    render(
      <MemoryManagerPanel
        memories={mockMemories}
        onCreateMemory={vi.fn()}
        onDeleteMemory={vi.fn()}
        onWipeData={vi.fn()}
      />
    );

    expect(screen.getByText(/Long-Term Neural Memory/i)).toBeInTheDocument();
    expect(screen.getByText("User prefers concise answers")).toBeInTheDocument();

    // Trigger Wipe modal
    const wipeBtn = screen.getByText(/TRUE WIPE \(T4\)/i);
    fireEvent.click(wipeBtn);
    expect(screen.getByText(/Irreversible True Wipe/i)).toBeInTheDocument();
    expect(screen.getByText(/REQUEST T4 WIPE APPROVAL/i)).toBeInTheDocument();
  });

  it("renders KnowledgeBasePanel with indexing statistics and hardcoded exclusions", () => {
    const mockStatus = {
      status: "idle" as const,
      indexed_folders: ["C:\\Users\\pc\\Documents"],
      total_documents: 14,
      total_chunks: 128,
    };

    render(
      <KnowledgeBasePanel
        status={mockStatus}
        onIndexFolder={vi.fn()}
        onPause={vi.fn()}
        onResume={vi.fn()}
      />
    );

    expect(screen.getByText(/Local Knowledge Base/i)).toBeInTheDocument();
    expect(screen.getByText("14")).toBeInTheDocument();
    expect(screen.getByText("128")).toBeInTheDocument();
    expect(screen.getByText("C:\\Users\\pc\\Documents")).toBeInTheDocument();
    expect(screen.getByText(/Hardcoded Exclusions/i)).toBeInTheDocument();
  });

  it("renders SnapshotsPanel and displays rollback information", () => {
    const mockSnapshots = [
      {
        id: "snap-1",
        source_path: "C:\\project\\config.json",
        snapshot_path: "C:\\data\\snapshots\\snap-1.bak",
        size_bytes: 2048,
        sha256: "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        created_at: new Date().toISOString(),
      },
    ];

    render(<SnapshotsPanel snapshots={mockSnapshots} onRestoreSnapshot={vi.fn()} />);

    expect(screen.getByText(/Safety Snapshots Manager/i)).toBeInTheDocument();
    expect(screen.getByText("config.json")).toBeInTheDocument();
    expect(screen.getByText(/RESTORE SNAPSHOT/i)).toBeInTheDocument();
  });

  it("renders ResearchPanel with citations and privacy shield notice", () => {
    const mockQueries = [
      {
        id: "res-1",
        query: "Latest developments in quantum chips",
        type: "search" as const,
        citations: [
          {
            index: 1,
            url: "https://example.com/quantum",
            title: "Quantum Chip Advances",
            snippet: "Recent breakthroughs in superconducting qubits...",
          },
        ],
        summary: "Quantum chips showed 2x coherence time improvement.",
        left_machine: true,
        timestamp: new Date().toISOString(),
      },
    ];

    render(
      <ResearchPanel
        queries={mockQueries}
        monitors={[]}
        onExecuteSearch={vi.fn()}
        onCreateMonitor={vi.fn()}
      />
    );

    expect(screen.getByText(/Web Research Engine/i)).toBeInTheDocument();
    expect(screen.getByText(/Privacy Shield:/i)).toBeInTheDocument();
    expect(screen.getByText("[1]")).toBeInTheDocument();
    expect(screen.getByText("Quantum Chip Advances")).toBeInTheDocument();
  });

  it("renders AgentExecutionPanel with honest planner indicator and step verification", () => {
    const mockExecution = {
      id: "exec-1",
      goal: "Analyze system diagnostics",
      status: "executing" as const,
      planner_source: "heuristic" as const,
      steps: [
        {
          id: "step-1",
          step_number: 1,
          description: "Retrieve CPU and RAM metrics",
          tool_name: "get_system_info",
          arguments: {},
          tier: "T0",
          status: "verified" as const,
          verification_result: "Metrics successfully read from OS psutil",
        },
      ],
      current_step_index: 0,
      created_at: new Date().toISOString(),
    };

    render(
      <AgentExecutionPanel
        executions={[mockExecution]}
        activeExecution={mockExecution}
        onExecuteGoal={vi.fn()}
        onPause={vi.fn()}
        onResume={vi.fn()}
        onCancel={vi.fn()}
        onRetry={vi.fn()}
      />
    );

    expect(screen.getByText(/Autonomous Agent Core/i)).toBeInTheDocument();
    expect(screen.getByText("Planned by heuristic fallback, not by the model.")).toBeInTheDocument();
    expect(screen.getByText("Step 1: get_system_info")).toBeInTheDocument();
    expect(screen.getByText(/Metrics successfully read from OS psutil/i)).toBeInTheDocument();
  });

  it("renders ComputerUsePanel with hierarchy strategy and emergency stop", () => {
    const mockStatus = {
      active_strategy: "uia" as const,
      recent_actions: [
        {
          id: "cu-1",
          action_type: "click",
          target: "Save Button",
          intent: "Save current document",
          tier: "T2",
          status: "completed",
          timestamp: new Date().toISOString(),
        },
      ],
      open_windows: [{ title: "Notepad", handle: 1234, process_name: "notepad.exe" }],
    };

    render(
      <ComputerUsePanel
        status={mockStatus}
        onEmergencyStop={vi.fn()}
        onTriggerScreenshot={vi.fn()}
      />
    );

    expect(screen.getByText(/Computer-Use Subsystem/i)).toBeInTheDocument();
    expect(screen.getByText(/TIER 2: ACCESSIBILITY TREE \/ UI AUTOMATION/i)).toBeInTheDocument();
    expect(screen.getByText("EMERGENCY STOP")).toBeInTheDocument();
    expect(screen.getByText("Save Button")).toBeInTheDocument();
  });

  it("navigates seamlessly across tactical tabs in App", () => {
    render(<App />);

    // Click ALLOWLIST tab
    const allowlistTab = screen.getByRole("button", { name: /ALLOWLIST/i });
    fireEvent.click(allowlistTab);
    expect(screen.getByText(/Security Allowlist Manager/i)).toBeInTheDocument();

    // Click RESEARCH tab
    const researchTab = screen.getByRole("button", { name: /RESEARCH/i });
    fireEvent.click(researchTab);
    expect(screen.getByText(/Web Research Engine/i)).toBeInTheDocument();

    // Click MEMORIES tab
    const memoriesTab = screen.getByRole("button", { name: /MEMORIES/i });
    fireEvent.click(memoriesTab);
    expect(screen.getByText(/Long-Term Neural Memory/i)).toBeInTheDocument();

    // Click COCKPIT to return
    const cockpitTab = screen.getByRole("button", { name: /COCKPIT/i });
    fireEvent.click(cockpitTab);
    expect(screen.getByText("COMMAND CONSOLE & STREAM")).toBeInTheDocument();

    // Click SCHEDULER tab
    const schedulerTab = screen.getByRole("button", { name: /SCHEDULER/i });
    fireEvent.click(schedulerTab);
    expect(screen.getByText(/Autonomous Scheduler & Routines/i)).toBeInTheDocument();

    // Click BRIEFING tab
    const briefingTab = screen.getByRole("button", { name: /BRIEFING/i });
    fireEvent.click(briefingTab);
    expect(screen.getByText(/Operational Briefing & Summary/i)).toBeInTheDocument();

    // Click STUDENT LIFE tab
    const studentTab = screen.getByRole("button", { name: /STUDENT LIFE/i });
    fireEvent.click(studentTab);
    expect(screen.getByText(/Student Life & Academic Tracker/i)).toBeInTheDocument();
  });

  it("renders RemindersSchedulerPanel and interacts with controls", async () => {
    render(<RemindersSchedulerPanel />);
    expect(screen.getByText(/Autonomous Scheduler & Routines/i)).toBeInTheDocument();
    expect(screen.getByText(/Proactive Sweep/i)).toBeInTheDocument();
    expect(screen.getByText(/New Schedule/i)).toBeInTheDocument();
  });

  it("renders BriefingPanel with Morning and Evening toggles", async () => {
    render(<BriefingPanel />);
    expect(screen.getByText(/Operational Briefing & Summary/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Morning/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Evening/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Generate Now/i })).toBeInTheDocument();
  });

  it("renders StudentDashboardPanel with Pomodoro timer and assignment tracker", async () => {
    render(<StudentDashboardPanel />);
    expect(screen.getByText(/Student Life & Academic Tracker/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Pomodoro Focus Timer/i).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole("button", { name: /Due This Week/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Export ICS/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Import ICS/i })).toBeInTheDocument();
  });
});
