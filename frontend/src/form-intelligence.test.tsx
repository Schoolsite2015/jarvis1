import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { VaultIntakePanel } from "./components/VaultIntakePanel";
import { LiveFormAssistant } from "./components/LiveFormAssistant";
import { clearSessionToken, setSessionToken } from "./api/client";

afterEach(() => {
  vi.restoreAllMocks();
  clearSessionToken();
});

const SCHEMA_FIELDS = [
  { key: "personal.legal_name", section: "personal", subsection: "identity", label: "Legal candidate name", sensitive: false, auto_reuse: true, requires_confirmation: false },
  { key: "personal.mobile", section: "personal", subsection: "contact", label: "Personal mobile number", sensitive: true, auto_reuse: false, requires_confirmation: true },
  { key: "family.parent_mobile", section: "family", subsection: "guardian", label: "Parent / guardian mobile number", sensitive: true, auto_reuse: false, requires_confirmation: true },
  { key: "education.class12.school_district", section: "education", subsection: "class12", label: "Class 12 school district", sensitive: false, auto_reuse: false, requires_confirmation: true },
  { key: "identity.aadhaar_number", section: "identity", subsection: "government_id", label: "Aadhaar number", sensitive: true, auto_reuse: false, requires_confirmation: true },
  { key: "additional.scholarships", section: "additional", subsection: "awards", label: "Scholarship information", sensitive: false, auto_reuse: true, requires_confirmation: false },
];

