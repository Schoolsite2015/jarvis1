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

describe("JARVIS HUD Shell (Phase 1)", () => {
  it("renders top branding and Phase 1 information", () => {
    render(<App />);
    expect(screen.getByText("JARVIS HUD")).toBeInTheDocument();
    expect(screen.getAllByText(/Phase 1 Application Shell/i).length).toBeGreaterThanOrEqual(1);
  });

  it("renders the Core Orb widget with idle state", () => {
    render(<App />);
    expect(screen.getByText("SYSTEM IDLE")).toBeInTheDocument();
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

  it("renders the Command Console and input controls", () => {
    render(<App />);
    expect(screen.getByText("COMMAND CONSOLE & STREAM")).toBeInTheDocument();
    expect(screen.getByPlaceholderText(/Enter command or message/i)).toBeInTheDocument();
    expect(screen.getByText("SEND")).toBeInTheDocument();
  });

  it("renders Audit and Tasks panels with honest status", () => {
    render(<App />);
    expect(screen.getByText("SECURITY AUDIT STREAM")).toBeInTheDocument();
    expect(screen.getByText("TASKS & ROUTINES")).toBeInTheDocument();
    expect(screen.getByText("NOT CONNECTED YET")).toBeInTheDocument();
  });

  it("opens settings drawer on settings icon click", () => {
    render(<App />);
    const settingsBtn = screen.getByLabelText("Settings");
    fireEvent.click(settingsBtn);

    expect(screen.getByText("SYSTEM CONFIGURATION")).toBeInTheDocument();
    expect(screen.getByText("AUTONOMY MODE")).toBeInTheDocument();
    expect(screen.getByText("LOCAL AI BRAIN")).toBeInTheDocument();
    expect(screen.getByText("VOICE & SPEECH STACK")).toBeInTheDocument();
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
