import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { VaultPanel } from "./components/VaultPanel";

const reply = (data: unknown, status = 200) => Promise.resolve({ ok: status < 400, status, json: async () => data } as Response);
const item = { id: "opaque-item", label: "Disposable note", kind: "note", record_hash: "ciphertext-hash" };
function server() {
  const calls: { path: string; body: any; headers: any }[] = [];
  let saved = false;
  vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
    const path = new URL(String(url)).pathname;
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ path, body, headers: init?.headers });
    if (path === "/vault/status") return reply({ available: true, state: "uninitialized" });
    if (path.includes("/approvals/")) return reply({ status: "approved" });
    if (path === "/vault/lock") return reply({ locked: true });
    if (path === "/vault/items") return reply({ items: saved ? [item] : [] });
    if (path === "/vault/stage") return reply({ draft_id: "draft", record_hash: "ciphertext-hash", lease_id: "lease" });
    if (!body?.approval_id) return reply({ requires_confirmation: true, approval_id: "exact-ticket", preview: { description: path === "/vault/unlock" ? "Unlock this HUD for 120 seconds" : path === "/vault/commit" ? "Save encrypted draft" : "Reveal one entry" } });
    if (path === "/vault/unlock") return reply({ capability: "disposable-hud-capability", lease_id: "lease", expires_in: 120 });
    if (path === "/vault/commit") { saved = true; return reply({ id: item.id }); }
    if (path === "/vault/reveal") return reply({ entry_id: item.id, value: "Disposable revealed value", display_seconds: 10 });
    return reply({ detail: "Unexpected route" }, 400);
  });
  return calls;
}
async function open() {
  fireEvent.click(await screen.findByRole("button", { name: "Create vault · preview" }));
  fireEvent.click(await screen.findByRole("button", { name: "Approve this exact action" }));
  await screen.findByLabelText("Private value");
  await waitFor(() => expect(screen.getByLabelText("Private value")).toBeEnabled());
}
async function save() {
  fireEvent.change(screen.getByLabelText("Entry label"), { target: { value: item.label } });
  fireEvent.change(screen.getByLabelText("Private value"), { target: { value: "Disposable entered value" } });
  fireEvent.click(screen.getByRole("button", { name: "Stage encrypted entry · preview save" }));
  fireEvent.click(await screen.findByRole("button", { name: "Approve this exact action" }));
  await screen.findByRole("button", { name: "Preview single-entry reveal" });
}

