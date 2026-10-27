import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FormReviewPanel } from "./components/FormReviewPanel";

const reply = (data: unknown) => Promise.resolve({ ok: true, json: async () => data } as Response);
const field = { field_id: "f0", label: "Full name", type: "text", required: true, blocked_reason: "", max_length: 80, options: [], min: "", max: "" };
const mapping = { field_id: "f0", kind: "memory", quote: "Vera Shah", source_id: "mem-fixture", source_hash: "a".repeat(64) };
const inspection = { inspection_id: "inspection-fixture", source_label: "Pasted form schema", schema_hash: "b".repeat(64), fields: [field, { ...field, field_id: "f1", label: "Email", type: "email", blocked_reason: "Private field requires manual handling" }], suggestions: [mapping] };
const rows = [{ field_id: "f0", label: "Full name", value: "Vera Shah", source: { kind: "memory", label: "Saved name fact", quote: "Vera Shah" } }];
const sheet = { id: "review-fixture", created_at: "2026-10-26T10:00:00Z", source_label: "Pasted form schema", mappings: rows, unmapped_required: ["Email"] };

describe("Local form review", () => {
  afterEach(() => vi.restoreAllMocks());

  it("clears markup, proposes sourced values and saves only after exact local approval", async () => {
    let saved = false;
    const actions: any[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      if (String(url).endsWith("/forms/reviews") && !init?.body) return reply(saved ? [{ ...sheet, mapping_count: 1 }] : []);
      if (String(url).endsWith("/forms/inspect")) return reply({ success: true, output: inspection });
      if (String(url).includes("/approvals/")) return reply({ status: "approved" });
      const body = JSON.parse(String(init?.body)); actions.push(body);
      if (body.approval_id) { saved = true; return reply({ success: true, output: sheet }); }
      return reply({ success: true, requires_confirmation: true, approval_id: "approval-fixture", preview: { source: inspection.source_label, mappings: rows, unmapped_required: ["Email"] } });
    });
    render(<FormReviewPanel />);
    fireEvent.change(screen.getByLabelText("Form markup"), { target: { value: '<form><input name="name"></form>' } });
    fireEvent.click(screen.getByRole("button", { name: "Inspect pasted form" }));
    await screen.findByRole("region", { name: "Proposed field mappings" });
    expect(screen.getByLabelText("Form markup")).toHaveValue("");
    expect(screen.getByLabelText("Proposed value for Full name")).toHaveValue("Vera Shah");
    expect(screen.queryByLabelText("Proposed value for Email")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Preview local review sheet" }));
    await screen.findByRole("region", { name: "Approve local form review" });
    expect(saved).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Approve local review" }));
    await screen.findByText("Review saved locally. The source form is unchanged.");
    expect(saved).toBe(true);
    expect(actions[0].task_id).toBe(actions[1].task_id);
    expect(actions[0].mappings).toEqual([mapping]);
  });

  it("denies a sheet without saving", async () => {
    const posts: any[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      if (!init?.body) return reply([]);
      if (String(url).endsWith("/inspect")) return reply({ success: true, output: inspection });
      const body = JSON.parse(String(init.body)); posts.push(body);
      return reply(String(url).includes("/approvals/") ? { status: "denied" } : { success: true, requires_confirmation: true, approval_id: "approval-fixture", preview: { source: "Pasted", mappings: rows, unmapped_required: [] } });
    });
    render(<FormReviewPanel />);
    fireEvent.change(screen.getByLabelText("Form markup"), { target: { value: "<form>fixture</form>" } });
    fireEvent.click(screen.getByRole("button", { name: "Inspect pasted form" }));
    fireEvent.click(await screen.findByRole("button", { name: "Preview local review sheet" }));
    fireEvent.click(await screen.findByRole("button", { name: "Deny review" }));
    await screen.findByText("Denied. No review was saved.");
    expect(posts.some(post => post.approval_id)).toBe(false);
  });

  it("reports unavailable browser inspection honestly", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((_url, init) => reply(init?.body ? { success: false, error: "JARVIS browser page unavailable" } : []));
    render(<FormReviewPanel />);
    fireEvent.click(screen.getByRole("button", { name: "Inspect current JARVIS browser form" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("unavailable");
    expect(screen.queryByRole("region", { name: "Proposed field mappings" })).toBeNull();
  });

  it("sends only exact document-source fields and renders source text safely", async () => {
    const candidate = { kind: "document", source_id: "chunk-fixture", source_hash: "c".repeat(64), quote: "Programme: Physics", label: "Course note · Lines 1–1" };
    let payload: any;
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      if (!init?.body) return reply([]);
      if (String(url).endsWith("/inspect")) return reply({ success: true, output: { ...inspection, fields: [{ ...field, label: "Course <script>data</script>" }], suggestions: [] } });
      if (String(url).endsWith("/sources")) return reply({ success: true, output: { candidates: [candidate] } });
      payload = JSON.parse(String(init.body));
      return reply({ success: false, error: "Review source changed; search again" });
    });
    const { container } = render(<FormReviewPanel />);
    fireEvent.change(screen.getByLabelText("Form markup"), { target: { value: "<form>fixture</form>" } });
    fireEvent.click(screen.getByRole("button", { name: "Inspect pasted form" }));
    await screen.findByRole("region", { name: "Proposed field mappings" });
    fireEvent.change(screen.getByLabelText("Find mapping sources"), { target: { value: "Physics" } });
    fireEvent.click(screen.getByRole("button", { name: "Find sources" }));
    await screen.findByRole("option", { name: candidate.label });
    fireEvent.change(screen.getByLabelText("Source for Course <script>data</script>"), { target: { value: candidate.source_id } });
    fireEvent.change(screen.getByLabelText("Proposed value for Course <script>data</script>"), { target: { value: "Physics" } });
    fireEvent.click(screen.getByRole("button", { name: "Preview local review sheet" }));
    await screen.findByRole("alert");
    expect(payload.mappings).toEqual([{ field_id: "f0", kind: "document", source_id: candidate.source_id, source_hash: candidate.source_hash, quote: "Physics" }]);
    expect(container.querySelector("script")).toBeNull();
    expect(screen.queryByRole("region", { name: "Approve local form review" })).toBeNull();
  });
});
