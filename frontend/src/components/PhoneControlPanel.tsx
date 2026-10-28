import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client";

const baseActions = ["list_apps", "launch_app", "navigate_home"];
const actionNames: Record<string, string> = { list_apps: "Discover apps", launch_app: "Open apps", navigate_home: "Home", navigate_back: "Back" };

function PhoneReceipt({ task }: {task: any}) {
  let receipt: any = null;
  try { receipt = JSON.parse(task.result || "null"); } catch { /* A malformed receipt is never verified. */ }
  const verified = task.status === "completed" && receipt?.status === "completed" && receipt?.verified === true;
  const apps = Array.isArray(receipt?.apps) ? receipt.apps.filter((app: any) => typeof app?.label === "string" && typeof app?.package === "string").slice(0, 25) : [];
  let detail = typeof receipt?.detail === "string" ? receipt.detail : "No verified phone result available.";
  if (task.status === "completed" && !verified) detail = "Completion unverified. Inspect your phone before repeating this action.";
  if (verified && task.action === "launch_app") detail = task.query ? `Opened ${task.query}` : "Opened app";
  if (verified && task.action === "navigate_home") detail = "Returned to the Home screen";
  if (verified && task.action === "navigate_back") detail = "Back changed the active window";
  return <article className="text-sm border-t border-white/10 pt-3 space-y-1">
    <p className="text-xs text-steelMuted">Task {task.id.slice(0, 8)} · {task.status}</p>
    <p>{detail}</p>
    {verified && <p className="text-xs text-amber-200">Verified by phone</p>}
    {!!apps.length && <details><summary className="cursor-pointer text-amber-200">Apps shared with this desktop ({apps.length})</summary>
      <ul className="mt-2 grid gap-2 sm:grid-cols-2">{apps.map((app: any) => <li key={app.package} className="rounded bg-black/20 p-2 break-words">{app.label}<span className="block text-xs text-steelMuted">{app.package}</span></li>)}</ul>
    </details>}
  </article>;
}

