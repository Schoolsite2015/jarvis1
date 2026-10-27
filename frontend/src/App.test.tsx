import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import App from "./App";
import { SetupConnectionCard } from "./components/SetupConnectionCard";
import { SystemHealthPanel } from "./components/SystemHealthPanel";
import { setSessionToken, clearSessionToken } from "./api/client";

// Mock WebSocket for test environment
class MockWebSocket {
  url: string;
  readyState: number = 1; // WebSocket.OPEN
  onopen: (() => void) | null = null;
  onclose: (() => void) | null = null;
  onmessage: ((event: { data: string }) => void) | null = null;
  onerror: ((err: unknown) => void) | null = null;
  private timer1: any = null;
  private timer2: any = null;

  constructor(url: string) {
    this.url = url;
    this.timer1 = setTimeout(() => {
      if (this.onopen) this.onopen();
      this.timer2 = setTimeout(() => {
        if (this.onmessage) {
          this.onmessage({
            data: JSON.stringify({
              type: "connection_ack",
              ollama_online: true,
              installed_models: ["qwen3:0.6b"],
              active_model: "qwen3:0.6b",
            }),
          });
        }
      }, 5);
    }, 5);
  }

  send = vi.fn();
  close = vi.fn(() => {
    if (this.timer1) clearTimeout(this.timer1);
    if (this.timer2) clearTimeout(this.timer2);
  });
}

beforeEach(() => {
  setSessionToken("test-session-token");
  // @ts-expect-error Mocking global WebSocket
  global.WebSocket = MockWebSocket;
});

afterEach(() => {
  clearSessionToken();
});

describe("JARVIS HUD Shell UI-1 Architecture & Clean Design", () => {
  it("renders compact top bar with clean branding, model badge, and kill switch", async () => {
    render(<App />);
    const topBar = screen.getByRole("banner");
    expect(topBar).toHaveTextContent("JARVIS");
    expect(await screen.findByText(/Ollama: Online/i)).toBeInTheDocument();
    expect(screen.getByText(/KILL SWITCH/i)).toBeInTheDocument();
  });

  it("renders 6-section slim navigation and navigates between all sections", () => {
    render(<App />);

    // Verify all 6 section buttons exist in primary navigation
    expect(screen.getByRole("button", { name: "HOME" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "TASKS" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "ACTIVITY" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "MEMORY & FILES" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "RESEARCH" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "SETTINGS" })).toBeInTheDocument();

    // 1. Navigate to TASKS
    fireEvent.click(screen.getByRole("button", { name: "TASKS" }));
    expect(screen.getByText(/Reminders & Scheduler/i)).toBeInTheDocument();

    // 2. Navigate to ACTIVITY
    fireEvent.click(screen.getByRole("button", { name: "ACTIVITY" }));
    expect(screen.getByText(/Approvals Queue/i)).toBeInTheDocument();
    expect(screen.getByText(/Audit Ledger/i)).toBeInTheDocument();

    // 3. Navigate to MEMORY & FILES
    fireEvent.click(screen.getByRole("button", { name: "MEMORY & FILES" }));
    expect(screen.getByRole("heading", { name: "Memory Center" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Form Review" }));
    expect(screen.getByRole("heading", { name: "Form Review" })).toBeInTheDocument();

    // 4. Navigate to RESEARCH
    fireEvent.click(screen.getByRole("button", { name: "RESEARCH" }));
    expect(screen.getByText(/Web Research Engine/i)).toBeInTheDocument();

    // 5. Navigate to SETTINGS
    fireEvent.click(screen.getByRole("button", { name: "SETTINGS" }));
    expect(screen.getByText(/System Configuration & Settings/i)).toBeInTheDocument();

    // 6. Return to HOME
    fireEvent.click(screen.getByRole("button", { name: "HOME" }));
    expect(screen.getByPlaceholderText(/Message JARVIS or enter directive/i)).toBeInTheDocument();
  });

  it("collapses and expands the Today sidebar on Home", () => {
    render(<App />);
    // Today column header is visible initially
    expect(screen.getByText("Today")).toBeInTheDocument();

    // Click collapse button
    const collapseBtn = screen.getByLabelText("Collapse Today Column");
    fireEvent.click(collapseBtn);

    // After collapsing, the expanded header is hidden and the expand button is present
    expect(screen.queryByText("Daily Briefing")).not.toBeInTheDocument();
    const expandBtn = screen.getByLabelText("Expand Today Column");
    expect(expandBtn).toBeInTheDocument();

    // Click expand button to restore
    fireEvent.click(expandBtn);
    expect(screen.getByText("Today")).toBeInTheDocument();
  });

  it("renders chat input with small status orb indicator and push-to-talk mic", () => {
    render(<App />);
    const orbIndicator = screen.getByLabelText(/JARVIS Status:/i);
    expect(orbIndicator).toBeInTheDocument();

    const micBtn = screen.getByLabelText("Toggle Microphone");
    expect(micBtn).toBeInTheDocument();

    const input = screen.getByPlaceholderText(/Message JARVIS or enter directive/i);
    expect(input).toBeInTheDocument();
  });

  it("renders SetupConnectionCard with instructions, copy button, and retry button when disconnected", () => {
    const onRetry = vi.fn();
    render(<SetupConnectionCard onRetry={onRetry} />);

    expect(screen.getByText(/JARVIS Backend Connection Required/i)).toBeInTheDocument();
    expect(screen.getByText("scripts\\dev.ps1")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Copy scripts\\dev\.ps1 command/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Retry Connection/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Retry Connection/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("SystemHealthPanel displays real metrics when connected and '—' when disconnected", () => {
    const mockMetrics = {
      cpu_percent: 24,
      ram_used_gb: 6.2,
      ram_total_gb: 16.0,
      cpu_per_core: [20, 25, 30, 15, 10, 5],
    };

    // Connected state
    const { rerender } = render(
      <SystemHealthPanel metrics={mockMetrics} connectionStatus="connected" />
    );
    expect(screen.getByText("24%")).toBeInTheDocument();
    expect(screen.getByText("6.2 / 16.0 GB")).toBeInTheDocument();

    // Disconnected state
    rerender(
      <SystemHealthPanel metrics={mockMetrics} connectionStatus="disconnected" />
    );
    expect(screen.getAllByText("—").length).toBeGreaterThanOrEqual(1);
  });
});
