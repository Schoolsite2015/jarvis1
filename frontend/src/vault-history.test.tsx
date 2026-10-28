import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { VaultPanel } from "./components/VaultPanel";

type Row = { id: string; root_id: string; record_hash: string; sequence: number; label: string; kind: string; value: string; action: string };
const original: Row = { id: "original", root_id: "original", record_hash: "original-hash", sequence: 1, label: "Disposable original label", kind: "note", value: "Disposable original value", action: "create" };
const reply = (data: unknown, status = 200) => Promise.resolve({ ok: status < 400, status, json: async () => data } as Response);

function server() {
  const rows: Row[] = [{ ...original }];
  const calls: { path: string; body: any }[] = [];
  let draft = { label: "", kind: "note", value: "" };
  const metadata = (row: Row) => ({ id: row.id, root_id: row.root_id, sequence: row.sequence, record_hash: row.record_hash, action: row.action, created: "2026-10-28T12:00:00+00:00", current: row === rows[rows.length - 1] });
  vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
    const path = new URL(String(url)).pathname;
    const body = init?.body ? JSON.parse(String(init.body)) : {};
    calls.push({ path, body });
    const head = rows[rows.length - 1];
    if (path === "/vault/status") return reply({ available: true, initialized: true, state: "vault-state" });
    if (path.includes("/approvals/")) return reply({ status: "approved" });
    if (path === "/vault/lock") return reply({ locked: true });
    if (path === "/vault/items") return reply({ items: [{ ...metadata(head), label: head.label, kind: head.kind }] });
    if (path === "/vault/versions") return reply({ root_id: original.id, current_id: head.id, versions: [...rows].reverse().map(metadata) });
    if (path === "/vault/versions/stage") { draft = { label: body.label, kind: body.kind, value: body.value }; return reply({ draft_id: "encrypted-draft", record_hash: "draft-hash", lease_id: "lease" }); }
    if (!body.approval_id) return reply({ requires_confirmation: true, approval_id: "ticket", preview: {
      description: path === "/vault/unlock" ? "Unlock this HUD" : path === "/vault/versions/commit" ? "Append an encrypted correction" : path === "/vault/versions/restore" ? "Restore as a NEW current version" : "Reveal one exact version",
      ...(path.includes("versions/") ? { sequence: head.sequence + 1, parent_id: head.id, source_id: body.source_id } : {}),
      ...(path === "/vault/reveal" ? { sequence: rows.find(row => row.id === body.entry_id)!.sequence, current: body.entry_id === head.id } : {}),
    } });
    if (path === "/vault/unlock") return reply({ capability: "disposable-test-capability", lease_id: "lease", expires_in: 120 });
    if (path === "/vault/versions/commit" || path === "/vault/versions/restore") {
      const content = path.endsWith("restore") ? rows.find(row => row.id === body.source_id)! : draft;
      const next: Row = { ...content, id: `version-${rows.length + 1}`, root_id: original.id, sequence: rows.length + 1,
        record_hash: `hash-${rows.length + 1}`, action: path.endsWith("restore") ? "restore" : "correction" };
      rows.push(next); return reply(metadata(next));
    }
    if (path === "/vault/reveal") return reply({ entry_id: body.entry_id, value: rows.find(row => row.id === body.entry_id)!.value });
    return reply({ detail: "Unexpected route" }, 400);
  });
  return { calls, rows };
}

async function open() {
  fireEvent.click(await screen.findByRole("button", { name: "Unlock · preview" }));
  fireEvent.click(await screen.findByRole("button", { name: "Approve this exact action" }));
  await screen.findByText(/Disposable original label · note/);
  await waitFor(() => expect(screen.getByLabelText("Private value")).toBeEnabled());
}

async function stageCorrection() {
  fireEvent.click(screen.getByRole("button", { name: "Correct entry" }));
  expect(screen.getByLabelText("Entry label")).toHaveValue(original.label);
  expect(screen.getByLabelText("Private value")).toHaveValue("");
  fireEvent.change(screen.getByLabelText("Entry label"), { target: { value: "Disposable corrected label" } });
  fireEvent.change(screen.getByLabelText("Private value"), { target: { value: "Disposable corrected value" } });
  fireEvent.click(screen.getByRole("button", { name: "Stage encrypted correction · preview save" }));
  await screen.findByRole("dialog");
}

async function correct() {
  await stageCorrection();
  fireEvent.click(screen.getByRole("button", { name: "Approve this exact action" }));
  await screen.findByText("Encrypted correction saved and verified. Every prior version is preserved.");
}

