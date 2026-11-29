import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Banner, Button, Card, Chip, Select } from "./ui";

export type PrivateField = { slot: string; value: string };
type Source = {
  id: string;
  record_hash: string;
  label: string;
  kind: string;
  lifecycle?: { state_hash: string; archived: boolean };
};
export type PrivateMapping = {
  slot: string;
  entry_id: string;
  record_hash: string;
  lifecycle_hash: string;
};
export type HandoffReceiptMapping = {
  slot: string;
  entry_id: string;
  record_hash: string;
  lifecycle_hash: string;
  snapshot_blank: boolean;
};
export type HandoffReceipt = {
  operation_id: string;
  plan_id: string;
  created: string;
  plan_hash: string;
  destination: string;
  status: string;
  status_note: string;
  display_seconds: number;
  current_lease: boolean;
  current_client: boolean;
  snapshot_blank: boolean;
  mappings: HandoffReceiptMapping[];
};
export type HandoffReceiptCollection = {
  receipts: HandoffReceipt[];
  count: number;
  limit: number;
  claim_semantics: string;
};
export type SandboxDomStatus = {
  state: "inactive" | "waiting" | "verified" | "failed" | "cleared";
  operationId: string | null;
  summary: string;
  checkedAt: string | null;
};

const slots = ["identity", "contact", "note"];
// Fixed owned markup only. No source HTML, URL, script, form action or interpolation.
const markup = `<!doctype html><html><head><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'; connect-src 'none'"><meta name="referrer" content="no-referrer"><style>body{background:#111;color:#fff;font:14px system-ui;padding:12px}label{display:block;margin:12px}input{display:block;width:90%;background:#222;color:#fff;padding:8px;border:1px solid #aaa}</style></head><body><p>Private local rehearsal · clears after 10 seconds</p><label>Identity<input id="identity" type="text" readonly autocomplete="off"></label><label>Contact<input id="contact" type="text" readonly autocomplete="off"></label><label>Note<input id="note" type="text" readonly autocomplete="off"></label></body></html>`;

export function PrivateSandbox({
  fields,
  operationId = null,
  onClear,
  onDomStatus,
}: {
  fields: PrivateField[];
  operationId?: string | null;
  onClear: () => void;
  onDomStatus?: (status: SandboxDomStatus) => void;
}) {
  const frame = useRef<HTMLIFrameElement>(null);
  const privateDocument = useRef<Document | null>(null);
  const written = useRef(false);
  const [result, setResult] = useState("Waiting for private local document");
  const report = useCallback(
    (state: SandboxDomStatus["state"], summary: string) => {
      onDomStatus?.({ state, operationId, summary, checkedAt: new Date().toISOString() });
    },
    [onDomStatus, operationId]
  );
  const clearDom = () => {
    (privateDocument.current || frame.current?.contentDocument)
      ?.querySelectorAll("input")
      .forEach((input) => {
        input.value = "";
      });
  };
  useLayoutEffect(() => {
    report(
      "waiting",
      "Waiting for current private sandbox DOM verification; historical server claims never prove current DOM content."
    );
    return () => {
      clearDom();
      onDomStatus?.({
        state: "cleared",
        operationId: null,
        summary: "Current private sandbox cleared; no live private values remain in DOM.",
        checkedAt: new Date().toISOString(),
      });
    };
  }, [onDomStatus, report]);
  useEffect(() => {
    const timer = window.setTimeout(() => {
      clearDom();
      onClear();
    }, 10_000);
    return () => window.clearTimeout(timer);
  }, [onClear]);
  const verify = () => {
    const doc = frame.current?.contentDocument;
    if (!doc || !written.current) return false;
    return slots.every((slot) => {
      const input = doc.getElementById(slot) as HTMLInputElement | null;
      const getter = input && Object.getOwnPropertyDescriptor(Object.getPrototypeOf(input), "value")?.get;
      return (
        input?.type === "text" &&
        input.readOnly &&
        getter?.call(input) === (fields.find((field) => field.slot === slot)?.value || "")
      );
    });
  };
  const loaded = () => {
    if (written.current) {
      clearDom();
      setResult("Private sandbox reloaded; values cleared. Prepare a new handoff.");
      report("cleared", "Live sandbox DOM cleared after reload; no private values remain.");
      return;
    }
    try {
      const doc = frame.current?.contentDocument;
      privateDocument.current = doc || null;
      if (
        !doc ||
        fields.length < 1 ||
        fields.length > 3 ||
        new Set(fields.map((field) => field.slot)).size !== fields.length
      )
        throw Error();
      if (!slots.every((slot) => (doc.getElementById(slot) as HTMLInputElement | null)?.value === ""))
        throw Error();
      written.current = true;
      for (const field of fields) {
        if (!slots.includes(field.slot) || !field.value || field.value.length > 250 || /[\x00-\x1f]/.test(field.value))
          throw Error();
        const input = doc.getElementById(field.slot) as HTMLInputElement | null;
        const descriptor = input && Object.getOwnPropertyDescriptor(Object.getPrototypeOf(input), "value");
        if (!input || input.type !== "text" || !input.readOnly || !descriptor?.set || !descriptor.get)
          throw Error();
        descriptor.set.call(input, field.value);
        if (descriptor.get.call(input) !== field.value) throw Error();
      }
      if (!verify()) throw Error();
      setResult(
        "Verified in this private sandbox by separate DOM read-back. Server receipt records delivery only."
      );
      report(
        "verified",
        "Verified current private sandbox inputs via separate DOM read-back in this open HUD session."
      );
    } catch {
      clearDom();
      setResult("Private sandbox verification failed; all fields cleared. Prepare a new handoff.");
      report("failed", "Live sandbox DOM verification failed during load; all fields cleared.");
    }
  };
  return (
    <Card className="space-y-3 border-warning/45">
      <Banner tone="neutral" role="status">
        {result}
      </Banner>
      <iframe
        ref={frame}
        title="Private local sandbox"
        sandbox="allow-same-origin"
        srcDoc={markup}
        onLoad={loaded}
        className="w-full h-80 rounded-[12px] border border-line"
      />
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={() => {
            if (verify()) {
              setResult("Current private sandbox values verified by fresh DOM read-back.");
              report(
                "verified",
                "Re-verified current private sandbox inputs via fresh DOM read-back in this open HUD session."
              );
            } else {
              clearDom();
              setResult("Private sandbox changed or unavailable; fields cleared.");
              report("failed", "Live sandbox DOM recheck failed or changed; all fields cleared.");
            }
          }}
        >
          Recheck private sandbox
        </Button>
        <Button
          type="button"
          variant="danger"
          size="sm"
          onClick={() => {
            clearDom();
            onClear();
          }}
        >
          Clear private sandbox now
        </Button>
      </div>
    </Card>
  );
}

