import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { VaultPanel } from "./components/VaultPanel";
import { PrivateSandbox, VaultSandboxSelection } from "./components/VaultSandboxPanel";

const reply = (data: unknown) => Promise.resolve({ ok: true, json: async () => data } as Response);
const source = { id: "note-current", record_hash: "cipher-hash", kind: "note", label: "Disposable note", lifecycle: { archived: false, state_hash: "life-hash" } };
function server() {
  const calls: { path: string; body: any }[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
    const path = new URL(String(url)).pathname;
    const body = init?.body ? JSON.parse(String(init.body)) : {};
    calls.push({ path, body });
    if (path === "/vault/status") return reply({ available: true, initialized: true, state: "store" });
    if (path === "/vault/items") return reply({ items: [source] });
    if (path === "/vault/lock") return reply({ locked: true });
    if (path.includes("/approvals/")) return reply({ status: "approved" });
    if (path === "/vault/unlock") return body.approval_id ? reply({ capability: "disposable-only", lease_id: "lease", expires_in: 120 }) : reply({ requires_confirmation: true, approval_id: "unlock", preview: { description: "Unlock" } });
    if (path === "/vault/handoff/prepare") return reply({ plan_id: "plan", plan_hash: "plan-hash", lease_id: "lease" });
    if (path === "/vault/handoff/deliver") return body.approval_id ? reply({ status: "released_to_hud", fields: [{ slot: "note", value: "Disposable selected value" }] })
      : reply({ requires_confirmation: true, approval_id: "handoff", preview: { description: "T2 private HUD only, one-use delivery", mappings: [{ slot: "note", entry_id: source.id, record_hash: source.record_hash, lifecycle_hash: "life-hash" }] } });
    throw Error("Unexpected test request");
  });
  return calls;
}
async function open() {
  fireEvent.click(await screen.findByRole("button", { name: "Unlock · preview" }));
  fireEvent.click(await screen.findByRole("button", { name: "Approve this exact action" }));
  await waitFor(() => expect(screen.getByLabelText("note sandbox source")).toBeEnabled());
  fireEvent.change(screen.getByLabelText("note sandbox source"), { target: { value: source.id } });
  fireEvent.click(screen.getByRole("button", { name: "Preview selected private handoff · T2" }));
  await screen.findByRole("dialog");
}
function loadedFrame() {
  const frame = screen.getByTitle("Private local sandbox") as HTMLIFrameElement;
  const doc = frame.contentDocument!;
  // jsdom does not load srcdoc. This owned fixture models its native inputs only;
  // the real acceptance separately verifies actual Chromium sandbox/CSP behavior.
  doc.body.innerHTML = '<input id="identity" type="text" readonly><input id="contact" type="text" readonly><input id="note" type="text" readonly>';
  fireEvent.load(frame);
  return { frame, doc };
}

