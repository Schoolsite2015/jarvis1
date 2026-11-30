import { useCallback, useEffect, useRef, useState } from "react";
import { Lock } from "lucide-react";
import { getBaseUrl, getSessionToken } from "../api/client";
import { VaultHistoryPanel, type VaultHistory, type VaultVersion } from "./VaultHistoryPanel";
import {
  PrivateSandbox,
  VaultReceiptReviewPanel,
  VaultSandboxSelection,
  type HandoffReceiptCollection,
  type PrivateField,
  type PrivateMapping,
  type SandboxDomStatus,
} from "./VaultSandboxPanel";
import { LiveFormAssistant, type FormRequest } from "./LiveFormAssistant";
import { VaultIntakePanel } from "./VaultIntakePanel";
import { VaultRetentionControls, type VaultLifecycleAction, type VaultLifecycleState } from "./VaultRetentionControls";
import { Banner, Button, Card, Chip, Input, Select, Tabs } from "./ui";

type Entry = VaultVersion & { label: string; kind: string; lifecycle?: VaultLifecycleState };
type Access = { capability: string; lease_id: string };
type Pending = {
  path: string;
  body: Record<string, string>;
  approval_id: string;
  description: string;
  label?: string;
  targets?: string[];
  sequence?: number;
  parent?: string;
  source?: string;
  viewVersion?: number;
  current?: boolean;
  handoff?: PrivateMapping[];
  lifecycle?: {
    root_id: string;
    entry_id: string;
    action: string;
    versions_retained: number;
    review_on: string;
    upgrades_format: boolean;
  };
};

const INACTIVE_DOM_STATUS: SandboxDomStatus = {
  state: "inactive",
  operationId: null,
  summary:
    "No active private sandbox is currently open in this HUD. Historical server claims never prove current DOM values.",
  checkedAt: null,
};

const KIND_OPTIONS = [
  { value: "note", label: "Note" },
  { value: "identity", label: "Identity" },
  { value: "contact", label: "Contact" },
  { value: "credential", label: "Credential" },
];