export function VaultSandboxSelection({
  entries,
  disabled,
  onPrepare,
}: {
  entries: Source[];
  disabled: boolean;
  onPrepare: (mappings: PrivateMapping[]) => void;
}) {
  const [selected, setSelected] = useState<Record<string, string>>({});
  const choices = slots.map((slot) => ({
    slot,
    entry: entries.find(
      (entry) =>
        entry.id === selected[slot] &&
        entry.kind === slot &&
        entry.lifecycle &&
        !entry.lifecycle.archived
    ),
  }));

  return (
    <Card as="section" aria-label="Private sandbox handoff" className="space-y-3">
      <h3 className="text-base font-semibold text-text">Selected-field private sandbox</h3>
      <p className="text-xs text-text-2 leading-relaxed">
        Choose up to three matching current entries. Values go to fixed blank text fields in this
        shielded HUD for 10 seconds. Credential entries are excluded. Single-line values up to 250
        characters. No external target or submission.
      </p>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        {slots.map((slot) => {
          const matching = entries.filter(
            (entry) => entry.kind === slot && entry.lifecycle && !entry.lifecycle.archived
          );
          const options = [
            { value: "", label: "Leave blank" },
            ...matching.map((entry) => ({ value: entry.id, label: entry.label })),
          ];
          return (
            <Select
              key={slot}
              label={`${slot.charAt(0).toUpperCase() + slot.slice(1)} source`}
              ariaLabel={`${slot} sandbox source`}
              disabled={disabled}
              value={selected[slot] || ""}
              onChange={(val) => setSelected({ ...selected, [slot]: val })}
              options={options}
            />
          );
        })}
      </div>
      <Button
        type="button"
        variant="primary"
        size="sm"
        disabled={disabled || !choices.some((choice) => choice.entry)}
        onClick={() =>
          onPrepare(
            choices.flatMap(({ slot, entry }) =>
              entry && entry.lifecycle
                ? [
                    {
                      slot,
                      entry_id: entry.id,
                      record_hash: entry.record_hash,
                      lifecycle_hash: entry.lifecycle.state_hash,
                    },
                  ]
                : []
            )
          )
        }
      >
        Preview selected private handoff · T2
      </Button>
    </Card>
  );
}