describe("Selected private HUD handoff", () => {
  afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.useRealTimers(); });

  it("offers active matching kinds and sends only explicitly selected sources", () => {
    const prepare = vi.fn();
    render(<VaultSandboxSelection entries={[source, { ...source, id: "archived", label: "Archived fixture", lifecycle: { ...source.lifecycle, archived: true } }, { ...source, id: "credential", kind: "credential", label: "Credential fixture" }]} disabled={false} onPrepare={prepare} />);
    expect(screen.queryByText("Credential fixture")).not.toBeInTheDocument();
    expect(screen.queryByText("Archived fixture")).not.toBeInTheDocument();
    expect(screen.getByRole("button")).toBeDisabled();
    fireEvent.change(screen.getByLabelText("note sandbox source"), { target: { value: source.id } });
    fireEvent.click(screen.getByRole("button"));
    expect(prepare).toHaveBeenCalledWith([{ slot: "note", entry_id: source.id, record_hash: source.record_hash, lifecycle_hash: "life-hash" }]);
  });

  it("previews exact field/version with masked value; denial delivers nothing", async () => {
    const calls = server(); render(<VaultPanel />); await open();
    expect(screen.getByRole("dialog")).toHaveTextContent("note-current");
    expect(screen.getByRole("dialog")).toHaveTextContent("Disposable note");
    expect(screen.getByRole("dialog")).toHaveTextContent("value masked");
    expect(screen.queryByTitle("Private local sandbox")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Deny" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(calls.filter(call => call.path === "/vault/handoff/deliver")).toHaveLength(1);
    expect(JSON.stringify(calls)).not.toContain("Disposable selected value");
  });

  it("delivers once despite double-click and clears DOM before lock acknowledgement", async () => {
    const calls = server(); render(<VaultPanel />); await open();
    const approve = screen.getByRole("button", { name: "Approve this exact action" });
    fireEvent.click(approve); fireEvent.click(approve);
    await screen.findByTitle("Private local sandbox");
    const { frame, doc } = loadedFrame();
    expect(doc.getElementById("note")).toHaveValue("Disposable selected value");
    expect(frame).toHaveAttribute("sandbox", "allow-same-origin");
    const oldFetch = globalThis.fetch;
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      if (String(url).endsWith("/vault/lock")) expect(doc.getElementById("note")).toHaveValue("");
      return oldFetch(url, init);
    });
    fireEvent.blur(window);
    await waitFor(() => expect(calls.some(call => call.path === "/vault/lock")).toBe(true));
    expect(screen.queryByTitle("Private local sandbox")).not.toBeInTheDocument();
    expect(calls.filter(call => call.path === "/vault/handoff/deliver" && call.body.approval_id)).toHaveLength(1);
  });

  it("discards a late delivery after emergency halt", async () => {
    server(); const oldFetch = globalThis.fetch;
    let deliver: ((response: Response) => void) | undefined;
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => String(url).endsWith("/vault/handoff/deliver") && JSON.parse(String(init?.body)).approval_id ? new Promise(resolve => { deliver = resolve; }) : oldFetch(url, init));
    const view = render(<VaultPanel />); await open();
    fireEvent.click(screen.getByRole("button", { name: "Approve this exact action" }));
    await waitFor(() => expect(deliver).toBeDefined());
    view.rerender(<VaultPanel halted />);
    await act(async () => { deliver!({ ok: true, json: async () => ({ status: "released_to_hud", fields: [{ slot: "note", value: "Disposable late value" }] }) } as Response); });
    expect(screen.queryByTitle("Private local sandbox")).not.toBeInTheDocument();
    expect(screen.queryByText("Disposable late value")).not.toBeInTheDocument();
  });

  it("fresh read-back detects changed DOM and clears every input", async () => {
    render(<PrivateSandbox fields={[{ slot: "note", value: "Disposable local value" }]} onClear={vi.fn()} />);
    await act(async () => { await new Promise(resolve => window.setTimeout(resolve, 0)); });
    const { doc } = loadedFrame();
    expect(screen.getByRole("status")).toHaveTextContent("Verified in this private sandbox");
    (doc.getElementById("note") as HTMLInputElement).value = "Changed fixture";
    fireEvent.click(screen.getByRole("button", { name: "Recheck private sandbox" }));
    expect(screen.getByRole("status")).toHaveTextContent("changed or unavailable");
    expect(doc.getElementById("note")).toHaveValue("");
    expect(doc.getElementById("identity")).toHaveValue("");
  });

  it("clears fields at ten seconds and on unmount", () => {
    vi.useFakeTimers(); const clear = vi.fn();
    const view = render(<PrivateSandbox fields={[{ slot: "note", value: "Disposable timed value" }]} onClear={clear} />);
    const { doc } = loadedFrame();
    act(() => { vi.advanceTimersByTime(10_000); });
    expect(clear).toHaveBeenCalledOnce();
    expect(doc.getElementById("note")).toHaveValue("");
    const retainedInput = doc.getElementById("note") as HTMLInputElement;
    retainedInput.value = "Disposable residual";
    view.unmount();
    expect(retainedInput.value).toBe("");
  });
});
