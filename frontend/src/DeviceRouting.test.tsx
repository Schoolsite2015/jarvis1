import { describe, it, expect, vi } from "vitest";
import { render, screen, act, waitFor } from "@testing-library/react";
import { useJarvisWebSocket } from "./hooks/useJarvisWebSocket";
import { ChatPanel } from "./components/ChatPanel";
import { setSessionToken, clearSessionToken } from "./api/client";

it("shows the device and honest permission state from an authenticated task result", async () => {
  let socket: any;
  class Socket {
    readyState = 1;
    onopen: (() => void) | null = null;
    onmessage: ((event: { data: string }) => void) | null = null;
    send = vi.fn();
    close = vi.fn();
    constructor() { socket = this; }
  }
  vi.stubGlobal("WebSocket", Socket);
  setSessionToken("test-routing-session-token");
  function Harness() {
    const state = useJarvisWebSocket();
    return <ChatPanel messages={[]} onSendMessage={vi.fn()} onMicToggle={vi.fn()}
      isListening={false} isKillSwitchActive={false} deviceTask={state.deviceTask} />;
  }
  const view = render(<Harness />);
  try {
    await waitFor(() => expect(socket).toBeDefined());
    act(() => socket.onmessage({ data: JSON.stringify({ type: "operator_command_result", result: {
      task_id: "verified-task-123", device: "android", status: "permission_required",
      message: "Phone control is not enabled yet. No PC action was executed.",
    } }) }));
    const status = screen.getByLabelText("Device task status");
    expect(status).toHaveTextContent(/Phone/i);
    expect(status).toHaveTextContent("permission required");
    expect(status).toHaveTextContent("No PC action was executed");
    expect(status).toHaveTextContent("Task verified");
  } finally {
    view.unmount();
    clearSessionToken();
    vi.unstubAllGlobals();
  }
});

describe("task receipt display", () => {
  it("shows unavailable phone system control without a completion claim", () => {
    render(<ChatPanel messages={[]} onSendMessage={vi.fn()} onMicToggle={vi.fn()}
      isListening={false} isKillSwitchActive={false}
      deviceTask={{ task_id: "unsupported-power-123", device: "android", status: "unsupported",
        message: "Phone power, lock and system-setting controls are unavailable in this build. No phone or PC action was executed." }} />);
    const status = screen.getByLabelText("Device task status");
    expect(status).toHaveTextContent(/Phone/i);
    expect(status).toHaveTextContent("unsupported");
    expect(status).toHaveTextContent("No phone or PC action was executed");
    expect(status).not.toHaveTextContent("completed");
  });
  it("marks duplicate suppression without claiming completion", () => {
    render(<ChatPanel messages={[]} onSendMessage={vi.fn()} onMicToggle={vi.fn()}
      isListening={false} isKillSwitchActive={false}
      deviceTask={{ task_id: "duplicate-123", device: "pc", status: "in_progress_or_interrupted", duplicate: true }} />);
    expect(screen.getByLabelText("Device task status")).toHaveTextContent("duplicate suppressed");
    expect(screen.getByLabelText("Device task status")).not.toHaveTextContent("completed");
  });
});
