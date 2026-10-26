import { useEffect, useState } from "react";
import { api } from "../api/client";

export function CompanionPanel() {
  const [devices, setDevices] = useState<any[]>([]);
  const [name, setName] = useState("CMF Phone 1 (A015)");
  const [pending, setPending] = useState<any>(null);
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [remaining, setRemaining] = useState(0);
  const refresh = () => api.companionDevices().then(setDevices).catch((e) => setError(e.message));
  useEffect(() => { void refresh(); }, []);
  useEffect(() => {
    if (!code) return;
    const deadline = Date.now() + remaining * 1000;
    const timer = window.setInterval(() => {
      const seconds = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
      setRemaining(seconds);
      if (!seconds) { setCode(""); window.clearInterval(timer); }
    }, 1000);
    return () => window.clearInterval(timer);
  }, [code]);
  async function act(kind: "pair" | "revoke", deviceId?: string, approvalId?: string) {
    setBusy(true); setError("");
    try {
      const result = kind === "pair" ? await api.companionPair(name, approvalId) : await api.companionRevoke(deviceId!, approvalId);
      if (result.requires_confirmation) {
        setPending({ ...result, kind, deviceId, name });
      } else {
        setPending(null);
        if (result.code) { setCode(result.code); setRemaining(result.expires_in); }
        await refresh();
      }
    } catch (e: any) { setError(e.message); } finally { setBusy(false); }
  }
  async function decide(approved: boolean) {
    setBusy(true); setError("");
    try {
      await api.companionDecision(pending.approval_id, approved);
      if (approved) await act(pending.kind, pending.deviceId, pending.approval_id);
      else setPending(null);
    } catch (e: any) { setError(e.message); } finally { if (!approved) setPending(null); setBusy(false); }
  }
  return <section className="space-y-5 text-sm text-gray-200">
    <h3 className="text-lg text-amber-200">Android companion</h3>
    <p className="text-steelMuted">Development connection through an authorized ADB tunnel. Chat only. Phone actions, calls, notifications and background synchronization are unavailable in this build.</p>
    <div className="rounded-lg border border-amber-200/20 bg-black/20 p-4 space-y-3">
      <label className="block">Device label<input aria-label="Device label" value={name} onChange={(e) => setName(e.target.value)} disabled={busy || !!pending} maxLength={80} className="block w-full mt-2 bg-black/30 border border-white/20 rounded p-2" /></label>
      <button onClick={() => void act("pair")} disabled={busy || !!pending} className="px-4 py-2 border border-amber-200/40 rounded text-amber-200">Review pairing</button>
      {pending && <div role="dialog" aria-label="Confirm companion change" className="space-y-3 border border-amber-200/40 rounded p-4">
        <p>{pending.preview}</p>
        <button disabled={busy} onClick={() => void decide(true)} className="px-4 py-2 bg-amber-200 text-black rounded mr-3">Confirm this change</button>
        <button disabled={busy} onClick={() => void decide(false)}>Cancel</button>
      </div>}
      {code && <div role="status"><p>Enter this one-use code in JARVIS Mobile within {remaining} seconds:</p><strong className="block text-3xl tracking-[0.4em] text-amber-200 mt-2">{code}</strong></div>}
    </div>
    {error && <p role="alert" className="text-red-300">{error}</p>}
    <div className="space-y-3"><div className="flex justify-between"><h4>Paired devices</h4><button onClick={() => void refresh()}>Refresh devices</button></div>
      {!devices.length && <p className="text-steelMuted">No paired devices.</p>}
      {devices.map((device) => <div key={device.id} className="border border-white/15 rounded p-3 flex items-center justify-between gap-3">
        <div><p>{device.name}</p><p className="text-xs text-steelMuted">{device.revoked_at ? "Revoked" : "Authorized for chat only"} · {device.id}</p></div>
        {!device.revoked_at && <button disabled={busy || !!pending} onClick={() => void act("revoke", device.id)} className="text-amber-200">Review revocation</button>}
      </div>)}
    </div>
  </section>;
}
