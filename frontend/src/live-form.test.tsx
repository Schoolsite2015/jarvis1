import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { LiveFormAssistant } from "./components/LiveFormAssistant";

const field = { field_id: "f0", label: "Full name", type: "text", required: true, blocked_reason: "", declaration: false, options: [] };
const inspection = { url: "https://forms.example/application", fields: [field], actions: [{ action_id: "a0", label: "Next", href: "" }, { action_id: "a1", label: "Submit", href: "" }], handoff_required: false, blocked_requests: 0 };
const session = { session_id: "owned-session", session_access: "private-owner-capability" };
const confirmation = { requires_confirmation: true, approval_id: "exact-ticket", preview: { description: "Approve exact website and data" }, private_preview: [{ label: "Full name", value: "Reviewed applicant" }] };
const doc = (id: string, name: string, value: string) => ({ document_id: id, name, candidates: [{ label: "Applicant name", value, location: "Line 1" }], segments: [{ location: "Line 1", text: `Applicant name: ${value}` }], available: true });

function setup(documents: unknown[] = []) {
  const request = vi.fn(async (path: string, body: Record<string, string> = {}): Promise<any> => {
    if (path.endsWith("/documents/list")) return { documents };
    if (path.includes("/approvals/")) return { status: body.decision };
    if (path.endsWith("/open")) return body.approval_id ? { ...inspection, ...session } : confirmation;
    if (path.endsWith("/prepare")) return { plan_id: "encrypted-plan", plan_hash: "bound-hash", lease_id: "lease" };
    if (path.endsWith("/execute")) return body.approval_id ? { status: "filled_verify_application_state", message: "Review actual website", fields: [{ field_id: "f0", verified: true, valid: true }] } : confirmation;
    if (path.endsWith("/inspect")) return inspection;
    if (path.endsWith("/close")) return { closed: true };
    throw new Error(`Unexpected mocked request: ${path}`);
  });
  const view = render(<LiveFormAssistant request={request} unlocked leaseId="lease" halted={false} />);
  return { request, ...view };
}

