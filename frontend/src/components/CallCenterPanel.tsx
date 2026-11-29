import { useEffect, useRef, useState } from "react";
import { Phone, PhoneOff, ShieldCheck, ChevronDown, ChevronUp } from "lucide-react";
import { api } from "../api/client";
import { CallAudioClient } from "../calls/audio";
import { COPY } from "../copy";
import { PageHeader } from "./PageHeader";
import {
  Banner,
  Button,
  Card,
  Chip,
  ConfirmDialog,
  ConsentCard,
  NumberInput,
  Select,
} from "./ui";
import { formatKolkataAbsolute } from "../utils/format";

const AVAILABILITY_OPTIONS = [
  { value: "unknown", label: "Unknown" },
  { value: "available", label: "Available" },
  { value: "busy", label: "Busy" },
  { value: "meeting", label: "Meeting" },
  { value: "studying", label: "Studying" },
  { value: "sleeping", label: "Sleeping" },
  { value: "away", label: "Away" },
  { value: "custom", label: "Custom" },
];

const LANGUAGE_OPTIONS = [
  { value: "en", label: "English" },
  { value: "hi", label: "Hindi" },
];

const DURATION_PRESETS = [
  { label: "30m", value: "30" },
  { label: "1h", value: "60" },
  { label: "2h", value: "120" },
];

/**
 * Honest state-only dot-matrix visualizer: driven strictly by the discrete
 * callState emitted by CallAudioClient (no fabricated mic levels or frequency bins).
 * Caps redraws at 30fps, pauses when the tab is hidden, and freezes under reduced motion.
 */
function VoiceStateDotMatrix({ state }: { state: string }) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    if (typeof navigator !== "undefined" && /jsdom/i.test(navigator.userAgent)) return;
    let ctx: CanvasRenderingContext2D | null = null;
    try {
      ctx = canvas.getContext("2d");
    } catch {
      ctx = null;
    }
    if (!ctx) return;

    const cols = 13;
    const rows = 5;
    const width = 156;
    const height = 56;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = width * dpr;
    canvas.height = height * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const reducedMotion =
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const resolveColors = () => {
      const styles = getComputedStyle(document.documentElement);
      const isDay = document.documentElement.getAttribute("data-theme") === "day";
      const idleDot = styles.getPropertyValue("--line-strong").trim() || "rgba(128,128,120,0.3)";
      const accentRaw = styles.getPropertyValue("--accent").trim() || "#C8F25C";
      const textColor = styles.getPropertyValue("--text").trim() || "#F5F5F0";
      const success = styles.getPropertyValue("--success").trim() || "#29D398";
      const warning = styles.getPropertyValue("--warning").trim() || "#F2B84B";
      const danger = styles.getPropertyValue("--danger").trim() || "#FF5D5D";
      // In Day mode, dark ink gives higher dot contrast on pale surfaces; in Night, bright accent pops
      const speakingColor = isDay ? textColor : accentRaw;
      return { idleDot, success, warning, danger, speakingColor };
    };

    let colors = resolveColors();
    const themeObserver = new MutationObserver(() => {
      colors = resolveColors();
      draw(performance.now());
    });
    themeObserver.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-theme", "data-accent"],
    });

    const draw = (now: number) => {
      if (!ctx) return;
      ctx.clearRect(0, 0, width, height);
      const stepX = width / (cols + 1);
      const stepY = height / (rows + 1);
      const t = reducedMotion ? 0 : now / 1000;
      const midR = Math.floor(rows / 2);
      const midC = Math.floor(cols / 2);

      for (let r = 0; r < rows; r++) {
        for (let c = 0; c < cols; c++) {
          let active = false;
          let color = colors.idleDot;
          let radius = 2.4;

          if (state === "idle" || state === "ended") {
            active = r === midR && c % 2 === 0;
            color = colors.idleDot;
            radius = active ? 2.6 : 2;
          } else if (state === "connected") {
            const dist = Math.abs(c - midC) + Math.abs(r - midR);
            active = dist <= 1;
            color = active ? colors.success : colors.idleDot;
            radius = active ? 3.2 : 2.1;
          } else if (state === "listening") {
            const wave = Math.floor((t * 4) % 4);
            const dist = Math.abs(c - midC) + Math.abs(r - midR);
            active = dist === wave || dist === Math.max(0, wave - 1);
            color = active ? colors.success : colors.idleDot;
            radius = active ? 3.3 : 2.1;
          } else if (state === "thinking") {
            const pos = Math.floor((t * 7) % cols);
            active = r === midR && (c === pos || c === (pos + cols - 1) % cols);
            color = active ? colors.warning : colors.idleDot;
            radius = active ? 3.5 : 2.1;
          } else if (state === "speaking") {
            const ring = Math.floor((t * 6) % 3);
            const dist = Math.max(Math.abs(c - midC) / 2, Math.abs(r - midR));
            active = dist <= ring + 0.6;
            color = active ? colors.speakingColor : colors.idleDot;
            radius = active ? 3.4 : 2.2;
          } else {
            // interrupted / error / fallback
            active = r === midR && Math.abs(c - midC) >= 2;
            color = active ? colors.danger : colors.idleDot;
            radius = active ? 3.2 : 2.1;
          }

          ctx.beginPath();
          ctx.arc((c + 1) * stepX, (r + 1) * stepY, radius, 0, Math.PI * 2);
          ctx.fillStyle = color;
          ctx.fill();
        }
      }
    };

    draw(performance.now());
    if (reducedMotion || state === "idle" || state === "ended") {
      return () => themeObserver.disconnect();
    }

    let rafId = 0;
    let lastFrame = 0;
    const tick = (now: number) => {
      if (!document.hidden && now - lastFrame >= 33) {
        lastFrame = now;
        draw(now);
      }
      rafId = window.requestAnimationFrame(tick);
    };
    const onVisChange = () => {
      if (!document.hidden) draw(performance.now());
    };
    document.addEventListener("visibilitychange", onVisChange);
    rafId = window.requestAnimationFrame(tick);

    return () => {
      window.cancelAnimationFrame(rafId);
      document.removeEventListener("visibilitychange", onVisChange);
      themeObserver.disconnect();
    };
  }, [state]);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className="w-[156px] h-[56px] rounded-[12px] bg-surface-2 border border-line shrink-0"
    />
  );
}

