import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FormHandoffPanel } from "./components/FormHandoffPanel";

const reply = (value: unknown) => Promise.resolve({ ok: true, json: async () => value } as Response);
const rows = [
  { field_id: "f0", label: "Full name", value: "Vera Shah", source: { label: "Saved name fact", quote: "Vera Shah" } },
  { field_id: "f1", label: "Language", value: "hi", source: { label: "Saved language fact", quote: "Hindi" } },
];
const plan = { handoff_id: "handoff-fixture", plan_hash: "a".repeat(64), target_url: "http://127.0.0.1:18765/form", scope: "Separate static local sandbox", mappings: rows, excluded: [{ label: "Email", reason: "Private field requires manual handling" }] };
const preview = { target_url: plan.target_url, description: "Separate sandbox; source tab stays open; network blocked", mappings: rows, unmapped_required: ["Email"] };
const completed = { id: plan.handoff_id, status: "verified_in_sandbox", target_url: plan.target_url, mappings: rows, verified_fields: ["f0", "f1"] };

describe("Exact-approved local sandbox handoff", () => {
  afterEach(() => vi.restoreAllMocks());

  it("previews selected exact values and denies without applying", async () => {
    const posts: any[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      if (!init?.body) return reply([]);
      const path = String(url), body = JSON.parse(String(init.body));
      posts.push({ path, body });
      if (path.endsWith("/prepare")) return reply({ success: true, output: plan });
      if (path.includes("/approvals/")) return reply({ status: "denied" });
      return reply({ success: true, requires_confirmation: true, approval_id: "approval-fixture", preview: { ...preview, mappings: [rows[0]] } });
    });
    render(<FormHandoffPanel reviewId="review-fixture" />);
    fireEvent.click(screen.getByRole("button", { name: "Match current local target" }));
    await screen.findByRole("region", { name: "Sandbox field selection" });
    expect(screen.getByText("Email: Private field requires manual handling")).toBeVisible();
    fireEvent.click(screen.getByLabelText("Handoff Language"));
    fireEvent.click(screen.getByRole("button", { name: "Preview sandbox handoff" }));
    const approval = await screen.findByRole("region", { name: "Approve sandbox handoff" });
    expect(approval).toHaveTextContent(plan.target_url);
    expect(approval).toHaveTextContent("Full name: Vera Shah");
    expect(screen.getByLabelText("Handoff Full name")).toBeDisabled();
    expect(posts[1].body).toEqual({ handoff_id: plan.handoff_id, plan_hash: plan.plan_hash, field_ids: ["f0"] });
    fireEvent.click(screen.getByRole("button", { name: "Deny sandbox handoff" }));
    await screen.findByText("Denied. No sandbox created or fields written.");
    expect(posts.filter(item => item.body.approval_id)).toHaveLength(0);
  });

  it("requires approval, prevents double-click delivery and displays verified sandbox results", async () => {
    let applied = 0;
    const calls: any[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      const path = String(url);
      if (!init?.body) return reply(applied ? [{ id: plan.handoff_id, review_id: "review-fixture", status: completed.status }] : []);
      const body = JSON.parse(String(init.body)); calls.push({ path, body });
      if (path.endsWith("/prepare")) return reply({ success: true, output: plan });
      if (path.includes("/approvals/")) return reply({ status: "approved" });
      if (body.approval_id) { applied++; return reply({ success: true, output: completed }); }
      return reply({ success: true, requires_confirmation: true, approval_id: "approval-fixture", preview });
    });
    render(<FormHandoffPanel reviewId="review-fixture" />);
    fireEvent.click(screen.getByRole("button", { name: "Match current local target" }));
    fireEvent.click(await screen.findByRole("button", { name: "Preview sandbox handoff" }));
    const approve = await screen.findByRole("button", { name: "Approve sandbox handoff" });
    expect(applied).toBe(0);
    fireEvent.click(approve); fireEvent.click(approve);
    await screen.findByText("Selected fields verified in a separate local sandbox. The source tab stays unchanged; network and submission remain blocked.");
    expect(applied).toBe(1);
    expect(calls.filter(item => item.path.endsWith("/apply"))).toHaveLength(2);
    expect(screen.getByRole("region", { name: "Sandbox handoff result" })).toHaveTextContent("2 fields verified");
  });

  it("reports an aborted operation without claiming completed fields", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      if (!init?.body) return reply([]);
      const path = String(url), body = JSON.parse(String(init.body));
      if (path.endsWith("/prepare")) return reply({ success: true, output: plan });
      if (path.includes("/approvals/")) return reply({ status: "approved" });
      if (body.approval_id) return reply({ success: true, output: { id: plan.handoff_id, status: "aborted", verified_fields: [], error: "Sandbox verification failed; discarded" } });
      return reply({ success: true, requires_confirmation: true, approval_id: "approval-fixture", preview });
    });
    render(<FormHandoffPanel reviewId="review-fixture" />);
    fireEvent.click(screen.getByRole("button", { name: "Match current local target" }));
    fireEvent.click(await screen.findByRole("button", { name: "Preview sandbox handoff" }));
    fireEvent.click(await screen.findByRole("button", { name: "Approve sandbox handoff" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Sandbox verification failed");
    expect(screen.getByRole("region", { name: "Sandbox handoff result" })).toHaveTextContent("aborted · 0 fields verified");
  });

  it("reports unavailable targets honestly", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((_url, init) => reply(init?.body ? { success: false, error: "Sandbox handoff requires a local static target" } : []));
    render(<FormHandoffPanel reviewId="review-fixture" />);
    fireEvent.click(screen.getByRole("button", { name: "Match current local target" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("requires a local static target");
    expect(screen.queryByRole("region", { name: "Sandbox field selection" })).toBeNull();
  });

  it("shows historical results after restart with no automatic reapplication", async () => {
    const methods: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      methods.push(init?.method || "GET");
      if (String(url).endsWith("/forms/handoffs")) return reply([{ id: plan.handoff_id, review_id: "review-fixture", status: completed.status }]);
      return reply({ id: plan.handoff_id, review_id: "review-fixture", status: completed.status, result: completed, live_status: "sandbox_unavailable", snapshot_saved: true });
    });
    render(<FormHandoffPanel reviewId="review-fixture" />);
    fireEvent.click(await screen.findByRole("button", { name: `Open handoff ${plan.handoff_id}` }));
    fireEvent.click(await screen.findByRole("button", { name: "Recheck sandbox values" }));
    await screen.findByText("Live sandbox: sandbox_unavailable");
    expect(methods.every(method => method === "GET")).toBe(true);
  });

  it("allows immediate stop while an approved handoff request is pending", async () => {
    let resolveApply: (value: Response) => void = () => {};
    let stopped = false;
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      if (!init?.body) return reply([]);
      const path = String(url), body = JSON.parse(String(init.body));
      if (path.endsWith("/prepare")) return reply({ success: true, output: plan });
      if (path.endsWith("/stop")) { stopped = true; return reply({ status: "stopped" }); }
      if (path.includes("/approvals/")) return reply({ status: "approved" });
      if (body.approval_id) return new Promise<Response>(resolve => { resolveApply = resolve; });
      return reply({ success: true, requires_confirmation: true, approval_id: "approval-fixture", preview });
    });
    render(<FormHandoffPanel reviewId="review-fixture" />);
    fireEvent.click(screen.getByRole("button", { name: "Match current local target" }));
    fireEvent.click(await screen.findByRole("button", { name: "Preview sandbox handoff" }));
    fireEvent.click(await screen.findByRole("button", { name: "Approve sandbox handoff" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Approve sandbox handoff" })).toBeDisabled());
    fireEvent.click(screen.getByRole("button", { name: "Stop sandbox handoff" }));
    await screen.findByText("Sandbox stopped and closed. Source tab stays open.");
    expect(stopped).toBe(true);
    resolveApply({ ok: true, json: async () => ({ success: true, output: { id: plan.handoff_id, status: "aborted", error: "Stopped fixture" } }) } as Response);
    expect(await screen.findByRole("alert")).toHaveTextContent("Stopped fixture");
  });
});
