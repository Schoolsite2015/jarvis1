import { useEffect, useRef, useState } from "react";
import { Phone, PhoneOff, ShieldCheck } from "lucide-react";
import { api } from "../api/client";
import { CallAudioClient } from "../calls/audio";

export function CallCenterPanel() {
  const [data, setData] = useState<any>(null), [devices, setDevices] = useState<any[]>([]);
  const [state, setState] = useState("unknown"), [minutes, setMinutes] = useState("120");
  const [pending, setPending] = useState<any>(null), [error, setError] = useState("");
  const [busy, setBusy] = useState(false), [consent, setConsent] = useState(false), [language, setLanguage] = useState("en");
  const [callState, setCallState] = useState("idle"), [notification, setNotification] = useState("");
  const audio = useRef(new CallAudioClient()); const previousSummary = useRef<string | null | undefined>(undefined);
  async function refresh() {
    const [snapshot, paired] = await Promise.all([api.receptionistStatus(), api.companionDevices()]);
    if (previousSummary.current !== undefined && snapshot.summaries[0]?.id && snapshot.summaries[0].id !== previousSummary.current) setNotification("New call summary is ready below.");
    previousSummary.current = snapshot.summaries[0]?.id || null;
    setData(snapshot); setDevices(paired);
  }
  useEffect(() => {
    void refresh().catch((e) => setError(e.message));
    const timer = window.setInterval(() => void refresh().catch((e) => setError(e.message)), 1500);
    return () => { window.clearInterval(timer); void audio.current.stop(); };
  }, []);
  async function review(kind: "availability" | "grant", deviceId?: string) {
    setBusy(true); setError("");
    try {
      const body = kind === "availability" ? { state, until_at: minutes ? Date.now() / 1000 + Number(minutes) * 60 : null, note: "" } : { device_id: deviceId };
      const result = kind === "availability" ? await api.receptionistAvailability(body) : await api.receptionistGrant(body);
      if (result.requires_confirmation) setPending({ kind, body, ...result });
      else throw new Error("The change was not confirmed. Refresh and review again.");
    } catch (e: any) { setError(e.message); } finally { setBusy(false); }
  }
  async function decide(approved: boolean) {
    setBusy(true); setError("");
    try {
      await api.companionDecision(pending.approval_id, approved);
      if (approved) {
        const body = { ...pending.body, approval_id: pending.approval_id };
        const result = pending.kind === "availability" ? await api.receptionistAvailability(body) : await api.receptionistGrant(body);
        if (result.success === false || result.requires_confirmation) throw new Error(result.error || "Change unavailable");
      }
      setPending(null); await refresh();
    } catch (e: any) { setError(e.message); } finally { if (!approved) setPending(null); setBusy(false); }
  }
  async function start() {
    setBusy(true); setError("");
    try { await audio.current.start(language, consent, setCallState); }
    catch (e: any) { if (e.name !== "AbortError") setError(e.message); }
    finally { setBusy(false); }
  }
  async function stop() {
    setCallState("idle");
    const stopped = await Promise.allSettled([audio.current.stop(), api.receptionistStop()]);
    const failed = stopped.find((result) => result.status === "rejected");
    if (failed?.status === "rejected") setError(String(failed.reason));
    try { await refresh(); } catch (e: any) { setError(e.message); }
  }
  return <div className="h-full overflow-y-auto rounded-xl border border-amber-200/20 bg-[#141512] p-6 text-stone-200 space-y-6">
    <header className="flex flex-wrap items-start justify-between gap-4"><div><p className="text-xs tracking-[0.3em] text-amber-200">JARVIS / CALL CENTER</p><h2 className="text-3xl mt-2">A thoughtful first response.</h2><p className="mt-3 text-sm text-stone-400">Controlled in-app voice test · Incoming SIM and public phone-number routing unavailable</p></div><button className="border border-red-300/40 text-red-200 px-4 py-3 rounded-lg flex gap-2" onClick={() => void stop()}><PhoneOff size={17} /> Stop receptionist</button></header>
    {error && <p role="alert" className="text-red-200 border border-red-300/30 rounded p-3">{error}</p>}
    {notification && <p role="status" className="text-amber-200">{notification}</p>}
    <div className="grid lg:grid-cols-3 gap-4">
      <section className="border border-white/15 rounded-xl p-5 space-y-4"><p className="text-xs uppercase tracking-widest text-stone-400">Your availability</p><p className="text-2xl text-amber-200 capitalize">{data?.availability.state || "Unknown"}</p><p className="text-xs text-stone-400">{data?.availability.until_at ? "Until " + new Date(data.availability.until_at * 1000).toLocaleString() : "No expiry set"}</p>
        <label className="block text-sm">New status<select aria-label="Receptionist availability" value={state} onChange={(e) => setState(e.target.value)} disabled={!!pending} className="mt-2 w-full bg-black/30 border border-white/20 rounded p-2">{["unknown", "available", "busy", "meeting", "studying", "sleeping", "away", "custom"].map((value) => <option key={value} value={value}>{value}</option>)}</select></label>
        <label className="block text-sm">Duration in minutes (blank until changed)<input aria-label="Availability duration" type="number" min="1" max="1440" value={minutes} onChange={(e) => setMinutes(e.target.value)} disabled={!!pending} className="mt-2 w-full bg-black/30 border border-white/20 rounded p-2" /></label>
        <button disabled={busy || !!pending} className="border border-amber-200/40 text-amber-200 rounded px-3 py-2" onClick={() => void review("availability")}>Review availability change</button><p className="text-xs text-stone-400">Or say: “JARVIS, I'm busy for two hours.” Every change requires confirmation. Private status details are not shared with callers.</p>
      </section>
      <section className="lg:col-span-2 border border-amber-200/25 rounded-xl p-5 space-y-4"><p className="text-xs uppercase tracking-widest text-stone-400">Controlled voice session</p><h3 className="text-xl">Speak, interrupt, leave a message.</h3><p className="text-sm text-stone-400">This test uses your browser microphone and speaker through an authenticated local audio connection. It does not dial a number or intercept a SIM call. Local CPU speech may pause between turns.</p>
        <div className="flex flex-wrap gap-3 items-center"><label>Greeting language <select aria-label="Call greeting language" value={language} onChange={(e) => setLanguage(e.target.value)} className="bg-black/30 border border-white/20 rounded p-2"><option value="en">English</option><option value="hi">Hindi</option></select></label><span className="text-sm text-amber-200">{callState}</span></div>
        <label className="flex gap-3 text-sm"><input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />I consent to speech recognition and a local summary of this controlled call. Raw audio and the full transcript are not retained.</label>
        <button disabled={!consent || busy || !!data?.active_calls?.length} onClick={() => void start()} className="rounded-lg bg-amber-200 text-black px-5 py-3 inline-flex items-center gap-2"><Phone size={17} /> Start controlled test call</button>
        <p className="text-xs text-stone-400">Public receptionist: disabled. Provider credentials, routing and costs need separate approval. Transfer and callback dispatch are unavailable.</p><p className="text-xs text-amber-200/80">Local Hindi and Hinglish recognition is experimental and can misrecognize names and details. Confirm recognized information; this voice lab is not ready to handle public calls.</p>
        <div className="grid sm:grid-cols-2 gap-2 text-xs text-stone-400"><p>Recognition: {data?.providers.recognition || "Loading"}</p><p>Hindi voice: {data?.providers.hindi_voice || "Loading"}</p></div>
      </section>
    </div>
    {pending && <section role="dialog" aria-label="Confirm receptionist change" className="border border-amber-200/50 rounded-xl p-5 space-y-3"><h3>Review the exact change</h3><pre className="whitespace-pre-wrap text-sm">{typeof pending.preview === "string" ? pending.preview : JSON.stringify(pending.preview, null, 2)}</pre><button disabled={busy} onClick={() => void decide(true)} className="px-4 py-2 mr-4 rounded bg-amber-200 text-black">Confirm this change</button><button disabled={busy} onClick={() => void decide(false)}>Cancel</button></section>}
    <section className="border border-white/15 rounded-xl p-5"><h3 className="text-lg mb-4">Live conversation</h3>{!data?.active_calls?.length && <p className="text-sm text-stone-400">No active call.</p>}{data?.active_calls?.map((call: any) => <div key={call.id} className="space-y-3"><p className="text-sm text-amber-200">Controlled test · {call.state} · {call.language} · {Math.max(0, Math.floor(Date.now() / 1000 - call.started_at))} seconds</p>{call.transcript.map((turn: any, index: number) => <div key={index} className="border-l border-amber-200/30 pl-3"><p className="text-xs uppercase text-stone-400">{turn.role === "user" ? "Caller (recognized speech)" : turn.guarded ? "JARVIS capability safeguard" : turn.source === "disclosure" ? "AI disclosure" : "JARVIS AI"}</p><p className="text-sm mt-1">{turn.text}</p></div>)}</div>)}</section>
    <div className="grid lg:grid-cols-2 gap-4"><section className="border border-white/15 rounded-xl p-5 space-y-3"><h3 className="flex items-center gap-2"><ShieldCheck size={18} className="text-amber-200" /> Phone access</h3><p className="text-sm text-stone-400">Existing chat pairing is preserved. Call summaries and availability controls require a separate grant and an approved updated APK.</p>{!devices.length && <p>No paired phones.</p>}{devices.filter((device) => !device.revoked_at).map((device) => <div key={device.id} className="flex flex-wrap justify-between gap-2 text-sm"><span>{device.name}</span>{device.scopes?.split(",").includes("receptionist") ? <span className="text-amber-200">Call Assistant authorized</span> : <button disabled={!!pending || busy} onClick={() => void review("grant", device.id)} className="text-amber-200">Review Call Assistant access</button>}</div>)}</section><section className="border border-white/15 rounded-xl p-5 space-y-3"><h3>Platform limits</h3><p className="text-sm text-stone-400">Android dialer and screening roles do not grant ordinary apps a cellular audio stream. This prototype uses its own IP audio session. No forwarding, dialer role, microphone permission, paid account or public listener is changed automatically.</p></section></div>
    <section className="space-y-4"><h3 className="text-xl">Call summaries</h3><p className="text-sm text-stone-400">Source quotes from recognized speech; caller identity is unverified. Summaries expire from view after seven days. No callback is promised.</p>{!data?.summaries?.length && <p className="text-stone-400">No consented call summaries yet.</p>}{data?.summaries?.map((call: any) => <article key={call.id} className="border border-white/15 rounded-xl p-5 space-y-3"><p className="text-xs text-amber-200">Controlled voice call · {new Date(call.started_at * 1000).toLocaleString()}</p><p>Caller: {call.summary.caller_name?.value || "Not provided"}</p><p>Message: {call.summary.message?.quote || "No message recognized"}</p><p className="text-sm text-stone-400">Urgency: {call.summary.urgency?.value || "Not stated"} · Callback: {call.summary.callback === null ? "Not stated" : call.summary.callback.value ? "Requested; not promised" : "Not requested"}</p><p className="text-xs text-stone-400">Unconfirmed: {call.summary.unanswered.join(", ") || "None of the extracted fields"}</p></article>)}</section>
  </div>;
}
