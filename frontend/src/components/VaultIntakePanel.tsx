import { useCallback, useEffect, useRef, useState } from "react";
import { FileUp, Lock, ShieldCheck } from "lucide-react";
import { Banner, Button, Card, Checkbox, Chip, Input, Select, Tabs } from "./ui";
import { formatKolkataAbsolute } from "../utils/format";

type SectionKey = "personal" | "family" | "education" | "identity" | "additional";

type FieldSpec = {
  key: string;
  section: SectionKey;
  subsection: string;
  label: string;
  sensitive: boolean;
  auto_reuse: boolean;
  requires_confirmation: boolean;
  never_auto_claim_qualification?: boolean;
};

type StoredField = {
  field_key: string;
  section: SectionKey;
  subsection: string;
  label: string;
  value?: string;
  masked_value: string;
  has_value: boolean;
  source: string;
  source_document_id: string;
  source_location: string;
  verification_status: "unverified" | "extracted_unconfirmed" | "verified" | "conflicted" | "stale";
  extraction_confidence: number;
  date_last_confirmed: string;
  auto_reuse: boolean;
  requires_confirmation: boolean;
  sensitive: boolean;
  discrepancy?: { alternate_value: string; alternate_source: string; note: string } | null;
  record_hash: string;
};

type ExtractedCandidate = {
  field_key: string;
  section: SectionKey;
  label: string;
  value: string;
  masked_value: string;
  sensitive: boolean;
  source_location: string;
  extraction_confidence: number;
  selected: boolean;
};

type DocMeta = {
  document_id: string;
  name: string;
  doc_type: string;
  verification_status: string;
  mime_type: string;
  size_bytes: number;
  sha256: string;
  image_width?: number | null;
  image_height?: number | null;
};

type PendingAction = {
  path: string;
  body: Record<string, string>;
  approval_id: string;
  description: string;
  fieldLabel?: string;
};

const SECTION_LABELS: Record<SectionKey, string> = {
  personal: "1. Personal Information",
  family: "2. Family Information",
  education: "3. Educational Information",
  identity: "4. Identity Documents",
  additional: "5. Additional Information",
};

const DOC_CATEGORIES = [
  "application_record",
  "class10_marksheet",
  "class12_marksheet",
  "aadhaar",
  "apaar",
  "digilocker",
  "passport",
  "birth_certificate",
  "school_id",
  "photograph",
  "signature",
  "certificate",
  "other",
];

const DOC_CATEGORY_OPTIONS = DOC_CATEGORIES.map((cat) => ({
  value: cat,
  label: cat,
}));

