import { useCallback, useEffect, useRef, useState } from "react";
import { getBaseUrl, getSessionToken } from "../api/client";

interface Row { field_id: string; label: string; value: string; source: { label: string; quote: string } }
interface Plan { handoff_id: string; plan_hash: string; target_url: string; scope: string; mappings: Row[]; excluded: { label: string; reason: string }[] }
interface Selection { handoff_id: string; plan_hash: string; field_ids: string[] }
interface Pending { args: Selection; approval_id: string; preview: { target_url: string; description: string; mappings: Row[]; unmapped_required: string[] } }
interface Result { id: string; status: string; target_url?: string; mappings?: Row[]; error?: string; verified_fields?: string[] }
interface Record { id: string; review_id: string; status: string; snapshot_saved?: boolean; result?: Result | null; live_status?: string }

export function FormHandoffPanel({ reviewId, disabled = false }: { reviewId: string; disabled?: boolean }) {
  const [formIndex, setFormIndex] = useState("0");
  const [plan, setPlan] = useState<Plan | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [pending, setPending] = useState<Pending | null>(null);
  const [history, setHistory] = useState<Record[]>([]);
  const [record, setRecord] = useState<Record | null>(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  const request = useCallback(async (path: string, body?: unknown) => {
    const response = await fetch(getBaseUrl() + path, { method: body === undefined ? "GET" : "POST",
      headers: { Authorization: `Bearer ${getSessionToken()}`, "Content-Type": "application/json" },
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : `Request failed (${response.status})`);
    return data;
  }, []);
  const reload = useCallback(async () => {
    const rows = await request("/forms/handoffs");
    if (!Array.isArray(rows)) throw new Error("Handoff history unavailable");
    setHistory(rows);
  }, [request]);
  useEffect(() => { void reload().catch(err => setError(String(err))); }, [reload]);
  const guarded = async (work: () => Promise<void>) => {
    if (busyRef.current || disabled) return;
    busyRef.current = true; setBusy(true); setNotice(""); setError("");
    try { await work(); } catch (err) { setError(err instanceof Error ? err.message : String(err)); }
    finally { busyRef.current = false; setBusy(false); }
  };
  const prepare = () => guarded(async () => {
    const result = await request("/forms/handoffs/prepare", { review_id: reviewId, form_index: Number(formIndex) });
    if (!result.success) throw new Error(result.error || "Local target unavailable");
    const data: Plan = result.output;
    setPlan(data); setSelected(data.mappings.map(row => row.field_id)); setRecord(null);
    setNotice("Prepared exact field matches. No sandbox or field writes yet. Choose values and preview the local handoff.");
  });
  const preview = () => guarded(async () => {
    if (!plan) return;
    const args = { handoff_id: plan.handoff_id, plan_hash: plan.plan_hash, field_ids: selected };
    const result = await request("/forms/handoffs/apply", args);
    if (!result.success || !result.requires_confirmation) throw new Error(result.error || "Exact handoff approval unavailable");
    setPending({ args, approval_id: result.approval_id, preview: result.preview });
  });
  const decide = (approve: boolean) => guarded(async () => {
    if (!pending) return;
    await request(`/approvals/${pending.approval_id}/decision`, { decision: approve ? "approve" : "deny" });
    if (!approve) { setPending(null); setNotice("Denied. No sandbox created or fields written."); return; }
    const result = await request("/forms/handoffs/apply", { ...pending.args, approval_id: pending.approval_id });
    setPending(null);
    if (!result.success || result.requires_confirmation) throw new Error(result.error || "Sandbox handoff unavailable");
    const output: Result = result.output;
    setRecord({ id: output.id, review_id: reviewId, status: output.status, result: output });
    setPlan(null); await reload();
    if (output.status !== "verified_in_sandbox") throw new Error(output.error || "Sandbox handoff did not complete; inspect history before preparing another plan.");
    setNotice("Selected fields verified in a separate local sandbox. The source tab stays unchanged; network and submission remain blocked.");
  });
  const stop = async () => {
    try {
      const result = await request("/forms/handoffs/stop", {});
      if (result.status !== "stopped") throw new Error("Stop unconfirmed");
      setNotice("Sandbox stopped and closed. Source tab stays open.");
    }
    catch { setError("Could not confirm sandbox stop. Use the global kill switch."); }
  };
  const button = "rounded border border-amber-300/30 px-3 py-2 text-xs text-amber-200 disabled:opacity-40";
  return <section aria-label="Local sandbox handoff" className="rounded border border-white/15 p-3 space-y-3">
    <h4 className="font-semibold">Local sandbox handoff</h4>
    <p className="text-xs text-steelMuted">Match this saved sheet to one current JARVIS browser form at http://127.0.0.1 on a local port. After exact approval, a separate static page receives the selected values. JavaScript is disabled and browser network, uploads and submission are blocked. The source tab stays open. Live portals and private fields require manual handling.</p>
    {notice && <p role="status" className="text-sm text-amber-200">{notice}</p>}{error && <p role="alert" className="text-sm text-red-300">{error}</p>}
    <label className="block text-xs">Target form number<input aria-label="Handoff form index" type="number" min="0" max="9" value={formIndex} disabled={busy || !!pending || disabled} onChange={e => setFormIndex(e.target.value)} className="ml-2 w-20 rounded bg-black/30 p-2" /></label>
    <button type="button" disabled={busy || !!pending || disabled} onClick={() => void prepare()} className={button}>Match current local target</button>{" "}
    <button type="button" onClick={() => void stop()} className={button}>Stop sandbox handoff</button>
    {plan && <section aria-label="Sandbox field selection" className="space-y-2 text-sm">
      <p className="break-all">Target: {plan.target_url}</p>
      {plan.mappings.map(row => <label key={row.field_id} className="block break-words"><input type="checkbox" aria-label={`Handoff ${row.label}`} checked={selected.includes(row.field_id)} disabled={busy || !!pending || disabled} onChange={e => setSelected(current => e.target.checked ? [...current, row.field_id] : current.filter(id => id !== row.field_id))} /> {row.label}: {row.value}<span className="ml-2 text-xs text-steelMuted">{row.source.label} · {row.source.quote}</span></label>)}
      {plan.excluded.map((row, index) => <p className="text-amber-200" key={index}>{row.label}: {row.reason}</p>)}
      <button type="button" disabled={busy || !!pending || disabled || !selected.length} onClick={() => void preview()} className={button}>Preview sandbox handoff</button>
    </section>}
    {pending && <section aria-label="Approve sandbox handoff" className="rounded border border-amber-300/50 p-3 space-y-2 text-sm">
      <h5 className="font-semibold">Approve exact sandbox values</h5><p className="break-all">{pending.preview.target_url}</p><p>{pending.preview.description}</p>
      {pending.preview.mappings.map(row => <div key={row.field_id} className="break-words"><p>{row.label}: {row.value}</p><p className="text-xs text-steelMuted">{row.source.label} · Source text: {row.source.quote}</p></div>)}
      {!!pending.preview.unmapped_required.length && <p className="text-amber-200">Required fields still unmapped: {pending.preview.unmapped_required.join(", ")}</p>}
      <button type="button" disabled={busy || disabled} onClick={() => void decide(true)} className={button}>Approve sandbox handoff</button>{" "}
      <button type="button" disabled={busy || disabled} onClick={() => void decide(false)} className={button}>Deny sandbox handoff</button>
    </section>}
    <section aria-label="Sandbox handoff history" className="space-y-2 text-sm">
      <p className="font-semibold">Recent handoffs</p><button type="button" disabled={busy || disabled} onClick={() => void guarded(reload)} className={button}>Refresh handoff history</button>
      {history.filter(item => item.review_id === reviewId).map(item => <div key={item.id}><button type="button" disabled={busy || disabled} onClick={() => void guarded(async () => setRecord(await request(`/forms/handoffs/${item.id}`)))} className={button}>Open handoff {item.id}</button><span className="ml-2">{item.status}</span></div>)}
      {record && <section aria-label="Sandbox handoff result" className="space-y-2"><p>{record.status} · {record.result?.verified_fields?.length || 0} fields verified</p>
        {record.result?.mappings?.map(row => <p className="break-words" key={row.field_id}>{row.label}: {row.value}</p>)}
        <p className="text-xs text-steelMuted">Saved results are historical. Restart closes the sandbox; it is never reopened automatically.</p>
        <button type="button" disabled={busy || disabled} onClick={() => void guarded(async () => setRecord(await request(`/forms/handoffs/${record.id}?verify=true`)))} className={button}>Recheck sandbox values</button>
        {record.live_status && <p>Live sandbox: {record.live_status}</p>}
      </section>}
    </section>
  </section>;
}
