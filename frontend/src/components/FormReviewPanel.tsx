import { useCallback, useEffect, useRef, useState } from "react";
import { getBaseUrl, getSessionToken } from "../api/client";
import { FormHandoffPanel } from "./FormHandoffPanel";
import { VaultPanel } from "./VaultPanel";
import { Banner, Button, Card, Chip, Input, Select, Textarea } from "./ui";
import { formatKolkataAbsolute } from "../utils/format";

interface Field {
  field_id: string;
  label: string;
  type: string;
  required: boolean;
  blocked_reason: string;
  max_length: number;
  options: { value: string; label: string; disabled: boolean }[];
  min: string;
  max: string;
}
interface Mapping {
  field_id: string;
  kind: "memory" | "document" | "manual";
  quote: string;
  source_id: string;
  source_hash: string;
  displayLabel?: string;
}
interface Candidate {
  kind: "memory" | "document";
  quote: string;
  source_id: string;
  source_hash: string;
  label: string;
}
interface Inspection {
  inspection_id: string;
  source_label: string;
  schema_hash: string;
  fields: Field[];
  suggestions: Mapping[];
  parent_review_id?: string;
  excluded_mappings?: { field_id: string; label: string; reason: string }[];
}
interface Review {
  id: string;
  created_at: string;
  source_label: string;
  mappings: {
    field_id: string;
    label: string;
    value: string;
    source: { kind: string; label: string; quote: string; location?: string; source_hash?: string };
  }[];
  unmapped_required: string[];
  source_statuses?: { field_id: string; status: string }[];
  form_status?: string;
  parent_review_id?: string | null;
  derived_reviews?: { id: string; created_at: string; mapping_count: number }[];
}
interface ReviewSummary {
  id: string;
  source_label: string;
  mapping_count: number;
  created_at: string;
  parent_review_id?: string | null;
}
interface Change {
  field_id: string;
  label: string;
  change: "added" | "changed" | "removed";
  before: Review["mappings"][number] | null;
  after: Review["mappings"][number] | null;
}
interface Pending {
  arguments: { inspection_id: string; mappings: Omit<Mapping, "displayLabel">[] };
  task_id: string;
  approval_id: string;
  preview: {
    source: string;
    mappings: Review["mappings"];
    unmapped_required: string[];
    parent_review_id?: string | null;
    changes?: Change[];
  };
}

