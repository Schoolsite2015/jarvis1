import { useCallback, useEffect, useRef, useState } from "react";
import { getBaseUrl, getSessionToken } from "../api/client";
import { Banner, Button, Card, Checkbox, Chip, Input } from "./ui";

interface Row {
  field_id: string;
  label: string;
  value: string;
  source: { label: string; quote: string };
}
interface Plan {
  handoff_id: string;
  plan_hash: string;
  target_url: string;
  scope: string;
  mappings: Row[];
  excluded: { label: string; reason: string }[];
}
interface Selection {
  handoff_id: string;
  plan_hash: string;
  field_ids: string[];
}
interface Pending {
  args: Selection;
  approval_id: string;
  preview: {
    target_url: string;
    description: string;
    mappings: Row[];
    unmapped_required: string[];
  };
}
interface Result {
  id: string;
  status: string;
  target_url?: string;
  mappings?: Row[];
  error?: string;
  verified_fields?: string[];
}
interface Record {
  id: string;
  review_id: string;
  status: string;
  snapshot_saved?: boolean;
  result?: Result | null;
  live_status?: string;
}

export function FormHandoffPanel({
  reviewId,
  disabled = false,
}: {
  reviewId: string;
  disabled?: boolean;
}) {
  const [formIndex, setFormIndex] = useState("0");
  const [plan, setPlan] = useState<Plan | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [pending, setPending] = useState<Pending | null>(null);
  const [history, setHistory] = useState<Record[]>([]);
  const [record, setRecord] = useState<Record | null>(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);

  const request = useCallback(async (path: string, body?: unknown) => {
    const response = await fetch(getBaseUrl() + path, {
      method: body === undefined ? "GET" : "POST",
      headers: {
        Authorization: `Bearer ${getSessionToken()}`,
        "Content-Type": "application/json",
      },
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    });
    const data = await response.json();
    if (!response.ok)
      throw new Error(
        typeof data.detail === "string" ? data.detail : `Request failed (${response.status})`
      );
    return data;
  }, []);

  const reload = useCallback(async () => {
    const rows = await request("/forms/handoffs");
    if (!Array.isArray(rows)) throw new Error("Handoff history unavailable");
    setHistory(rows);
  }, [request]);

  useEffect(() => {
    void reload().catch((err) => setError(String(err)));
  }, [reload]);

  const guarded = async (work: () => Promise<void>) => {
    if (busyRef.current || disabled) return;
    busyRef.current = true;
    setBusy(true);
    setNotice("");
    setError("");
    try {
      await work();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  };

  const prepare = () =>
    guarded(async () => {
      const result = await request("/forms/handoffs/prepare", {
        review_id: reviewId,
        form_index: Number(formIndex),
      });
      if (!result.success) throw new Error(result.error || "Local target unavailable");
      const data: Plan = result.output;
      setPlan(data);
      setSelected(data.mappings.map((row) => row.field_id));
      setRecord(null);
      setNotice(
        "Prepared exact field matches. No sandbox or field writes yet. Choose values and preview the local handoff."
      );
    });

  const preview = () =>
    guarded(async () => {
      if (!plan) return;
      const args = { handoff_id: plan.handoff_id, plan_hash: plan.plan_hash, field_ids: selected };
      const result = await request("/forms/handoffs/apply", args);
      if (!result.success || !result.requires_confirmation)
        throw new Error(result.error || "Exact handoff approval unavailable");
      setPending({ args, approval_id: result.approval_id, preview: result.preview });
    });

  const decide = (approve: boolean) =>
    guarded(async () => {
      if (!pending) return;
      await request(`/approvals/${pending.approval_id}/decision`, {
        decision: approve ? "approve" : "deny",
      });
      if (!approve) {
        setPending(null);
        setNotice("Denied. No sandbox created or fields written.");
        return;
      }
      const result = await request("/forms/handoffs/apply", {
        ...pending.args,
        approval_id: pending.approval_id,
      });
      setPending(null);
      if (!result.success || result.requires_confirmation)
        throw new Error(result.error || "Sandbox handoff unavailable");
      const output: Result = result.output;
      setRecord({ id: output.id, review_id: reviewId, status: output.status, result: output });
      setPlan(null);
      await reload();
      if (output.status !== "verified_in_sandbox")
        throw new Error(
          output.error || "Sandbox handoff did not complete; inspect history before preparing another plan."
        );
      setNotice(
        "Selected fields verified in a separate local sandbox. The source tab stays unchanged; network and submission remain blocked."
      );
    });

  const stop = async () => {
    try {
      const result = await request("/forms/handoffs/stop", {});
      if (result.status !== "stopped") throw new Error("Stop unconfirmed");
      setNotice("Sandbox stopped and closed. Source tab stays open.");
    } catch {
      setError("Could not confirm sandbox stop. Use the global kill switch.");
    }
  };

  return (
    <Card as="section" aria-label="Local sandbox handoff" className="space-y-3 text-xs">
      <div className="space-y-1">
        <h4 className="text-sm font-semibold text-text">Local sandbox handoff</h4>
        <p className="text-text-2 leading-relaxed">
          Match this saved sheet to one current JARVIS browser form at http://127.0.0.1 on a local
          port. After exact approval, a separate static page receives the selected values.
          JavaScript is disabled and browser network, uploads and submission are blocked. The source
          tab stays open. Live portals and private fields require manual handling.
        </p>
      </div>

      {notice && (
        <Banner tone="neutral" role="status">
          {notice}
        </Banner>
      )}
      {error && (
        <Banner tone="danger" role="alert">
          {error}
        </Banner>
      )}

      <div className="flex flex-wrap items-end gap-3">
        <div className="w-40">
          <Input
            label="Target form number"
            aria-label="Handoff form index"
            type="number"
            min="0"
            max="9"
            value={formIndex}
            disabled={busy || !!pending || disabled}
            onChange={(e) => setFormIndex(e.target.value)}
          />
        </div>
        <Button
          type="button"
          variant="primary"
          size="sm"
          disabled={busy || !!pending || disabled}
          onClick={() => void prepare()}
        >
          Match current local target
        </Button>
        <Button type="button" variant="secondary" size="sm" onClick={() => void stop()}>
          Stop sandbox handoff
        </Button>
      </div>

      {plan && (
        <section
          aria-label="Sandbox field selection"
          className="rounded-[12px] bg-surface-1 border border-line p-3 space-y-2.5 text-sm"
        >
          <p className="break-all text-xs font-mono text-text-2">Target: {plan.target_url}</p>
          {plan.mappings.map((row) => (
            <div key={row.field_id} className="space-y-0.5">
              <Checkbox
                ariaLabel={`Handoff ${row.label}`}
                checked={selected.includes(row.field_id)}
                disabled={busy || !!pending || disabled}
                onChange={(checked) =>
                  setSelected((current) =>
                    checked
                      ? [...current, row.field_id]
                      : current.filter((id) => id !== row.field_id)
                  )
                }
                label={
                  <span>
                    {row.label}: <strong className="text-text">{row.value}</strong>{" "}
                    <span className="text-xs text-text-3">
                      {row.source.label} · {row.source.quote}
                    </span>
                  </span>
                }
              />
            </div>
          ))}
          {plan.excluded.map((row, index) => (
            <p className="text-xs text-warning" key={index}>
              {row.label}: {row.reason}
            </p>
          ))}
          <Button
            type="button"
            variant="primary"
            size="sm"
            disabled={busy || !!pending || disabled || !selected.length}
            onClick={() => void preview()}
          >
            Preview sandbox handoff
          </Button>
        </section>
      )}

      {pending && (
        <section
          aria-label="Approve sandbox handoff"
          className="rounded-[14px] border border-warning/45 bg-warning-soft p-3.5 space-y-2 text-sm"
        >
          <h5 className="font-semibold text-text">Approve exact sandbox values</h5>
          <p className="break-all text-xs font-mono text-text-2">{pending.preview.target_url}</p>
          <p className="text-xs text-text-2">{pending.preview.description}</p>
          {pending.preview.mappings.map((row) => (
            <div key={row.field_id} className="break-words text-xs">
              <p className="text-text font-medium">
                {row.label}: {row.value}
              </p>
              <p className="text-text-3">
                {row.source.label} · Source text: {row.source.quote}
              </p>
            </div>
          ))}
          {!!pending.preview.unmapped_required.length && (
            <p className="text-xs text-warning">
              Required fields still unmapped: {pending.preview.unmapped_required.join(", ")}
            </p>
          )}
          <div className="flex flex-wrap gap-2 pt-1">
            <Button
              type="button"
              variant="primary"
              size="sm"
              disabled={busy || disabled}
              onClick={() => void decide(true)}
            >
              Approve sandbox handoff
            </Button>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={busy || disabled}
              onClick={() => void decide(false)}
            >
              Deny sandbox handoff
            </Button>
          </div>
        </section>
      )}

      <section aria-label="Sandbox handoff history" className="space-y-2 text-xs pt-2 border-t border-line">
        <div className="flex items-center justify-between">
          <p className="font-semibold text-text text-sm">Recent handoffs</p>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            disabled={busy || disabled}
            onClick={() => void guarded(reload)}
          >
            Refresh handoff history
          </Button>
        </div>
        <div className="flex flex-wrap gap-2">
          {history
            .filter((item) => item.review_id === reviewId)
            .map((item) => (
              <div key={item.id} className="flex items-center gap-2">
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  disabled={busy || disabled}
                  onClick={() =>
                    void guarded(async () => setRecord(await request(`/forms/handoffs/${item.id}`)))
                  }
                >
                  Open handoff {item.id}
                </Button>
                <Chip>{item.status}</Chip>
              </div>
            ))}
        </div>
        {record && (
          <section
            aria-label="Sandbox handoff result"
            className="rounded-[12px] bg-surface-1 border border-line p-3 space-y-1.5"
          >
            <p className="font-semibold text-text">
              {record.status} · {record.result?.verified_fields?.length || 0} fields verified
            </p>
            {record.result?.mappings?.map((row) => (
              <p className="break-words text-text-2" key={row.field_id}>
                {row.label}: {row.value}
              </p>
            ))}
            <p className="text-text-3">
              Saved results are historical. Restart closes the sandbox; it is never reopened
              automatically.
            </p>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={busy || disabled}
              onClick={() =>
                void guarded(async () =>
                  setRecord(await request(`/forms/handoffs/${record.id}?verify=true`))
                )
              }
            >
              Recheck sandbox values
            </Button>
            {record.live_status && <p className="text-text-2">Live sandbox: {record.live_status}</p>}
          </section>
        )}
      </section>
    </Card>
  );
}