export function VaultIntakePanel({
  request,
  leaseId,
  halted,
}: {
  request: (path: string, body?: Record<string, string>) => Promise<any>;
  leaseId: string;
  halted: boolean;
}) {
  const [section, setSection] = useState<SectionKey>("personal");
  const [specs, setSpecs] = useState<FieldSpec[]>([]);
  const [stored, setStored] = useState<Record<string, StoredField>>({});
  const [draftEdits, setDraftEdits] = useState<
    Record<string, { value: string; source: string; discrepancyNote?: string; alternateValue?: string }>
  >({});
  const [docsMeta, setDocsMeta] = useState<DocMeta[]>([]);
  const [uploadDocType, setUploadDocType] = useState("application_record");
  const [candidates, setCandidates] = useState<ExtractedCandidate[]>([]);
  const [extractDocId, setExtractDocId] = useState("");
  const [revealed, setRevealed] = useState<{ field_key: string; value: string } | null>(null);
  const [auditEvents, setAuditEvents] = useState<any[] | null>(null);
  const [pending, setPending] = useState<PendingAction | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState(
    "Complete your organized Personal Vault profile once. Sensitive identifiers remain encrypted and masked."
  );
  const mounted = useRef(true);

  const loadAll = useCallback(async () => {
    try {
      const [schemaRes, profileRes, docRes] = await Promise.all([
        request("/vault/profile/schema"),
        request("/vault/profile"),
        request("/vault/live/documents/list", {}),
      ]);
      if (!mounted.current) return;
      setSpecs(schemaRes.fields || []);
      const map: Record<string, StoredField> = {};
      for (const item of profileRes.fields || []) map[item.field_key] = item;
      setStored(map);
      setDocsMeta(docRes.metadata || []);
    } catch (err) {
      if (mounted.current)
        setError(err instanceof Error ? err.message : "Unable to load Personal Vault intake");
    }
  }, [request]);

  useEffect(() => {
    mounted.current = true;
    void loadAll();
    return () => {
      mounted.current = false;
      setRevealed(null);
      setDraftEdits({});
    };
  }, [loadAll]);

  useEffect(() => {
    if (!revealed) return;
    const timer = window.setTimeout(() => setRevealed(null), 10_000);
    return () => window.clearTimeout(timer);
  }, [revealed]);

  const run = async (fn: () => Promise<void>) => {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (err) {
      if (mounted.current)
        setError(err instanceof Error ? err.message : "Vault intake operation unavailable");
    } finally {
      if (mounted.current) setBusy(false);
    }
  };

  const askApproval = async (path: string, body: Record<string, string>, fieldLabel?: string) => {
    const res = await request(path, body);
    if (!res.requires_confirmation) throw new Error("Exact approval preview unavailable");
    setPending({
      path,
      body,
      approval_id: res.approval_id,
      description: res.preview?.description || "Confirm Vault action",
      fieldLabel,
    });
  };

  const stageAndPreviewBatch = (items: Record<string, unknown>[], label: string) =>
    run(async () => {
      if (!items.length) throw new Error("Enter or select at least one field to save.");
      const staged = await request("/vault/profile/stage", { fields: JSON.stringify(items) });
      await askApproval(
        "/vault/profile/commit",
        { draft_id: staged.draft_id, draft_hash: staged.draft_hash, lease_id: staged.lease_id },
        label
      );
    });

  const saveSectionEdits = () => {
    const items: Record<string, unknown>[] = [];
    for (const spec of specs.filter((s) => s.section === section)) {
      const edit = draftEdits[spec.key];
      const val = edit?.value?.trim();
      if (!val) continue;
      const item: Record<string, unknown> = {
        field_key: spec.key,
        value: val,
        source: edit?.source?.trim() || "manual_intake",
        verification_status: "verified",
        extraction_confidence: 1.0,
      };
      if (edit?.alternateValue?.trim()) {
        item.discrepancy = {
          alternate_value: edit.alternateValue.trim(),
          alternate_source: "user_note",
          note:
            edit.discrepancyNote?.trim() || "Alternate record noted by user; confirm per application.",
        };
      }
      items.push(item);
    }
    void stageAndPreviewBatch(items, SECTION_LABELS[section]);
  };

  const confirmExistingField = (field: StoredField) => {
    if (field.sensitive) {
      setError("Re-enter or reveal sensitive fields before confirming changes.");
      return;
    }
    void stageAndPreviewBatch(
      [
        {
          field_key: field.field_key,
          value: field.value || "",
          source: field.source,
          source_document_id: field.source_document_id,
          source_location: field.source_location,
          verification_status: "verified",
          extraction_confidence: 1.0,
          auto_reuse: !field.sensitive && !field.discrepancy,
          requires_confirmation: Boolean(field.sensitive || field.discrepancy),
        },
      ],
      field.label
    );
  };

  const uploadDoc = (file: File) =>
    run(async () => {
      if (file.size > 10 * 1024 * 1024) throw new Error("Choose a document up to 10 MiB.");
      const bytes = new Uint8Array(await file.arrayBuffer());
      let binary = "";
      for (let i = 0; i < bytes.length; i += 8192)
        binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
      const draft = await request("/vault/live/documents/stage", {
        name: file.name,
        bytes: btoa(binary),
        doc_type: uploadDocType,
        source_label: "vault_onboarding",
      });
      bytes.fill(0);
      await askApproval("/vault/live/documents/commit", draft, `${file.name} (${uploadDocType})`);
    });

  const extractDoc = (docId: string) =>
    run(async () => {
      const data = await request("/vault/live/documents/extract", { document_id: docId });
      setExtractDocId(docId);
      const list: ExtractedCandidate[] = (data.profile_candidates || []).map((c: any) => ({
        ...c,
        selected: true,
      }));
      setCandidates(list);
      setNotice(
        list.length
          ? `Extracted ${list.length} structured candidate field(s) from ${data.name}. Verify every spelling and number before saving.`
          : `Read ${data.name}. No structured profile lines auto-matched; enter missing fields directly in the sections below.`
      );
    });

  const commitCandidates = () => {
    const chosen = candidates.filter((c) => c.selected && c.value.trim());
    const batch = chosen.map((c) => ({
      field_key: c.field_key,
      value: c.value.trim(),
      source: `document:${uploadDocType}`,
      source_document_id: extractDocId,
      source_location: c.source_location,
      verification_status: "verified",
      extraction_confidence: c.extraction_confidence,
    }));
    void stageAndPreviewBatch(batch, `${batch.length} extracted field(s)`);
  };

  const decide = (approve: boolean) =>
    run(async () => {
      if (!pending) return;
      const chosen = pending;
      await request(`/approvals/${chosen.approval_id}/decision`, {
        decision: approve ? "approve" : "deny",
      });
      setPending(null);
      if (!approve) {
        setNotice("Denied. No Personal Vault changes were made.");
        return;
      }
      const res = await request(chosen.path, { ...chosen.body, approval_id: chosen.approval_id });
      if (chosen.path === "/vault/profile/reveal") {
        setRevealed({ field_key: res.field_key, value: res.value });
        setNotice("Sensitive value revealed for 10 seconds.");
      } else if (chosen.path === "/vault/live/documents/commit") {
        setNotice("Encrypted document saved. Extracting candidates locally...");
        await loadAll();
        const ext = await request("/vault/live/documents/extract", {
          document_id: res.document_id,
        });
        setExtractDocId(res.document_id);
        setCandidates((ext.profile_candidates || []).map((c: any) => ({ ...c, selected: true })));
      } else if (chosen.path === "/vault/profile/commit") {
        setDraftEdits({});
        setCandidates([]);
        setNotice(`Saved ${res.field_count} verified field(s) encrypted in Personal Vault.`);
        await loadAll();
      } else {
        setNotice("Personal Vault updated securely.");
        await loadAll();
      }
    });

  const sectionSpecs = specs.filter((s) => s.section === section);
  const completedCount = specs.filter((s) => Boolean(stored[s.key]?.has_value)).length;

  const statusTone = (
    status: StoredField["verification_status"]
  ): "success" | "warning" | "danger" | "neutral" => {
    if (status === "verified") return "success";
    if (status === "conflicted") return "danger";
    if (status === "extracted_unconfirmed" || status === "stale") return "warning";
    return "neutral";
  };

  return (
    <Card as="section" aria-label="Personal Vault Intake" className="space-y-4 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
        <div className="space-y-0.5">
          <h3 className="text-base font-semibold text-text flex items-center gap-2">
            <ShieldCheck size={17} className="text-success" aria-hidden="true" />
            One-Time Personal Vault Onboarding &amp; Profile
          </h3>
          <p className="text-xs text-text-3">
            Stored fields: {completedCount} / {specs.length} · Encrypted with Windows DPAPI +
            AES-256-GCM
          </p>
        </div>
        <Button
          type="button"
          variant="secondary"
          size="sm"
          disabled={busy || halted}
          onClick={() =>
            void run(async () => setAuditEvents((await request("/vault/profile/audit")).events || []))
          }
        >
          View encrypted profile audit
        </Button>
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

      {pending && (
        <div
          role="dialog"
          aria-label="Approve Personal Vault intake action"
          className="rounded-[14px] border border-warning/45 bg-warning-soft p-4 space-y-2.5"
        >
          <p className="font-semibold text-sm text-text">{pending.description}</p>
          {pending.fieldLabel && <p className="text-text-2">Target: {pending.fieldLabel}</p>}
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant="primary"
              size="sm"
              disabled={busy || halted}
              onClick={() => void decide(true)}
            >
              Approve Personal Vault action
            </Button>
            <Button type="button" variant="secondary" size="sm" disabled={busy} onClick={() => void decide(false)}>
              Deny
            </Button>
          </div>
        </div>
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
          <span className="font-mono text-xs">
            Revealed {revealed.field_key}:{" "}
            <output aria-label="Revealed profile value">{revealed.value}</output>
          </span>
        </Banner>
      )}

      {/* Document-Assisted Intake */}
      <div className="rounded-[14px] bg-surface-1 border border-line p-4 space-y-3">
        <p className="font-semibold text-sm text-text flex items-center gap-2">
          <FileUp size={15} className="text-text-2" aria-hidden="true" />
          Document Intake &amp; Local Extraction (PDF, DOCX, TXT, PNG, JPEG)
        </p>
        <div className="flex flex-wrap items-end gap-3">
          <div className="min-w-[200px]">
            <Select
              label="Document type"
              ariaLabel="Intake document category"
              value={uploadDocType}
              disabled={busy || halted || !!pending}
              onChange={setUploadDocType}
              options={DOC_CATEGORY_OPTIONS}
            />
          </div>
          <label className="space-y-1.5">
            <span className="block text-[13px] font-medium text-text-2">Choose encrypted file</span>
            <input
              aria-label="Upload document to Personal Vault"
              type="file"
              accept=".txt,.pdf,.docx,.png,.jpg,.jpeg"
              disabled={busy || halted || !!pending}
              onChange={(e) => {
                const file = e.target.files?.[0];
                e.target.value = "";
                if (file) void uploadDoc(file);
              }}
              className="block text-xs text-text-2 file:mr-2.5 file:py-1.5 file:px-3 file:rounded-full file:border file:border-line-strong file:bg-surface-3 file:text-text file:text-xs file:cursor-pointer"
            />
          </label>
        </div>

        {docsMeta.length > 0 && (
          <ul className="space-y-2">
            {docsMeta.map((doc) => (
              <li
                key={doc.document_id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-[12px] bg-surface-2 p-2.5 border border-line"
              >
                <span className="text-text">
                  {doc.name} · <strong>{doc.doc_type}</strong> · {doc.verification_status}
                  {doc.image_width ? ` · ${doc.image_width}x${doc.image_height}px` : ""}
                </span>
                <div className="flex flex-wrap gap-2">
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    disabled={busy || !!pending}
                    onClick={() => void extractDoc(doc.document_id)}
                  >
                    Extract fields
                  </Button>
                  <Button
                    type="button"
                    variant="danger"
                    size="sm"
                    disabled={busy || !!pending}
                    onClick={() =>
                      void run(async () =>
                        askApproval(
                          "/vault/documents/delete",
                          { document_id: doc.document_id, sha256: doc.sha256, lease_id: leaseId },
                          `${doc.name} (T4 delete)`
                        )
                      )
                    }
                  >
                    Delete doc · T4
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}

        {candidates.length > 0 && (
          <div className="space-y-2.5 border-t border-line pt-3">
            <p className="font-semibold text-sm text-text">
              Extracted candidates — verify before saving
            </p>
            {candidates.map((cand, idx) => (
              <div
                key={cand.field_key}
                className="grid grid-cols-1 md:grid-cols-3 gap-2.5 items-center border border-line bg-surface-2 p-2.5 rounded-[12px]"
              >
                <Checkbox
                  checked={cand.selected}
                  onChange={(checked) =>
                    setCandidates((prev) =>
                      prev.map((c, i) => (i === idx ? { ...c, selected: checked } : c))
                    )
                  }
                  label={`${cand.label} (${Math.round(cand.extraction_confidence * 100)}%)`}
                />
                <Input
                  aria-label={`Verify extracted ${cand.label}`}
                  type={cand.sensitive ? "password" : "text"}
                  value={cand.value}
                  onChange={(e) =>
                    setCandidates((prev) =>
                      prev.map((c, i) => (i === idx ? { ...c, value: e.target.value } : c))
                    )
                  }
                />
                <span className="text-text-3 text-xs">
                  {cand.source_location}
                  {stored[cand.field_key]?.has_value &&
                  stored[cand.field_key].masked_value !== cand.masked_value
                    ? " · Differs from stored record!"
                    : ""}
                </span>
              </div>
            ))}
            <Button
              type="button"
              variant="primary"
              size="sm"
              disabled={busy || !!pending}
              onClick={commitCandidates}
            >
              Stage &amp; approve selected extracted fields
            </Button>
          </div>
        )}
      </div>

      {/* 5 Section Tabs */}
      <Tabs
        activeId={section}
        onChange={(id) => setSection(id as SectionKey)}
        ariaLabel="Personal Vault onboarding sections"
        items={(Object.keys(SECTION_LABELS) as SectionKey[]).map((key) => ({
          id: key,
          label: SECTION_LABELS[key],
        }))}
      />

      {section === "education" && (
        <Banner tone="warning">
          Class 10 and Class 12 records are strictly isolated. Explored exams and academic
          interests are never mapped as qualification scores.
        </Banner>
      )}
      {section === "additional" && (
        <Banner tone="warning">
          Financial income always requires per-application confirmation. Health/medical questions
          are never permanently stored and are asked fresh per form.
        </Banner>
      )}

      {/* Fields in Active Section */}
      <div className="space-y-2.5 max-h-96 overflow-y-auto pr-1">
        {sectionSpecs.map((spec) => {
          const rec = stored[spec.key];
          const edit = draftEdits[spec.key];
          return (
            <div
              key={spec.key}
              className="rounded-[14px] border border-line bg-surface-1 p-3.5 space-y-2"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-sm text-text inline-flex items-center gap-1.5">
                  {spec.sensitive && <Lock size={13} className="text-text-3" aria-hidden="true" />}
                  {spec.label}{" "}
                  <span className="text-text-3 font-normal text-xs">({spec.subsection})</span>
                </span>
                <div className="flex flex-wrap gap-1.5">
                  {rec ? (
                    <>
                      <Chip tone={statusTone(rec.verification_status)}>
                        {rec.verification_status}
                      </Chip>
                      <Chip>conf {Math.round(rec.extraction_confidence * 100)}%</Chip>
                      <Chip>{rec.auto_reuse ? "auto-reuse" : "confirm-per-app"}</Chip>
                    </>
                  ) : (
                    <span className="text-text-3">Not stored</span>
                  )}
                </div>
              </div>

              {rec && (
                <div className="text-text-2 space-y-1 text-xs">
                  <p className="inline-flex flex-wrap items-center gap-1.5">
                    <Lock size={12} className="text-text-3 shrink-0" aria-hidden="true" />
                    Stored: <strong className="text-text font-mono">{rec.masked_value}</strong> ·
                    Source: {rec.source}
                    {rec.date_last_confirmed
                      ? ` · Confirmed ${rec.date_last_confirmed.slice(0, 10)}`
                      : ""}
                  </p>
                  {rec.discrepancy && (
                    <p className="text-warning">
                      Conflict flagged: alternate "{rec.discrepancy.alternate_value}" (
                      {rec.discrepancy.alternate_source}) — {rec.discrepancy.note}
                    </p>
                  )}
                </div>
              )}

              <div className="flex flex-wrap gap-2 items-center">
                <div className="flex-1 min-w-[200px]">
                  <Input
                    aria-label={spec.label}
                    type={spec.sensitive ? "password" : "text"}
                    placeholder={
                      rec
                        ? spec.sensitive
                          ? "Enter new value to update"
                          : rec.masked_value
                        : `Enter ${spec.label}`
                    }
                    value={edit?.value ?? ""}
                    disabled={busy || !!pending || halted}
                    autoComplete="off"
                    onChange={(e) =>
                      setDraftEdits((prev) => ({
                        ...prev,
                        [spec.key]: {
                          ...(prev[spec.key] || { source: "manual_intake" }),
                          value: e.target.value,
                        },
                      }))
                    }
                  />
                </div>
                {rec?.sensitive && (
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    disabled={busy || !!pending || halted}
                    onClick={() =>
                      void run(async () =>
                        askApproval(
                          "/vault/profile/reveal",
                          { field_key: rec.field_key, record_hash: rec.record_hash, lease_id: leaseId },
                          rec.label
                        )
                      )
                    }
                  >
                    Reveal 10s
                  </Button>
                )}
                {rec && !rec.sensitive && rec.verification_status !== "verified" && (
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    disabled={busy || !!pending || halted}
                    onClick={() => confirmExistingField(rec)}
                  >
                    Confirm
                  </Button>
                )}
                {rec && (
                  <Button
                    type="button"
                    variant="danger"
                    size="sm"
                    disabled={busy || !!pending || halted}
                    onClick={() =>
                      void run(async () =>
                        askApproval(
                          "/vault/profile/delete",
                          { field_key: rec.field_key, record_hash: rec.record_hash, lease_id: leaseId },
                          `${rec.label} (T4 delete)`
                        )
                      )
                    }
                  >
                    Delete · T4
                  </Button>
                )}
              </div>
            </div>
          );
        })}
      </div>

      <div>
        <Button
          type="button"
          variant="primary"
          disabled={busy || !!pending || halted}
          onClick={saveSectionEdits}
        >
          Save updated {SECTION_LABELS[section]} fields · T2 preview
        </Button>
      </div>

      {auditEvents && (
        <div className="rounded-[14px] bg-surface-1 border border-line p-3 space-y-1.5 max-h-40 overflow-y-auto">
          <div className="flex justify-between items-center">
            <span className="font-semibold text-text">Encrypted profile audit history</span>
            <Button type="button" variant="secondary" size="sm" onClick={() => setAuditEvents(null)}>
              Close
            </Button>
          </div>
          {auditEvents.map((ev) => (
            <p key={ev.id} className="text-text-3 font-mono">
              {formatKolkataAbsolute(ev.created)} · {ev.action} ·{" "}
              {(ev.field_keys || [ev.field_key]).join(", ")}
            </p>
          ))}
        </div>
      )}
    </Card>
  );
}
