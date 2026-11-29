import { useCallback, useEffect, useRef, useState } from "react";
import { RefreshCw, Search } from "lucide-react";
import { getBaseUrl, getSessionToken } from "../api/client";
import { DocumentSearchPanel } from "./DocumentSearchPanel";
import {
  Banner,
  Button,
  Card,
  Checkbox,
  Chip,
  Input,
  Select,
  Textarea,
} from "./ui";
import { formatKolkataAbsolute, formatSentenceCaseTag } from "../utils/format";

interface MemoryRecord {
  id: string;
  content: string;
  category: string;
  expires_at: string | null;
  archived_at: string | null;
}

interface DocumentRecord {
  id: string;
  title: string;
  category: string;
  source_path: string;
  sha256: string;
  size_bytes: number;
  archived_at: string | null;
  indexed_at?: string | null;
  index_chunk_count?: number;
  index_character_count?: number;
  index_method?: string;
}

interface PendingChange {
  tool: string;
  args: Record<string, unknown>;
  taskId: string;
  approvalId: string;
  preview: Record<string, unknown>;
}

const categories = [
  "name",
  "language",
  "communication",
  "education",
  "project",
  "applications",
  "workflow",
  "preference",
  "instruction",
  "error",
  "general",
];

const DOCUMENT_CATEGORY_OPTIONS = [
  "education",
  "identity",
  "certificate",
  "application",
  "project",
  "other",
].map((value) => ({ value, label: formatSentenceCaseTag(value) }));