describe("Private Vault HUD", () => {
  afterEach(() => { cleanup(); vi.restoreAllMocks(); });

  it("requires unlock and save approvals; plaintext stays out of the broker and commit", async () => {
    const calls = server(); render(<VaultPanel />); await open();
    const input = screen.getByLabelText("Private value");
    expect(input).toHaveAttribute("type", "password");
    await save();
    expect(input).toHaveValue("");
    const commits = calls.filter(call => call.path === "/vault/commit");
    expect(commits).toHaveLength(2);
    expect(JSON.stringify(commits)).not.toContain("Disposable entered value");
    expect(JSON.stringify(commits)).not.toContain(item.label);
    expect(calls.filter(call => call.path.includes("/approvals/"))).toHaveLength(2);
    expect(localStorage.getItem("vaultCapability")).toBeNull();
  });

  it("denies an action without executing it", async () => {
    const calls = server(); render(<VaultPanel />);
    fireEvent.click(await screen.findByRole("button", { name: "Create vault · preview" }));
    fireEvent.click(await screen.findByRole("button", { name: "Deny" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(calls.filter(call => call.path === "/vault/unlock")).toHaveLength(1);
    expect(screen.queryByLabelText("Private value")).not.toBeInTheDocument();
  });

  it("keeps entry fields disabled until unlock catalog loading finishes", async () => {
    server();
    const original = globalThis.fetch;
    let deliver: ((response: Response) => void) | undefined;
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => String(url).endsWith("/vault/items") ? new Promise(resolve => { deliver = resolve; }) : original(url, init));
    render(<VaultPanel />);
    fireEvent.click(await screen.findByRole("button", { name: "Create vault · preview" }));
    fireEvent.click(await screen.findByRole("button", { name: "Approve this exact action" }));
    const field = await screen.findByLabelText("Entry label");
    expect(field).toBeDisabled();
    await act(async () => { deliver!({ ok: true, json: async () => ({ items: [] }) } as Response); });
    await waitFor(() => expect(field).toBeEnabled());
    fireEvent.change(field, { target: { value: "Newly entered label" } });
    expect(field).toHaveValue("Newly entered label");
  });

  it("reveals one selected entry and clears it on blur before acknowledging lock", async () => {
    const calls = server(); render(<VaultPanel />); await open(); await save();
    fireEvent.click(screen.getByRole("button", { name: "Preview single-entry reveal" }));
    fireEvent.click(await screen.findByRole("button", { name: "Approve this exact action" }));
    expect(await screen.findByLabelText("Revealed private value")).toHaveTextContent("Disposable revealed value");
    fireEvent.blur(window);
    await waitFor(() => expect(screen.queryByLabelText("Revealed private value")).not.toBeInTheDocument());
    await waitFor(() => expect(calls.some(call => call.path === "/vault/lock")).toBe(true));
    expect(screen.queryByText(item.label)).not.toBeInTheDocument();
  });

  it("ignores a reveal response arriving after locking", async () => {
    server(); render(<VaultPanel />); await open(); await save();
    const original = globalThis.fetch;
    let deliver: ((response: Response) => void) | undefined;
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      if (String(url).endsWith("/vault/reveal") && String(init?.body).includes("approval_id")) return new Promise(resolve => { deliver = resolve; });
      return original(url, init);
    });
    fireEvent.click(screen.getByRole("button", { name: "Preview single-entry reveal" }));
    fireEvent.click(await screen.findByRole("button", { name: "Approve this exact action" }));
    await waitFor(() => expect(deliver).toBeDefined());
    fireEvent.click(screen.getByRole("button", { name: "Lock and clear display" }));
    deliver!({ ok: true, json: async () => ({ entry_id: item.id, value: "late private response" }) } as Response);
    await waitFor(() => expect(screen.queryByLabelText("Private value")).not.toBeInTheDocument());
    expect(screen.queryByText("late private response")).not.toBeInTheDocument();
  });

  it("clears private content when emergency stop becomes active", async () => {
    const calls = server(); const panel = render(<VaultPanel />); await open();
    fireEvent.change(screen.getByLabelText("Private value"), { target: { value: "Unsaved private input" } });
    panel.rerender(<VaultPanel halted />);
    await waitFor(() => expect(screen.queryByLabelText("Private value")).not.toBeInTheDocument());
    await waitFor(() => expect(calls.some(call => call.path === "/vault/lock")).toBe(true));
    expect(screen.getByRole("button", { name: /Unlock · preview/ })).toBeDisabled();
  });

  it("shows acknowledgement failure honestly after clearing the display", async () => {
    server(); render(<VaultPanel />); await open();
    const original = globalThis.fetch;
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => String(url).endsWith("/vault/lock") ? Promise.reject(new Error("offline")) : original(url, init));
    fireEvent.click(screen.getByRole("button", { name: "Lock and clear display" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Display acknowledgement failed");
    expect(screen.queryByLabelText("Private value")).not.toBeInTheDocument();
  });

  it("previews the exact abandoned display targets before T4 recovery", async () => {
    server(); const original = globalThis.fetch;
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      if (String(url).endsWith("/vault/status")) return reply({ available: true, initialized: true, state: "store", display_shield: true, display_state: "exact-display-state" });
      if (String(url).endsWith("/vault/display-reset")) return reply({ requires_confirmation: true, approval_id: "t4-ticket", preview: { description: "T4 close EVERY old Vault HUD", clients: ["opaque-client-A"] } });
      return original(url, init);
    });
    render(<VaultPanel />);
    fireEvent.click(await screen.findByRole("button", { name: "Recover screen shield · T4 preview" }));
    expect(await screen.findByRole("dialog")).toHaveTextContent("opaque-client-A");
    expect(screen.getByRole("dialog")).toHaveTextContent("Close every old Vault window first");
    expect(screen.queryByLabelText("Private value")).not.toBeInTheDocument();
  });
});