export function PhoneControlPanel() {
  const [devices, setDevices] = useState<any[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState<any>(null);
  const [query, setQuery] = useState("");
  const [notice, setNotice] = useState("");
  const [statusError, setStatusError] = useState("");
  const [updatedAt, setUpdatedAt] = useState<number | null>(null);
  const [now, setNow] = useState(Date.now);
  const mounted = useRef(false);
  const inFlight = useRef<Promise<void> | null>(null);
  const controller = useRef<AbortController | null>(null);
  const refresh = useCallback(() => {
    if (inFlight.current) return inFlight.current;
    const request = new AbortController(); controller.current = request;
    const timeout = window.setTimeout(() => request.abort(), 6000);
    inFlight.current = api.phoneControlStatus(request.signal).then(value => {
      if (!Array.isArray(value)) throw new Error("Phone control status unavailable");
      if (mounted.current) { setDevices(value); setUpdatedAt(Date.now()); setStatusError(""); }
    }).catch(e => {
      if (mounted.current) setStatusError(e?.name === "AbortError" ? "Desktop status timed out. Actions are paused." : e?.message || "Desktop status unavailable. Actions are paused.");
    }).finally(() => { window.clearTimeout(timeout); inFlight.current = null; });
    return inFlight.current;
  }, []);
  useEffect(() => {
    mounted.current = true;
    const resume = () => { setNow(Date.now()); if (!document.hidden) void refresh(); };
    void refresh();
    const timer = window.setInterval(resume, 2500);
    window.addEventListener("focus", resume); document.addEventListener("visibilitychange", resume);
    return () => {
      mounted.current = false; controller.current?.abort(); window.clearInterval(timer);
      window.removeEventListener("focus", resume); document.removeEventListener("visibilitychange", resume);
    };
  }, [refresh]);
  const fresh = updatedAt !== null && now - updatedAt < 8000 && !statusError;
  const canUse = (device: any, action: string) => fresh && device.enabled && device.active && (device.actions ?? baseActions).includes(action) && (device.supported_actions ?? baseActions).includes(action);
  async function grant(device_id: string, enabled: boolean, approval_id?: string, actions?: string[]) {
    setBusy(true); setError("");
    try {
      const result = actions ? await api.phoneControlGrant(device_id, enabled, approval_id, actions) : await api.phoneControlGrant(device_id, enabled, approval_id);
      setPending(result.requires_confirmation ? { ...result, kind: "grant", device_id, enabled, actions } : null);
      await refresh();
    } catch (e: any) { setError(e.message); } finally { setBusy(false); }
  }
  function reviewBack(device: any, enabled: boolean) {
    const current: string[] = device.actions ?? baseActions;
    const actions = enabled ? [...current, "navigate_back"] : current.filter(action => action !== "navigate_back");
    void grant(device.device_id, !!actions.length, undefined, actions.length ? actions : undefined);
  }
  async function command(device_id: string, action: string, task_id = crypto.randomUUID(), appQuery = query, approval_id?: string) {
    setBusy(true); setError("");
    try {
      const result = await api.phoneControlCommand(device_id, task_id, action, appQuery, approval_id);
      setPending(result.approval_id ? { ...result, kind: "command", device_id, action, task_id, appQuery } : null);
      setNotice(result.message || result.status);
      await refresh();
    } catch (e: any) { setError(e.message); } finally { setBusy(false); }
  }
  async function decide(approve: boolean) {
    const ticket = pending;
    setBusy(true);
    try {
      await api.companionDecision(ticket.approval_id, approve);
      setPending(null);
      if (approve && ticket.kind === "grant") await grant(ticket.device_id, ticket.enabled, ticket.approval_id, ticket.actions);
      if (approve && ticket.kind === "command") await command(ticket.device_id, ticket.action, ticket.task_id, ticket.appQuery, ticket.approval_id);
    } catch (e: any) { setError(e.message); } finally { setBusy(false); }
  }
  return <section aria-label="Phone app control" className="space-y-3 border border-amber-200/20 rounded-lg p-4">
    <div className="flex items-center justify-between gap-3"><h4 className="text-amber-200">Phone app control</h4><button className="text-amber-200" onClick={() => void refresh()}>Refresh phone status</button></div>
    <p>Discover apps, open an app, or go Home. Back needs its own reviewed grant and an updated phone session. Requires user-enabled Accessibility and a visible 15-minute session. Screen reading, typing, messages, calls and file transfer are unavailable.</p>
    <p role="status" className="text-xs text-steelMuted">{fresh ? "Desktop status connected · refreshes while visible" : updatedAt === null && !statusError ? "Checking phone status…" : "Phone status unavailable · actions paused"}</p>
    {statusError && <p role="alert">{statusError}</p>}
    {error && <p role="alert">{error}</p>}{notice && <p role="status">{notice}</p>}
    {pending && <div role="dialog" aria-label="Confirm phone control" className="border border-amber-200/40 rounded p-3 space-y-2">
      <p>{typeof pending.preview === "string" ? pending.preview : JSON.stringify(pending.preview)}</p>
      <button disabled={busy} onClick={() => void decide(true)}>Confirm phone change</button>
      <button disabled={busy} onClick={() => void decide(false)}>Cancel</button>
    </div>}
    {!devices.length && fresh && <p>No paired phones.</p>}
    <label className="block">App name<input aria-label="Phone app name" maxLength={100} value={query} onChange={e => setQuery(e.target.value)} className="block w-full bg-black/30 rounded p-2 border border-white/20" /></label>
    {devices.map(device => <div key={device.device_id} className="border border-white/15 rounded p-3 space-y-2">
      <p>{device.name} · {device.enabled ? "App control granted" : "Chat only"} · {fresh ? device.active ? "Phone session active" : "Phone session off" : "Session status unavailable"}</p>
      <p className="text-xs text-steelMuted" title={device.device_id}>Pairing {device.device_id.slice(0, 8)}</p>
      {device.enabled && <p className="text-xs text-steelMuted">Allowed: {(device.actions ?? baseActions).map((action: string) => actionNames[action] || "Unavailable action").join(" · ")}</p>}
      <div className="flex gap-3 flex-wrap text-amber-200">
        <button disabled={busy || !!pending} onClick={() => void grant(device.device_id, !device.enabled)}>Review {device.enabled ? "disable" : "enable"} app control</button>
        {device.enabled && <button disabled={busy || !!pending} onClick={() => reviewBack(device, !(device.actions ?? baseActions).includes("navigate_back"))}>Review {(device.actions ?? baseActions).includes("navigate_back") ? "remove" : "enable"} Back</button>}
        <button disabled={busy || !!pending || !canUse(device, "list_apps")} onClick={() => void command(device.device_id, "list_apps", undefined, "")}>List phone apps</button>
        <button disabled={busy || !!pending || !canUse(device, "launch_app") || !query.trim()} onClick={() => void command(device.device_id, "launch_app")}>Open phone app</button>
        <button disabled={busy || !!pending || !canUse(device, "navigate_home")} onClick={() => void command(device.device_id, "navigate_home", undefined, "")}>Phone Home</button>
        <button disabled={busy || !!pending || !canUse(device, "navigate_back")} onClick={() => void command(device.device_id, "navigate_back", undefined, "")}>Phone Back</button>
        <button onClick={() => void api.phoneControlStop(device.device_id).then(() => { setNotice("Phone session stopped"); return refresh(); }).catch(e => setError(e.message))}>Stop phone session</button>
      </div>
      {device.tasks.map((task: any) => <PhoneReceipt key={task.id} task={task} />)}
    </div>)}
  </section>;
}
