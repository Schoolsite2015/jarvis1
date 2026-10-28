import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { VaultPanel } from "./components/VaultPanel";

const reply = (data: unknown, status = 200) => Promise.resolve({ ok: status < 400, status, json: async () => data } as Response);

function server() {
  const life = { archived: false, review_on: "", review_due: false, review_timezone: "Asia/Kolkata", count: 0, events_limit: 50, state_hash: "initial-state" };
  const calls: { path: string; body: any }[] = [];
  const entry = () => ({ id: "current-version", root_id: "root-entry", label: "Disposable label", kind: "note", sequence: 2, record_hash: "ciphertext-hash", lifecycle: { ...life } });
  vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
    const path = new URL(String(url)).pathname;
    const body = init?.body ? JSON.parse(String(init.body)) : {};
    calls.push({ path, body });
    if (path === "/vault/status") return reply({ available: true, initialized: true, state: "vault-state" });
    if (path.includes("/approvals/")) return reply({ status: "approved" });
    if (path === "/vault/lock") return reply({ locked: true });
    if (path === "/vault/items") return reply({ items: life.archived ? [] : [entry()] });
    if (path === "/vault/archived") return reply({ items: life.archived ? [entry()] : [] });
    if (path === "/vault/unlock") return body.approval_id ? reply({ capability: "disposable-hud-capability", lease_id: "lease", expires_in: 120 })
      : reply({ requires_confirmation: true, approval_id: "unlock-ticket", preview: { description: "Unlock this HUD" } });
    if (path === "/vault/lifecycle") {
      if (!body.approval_id) return reply({ requires_confirmation: true, approval_id: "exact-life-ticket", preview: {
        description: body.action === "archive" ? "T4 archive blocks all values and history; encrypted versions retained" : body.action === "restore" ? "T2 restore archived entry" : "T2 manual review date only; no automatic deletion",
        root_id: "root-entry", entry_id: "current-version", action: body.action, versions_retained: 2,
        review_on: body.action === "restore" ? life.review_on : body.review_on, upgrades_format: life.count === 0,
      } });
      life.archived = body.action === "archive" ? true : body.action === "restore" ? false : life.archived;
      if (body.action !== "restore") life.review_on = body.review_on;
      life.count++; life.state_hash = `life-state-${life.count}`; life.review_due = !!life.review_on;
      return reply(life);
    }
    return reply({ detail: "Unexpected route" }, 400);
  });
  return { life, calls, entry };
}

async function open() {
  fireEvent.click(await screen.findByRole("button", { name: "Unlock · preview" }));
  fireEvent.click(await screen.findByRole("button", { name: "Approve this exact action" }));
  await screen.findByRole("button", { name: "Preview archive entry · T4" });
  await waitFor(() => expect(screen.getByLabelText("Private value")).toBeEnabled());
}

async function archive() {
  fireEvent.click(screen.getByRole("button", { name: "Preview archive entry · T4" }));
  fireEvent.click(await screen.findByRole("button", { name: "Approve this exact action" }));
  await screen.findByText("Entry archived. All encrypted versions retained; value and history access blocked.");
}