describe("Personal Vault Intake HUD", () => {
  it("organizes profile into 5 sections, masks sensitive IDs, surfaces conflicts, extracts candidates, and enforces T2/T4 approvals", async () => {
    let deleted = false;
    const requests: Array<{ path: string; body: any }> = [];
    const request = vi.fn(async (path: string, body: any = {}): Promise<any> => {
      requests.push({ path, body });
      if (path === "/vault/profile/schema") return { fields: SCHEMA_FIELDS };
      if (path === "/vault/profile") {
        const fields = [
          {
            field_key: "personal.legal_name",
            section: "personal",
            subsection: "identity",
            label: "Legal candidate name",
            value: "AARAV MEHTA",
            masked_value: "AARAV MEHTA",
            has_value: true,
            source: "manual_intake",
            source_document_id: "",
            source_location: "section_1",
            verification_status: "verified",
            extraction_confidence: 1.0,
            date_last_confirmed: "2026-11-29T00:00:00Z",
            auto_reuse: true,
            requires_confirmation: false,
            sensitive: false,
            discrepancy: null,
            record_hash: "h1",
          },
          {
            field_key: "education.class12.school_district",
            section: "education",
            subsection: "class12",
            label: "Class 12 school district",
            value: "North District",
            masked_value: "North District",
            has_value: true,
            source: "document:admission_slip",
            source_document_id: "doc-1",
            source_location: "page_1",
            verification_status: "conflicted",
            extraction_confidence: 0.92,
            date_last_confirmed: "",
            auto_reuse: false,
            requires_confirmation: true,
            sensitive: false,
            discrepancy: {
              alternate_value: "East District",
              alternate_source: "manual_note",
              note: "District mismatch across records",
            },
            record_hash: "h2",
          },
          ...(!deleted
            ? [
                {
                  field_key: "identity.aadhaar_number",
                  section: "identity",
                  subsection: "government_id",
                  label: "Aadhaar number",
                  masked_value: "•••• •••• 9012",
                  has_value: true,
                  source: "manual_intake",
                  source_document_id: "",
                  source_location: "",
                  verification_status: "verified",
                  extraction_confidence: 1.0,
                  date_last_confirmed: "2026-11-29T00:00:00Z",
                  auto_reuse: false,
                  requires_confirmation: true,
                  sensitive: true,
                  discrepancy: null,
                  record_hash: "h3",
                },
              ]
            : []),
        ];
        return { fields };
      }
      if (path === "/vault/live/documents/list") {
        return {
          documents: [{ document_id: "doc-1", name: "admission_slip.txt" }],
          metadata: [{ document_id: "doc-1", name: "admission_slip.txt", doc_type: "application_record", verification_status: "unverified", mime_type: "text/plain", size_bytes: 120, sha256: "abc" }],
        };
      }
      if (path === "/vault/live/documents/extract") {
        return {
          document_id: "doc-1",
          name: "admission_slip.txt",
          profile_candidates: [
            {
              field_key: "personal.legal_name",
              section: "personal",
              label: "Legal candidate name",
              value: "AARAV SHARMA",
              masked_value: "AARAV SHARMA",
              sensitive: false,
              source_location: "line 2",
              extraction_confidence: 0.95,
            },
          ],
        };
      }
      if (path === "/vault/profile/stage") {
        return { requires_confirmation: true, draft_id: "d1", draft_hash: "dh1", lease_id: "lease-1", approval_id: "ap-stage", description: "Save staged profile" };
      }
      if (path === "/vault/profile/commit") {
        return body.approval_id ? { committed: true, field_count: 1 } : { requires_confirmation: true, approval_id: "ap-commit", description: "Commit encrypted profile batch" };
      }
      if (path === "/vault/profile/reveal") {
        return body.approval_id ? { field_key: "identity.aadhaar_number", value: "1234 5678 9012" } : { requires_confirmation: true, approval_id: "ap-reveal", description: "Reveal Aadhaar temporarily" };
      }
      if (path === "/vault/profile/delete") {
        if (body.approval_id) {
          deleted = true;
          return { deleted: true };
        }
        return { requires_confirmation: true, approval_id: "ap-delete", description: "Delete stored Aadhaar record (T4)" };
      }
      if (path === "/vault/profile/audit") {
        return { events: [{ id: "ev1", created: "2026-11-29T10:00:00Z", action: "commit", field_keys: ["personal.legal_name"] }] };
      }
      if (path.includes("/approvals/")) return { status: "approved" };
      return {};
    });

    render(<VaultIntakePanel request={request} leaseId="lease-1" halted={false} />);

    // 5 section tabs are visible
    expect(await screen.findByRole("tab", { name: "1. Personal Information" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "2. Family Information" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "3. Educational Information" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "4. Identity Documents" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "5. Additional Information" })).toBeInTheDocument();
    expect(screen.getByText("AARAV MEHTA")).toBeInTheDocument();

    // Conflict badge surfaced under Section 3
    fireEvent.click(screen.getByRole("tab", { name: "3. Educational Information" }));
    expect(await screen.findByText(/Conflict flagged: alternate "East District"/i)).toBeInTheDocument();

    // Masked Aadhaar + timed Reveal under Section 4 + T4 delete approval
    fireEvent.click(screen.getByRole("tab", { name: "4. Identity Documents" }));
    expect(await screen.findByText("•••• •••• 9012")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reveal 10s" }));
    fireEvent.click(await screen.findByRole("button", { name: "Approve Personal Vault action" }));
    expect(await screen.findByLabelText("Revealed profile value")).toHaveTextContent("1234 5678 9012");
    fireEvent.click(screen.getByRole("button", { name: "Hide now" }));

    fireEvent.click(screen.getByRole("button", { name: "Delete · T4" }));
    fireEvent.click(await screen.findByRole("button", { name: "Approve Personal Vault action" }));
    await waitFor(() => expect(screen.queryByText("•••• •••• 9012")).toBeNull());

    // Document-assisted extraction & audit log
    fireEvent.click(screen.getByRole("button", { name: "Extract fields" }));
    expect(await screen.findByDisplayValue("AARAV SHARMA")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Stage & approve selected extracted fields" }));
    fireEvent.click(await screen.findByRole("button", { name: "Approve Personal Vault action" }));
    expect(await screen.findByText(/Saved 1 verified field\(s\) encrypted in Personal Vault/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "View encrypted profile audit" }));
    expect(await screen.findByText(/Encrypted Profile Audit History/i)).toBeInTheDocument();
    expect(requests.some(r => r.path === "/vault/profile/delete")).toBe(true);
  });
});

describe("Dedicated Form Filling Workspace & Dashboard", () => {
  it("navigates to FORM FILLING workspace with Live Form Filling and Personal Vault Intake sub-tabs", async () => {
    setSessionToken("test-token");
    class MockWS {
      readyState = 1;
      onopen: (() => void) | null = null;
      onmessage: ((e: { data: string }) => void) | null = null;
      close = vi.fn();
      send = vi.fn();
      constructor() {
        setTimeout(() => this.onopen?.(), 1);
      }
    }
    // @ts-expect-error mock WebSocket
    global.WebSocket = MockWS;

    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Form Filling" }));
    expect(await screen.findByLabelText("Dedicated Form Filling Workspace")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Live Form Filling" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Personal Vault Intake" })).toBeInTheDocument();
  });

  it("drives Progress Dashboard, /vault/live/map auto-mapping, missing save-to-vault, pause/resume, and guardian gate", async () => {
    let paused = false;
    const inspection = {
      url: "https://admissions.example/apply",
      heading: "University Entrance Portal",
      step_indicator: "Step 1 of 3",
      fields: [
        { field_id: "f0", label: "Candidate Full Name", type: "text", required: true, has_value: false, blocked_reason: "", declaration: false, options: [] },
        { field_id: "f1", label: "Aadhaar Number", type: "text", required: true, has_value: false, blocked_reason: "", declaration: false, options: [] },
        { field_id: "f2", label: "Parent Mobile", type: "tel", required: true, has_value: false, blocked_reason: "", declaration: false, options: [] },
      ],
      actions: [{ action_id: "sub1", label: "Submit Application", href: "" }],
      handoff_required: false,
      blocked_requests: 0,
    };

    const request = vi.fn(async (path: string, body: any = {}): Promise<any> => {
      if (path === "/vault/live/documents/list") return { documents: [], metadata: [] };
      if (path === "/vault/live/open") {
        return body.approval_id
          ? { ...inspection, session_id: "s1", session_access: "cap1" }
          : { requires_confirmation: true, approval_id: "ap-open", preview: { description: "Open University Portal" } };
      }
      if (path === "/vault/live/map") {
        return {
          inspection,
          mapping: {
            mappings: [
              { field_id: "f0", status: "auto_mapped", vault_field_key: "personal.legal_name", proposed_value: "AARAV MEHTA", masked_value: "AARAV MEHTA", sensitive: false, source: "manual_intake", reason: "Exact profile match" },
              { field_id: "f1", status: "needs_confirmation", vault_field_key: "identity.aadhaar_number", proposed_value: "", masked_value: "•••• •••• 9012", sensitive: true, source: "aadhaar", reason: "Sensitive Aadhaar requires confirmation" },
              { field_id: "f2", status: "missing", vault_field_key: "family.parent_mobile", proposed_value: "", masked_value: "", sensitive: true, source: "", reason: "Not found in vault" },
            ],
          },
          validation: { valid: true, errors: [], warnings: [{ field_id: "f1", message: "Aadhaar sharing requires explicit consent" }], consequential: true },
          dashboard: {
            application_name: "University Entrance Portal",
            workflow_step: "mapped",
            paused,
            total_fields: 3,
            auto_completed: 1,
            awaiting_confirmation: 1,
            missing_count: 1,
            consequential: true,
          },
        };
      }
      if (path === "/vault/live/pause") {
        paused = true;
        return { application_name: "University Entrance Portal", workflow_step: "paused", paused: true, total_fields: 3, auto_completed: 1, awaiting_confirmation: 1, missing_count: 1, consequential: true };
      }
      if (path === "/vault/live/resume") {
        paused = false;
        return { application_name: "University Entrance Portal", workflow_step: "mapped", paused: false, total_fields: 3, auto_completed: 1, awaiting_confirmation: 1, missing_count: 1, consequential: true };
      }
      if (path === "/vault/profile/stage") return { draft_id: "pd1", draft_hash: "ph1", lease_id: "lease-1" };
      if (path === "/vault/profile/commit") return body.approval_id ? { committed: true, field_count: 1 } : { requires_confirmation: true, approval_id: "ap-prof", preview: { description: "Save missing field to Personal Vault" } };
      if (path.includes("/approvals/")) return { status: "approved" };
      return { closed: true };
    });

    render(
      <LiveFormAssistant
        request={request}
        unlocked
        leaseId="lease-1"
        halted={false}
        command={{ request_id: "cmd-1", url: inspection.url, state: "ready" }}
      />
    );

    fireEvent.click(await screen.findByRole("button", { name: "Approve this real form action" }));
    expect(await screen.findByText(/APPLICATION: University Entrance Portal/i)).toBeInTheDocument();
    expect(screen.getByText(/Fields detected: 3/i)).toBeInTheDocument();
    expect(screen.getByText(/Automatically completed: 1/i)).toBeInTheDocument();

    // Auto-mapped name filled, sensitive Aadhaar kept blank & masked until explicit confirmation
    expect(screen.getByLabelText("Value for Candidate Full Name")).toHaveValue("AARAV MEHTA");
    expect(screen.getByLabelText("Value for Aadhaar Number")).toHaveValue("");
    expect(screen.getByText(/Vault recorded: •••• •••• 9012/i)).toBeInTheDocument();

    // Save missing field directly to Personal Vault
    fireEvent.change(screen.getByLabelText("Value for Parent Mobile"), { target: { value: "9000100022" } });
    fireEvent.click(screen.getByRole("button", { name: "Save to Personal Vault" }));
    fireEvent.click(await screen.findByRole("button", { name: "Approve this real form action" }));
    expect(await screen.findByText(/Saved new information to your encrypted Personal Vault/i)).toBeInTheDocument();

    // Pause / Resume & Review card
    fireEvent.click(screen.getByRole("button", { name: "Pause" }));
    expect(await screen.findByRole("button", { name: "Resume" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Resume" }));
    expect(await screen.findByRole("button", { name: "Pause" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Review" }));
    expect(await screen.findByLabelText("Final application review summary")).toBeInTheDocument();

    // Consequential final submission remains disabled until guardian checkbox is checked
    fireEvent.click(screen.getByRole("combobox", { name: "Actual page action" }));
    fireEvent.click(screen.getByRole("option", { name: "Submit Application" }));
    const submitBtn = screen.getByRole("button", { name: /Final submission/i });
    expect(submitBtn).toBeDisabled();
    fireEvent.click(screen.getByLabelText("Parent or guardian reviewed and approved final submission"));
    expect(submitBtn).not.toBeDisabled();
  });
});