describe("Encrypted vault version HUD", () => {
  afterEach(() => { cleanup(); vi.restoreAllMocks(); });

  it("requires exact correction approval without loading the previous value", async () => {
    const { calls, rows } = server(); render(<VaultPanel />); await open(); await stageCorrection();
    expect(rows).toHaveLength(1);
    expect(screen.getByLabelText("Private value")).toHaveValue("");
    expect(screen.getByRole("dialog")).toHaveTextContent("New version 2");
    expect(screen.queryByText(original.value)).not.toBeInTheDocument();
    expect(JSON.stringify(calls.filter(call => call.path === "/vault/versions/commit"))).not.toContain("Disposable corrected value");
    fireEvent.click(screen.getByRole("button", { name: "Approve this exact action" }));
    await screen.findByText(/Disposable corrected label · note · version 2/);
    expect(rows).toHaveLength(2);
    expect(rows[0]).toEqual(original);
    expect(calls.filter(call => call.path === "/vault/reveal")).toHaveLength(0);
  });

  it("denies corrections without adding a version", async () => {
    const { rows } = server(); render(<VaultPanel />); await open(); await stageCorrection();
    fireEvent.click(screen.getByRole("button", { name: "Deny" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(rows).toHaveLength(1);
    expect(screen.getByLabelText("Private value")).toHaveValue("");
  });

  it("shows metadata-only history and previews the exact restore source", async () => {
    const { calls, rows } = server(); render(<VaultPanel />); await open(); await correct();
    fireEvent.click(screen.getByRole("button", { name: "View encrypted version history" }));
    await screen.findByRole("region", { name: "Vault version history" });
    expect(screen.queryByText(original.value)).not.toBeInTheDocument();
    expect(screen.queryByText("Disposable corrected value")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Preview restore version 1" }));
    expect(await screen.findByRole("dialog")).toHaveTextContent("New version 3");
    expect(screen.getByRole("dialog")).toHaveTextContent("restored from original");
    expect(rows).toHaveLength(2);
    fireEvent.click(screen.getByRole("button", { name: "Approve this exact action" }));
    await screen.findByText("Historical version restored as a new encrypted version. Every prior version is preserved.");
    expect(rows).toHaveLength(3);
    expect(rows[2].value).toBe(original.value);
    expect(rows[1].value).toBe("Disposable corrected value");
    expect(calls.filter(call => call.path === "/vault/versions/restore")[0].body).toMatchObject({ entry_id: "version-2", source_id: "original", source_hash: "original-hash", record_hash: "hash-2" });
  });

  it("reveals one historical version only after its own approval", async () => {
    server(); render(<VaultPanel />); await open(); await correct();
    fireEvent.click(screen.getByRole("button", { name: "View encrypted version history" }));
    fireEvent.click(await screen.findByRole("button", { name: "Preview reveal version 1" }));
    expect(screen.queryByLabelText("Revealed private value")).not.toBeInTheDocument();
    expect(await screen.findByRole("dialog")).toHaveTextContent("Reveal version 1 · historical");
    expect(screen.getByRole("dialog")).not.toHaveTextContent("New version");
    fireEvent.click(await screen.findByRole("button", { name: "Approve this exact action" }));
    expect(await screen.findByLabelText("Revealed private value")).toHaveTextContent(original.value);
    expect(screen.getAllByLabelText("Revealed private value")).toHaveLength(1);
  });

  it("reports stale corrections without claiming a save", async () => {
    server(); render(<VaultPanel />); await open();
    const actual = globalThis.fetch;
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => String(url).endsWith("/vault/versions/stage") ? reply({ detail: "Vault correction unavailable, stale or locked" }, 409) : actual(url, init));
    fireEvent.click(screen.getByRole("button", { name: "Correct entry" }));
    fireEvent.change(screen.getByLabelText("Private value"), { target: { value: "Disposable correction" } });
    fireEvent.click(screen.getByRole("button", { name: "Stage encrypted correction · preview save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("stale");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Private value")).toHaveValue("");
  });

  it("ignores late history responses after locking", async () => {
    server(); render(<VaultPanel />); await open();
    const actual = globalThis.fetch;
    let deliver: ((response: Response) => void) | undefined;
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => String(url).endsWith("/vault/versions") ? new Promise(resolve => { deliver = resolve; }) : actual(url, init));
    fireEvent.click(screen.getByRole("button", { name: "View encrypted version history" }));
    await waitFor(() => expect(deliver).toBeDefined());
    fireEvent.click(screen.getByRole("button", { name: "Lock and clear display" }));
    deliver!({ ok: true, json: async () => ({ root_id: original.id, current_id: original.id, versions: [original] }) } as Response);
    await waitFor(() => expect(screen.queryByLabelText("Private value")).not.toBeInTheDocument());
    expect(screen.queryByRole("region", { name: "Vault version history" })).not.toBeInTheDocument();
  });
});