describe("Vault reversible lifecycle HUD", () => {
  afterEach(() => { cleanup(); vi.restoreAllMocks(); });

  it("previews the exact T4 target and changes no state before approval", async () => {
    const { life, calls } = server(); render(<VaultPanel />); await open();
    fireEvent.click(screen.getByRole("button", { name: "Preview archive entry · T4" }));
    const preview = await screen.findByRole("dialog");
    expect(preview).toHaveTextContent("T4 archive");
    expect(preview).toHaveTextContent("root-entry");
    expect(preview).toHaveTextContent("current-version");
    expect(preview).toHaveTextContent("Encrypted versions retained: 2");
    expect(preview).toHaveTextContent("Store format upgrade to 3");
    expect(life.archived).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Approve this exact action" }));
    await screen.findByText("Entry archived. All encrypted versions retained; value and history access blocked.");
    expect(life.archived).toBe(true);
    expect(calls.filter(call => call.path === "/vault/lifecycle")).toHaveLength(2);
    expect(JSON.stringify(calls.filter(call => call.path === "/vault/lifecycle"))).not.toContain("Disposable label");
  });

  it("denies archiving without hiding the active entry", async () => {
    const { life } = server(); render(<VaultPanel />); await open();
    fireEvent.click(screen.getByRole("button", { name: "Preview archive entry · T4" }));
    fireEvent.click(await screen.findByRole("button", { name: "Deny" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(life.archived).toBe(false);
    expect(screen.getByRole("button", { name: "Preview single-entry reveal" })).toBeInTheDocument();
  });

  it("shows archived metadata without value/history controls and requires exact restoration", async () => {
    const { life, calls } = server(); render(<VaultPanel />); await open(); await archive();
    fireEvent.click(screen.getByRole("button", { name: "Archived entries" }));
    fireEvent.click(await screen.findByRole("button", { name: "Preview restore archived entry · T2" }));
    expect(await screen.findByRole("dialog")).toHaveTextContent("T2 restore");
    expect(screen.queryByRole("button", { name: "Preview single-entry reveal" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "View encrypted version history" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Correct entry" })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Private value")).not.toBeInTheDocument();
    expect(life.archived).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Approve this exact action" }));
    await screen.findByText("Archived entry restored. All encrypted versions preserved.");
    expect(life.archived).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Active entries" }));
    await screen.findByRole("button", { name: "Preview single-entry reveal" });
    expect(calls.filter(call => call.path === "/vault/reveal")).toHaveLength(0);
  });

  it("binds a review date to the approval and states there is no automatic deletion", async () => {
    const { life, calls } = server(); render(<VaultPanel />); await open();
    fireEvent.change(screen.getByLabelText("Review date for Disposable label"), { target: { value: "2026-10-28" } });
    fireEvent.click(screen.getByRole("button", { name: "Preview review date change" }));
    expect(await screen.findByRole("dialog")).toHaveTextContent("Review date: 2026-10-28");
    expect(life.review_on).toBe("");
    fireEvent.click(screen.getByRole("button", { name: "Approve this exact action" }));
    await screen.findByText("Manual review date updated. No automatic deletion is enabled.");
    expect(life.review_on).toBe("2026-10-28");
    expect(screen.getByText("Active · Review due")).toBeInTheDocument();
    expect(calls.filter(call => call.path === "/vault/lifecycle")[0].body).toMatchObject({ action: "review", state_hash: "initial-state", review_on: "2026-10-28" });
  });

  it("clears unsaved private input when switching catalogs", async () => {
    server(); render(<VaultPanel />); await open();
    fireEvent.change(screen.getByLabelText("Private value"), { target: { value: "Disposable unsaved input" } });
    fireEvent.click(screen.getByRole("button", { name: "Archived entries" }));
    await waitFor(() => expect(screen.queryByLabelText("Private value")).not.toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Active entries" }));
    await waitFor(() => expect(screen.getByLabelText("Private value")).toHaveValue(""));
  });

  it("ignores archived-catalog responses arriving after a lock", async () => {
    const { entry } = server(); render(<VaultPanel />); await open();
    const actual = globalThis.fetch;
    let deliver: ((response: Response) => void) | undefined;
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => String(url).endsWith("/vault/archived") ? new Promise(resolve => { deliver = resolve; }) : actual(url, init));
    fireEvent.click(screen.getByRole("button", { name: "Archived entries" }));
    await waitFor(() => expect(deliver).toBeDefined());
    fireEvent.click(screen.getByRole("button", { name: "Lock and clear display" }));
    deliver!({ ok: true, json: async () => ({ items: [{ ...entry(), label: "Late private label" }] }) } as Response);
    await waitFor(() => expect(screen.queryByLabelText("Private value")).not.toBeInTheDocument());
    expect(screen.queryByText("Late private label")).not.toBeInTheDocument();
  });
});