export function VaultReceiptReviewPanel({
  collection,
  entries,
  domStatus,
  disabled,
  onLoad,
  onClose,
}: {
  collection: HandoffReceiptCollection | null;
  entries: Source[];
  domStatus: SandboxDomStatus;
  disabled: boolean;
  onLoad: () => void;
  onClose: () => void;
}) {
  return (
    <Card as="section" aria-label="Private handoff receipt review" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-base font-semibold text-text">Private handoff receipt review</h3>
        <div className="flex gap-2">
          <Button type="button" variant="secondary" size="sm" disabled={disabled} onClick={onLoad}>
            {collection ? "Refresh handoff receipts" : "Review handoff receipts"}
          </Button>
          {collection && (
            <Button type="button" variant="secondary" size="sm" disabled={disabled} onClick={onClose}>
              Hide handoff receipts
            </Button>
          )}
        </div>
      </div>

      <div
        aria-label="Current sandbox DOM status"
        className="rounded-[12px] bg-surface-1 border border-line p-3 space-y-1 text-xs"
      >
        <p className="text-text">
          <strong>Current live HUD DOM verification:</strong>{" "}
          <Chip tone={domStatus.state === "verified" ? "success" : "neutral"}>
            {domStatus.state}
          </Chip>
        </p>
        <p className="text-text-2">{domStatus.summary}</p>
        {domStatus.operationId && (
          <p className="text-xs text-text-3 font-mono">
            Active sandbox operation: {domStatus.operationId}
            {domStatus.checkedAt ? ` · checked ${domStatus.checkedAt}` : ""}
          </p>
        )}
      </div>

      {collection && (
        <div aria-label="Historical handoff claims" className="space-y-2.5 text-xs">
          <p className="text-text-2">{collection.claim_semantics}</p>
          <p className="text-text-3">
            Recorded server claims: {collection.count} / {collection.limit}
            {collection.count >= collection.limit
              ? " (receipt capacity reached; receipt deletion is not implemented)"
              : ""}
          </p>
          {collection.receipts.length === 0 ? (
            <p className="text-text-3">No historical private handoff claims recorded in this vault.</p>
          ) : (
            <ol className="space-y-2">
              {collection.receipts.map((receipt) => {
                const matchesLiveVerifiedDom =
                  domStatus.state === "verified" &&
                  Boolean(domStatus.operationId) &&
                  domStatus.operationId === receipt.operation_id;
                return (
                  <li
                    key={receipt.operation_id}
                    className="rounded-[12px] bg-surface-1 border border-line p-3 space-y-1"
                  >
                    <p className="text-text">
                      <strong>Historical server claim:</strong> {receipt.status} ·{" "}
                      {receipt.current_lease
                        ? "Current unlock session"
                        : "Prior session or after restart"}
                    </p>
                    <p className="text-text-2">{receipt.status_note}</p>
                    <p className="text-text-3 font-mono">
                      Created: {receipt.created} · Operation: {receipt.operation_id} · Plan:{" "}
                      {receipt.plan_id}
                    </p>
                    <p className="text-text-3">
                      Destination: {receipt.destination} · Pre-write blank snapshot verified:{" "}
                      {receipt.snapshot_blank ? "Yes" : "No"}
                    </p>
                    <p className="text-text">
                      <strong>Current HUD DOM status for this receipt:</strong>{" "}
                      {matchesLiveVerifiedDom
                        ? "Verified in currently open HUD sandbox (live session only)"
                        : "Not verified by historical server claim"}
                    </p>
                    <ul className="list-disc pl-5 text-text-2 space-y-0.5">
                      {receipt.mappings.map((mapping) => {
                        const activeMatch = entries.find((entry) => entry.id === mapping.entry_id);
                        return (
                          <li key={`${receipt.operation_id}-${mapping.slot}`}>
                            Slot {mapping.slot} · entry version {mapping.entry_id}
                            {activeMatch ? ` (${activeMatch.label})` : " (prior version or archived)"}{" "}
                            · record {mapping.record_hash.slice(0, 12)}… · blank snapshot{" "}
                            {mapping.snapshot_blank ? "yes" : "no"}
                          </li>
                        );
                      })}
                    </ul>
                  </li>
                );
              })}
            </ol>
          )}
        </div>
      )}
    </Card>
  );
}
