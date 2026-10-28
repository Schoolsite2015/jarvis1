import { useCallback, useEffect, useRef, useState } from "react";
import { getBaseUrl, getSessionToken } from "../api/client";
import { DocumentSearchPanel } from "./DocumentSearchPanel";

interface MemoryRecord {
  id: string; content: string; category: string; expires_at: string | null; archived_at: string | null;
}
interface DocumentRecord {
  id: string; title: string; category: string; source_path: string; sha256: string; size_bytes: number; archived_at: string | null;
  indexed_at?: string | null; index_chunk_count?: number; index_character_count?: number; index_method?: string;
}
interface PendingChange {
  tool: string; args: Record<string, unknown>; taskId: string; approvalId: string; preview: Record<string, unknown>;
}
const categories = ["name", "language", "communication", "education", "project", "applications", "workflow", "preference", "instruction", "error", "general"];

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
      headers: { Authorization: `Bearer ${getSessionToken()}`, "Content-Type": "application/json" },
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : `Request failed (${response.status})`);
    return data;
  }, []);
  const reload = useCallback(async () => {
    const data = await request(`/personal/center?include_archived=${showArchived}`);
    setMemories(data.memories); setDocuments(data.documents);
  }, [request, showArchived]);
  useEffect(() => {
    void reload().catch(err => setError(String(err)));
    const interval = setInterval(() => void reload().catch(err => setError(String(err))), 4000);
    return () => clearInterval(interval);
  }, [reload]);

  const guarded = async (action: () => Promise<void>) => {
    if (busyRef.current) return;
    busyRef.current = true; setBusy(true); setError(""); setNotice("");
    try { await action(); }
    catch (err) { setError(err instanceof Error ? err.message : String(err)); }
    finally { busyRef.current = false; setBusy(false); }
  };
  const actionRequest = async (tool: string, args: Record<string, unknown>) => {
    if (pending) throw new Error("Approve or deny the current preview before preparing another change.");
    const taskId = crypto.randomUUID();
    const result = await request("/personal/actions", { tool_name: tool, arguments: args, task_id: taskId });
    if (!result.success) throw new Error(result.error || "Change unavailable");
    if (result.requires_confirmation) {
      setPending({ tool, args, taskId, approvalId: result.approval_id, preview: result.preview });
      setNotice("Review the exact change below. Nothing has been saved yet.");
    } else { setNotice("Verified local change completed."); await reload(); }
  };
  const decide = (approve: boolean) => guarded(async () => {
    if (!pending) return;
    await request(`/approvals/${pending.approvalId}/decision`, { decision: approve ? "approve" : "deny" });
    if (approve) {
      if (pending.tool === "index_library_document") setNotice("Extracting the approved document locally…");
      const result = await request("/personal/actions", {
        tool_name: pending.tool, arguments: pending.args, task_id: pending.taskId, approval_id: pending.approvalId,
      });
      if (!result.success) { setPending(null); throw new Error(result.error || "The approved operation failed"); }
      setNotice(pending.tool === "index_library_document"
        ? `Indexed ${result.output.characters} characters in ${result.output.chunks} searchable excerpts.` : "Verified local change completed.");
      if (["remember_memory", "update_memory"].includes(pending.tool)) {
        setContent(""); setEditing(null); setRetention("0");
      }
      if (pending.tool === "register_library_document") { setDocumentPath(""); setDocumentTitle(""); }
    } else setNotice("Denied. No change was made.");
    setPending(null); await reload();
  });
  const saveMemory = (event: React.FormEvent) => {
    event.preventDefault();
    void guarded(async () => {
      const expiresAt = retention === "keep" ? editing?.expires_at ?? null
        : Number(retention) ? new Date(Date.now() + Number(retention) * 86400000).toISOString() : null;
      await actionRequest(editing ? "update_memory" : "remember_memory", {
        ...(editing ? { memory_id: editing.id } : {}), content, category, expires_at: expiresAt,
      });
    });
  };
  const importDocument = (event: React.FormEvent) => {
    event.preventDefault();
    void guarded(async () => {
      const fingerprint = await request("/personal/documents/inspect", { source_path: documentPath });
      await actionRequest("register_library_document", { source_path: documentPath, title: documentTitle,
        category: documentCategory, expected_sha256: fingerprint.sha256 });
    });
  };
  const fieldClass = "w-full rounded border border-white/15 bg-black/30 px-3 py-2 text-sm";
  const buttonClass = "rounded border border-amber-300/30 px-3 py-2 text-xs text-amber-200 disabled:opacity-40";
  const needle = query.toLowerCase();
  return <section aria-label="Memory Center" className="h-full overflow-y-auto space-y-4 p-1">
    <header className="space-y-2">
      <h2 className="text-lg text-hudText">Memory Center</h2>
      <p className="text-sm text-steelMuted">Save only facts you choose. Recall uses up to five approved active facts. Expiry stops recall; expired and archived records remain locally for review. Passwords and private IDs belong in the separate Private Vault tab; they are never recalled here.</p>
      <div className="flex flex-wrap gap-3 items-center">
        <input aria-label="Search saved information" value={query} onChange={e => setQuery(e.target.value)} placeholder="Search memories and document titles" className={fieldClass + " max-w-md"} />
        <label className="text-sm"><input type="checkbox" checked={showArchived} onChange={e => setShowArchived(e.target.checked)} /> Show archived records</label>
        <button type="button" onClick={() => void guarded(reload)} className={buttonClass}>Refresh records</button>
      </div>
      {notice && <p role="status" className="text-sm text-amber-200">{notice}</p>}
      {error && <p role="alert" className="text-sm text-red-300">{error}</p>}
    </header>
    {pending && <section aria-label="Review personal change" className="rounded border border-amber-300/50 bg-amber-200/5 p-4 space-y-3">
      <h3 className="font-semibold">Review this change</h3>
      <p className="text-sm">{String(pending.preview.description || "Confirm this exact operation")}</p>
      <dl className="space-y-2 text-sm break-words">{Object.entries(pending.preview).filter(([key]) => key !== "description").map(([key, value]) =>
        <div key={key}><dt className="text-steelMuted">{key.replace(/_/g, " ")}</dt><dd>{value === null ? "No expiry" : String(value)}</dd></div>)}</dl>
      <div className="flex gap-3"><button type="button" disabled={busy} onClick={() => void decide(true)} className={buttonClass}>Approve exact change</button>
        <button type="button" disabled={busy} onClick={() => void decide(false)} className={buttonClass}>Deny change</button></div>
    </section>}
    <section aria-label="Profile and preferences" className="rounded border border-white/10 p-4 space-y-3">
      <h3 className="font-semibold">Profile and preferences</h3>
      <form onSubmit={saveMemory} className="space-y-3">
        <label className="block text-sm">Memory content<textarea aria-label="Memory content" disabled={!!pending} required maxLength={1000} rows={2} value={content} onChange={e => setContent(e.target.value)} className={fieldClass} /></label>
        <div className="flex gap-3 flex-wrap">
          <label className="text-sm">Category<select aria-label="Memory category" disabled={!!pending} value={category} onChange={e => setCategory(e.target.value)} className={fieldClass}>{[...new Set([...categories, category])].map(value => <option key={value}>{value}</option>)}</select></label>
          <label className="text-sm">Retention<select aria-label="Memory retention" disabled={!!pending} value={retention} onChange={e => setRetention(e.target.value)} className={fieldClass}>
            {editing && <option value="keep">Keep current expiry</option>}<option value="0">Until I archive it</option><option value="1">1 day</option><option value="7">7 days</option><option value="30">30 days</option><option value="90">90 days</option>
          </select></label>
          <button disabled={busy || !!pending} className={buttonClass}>{editing ? "Preview correction" : "Preview saved memory"}</button>
          {editing && <button type="button" onClick={() => { setEditing(null); setContent(""); setRetention("0"); }} className={buttonClass}>Cancel editing</button>}
        </div>
      </form>
      <ul className="space-y-2">{memories.filter(item => (item.content + " " + item.category).toLowerCase().includes(needle)).map(item => <li key={item.id} className="rounded bg-black/20 p-3 text-sm space-y-2">
        <p>{item.content}</p><p className="text-steelMuted">{item.category} · {item.archived_at ? "Archived; excluded from recall" : item.expires_at && Date.parse(item.expires_at) <= Date.now() ? "Expired; excluded from recall" : item.expires_at ? `Expires ${new Date(item.expires_at).toLocaleString()}` : "No expiry"}</p>
        <div className="flex gap-2"><button type="button" disabled={busy || !!pending} onClick={() => { setEditing(item); setContent(item.content); setCategory(item.category); setRetention("keep"); }} className={buttonClass}>Edit memory</button>
          <button type="button" disabled={busy || !!pending} onClick={() => void guarded(() => actionRequest(item.archived_at ? "restore_memory" : "archive_memory", { memory_id: item.id }))} className={buttonClass}>{item.archived_at ? "Restore memory" : "Archive memory"}</button></div>
      </li>)}</ul>
      {!memories.length && <p className="text-sm text-steelMuted">No saved memories in this view.</p>}
    </section>
    <section aria-label="Selected document library" className="rounded border border-white/10 p-4 space-y-3">
      <h3 className="font-semibold">Selected document library</h3>
      <p className="text-sm text-steelMuted">Catalog one chosen local PDF, image, text or DOCX file, up to 25 MiB. Cataloging stores a reference and hash. A separate approval can extract TXT, PDF text layers, or DOCX into local search. OCR is unavailable. No folder scan or upload occurs.</p>
      <form onSubmit={importDocument} className="grid gap-3 md:grid-cols-2">
        <label className="text-sm md:col-span-2">Absolute local file path<input aria-label="Selected document path" disabled={!!pending} required value={documentPath} onChange={e => setDocumentPath(e.target.value)} className={fieldClass} /></label>
        <label className="text-sm">Title<input aria-label="Document title" disabled={!!pending} required maxLength={150} value={documentTitle} onChange={e => setDocumentTitle(e.target.value)} className={fieldClass} /></label>
        <label className="text-sm">Category<select aria-label="Document category" disabled={!!pending} value={documentCategory} onChange={e => setDocumentCategory(e.target.value)} className={fieldClass}>{["education", "identity", "certificate", "application", "project", "other"].map(value => <option key={value}>{value}</option>)}</select></label>
        <button disabled={busy || !!pending} className={buttonClass}>Inspect and preview document</button>
      </form>
      <ul className="space-y-2">{documents.filter(item => (item.title + " " + item.category).toLowerCase().includes(needle)).map(item => <li key={item.id} className="rounded bg-black/20 p-3 text-sm space-y-2 break-words">
        <p>{item.title} · {item.category}</p><p className="text-steelMuted">{item.source_path}</p><p>{item.archived_at ? "Archived" : fileStates[item.id] || "Not checked this session"} · {item.size_bytes} bytes</p>
        <p className="text-steelMuted">{item.indexed_at ? `Indexed snapshot: ${item.index_character_count} characters · ${item.index_chunk_count} excerpts · ${item.index_method}` : "Text not indexed"}</p>
        <div className="flex flex-wrap gap-2"><button type="button" disabled={busy || !!item.archived_at} onClick={() => void guarded(async () => {
          const result = await request(`/personal/documents/${item.id}/verify`); setFileStates(prev => ({ ...prev, [item.id]: result.status }));
        })} className={buttonClass}>Verify file</button>
          <button type="button" disabled={busy || !!pending || !!item.archived_at || !/\.(txt|pdf|docx)$/i.test(item.source_path)} onClick={() => void guarded(async () => {
            const selected = await request("/personal/documents/inspect", { source_path: item.source_path });
            await actionRequest("index_library_document", { document_id: item.id, expected_sha256: selected.sha256 });
          })} className={buttonClass}>{item.indexed_at ? "Preview text reindexing" : "Preview text indexing"}</button>
          <button type="button" disabled={busy || !!pending} onClick={() => void guarded(() => actionRequest(item.archived_at ? "restore_library_document" : "archive_library_document", { document_id: item.id }))} className={buttonClass}>{item.archived_at ? "Restore document record" : "Archive document record"}</button></div>
      </li>)}</ul>
      {!documents.length && <p className="text-sm text-steelMuted">No selected documents in this view.</p>}
    </section>
    <DocumentSearchPanel />
  </section>;
}
