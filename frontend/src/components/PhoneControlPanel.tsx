import { useEffect, useState } from "react";
import { api } from "../api/client";

export function PhoneControlPanel() {
  const [devices, setDevices] = useState<any[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState<any>(null);
  const [query, setQuery] = useState("");
  const [notice, setNotice] = useState("");
  const refresh = () => api.phoneControlStatus().then(value => { if (!Array.isArray(value)) throw new Error("Phone control status unavailable"); setDevices(value); }).catch(e => setError(e.message));
  useEffect(() => { void refresh(); const timer = window.setInterval(() => void refresh(), 2500); return () => window.clearInterval(timer); }, []);
  async function grant(device_id: string, enabled: boolean, approval_id?: string) {
    setBusy(true); setError("");
    try {
      const result = await api.phoneControlGrant(device_id, enabled, approval_id);
      setPending(result.requires_confirmation ? { ...result, kind: "grant", device_id, enabled } : null);
      await refresh();
    } catch (e: any) { setError(e.message); } finally { setBusy(false); }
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
      if (approve && ticket.kind === "grant") await grant(ticket.device_id, ticket.enabled, ticket.approval_id);
      if (approve && ticket.kind === "command") await command(ticket.device_id, ticket.action, ticket.task_id, ticket.appQuery, ticket.approval_id);
    } catch (e: any) { setError(e.message); } finally { setBusy(false); }
  }
  return <section aria-label="Phone app control" className="space-y-3 border border-amber-200/20 rounded-lg p-4">
    <h4 className="text-amber-200">Phone app control</h4>
    <p>Discover apps, open an app, or go Home. Requires the operator APK, user-enabled Accessibility and a visible 15-minute session on your phone. Screen reading, typing, messages, calls and file transfer are unavailable.</p>
    {error && <p role="alert">{error}</p>}{notice && <p role="status">{notice}</p>}
    {pending && <div role="dialog" aria-label="Confirm phone control" className="border border-amber-200/40 rounded p-3 space-y-2">
      <p>{typeof pending.preview === "string" ? pending.preview : JSON.stringify(pending.preview)}</p>
      <button disabled={busy} onClick={() => void decide(true)}>Confirm phone change</button>
      <button disabled={busy} onClick={() => void decide(false)}>Cancel</button>
    </div>}
    {!devices.length && !error && <p>No paired phones.</p>}
    <label className="block">App name<input aria-label="Phone app name" maxLength={100} value={query} onChange={e => setQuery(e.target.value)} className="block w-full bg-black/30 rounded p-2 border border-white/20" /></label>
    {devices.map(device => <div key={device.device_id} className="border border-white/15 rounded p-3 space-y-2">
      <p>{device.name} · {device.enabled ? "App control granted" : "Chat only"} · {device.active ? "Phone session active" : "Phone session off"}</p>
      <div className="flex gap-3 flex-wrap text-amber-200">
        <button disabled={busy || !!pending} onClick={() => void grant(device.device_id, !device.enabled)}>Review {device.enabled ? "disable" : "enable"} app control</button>
        <button disabled={busy || !!pending || !device.active} onClick={() => void command(device.device_id, "list_apps", undefined, "")}>List phone apps</button>
        <button disabled={busy || !!pending || !device.active || !query.trim()} onClick={() => void command(device.device_id, "launch_app")}>Open phone app</button>
        <button disabled={busy || !!pending || !device.active} onClick={() => void command(device.device_id, "navigate_home", undefined, "")}>Phone Home</button>
        <button onClick={() => void api.phoneControlStop(device.device_id).then(() => { setNotice("Phone session stopped"); return refresh(); }).catch(e => setError(e.message))}>Stop phone session</button>
      </div>
      {device.tasks.map((task: any) => <div key={task.id} className="text-xs break-words">
        <p>Task {task.id.slice(0, 8)} · {task.action} · {task.status}</p>
        {task.result && <pre className="whitespace-pre-wrap">{task.result}</pre>}
      </div>)}
    </div>)}
  </section>;
}