export function PersonalCenterPanel() {
  const [memories, setMemories] = useState<MemoryRecord[]>([]);
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [showArchived, setShowArchived] = useState(false);
  const [query, setQuery] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  const [pending, setPending] = useState<PendingChange | null>(null);
  const [content, setContent] = useState("");
  const [category, setCategory] = useState("preference");
  const [retention, setRetention] = useState("0");
  const [editing, setEditing] = useState<MemoryRecord | null>(null);
  const [documentPath, setDocumentPath] = useState("");
  const [documentTitle, setDocumentTitle] = useState("");
  const [documentCategory, setDocumentCategory] = useState("education");
  const [fileStates, setFileStates] = useState<Record<string, string>>({});

  const request = useCallback(async (path: string, body?: unknown, method = "POST") => {
    const response = await fetch(getBaseUrl() + path, {
      method: body === undefined ? "GET" : method,
      headers: {
        Authorization: `Bearer ${getSessionToken()}`,
        "Content-Type": "application/json",
      },
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    });
    const data = await response.json();
    if (!response.ok)
      throw new Error(
        typeof data.detail === "string" ? data.detail : `Request failed (${response.status})`
      );
    return data;
  }, []);

  const reload = useCallback(async () => {
    const data = await request(`/personal/center?include_archived=${showArchived}`);
    setMemories(data.memories);
    setDocuments(data.documents);
  }, [request, showArchived]);

  useEffect(() => {
    void reload().catch((err) => setError(String(err)));
    const interval = setInterval(() => void reload().catch((err) => setError(String(err))), 4000);
    return () => clearInterval(interval);
  }, [reload]);

  const guarded = async (action: () => Promise<void>) => {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  };

  const actionRequest = async (tool: string, args: Record<string, unknown>) => {
    if (pending)
      throw new Error("Approve or deny the current preview before preparing another change.");
    const taskId = crypto.randomUUID();
    const result = await request("/personal/actions", {
      tool_name: tool,
      arguments: args,
      task_id: taskId,
    });
    if (!result.success) throw new Error(result.error || "Change unavailable");
    if (result.requires_confirmation) {
      setPending({
        tool,
        args,
        taskId,
        approvalId: result.approval_id,
        preview: result.preview,
      });
      setNotice("Review the exact change below. Nothing has been saved yet.");
    } else {
      setNotice("Verified local change completed.");
      await reload();
    }
  };

  const decide = (approve: boolean) =>
    guarded(async () => {
      if (!pending) return;
      await request(`/approvals/${pending.approvalId}/decision`, {
        decision: approve ? "approve" : "deny",
      });
      if (approve) {
        if (pending.tool === "index_library_document")
          setNotice("Extracting the approved document locally…");
        const result = await request("/personal/actions", {
          tool_name: pending.tool,
          arguments: pending.args,
          task_id: pending.taskId,
          approval_id: pending.approvalId,
        });
        if (!result.success) {
          setPending(null);
          throw new Error(result.error || "The approved operation failed");
        }
        setNotice(
          pending.tool === "index_library_document"
            ? `Indexed ${result.output.characters} characters in ${result.output.chunks} searchable excerpts.`
            : "Verified local change completed."
        );
        if (["remember_memory", "update_memory"].includes(pending.tool)) {
          setContent("");
          setEditing(null);
          setRetention("0");
        }
        if (pending.tool === "register_library_document") {
          setDocumentPath("");
          setDocumentTitle("");
        }
      } else {
        setNotice("Denied. No change was made.");
      }
      setPending(null);
      await reload();
    });

  const saveMemory = (event: React.FormEvent) => {
    event.preventDefault();
    void guarded(async () => {
      const expiresAt =
        retention === "keep"
          ? editing?.expires_at ?? null
          : Number(retention)
          ? new Date(Date.now() + Number(retention) * 86400000).toISOString()
          : null;
      await actionRequest(editing ? "update_memory" : "remember_memory", {
        ...(editing ? { memory_id: editing.id } : {}),
        content,
        category,
        expires_at: expiresAt,
      });
    });
  };

  const importDocument = (event: React.FormEvent) => {
    event.preventDefault();
    void guarded(async () => {
      const fingerprint = await request("/personal/documents/inspect", {
        source_path: documentPath,
      });
      await actionRequest("register_library_document", {
        source_path: documentPath,
        title: documentTitle,
        category: documentCategory,
        expected_sha256: fingerprint.sha256,
      });
    });
  };

  const categoryOptions = [...new Set([...categories, category])].map((value) => ({
    value,
    label: formatSentenceCaseTag(value),
  }));

  const retentionOptions = [
    ...(editing ? [{ value: "keep", label: "Keep current expiry" }] : []),
    { value: "0", label: "Until I archive it" },
    { value: "1", label: "1 day" },
    { value: "7", label: "7 days" },
    { value: "30", label: "30 days" },
    { value: "90", label: "90 days" },
  ];

  const needle = query.toLowerCase();

  return (
    <section aria-label="Memory Center" className="h-full overflow-y-auto space-y-5 p-1">
      <div className="space-y-3">
        <div>
          <h2 className="font-display text-lg font-bold text-text">Memory Center</h2>
          <p className="text-sm text-text-2 leading-relaxed">
            Save only facts you choose. Recall uses up to five approved active facts. Expiry stops
            recall; expired and archived records remain locally for review. Passwords and private
            IDs belong in the separate Private Vault tab; they are never recalled here.
          </p>
        </div>

        <div className="flex flex-wrap gap-3 items-center">
          <div className="flex-1 min-w-[220px] max-w-md">
            <Input
              aria-label="Search saved information"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search memories and document titles"
              leadingIcon={<Search size={15} />}
            />
          </div>
          <Checkbox
            ariaLabel="Show archived records"
            checked={showArchived}
            onChange={setShowArchived}
            label="Show archived records"
          />
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={() => void guarded(reload)}
            className="gap-1.5"
          >
            <RefreshCw size={13} aria-hidden="true" />
            Refresh records
          </Button>
        </div>

        {notice && (
          <Banner tone="neutral" role="status">
            {notice}
          </Banner>
        )}
        {error && (
          <Banner tone="danger" role="alert">
            {error}
          </Banner>
        )}
      </div>

      {pending && (
        <section
          aria-label="Review personal change"
          className="rounded-[18px] border border-warning/45 bg-warning-soft p-4 space-y-3"
        >
          <h3 className="text-sm font-semibold text-text">Review this change</h3>
          <p className="text-sm text-text-2">
            {String(pending.preview.description || "Confirm this exact operation")}
          </p>
          <dl className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs break-words">
            {Object.entries(pending.preview)
              .filter(([key]) => key !== "description")
              .map(([key, value]) => (
                <div key={key} className="rounded-[10px] bg-surface-1 border border-line p-2.5">
                  <dt className="text-text-3">{formatSentenceCaseTag(key)}</dt>
                  <dd className="text-text font-medium mt-0.5">
                    {value === null ? "No expiry" : String(value)}
                  </dd>
                </div>
              ))}
          </dl>
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="primary" disabled={busy} onClick={() => void decide(true)}>
              Approve exact change
            </Button>
            <Button
              type="button"
              variant="secondary"
              disabled={busy}
              onClick={() => void decide(false)}
            >
              Deny change
            </Button>
          </div>
        </section>
      )}

      <Card as="section" aria-label="Profile and preferences" className="space-y-4">
        <h3 className="text-base font-semibold text-text">Profile and preferences</h3>
        <form onSubmit={saveMemory} className="space-y-3">
          <Textarea
            label="Memory content"
            aria-label="Memory content"
            disabled={!!pending}
            required
            maxLength={1000}
            rows={2}
            value={content}
            onChange={(e) => setContent(e.target.value)}
            helperText="Stored locally; never send passwords or identity documents here"
          />
          <div className="flex flex-wrap gap-3 items-end">
            <div className="min-w-[180px]">
              <Select
                label="Category"
                ariaLabel="Memory category"
                disabled={!!pending}
                value={category}
                onChange={setCategory}
                options={categoryOptions}
              />
            </div>
            <div className="min-w-[190px]">
              <Select
                label="Retention"
                ariaLabel="Memory retention"
                disabled={!!pending}
                value={retention}
                onChange={setRetention}
                options={retentionOptions}
              />
            </div>
            <Button type="submit" variant="primary" disabled={busy || !!pending}>
              {editing ? "Preview correction" : "Preview saved memory"}
            </Button>
            {editing && (
              <Button
                type="button"
                variant="secondary"
                onClick={() => {
                  setEditing(null);
                  setContent("");
                  setRetention("0");
                }}
              >
                Cancel editing
              </Button>
            )}
          </div>
        </form>

        <ul className="space-y-2">
          {memories
            .filter((item) => (item.content + " " + item.category).toLowerCase().includes(needle))
            .map((item) => (
              <li
                key={item.id}
                className="rounded-[14px] bg-surface-1 border border-line p-3.5 text-sm space-y-2"
              >
                <p className="text-text">{item.content}</p>
                <div className="flex flex-wrap items-center gap-2 text-xs text-text-3">
                  <Chip>{formatSentenceCaseTag(item.category)}</Chip>
                  <span>
                    {item.archived_at
                      ? "Archived · excluded from recall"
                      : item.expires_at && Date.parse(item.expires_at) <= Date.now()
                      ? "Expired · excluded from recall"
                      : item.expires_at
                      ? `Expires ${formatKolkataAbsolute(item.expires_at)}`
                      : "No expiry"}
                  </span>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    disabled={busy || !!pending}
                    onClick={() => {
                      setEditing(item);
                      setContent(item.content);
                      setCategory(item.category);
                      setRetention("keep");
                    }}
                  >
                    Edit memory
                  </Button>
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    disabled={busy || !!pending}
                    onClick={() =>
                      void guarded(() =>
                        actionRequest(item.archived_at ? "restore_memory" : "archive_memory", {
                          memory_id: item.id,
                        })
                      )
                    }
                  >
                    {item.archived_at ? "Restore memory" : "Archive memory"}
                  </Button>
                </div>
              </li>
            ))}
        </ul>

        {!memories.length && (
          <p className="text-sm text-text-3">
            No saved memories in this view. Add a preference above or include archived records.
          </p>
        )}
      </Card>

      <Card as="section" aria-label="Selected document library" className="space-y-4">
        <div className="space-y-1">
          <h3 className="text-base font-semibold text-text">Selected document library</h3>
          <p className="text-xs text-text-2 leading-relaxed">
            Catalog one chosen local PDF, image, text or DOCX file, up to 25 MiB. Cataloging stores
            a reference and hash. A separate approval can extract TXT, PDF text layers, or DOCX into
            local search. OCR is unavailable. No folder scan or upload occurs.
          </p>
        </div>

        <form onSubmit={importDocument} className="grid gap-3 md:grid-cols-2">
          <div className="md:col-span-2">
            <Input
              label="Absolute local file path"
              aria-label="Selected document path"
              disabled={!!pending}
              required
              value={documentPath}
              onChange={(e) => setDocumentPath(e.target.value)}
            />
          </div>
          <Input
            label="Title"
            aria-label="Document title"
            disabled={!!pending}
            required
            maxLength={150}
            value={documentTitle}
            onChange={(e) => setDocumentTitle(e.target.value)}
          />
          <Select
            label="Category"
            ariaLabel="Document category"
            disabled={!!pending}
            value={documentCategory}
            onChange={setDocumentCategory}
            options={DOCUMENT_CATEGORY_OPTIONS}
          />
          <div className="md:col-span-2">
            <Button type="submit" variant="primary" disabled={busy || !!pending}>
              Inspect and preview document
            </Button>
          </div>
        </form>

        <ul className="space-y-2.5">
          {documents
            .filter((item) => (item.title + " " + item.category).toLowerCase().includes(needle))
            .map((item) => (
              <li
                key={item.id}
                className="rounded-[14px] bg-surface-1 border border-line p-3.5 text-sm space-y-2 break-words"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold text-text">{item.title}</span>
                  <Chip>{formatSentenceCaseTag(item.category)}</Chip>
                </div>
                <p className="text-xs font-mono text-text-3">{item.source_path}</p>
                <p className="text-xs text-text-2">
                  {item.archived_at ? "Archived" : fileStates[item.id] || "Not checked this session"}{" "}
                  · {item.size_bytes} bytes
                </p>
                <p className="text-xs text-text-3">
                  {item.indexed_at
                    ? `Indexed snapshot: ${item.index_character_count} characters · ${item.index_chunk_count} excerpts · ${item.index_method}`
                    : "Text not indexed"}
                </p>
                <div className="flex flex-wrap gap-2">
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    disabled={busy || !!item.archived_at}
                    onClick={() =>
                      void guarded(async () => {
                        const result = await request(`/personal/documents/${item.id}/verify`);
                        setFileStates((prev) => ({ ...prev, [item.id]: result.status }));
                      })
                    }
                  >
                    Verify file
                  </Button>
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    disabled={
                      busy || !!pending || !!item.archived_at || !/\.(txt|pdf|docx)$/i.test(item.source_path)
                    }
                    onClick={() =>
                      void guarded(async () => {
                        const selected = await request("/personal/documents/inspect", {
                          source_path: item.source_path,
                        });
                        await actionRequest("index_library_document", {
                          document_id: item.id,
                          expected_sha256: selected.sha256,
                        });
                      })
                    }
                  >
                    {item.indexed_at ? "Preview text reindexing" : "Preview text indexing"}
                  </Button>
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    disabled={busy || !!pending}
                    onClick={() =>
                      void guarded(() =>
                        actionRequest(
                          item.archived_at
                            ? "restore_library_document"
                            : "archive_library_document",
                          { document_id: item.id }
                        )
                      )
                    }
                  >
                    {item.archived_at ? "Restore document record" : "Archive document record"}
                  </Button>
                </div>
              </li>
            ))}
        </ul>

        {!documents.length && (
          <p className="text-sm text-text-3">No selected documents in this view.</p>
        )}
      </Card>

      <DocumentSearchPanel />
    </section>
  );
}
