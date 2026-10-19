import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import App from "./App";

// Mock WebSocket for test environment
class MockWebSocket {
  url: string;
  readyState: number = 1; // WebSocket.OPEN
  onopen: (() => void) | null = null;
  onclose: (() => void) | null = null;
  onmessage: ((event: { data: string }) => void) | null = null;
  onerror: ((err: unknown) => void) | null = null;

  constructor(url: string) {
    this.url = url;
    setTimeout(() => {
      if (this.onopen) this.onopen();
    }, 10);
  }

  send = vi.fn();
  close = vi.fn();
}

beforeEach(() => {
  // @ts-expect-error Mocking global WebSocket
  global.WebSocket = MockWebSocket;
});

describe("JARVIS HUD Shell, Brain, Persistence & Voice Stack (Phase 1, 2, 3, 4)", () => {
  it("renders top branding and Phase 4 information", () => {
    render(<App />);
    expect(screen.getByText("JARVIS HUD")).toBeInTheDocument();
    expect(screen.getAllByText(/Phase 4 Voice In \/ Voice Out/i).length).toBeGreaterThanOrEqual(1);
  });

  it("renders the Core Orb widget with idle state and hold to talk button", () => {
    render(<App />);
    expect(screen.getByText("SYSTEM IDLE")).toBeInTheDocument();
    expect(screen.getByText("HOLD TO TALK")).toBeInTheDocument();
  });

  it("renders the Global Kill Switch with hotkey cue", () => {
    render(<App />);
    expect(screen.getByText(/KILL SWITCH/i)).toBeInTheDocument();
  });

  it("renders the live telemetry status strip", () => {
    render(<App />);
    expect(screen.getByText("CPU:")).toBeInTheDocument();
    expect(screen.getByText("RAM:")).toBeInTheDocument();
    expect(screen.getByText("INFERENCE:")).toBeInTheDocument();
    expect(screen.getByText("CPU-ONLY")).toBeInTheDocument();
  });

  it("renders the Command Console and input controls with active model badge", () => {
    render(<App />);
    expect(screen.getByText("COMMAND CONSOLE & STREAM")).toBeInTheDocument();
    expect(screen.getByPlaceholderText(/Enter command or message/i)).toBeInTheDocument();
    expect(screen.getByText("SEND")).toBeInTheDocument();
    expect(screen.getAllByText("qwen3:0.6b").length).toBeGreaterThanOrEqual(1);
  });

  it("renders Audit and Tasks panels with live directive counter", () => {
    render(<App />);
    expect(screen.getByText("SECURITY AUDIT STREAM")).toBeInTheDocument();
    expect(screen.getByText("DIRECTIVES & TASKS")).toBeInTheDocument();
    expect(screen.getByText("0 PENDING / 0 TOTAL")).toBeInTheDocument();
    expect(screen.getByPlaceholderText(/Add new directive or task/i)).toBeInTheDocument();
  });

  it("opens settings drawer and displays local AI brain, persistence, benchmark & voice controls", () => {
    render(<App />);
    const settingsBtn = screen.getByLabelText("Settings");
    fireEvent.click(settingsBtn);

    expect(screen.getByText("SYSTEM CONFIGURATION")).toBeInTheDocument();
    expect(screen.getByText("AUTONOMY MODE")).toBeInTheDocument();
    expect(screen.getByText("LOCAL AI BRAIN (OLLAMA)")).toBeInTheDocument();
    expect(screen.getByText("PERSISTENT MEMORY & PRIVACY")).toBeInTheDocument();
    expect(screen.getByText("SQLITE WAL + FTS5")).toBeInTheDocument();
    expect(screen.getByText(/RUN BENCHMARK/i)).toBeInTheDocument();
    
    // Voice Stack Section
    expect(screen.getByText("VOICE & SPEECH STACK")).toBeInTheDocument();
    expect(screen.getByText("ONLINE (CPU / SAPI + STT)")).toBeInTheDocument();
    expect(screen.getByLabelText("Active TTS Voice")).toBeInTheDocument();
    expect(screen.getByText("TEST VOICE AUDIO")).toBeInTheDocument();
    expect(screen.getByText(/Enable Wake Word: "Hey JARVIS"/i)).toBeInTheDocument();
    expect(screen.getByText("BENCHMARK WAKE CPU")).toBeInTheDocument();
  });

  it("cycles core orb states on click for HUD testing", () => {
    render(<App />);
    const orb = screen.getByRole("region", { name: /Core Orb Status/i });
    expect(screen.getByText("SYSTEM IDLE")).toBeInTheDocument();

    // Click to cycle to listening
    fireEvent.click(orb);
    // Click to cycle to thinking
    fireEvent.click(orb);
  });
});