export function VaultPanel({
  halted = false,
  workflow = false,
  command,
  initialTab = "entries",
}: {
  halted?: boolean;
  workflow?: boolean;
  command?: FormRequest;
  initialTab?: "entries" | "intake";
}) {
  const client = useRef(crypto.randomUUID().replace(/-/g, ""));
  const access = useRef<Access | null>(null);
  const generation = useRef(0);
  const mounted = useRef(true);
  const busyRef = useRef(false);
  const clearing = useRef(false);
  const workflowRef = useRef(workflow);
  workflowRef.current = workflow;
  const initialTabRef = useRef(initialTab);
  initialTabRef.current = initialTab;
  const [busy, setBusy] = useState(false);
  const [unlocked, setUnlocked] = useState(false);
  const [available, setAvailable] = useState(false);
  const [initialized, setInitialized] = useState(false);
  const [items, setItems] = useState<Entry[]>([]);
  const [viewMode, setViewMode] = useState<"active" | "archived" | "intake">(
    initialTab === "intake" ? "intake" : "active"
  );
  const [editing, setEditing] = useState<Entry | null>(null);
  const [history, setHistory] = useState<VaultHistory | null>(null);
  const [label, setLabel] = useState("");
  const [kind, setKind] = useState("note");
  const [value, setValue] = useState("");
  const [pending, setPending] = useState<Pending | null>(null);
  const [revealed, setRevealed] = useState<{ id: string; value: string } | null>(null);
  const [sandboxFields, setSandboxFields] = useState<PrivateField[] | null>(null);
  const [sandboxOperationId, setSandboxOperationId] = useState<string | null>(null);
  const [sandboxDomStatus, setSandboxDomStatus] = useState<SandboxDomStatus>(INACTIVE_DOM_STATUS);
  const [receipts, setReceipts] = useState<HandoffReceiptCollection | null>(null);
  const clearSandbox = useCallback(() => {
    setSandboxFields(null);
    setSandboxOperationId(null);
    setSandboxDomStatus({
      state: "cleared",
      operationId: null,
      summary: "Current private sandbox cleared; no live private values remain in DOM.",
      checkedAt: new Date().toISOString(),
    });
  }, []);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [seconds, setSeconds] = useState(0);
  const [shielded, setShielded] = useState(false);
  const deadline = useRef(0);
  const startedCommands = useRef(new Set<string>());

  const request = useCallback(
    async (path: string, body?: Record<string, string>, credential = access.current) => {
      const response = await fetch(`${getBaseUrl()}${path}`, {
        method: body === undefined ? "GET" : "POST",
        cache: "no-store",
        keepalive: path === "/vault/lock" || path === "/vault/live/close",
        headers: {
          Authorization: `Bearer ${getSessionToken()}`,
          "Content-Type": "application/json",
          "X-Jarvis-Vault-Client": client.current,
          ...(credential ? { "X-Jarvis-Vault": credential.capability } : {}),
        },
        ...(body === undefined ? {} : { body: JSON.stringify(body) }),
      });
      const data = await response.json();
      if (!response.ok)
        throw new Error(typeof data.detail === "string" ? data.detail : "Vault request unavailable");
      return data;
    },
    []
  );

  const clear = useCallback(async () => {
    generation.current++;
    setSandboxFields(null);
    setSandboxOperationId(null);
    setSandboxDomStatus(INACTIVE_DOM_STATUS);
    setReceipts(null);
    deadline.current = 0;
    setValue("");
    setLabel("");
    setItems([]);
    setRevealed(null);
    setPending(null);
    setUnlocked(false);
    setSeconds(0);
    setEditing(null);
    setHistory(null);
    setViewMode(initialTabRef.current === "intake" ? "intake" : "active");
    const previous = access.current;
    if (previous && !clearing.current) {
      clearing.current = true;
      try {
        await new Promise<void>((resolve) => requestAnimationFrame(() => resolve()));
        await request("/vault/lock", {}, previous);
        if (access.current === previous) access.current = null;
        if (mounted.current) {
          const status = await request("/vault/status");
          setShielded(Boolean(status.display_shield));
        }
      } catch {
        if (mounted.current)
          setError(
            "Private content cleared. Display acknowledgement failed; retry Lock. For a lost display, close all old Vault windows and use exact-approved screen shield recovery."
          );
      } finally {
        clearing.current = false;
      }
    }
  }, [request]);

  useEffect(() => {
    setViewMode(initialTab === "intake" ? "intake" : "active");
  }, [initialTab]);

  useEffect(() => {
    mounted.current = true;
    void request("/vault/status")
      .then((data) => {
        if (mounted.current) {
          setAvailable(data.available);
          setInitialized(Boolean(data.initialized));
          setShielded(Boolean(data.display_shield));
          if (!data.available) setError(data.reason || "Vault unavailable");
        }
      })
      .catch(() => {
        if (mounted.current) setError("Vault status unavailable");
      });
    const hide = () => {
      if (workflowRef.current) {
        setRevealed(null);
        setSandboxFields(null);
      } else void clear();
    };
    const visibility = () => {
      if (document.hidden && !workflowRef.current) void clear();
    };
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
      mounted.current = false;
      void clear();
      window.clearInterval(timer);
      window.removeEventListener("blur", hide);
      document.removeEventListener("visibilitychange", visibility);
    };
  }, [clear, request]);

  const handleKeepalive = useCallback((expiresIn?: number) => {
    if (typeof expiresIn === "number" && expiresIn > 0 && access.current) {
      deadline.current = Date.now() + expiresIn * 1000;
      setSeconds(expiresIn);
    }
  }, []);

  useEffect(() => {
    if (halted) void clear();
  }, [halted, clear]);

  useEffect(() => {
    if (!revealed) return;
    const timer = window.setTimeout(() => setRevealed(null), 10_000);
    return () => window.clearTimeout(timer);
  }, [revealed]);

  const guarded = async (action: (epoch: number) => Promise<void>, clearSandboxFirst = true) => {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    if (clearSandboxFirst) setSandboxFields(null);
    setError("");
    setNotice("");
    const epoch = generation.current;
    try {
      await action(epoch);
    } catch (err) {
      if (mounted.current && epoch === generation.current)
        setError(err instanceof Error ? err.message : "Vault unavailable");
    } finally {
      busyRef.current = false;
      if (mounted.current) setBusy(false);
    }
  };

  const preview = async (
    path: string,
    body: Record<string, string>,
    epoch: number,
    displayLabel?: string
  ) => {
    const data = await request(path, body);
    if (!mounted.current || generation.current !== epoch) return;
    if (!data.requires_confirmation) throw new Error("Exact approval preview unavailable");
    setPending({
      path,
      body,
      approval_id: data.approval_id,
      description: data.preview.description,
      label: displayLabel,
      targets: data.preview.clients,
      sequence: data.preview.parent_id ? data.preview.sequence : undefined,
      parent: data.preview.parent_id,
      source: data.preview.source_id,
      viewVersion: path === "/vault/reveal" ? data.preview.sequence : undefined,
      current: data.preview.current,
      handoff: path === "/vault/handoff/deliver" ? data.preview.mappings : undefined,
      lifecycle: path === "/vault/lifecycle" ? data.preview : undefined,
    });
  };

  const unlock = () =>
    guarded(async (epoch) => {
      if (access.current) {
        await clear();
        return;
      }
      const data = await request("/vault/status");
      if (!data.available) throw new Error("Windows vault storage unavailable");
      await preview("/vault/unlock", { expected_state: data.state }, epoch);
    });

  useEffect(() => {
    if (
      !command?.url ||
      !available ||
      unlocked ||
      pending ||
      busy ||
      halted ||
      startedCommands.current.has(command.request_id)
    )
      return;
    startedCommands.current.add(command.request_id);
    void unlock();
  }, [command, available, unlocked, pending, busy, halted]);

  const recover = () =>
    guarded(async (epoch) => {
      const status = await request("/vault/status");
      await preview("/vault/display-reset", { display_state: status.display_state }, epoch);
    });

  const stage = () =>
    guarded(async (epoch) => {
      const displayLabel = label;
      const captured = value;
      setValue("");
      const selected = editing;
      const draft = await request(selected ? "/vault/versions/stage" : "/vault/stage", {
        label,
        kind,
        value: captured,
        ...(selected && access.current
          ? { entry_id: selected.id, record_hash: selected.record_hash, lease_id: access.current.lease_id }
          : {}),
      });
      if (generation.current !== epoch) return;
      await preview(
        selected ? "/vault/versions/commit" : "/vault/commit",
        { draft_id: draft.draft_id, record_hash: draft.record_hash, lease_id: draft.lease_id },
        epoch,
        displayLabel
      );
    });

  const view = (entry: VaultVersion) =>
    guarded(async (epoch) => {
      setRevealed(null);
      if (!access.current) return;
      await preview(
        "/vault/reveal",
        { entry_id: entry.id, record_hash: entry.record_hash, lease_id: access.current.lease_id },
        epoch
      );
    });

  const loadHistory = (entry: Entry) =>
    guarded(async (epoch) => {
      setRevealed(null);
      const data = await request("/vault/versions", { entry_id: entry.id });
      if (mounted.current && generation.current === epoch) setHistory(data);
    });

  const restore = (head: VaultVersion, source: VaultVersion) =>
    guarded(async (epoch) => {
      if (!access.current) return;
      setRevealed(null);
      await preview(
        "/vault/versions/restore",
        {
          entry_id: head.id,
          record_hash: head.record_hash,
          source_id: source.id,
          source_hash: source.record_hash,
          lease_id: access.current.lease_id,
        },
        epoch
      );
    });

  const correct = (entry: Entry) => {
    setEditing(entry);
    setLabel(entry.label);
    setKind(entry.kind);
    setValue("");
    setRevealed(null);
    setHistory(null);
  };

  const refresh = (mode: "active" | "archived" | "intake" = viewMode) =>
    guarded(async (epoch) => {
      setValue("");
      setLabel("");
      setEditing(null);
      setHistory(null);
      setRevealed(null);
      if (mode === "intake") {
        if (mounted.current && generation.current === epoch) setViewMode("intake");
        return;
      }
      const catalog = await request(mode === "archived" ? "/vault/archived" : "/vault/items");
      if (mounted.current && generation.current === epoch) {
        setItems(catalog.items);
        setViewMode(mode);
      }
    });

  const renewLease = () =>
    guarded(async (epoch) => {
      if (!access.current) return;
      await preview("/vault/renew", { lease_id: access.current.lease_id }, epoch);
    });

  const lifecycleAction = (entry: Entry, action: VaultLifecycleAction, reviewOn: string) =>
    guarded(async (epoch) => {
      if (!access.current || !entry.lifecycle) return;
      setRevealed(null);
      setHistory(null);
      await preview(
        "/vault/lifecycle",
        {
          action,
          entry_id: entry.id,
          record_hash: entry.record_hash,
          state_hash: entry.lifecycle.state_hash,
          lease_id: access.current.lease_id,
          ...(action === "restore" ? {} : { review_on: reviewOn }),
        },
        epoch,
        entry.label
      );
    });

  const prepareHandoff = (mappings: PrivateMapping[]) =>
    guarded(async (epoch) => {
      if (!access.current) return;
      setRevealed(null);
      setHistory(null);
      const plan = await request("/vault/handoff/prepare", {
        lease_id: access.current.lease_id,
        mappings: JSON.stringify(mappings),
      });
      if (!mounted.current || generation.current !== epoch) return;
      await preview(
        "/vault/handoff/deliver",
        { plan_id: plan.plan_id, plan_hash: plan.plan_hash, lease_id: access.current.lease_id },
        epoch
      );
    });

  const loadReceipts = () =>
    guarded(async (epoch) => {
      if (!access.current) return;
      setRevealed(null);
      const data = await request("/vault/handoff/receipts");
      if (mounted.current && generation.current === epoch) setReceipts(data);
    }, false);

  const decide = (approve: boolean) =>
    guarded(async (epoch) => {
      if (!pending) return;
      const chosen = pending;
      await request(`/approvals/${chosen.approval_id}/decision`, {
        decision: approve ? "approve" : "deny",
      });
      setPending(null);
      if (!approve || generation.current !== epoch) return;
      const data = await request(chosen.path, { ...chosen.body, approval_id: chosen.approval_id });
      if (chosen.path === "/vault/unlock") {
        const credential: Access = { capability: data.capability, lease_id: data.lease_id };
        if (!mounted.current || generation.current !== epoch) {
          await request("/vault/lock", {}, credential);
          return;
        }
        access.current = credential;
        deadline.current = Date.now() + data.expires_in * 1000;
        setUnlocked(true);
        setInitialized(true);
        setShielded(true);
        setSeconds(data.expires_in);
        setSandboxDomStatus(INACTIVE_DOM_STATUS);
        setReceipts(null);
        if (workflow) {
          setNotice(
            "Secure access is ready. I’ll inspect the website before asking for relevant information."
          );
          return;
        }
      }
      if (!mounted.current || generation.current !== epoch) return;
      if (chosen.path === "/vault/display-reset") {
        setShielded(false);
        setNotice(
          "Abandoned display claims cleared after exact T4 approval. Encrypted entries preserved."
        );
        return;
      }
      if (chosen.path === "/vault/handoff/deliver") {
        if (data.status !== "released_to_hud" || !Array.isArray(data.fields))
          throw new Error("Private handoff delivery unavailable");
        setSandboxOperationId(typeof data.operation_id === "string" ? data.operation_id : null);
        setSandboxFields(data.fields);
        setNotice("One-use delivery received. The private sandbox checks its own DOM values.");
        return;
      }
      if (chosen.path === "/vault/renew") {
        deadline.current = Date.now() + data.expires_in * 1000;
        setSeconds(data.expires_in);
        setNotice("Vault lease extended for 120 seconds.");
        return;
      }
      if (chosen.path === "/vault/reveal") setRevealed({ id: data.entry_id, value: data.value });
      else {
        const catalog = await request(
          viewMode === "archived" && chosen.path !== "/vault/unlock"
            ? "/vault/archived"
            : "/vault/items"
        );
        if (mounted.current && generation.current === epoch) {
          setItems(catalog.items);
          if (chosen.path !== "/vault/unlock") {
            setLabel("");
            setValue("");
            setEditing(null);
            setHistory(null);
          }
          setNotice(
            chosen.path === "/vault/lifecycle"
              ? chosen.body.action === "archive"
                ? "Entry archived. All encrypted versions retained; value and history access blocked."
                : chosen.body.action === "restore"
                ? "Archived entry restored. All encrypted versions preserved."
                : "Manual review date updated. No automatic deletion is enabled."
              : chosen.path === "/vault/versions/restore"
              ? "Historical version restored as a new encrypted version. Every prior version is preserved."
              : chosen.path === "/vault/versions/commit"
              ? "Encrypted correction saved and verified. Every prior version is preserved."
              : chosen.path === "/vault/commit"
              ? "Encrypted entry saved and verified."
              : "Unlocked for this HUD."
          );
        }
      }
    });

  return (
    <section
      aria-label="Private Vault"
      className="h-full overflow-y-auto space-y-5 p-1 text-sm"
    >
      <Card className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <Lock size={18} className="text-text-2 shrink-0" aria-hidden="true" />
            <h2 className="font-display text-lg font-bold text-text">
              {command
                ? "Your secure form task"
                : workflow
                ? "Form-filling assistant · existing private vault"
                : "Private Vault"}
            </h2>
          </div>
          {unlocked && (
            <Chip tone="warning" className="font-mono">
              Locks in {seconds}s
            </Chip>
          )}
        </div>

        <p className="text-xs text-text-2 leading-relaxed">
          {command
            ? "I’ll use the existing encrypted vault for documents. Enter private details here; they stay out of chat and spoken replies. Every website data batch and final submission still needs your approval."
            : "Explicit manual entry only. Encrypted for the current Windows account. Unlock is timed app consent, not Windows reauthentication. Values never enter chat or ordinary memory."}
        </p>
        <p className="text-xs text-text-3 leading-relaxed">
          {command
            ? "Secure access lasts 120 seconds. Your real browser stays protected for review after access locks. Close this task to close its browser."
            : workflow
            ? "This workspace and its real form browser are private. Generic screen/UI capture stays paused until both displays close. Unlock again after the 120-second key limit to continue; the filled browser remains available for your review."
            : "Screen/UI automation pauses until this private display is cleared. Blur, leaving this panel, emergency stop and the 120-second limit lock it."}
        </p>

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

        <div className="flex flex-wrap items-center gap-2.5 pt-1">
          {!unlocked && (
            <Button
              type="button"
              variant="primary"
              disabled={busy || halted || !available || !!pending}
              onClick={() => void unlock()}
            >
              {command
                ? "Continue securely"
                : initialized
                ? "Unlock · preview"
                : "Create vault · preview"}
            </Button>
          )}
          <Button type="button" variant="secondary" onClick={() => void clear()}>
            Lock and clear display
          </Button>
          {!unlocked && shielded && (
            <Button
              type="button"
              variant="danger"
              disabled={busy || halted}
              onClick={() => void recover()}
            >
              Recover screen shield · T4 preview
            </Button>
          )}
          {unlocked && (
            <Button
              type="button"
              variant="secondary"
              disabled={busy || !!pending || halted}
              onClick={() => void renewLease()}
            >
              Extend 120s
            </Button>
          )}
        </div>
      </Card>

      {pending && (
        <div
          role="dialog"
          aria-label="Vault exact approval"
          className="rounded-[18px] border border-warning/50 bg-warning-soft p-4 space-y-2.5 text-xs"
        >
          <p className="text-sm font-semibold text-text">{pending.description}</p>
          {pending.label && (
            <p className="text-text-2">Selected entry: {pending.label} · value masked</p>
          )}
          {pending.sequence && (
            <p className="text-text-2">
              New version {pending.sequence} · previous version ID {pending.parent}
              {pending.source ? ` · restored from ${pending.source}` : ""}
            </p>
          )}
          {pending.viewVersion && (
            <p className="text-text-2">
              Reveal version {pending.viewVersion} ·{" "}
              {pending.current ? "current" : "historical"} · exact version ID{" "}
              {pending.body.entry_id}
            </p>
          )}
          {pending.handoff && (
            <ul className="space-y-1 text-text-2">
              {pending.handoff.map((mapping) => (
                <li key={mapping.slot}>
                  Exact field: {mapping.slot} · source{" "}
                  {items.find((entry) => entry.id === mapping.entry_id)?.label || mapping.entry_id}{" "}
                  · version ID {mapping.entry_id} · value masked · this private HUD only
                </li>
              ))}
            </ul>
          )}
          {pending.lifecycle && (
            <p className="text-text-2">
              Exact target: root {pending.lifecycle.root_id}, current version{" "}
              {pending.lifecycle.entry_id}. Action: {pending.lifecycle.action}. Encrypted versions
              retained: {pending.lifecycle.versions_retained}. Review date:{" "}
              {pending.lifecycle.review_on || "none"}.
              {pending.lifecycle.upgrades_format
                ? " Store format upgrade to 3 and an encrypted receipt-table backup are included."
                : ""}
            </p>
          )}
          {pending.targets ? (
            <p className="text-text-2">
              Exact abandoned display targets ({pending.targets.length}): {pending.targets.join(", ")}
              . Close every old Vault window first.
            </p>
          ) : (
            <p className="text-text-3">
              {command && pending.path === "/vault/unlock"
                ? "Allow secure document access for this task. Website data, document uploads and final submission each retain their separate exact approval."
                : pending.handoff
                ? "Approval applies only to these selected versions and fixed local fields in this timed HUD session."
                : "Approval applies only to this entry or draft and this timed HUD session."}
            </p>
          )}
          <div className="flex flex-wrap gap-2 pt-1">
            <Button
              type="button"
              variant="primary"
              disabled={busy || halted}
              onClick={() => void decide(true)}
            >
              {command && pending.path === "/vault/unlock"
                ? "Approve secure access"
                : "Approve this exact action"}
            </Button>
            <Button
              type="button"
              variant="secondary"
              disabled={busy}
              onClick={() => void decide(false)}
            >
              Deny
            </Button>
          </div>
        </div>
      )}

      {workflow && (
        <LiveFormAssistant
          request={request}
          unlocked={unlocked}
          leaseId={access.current?.lease_id || ""}
          halted={halted}
          command={command}
          onKeepalive={handleKeepalive}
        />
      )}

      {unlocked && !workflow && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <Tabs
              activeId={viewMode}
              onChange={(mode) => void refresh(mode as "active" | "archived" | "intake")}
              ariaLabel="Private vault sections"
              items={[
                { id: "active", label: "Active entries" },
                { id: "archived", label: "Archived entries" },
                { id: "intake", label: "Personal Profile Intake" },
              ]}
            />
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={busy || !!pending || halted}
              onClick={() => void refresh()}
            >
              Refresh entries · discard unsaved input
            </Button>
          </div>

          {viewMode === "intake" && (
            <VaultIntakePanel
              request={request}
              leaseId={access.current?.lease_id || ""}
              halted={halted}
            />
          )}

          {viewMode === "active" && (
            <Card>
              <form
                autoComplete="off"
                onSubmit={(event) => {
                  event.preventDefault();
                  void stage();
                }}
                className="flex flex-col gap-3 max-w-lg"
              >
                {editing && (
                  <Banner
                    tone="warning"
                    role="status"
                    action={
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        disabled={busy || !!pending}
                        onClick={() => {
                          setEditing(null);
                          setLabel("");
                          setValue("");
                        }}
                      >
                        Cancel correction
                      </Button>
                    }
                  >
                    Correction from version {editing.sequence || 1}. Enter the new value manually;
                    the saved value is not loaded into this form.
                  </Banner>
                )}

                <Input
                  label="Entry label"
                  aria-label="Entry label"
                  disabled={busy || !!pending}
                  value={label}
                  maxLength={80}
                  required
                  onChange={(event) => setLabel(event.target.value)}
                  autoComplete="off"
                />

                <Select
                  label="Entry kind"
                  ariaLabel="Entry kind"
                  disabled={busy || !!pending}
                  value={kind}
                  onChange={setKind}
                  options={KIND_OPTIONS}
                />

                <Input
                  label="Private value"
                  type="password"
                  aria-label="Private value"
                  disabled={busy || !!pending}
                  value={value}
                  maxLength={2048}
                  required
                  autoComplete="new-password"
                  spellCheck={false}
                  onChange={(event) => setValue(event.target.value)}
                />

                <div>
                  <Button type="submit" variant="primary" disabled={busy || !!pending || halted}>
                    {editing
                      ? "Stage encrypted correction · preview save"
                      : "Stage encrypted entry · preview save"}
                  </Button>
                </div>
              </form>
            </Card>
          )}

          {viewMode === "active" && (
            <VaultSandboxSelection
              entries={items}
              disabled={busy || !!pending || halted || !!editing}
              onPrepare={(mappings) => void prepareHandoff(mappings)}
            />
          )}

          {sandboxFields && (
            <PrivateSandbox
              fields={sandboxFields}
              operationId={sandboxOperationId}
              onClear={clearSandbox}
              onDomStatus={setSandboxDomStatus}
            />
          )}

          {viewMode !== "intake" && (
            <VaultReceiptReviewPanel
              collection={receipts}
              entries={viewMode === "active" ? items : []}
              domStatus={sandboxDomStatus}
              disabled={busy || !!pending || halted}
              onLoad={() => void loadReceipts()}
              onClose={() => setReceipts(null)}
            />
          )}

          {viewMode !== "intake" && (
            <ul className="space-y-3">
              {items.map((entry) => (
                <li key={entry.id}>
                  <Card as="article" className="space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <Lock size={14} className="text-text-3" aria-hidden="true" />
                        <span className="font-semibold text-text">
                          {entry.label} · {entry.kind} · version {entry.sequence || 1}
                        </span>
                      </div>
                      {viewMode === "active" && (
                        <div className="flex flex-wrap gap-2">
                          <Button
                            type="button"
                            variant="secondary"
                            size="sm"
                            disabled={busy || !!pending || halted}
                            onClick={() => void view(entry)}
                          >
                            Preview single-entry reveal
                          </Button>
                          <Button
                            type="button"
                            variant="secondary"
                            size="sm"
                            disabled={busy || !!pending || halted || !!editing}
                            onClick={() => correct(entry)}
                          >
                            Correct entry
                          </Button>
                          <Button
                            type="button"
                            variant="secondary"
                            size="sm"
                            disabled={busy || !!pending || halted || !!editing}
                            onClick={() => void loadHistory(entry)}
                          >
                            View encrypted version history
                          </Button>
                        </div>
                      )}
                    </div>
                    <VaultRetentionControls
                      label={entry.label}
                      lifecycle={entry.lifecycle}
                      disabled={busy || !!pending || halted || !!editing}
                      onAction={(action, reviewOn) => void lifecycleAction(entry, action, reviewOn)}
                    />
                  </Card>
                </li>
              ))}
            </ul>
          )}

          {history && (
            <VaultHistoryPanel
              history={history}
              disabled={busy || !!pending || halted || !!editing}
              onReveal={(version) => void view(version)}
              onRestore={(head, source) => void restore(head, source)}
              onClose={() => {
                setHistory(null);
                setRevealed(null);
              }}
            />
          )}

          {revealed && (
            <Banner
              tone="warning"
              action={
                <Button type="button" variant="secondary" size="sm" onClick={() => setRevealed(null)}>
                  Hide now
                </Button>
              }
            >
              <output aria-label="Revealed private value" className="whitespace-pre-wrap break-all font-mono text-xs">
                {revealed.value}
              </output>
            </Banner>
          )}
        </div>
      )}

      {!workflow && (
        <p className="text-xs text-text-3 leading-relaxed">
          Archives are reversible and retain every encrypted version. Review dates flag manual
          attention; no automatic deletion or capacity recovery. Limits: 100 entries including
          archives, 20 content versions and 50 archive/review changes per entry. Selected
          noncredential fields can be rehearsed in this private HUD only. Live website forms use the
          dedicated exact-approved form workflow. Permanent deletion, import, export and credential
          automation are not implemented. General memory wipe preserves this encrypted vault.
          Display claims survive restart; clearing abandoned displays requires exact T4 recovery.
        </p>
      )}
    </section>
  );
}
