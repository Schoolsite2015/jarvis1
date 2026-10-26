import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { WorkspaceOverview } from "./components/WorkspaceOverview";
import { ChatPanel } from "./components/ChatPanel";

describe("Desktop working workspace", () => {
  it("does not claim healthy AI or hardware while disconnected", () => {
    render(<WorkspaceOverview connected={false} online={false} state="idle" metrics={{cpu_percent: 0, ram_used_gb: 0, ram_total_gb: 0}} onCommand={vi.fn()} />);
    expect(screen.getByText("AI UNAVAILABLE")).toBeInTheDocument();
    expect(screen.getByText("Memory unavailable")).toBeInTheDocument();
    expect(screen.getByRole("button", {name: "Open Calculator"})).toBeDisabled();
  });
  it("routes an explicit command through the real application callback", () => {
    const command = vi.fn();
    render(<WorkspaceOverview connected online state="idle" metrics={{cpu_percent: 23, ram_used_gb: 8, ram_total_gb: 16}} onCommand={command} />);
    fireEvent.click(screen.getByRole("button", {name: "Open Calculator"}));
    expect(command).toHaveBeenCalledWith("Open calculator");
    expect(screen.getByText("23% CPU")).toBeInTheDocument();
  });
  it("shows capture state and disables the mic during emergency stop", () => {
    render(<ChatPanel messages={[]} onSendMessage={vi.fn()} onMicToggle={vi.fn()} isListening isKillSwitchActive />);
    expect(screen.getByText(/Microphone on/)).toBeInTheDocument();
    expect(screen.getByRole("button", {name: "Toggle Microphone"})).toBeDisabled();
  });
});
