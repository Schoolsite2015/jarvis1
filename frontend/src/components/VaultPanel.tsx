import { useCallback, useEffect, useRef, useState } from "react";
import { getBaseUrl, getSessionToken } from "../api/client";
import { VaultHistoryPanel, type VaultHistory, type VaultVersion } from "./VaultHistoryPanel";
import { PrivateSandbox, VaultSandboxSelection, type PrivateField, type PrivateMapping } from "./VaultSandboxPanel";
import { LiveFormAssistant } from "./LiveFormAssistant";
import { VaultRetentionControls, type VaultLifecycleAction, type VaultLifecycleState } from "./VaultRetentionControls";

type Entry = VaultVersion & { label: string; kind: string; lifecycle?: VaultLifecycleState };
type Access = { capability: string; lease_id: string };
type Pending = { path: string; body: Record<string, string>; approval_id: string; description: string; label?: string; targets?: string[]; sequence?: number; parent?: string; source?: string; viewVersion?: number; current?: boolean; handoff?: PrivateMapping[]; lifecycle?: { root_id: string; entry_id: string; action: string; versions_retained: number; review_on: string; upgrades_format: boolean } };

export function VaultPanel({ halted = false, workflow = false }: { halted?: boolean; workflow?: boolean }) {
  const client = useRef(crypto.randomUUID().replace(/-/g, ""));
  const access = useRef<Access | null>(null);
  const generation = useRef(0);
  const mounted = useRef(true);
  const busyRef = useRef(false);
  const clearing = useRef(false);
  const [busy, setBusy] = useState(false);
  const [unlocked, setUnlocked] = useState(false);
  const [available, setAvailable] = useState(false);
  const [initialized, setInitialized] = useState(false);
  const [items, setItems] = useState<Entry[]>([]);
  const [viewMode, setViewMode] = useState<"active" | "archived">("active");
  const [editing, setEditing] = useState<Entry | null>(null);
  const [history, setHistory] = useState<VaultHistory | null>(null);
  const [label, setLabel] = useState("");
  const [kind, setKind] = useState("note");
  const [value, setValue] = useState("");
  const [pending, setPending] = useState<Pending | null>(null);
  const [revealed, setRevealed] = useState<{ id: string; value: string } | null>(null);
  const [sandboxFields, setSandboxFields] = useState<PrivateField[] | null>(null);
  const clearSandbox = useCallback(() => setSandboxFields(null), []);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [seconds, setSeconds] = useState(0);
  const [shielded, setShielded] = useState(false);
  const deadline = useRef(0);

  const request = useCallback(async (path: string, body?: Record<string, string>, credential = access.current) => {
    const response = await fetch(`${getBaseUrl()}${path}`, {
      method: body === undefined ? "GET" : "POST", cache: "no-store", keepalive: path === "/vault/lock" || path === "/vault/live/close",
      headers: { Authorization: `Bearer ${getSessionToken()}`, "Content-Type": "application/json",
        "X-Jarvis-Vault-Client": client.current, ...(credential ? { "X-Jarvis-Vault": credential.capability } : {}) },
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Vault request unavailable");
    return data;
  }, []);

  const clear = useCallback(async () => {
    generation.current++;
    setSandboxFields(null);
    deadline.current = 0;
    setValue(""); setLabel(""); setItems([]); setRevealed(null); setPending(null); setUnlocked(false); setSeconds(0);
    setEditing(null); setHistory(null); setViewMode("active");
    const previous = access.current;
    if (previous && !clearing.current) {
      clearing.current = true;
      try {
        // Keep the shield latched until React has committed clearing the private DOM.
        await new Promise<void>(resolve => requestAnimationFrame(() => resolve()));
        await request("/vault/lock", {}, previous);
        if (access.current === previous) access.current = null;
        if (mounted.current) {
          const status = await request("/vault/status");
          setShielded(Boolean(status.display_shield));
        }
      } catch {
        if (mounted.current) setError("Private content cleared. Display acknowledgement failed; retry Lock. For a lost display, close all old Vault windows and use exact-approved screen shield recovery.");
      } finally {
        clearing.current = false;
      }
    }
  }, [request]);

  useEffect(() => {
    mounted.current = true;
    void request("/vault/status").then(data => {
      if (mounted.current) {
        setAvailable(data.available); setInitialized(Boolean(data.initialized)); setShielded(Boolean(data.display_shield));
        if (!data.available) setError(data.reason || "Vault unavailable");
      }
    }).catch(() => { if (mounted.current) setError("Vault status unavailable"); });
    const hide = () => { if (workflow) { setRevealed(null); setSandboxFields(null); } else void clear(); };
    const visibility = () => { if (document.hidden) void clear(); };
    window.addEventListener("blur", hide);
    document.addEventListener("visibilitychange", visibility);
    const timer = window.setInterval(() => {
      if (access.current && deadline.current) {
        const left = Math.max(0, Math.ceil((deadline.current - Date.now()) / 1000));
        setSeconds(left);
        if (!left) void clear();
      }
    }, 500);
    return () => {
      mounted.current = false; void clear(); window.clearInterval(timer);
      window.removeEventListener("blur", hide); document.removeEventListener("visibilitychange", visibility);
    };
  }, [clear, request, workflow]);
  useEffect(() => { if (halted) void clear(); }, [halted, clear]);
  useEffect(() => {
    if (!revealed) return;
    const timer = window.setTimeout(() => setRevealed(null), 10_000);
    return () => window.clearTimeout(timer);
  }, [revealed]);

  const guarded = async (action: (epoch: number) => Promise<void>) => {
    if (busyRef.current) return;
    busyRef.current = true; setBusy(true); setSandboxFields(null); setError(""); setNotice("");
    const epoch = generation.current;
    try { await action(epoch); }
    catch (err) { if (mounted.current && epoch === generation.current) setError(err instanceof Error ? err.message : "Vault unavailable"); }
    finally { busyRef.current = false; if (mounted.current) setBusy(false); }
  };
  const preview = async (path: string, body: Record<string, string>, epoch: number, displayLabel?: string) => {
    const data = await request(path, body);
    if (!mounted.current || generation.current !== epoch) return;
    if (!data.requires_confirmation) throw new Error("Exact approval preview unavailable");
    setPending({ path, body, approval_id: data.approval_id, description: data.preview.description, label: displayLabel, targets: data.preview.clients,
      sequence: data.preview.parent_id ? data.preview.sequence : undefined, parent: data.preview.parent_id, source: data.preview.source_id,
      viewVersion: path === "/vault/reveal" ? data.preview.sequence : undefined, current: data.preview.current,
      handoff: path === "/vault/handoff/deliver" ? data.preview.mappings : undefined,
      lifecycle: path === "/vault/lifecycle" ? data.preview : undefined });
  };
  const unlock = () => guarded(async epoch => {
    if (access.current) { await clear(); return; }
    const data = await request("/vault/status");
    if (!data.available) throw new Error("Windows vault storage unavailable");
    await preview("/vault/unlock", { expected_state: data.state }, epoch);
  });
  const recover = () => guarded(async epoch => {
    const status = await request("/vault/status");
    await preview("/vault/display-reset", { display_state: status.display_state }, epoch);
  });
  const stage = () => guarded(async epoch => {
    const displayLabel = label;
    const captured = value;
    setValue("");
    const selected = editing;
    const draft = await request(selected ? "/vault/versions/stage" : "/vault/stage", { label, kind, value: captured,
      ...(selected && access.current ? { entry_id: selected.id, record_hash: selected.record_hash, lease_id: access.current.lease_id } : {}) });
    if (generation.current !== epoch) return;
    await preview(selected ? "/vault/versions/commit" : "/vault/commit", { draft_id: draft.draft_id, record_hash: draft.record_hash, lease_id: draft.lease_id }, epoch, displayLabel);
  });
  const view = (entry: VaultVersion) => guarded(async epoch => {
    setRevealed(null);
    if (!access.current) return;
    await preview("/vault/reveal", { entry_id: entry.id, record_hash: entry.record_hash, lease_id: access.current.lease_id }, epoch);
  });
  const loadHistory = (entry: Entry) => guarded(async epoch => {
    setRevealed(null);
    const data = await request("/vault/versions", { entry_id: entry.id });
    if (mounted.current && generation.current === epoch) setHistory(data);
  });
  const restore = (head: VaultVersion, source: VaultVersion) => guarded(async epoch => {
    if (!access.current) return;
    setRevealed(null);
    await preview("/vault/versions/restore", { entry_id: head.id, record_hash: head.record_hash,
      source_id: source.id, source_hash: source.record_hash, lease_id: access.current.lease_id }, epoch);
  });
  const correct = (entry: Entry) => {
    setEditing(entry); setLabel(entry.label); setKind(entry.kind); setValue(""); setRevealed(null); setHistory(null);
  };
  const refresh = (mode = viewMode) => guarded(async epoch => {
    setValue(""); setLabel(""); setEditing(null); setHistory(null); setRevealed(null);
    const catalog = await request(mode === "archived" ? "/vault/archived" : "/vault/items");
    if (mounted.current && generation.current === epoch) { setItems(catalog.items); setViewMode(mode); }
  });
  const lifecycleAction = (entry: Entry, action: VaultLifecycleAction, reviewOn: string) => guarded(async epoch => {
    if (!access.current || !entry.lifecycle) return;
    setRevealed(null); setHistory(null);
    await preview("/vault/lifecycle", { action, entry_id: entry.id, record_hash: entry.record_hash,
      state_hash: entry.lifecycle.state_hash, lease_id: access.current.lease_id,
      ...(action === "restore" ? {} : { review_on: reviewOn }) }, epoch, entry.label);
  });
  const prepareHandoff = (mappings: PrivateMapping[]) => guarded(async epoch => {
    if (!access.current) return;
    setRevealed(null); setHistory(null);
    const plan = await request("/vault/handoff/prepare", { lease_id: access.current.lease_id, mappings: JSON.stringify(mappings) });
    if (!mounted.current || generation.current !== epoch) return;
    await preview("/vault/handoff/deliver", { plan_id: plan.plan_id, plan_hash: plan.plan_hash, lease_id: plan.lease_id }, epoch);
  });
  const decide = (approve: boolean) => guarded(async epoch => {
    if (!pending) return;
    const chosen = pending;
    await request(`/approvals/${chosen.approval_id}/decision`, { decision: approve ? "approve" : "deny" });
    setPending(null);
    if (!approve || generation.current !== epoch) return;
    const data = await request(chosen.path, { ...chosen.body, approval_id: chosen.approval_id });
    if (chosen.path === "/vault/unlock") {
      const credential: Access = { capability: data.capability, lease_id: data.lease_id };
      if (!mounted.current || generation.current !== epoch) { await request("/vault/lock", {}, credential); return; }
      access.current = credential; deadline.current = Date.now() + data.expires_in * 1000;
      setUnlocked(true); setInitialized(true); setShielded(true); setSeconds(data.expires_in);
    }
    if (!mounted.current || generation.current !== epoch) return;
    if (chosen.path === "/vault/display-reset") { setShielded(false); setNotice("Abandoned display claims cleared after exact T4 approval. Encrypted entries preserved."); return; }
    if (chosen.path === "/vault/handoff/deliver") {
      if (data.status !== "released_to_hud" || !Array.isArray(data.fields)) throw new Error("Private handoff delivery unavailable");
      setSandboxFields(data.fields); setNotice("One-use delivery received. The private sandbox checks its own DOM values."); return;
    }
    if (chosen.path === "/vault/reveal") setRevealed({ id: data.entry_id, value: data.value });
    else {
      const catalog = await request(viewMode === "archived" && chosen.path !== "/vault/unlock" ? "/vault/archived" : "/vault/items");
      if (mounted.current && generation.current === epoch) {
        setItems(catalog.items);
        if (chosen.path !== "/vault/unlock") { setLabel(""); setValue(""); setEditing(null); setHistory(null); }
        setNotice(chosen.path === "/vault/lifecycle" ? (chosen.body.action === "archive" ? "Entry archived. All encrypted versions retained; value and history access blocked."
          : chosen.body.action === "restore" ? "Archived entry restored. All encrypted versions preserved." : "Manual review date updated. No automatic deletion is enabled.")
          : chosen.path === "/vault/versions/restore" ? "Historical version restored as a new encrypted version. Every prior version is preserved."
          : chosen.path === "/vault/versions/commit" ? "Encrypted correction saved and verified. Every prior version is preserved."
          : chosen.path === "/vault/commit" ? "Encrypted entry saved and verified." : "Unlocked for this HUD.");
      }
    }
  });

  return <section aria-label="Private Vault" className="h-full overflow-y-auto rounded border border-amber-300/30 bg-black/40 p-5 space-y-4 text-sm [&_button]:rounded [&_button]:border [&_button]:border-amber-300/40 [&_button]:px-3 [&_button]:py-2 [&_button:disabled]:opacity-50">
    <h2 className="text-amber-200 text-lg">{workflow ? "Form-filling assistant · existing private vault" : "Private Vault"}</h2>
    <p>Explicit manual entry only. Encrypted for the current Windows account. Unlock is timed app consent, not Windows reauthentication. Values never enter chat or ordinary memory.</p>
    <p>{workflow ? "This workspace and its real form browser are private. Generic screen/UI capture stays paused until both displays close. Unlock again after the 120-second key limit to continue; the filled browser remains available for your review." : "Screen/UI automation pauses until this private display is cleared. Blur, leaving this panel, emergency stop and the 120-second limit lock it."}</p>
    {error && <p role="alert" className="text-red-300">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    <div className="flex gap-3">
      {!unlocked && <button disabled={busy || halted || !available} onClick={() => void unlock()}>{initialized ? "Unlock · preview" : "Create vault · preview"}</button>}
      <button onClick={() => void clear()}>Lock and clear display</button>
      {!unlocked && shielded && <button disabled={busy || halted} onClick={() => void recover()}>Recover screen shield · T4 preview</button>}
      {unlocked && <span>Locks in {seconds}s</span>}
    </div>
    {pending && <div role="dialog" aria-label="Vault exact approval" className="border border-amber-300 p-3 space-y-2">
      <p>{pending.description}</p>{pending.label && <p>Selected entry: {pending.label} · value masked</p>}
      {pending.sequence && <p>New version {pending.sequence} · previous version ID {pending.parent}{pending.source ? ` · restored from ${pending.source}` : ""}</p>}
      {pending.viewVersion && <p>Reveal version {pending.viewVersion} · {pending.current ? "current" : "historical"} · exact version ID {pending.body.entry_id}</p>}
      {pending.handoff && <ul>{pending.handoff.map(mapping => <li key={mapping.slot}>Exact field: {mapping.slot} · source {items.find(entry => entry.id === mapping.entry_id)?.label || mapping.entry_id} · version ID {mapping.entry_id} · value masked · this private HUD only</li>)}</ul>}
      {pending.lifecycle && <p>Exact target: root {pending.lifecycle.root_id}, current version {pending.lifecycle.entry_id}. Action: {pending.lifecycle.action}. Encrypted versions retained: {pending.lifecycle.versions_retained}. Review date: {pending.lifecycle.review_on || "none"}.{pending.lifecycle.upgrades_format ? " Store format upgrade to 3 and an encrypted receipt-table backup are included." : ""}</p>}
      {pending.targets ? <p>Exact abandoned display targets ({pending.targets.length}): {pending.targets.join(", ")}. Close every old Vault window first.</p> : <p>{pending.handoff ? "Approval applies only to these selected versions and fixed local fields in this timed HUD session." : "Approval applies only to this entry or draft and this timed HUD session."}</p>}
      <button disabled={busy || halted} onClick={() => void decide(true)}>Approve this exact action</button>{" "}
      <button disabled={busy} onClick={() => void decide(false)}>Deny</button>
    </div>}
    {workflow && <LiveFormAssistant request={request} unlocked={unlocked} leaseId={access.current?.lease_id || ""} halted={halted} />}
    {unlocked && !workflow && <>
      <div className="flex gap-2">
        <button disabled={busy || !!pending || halted} aria-pressed={viewMode === "active"} onClick={() => void refresh("active")}>Active entries</button>
        <button disabled={busy || !!pending || halted} aria-pressed={viewMode === "archived"} onClick={() => void refresh("archived")}>Archived entries</button>
        <button disabled={busy || !!pending || halted} onClick={() => void refresh()}>Refresh entries · discard unsaved input</button>
      </div>
      {viewMode === "active" && <form autoComplete="off" onSubmit={event => { event.preventDefault(); void stage(); }} className="flex flex-col gap-2 max-w-lg">
        {editing && <div role="status">Correction from version {editing.sequence || 1}. Enter the new value manually; the saved value is not loaded into this form.
          <button type="button" disabled={busy || !!pending} onClick={() => { setEditing(null); setLabel(""); setValue(""); }}>Cancel correction</button></div>}
        <label>Entry label<input aria-label="Entry label" disabled={busy || !!pending} value={label} maxLength={80} required onChange={event => setLabel(event.target.value)} autoComplete="off" className="block bg-black border p-2 w-full" /></label>
        <label>Entry kind<select aria-label="Entry kind" disabled={busy || !!pending} value={kind} onChange={event => setKind(event.target.value)} className="block bg-black border p-2">
          {['note', 'identity', 'contact', 'credential'].map(item => <option key={item}>{item}</option>)}
        </select></label>
        <label>Private value<input type="password" aria-label="Private value" disabled={busy || !!pending} value={value} maxLength={2048} required autoComplete="new-password" spellCheck={false} onChange={event => setValue(event.target.value)} className="block bg-black border p-2 w-full" /></label>
        <button disabled={busy || !!pending || halted}>{editing ? "Stage encrypted correction · preview save" : "Stage encrypted entry · preview save"}</button>
      </form>}
      {viewMode === "active" && <VaultSandboxSelection entries={items} disabled={busy || !!pending || halted || !!editing} onPrepare={mappings => void prepareHandoff(mappings)} />}
      {sandboxFields && <PrivateSandbox fields={sandboxFields} onClear={clearSandbox} />}
      <ul className="space-y-3">{items.map(entry => <li key={entry.id} className="border border-white/20 p-3">
        <span>{entry.label} · {entry.kind} · version {entry.sequence || 1}</span>{" "}{viewMode === "active" && <><button disabled={busy || !!pending || halted} onClick={() => void view(entry)}>Preview single-entry reveal</button>{" "}
        <button disabled={busy || !!pending || halted || !!editing} onClick={() => correct(entry)}>Correct entry</button>{" "}
        <button disabled={busy || !!pending || halted || !!editing} onClick={() => void loadHistory(entry)}>View encrypted version history</button></>}
        <VaultRetentionControls label={entry.label} lifecycle={entry.lifecycle} disabled={busy || !!pending || halted || !!editing} onAction={(action, reviewOn) => void lifecycleAction(entry, action, reviewOn)} />
      </li>)}</ul>
      {history && <VaultHistoryPanel history={history} disabled={busy || !!pending || halted || !!editing} onReveal={version => void view(version)} onRestore={(head, source) => void restore(head, source)} onClose={() => { setHistory(null); setRevealed(null); }} />}
      {revealed && <div><output aria-label="Revealed private value" className="whitespace-pre-wrap break-all">{revealed.value}</output>{" "}<button onClick={() => setRevealed(null)}>Hide now</button></div>}
    </>}
    <p className="text-xs">Archives are reversible and retain every encrypted version. Review dates flag manual attention; no automatic deletion or capacity recovery. Limits: 100 entries including archives, 20 content versions and 50 archive/review changes per entry. Selected noncredential fields can be rehearsed in this private HUD only. Permanent deletion, import, export, credential automation and live-form use are not implemented. General memory wipe preserves this encrypted vault. Display claims survive restart; clearing abandoned displays requires exact T4 recovery.</p>
  </section>;
}
