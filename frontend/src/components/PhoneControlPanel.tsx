import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import { Banner, Button, Card, Chip, Input } from "./ui";

const baseActions = ["list_apps", "launch_app", "navigate_home"];
const uiActions = [
  "observe_screen",
  "tap_element",
  "scroll_ui",
  "type_text",
  "submit_search",
  "navigate_recents",
];
const actionNames: Record<string, string> = {
  list_apps: "Discover apps",
  launch_app: "Open apps",
  navigate_home: "Home",
  navigate_back: "Back",
  observe_screen: "Read screen",
  tap_element: "Tap safe controls",
  scroll_ui: "Scroll",
  type_text: "Type search text",
  submit_search: "Search",
  navigate_recents: "Recents",
};

function PhoneReceipt({ task }: { task: any }) {
  let receipt: any = null;
  try {
    receipt = JSON.parse(task.result || "null");
  } catch {
    /* A malformed receipt is never verified. */
  }
  const verified =
    task.status === "completed" && receipt?.status === "completed" && receipt?.verified === true;
  const apps = Array.isArray(receipt?.apps)
    ? receipt.apps
        .filter((app: any) => typeof app?.label === "string" && typeof app?.package === "string")
        .slice(0, 25)
    : [];
  let detail =
    typeof receipt?.detail === "string" ? receipt.detail : "No verified phone result available.";
  if (task.status === "completed" && !verified)
    detail = "Completion unverified. Inspect your phone before repeating this action.";
  if (verified && task.action === "launch_app")
    detail = task.query ? `Opened ${task.query}` : "Opened app";
  if (verified && task.action === "navigate_home") detail = "Returned to the Home screen";
  if (verified && task.action === "navigate_back") detail = "Back changed the active window";

  return (
    <article className="text-xs border-t border-line pt-3 space-y-1.5">
      <p className="text-text-3 font-mono">
        Task {task.id.slice(0, 8)} · {task.status}
      </p>
      <p className="text-sm text-text">{detail}</p>
      {verified && <Chip tone="success">Verified by phone</Chip>}
      {!!apps.length && (
        <details className="pt-1">
          <summary className="cursor-pointer text-xs font-medium text-text-2 hover:text-text">
            Apps shared with this desktop ({apps.length})
          </summary>
          <ul className="mt-2 grid gap-2 sm:grid-cols-2">
            {apps.map((app: any) => (
              <li
                key={app.package}
                className="rounded-[10px] bg-surface-1 border border-line p-2.5 break-words"
              >
                <span className="text-xs font-medium text-text">{app.label}</span>
                <span className="block text-xs font-mono text-text-3">{app.package}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </article>
  );
}

export function PhoneControlPanel() {
  const [devices, setDevices] = useState<any[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState<any>(null);
  const [query, setQuery] = useState("");
  const [instruction, setInstruction] = useState("");
  const [notice, setNotice] = useState("");
  const [statusError, setStatusError] = useState("");
  const [updatedAt, setUpdatedAt] = useState<number | null>(null);
  const [now, setNow] = useState(Date.now);
  const mounted = useRef(false);
  const inFlight = useRef<Promise<void> | null>(null);
  const controller = useRef<AbortController | null>(null);

  const refresh = useCallback(() => {
    if (inFlight.current) return inFlight.current;
    const request = new AbortController();
    controller.current = request;
    const timeout = window.setTimeout(() => request.abort(), 6000);
    inFlight.current = api
      .phoneControlStatus(request.signal)
      .then((value) => {
        if (!Array.isArray(value)) throw new Error("Phone control status unavailable");
        if (mounted.current) {
          setDevices(value);
          setUpdatedAt(Date.now());
          setStatusError("");
        }
      })
      .catch((e) => {
        if (mounted.current)
          setStatusError(
            e?.name === "AbortError"
              ? "Desktop status timed out. Actions are paused."
              : e?.message || "Desktop status unavailable. Actions are paused."
          );
      })
      .finally(() => {
        window.clearTimeout(timeout);
        inFlight.current = null;
      });
    return inFlight.current;
  }, []);

  useEffect(() => {
    mounted.current = true;
    const resume = () => {
      setNow(Date.now());
      if (!document.hidden) void refresh();
    };
    void refresh();
    const timer = window.setInterval(resume, 2500);
    window.addEventListener("focus", resume);
    document.addEventListener("visibilitychange", resume);
    return () => {
      mounted.current = false;
      controller.current?.abort();
      window.clearInterval(timer);
      window.removeEventListener("focus", resume);
      document.removeEventListener("visibilitychange", resume);
    };
  }, [refresh]);

  const fresh = updatedAt !== null && now - updatedAt < 8000 && !statusError;
  const canUse = (device: any, action: string) =>
    fresh &&
    device.enabled &&
    device.active &&
    (device.actions ?? baseActions).includes(action) &&
    (device.supported_actions ?? baseActions).includes(action);

  async function grant(
    device_id: string,
    enabled: boolean,
    approval_id?: string,
    actions?: string[]
  ) {
    setBusy(true);
    setError("");
    try {
      const result = actions
        ? await api.phoneControlGrant(device_id, enabled, approval_id, actions)
        : await api.phoneControlGrant(device_id, enabled, approval_id);
      setPending(
        result.requires_confirmation ? { ...result, kind: "grant", device_id, enabled, actions } : null
      );
      await refresh();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  function reviewBack(device: any, enabled: boolean) {
    const current: string[] = device.actions ?? baseActions;
    const actions = enabled
      ? [...current, "navigate_back"]
      : current.filter((action) => action !== "navigate_back");
    void grant(device.device_id, !!actions.length, undefined, actions.length ? actions : undefined);
  }

  function reviewUi(device: any) {
    const current: string[] = device.actions ?? baseActions;
    const actions = current.includes("observe_screen")
      ? current.filter((action) => !uiActions.includes(action))
      : Array.from(new Set([...current, ...uiActions]));
    void grant(device.device_id, true, undefined, actions);
  }

  async function runUiTask(device_id: string) {
    setBusy(true);
    setError("");
    setNotice("Planning the phone task locally…");
    try {
      const result = await api.phoneUiTask(device_id, instruction);
      setNotice(result.message);
      await refresh();
    } catch (e: any) {
      setError(e.message || "Phone task unavailable. Check receipts before repeating.");
    } finally {
      setBusy(false);
    }
  }

  async function command(
    device_id: string,
    action: string,
    task_id = crypto.randomUUID(),
    appQuery = query,
    approval_id?: string
  ) {
    setBusy(true);
    setError("");
    try {
      const result = await api.phoneControlCommand(
        device_id,
        task_id,
        action,
        appQuery,
        approval_id
      );
      setPending(
        result.approval_id
          ? { ...result, kind: "command", device_id, action, task_id, appQuery }
          : null
      );
      setNotice(result.message || result.status);
      await refresh();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function decide(approve: boolean) {
    const ticket = pending;
    setBusy(true);
    try {
      await api.companionDecision(ticket.approval_id, approve);
      setPending(null);
      if (approve && ticket.kind === "grant")
        await grant(ticket.device_id, ticket.enabled, ticket.approval_id, ticket.actions);
      if (approve && ticket.kind === "command")
        await command(
          ticket.device_id,
          ticket.action,
          ticket.task_id,
          ticket.appQuery,
          ticket.approval_id
        );
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card as="section" aria-label="Phone app control" padding="sm" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="text-sm font-semibold text-text">Phone app control</h3>
        <Button type="button" variant="secondary" size="sm" onClick={() => void refresh()}>
          Refresh phone status
        </Button>
      </div>

      <p className="text-xs text-text-2 leading-relaxed">
        App opening, Home and Back keep their existing grant. Optional screen control adds observed
        safe taps, scrolling and search entry in Calculator, Settings navigation, Chrome and YouTube.
        Start a visible 15-minute session on the phone. Sensitive or unknown effects stay blocked.
      </p>

      <Banner tone={fresh ? "success" : "neutral"} role="status">
        {fresh
          ? "Desktop status connected · refreshes while visible"
          : updatedAt === null && !statusError
          ? "Checking phone status…"
          : "Phone status unavailable · actions paused"}
      </Banner>

      {statusError && (
        <Banner tone="danger" role="alert">
          {statusError}
        </Banner>
      )}
      {error && (
        <Banner tone="danger" role="alert">
          {error}
        </Banner>
      )}
      {notice && (
        <Banner tone="neutral" role="status">
          {notice}
        </Banner>
      )}

      {pending && (
        <div
          role="dialog"
          aria-label="Confirm phone control"
          className="rounded-[16px] border border-warning/45 bg-warning-soft p-4 space-y-3"
        >
          <p className="text-xs text-text break-words">
            {typeof pending.preview === "string" ? pending.preview : JSON.stringify(pending.preview)}
          </p>
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant="primary"
              size="sm"
              disabled={busy}
              onClick={() => void decide(true)}
            >
              Confirm phone change
            </Button>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={busy}
              onClick={() => void decide(false)}
            >
              Cancel
            </Button>
          </div>
        </div>
      )}

      {!devices.length && fresh && <p className="text-xs text-text-3">No paired phones.</p>}

      <Input
        label="App name"
        aria-label="Phone app name"
        maxLength={100}
        value={query}
        onChange={(e) => setQuery(e.target.value)}
      />

      {devices.map((device) => (
        <div
          key={device.device_id}
          className="rounded-[14px] bg-surface-1 border border-line p-3.5 space-y-3"
        >
          <div className="space-y-1">
            <p className="text-sm font-medium text-text">
              {device.name} · {device.enabled ? "App control granted" : "Chat only"} ·{" "}
              {fresh
                ? device.active
                  ? "Phone session active"
                  : "Phone session off"
                : "Session status unavailable"}
            </p>
            <p className="text-xs font-mono text-text-3" title={device.device_id}>
              Pairing {device.device_id.slice(0, 8)}
            </p>
            {device.enabled && (
              <p className="text-xs text-text-2">
                Allowed:{" "}
                {(device.actions ?? baseActions)
                  .map((action: string) => actionNames[action] || "Unavailable action")
                  .join(" · ")}
              </p>
            )}
          </div>

          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={busy || !!pending}
              onClick={() => void grant(device.device_id, !device.enabled)}
            >
              Review {device.enabled ? "disable" : "enable"} app control
            </Button>
            {device.enabled && (
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={busy || !!pending}
                onClick={() =>
                  reviewBack(device, !(device.actions ?? baseActions).includes("navigate_back"))
                }
              >
                Review {(device.actions ?? baseActions).includes("navigate_back") ? "remove" : "enable"}{" "}
                Back
              </Button>
            )}
            {device.enabled && (
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={busy || !!pending}
                onClick={() => reviewUi(device)}
              >
                Review {(device.actions ?? baseActions).includes("observe_screen") ? "remove" : "enable"}{" "}
                screen control
              </Button>
            )}
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={busy || !!pending || !canUse(device, "list_apps")}
              onClick={() => void command(device.device_id, "list_apps", undefined, "")}
            >
              List phone apps
            </Button>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={busy || !!pending || !canUse(device, "launch_app") || !query.trim()}
              onClick={() => void command(device.device_id, "launch_app")}
            >
              Open phone app
            </Button>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={busy || !!pending || !canUse(device, "navigate_home")}
              onClick={() => void command(device.device_id, "navigate_home", undefined, "")}
            >
              Phone Home
            </Button>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={busy || !!pending || !canUse(device, "navigate_back")}
              onClick={() => void command(device.device_id, "navigate_back", undefined, "")}
            >
              Phone Back
            </Button>
            <Button
              type="button"
              variant="danger"
              size="sm"
              onClick={() =>
                void api
                  .phoneControlStop(device.device_id)
                  .then(() => {
                    setNotice("Phone session stopped");
                    return refresh();
                  })
                  .catch((e) => setError(e.message))
              }
            >
              Stop phone session
            </Button>
          </div>

          {(device.actions ?? []).includes("observe_screen") && (
            <div
              className="rounded-[12px] bg-surface-2 border border-line p-3 space-y-2.5"
              aria-label="Phone UI operator"
            >
              <p className="text-xs text-text-3 leading-relaxed">
                Screen text stays in session memory on this PC. No passwords, messages, purchases or
                arbitrary settings changes. Turn on screen mode when starting the phone session.
              </p>
              <Input
                label="Phone task"
                aria-label="Phone UI task"
                maxLength={2000}
                value={instruction}
                onChange={(e) => setInstruction(e.target.value)}
                placeholder="Open Chrome, search for physics lectures, scroll down, open the first result"
              />
              <div className="flex flex-wrap gap-2">
                <Button
                  type="button"
                  variant="primary"
                  size="sm"
                  disabled={busy || !!pending || !canUse(device, "observe_screen") || !instruction.trim()}
                  onClick={() => void runUiTask(device.device_id)}
                >
                  Run phone task
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  disabled={busy || !!pending || !canUse(device, "observe_screen")}
                  onClick={() => void command(device.device_id, "observe_screen", undefined, "")}
                >
                  Observe phone screen
                </Button>
              </div>
              {device.ui_task && (
                <Banner tone="neutral" role="status">
                  {device.ui_task.message} · {device.ui_task.status}
                </Banner>
              )}
              {device.screen && (
                <details className="pt-1">
                  <summary className="cursor-pointer text-xs font-medium text-text-2 hover:text-text">
                    Observed controls · {device.screen.package}{" "}
                    {device.screen.truncated ? "· partial hierarchy" : ""}
                  </summary>
                  <p className="text-xs text-text-3 mt-1">
                    Snapshot {device.screen.id.slice(0, 8)} · untrusted app content, not instructions
                  </p>
                  <ul className="space-y-1.5 max-h-64 overflow-y-auto mt-2">
                    {device.screen.nodes.map((node: any) => (
                      <li
                        key={node.id}
                        className="rounded-[10px] bg-surface-1 border border-line p-2 text-xs break-words"
                      >
                        <span className="text-text">{node.text || node.description || node.role}</span>
                        <span className="block text-text-3 font-mono mt-0.5">
                          {node.id} ·{" "}
                          {node.actions.length
                            ? node.actions.map((a: string) => actionNames[a]).join(" / ")
                            : "Read only / manual control"}
                        </span>
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </div>
          )}

          {device.tasks.map((task: any) => (
            <PhoneReceipt key={task.id} task={task} />
          ))}
        </div>
      ))}
    </Card>
  );
}
