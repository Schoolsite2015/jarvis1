import { useEffect, useState } from "react";
import { api } from "../api/client";
import { PhoneControlPanel } from "./PhoneControlPanel";

export function CompanionPanel() {
  const [devices, setDevices] = useState<any[]>([]);
  const [name, setName] = useState("CMF Phone 1 (A015)");
  const [pending, setPending] = useState<any>(null);
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [remaining, setRemaining] = useState(0);
  const [network, setNetwork] = useState<any>(null);
  const [networkError, setNetworkError] = useState("");
  const [copied, setCopied] = useState(false);
  const refreshNetwork = () => api.companionNetwork().then((value) => { setNetwork(value); setNetworkError(""); setCopied(false); }).catch((e) => { setNetwork(null); setNetworkError(e.message); });
  const refresh = () => api.companionDevices().then(setDevices).catch((e) => setError(e.message));
  useEffect(() => { void refresh(); }, []);
  useEffect(() => { void refreshNetwork(); }, []);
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
  async function act(kind: "pair" | "revoke" | "startup", deviceId?: string, approvalId?: string, enabled?: boolean) {
    setBusy(true); setError("");
    try {
      const result = kind === "pair" ? await api.companionPair(name, approvalId) : kind === "startup" ? await api.companionGatewayStartup(enabled!, approvalId) : await api.companionRevoke(deviceId!, approvalId);
      if (result.requires_confirmation) {
        setPending({ ...result, kind, deviceId, name, enabled });
      } else {
        setPending(null);
        if (result.code) { setCode(result.code); setRemaining(result.expires_in); }
        await refresh();
        if (kind === "startup") await refreshNetwork();
      }
    } catch (e: any) { setError(e.message); } finally { setBusy(false); }
  }
  async function decide(approved: boolean) {
    setBusy(true); setError("");
    try {
      await api.companionDecision(pending.approval_id, approved);
      if (approved) await act(pending.kind, pending.deviceId, pending.approval_id, pending.enabled);
      else setPending(null);
    } catch (e: any) { setError(e.message); } finally { if (!approved) setPending(null); setBusy(false); }
  }
  return <section className="space-y-5 text-sm text-gray-200">
    <h3 className="text-lg text-amber-200">Android companion</h3>
    <p className="text-steelMuted">Paired text chat through encrypted Wi-Fi or the development USB tunnel. Optional phone app control has a separate grant below. Calls and notification reading remain unavailable.</p>
    {pending && <div role="dialog" aria-label="Confirm companion change" className="space-y-3 border border-amber-200/40 rounded p-4">
      <p className="break-words">{pending.preview}</p>
      <button disabled={busy} onClick={() => void decide(true)} className="px-4 py-2 bg-amber-200 text-black rounded mr-3">Confirm this change</button>
      <button disabled={busy} onClick={() => void decide(false)}>Cancel</button>
    </div>}
    <div className="rounded-lg border border-amber-200/20 bg-black/20 p-4 space-y-3">
      <div className="flex justify-between items-center"><h4 className="text-amber-100">Connect on your Wi-Fi</h4><button onClick={() => void refreshNetwork()}>Check gateway</button></div>
      {networkError && <p role="status">Gateway status unavailable · {networkError}</p>}
      {!network && !networkError && <p>Checking Wi-Fi gateway…</p>}
      {network && !network.configured && <p>The Wi-Fi gateway is not configured. The backend remains private on this PC.</p>}
      {network?.configured && <>
        <p role="status">{network.listening ? "Encrypted gateway is listening" : "Gateway is configured but not listening"} · {network.url}</p>
        <p className="text-steelMuted">Use Android companion 0.2.1 or later. A desktop-specific APK includes this connection. Otherwise paste the full address below into the phone's Connection setting and verify its fingerprint. Existing pairing stays valid.</p>
        <label className="block">Secure Wi-Fi connection address<textarea aria-label="Secure Wi-Fi connection address" readOnly value={`${network.url}#${network.fingerprint}`} className="block w-full mt-2 p-3 bg-black/40 rounded border border-white/15 text-xs font-mono break-all" rows={3}/></label>
        <button onClick={() => { void navigator.clipboard.writeText(`${network.url}#${network.fingerprint}`).then(() => setCopied(true)).catch(() => setNetworkError("Copy unavailable; select the address manually")); }} className="text-amber-200">{copied ? "Connection address copied" : "Copy connection address"}</button>
        <p className="text-xs text-steelMuted">No ADB is needed for Wi-Fi. Keep JARVIS and its gateway running. Network client isolation or Windows Firewall may block the phone; no firewall settings are changed automatically.</p>
        <div className="border-t border-white/10 pt-3 space-y-2">
          <p>Start Wi-Fi with JARVIS: <strong>{network.start_with_jarvis ? "Enabled" : "Disabled"}</strong></p>
          <p className="text-xs text-steelMuted">Applies on the next JARVIS launch. Uses this same certificate and chat-only access. Windows sign-in startup is separate. Changing this preference does not stop the current gateway.</p>
          <button disabled={busy || !!pending} onClick={() => void act("startup", undefined, undefined, !network.start_with_jarvis)} className="text-amber-200 border border-amber-200/30 rounded px-3 py-2">Review {network.start_with_jarvis ? "disable" : "enable"} Wi-Fi startup</button>
        </div>
      </>}
    </div>
    <div className="rounded-lg border border-amber-200/20 bg-black/20 p-4 space-y-3">
      <label className="block">Device label<input aria-label="Device label" value={name} onChange={(e) => setName(e.target.value)} disabled={busy || !!pending} maxLength={80} className="block w-full mt-2 bg-black/30 border border-white/20 rounded p-2" /></label>
      <button onClick={() => void act("pair")} disabled={busy || !!pending} className="px-4 py-2 border border-amber-200/40 rounded text-amber-200">Review pairing</button>
      {code && <div role="status"><p>Enter this one-use code in JARVIS Mobile within {remaining} seconds:</p><strong className="block text-3xl tracking-[0.4em] text-amber-200 mt-2">{code}</strong></div>}
    </div>
    {error && <p role="alert" className="text-red-300">{error}</p>}
    <div className="space-y-3"><div className="flex justify-between"><h4>Paired devices</h4><button onClick={() => void refresh()}>Refresh devices</button></div>
      {!devices.length && <p className="text-steelMuted">No paired devices.</p>}
      {devices.map((device) => <div key={device.id} className="border border-white/15 rounded p-3 flex items-center justify-between gap-3">
        <div><p>{device.name}</p><p className="text-xs text-steelMuted">{device.revoked_at ? "Revoked" : "Paired · chat enabled"} · {device.id}</p></div>
        {!device.revoked_at && <button disabled={busy || !!pending} onClick={() => void act("revoke", device.id)} className="text-amber-200">Review revocation</button>}
      </div>)}
    </div>
    <PhoneControlPanel />
  </section>;
}
