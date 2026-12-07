import { useEffect, useRef, useState } from "react";
import {
  Phone,
  PhoneOff,
  ShieldCheck,
  ChevronDown,
  ChevronUp,
  Mic,
  Square,
  Sparkles,
  Cloud,
  Cpu,
} from "lucide-react";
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
  Input,
  NumberInput,
  Select,
  Textarea,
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
  { value: "hinglish", label: "Hinglish / Auto" },
];

const DURATION_PRESETS = [
  { label: "30m", value: "30" },
  { label: "1h", value: "60" },
  { label: "2h", value: "120" },
];

const COLLECT_OPTIONS = [
  { id: "name", label: "Name" },
  { id: "reason", label: "Reason" },
  { id: "callback_number", label: "Callback number" },
  { id: "urgency", label: "Urgency" },
];

/**
 * Honest state-only dot-matrix visualizer: driven strictly by the discrete
 * callState emitted by CallAudioClient (no fabricated mic levels or frequency bins).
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
          } else if (state === "connected" || state === "connecting") {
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
          } else if (state === "thinking" || state === "synthesizing" || state === "transcribing") {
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

  // Realtime live transcript + latency + fallback UI state
  const [liveTranscripts, setLiveTranscripts] = useState<any[]>([]);
  const [lastLatencyMs, setLastLatencyMs] = useState<number | null>(null);
  const [fallbackNotice, setFallbackNotice] = useState("");
  const [callMeta, setCallMeta] = useState<{
    provider?: string;
    model?: string;
    disclosure?: string;
    cloud_audio_processing?: boolean;
  } | null>(null);

  // Call Brief state (immediate non-blocking owner configuration)
  const [briefPrompt, setBriefPrompt] = useState("");
  const [briefStatus, setBriefStatus] = useState("busy");
  const [briefUntil, setBriefUntil] = useState("");
  const [briefSay, setBriefSay] = useState("");
  const [briefCollect, setBriefCollect] = useState<string[]>([
    "name",
    "reason",
    "callback_number",
  ]);
  const [briefUrgent, setBriefUrgent] = useState("");
  const [briefNeverShare, setBriefNeverShare] = useState("");
  const [briefSavedMsg, setBriefSavedMsg] = useState("");
  const [briefBusy, setBriefBusy] = useState(false);
  const [recordingBrief, setRecordingBrief] = useState(false);
  const briefLoadedRef = useRef(false);
  const briefMediaRef = useRef<MediaRecorder | null>(null);
  const briefStreamRef = useRef<MediaStream | null>(null);

  const audio = useRef(new CallAudioClient());
  const previousSummary = useRef<string | null | undefined>(undefined);

  function hydrateBrief(brief: any) {
    if (!brief) return;
    setBriefStatus(brief.availability_status || "busy");
    setBriefUntil(brief.until_when || "");
    setBriefSay(brief.what_to_say || "");
    setBriefCollect(
      Array.isArray(brief.collect_fields) && brief.collect_fields.length
        ? brief.collect_fields
        : ["name", "reason", "callback_number"]
    );
    setBriefUrgent(brief.urgent_rule || "");
    setBriefNeverShare(brief.never_share || "");
  }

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
    if (snapshot.brief && !briefLoadedRef.current) {
      briefLoadedRef.current = true;
      hydrateBrief(snapshot.brief);
    }
    setData(snapshot);
    setDevices(paired);
  }

  useEffect(() => {
    audio.current.setCallbacks({
      onMeta: (meta) => setCallMeta(meta),
      onLatency: (ms) => setLastLatencyMs(Math.round(ms)),
      onFallback: (evt) => {
        setFallbackNotice(
          `Switched to offline fallback (${evt.provider}): ${evt.reason || "cloud provider unreachable"}`
        );
      },
      onError: (msg) => {
        setError(msg);
      },
      onTranscript: (turn) => {
        setLiveTranscripts((prev) => {
          const idx = typeof turn.turn_index === "number" ? turn.turn_index : -1;
          if (idx >= 0) {
            const next = [...prev];
            next[idx] = turn;
            return next;
          }
          return [...prev, turn];
        });
      },
    });
    void refresh().catch((e) => setError(e.message));
    const timer = window.setInterval(() => void refresh().catch((e) => setError(e.message)), 1500);
    return () => {
      window.clearInterval(timer);
      briefMediaRef.current?.stop();
      briefStreamRef.current?.getTracks().forEach((t) => t.stop());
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

  async function saveCallBrief(source: "text" | "voice" = "text") {
    setBriefBusy(true);
    setError("");
    setBriefSavedMsg("");
    try {
      const saved = await api.updateReceptionistBrief({
        availability_status: briefStatus,
        until_when: briefUntil,
        what_to_say: briefSay,
        collect_fields: briefCollect,
        urgent_rule: briefUrgent,
        never_share: briefNeverShare,
        source,
      });
      hydrateBrief(saved);
      setBriefSavedMsg("Call brief updated and active immediately.");
      await refresh();
    } catch (e: any) {
      setError(e?.message || "Failed to save call brief");
    } finally {
      setBriefBusy(false);
    }
  }

  async function applyBriefText(textOverride?: string, source: "text" | "voice" = "text") {
    const text = (textOverride ?? briefPrompt).trim();
    if (!text) return;
    setBriefBusy(true);
    setError("");
    setBriefSavedMsg("");
    try {
      const parsed = await api.parseReceptionistBrief(text, source, true);
      hydrateBrief(parsed);
      setBriefPrompt("");
      setBriefSavedMsg(
        `Call brief applied immediately from ${source} (${parsed.availability_status}).`
      );
      await refresh();
    } catch (e: any) {
      setError(e?.message || "Failed to apply call brief");
    } finally {
      setBriefBusy(false);
    }
  }

  async function toggleVoiceBrief() {
    if (recordingBrief && briefMediaRef.current) {
      briefMediaRef.current.stop();
      setRecordingBrief(false);
      return;
    }
    setError("");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      briefStreamRef.current = stream;
      const chunks: BlobPart[] = [];
      const recorder = new MediaRecorder(stream);
      briefMediaRef.current = recorder;
      recorder.ondataavailable = (e) => {
        if (e.data && e.data.size > 0) chunks.push(e.data);
      };
      recorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        briefStreamRef.current = null;
        briefMediaRef.current = null;
        const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
        if (blob.size > 0) {
          setBriefBusy(true);
          try {
            const stt = await api.transcribeAudioBlob(blob, "auto");
            const spoken = String(stt?.text || "").trim();
            if (!spoken) {
              setError("No speech recognized for call brief; please try again.");
            } else {
              setBriefPrompt(spoken);
              await applyBriefText(spoken, "voice");
            }
          } catch (e: any) {
            setError(e?.message || "Voice brief transcription unavailable");
          } finally {
            setBriefBusy(false);
          }
        }
      };
      recorder.start();
      setRecordingBrief(true);
    } catch (e: any) {
      setError(e?.message || "Microphone access unavailable for voice brief");
      setRecordingBrief(false);
    }
  }

  function toggleCollectField(field: string) {
    setBriefCollect((prev) =>
      prev.includes(field) ? prev.filter((item) => item !== field) : [...prev, field]
    );
  }

  async function start() {
    setBusy(true);
    setError("");
    setFallbackNotice("");
    setLiveTranscripts([]);
    setLastLatencyMs(null);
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
  const activeProvider = data?.provider_config?.provider || "gemini_live";
  const activeModel = data?.provider_config?.model || "gemini-3.8-live";
  const isCloudProvider = activeProvider === "gemini_live";
  const apiKeyConfigured = Boolean(data?.provider_config?.api_key_configured);

  const displayedTurns =
    data?.active_calls?.[0]?.transcript?.length &&
    data.active_calls[0].transcript.length > liveTranscripts.length
      ? data.active_calls[0].transcript
      : liveTranscripts.length
      ? liveTranscripts
      : data?.active_calls?.[0]?.transcript || [];

  return (
    <div className="flex-1 flex flex-col h-full overflow-hidden">
      <PageHeader
        title={COPY.pages.calls.title}
        subtitle={COPY.pages.calls.subtitle}
        chips={
          <div className="flex flex-wrap items-center gap-2">
            <Chip tone={isCloudProvider ? "success" : "neutral"}>
              {isCloudProvider ? (
                <span className="inline-flex items-center gap-1">
                  <Cloud size={12} aria-hidden="true" />
                  Gemini Live · {activeModel}
                </span>
              ) : (
                <span className="inline-flex items-center gap-1">
                  <Cpu size={12} aria-hidden="true" />
                  Offline fallback (Local CPU)
                </span>
              )}
            </Chip>
            <Chip>{COPY.pages.calls.unavailableChip}</Chip>
          </div>
        }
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
        {fallbackNotice && (
          <Banner tone="warning" role="status">
            {fallbackNotice}
          </Banner>
        )}
        {notification && (
          <Banner tone="neutral" role="status">
            {notification}
          </Banner>
        )}
        {isCloudProvider && data?.provider_config && !apiKeyConfigured && (
          <Banner tone="warning" role="status">
            Gemini Live is selected, but no Gemini API key is configured yet. Enter your API key in{" "}
            <strong>Settings → Voice &amp; Speech</strong>, or switch to{" "}
            <strong>Offline fallback (Local CPU)</strong>. Calls without a key will play the
            spoken fallback message.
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
              Or say: “JARVIS, I'm busy for two hours.” Every availability change requires
              confirmation. Use the Call Brief card to instruct the receptionist immediately without
              waiting on approval.
            </p>
          </Card>

          {/* Right: Controlled Voice Session */}
          <Card className="lg:col-span-2 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="space-y-1 max-w-xl">
                <span className="text-xs font-medium text-text-2">
                  {isCloudProvider
                    ? `Realtime Voice Session · Gemini Live (${activeModel})`
                    : "Offline Fallback Voice Session · Local CPU"}
                </span>
                <h2 className="font-display text-xl font-bold text-text">
                  Speak, interrupt, leave a message.
                </h2>
                <p className="text-[13px] text-text-2 leading-5">
                  {isCloudProvider
                    ? "Streams 16 kHz mic audio to Gemini Live and plays 24 kHz native audio with barge-in across Hindi, English, and Hinglish. Real phone routing (Twilio/Exotel) comes later."
                    : "Runs on the local CPU offline fallback pipeline (Whisper + Ollama + SAPI/Piper). Turns may pause on CPU."}
                </p>
              </div>

              {/* Honest state-only dot-matrix stage */}
              <div className="flex items-center gap-3.5 rounded-[14px] bg-surface-2 border border-line p-2.5">
                <VoiceStateDotMatrix state={callState} />
                <div className="pr-2 space-y-0.5">
                  <div className="font-dot text-lg font-bold text-text" aria-live="polite">
                    {formattedState}
                  </div>
                  <div className="text-xs text-text-3">
                    {lastLatencyMs !== null
                      ? `First audio: ${lastLatencyMs} ms`
                      : "State indicator only"}
                  </div>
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
              <div className="text-xs text-text-2 rounded-[12px] bg-surface-2 border border-line px-3 py-2.5">
                {isCloudProvider
                  ? "Opening disclosure notifies caller that audio is processed by a cloud service."
                  : "Offline fallback: audio stays on local loopback CPU."}
              </div>
            </div>

            <ConsentCard
              checked={consent}
              onChange={setConsent}
              label={
                isCloudProvider
                  ? "I consent to speech recognition, cloud realtime voice processing, and a masked local summary."
                  : "I consent to speech recognition and a local summary of this controlled call."
              }
              helperText="Raw audio is not saved; local transcript logs mask all numbers."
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
                  Offline fallback Hindi and Hinglish recognition is experimental and can
                  misrecognize names and details. Confirm recognized information; this voice lab is
                  not ready to handle public calls.
                </p>
              </div>
            </Banner>

            {/* What works today */}
            <div className="space-y-1.5">
              <h3 className="text-[13px] font-semibold text-text">What works today</h3>
              <ul className="text-xs text-text-2 space-y-1 list-disc list-inside">
                <li>
                  Realtime Gemini Live voice provider (16 kHz in / 24 kHz out, Hindi, English &amp;
                  Hinglish) with instant barge-in
                </li>
                <li>
                  Immediate non-blocking Call Brief + strict 3-tool isolation (take_message,
                  check_availability, request_callback)
                </li>
                <li>Offline local CPU fallback (Whisper + Ollama) with spoken error fallback</li>
                <li>Masked local transcript logs and structured post-call summaries</li>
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
                  <p>Cloud voice: {data?.providers.cloud_voice || "Loading"}</p>
                  <p>Offline fallback: {data?.providers.offline_fallback || "Local CPU"}</p>
                  <p>Recognition: {data?.providers.recognition || "Loading"}</p>
                  <p>Hindi voice: {data?.providers.hindi_voice || "Loading"}</p>
                  <p className="sm:col-span-2 text-text-3 leading-relaxed">
                    Public receptionist: disabled. Real phone-number routing (Twilio/Exotel) comes
                    later; this is a controlled in-app session.
                  </p>
                </div>
              )}
            </div>
          </Card>
        </div>

        {/* Call Brief Card (Voice or Text, Immediate Active) */}
        <Card className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-base font-semibold text-text flex items-center gap-2">
                <Sparkles size={16} className="text-text-2" aria-hidden="true" />
                Call Brief (active immediately)
              </h3>
              <p className="text-xs text-text-2 mt-0.5">
                Create by voice or text. Passes directly into the realtime receptionist without
                blocking on approval.
              </p>
            </div>
            <Chip tone="success">No approval block</Chip>
          </div>

          <div className="flex flex-col sm:flex-row gap-2 items-stretch sm:items-end">
            <div className="flex-1">
              <Input
                type="text"
                label="Quick brief by voice or text"
                aria-label="Quick call brief input"
                value={briefPrompt}
                onChange={(e) => setBriefPrompt(e.target.value)}
                placeholder="e.g. I'm busy in a meeting until 5 PM, tell callers I'll reply later, collect name & number, urgent if family."
              />
            </div>
            <div className="flex gap-2 shrink-0">
              <Button
                type="button"
                variant={recordingBrief ? "danger" : "secondary"}
                disabled={briefBusy}
                onClick={() => void toggleVoiceBrief()}
                className="gap-1.5"
              >
                {recordingBrief ? <Square size={14} /> : <Mic size={14} />}
                <span>{recordingBrief ? "Stop brief mic" : "Speak brief"}</span>
              </Button>
              <Button
                type="button"
                variant="primary"
                disabled={briefBusy || !briefPrompt.trim()}
                onClick={() => void applyBriefText(undefined, "text")}
              >
                Apply brief
              </Button>
            </div>
          </div>

          <div className="grid md:grid-cols-3 gap-4">
            <Select
              label="Availability status"
              ariaLabel="Call brief availability status"
              value={briefStatus}
              onChange={setBriefStatus}
              options={AVAILABILITY_OPTIONS}
            />
            <Input
              type="text"
              label="Until when"
              aria-label="Call brief until when"
              value={briefUntil}
              onChange={(e) => setBriefUntil(e.target.value)}
              placeholder="e.g. 5:00 PM or 2 hours"
            />
            <div className="space-y-1.5">
              <span className="block text-[13px] font-medium text-text-2">What to collect</span>
              <div className="flex flex-wrap gap-1.5 pt-1">
                {COLLECT_OPTIONS.map((opt) => {
                  const active = briefCollect.includes(opt.id);
                  return (
                    <button
                      key={opt.id}
                      type="button"
                      aria-pressed={active}
                      onClick={() => toggleCollectField(opt.id)}
                      className={`px-2.5 py-1.5 rounded-full text-xs border transition-colors cursor-pointer ${
                        active
                          ? "bg-surface-3 border-line-strong text-text font-medium"
                          : "bg-surface-1 border-line text-text-2 hover:text-text"
                      }`}
                    >
                      {opt.label}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          <div className="grid md:grid-cols-3 gap-4">
            <Textarea
              label="What to say"
              aria-label="Call brief what to say"
              rows={2}
              value={briefSay}
              onChange={(e) => setBriefSay(e.target.value)}
              placeholder="What the receptionist should tell callers"
            />
            <Textarea
              label="When to say it's urgent"
              aria-label="Call brief urgency rule"
              rows={2}
              value={briefUrgent}
              onChange={(e) => setBriefUrgent(e.target.value)}
              placeholder="e.g. Mark urgent for family or medical emergencies"
            />
            <Textarea
              label="What must never be shared"
              aria-label="Call brief never share"
              rows={2}
              value={briefNeverShare}
              onChange={(e) => setBriefNeverShare(e.target.value)}
              placeholder="Aadhaar, APAAR, OTPs, passwords, addresses, family details, vault"
            />
          </div>

          {briefSavedMsg && (
            <Banner tone="success" role="status">
              {briefSavedMsg}
            </Banner>
          )}

          <div className="flex justify-end">
            <Button
              type="button"
              variant="secondary"
              disabled={briefBusy}
              onClick={() => void saveCallBrief("text")}
            >
              {briefBusy ? "Saving..." : "Save Call Brief"}
            </Button>
          </div>
        </Card>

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
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-base font-semibold text-text">Live conversation</h3>
            {callMeta?.disclosure && hasActiveCall && (
              <Chip tone="neutral">
                {callMeta.cloud_audio_processing ? "Cloud audio disclosed" : "Local audio"}
              </Chip>
            )}
          </div>
          {!data?.active_calls?.length && !displayedTurns.length && (
            <p className="text-sm text-text-3">No active call.</p>
          )}
          {(data?.active_calls?.length ? data.active_calls : displayedTurns.length ? [{ id: "live", state: callState, language, started_at: Date.now() / 1000, transcript: displayedTurns }] : []).map(
            (call: any) => (
              <div key={call.id} className="space-y-3">
                <p className="text-xs font-medium text-text-2">
                  Controlled test · {call.state} · {call.language} ·{" "}
                  {Math.max(0, Math.floor(Date.now() / 1000 - call.started_at))} seconds
                  {lastLatencyMs !== null ? ` · First audio: ${lastLatencyMs} ms` : ""}
                </p>
                {(call.id === data?.active_calls?.[0]?.id ? displayedTurns : call.transcript).map(
                  (turn: any, index: number) => (
                    <div key={index} className="border-l-2 border-line-strong pl-3 space-y-0.5">
                      <p className="text-xs text-text-3 font-medium">
                        {turn.role === "user"
                          ? "Caller (recognized speech)"
                          : turn.guarded
                          ? "JARVIS capability safeguard"
                          : turn.source === "fallback"
                          ? "Spoken fallback"
                          : turn.source === "disclosure"
                          ? "AI + cloud disclosure"
                          : "JARVIS AI"}
                        {turn.delivery === "interrupted" ? " · interrupted" : ""}
                      </p>
                      <p className="text-sm text-text">{turn.text}</p>
                    </div>
                  )
                )}
              </div>
            )
          )}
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
              This prototype uses its own IP audio session. Real phone-number routing
              (Twilio/Exotel) comes later. No forwarding, dialer role, or public listener is changed
              automatically.
            </p>
          </Card>
        </div>

        {/* Call Summaries */}
        <div className="space-y-3">
          <div className="space-y-1">
            <h3 className="text-base font-semibold text-text">Call summaries</h3>
            <p className="text-xs text-text-2">
              Structured summary per call (caller, language, reason, message, urgency, suggested
              action). Transcript logs mask numbers; summaries expire after seven days.
            </p>
          </div>
          {!data?.summaries?.length && (
            <p className="text-sm text-text-3">No consented call summaries yet.</p>
          )}
          {data?.summaries?.map((call: any) => {
            const s = call.summary || {};
            const callerName = s.caller || s.caller_name?.value || "Not provided";
            const reasonText = s.reason_text || s.reason?.quote || "Not provided";
            const messageText = s.message_text || s.message?.quote || "No message recognized";
            const urgencyText =
              s.urgency_level && s.urgency_level !== "not_stated"
                ? s.urgency_level
                : s.urgency?.value || "Not stated";
            const languageText = s.language || "en";
            const suggestedAction =
              s.suggested_action || "Review message and decide whether to follow up.";
            return (
              <Card key={call.id} className="space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-xs font-medium text-text-2">
                    Controlled voice call · {formatKolkataAbsolute(call.started_at * 1000)}
                  </p>
                  <div className="flex items-center gap-1.5">
                    <Chip tone={s.provider === "gemini_live" ? "success" : "neutral"}>
                      {s.provider === "gemini_live" ? "Gemini Live" : "Offline fallback"}
                    </Chip>
                    <Chip tone={urgencyText === "urgent" ? "danger" : "neutral"}>
                      {urgencyText}
                    </Chip>
                  </div>
                </div>
                <p className="text-sm text-text">Caller: {callerName}</p>
                <p className="text-xs text-text-2">
                  Language: {languageText} · Reason: {reasonText}
                </p>
                <p className="text-sm text-text">Message: {messageText}</p>
                <p className="text-xs text-text-2">
                  Urgency: {urgencyText} · Callback:{" "}
                  {s.callback_number
                    ? `Requested (${s.callback_number})`
                    : s.callback === null || s.callback === undefined
                    ? "Not stated"
                    : s.callback.value
                    ? "Requested; not promised"
                    : "Not requested"}
                </p>
                <p className="text-xs text-text font-medium">
                  Suggested action: {suggestedAction}
                </p>
                {s.fallback_error && (
                  <p className="text-xs text-danger">Cloud fallback reason: {s.fallback_error}</p>
                )}
              </Card>
            );
          })}
        </div>
      </div>
    </div>
  );
}
