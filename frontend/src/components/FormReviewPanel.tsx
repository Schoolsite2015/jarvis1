import { useCallback, useEffect, useRef, useState } from "react";
import { getBaseUrl, getSessionToken } from "../api/client";
import { FormHandoffPanel } from "./FormHandoffPanel";
import { VaultPanel } from "./VaultPanel";

interface Field { field_id: string; label: string; type: string; required: boolean; blocked_reason: string; max_length: number; options: { value: string; label: string; disabled: boolean }[]; min: string; max: string }
interface Mapping { field_id: string; kind: "memory" | "document" | "manual"; quote: string; source_id: string; source_hash: string; displayLabel?: string }
interface Candidate { kind: "memory" | "document"; quote: string; source_id: string; source_hash: string; label: string }
interface Inspection { inspection_id: string; source_label: string; schema_hash: string; fields: Field[]; suggestions: Mapping[]; parent_review_id?: string; excluded_mappings?: { field_id: string; label: string; reason: string }[] }
interface Review { id: string; created_at: string; source_label: string; mappings: { field_id: string; label: string; value: string; source: { kind: string; label: string; quote: string; location?: string; source_hash?: string } }[]; unmapped_required: string[]; source_statuses?: { field_id: string; status: string }[]; form_status?: string; parent_review_id?: string | null; derived_reviews?: { id: string; created_at: string; mapping_count: number }[] }
interface ReviewSummary { id: string; source_label: string; mapping_count: number; created_at: string; parent_review_id?: string | null }
interface Change { field_id: string; label: string; change: "added" | "changed" | "removed"; before: Review["mappings"][number] | null; after: Review["mappings"][number] | null }
interface Pending { arguments: { inspection_id: string; mappings: Omit<Mapping, "displayLabel">[] }; task_id: string; approval_id: string; preview: { source: string; mappings: Review["mappings"]; unmapped_required: string[]; parent_review_id?: string | null; changes?: Change[] } }

