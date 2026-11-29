import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PersonalCenterPanel } from "./components/PersonalCenterPanel";

const reply = (data: unknown, status = 200) => Promise.resolve({ ok: status < 400, status, json: async () => data } as Response);
const center = { memories: [{ id: "mem-fixture", content: "English", category: "language", expires_at: null, archived_at: null }], documents: [] };

describe("Personal Center", () => {
  afterEach(() => vi.restoreAllMocks());

  it("previews exact content, waits for approval, saves once, and refreshes", async () => {
    let saved = false;
    const calls: Record<string, any>[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      if (String(url).includes("/personal/center")) return reply({ memories: saved ? [...center.memories, { id: "new", content: "Prefer short examples", category: "preference", expires_at: null, archived_at: null }] : center.memories, documents: [] });
      const body = JSON.parse(String(init?.body)); calls.push(body);
      if (String(url).includes("/approvals/")) return reply({ status: "approved" });
      if (body.approval_id) { saved = true; return reply({ success: true, output: { id: "new" } }); }
      return reply({ success: true, requires_confirmation: true, approval_id: "approval-fixture", preview: { description: "Save this exact preference", content: body.arguments.content } });
    });
    render(<PersonalCenterPanel />);
    await screen.findByText("English");
    fireEvent.change(screen.getByLabelText("Memory content"), { target: { value: "Prefer short examples" } });
    fireEvent.click(screen.getByRole("combobox", { name: "Memory retention" }));
    fireEvent.click(screen.getByRole("option", { name: "7 days" }));
    fireEvent.click(screen.getByRole("button", { name: "Preview saved memory" }));
    await screen.findByRole("region", { name: "Review personal change" });
    expect(saved).toBe(false);
    expect(screen.getByLabelText("Memory content")).toBeDisabled();
    expect(Date.parse(calls[0].arguments.expires_at)).toBeGreaterThan(Date.now());
    fireEvent.click(screen.getByRole("button", { name: "Approve exact change" }));
    await screen.findByText("Verified local change completed.");
    expect(saved).toBe(true);
    expect(calls.filter(call => call.approval_id)).toHaveLength(1);
    expect(calls[0].task_id).toBe(calls.find(call => call.approval_id)?.task_id);
  });

  it("denies a change without applying it", async () => {
    const actions: any[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      if (String(url).includes("/personal/center")) return reply(center);
      const body = JSON.parse(String(init?.body)); actions.push(body);
      if (String(url).includes("/approvals/")) return reply({ status: "denied" });
      return reply({ success: true, requires_confirmation: true, approval_id: "archive-fixture", preview: { description: "Archive English" } });
    });
    render(<PersonalCenterPanel />);
    fireEvent.click(await screen.findByRole("button", { name: "Archive memory" }));
    fireEvent.click(await screen.findByRole("button", { name: "Deny change" }));
    await screen.findByText("Denied. No change was made.");
    expect(actions[0].tool_name).toBe("archive_memory");
    expect(actions.some(action => action.approval_id)).toBe(false);
  });

  it("reports document inspection failure without claiming an import", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(url => String(url).includes("/personal/center") ? reply(center) : reply({ detail: "Choose an existing supported file" }, 400));
    render(<PersonalCenterPanel />);
    fireEvent.change(screen.getByLabelText("Selected document path"), { target: { value: "C:\\missing.txt" } });
    fireEvent.change(screen.getByLabelText("Document title"), { target: { value: "Fixture document" } });
    fireEvent.click(screen.getByRole("button", { name: "Inspect and preview document" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Choose an existing supported file");
    expect(screen.queryByRole("region", { name: "Review personal change" })).not.toBeInTheDocument();
  });

  it("loads a correction and keeps its retention setting", async () => {
    const fetcher = vi.spyOn(globalThis, "fetch").mockResolvedValue(await reply(center));
    render(<PersonalCenterPanel />);
    fireEvent.click(await screen.findByRole("button", { name: "Edit memory" }));
    expect(screen.getByLabelText("Memory content")).toHaveValue("English");
    expect(screen.getByRole("combobox", { name: "Memory retention" })).toHaveTextContent("Keep current expiry");
    fireEvent.click(screen.getByRole("checkbox", { name: "Show archived records" }));
    await waitFor(() => expect(fetcher).toHaveBeenLastCalledWith(expect.stringContaining("include_archived=true"), expect.any(Object)));
  });
});
