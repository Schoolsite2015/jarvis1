import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FormReviewPanel } from "./components/FormReviewPanel";

vi.mock("./components/FormHandoffPanel", () => ({ FormHandoffPanel: () => null }));
vi.mock("./components/VaultPanel", () => ({ VaultPanel: () => null }));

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
    await waitFor(() => expect(screen.getByRole("button", { name: "Find sources" })).toBeEnabled());
    fireEvent.click(screen.getByRole("combobox", { name: "Source for Course <script>data</script>" }));
    fireEvent.click(await screen.findByRole("option", { name: candidate.label }));
    fireEvent.change(screen.getByLabelText("Proposed value for Course <script>data</script>"), { target: { value: "Physics" } });
    fireEvent.click(screen.getByRole("button", { name: "Preview local review sheet" }));
    await screen.findByRole("alert");
    expect(payload.mappings).toEqual([{ field_id: "f0", kind: "document", source_id: candidate.source_id, source_hash: candidate.source_hash, quote: "Physics" }]);
    expect(container.querySelector("script")).toBeNull();
    expect(screen.queryByRole("region", { name: "Approve local form review" })).toBeNull();
  });

  it("loads a historical revision, excludes stale values, previews changes and preserves original links", async () => {
    let saved = false;
    const posts: any[] = [];
    const revisedRows = [{ ...rows[0], value: "Vera Rao", source: { kind: "manual", label: "User-entered value; not independently verified", quote: "Vera Rao" } }];
    const child = { ...sheet, id: "review-child", parent_review_id: sheet.id, mappings: revisedRows };
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      const path = String(url);
      if (!init?.body) {
        if (path.endsWith("/forms/reviews")) return reply(saved ? [{ ...child, mapping_count: 1 }, { ...sheet, mapping_count: 1 }] : [{ ...sheet, mapping_count: 1 }]);
        return reply(path.endsWith(child.id) ? child : { ...sheet, derived_reviews: saved ? [{ id: child.id }] : [] });
      }
      if (path.endsWith("/revise")) return reply({ success: true, output: { ...inspection, inspection_id: "revision-fixture", parent_review_id: sheet.id, suggestions: [], excluded_mappings: [{ field_id: "f0", label: "Full name", reason: "Saved source changed; choose again" }] } });
      if (path.includes("/approvals/")) return reply({ status: "approved" });
      const body = JSON.parse(String(init.body)); posts.push(body);
      if (body.approval_id) { saved = true; return reply({ success: true, output: child }); }
      return reply({ success: true, requires_confirmation: true, approval_id: "revision-approval", preview: { source: "Saved schema (not live)", mappings: revisedRows, unmapped_required: ["Email"], parent_review_id: sheet.id, changes: [{ field_id: "f0", label: "Full name", change: "changed", before: rows[0], after: revisedRows[0] }] } });
    });
    render(<FormReviewPanel />);
    fireEvent.click(await screen.findByRole("button", { name: `Open review ${sheet.id}` }));
    fireEvent.click(await screen.findByRole("button", { name: "Revise this sheet" }));
    await screen.findByText("Full name: Saved source changed; choose again");
    expect(screen.getByLabelText("Proposed value for Full name")).toHaveValue("");
    expect(screen.queryByLabelText("Proposed value for Email")).toBeNull();
    fireEvent.change(screen.getByLabelText("Proposed value for Full name"), { target: { value: "Vera Rao" } });
    fireEvent.click(screen.getByRole("button", { name: "Preview local review sheet" }));
    const changes = await screen.findByRole("region", { name: "Revision changes" });
    expect(changes).toHaveTextContent("Before: Vera Shah");
    expect(changes).toHaveTextContent("After: Vera Rao");
    expect(saved).toBe(false);
    expect(screen.getByLabelText("Proposed value for Full name")).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Approve local review" }));
    await screen.findByText("Revised sheet saved as a new version. The original sheet and source form are unchanged.");
    expect(posts[0].task_id).toBe(posts[1].task_id);
    expect(posts[1].inspection_id).toBe("revision-fixture");
    expect(screen.queryByRole("region", { name: "Proposed field mappings" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: `Open original ${sheet.id}` }));
    expect(await screen.findByRole("button", { name: `Open derived version ${child.id}` })).toBeVisible();
  });

  it("cancels or denies a revision without writing another sheet", async () => {
    const posts: any[] = [];
    const revisedRows = [{ ...rows[0], value: "Vera Rao" }];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      const path = String(url);
      if (!init?.body) return reply(path.endsWith("/forms/reviews") ? [{ ...sheet, mapping_count: 1 }] : sheet);
      if (path.endsWith("/revise")) return reply({ success: true, output: { ...inspection, parent_review_id: sheet.id } });
      const body = JSON.parse(String(init.body)); posts.push(body);
      if (path.includes("/approvals/")) return reply({ status: "denied" });
      return reply({ success: true, requires_confirmation: true, approval_id: "revision-denied", preview: { source: "Saved schema", parent_review_id: sheet.id, mappings: revisedRows, unmapped_required: [] } });
    });
    render(<FormReviewPanel />);
    fireEvent.click(await screen.findByRole("button", { name: `Open review ${sheet.id}` }));
    fireEvent.click(await screen.findByRole("button", { name: "Revise this sheet" }));
    fireEvent.click(await screen.findByRole("button", { name: "Cancel revision" }));
    await screen.findByText("Revision cancelled. No new version was saved.");
    expect(posts).toHaveLength(0);
    fireEvent.click(screen.getByRole("button", { name: "Revise this sheet" }));
    await screen.findByRole("region", { name: "Proposed field mappings" });
    fireEvent.change(screen.getByLabelText("Proposed value for Full name"), { target: { value: "Vera Rao" } });
    fireEvent.click(screen.getByRole("button", { name: "Preview local review sheet" }));
    fireEvent.click(await screen.findByRole("button", { name: "Deny review" }));
    await screen.findByText("Denied. No review was saved.");
    expect(posts.some(body => body.approval_id)).toBe(false);
  });
});