export function FormReviewPanel({ halted = false }: { halted?: boolean }) {
  const [markup, setMarkup] = useState("");
  const [formIndex, setFormIndex] = useState("0");
  const [inspection, setInspection] = useState<Inspection | null>(null);
  const [mappings, setMappings] = useState<Record<string, Mapping>>({});
  const [query, setQuery] = useState("");
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [pending, setPending] = useState<Pending | null>(null);
  const [summaries, setSummaries] = useState<ReviewSummary[]>([]);
  const [review, setReview] = useState<Review | null>(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  const request = useCallback(async (path: string, body?: unknown) => {
    const response = await fetch(getBaseUrl() + path, {
      method: body === undefined ? "GET" : "POST", headers: { Authorization: `Bearer ${getSessionToken()}`, "Content-Type": "application/json" },
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : `Request failed (${response.status})`);
    return data;
  }, []);
  const reload = useCallback(async () => setSummaries(await request("/forms/reviews")), [request]);
  useEffect(() => { void reload().catch(err => setError(String(err))); }, [reload]);
  const guarded = async (action: () => Promise<void>) => {
    if (busyRef.current) return;
    busyRef.current = true; setBusy(true); setError(""); setNotice("");
    try { await action(); } catch (err) { setError(err instanceof Error ? err.message : String(err)); }
    finally { busyRef.current = false; setBusy(false); }
  };
  const inspect = (mode: "pasted" | "browser") => guarded(async () => {
    const result = await request("/forms/inspect", { mode, markup: mode === "pasted" ? markup : "", form_index: Number(formIndex) });
    if (mode === "pasted") setMarkup("");
    if (!result.success) throw new Error(result.error || "Form inspection unavailable");
    const data: Inspection = result.output;
    setInspection(data); setMappings(Object.fromEntries(data.suggestions.map(item => [item.field_id, item]))); setCandidates([]); setReview(null);
    setNotice(`Inspected ${data.fields.length} fields. Review ${data.suggestions.length} unambiguous saved-fact suggestions. Nothing is saved yet.`);
  });
  const revise = () => guarded(async () => {
    if (!review) return;
    const result = await request(`/forms/reviews/${review.id}/revise`, {});
    if (!result.success) throw new Error(result.error || "Saved review unavailable");
    const data: Inspection = result.output;
    setInspection(data); setMappings(Object.fromEntries(data.suggestions.map(item => [item.field_id, item]))); setCandidates([]); setMarkup("");
    setNotice("Revision loaded from a saved schema. Review retained values and choose sources again for excluded values. The original sheet is unchanged.");
  });
  const findSources = (event: React.FormEvent) => {
    event.preventDefault();
    void guarded(async () => {
      const result = await request("/forms/sources", { query });
      if (!result.success) throw new Error(result.error || "Source search unavailable");
      setCandidates(result.output.candidates);
      setNotice(result.output.candidates.length ? "Choose a source for each proposed value, then use an exact part of its text." : "No approved active facts or currently verified document excerpts matched.");
    });
  };
  const preview = () => guarded(async () => {
    if (!inspection) return;
    const chosen = Object.values(mappings).filter(item => item.quote.trim()).map(item => ({ field_id: item.field_id, kind: item.kind, quote: item.quote, source_id: item.source_id, source_hash: item.source_hash }));
    if (!chosen.length) throw new Error("Choose at least one non-sensitive proposed value.");
    const arguments_ = { inspection_id: inspection.inspection_id, mappings: chosen };
    const taskId = crypto.randomUUID();
    const result = await request("/forms/reviews", { ...arguments_, task_id: taskId });
    if (!result.success || !result.requires_confirmation) throw new Error(result.error || "Exact review approval unavailable");
    setPending({ arguments: arguments_, task_id: taskId, approval_id: result.approval_id, preview: result.preview });
    setNotice("Review the exact sheet below before saving it locally.");
  });
  const decide = (approve: boolean) => guarded(async () => {
    if (!pending) return;
    await request(`/approvals/${pending.approval_id}/decision`, { decision: approve ? "approve" : "deny" });
    if (approve) {
      const result = await request("/forms/reviews", { ...pending.arguments, task_id: pending.task_id, approval_id: pending.approval_id });
      setPending(null);
      if (!result.success || result.requires_confirmation) throw new Error(result.error || "Review could not be saved");
      setReview(result.output); await reload();
      if (pending.preview.parent_review_id) {
        setInspection(null); setMappings({}); setCandidates([]);
        setNotice("Revised sheet saved as a new version. The original sheet and source form are unchanged.");
      } else setNotice("Review saved locally. The source form is unchanged.");
    } else { setPending(null); setNotice("Denied. No review was saved."); }
  });
  const blank = (field: Field): Mapping => ({ field_id: field.field_id, kind: "manual", quote: "", source_id: "", source_hash: "" });
  const sourcesFor = (field: Field) => {
    const current = mappings[field.field_id];
    const options = [...candidates];
    if (current && current.kind !== "manual" && !options.some(item => item.source_id === current.source_id)) options.unshift({ ...current, kind: current.kind, label: current.displayLabel || "Suggested saved source" });
    return options;
  };
  const fieldClass = "w-full rounded border border-white/15 bg-black/30 px-3 py-2 text-sm";
  const buttonClass = "rounded border border-amber-300/30 px-3 py-2 text-xs text-amber-200 disabled:opacity-40";
  const reviewRows = (rows: Review["mappings"]) => <ul className="space-y-3">{rows.map(item => <li key={item.field_id} className="rounded bg-black/20 p-3 text-sm space-y-1 break-words">
    <p className="font-semibold">{item.label}: {item.value}</p>
    <p className="text-steelMuted">{item.source.label}{item.source.location ? ` · ${item.source.location}` : ""}</p>
    <p className="whitespace-pre-wrap">Source text: {item.source.quote}</p>
  </li>)}</ul>;
  return <section aria-label="Form review workspace" className="h-full overflow-y-auto space-y-4 p-1">
    <VaultPanel workflow halted={halted} />
    <header className="space-y-2"><h2 className="text-lg">Form Review</h2>
      <p className="text-sm text-steelMuted">The assistant above fills the actual website using reviewed private documents. The saved review sheets below are the separate legacy local-only workflow.</p>
      {notice && <p role="status" className="text-sm text-amber-200">{notice}</p>}{error && <p role="alert" className="text-sm text-red-300">{error}</p>}
    </header>
    <section aria-label="Inspect form schema" className="rounded border border-white/10 p-4 space-y-3">
      <h3 className="font-semibold">1. Inspect one form</h3>
      <label className="block text-sm">Form number (starting at 0)<input aria-label="Form index" type="number" min="0" max="9" value={formIndex} disabled={!!pending} onChange={e => setFormIndex(e.target.value)} className={fieldClass + " max-w-24"} /></label>
      <button type="button" disabled={busy || !!pending} onClick={() => void inspect("browser")} className={buttonClass}>Inspect current JARVIS browser form</button>
      <label className="block text-sm">Or paste form markup<textarea aria-label="Form markup" rows={3} maxLength={32000} value={markup} disabled={!!pending} onChange={e => setMarkup(e.target.value)} className={fieldClass} /></label>
      <p className="text-xs text-steelMuted">Markup is parsed locally as data and cleared after inspection. It is never rendered or executed. A pasted schema is a snapshot, not a live website check.</p>
      <button type="button" disabled={busy || !!pending || !markup.trim()} onClick={() => void inspect("pasted")} className={buttonClass}>Inspect pasted form</button>
    </section>
    {inspection && <section aria-label="Proposed field mappings" className="rounded border border-white/10 p-4 space-y-3">
      <h3 className="font-semibold">2. Review proposed values</h3><p className="text-sm text-steelMuted">{inspection.source_label} · Inspection expires after 5 minutes. Source checks confirm text and version, not the truth of personal claims.</p>
      {inspection.parent_review_id && <div className="space-y-2 text-sm text-amber-200"><p>Correcting {inspection.parent_review_id}. Saving creates a linked version using the historical schema; the current website is not inspected.</p>
        {inspection.excluded_mappings?.map(item => <p key={item.field_id}>{item.label}: {item.reason}</p>)}
        <button type="button" disabled={busy || !!pending} onClick={() => { setInspection(null); setMappings({}); setCandidates([]); setNotice("Revision cancelled. No new version was saved."); }} className={buttonClass}>Cancel revision</button>
      </div>}
      <form onSubmit={findSources} className="flex gap-3"><input aria-label="Find mapping sources" required maxLength={200} value={query} onChange={e => setQuery(e.target.value)} disabled={!!pending} className={fieldClass} placeholder="Search approved facts and indexed document text" /><button disabled={busy || !!pending} className={buttonClass}>Find sources</button></form>
      {inspection.fields.map(field => <div key={field.field_id} className="rounded bg-black/20 p-3 space-y-2 text-sm">
        <p className="font-semibold">{field.label}{field.required ? " · Required" : ""} <span className="text-steelMuted">({field.type})</span></p>
        {field.blocked_reason ? <p className="text-amber-200">{field.blocked_reason}</p> : <>
          <label className="block">Source for {field.label}<select aria-label={`Source for ${field.label}`} disabled={!!pending} value={mappings[field.field_id]?.kind === "manual" ? "manual" : mappings[field.field_id]?.source_id || "manual"} onChange={event => {
            const source = sourcesFor(field).find(item => item.source_id === event.target.value);
            setMappings(previous => ({ ...previous, [field.field_id]: source ? { field_id: field.field_id, kind: source.kind, source_id: source.source_id, source_hash: source.source_hash, quote: source.kind === "memory" && source.quote.length <= field.max_length ? source.quote : "", displayLabel: source.label } : blank(field) }));
          }} className={fieldClass}><option value="manual">User-entered value (no source verification)</option>{sourcesFor(field).map(source => <option key={source.source_id} value={source.source_id}>{source.label}</option>)}</select></label>
          <label className="block">Proposed value for {field.label}<input aria-label={`Proposed value for ${field.label}`} disabled={!!pending} maxLength={field.max_length} value={mappings[field.field_id]?.quote || ""} onChange={e => setMappings(previous => ({ ...previous, [field.field_id]: { ...(previous[field.field_id] || blank(field)), quote: e.target.value } }))} className={fieldClass} /></label>
          {mappings[field.field_id]?.kind !== "manual" && mappings[field.field_id] && <p className="text-xs text-steelMuted">Use an exact part of the selected source text. {sourcesFor(field).find(item => item.source_id === mappings[field.field_id].source_id)?.quote}</p>}
          {field.type === "select" && <p className="text-xs text-steelMuted">Allowed options: {field.options.filter(option => !option.disabled).map(option => option.label).join(", ")}</p>}
          {(field.type === "number" || field.type === "date") && <p className="text-xs text-steelMuted">{field.type === "date" ? "Use YYYY-MM-DD." : "Use a plain number."} Bounds: {field.min || "none"} to {field.max || "none"}.</p>}
        </>}
      </div>)}
      <button type="button" disabled={busy || !!pending} onClick={() => void preview()} className={buttonClass}>Preview local review sheet</button>
    </section>}
    {pending && <section aria-label="Approve local form review" className="rounded border border-amber-300/50 p-4 space-y-3">
      <h3 className="font-semibold">3. Approve the exact local sheet</h3><p className="text-sm">{pending.preview.source} · Saving this sheet does not fill or submit the source form.</p>
      {pending.preview.parent_review_id && <section aria-label="Revision changes" className="space-y-2 text-sm"><p>New version of {pending.preview.parent_review_id}. Original retained.</p>
        {pending.preview.changes?.map(change => <div key={change.field_id} className="rounded bg-black/20 p-3 break-words"><p className="font-semibold">{change.label}: {change.change}</p>
          <p>Before: {change.before ? `${change.before.value} · ${change.before.source.label} · Source text: ${change.before.source.quote}` : "Unmapped"}</p>
          {change.before?.source.source_hash && <p className="text-xs text-steelMuted">Previous source version: {change.before.source.source_hash.slice(0, 12)}</p>}
          <p>After: {change.after ? `${change.after.value} · ${change.after.source.label} · Source text: ${change.after.source.quote}` : "Unmapped"}</p>
          {change.after?.source.source_hash && <p className="text-xs text-steelMuted">Selected source version: {change.after.source.source_hash.slice(0, 12)}</p>}
        </div>)}
      </section>}
      {reviewRows(pending.preview.mappings)}{pending.preview.unmapped_required.length > 0 && <p className="text-sm text-amber-200">Required fields still unmapped: {pending.preview.unmapped_required.join(", ")}</p>}
      <button type="button" disabled={busy} onClick={() => void decide(true)} className={buttonClass}>Approve local review</button>{" "}<button type="button" disabled={busy} onClick={() => void decide(false)} className={buttonClass}>Deny review</button>
    </section>}
    <section aria-label="Saved form reviews" className="rounded border border-white/10 p-4 space-y-3">
      <h3 className="font-semibold">Saved review sheets</h3><button type="button" disabled={busy} onClick={() => void guarded(reload)} className={buttonClass}>Refresh saved reviews</button>
      {!summaries.length && <p className="text-sm text-steelMuted">No saved form reviews.</p>}
      <ul className="space-y-2">{summaries.map(item => <li key={item.id}><button type="button" disabled={busy} onClick={() => void guarded(async () => setReview(await request(`/forms/reviews/${item.id}`)))} className={buttonClass}>Open review {item.id}</button><span className="ml-3 text-xs text-steelMuted">{item.mapping_count} values · {new Date(item.created_at).toLocaleString()}{item.parent_review_id ? ` · Revision of ${item.parent_review_id}` : ""}</span></li>)}</ul>
      {review && <section aria-label="Saved review detail" className="space-y-3"><p className="font-semibold">{review.source_label}</p>{reviewRows(review.mappings)}
        {review.unmapped_required.length > 0 && <p className="text-sm text-amber-200">Required fields still unmapped: {review.unmapped_required.join(", ")}</p>}
        <p className="text-xs text-steelMuted">Saved schema snapshot. Recheck sources before future use.</p>
        <div className="flex flex-wrap gap-2">
          <button type="button" disabled={busy || !!pending} onClick={() => void revise()} className={buttonClass}>Revise this sheet</button>
          {review.parent_review_id && <button type="button" disabled={busy} onClick={() => void guarded(async () => setReview(await request(`/forms/reviews/${review.parent_review_id}`)))} className={buttonClass}>Open original {review.parent_review_id}</button>}
          {review.derived_reviews?.map(child => <button type="button" key={child.id} disabled={busy} onClick={() => void guarded(async () => setReview(await request(`/forms/reviews/${child.id}`)))} className={buttonClass}>Open derived version {child.id}</button>)}
        </div>
        <button type="button" disabled={busy} onClick={() => void guarded(async () => setReview(await request(`/forms/reviews/${review.id}?verify=true`)))} className={buttonClass}>Recheck saved sources</button>
        {review.source_statuses?.map(status => <p className="text-sm" key={status.field_id}>{review.mappings.find(item => item.field_id === status.field_id)?.label}: {status.status}</p>)}
        <FormHandoffPanel key={review.id} reviewId={review.id} disabled={busy || !!pending} />
      </section>}
    </section>
  </section>;
}
