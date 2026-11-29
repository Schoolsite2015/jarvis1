import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FormCommandTask } from "./components/FormCommandTask";
import { LiveFormAssistant } from "./components/LiveFormAssistant";

const field = { field_id: "f0", label: "Full name", type: "text", required: true, has_value: false, blocked_reason: "", declaration: false, options: [] };
const inspection = { url: "https://forms.example/application", fields: [field, { ...field, field_id: "f1", label: "Marksheet", type: "file" }], actions: [], handoff_required: false, blocked_requests: 0 };
const command = { request_id: "owned-command", url: inspection.url, state: "ready" };
const confirmation = { requires_confirmation: true, approval_id: "exact-ticket", preview: { description: "Exact authorized scope" } };
const reply = (data: any) => Promise.resolve({ ok: true, json: async () => data } as Response);
afterEach(() => vi.restoreAllMocks());

describe("Ordinary command form task (mocked HTTP)", () => {
  it("proposes a document dropdown choice once and does not repeat it on Next", async () => {
    const selectPage = { ...inspection, schema_hash: "unchanged", fields: [{ ...field, type: "select", label: "Course", has_value: true, options: [{ value: "default", label: "Choose a course", disabled: false }, { value: "2", label: "Two", disabled: false }] }], actions: [{ action_id: "a0", label: "Next", href: "" }] };
    const request = vi.fn(async (path: string, body: any = {}): Promise<any> => {
      if (path.endsWith("/documents/list")) return { documents: [{ document_id: "one", name: "Selected.txt", candidates: [{ label: "Course", value: "Two" }] }] };
      if (path.includes("/approvals/")) return {};
      if (path.endsWith("/open")) return body.approval_id ? { ...selectPage, session_id: "owned", session_access: "cap" } : confirmation;
      if (path.endsWith("/prepare")) return { plan_id: "bound-plan" };
      if (path.endsWith("/execute")) return body.approval_id ? { status: "filled_verify_application_state", message: "Actual DOM checked", fields: [{ field_id: "f0", valid: true, verified: true }] } : confirmation;
      if (path.endsWith("/inspect")) return selectPage;
      return { closed: true };
    });
    render(<LiveFormAssistant request={request} unlocked leaseId="lease" halted={false} command={command} />);
    fireEvent.click(await screen.findByRole("button", { name: "Approve this real form action" }));
    await waitFor(() => expect(screen.getByRole("combobox", { name: "Value for Course" })).toHaveTextContent("Two"));
    fireEvent.click(screen.getByRole("button", { name: "Fill actual website · approve exact data batch" }));
    fireEvent.click(await screen.findByRole("button", { name: "Approve this real form action" }));
    await waitFor(() => expect(screen.getByRole("combobox", { name: "Value for Course" })).toHaveTextContent("Leave unchanged"));
    fireEvent.click(screen.getByRole("combobox", { name: "Actual page action" }));
    fireEvent.click(screen.getByRole("option", { name: "Next" }));
    fireEvent.click(screen.getByRole("button", { name: "Fill and continue to selected page" }));
    await screen.findByRole("dialog");
    expect(request.mock.calls.filter(([path]) => path.endsWith("/prepare")).at(-1)![1].mappings).toBe("[]");
  });

  it("asks for the URL without menus, then automatically requests secure access and website opening", async () => {
    const posts: { path: string; body: any }[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      const path = String(url);
      const body = init?.body ? JSON.parse(String(init.body)) : {};
      posts.push({ path, body });
      if (path.endsWith("/vault/status")) return reply({ available: true, initialized: true, state: "current-state", display_shield: false });
      if (path.includes("/approvals/")) return reply({ status: "approved" });
      if (path.endsWith("/vault/unlock")) return reply(body.approval_id ? { capability: "private-cap", lease_id: "lease", expires_in: 120 } : confirmation);
      if (path.endsWith("/documents/list")) return reply({ documents: [] });
      if (path.endsWith("/live/open")) return reply(body.approval_id ? { ...inspection, session_id: "owned", session_access: "secret-owner" } : confirmation);
      return reply({ closed: true });
    });
    const view = render(<FormCommandTask command={{ ...command, url: "", state: "awaiting_url" }} halted={false} onClose={() => {}} />);
    await screen.findByText(/Which website should I use/);
    expect(posts.some(post => post.path.endsWith("/vault/unlock"))).toBe(false);
    view.rerender(<FormCommandTask command={command} halted={false} onClose={() => {}} />);
    fireEvent.click(await screen.findByRole("button", { name: "Approve secure access" }));
    fireEvent.click(await screen.findByRole("button", { name: "Approve this real form action" }));
    await screen.findByLabelText("Value for Full name");
    expect(screen.getByText(/I still need: Full name, Marksheet/)).toBeInTheDocument();
    expect(screen.getByText(/Website document fields: Marksheet/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Form Review" })).toBeNull();
    view.rerender(<FormCommandTask command={{ ...command }} halted={false} onClose={() => {}} />);
    expect(posts.filter(post => post.path.endsWith("/live/open"))).toHaveLength(2);
  });

  it("proposes only unambiguous document values, clears new conflicts and never auto-selects a file", async () => {
    let documents = [{ document_id: "one", name: "Certificate.txt", available: true, candidates: [{ label: "Applicant name", value: "First spelling" }], segments: [] }];
    const request = vi.fn(async (path: string, body: any = {}): Promise<any> => {
      if (path.endsWith("/documents/list")) return { documents };
      if (path.includes("/approvals/")) return {};
      if (path.endsWith("/open")) return body.approval_id ? { ...inspection, session_id: "owned", session_access: "cap" } : confirmation;
      if (path.endsWith("/close")) return { closed: true };
      throw Error(path);
    });
    const view = render(<LiveFormAssistant request={request} unlocked leaseId="lease" halted={false} command={command} />);
    fireEvent.click(await screen.findByRole("button", { name: "Approve this real form action" }));
    await waitFor(() => expect(screen.getByLabelText("Value for Full name")).toHaveValue("First spelling"));
    expect(screen.getByRole("combobox", { name: "Upload document for Marksheet" })).toHaveTextContent("Leave unchanged");
    view.rerender(<LiveFormAssistant request={request} unlocked={false} leaseId="" halted={false} command={command} />);
    documents = [...documents, { ...documents[0], document_id: "two", name: "Other.txt", candidates: [{ label: "Applicant name", value: "Different spelling" }] }];
    view.rerender(<LiveFormAssistant request={request} unlocked leaseId="renewed" halted={false} command={command} />);
    request.mockImplementation(async path => path.endsWith("/inspect") ? inspection : path.endsWith("/documents/list") ? { documents } : { closed: true });
    fireEvent.click(screen.getByRole("button", { name: "Inspect live form again" }));
    await screen.findByText(/Documents disagree/);
    expect(screen.getByLabelText("Value for Full name")).toHaveValue("");
    await act(async () => {});
  });
});