export function CallCenterPanel() {
  const [data, setData] = useState<any>(null);
  const [devices, setDevices] = useState<any[]>([]);
  const [state, setState] = useState("unknown");
  const [minutes, setMinutes] = useState("120");
  const [pending, setPending] = useState<any>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [consent, setConsent] = useState(false);
  const [language, setLanguage] = useState("en");
  const [callState, setCallState] = useState("idle");
  const [notification, setNotification] = useState("");
  const [techOpen, setTechOpen] = useState(false);
  const audio = useRef(new CallAudioClient());
  const previousSummary = useRef<string | null | undefined>(undefined);

  async function refresh() {
    const [snapshot, paired] = await Promise.all([api.receptionistStatus(), api.companionDevices()]);
    if (
      previousSummary.current !== undefined &&
      snapshot.summaries[0]?.id &&
      snapshot.summaries[0].id !== previousSummary.current
    ) {
      setNotification("New call summary is ready below.");
    }
    previousSummary.current = snapshot.summaries[0]?.id || null;
    setData(snapshot);
    setDevices(paired);
  }

  useEffect(() => {
    void refresh().catch((e) => setError(e.message));
    const timer = window.setInterval(() => void refresh().catch((e) => setError(e.message)), 1500);
    return () => {
      window.clearInterval(timer);
      void audio.current.stop();
    };
  }, []);

  async function review(kind: "availability" | "grant", deviceId?: string) {
    setBusy(true);
    setError("");
    try {
      const body =
        kind === "availability"
          ? {
              state,
              until_at: minutes ? Date.now() / 1000 + Number(minutes) * 60 : null,
              note: "",
            }
          : { device_id: deviceId };
      const result =
        kind === "availability"
          ? await api.receptionistAvailability(body)
          : await api.receptionistGrant(body);
      if (result.requires_confirmation) setPending({ kind, body, ...result });
      else throw new Error("The change was not confirmed. Refresh and review again.");
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function decide(approved: boolean) {
    setBusy(true);
    setError("");
    try {
      await api.companionDecision(pending.approval_id, approved);
      if (approved) {
        const body = { ...pending.body, approval_id: pending.approval_id };
        const result =
          pending.kind === "availability"
            ? await api.receptionistAvailability(body)
            : await api.receptionistGrant(body);
        if (result.success === false || result.requires_confirmation) {
          throw new Error(result.error || "Change unavailable");
        }
      }
      setPending(null);
      await refresh();
    } catch (e: any) {
      setError(e.message);
    } finally {
      if (!approved) setPending(null);
      setBusy(false);
    }
  }

  async function start() {
    setBusy(true);
    setError("");
    try {
      await audio.current.start(language, consent, setCallState);
    } catch (e: any) {
      if (e.name !== "AbortError") setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function stop() {
    setCallState("idle");
    const stopped = await Promise.allSettled([audio.current.stop(), api.receptionistStop()]);
    const failed = stopped.find((result) => result.status === "rejected");
    if (failed?.status === "rejected") setError(String(failed.reason));
    try {
      await refresh();
    } catch (e: any) {
      setError(e.message);
    }
  }

  const hasActiveCall = !!data?.active_calls?.length;
  const formattedState = callState.charAt(0).toUpperCase() + callState.slice(1);

  return (
    <div className="flex-1 flex flex-col h-full overflow-hidden">
      <PageHeader
        title={COPY.pages.calls.title}
        subtitle={COPY.pages.calls.subtitle}
        chips={<Chip>{COPY.pages.calls.unavailableChip}</Chip>}
        actions={
          <Button variant="danger" onClick={() => void stop()} className="gap-2">
            <PhoneOff size={16} aria-hidden="true" />
            Stop receptionist
          </Button>
        }
      />

      <div className="flex-1 overflow-y-auto p-6 space-y-5 max-w-[1440px]">
        {error && (
          <Banner tone="danger" role="alert">
            {error}
          </Banner>
        )}
        {notification && (
          <Banner tone="neutral" role="status">
            {notification}
          </Banner>
        )}

        <div className="grid lg:grid-cols-3 gap-5">
          {/* Left: Availability */}
          <Card className="space-y-4">
            <div className="space-y-1">
              <h2 className="text-sm font-semibold text-text-2">Your availability</h2>
              <div className="flex items-center gap-2">
                <p className="font-display text-2xl font-bold text-text capitalize">
                  {data?.availability.state || "Unknown"}
                </p>
                <Chip tone={data?.availability.state === "available" ? "success" : "neutral"}>
                  Current
                </Chip>
              </div>
              <p className="text-xs text-text-3">
                {data?.availability.until_at
                  ? "Until " + formatKolkataAbsolute(data.availability.until_at * 1000)
                  : "No expiry set"}
              </p>
            </div>

            <Select
              label="New status"
              ariaLabel="Receptionist availability"
              value={state}
              onChange={setState}
              options={AVAILABILITY_OPTIONS}
              disabled={!!pending}
            />

            <NumberInput
              label="Duration in minutes"
              ariaLabel="Availability duration"
              value={minutes}
              onChange={setMinutes}
              min={1}
              max={1440}
              disabled={!!pending}
              presets={DURATION_PRESETS}
              helperText="Blank until changed"
            />

            <Button
              variant="secondary"
              disabled={busy || !!pending}
              onClick={() => void review("availability")}
              className="w-full"
            >
              Review availability change
            </Button>

            <p className="text-xs text-text-3 leading-relaxed">
              Or say: “JARVIS, I'm busy for two hours.” Every change requires confirmation.
              Private status details are not shared with callers.
            </p>
          </Card>

          {/* Right: Controlled Voice Session */}
          <Card className="lg:col-span-2 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="space-y-1 max-w-xl">
                <span className="text-xs font-medium text-text-2">Controlled voice session</span>
                <h2 className="font-display text-xl font-bold text-text">
                  Speak, interrupt, leave a message.
                </h2>
                <p className="text-[13px] text-text-2 leading-5">
                  This test uses your browser microphone and speaker through an authenticated
                  local audio connection. It does not dial a number or intercept a SIM call.
                  Local CPU speech may pause between turns.
                </p>
              </div>

              {/* Honest state-only dot-matrix stage */}
              <div className="flex items-center gap-3.5 rounded-[14px] bg-surface-2 border border-line p-2.5">
                <VoiceStateDotMatrix state={callState} />
                <div className="pr-2 space-y-0.5">
                  <div className="font-dot text-lg font-bold text-text" aria-live="polite">
                    {formattedState}
                  </div>
                  <div className="text-xs text-text-3">State indicator only</div>
                </div>
              </div>
            </div>

            <div className="grid sm:grid-cols-2 gap-4 items-end">
              <Select
                label="Greeting language"
                ariaLabel="Call greeting language"
                value={language}
                onChange={setLanguage}
                options={LANGUAGE_OPTIONS}
              />
            </div>

            <ConsentCard
              checked={consent}
              onChange={setConsent}
              label="I consent to speech recognition and a local summary of this controlled call."
              helperText="Raw audio and the full transcript are not retained."
            />

            <div className="flex flex-wrap items-center gap-3">
              <Button
                variant="primary"
                disabled={!consent || busy || hasActiveCall}
                onClick={() => void start()}
                className="gap-2"
              >
                <Phone size={17} aria-hidden="true" />
                Start controlled test call
              </Button>
              {!consent && (
                <span className="text-xs text-text-2">
                  Confirm consent above to start the test call.
                </span>
              )}
              {consent && hasActiveCall && (
                <span className="text-xs text-text-2">
                  Stop the active test call before starting a new one.
                </span>
              )}
            </div>

            {/* Before you start — warnings */}
            <Banner tone="warning">
              <div className="space-y-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold text-[13px] text-text">Before you start</span>
                  <Chip tone="sticker">{COPY.pages.calls.experimentalSticker}</Chip>
                </div>
                <p className="text-xs text-text-2 leading-relaxed">
                  Local Hindi and Hinglish recognition is experimental and can misrecognize names
                  and details. Confirm recognized information; this voice lab is not ready to
                  handle public calls.
                </p>
              </div>
            </Banner>

            {/* What works today */}
            <div className="space-y-1.5">
              <h3 className="text-[13px] font-semibold text-text">What works today</h3>
              <ul className="text-xs text-text-2 space-y-1 list-disc list-inside">
                <li>Authenticated local browser-to-backend voice session</li>
                <li>Local speech recognition (Whisper) with English and experimental Hindi</li>
                <li>Structured local call summary after each test session</li>
                <li>Confirmation-gated availability status changes</li>
              </ul>
            </div>

            {/* Technical details — collapsed */}
            <div className="pt-1 border-t border-line">
              <button
                type="button"
                aria-expanded={techOpen}
                className="flex items-center gap-1.5 text-xs font-medium text-text-2 hover:text-text cursor-pointer"
                onClick={() => setTechOpen(!techOpen)}
              >
                {techOpen ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                Technical details
              </button>
              {techOpen && (
                <div className="mt-2.5 grid sm:grid-cols-2 gap-2 text-xs text-text-2 rounded-[12px] bg-surface-2 border border-line p-3">
                  <p>Recognition: {data?.providers.recognition || "Loading"}</p>
                  <p>Hindi voice: {data?.providers.hindi_voice || "Loading"}</p>
                  <p className="sm:col-span-2 text-text-3 leading-relaxed">
                    Public receptionist: disabled. Provider credentials, routing and costs need
                    separate approval. Transfer and callback dispatch are unavailable.
                  </p>
                </div>
              )}
            </div>
          </Card>
        </div>

        {/* Pending approval dialog */}
        <ConfirmDialog
          open={!!pending}
          onCancel={() => void decide(false)}
          onConfirm={() => void decide(true)}
          title="Review the exact change"
          destructive={false}
          description={
            <pre className="whitespace-pre-wrap text-xs font-mono text-text bg-surface-2 rounded-[12px] p-3 border border-line">
              {pending
                ? typeof pending.preview === "string"
                  ? pending.preview
                  : JSON.stringify(pending.preview, null, 2)
                : ""}
            </pre>
          }
          confirmLabel="Confirm this change"
          cancelLabel="Cancel"
          busy={busy}
        />

        {/* Live Conversation */}
        <Card className="space-y-3">
          <h3 className="text-base font-semibold text-text">Live conversation</h3>
          {!data?.active_calls?.length && (
            <p className="text-sm text-text-3">No active call.</p>
          )}
          {data?.active_calls?.map((call: any) => (
            <div key={call.id} className="space-y-3">
              <p className="text-xs font-medium text-text-2">
                Controlled test · {call.state} · {call.language} ·{" "}
                {Math.max(0, Math.floor(Date.now() / 1000 - call.started_at))} seconds
              </p>
              {call.transcript.map((turn: any, index: number) => (
                <div key={index} className="border-l-2 border-line-strong pl-3 space-y-0.5">
                  <p className="text-xs text-text-3 font-medium">
                    {turn.role === "user"
                      ? "Caller (recognized speech)"
                      : turn.guarded
                      ? "JARVIS capability safeguard"
                      : turn.source === "disclosure"
                      ? "AI disclosure"
                      : "JARVIS AI"}
                  </p>
                  <p className="text-sm text-text">{turn.text}</p>
                </div>
              ))}
            </div>
          ))}
        </Card>

        {/* Phone access + Platform limits */}
        <div className="grid lg:grid-cols-2 gap-5">
          <Card className="space-y-3">
            <h3 className="flex items-center gap-2 text-base font-semibold text-text">
              <ShieldCheck size={18} className="text-text-2" aria-hidden="true" />
              Phone access
            </h3>
            <p className="text-sm text-text-2 leading-relaxed">
              Existing chat pairing is preserved. Call summaries and availability controls require
              a separate grant and an approved updated APK.
            </p>
            {!devices.length && <p className="text-sm text-text-3">No paired phones.</p>}
            {devices
              .filter((device) => !device.revoked_at)
              .map((device) => (
                <div key={device.id} className="flex flex-wrap items-center justify-between gap-2 text-sm">
                  <span className="text-text">{device.name}</span>
                  {device.scopes?.split(",").includes("receptionist") ? (
                    <Chip tone="success">Call assistant authorized</Chip>
                  ) : (
                    <Button
                      variant="secondary"
                      size="sm"
                      disabled={!!pending || busy}
                      onClick={() => void review("grant", device.id)}
                    >
                      Review call assistant access
                    </Button>
                  )}
                </div>
              ))}
          </Card>

          <Card className="space-y-3">
            <h3 className="text-base font-semibold text-text">Platform limits</h3>
            <p className="text-sm text-text-2 leading-relaxed">
              Android dialer and screening roles do not grant ordinary apps a cellular audio stream.
              This prototype uses its own IP audio session. No forwarding, dialer role, microphone
              permission, paid account or public listener is changed automatically.
            </p>
          </Card>
        </div>

        {/* Call Summaries */}
        <div className="space-y-3">
          <div className="space-y-1">
            <h3 className="text-base font-semibold text-text">Call summaries</h3>
            <p className="text-xs text-text-2">
              Source quotes from recognized speech; caller identity is unverified. Summaries expire
              from view after seven days. No callback is promised.
            </p>
          </div>
          {!data?.summaries?.length && (
            <p className="text-sm text-text-3">No consented call summaries yet.</p>
          )}
          {data?.summaries?.map((call: any) => (
            <Card key={call.id} className="space-y-2">
              <p className="text-xs font-medium text-text-2">
                Controlled voice call · {formatKolkataAbsolute(call.started_at * 1000)}
              </p>
              <p className="text-sm text-text">
                Caller: {call.summary.caller_name?.value || "Not provided"}
              </p>
              <p className="text-sm text-text">
                Message: {call.summary.message?.quote || "No message recognized"}
              </p>
              <p className="text-xs text-text-2">
                Urgency: {call.summary.urgency?.value || "Not stated"} · Callback:{" "}
                {call.summary.callback === null
                  ? "Not stated"
                  : call.summary.callback.value
                  ? "Requested; not promised"
                  : "Not requested"}
              </p>
              <p className="text-xs text-text-3">
                Unconfirmed: {call.summary.unanswered.join(", ") || "None of the extracted fields"}
              </p>
            </Card>
          ))}
        </div>
      </div>
    </div>
  );
}
