import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DocumentSearchPanel } from "./components/DocumentSearchPanel";
import { PersonalCenterPanel } from "./components/PersonalCenterPanel";

const reply = (data: unknown) => Promise.resolve({ ok: true, json: async () => data } as Response);
const selected = { id: "doc-fixture", title: "Study notes", category: "project", source_path: "C:\\notes.txt", sha256: "a".repeat(64), size_bytes: 31, archived_at: null };

describe("Approved document text", () => {
  afterEach(() => vi.restoreAllMocks());

  it("requires separate exact approval before extracting text", async () => {
    let indexed = false;
    const actions: any[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation((url, init) => {
      if (String(url).includes("/personal/center")) return reply({ memories: [], documents: [selected] });
      if (String(url).includes("/documents/inspect")) return reply({ sha256: selected.sha256 });
      if (String(url).includes("/approvals/")) return reply({ status: "approved" });
      const body = JSON.parse(String(init?.body)); actions.push(body);
      if (body.approval_id) { indexed = true; return reply({ success: true, output: { characters: 31, chunks: 1 } }); }
      return reply({ success: true, requires_confirmation: true, approval_id: "approval-fixture", preview: { description: "Extract this exact document", sha256: selected.sha256, privacy: "Ordinary local SQLite" } });
    });
    render(<PersonalCenterPanel />);
    fireEvent.click(await screen.findByRole("button", { name: "Preview text indexing" }));
    await screen.findByText("Extract this exact document");
    expect(indexed).toBe(false);
    expect(actions[0].tool_name).toBe("index_library_document");
    expect(actions[0].arguments.expected_sha256).toBe(selected.sha256);
    fireEvent.click(screen.getByRole("button", { name: "Approve exact change" }));
    await screen.findByText("Indexed 31 characters in 1 searchable excerpts.");
    expect(indexed).toBe(true);
    expect(actions[0].task_id).toBe(actions[1].task_id);
  });

  it("renders cited untrusted excerpts as plain text and reports excluded sources", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(await reply({ success: true, output: {
      results: [{ document_id: selected.id, title: selected.title, source_path: selected.source_path, source_sha256: selected.sha256,
        indexed_at: "2026-10-26T10:00:00+00:00", location: "Page 2", excerpt: "Astronomy <script>do not execute</script>" }],
      excluded_sources: [{ document_id: "doc-changed", status: "changed" }],
    } }));
    const { container } = render(<DocumentSearchPanel />);
    fireEvent.change(screen.getByLabelText("Document text query"), { target: { value: "Astronomy" } });
    fireEvent.click(screen.getByRole("button", { name: "Search indexed text" }));
    await screen.findByText("Study notes · Page 2");
    expect(screen.getByText("Astronomy <script>do not execute</script>")).toBeInTheDocument();
    expect(container.querySelector("script")).toBeNull();
    expect(screen.getByRole("status")).toHaveTextContent("doc-changed (changed)");
  });

  it("reports failure without presenting an empty result as a successful search", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(await reply({ success: false, error: "Emergency stop is active" }));
    render(<DocumentSearchPanel />);
    fireEvent.change(screen.getByLabelText("Document text query"), { target: { value: "Astronomy" } });
    fireEvent.click(screen.getByRole("button", { name: "Search indexed text" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Emergency stop");
    expect(screen.queryByText("No matching text in the currently verified index.")).toBeNull();
  });

  it("keeps image extraction unavailable", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(await reply({ memories: [], documents: [{ ...selected, source_path: "C:\\image.png" }] }));
    render(<PersonalCenterPanel />);
    await waitFor(() => expect(screen.getByRole("button", { name: "Preview text indexing" })).toBeDisabled());
    expect(screen.getByText(/OCR is unavailable\./)).toBeInTheDocument();
  });
});