async function approve() {
  fireEvent.click(await screen.findByRole("button", { name: "Approve this real form action" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
}

async function open() {
  fireEvent.change(screen.getByLabelText("Real form URL"), { target: { value: inspection.url } });
  fireEvent.click(screen.getByRole("button", { name: "Open real website" }));
  await approve();
  await screen.findByLabelText("Value for Full name");
}

describe("Live website form HUD (mocked HTTP only)", () => {
  it("opens only after exact approval, and denial never executes a data batch", async () => {
    const { request } = setup();
    fireEvent.change(screen.getByLabelText("Real form URL"), { target: { value: inspection.url } });
    fireEvent.click(screen.getByRole("button", { name: "Open real website" }));
    await screen.findByRole("dialog");
    expect(request.mock.calls.filter(([path]) => path.endsWith("/open"))).toHaveLength(1);
    await approve();
    fireEvent.change(await screen.findByLabelText("Value for Full name"), { target: { value: "Reviewed applicant" } });
    fireEvent.click(screen.getByRole("button", { name: "Fill actual website · approve exact data batch" }));
    await screen.findByRole("dialog");
    expect(screen.getByText("Full name: Reviewed applicant")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Deny real form action" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(request.mock.calls.some(([path, body]) => path.endsWith("/execute") && body?.approval_id)).toBe(false);
  });

  it("flags conflicting documents without choosing a value; supports reviewed correction", async () => {
    setup([doc("one", "Certificate.txt", "First spelling"), doc("two", "Marksheet.txt", "Other spelling")]);
    await open();
    expect(screen.getByText(/Documents disagree/)).toBeInTheDocument();
    expect(screen.getByLabelText("Value for Full name")).toHaveValue("");
    fireEvent.click(screen.getByRole("combobox", { name: "Document source for Full name" }));
    fireEvent.click(screen.getByRole("option", { name: "Marksheet.txt · Other spelling" }));
    expect(screen.getByLabelText("Value for Full name")).toHaveValue("Other spelling");
    fireEvent.change(screen.getByLabelText("Value for Full name"), { target: { value: "Confirmed spelling" } });
    expect(screen.getByLabelText("Value for Full name")).toHaveValue("Confirmed spelling");
  });

  it("shows validation failure, accepts correction, and does not refill clean values on Next", async () => {
    const { request } = setup();
    const normal = request.getMockImplementation()!;
    let executions = 0;
    request.mockImplementation(async (path, body) => {
      if (path.endsWith("/execute") && body?.approval_id && executions++ === 0) return { status: "needs_correction", message: "Correct website fields", fields: [{ field_id: "f0", verified: true, valid: false, message: "Required format" }] };
      return normal(path, body);
    });
    await open();
    fireEvent.change(screen.getByLabelText("Value for Full name"), { target: { value: "Invalid" } });
    fireEvent.click(screen.getByRole("button", { name: "Fill actual website · approve exact data batch" }));
    await approve();
    await screen.findByText(/Correct this field: Required format/);
    expect(screen.getByLabelText("Value for Full name")).toHaveValue("Invalid");
    fireEvent.change(screen.getByLabelText("Value for Full name"), { target: { value: "Corrected" } });
    fireEvent.click(screen.getByRole("button", { name: "Fill actual website · approve exact data batch" }));
    await approve();
    await waitFor(() => expect(screen.getByLabelText("Value for Full name")).toHaveValue(""));
    fireEvent.click(screen.getByRole("combobox", { name: "Actual page action" }));
    fireEvent.click(screen.getByRole("option", { name: "Next" }));
    fireEvent.click(screen.getByRole("button", { name: "Fill and continue to selected page" }));
    await screen.findByRole("dialog");
    const prepared = request.mock.calls.filter(([path]) => path.endsWith("/prepare")).at(-1)![1]!;
    expect(prepared.mode).toBe("next");
    expect(JSON.parse(prepared.mappings)).toEqual([]);
  });

  it("prepares submission separately from fill, then waits for its exact approval", async () => {
    const { request } = setup();
    await open();
    fireEvent.change(screen.getByLabelText("Value for Full name"), { target: { value: "Unsent correction" } });
    fireEvent.click(screen.getByRole("combobox", { name: "Actual page action" }));
    fireEvent.click(screen.getByRole("option", { name: "Submit" }));
    fireEvent.click(screen.getByRole("button", { name: "Final submission · separate exact approval" }));
    await screen.findByRole("dialog");
    const prepared = request.mock.calls.find(([path]) => path.endsWith("/prepare"))![1]!;
    expect(prepared).toMatchObject({ mode: "submit", action_id: "a1", mappings: "[]" });
    expect(request.mock.calls.some(([path, body]) => path.endsWith("/execute") && body?.approval_id)).toBe(false);
  });

  it("clears private data on lock and keeps a close control for the owned browser", async () => {
    const { request, rerender } = setup([doc("one", "Private.txt", "Private spelling")]);
    await open();
    fireEvent.change(screen.getByLabelText("Value for Full name"), { target: { value: "Private correction" } });
    rerender(<LiveFormAssistant request={request} unlocked={false} leaseId="" halted={false} />);
    expect(screen.queryByLabelText("Value for Full name")).toBeNull();
    expect(screen.queryByText(/Private spelling/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Close real browser" }));
    await waitFor(() => expect(request).toHaveBeenCalledWith("/vault/live/close", session));
  });

  it("closes a late opened browser after the vault locks", async () => {
    const { request, rerender } = setup();
    const normal = request.getMockImplementation()!;
    let resolveOpen!: (value: any) => void;
    request.mockImplementation((path, body) => path.endsWith("/open") && body?.approval_id ? new Promise(resolve => { resolveOpen = resolve; }) : normal(path, body));
    fireEvent.change(screen.getByLabelText("Real form URL"), { target: { value: inspection.url } });
    fireEvent.click(screen.getByRole("button", { name: "Open real website" }));
    fireEvent.click(await screen.findByRole("button", { name: "Approve this real form action" }));
    await waitFor(() => expect(resolveOpen).toBeDefined());
    rerender(<LiveFormAssistant request={request} unlocked={false} leaseId="" halted={false} />);
    await act(async () => resolveOpen({ ...inspection, ...session }));
    await waitFor(() => expect(request).toHaveBeenCalledWith("/vault/live/close", session));
    expect(screen.queryByLabelText("Value for Full name")).toBeNull();
  });
});