export function FormReviewPanel({ halted = false }: { halted?: boolean }) {
  const [markup, setMarkup] = useState("");
  const [formIndex, setFormIndex] = useState("0");
  const [inspection, setInspection] = useState<Inspection | null>(null);
  const [mappings, setMappings] = useState<Record<string, Mapping>>({});
  const [query, setQuery] = useState("");
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [pending, setPending] = useState<Pending | null>(null);
  const [summaries, setSummaries] = useState<ReviewSummary[]>([]);
  const [review, setReview] = useState<Review | null>(null);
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

  const reload = useCallback(async () => setSummaries(await request("/forms/reviews")), [request]);
  useEffect(() => {
    void reload().catch((err) => setError(String(err)));
  }, [reload]);

  const guarded = async (action: () => Promise<void>) => {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  };

  const inspect = (mode: "pasted" | "browser") =>
    guarded(async () => {
      const result = await request("/forms/inspect", {
        mode,
        markup: mode === "pasted" ? markup : "",
        form_index: Number(formIndex),
      });
      if (mode === "pasted") setMarkup("");
      if (!result.success) throw new Error(result.error || "Form inspection unavailable");
      const data: Inspection = result.output;
      setInspection(data);
      setMappings(Object.fromEntries(data.suggestions.map((item) => [item.field_id, item])));
      setCandidates([]);
      setReview(null);
      setNotice(
        `Inspected ${data.fields.length} fields. Review ${data.suggestions.length} unambiguous saved-fact suggestions. Nothing is saved yet.`
      );
    });

  const revise = () =>
    guarded(async () => {
      if (!review) return;
      const result = await request(`/forms/reviews/${review.id}/revise`, {});
      if (!result.success) throw new Error(result.error || "Saved review unavailable");
      const data: Inspection = result.output;
      setInspection(data);
      setMappings(Object.fromEntries(data.suggestions.map((item) => [item.field_id, item])));
      setCandidates([]);
      setMarkup("");
      setNotice(
        "Revision loaded from a saved schema. Review retained values and choose sources again for excluded values. The original sheet is unchanged."
      );
    });

  const findSources = (event: React.FormEvent) => {
    event.preventDefault();
    void guarded(async () => {
      const result = await request("/forms/sources", { query });
      if (!result.success) throw new Error(result.error || "Source search unavailable");
      setCandidates(result.output.candidates);
      setNotice(
        result.output.candidates.length
          ? "Choose a source for each proposed value, then use an exact part of its text."
          : "No approved active facts or currently verified document excerpts matched."
      );
    });
  };

  const preview = () =>
    guarded(async () => {
      if (!inspection) return;
      const chosen = Object.values(mappings)
        .filter((item) => item.quote.trim())
        .map((item) => ({
          field_id: item.field_id,
          kind: item.kind,
          quote: item.quote,
          source_id: item.source_id,
          source_hash: item.source_hash,
        }));
      if (!chosen.length) throw new Error("Choose at least one non-sensitive proposed value.");
      const arguments_ = { inspection_id: inspection.inspection_id, mappings: chosen };
      const taskId = crypto.randomUUID();
      const result = await request("/forms/reviews", { ...arguments_, task_id: taskId });
      if (!result.success || !result.requires_confirmation)
        throw new Error(result.error || "Exact review approval unavailable");
      setPending({
        arguments: arguments_,
        task_id: taskId,
        approval_id: result.approval_id,
        preview: result.preview,
      });
      setNotice("Review the exact sheet below before saving it locally.");
    });

  const decide = (approve: boolean) =>
    guarded(async () => {
      if (!pending) return;
      await request(`/approvals/${pending.approval_id}/decision`, {
        decision: approve ? "approve" : "deny",
      });
      if (approve) {
        const result = await request("/forms/reviews", {
          ...pending.arguments,
          task_id: pending.task_id,
          approval_id: pending.approval_id,
        });
        setPending(null);
        if (!result.success || result.requires_confirmation)
          throw new Error(result.error || "Review could not be saved");
        setReview(result.output);
        await reload();
        if (pending.preview.parent_review_id) {
          setInspection(null);
          setMappings({});
          setCandidates([]);
          setNotice(
            "Revised sheet saved as a new version. The original sheet and source form are unchanged."
          );
        } else {
          setNotice("Review saved locally. The source form is unchanged.");
        }
      } else {
        setPending(null);
        setNotice("Denied. No review was saved.");
      }
    });

  const blank = (field: Field): Mapping => ({
    field_id: field.field_id,
    kind: "manual",
    quote: "",
    source_id: "",
    source_hash: "",
  });

  const sourcesFor = (field: Field) => {
    const current = mappings[field.field_id];
    const options = [...candidates];
    if (current && current.kind !== "manual" && !options.some((item) => item.source_id === current.source_id))
      options.unshift({
        ...current,
        kind: current.kind,
        label: current.displayLabel || "Suggested saved source",
      });
    return options;
  };

  const reviewRows = (rows: Review["mappings"]) => (
    <ul className="space-y-2.5">
      {rows.map((item) => (
        <li
          key={item.field_id}
          className="rounded-[12px] bg-surface-1 border border-line p-3 text-xs space-y-1 break-words"
        >
          <p className="font-semibold text-text">
            {item.label}: {item.value}
          </p>
          <p className="text-text-3">
            {item.source.label}
            {item.source.location ? ` · ${item.source.location}` : ""}
          </p>
          <p className="whitespace-pre-wrap text-text-2">Source text: {item.source.quote}</p>
        </li>
      ))}
    </ul>
  );

  return (
    <section aria-label="Form review workspace" className="h-full overflow-y-auto space-y-5 p-1">
      <VaultPanel workflow halted={halted} />

      <div className="space-y-2 pt-2 border-t border-line">
        <h2 className="font-display text-lg font-bold text-text">Form Review</h2>
        <p className="text-xs text-text-2">
          The assistant above fills the actual website using reviewed private documents. The saved
          review sheets below are the separate legacy local-only workflow.
        </p>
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
      </div>

      <Card as="section" aria-label="Inspect form schema" className="space-y-3">
        <h3 className="text-base font-semibold text-text">1. Inspect one form</h3>
        <div className="flex flex-wrap items-end gap-3">
          <div className="w-48">
            <Input
              label="Form number (starting at 0)"
              aria-label="Form index"
              type="number"
              min="0"
              max="9"
              value={formIndex}
              disabled={!!pending}
              onChange={(e) => setFormIndex(e.target.value)}
            />
          </div>
          <Button
            type="button"
            variant="secondary"
            disabled={busy || !!pending}
            onClick={() => void inspect("browser")}
          >
            Inspect current JARVIS browser form
          </Button>
        </div>

        <Textarea
          label="Or paste form markup"
          aria-label="Form markup"
          rows={3}
          maxLength={32000}
          value={markup}
          disabled={!!pending}
          onChange={(e) => setMarkup(e.target.value)}
          helperText="Markup is parsed locally as data and cleared after inspection. It is never rendered or executed. A pasted schema is a snapshot, not a live website check."
        />

        <Button
          type="button"
          variant="primary"
          disabled={busy || !!pending || !markup.trim()}
          onClick={() => void inspect("pasted")}
        >
          Inspect pasted form
        </Button>
      </Card>

      {inspection && (
        <Card as="section" aria-label="Proposed field mappings" className="space-y-4">
          <div className="space-y-1">
            <h3 className="text-base font-semibold text-text">2. Review proposed values</h3>
            <p className="text-xs text-text-2">
              {inspection.source_label} · Inspection expires after 5 minutes. Source checks confirm
              text and version, not the truth of personal claims.
            </p>
          </div>

          {inspection.parent_review_id && (
            <Banner tone="warning">
              <div className="space-y-2 text-xs">
                <p>
                  Correcting {inspection.parent_review_id}. Saving creates a linked version using
                  the historical schema; the current website is not inspected.
                </p>
                {inspection.excluded_mappings?.map((item) => (
                  <p key={item.field_id}>
                    {item.label}: {item.reason}
                  </p>
                ))}
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  disabled={busy || !!pending}
                  onClick={() => {
                    setInspection(null);
                    setMappings({});
                    setCandidates([]);
                    setNotice("Revision cancelled. No new version was saved.");
                  }}
                >
                  Cancel revision
                </Button>
              </div>
            </Banner>
          )}

          <form onSubmit={findSources} className="flex flex-wrap sm:flex-nowrap gap-2.5">
            <div className="flex-1 min-w-0">
              <Input
                aria-label="Find mapping sources"
                required
                maxLength={200}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                disabled={!!pending}
                placeholder="Search approved facts and indexed document text"
              />
            </div>
            <Button type="submit" variant="secondary" disabled={busy || !!pending}>
              Find sources
            </Button>
          </form>

          <div className="space-y-3">
            {inspection.fields.map((field) => {
              const availableSources = sourcesFor(field);
              const sourceOptions = [
                { value: "manual", label: "User-entered value (no source verification)" },
                ...availableSources.map((source) => ({
                  value: source.source_id,
                  label: source.label,
                })),
              ];
              return (
                <div
                  key={field.field_id}
                  className="rounded-[14px] bg-surface-1 border border-line p-3.5 space-y-2.5 text-sm"
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-text">{field.label}</span>
                    {field.required && <Chip tone="warning">Required</Chip>}
                    <Chip>{field.type}</Chip>
                  </div>

                  {field.blocked_reason ? (
                    <p className="text-xs text-warning">{field.blocked_reason}</p>
                  ) : (
                    <>
                      <Select
                        label={`Source for ${field.label}`}
                        ariaLabel={`Source for ${field.label}`}
                        disabled={!!pending}
                        value={
                          mappings[field.field_id]?.kind === "manual"
                            ? "manual"
                            : mappings[field.field_id]?.source_id || "manual"
                        }
                        onChange={(selectedId) => {
                          const source = availableSources.find(
                            (item) => item.source_id === selectedId
                          );
                          setMappings((previous) => ({
                            ...previous,
                            [field.field_id]: source
                              ? {
                                  field_id: field.field_id,
                                  kind: source.kind,
                                  source_id: source.source_id,
                                  source_hash: source.source_hash,
                                  quote:
                                    source.kind === "memory" &&
                                    source.quote.length <= field.max_length
                                      ? source.quote
                                      : "",
                                  displayLabel: source.label,
                                }
                              : blank(field),
                          }));
                        }}
                        options={sourceOptions}
                      />

                      <Input
                        label={`Proposed value for ${field.label}`}
                        aria-label={`Proposed value for ${field.label}`}
                        disabled={!!pending}
                        maxLength={field.max_length}
                        value={mappings[field.field_id]?.quote || ""}
                        onChange={(e) =>
                          setMappings((previous) => ({
                            ...previous,
                            [field.field_id]: {
                              ...(previous[field.field_id] || blank(field)),
                              quote: e.target.value,
                            },
                          }))
                        }
                      />

                      {mappings[field.field_id]?.kind !== "manual" && mappings[field.field_id] && (
                        <p className="text-xs text-text-3">
                          Use an exact part of the selected source text.{" "}
                          {
                            availableSources.find(
                              (item) => item.source_id === mappings[field.field_id].source_id
                            )?.quote
                          }
                        </p>
                      )}
                      {field.type === "select" && (
                        <p className="text-xs text-text-3">
                          Allowed options:{" "}
                          {field.options
                            .filter((option) => !option.disabled)
                            .map((option) => option.label)
                            .join(", ")}
                        </p>
                      )}
                      {(field.type === "number" || field.type === "date") && (
                        <p className="text-xs text-text-3">
                          {field.type === "date" ? "Use YYYY-MM-DD." : "Use a plain number."}{" "}
                          Bounds: {field.min || "none"} to {field.max || "none"}.
                        </p>
                      )}
                    </>
                  )}
                </div>
              );
            })}
          </div>

          <Button
            type="button"
            variant="primary"
            disabled={busy || !!pending}
            onClick={() => void preview()}
          >
            Preview local review sheet
          </Button>
        </Card>
      )}

      {pending && (
        <section
          aria-label="Approve local form review"
          className="rounded-[18px] border border-warning/45 bg-warning-soft p-4 space-y-3"
        >
          <h3 className="text-base font-semibold text-text">3. Approve the exact local sheet</h3>
          <p className="text-xs text-text-2">
            {pending.preview.source} · Saving this sheet does not fill or submit the source form.
          </p>
          {pending.preview.parent_review_id && (
            <section aria-label="Revision changes" className="space-y-2 text-xs">
              <p className="text-text font-medium">
                New version of {pending.preview.parent_review_id}. Original retained.
              </p>
              {pending.preview.changes?.map((change) => (
                <div
                  key={change.field_id}
                  className="rounded-[12px] bg-surface-1 border border-line p-3 break-words space-y-1"
                >
                  <p className="font-semibold text-text">
                    {change.label}: {change.change}
                  </p>
                  <p className="text-text-2">
                    Before:{" "}
                    {change.before
                      ? `${change.before.value} · ${change.before.source.label} · Source text: ${change.before.source.quote}`
                      : "Unmapped"}
                  </p>
                  {change.before?.source.source_hash && (
                    <p className="text-text-3 font-mono">
                      Previous source version: {change.before.source.source_hash.slice(0, 12)}
                    </p>
                  )}
                  <p className="text-text-2">
                    After:{" "}
                    {change.after
                      ? `${change.after.value} · ${change.after.source.label} · Source text: ${change.after.source.quote}`
                      : "Unmapped"}
                  </p>
                  {change.after?.source.source_hash && (
                    <p className="text-text-3 font-mono">
                      Selected source version: {change.after.source.source_hash.slice(0, 12)}
                    </p>
                  )}
                </div>
              ))}
            </section>
          )}
          {reviewRows(pending.preview.mappings)}
          {pending.preview.unmapped_required.length > 0 && (
            <p className="text-xs text-warning">
              Required fields still unmapped: {pending.preview.unmapped_required.join(", ")}
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="primary" disabled={busy} onClick={() => void decide(true)}>
              Approve local review
            </Button>
            <Button
              type="button"
              variant="secondary"
              disabled={busy}
              onClick={() => void decide(false)}
            >
              Deny review
            </Button>
          </div>
        </section>
      )}

      <Card as="section" aria-label="Saved form reviews" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-base font-semibold text-text">Saved review sheets</h3>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            disabled={busy}
            onClick={() => void guarded(reload)}
          >
            Refresh saved reviews
          </Button>
        </div>

        {!summaries.length && <p className="text-sm text-text-3">No saved form reviews.</p>}

        <ul className="space-y-2">
          {summaries.map((item) => (
            <li key={item.id} className="flex flex-wrap items-center gap-3">
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={busy}
                onClick={() =>
                  void guarded(async () => setReview(await request(`/forms/reviews/${item.id}`)))
                }
              >
                Open review {item.id}
              </Button>
              <span className="text-xs text-text-3">
                {item.mapping_count} values · {formatKolkataAbsolute(item.created_at)}
                {item.parent_review_id ? ` · Revision of ${item.parent_review_id}` : ""}
              </span>
            </li>
          ))}
        </ul>

        {review && (
          <section
            aria-label="Saved review detail"
            className="space-y-3 pt-3 border-t border-line"
          >
            <p className="font-semibold text-text">{review.source_label}</p>
            {reviewRows(review.mappings)}
            {review.unmapped_required.length > 0 && (
              <p className="text-xs text-warning">
                Required fields still unmapped: {review.unmapped_required.join(", ")}
              </p>
            )}
            <p className="text-xs text-text-3">
              Saved schema snapshot. Recheck sources before future use.
            </p>
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={busy || !!pending}
                onClick={() => void revise()}
              >
                Revise this sheet
              </Button>
              {review.parent_review_id && (
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  disabled={busy}
                  onClick={() =>
                    void guarded(async () =>
                      setReview(await request(`/forms/reviews/${review.parent_review_id}`))
                    )
                  }
                >
                  Open original {review.parent_review_id}
                </Button>
              )}
              {review.derived_reviews?.map((child) => (
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  key={child.id}
                  disabled={busy}
                  onClick={() =>
                    void guarded(async () => setReview(await request(`/forms/reviews/${child.id}`)))
                  }
                >
                  Open derived version {child.id}
                </Button>
              ))}
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={busy}
                onClick={() =>
                  void guarded(async () =>
                    setReview(await request(`/forms/reviews/${review.id}?verify=true`))
                  )
                }
              >
                Recheck saved sources
              </Button>
            </div>
            {review.source_statuses?.map((status) => (
              <p className="text-xs text-text-2" key={status.field_id}>
                {review.mappings.find((item) => item.field_id === status.field_id)?.label}:{" "}
                {status.status}
              </p>
            ))}
            <FormHandoffPanel key={review.id} reviewId={review.id} disabled={busy || !!pending} />
          </section>
        )}
      </Card>
    </section>
  );
}
