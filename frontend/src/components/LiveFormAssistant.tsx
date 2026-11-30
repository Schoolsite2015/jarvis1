import { useCallback, useEffect, useRef, useState } from "react";
import { Banner, Button, Card, Checkbox, Chip, ConsentCard, Input, Select } from "./ui";

export type FormRequest = { request_id: string; url: string; state: string };

type Field = {
  field_id: string;
  label: string;
  type: string;
  required: boolean;
  blocked_reason: string;
  declaration: boolean;
  has_value?: boolean;
  accept?: string;
  multiple?: boolean;
  group_label?: string;
  section_heading?: string;
  hint?: string;
  options: { value: string; label: string; disabled: boolean }[];
};

type FieldTraceRow = {
  field_id: string;
  label: string;
  input_type: string;
  mapped_vault_field: string;
  masked_preview?: string;
  action_tried: string;
  result: string;
  reason: string;
};

type Inspection = {
  url: string;
  schema_hash?: string;
  page_title?: string;
  heading?: string;
  step_indicator?: string;
  already_submitted_notice?: boolean;
  fields: Field[];
  actions: { action_id: string; label: string; href: string }[];
  handoff_required: boolean;
  handoff_reason?: string;
  blocked_requests: number;
  blocker_code?: string;
  blocker_message?: string;
  field_trace?: FieldTraceRow[];
  cross_origin_iframes?: { src_origin: string; title?: string }[];
};

type Doc = {
  document_id: string;
  name: string;
  doc_type?: string;
  candidates?: { label: string; value: string; location: string }[];
  segments?: { text: string; location: string }[];
  available?: boolean;
  reason?: string;
};

type Mapping = {
  field_id: string;
  value: string | boolean | string[];
  document_id?: string;
  source_quote?: string;
  vault_field_key?: string;
  confirmed_manual?: boolean;
};

type VaultProposal = {
  field_id: string;
  label: string;
  type: string;
  required: boolean;
  status: string;
  vault_field_key?: string;
  proposed_value?: string | boolean;
  masked_value?: string;
  sensitive?: boolean;
  document_id?: string;
  document_name?: string;
  doc_type?: string;
  source?: string;
  verification_status?: string;
  requires_confirmation?: boolean;
  ask_fresh?: boolean;
  discrepancy?: { alternate_value: string; alternate_source: string; note: string } | null;
  choices?: { value?: string; label: string; field_key?: string; document_id?: string }[];
  reason?: string;
};

type Dashboard = {
  application_name: string;
  url: string;
  workflow_step: string;
  paused: boolean;
  fields_detected: number;
  auto_completed: number;
  verified_in_dom: number;
  awaiting_confirmation: number;
  missing_count: number;
  documents_uploaded: number;
  documents_required: number;
  validation_errors: number;
  progress_percent: number;
  consequential: boolean;
  total_fields?: number;
  blocker_code?: string;
  blocker_message?: string;
  field_trace?: FieldTraceRow[];
  expires_in?: number | null;
};

type Session = { session_id: string; session_access: string };

type Pending = {
  path: string;
  body: Record<string, string>;
  approval_id: string;
  description: string;
  private_preview?: {
    label: string;
    value: unknown;
    declaration: boolean;
    document_id: string;
    file_hash?: string;
  }[];
  action_label?: string;
};

const semantic = (text: string) => {
  const key = text.toLowerCase().replace(/[^a-z0-9]/g, "");
  const aliases: Record<string, string> = {
    fullname: "name",
    applicantname: "name",
    studentname: "name",
    dateofbirth: "dob",
    birthdate: "dob",
    mobileno: "phone",
    mobilenumber: "phone",
    phonenumber: "phone",
    emailaddress: "email",
    rollno: "rollnumber",
    fathername: "fathersname",
    mothername: "mothersname",
  };
  return aliases[key] || key;
};

export function LiveFormAssistant({
  request,
  unlocked,
  leaseId,
  halted,
  command,
  onKeepalive,
}: {
  request: (path: string, body?: Record<string, string>) => Promise<any>;
  unlocked: boolean;
  leaseId: string;
  halted: boolean;
  command?: FormRequest;
  onKeepalive?: (expiresIn?: number) => void;
}) {
  const [url, setUrl] = useState("");
  const [session, setSession] = useState<Session | null>(null);
  const sessionRef = useRef<Session | null>(null);
  const [inspection, setInspection] = useState<Inspection | null>(null);
  const [docs, setDocs] = useState<Doc[]>([]);
  const [docMetaMap, setDocMetaMap] = useState<Record<string, { doc_type: string }>>({});
  const [mappings, setMappings] = useState<Record<string, Mapping>>({});
  const [vaultProposals, setVaultProposals] = useState<Record<string, VaultProposal>>({});
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [fieldTrace, setFieldTrace] = useState<FieldTraceRow[]>([]);
  const [blocker, setBlocker] = useState<{ code: string; message: string }>({ code: "", message: "" });
  const [validation, setValidation] = useState<{
    valid: boolean;
    errors: { field_id: string; message: string }[];
    warnings: { field_id: string; message: string }[];
    consequential: boolean;
  } | null>(null);
  const [filledSummary, setFilledSummary] = useState<
    Record<string, { label: string; source: string; mode: string }>
  >({});
  const [showReview, setShowReview] = useState(false);
  const [guardianConfirmed, setGuardianConfirmed] = useState(false);
  const [editingEnabled, setEditingEnabled] = useState(true);
  const [selectedAction, setSelectedAction] = useState("");
  const [pending, setPending] = useState<Pending | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState(
    "Provide the real form URL. I’ll inspect its fields before asking for relevant documents or missing information."
  );
  const [results, setResults] = useState<any[]>([]);
  const mounted = useRef(true);
  const epoch = useRef(0);
  const busyRef = useRef(false);
  const openedCommands = useRef(new Set<string>());
  const proposed = useRef(new Set<string>());

  const clearData = () => {
    epoch.current++;
    setDocs([]);
    setDocMetaMap({});
    setMappings({});
    setVaultProposals({});
    setFieldTrace([]);
    setBlocker({ code: "", message: "" });
    setValidation(null);
    setPending(null);
    setInspection(null);
    setResults([]);
    setShowReview(false);
  };

  const close = useCallback(async () => {
    const known = sessionRef.current;
    if (!known) return;
    const result = await request("/vault/live/close", known);
    if (!result.closed)
      throw new Error(
        "Browser closure unconfirmed. Close its window manually; the private capture shield remains active."
      );
    sessionRef.current = null;
    proposed.current.clear();
    if (mounted.current) {
      setSession(null);
      setDashboard(null);
      setFilledSummary({});
      setGuardianConfirmed(false);
      clearData();
      setNotice("Owned real browser closed. Private document files remain encrypted in the vault.");
    }
  }, [request]);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      epoch.current++;
      void close().catch(() => {});
    };
  }, [close]);

  useEffect(() => {
    if (!unlocked) clearData();
  }, [unlocked]);

  useEffect(() => {
    if (!unlocked) return;
    const generation = epoch.current;
    void request("/vault/live/documents/list", {})
      .then((data) => {
        if (mounted.current && generation === epoch.current) {
          setDocs(data.documents || []);
          const metaMap: Record<string, { doc_type: string }> = {};
          for (const m of data.metadata || []) metaMap[m.document_id] = m;
          setDocMetaMap(metaMap);
        }
      })
      .catch(() => {});
  }, [unlocked, request]);

  useEffect(() => {
    if (halted) {
      clearData();
      void close().catch(() => {});
    }
  }, [halted, close]);

  const run = async (action: (generation: number) => Promise<void>) => {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    setError("");
    const generation = epoch.current;
    try {
      await action(generation);
    } catch (err) {
      if (mounted.current && epoch.current === generation) {
        setError(
          err instanceof Error && err.message && !err.message.includes("Unexpected")
            ? err.message
            : "This step is unavailable, changed or expired. Inspect the real browser, unlock again if needed, and review before another attempt."
        );
      }
    } finally {
      busyRef.current = false;
      if (mounted.current) setBusy(false);
    }
  };

  const preview = async (path: string, body: Record<string, string>, generation: number) => {
    const data = await request(path, body);
    if (!mounted.current || generation !== epoch.current) return;
    if (typeof data?.expires_in === "number") onKeepalive?.(data.expires_in);
    if (!data.requires_confirmation) throw Error();
    setPending({
      path,
      body,
      approval_id: data.approval_id,
      description: data.preview.description,
      private_preview: data.private_preview,
      action_label: data.action_label,
    });
  };

  const applyVaultMapping = useCallback(
    async (
      generation: number,
      activeSession: Session,
      options?: { autoPrepare?: boolean; preserveTrace?: boolean }
    ) => {
      try {
        const mappedRes = await request("/vault/live/map", activeSession);
        if (!mounted.current || generation !== epoch.current) return;
        if (typeof mappedRes.expires_in === "number") onKeepalive?.(mappedRes.expires_in);
        if (mappedRes.inspection) setInspection(mappedRes.inspection);
        if (
          mappedRes.dashboard &&
          (typeof mappedRes.dashboard.fields_detected === "number" ||
            typeof mappedRes.dashboard.total_fields === "number")
        ) {
          setDashboard(mappedRes.dashboard);
        }
        if (!options?.preserveTrace) {
          if (Array.isArray(mappedRes.field_trace)) setFieldTrace(mappedRes.field_trace);
          else if (Array.isArray(mappedRes.inspection?.field_trace))
            setFieldTrace(mappedRes.inspection.field_trace);
        }
        if (typeof mappedRes.blocker_code === "string") {
          setBlocker({
            code: mappedRes.blocker_code,
            message: String(mappedRes.blocker_message || ""),
          });
        }
        if (mappedRes.validation && Array.isArray(mappedRes.validation.errors)) {
          setValidation({
            valid: Boolean(mappedRes.validation.valid),
            errors: mappedRes.validation.errors,
            warnings: Array.isArray(mappedRes.validation.warnings)
              ? mappedRes.validation.warnings
              : [],
            consequential: Boolean(mappedRes.validation.consequential),
          });
        }
        const propMap: Record<string, VaultProposal> = {};
        const autoAdditions: Record<string, Mapping> = {};
        for (const item of mappedRes.mapping?.mappings || []) {
          propMap[item.field_id] = item;
          if (
            item.status === "auto_mapped" &&
            item.proposed_value !== "" &&
            item.proposed_value !== undefined
          ) {
            autoAdditions[item.field_id] = {
              field_id: item.field_id,
              value: item.proposed_value,
              vault_field_key: item.vault_field_key,
              source_quote: String(item.proposed_value),
            };
          }
        }
        setVaultProposals(propMap);
        setMappings((prev) => ({ ...autoAdditions, ...prev }));

        const autoList = Object.values(autoAdditions).map((m) => ({
          field_id: m.field_id,
          value: m.value,
          ...(m.document_id ? { document_id: m.document_id } : {}),
          ...(m.source_quote ? { source_quote: m.source_quote } : {}),
          ...(m.vault_field_key ? { vault_field_key: m.vault_field_key } : {}),
        }));
        if (
          options?.autoPrepare &&
          autoList.length > 0 &&
          !mappedRes.inspection?.handoff_required &&
          !mappedRes.dashboard?.paused
        ) {
          try {
            const plan = await request("/vault/live/prepare", {
              ...activeSession,
              mode: "fill",
              action_id: "",
              mappings: JSON.stringify(autoList),
            });
            if (typeof plan?.expires_in === "number") onKeepalive?.(plan.expires_in);
            if (
              mounted.current &&
              generation === epoch.current &&
              plan?.plan_id &&
              plan?.plan_hash &&
              plan?.lease_id
            ) {
              const execBody = {
                ...activeSession,
                plan_id: String(plan.plan_id),
                plan_hash: String(plan.plan_hash),
                lease_id: String(plan.lease_id),
              };
              const execPreview = await request("/vault/live/execute", execBody);
              if (typeof execPreview?.expires_in === "number")
                onKeepalive?.(execPreview.expires_in);
              if (
                mounted.current &&
                generation === epoch.current &&
                execPreview?.requires_confirmation &&
                execPreview?.approval_id
              ) {
                setPending({
                  path: "/vault/live/execute",
                  body: execBody,
                  approval_id: execPreview.approval_id,
                  description: execPreview.preview.description,
                  private_preview: execPreview.private_preview,
                  action_label: execPreview.action_label,
                });
                setBlocker({
                  code: "approval_pending",
                  message:
                    "Approval pending: review the planned fields in the confirmation dialog below and click 'Approve this real form action' to start filling.",
                });
                setNotice(
                  "Form fields mapped from Personal Vault. Review and approve the fill batch to populate the website."
                );
              }
            }
          } catch (prepErr) {
            if (prepErr instanceof Error && prepErr.message && !prepErr.message.includes("Unexpected")) {
              setError(prepErr.message);
            }
          }
        }
      } catch (err) {
        if (err instanceof Error && err.message && !err.message.includes("Unexpected")) {
          setError(err.message);
        }
      }
    },
    [request, onKeepalive]
  );

  // Keep Personal Vault unlocked lease alive every 30s while an active form session is open
  useEffect(() => {
    if (!unlocked || !session || halted) return;
    const timer = window.setInterval(() => {
      if (!sessionRef.current || !mounted.current) return;
      void request("/vault/live/state", sessionRef.current)
        .then((stateRes) => {
          if (!mounted.current) return;
          if (typeof stateRes?.expires_in === "number") onKeepalive?.(stateRes.expires_in);
          if (stateRes && (typeof stateRes.fields_detected === "number" || typeof stateRes.total_fields === "number")) {
            setDashboard(stateRes);
          }
        })
        .catch(() => {});
    }, 30_000);
    return () => window.clearInterval(timer);
  }, [unlocked, session, halted, request, onKeepalive]);

  // Poll /vault/live/inspect while paused on login, OTP, or CAPTCHA handoff and auto-resume once cleared
  useEffect(() => {
    if (!unlocked || !session || !inspection?.handoff_required || halted || pending) return;
    let active = true;
    const timer = window.setInterval(() => {
      if (!sessionRef.current || !mounted.current || !active || busyRef.current) return;
      const generation = epoch.current;
      void request("/vault/live/inspect", sessionRef.current)
        .then(async (fresh) => {
          if (!mounted.current || !active || generation !== epoch.current) return;
          if (typeof fresh?.expires_in === "number") onKeepalive?.(fresh.expires_in);
          if (!fresh.handoff_required) {
            setInspection(fresh);
            setNotice("Login / verification completed. Mapping form fields and preparing fill batch...");
            if (Array.isArray(fresh.field_trace)) setFieldTrace(fresh.field_trace);
            if (typeof fresh.blocker_code === "string") {
              setBlocker({ code: fresh.blocker_code, message: String(fresh.blocker_message || "") });
            }
            if (sessionRef.current) {
              await applyVaultMapping(generation, sessionRef.current, { autoPrepare: true });
            }
          }
        })
        .catch(() => {});
    }, 1500);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [unlocked, session, inspection?.handoff_required, halted, pending, request, applyVaultMapping, onKeepalive]);

  useEffect(() => {
    if (unlocked && sessionRef.current && !inspection && !busyRef.current) {
      const generation = epoch.current;
      void request("/vault/live/inspect", sessionRef.current)
        .then(async (fresh) => {
          if (mounted.current && generation === epoch.current) {
            setInspection(fresh);
            await applyVaultMapping(generation, sessionRef.current!);
          }
        })
        .catch(() => {});
    }
  }, [unlocked, inspection, request, applyVaultMapping]);

  useEffect(() => {
    if (!command) return;
    if (sessionRef.current) {
      if (command.url && command.url !== url)
        setNotice(
          "A form is already open. Finish reviewing it or close its browser before opening a different website."
        );
      return;
    }
    setUrl(command.url);
    if (!command.url) {
      setNotice(
        "Which website should I use? Paste its public HTTPS form address in the conversation, or enter it below."
      );
      return;
    }
    if (!unlocked || halted || pending || busy || openedCommands.current.has(command.request_id))
      return;
    openedCommands.current.add(command.request_id);
    void run((generation) =>
      preview("/vault/live/open", { url: command.url, lease_id: leaseId }, generation)
    );
  }, [command, unlocked, halted, leaseId, pending, busy, session]);

  const inspect = () =>
    run(async (generation) => {
      if (!sessionRef.current) return;
      const data = await request("/vault/live/inspect", sessionRef.current);
      if (generation === epoch.current && mounted.current) {
        if (typeof data?.expires_in === "number") onKeepalive?.(data.expires_in);
        setInspection(data);
        if (Array.isArray(data?.field_trace)) setFieldTrace(data.field_trace);
        if (typeof data?.blocker_code === "string") {
          setBlocker({ code: data.blocker_code, message: String(data.blocker_message || "") });
        }
        setMappings({});
        setResults([]);
        setSelectedAction("");
        setNotice(
          "I inspected the actual website. Required or missing fields are listed below. Supply only documents relevant to them, then review extracted values."
        );
        await applyVaultMapping(generation, sessionRef.current, { autoPrepare: false });
      }
    });

  const togglePause = () =>
    run(async (generation) => {
      if (!sessionRef.current) return;
      const next = await request(
        dashboard?.paused ? "/vault/live/resume" : "/vault/live/pause",
        sessionRef.current
      );
      if (mounted.current && generation === epoch.current) {
        setDashboard(next);
        setNotice(
          next.paused
            ? "Form filling paused. Your owned browser stays protected for inspection."
            : "Form filling resumed."
        );
      }
    });

  const upload = (file: File) =>
    run(async (generation) => {
      if (file.size > 10 * 1024 * 1024) {
        setError("Choose a document up to 10 MiB.");
        return;
      }
      const bytes = new Uint8Array(await file.arrayBuffer());
      let binary = "";
      for (let offset = 0; offset < bytes.length; offset += 8192)
        binary += String.fromCharCode(...bytes.subarray(offset, offset + 8192));
      const draft = await request("/vault/live/documents/stage", {
        name: file.name,
        bytes: btoa(binary),
      });
      bytes.fill(0);
      binary = "";
      await preview("/vault/live/documents/commit", draft, generation);
    });

  const extract = (doc: Doc) =>
    run(async (generation) => {
      const data = await request("/vault/live/documents/extract", { document_id: doc.document_id });
      if (mounted.current && generation === epoch.current) {
        setDocs((previous) =>
          previous.map((old) => (old.document_id === doc.document_id ? data : old))
        );
        setNotice(
          data.available
            ? "Document read locally. Review exact spelling, dates and identifiers. Conflicting candidates are flagged below; none is chosen automatically."
            : data.reason
        );
      }
    });

  const saveMissingToVault = (fieldKey: string, value: string, label: string) =>
    run(async (generation) => {
      if (!fieldKey || !value.trim())
        throw new Error("Enter a value before saving to Personal Vault.");
      const staged = await request("/vault/profile/stage", {
        fields: JSON.stringify([
          {
            field_key: fieldKey,
            value: value.trim(),
            source: "form_missing_intake",
            verification_status: "verified",
          },
        ]),
      });
      await preview(
        "/vault/profile/commit",
        { draft_id: staged.draft_id, draft_hash: staged.draft_hash, lease_id: staged.lease_id },
        generation
      );
      setNotice(`Prepared to save '${label}' to your Personal Vault permanently.`);
    });

  const prepare = (mode: string) =>
    run(async (generation) => {
      if (!sessionRef.current) return;
      const list =
        mode === "fill" || mode === "next"
          ? Object.values(mappings).map((m) => ({
              field_id: m.field_id,
              value: m.value,
              ...(m.document_id ? { document_id: m.document_id } : {}),
              ...(m.source_quote ? { source_quote: m.source_quote } : {}),
              ...(m.vault_field_key ? { vault_field_key: m.vault_field_key } : {}),
            }))
          : [];
      if ((mode === "fill" || mode === "next") && list.length > 0) {
        try {
          const valCheck = await request("/vault/live/validate", {
            ...sessionRef.current,
            mappings: JSON.stringify(list),
          });
          if (
            mounted.current &&
            generation === epoch.current &&
            valCheck &&
            Array.isArray(valCheck.errors)
          ) {
            setValidation({
              valid: Boolean(valCheck.valid),
              errors: valCheck.errors,
              warnings: Array.isArray(valCheck.warnings) ? valCheck.warnings : [],
              consequential: Boolean(valCheck.consequential),
            });
          }
        } catch {
          // Non-fatal in mocked unit suites
        }
      }
      const plan = await request("/vault/live/prepare", {
        ...sessionRef.current,
        mode,
        action_id: selectedAction,
        mappings: JSON.stringify(list),
        ...(mode === "submit" && guardianConfirmed ? { guardian_confirmed: "true" } : {}),
      });
      if (typeof plan?.expires_in === "number") onKeepalive?.(plan.expires_in);
      await preview(
        "/vault/live/execute",
        {
          ...sessionRef.current,
          plan_id: String(plan.plan_id),
          plan_hash: String(plan.plan_hash),
          lease_id: String(plan.lease_id),
        },
        generation
      );
    });

  const decide = (approve: boolean) =>
    run(async (generation) => {
      if (!pending) return;
      const chosen = pending;
      await request(`/approvals/${chosen.approval_id}/decision`, {
        decision: approve ? "approve" : "deny",
      });
      setPending(null);
      if (!approve || generation !== epoch.current) return;
      const result = await request(chosen.path, { ...chosen.body, approval_id: chosen.approval_id });
      if (typeof result?.expires_in === "number") onKeepalive?.(result.expires_in);
      if (chosen.path === "/vault/live/open") {
        const opened = { session_id: result.session_id, session_access: result.session_access };
        if (!mounted.current || generation !== epoch.current) {
          await request("/vault/live/close", opened);
          return;
        }
        sessionRef.current = opened;
        setSession(opened);
        setInspection(result);
        if (Array.isArray(result.field_trace)) setFieldTrace(result.field_trace);
        if (typeof result.blocker_code === "string") {
          setBlocker({ code: result.blocker_code, message: String(result.blocker_message || "") });
        }
        setNotice(
          result.handoff_required && result.blocker_message
            ? result.blocker_message
            : "The actual website is open in the visible JARVIS browser. Mapping Personal Vault fields..."
        );
        await applyVaultMapping(generation, opened, { autoPrepare: true });
      } else if (
        mounted.current &&
        generation === epoch.current &&
        chosen.path === "/vault/live/documents/commit"
      ) {
        const data = await request("/vault/live/documents/extract", {
          document_id: result.document_id,
        });
        if (mounted.current && generation === epoch.current) {
          setDocs((previous) => [...previous, data]);
          setNotice(
            data.available
              ? "Document saved encrypted and read. Review the extracted candidates, resolve disagreements, and select the values for the actual fields."
              : data.reason
          );
          if (sessionRef.current) await applyVaultMapping(generation, sessionRef.current);
        }
      } else if (
        mounted.current &&
        generation === epoch.current &&
        chosen.path === "/vault/profile/commit"
      ) {
        setNotice("Saved new information to your encrypted Personal Vault.");
        if (sessionRef.current) await applyVaultMapping(generation, sessionRef.current);
      } else if (mounted.current && generation === epoch.current) {
        const messages: Record<string, string> = {
          filled_verify_application_state:
            "The form is filled. Review the actual browser before submission.",
          needs_correction: "Some fields need correction. Check the highlighted fields below.",
          conditional_fields_detected:
            "New conditional fields appeared after an input. Review and approve those fields next; completed fields will not be repeated.",
          page_changed: "The website changed pages. I’ll inspect the next step.",
          submission_action_executed_review_site_result:
            "Your approved submission action was activated. Check the website for its actual result.",
          no_page_transition_detected:
            "No page transition was detected. Review the website before another action.",
          interrupted_no_automatic_retry:
            "This step stopped. Review the actual website; completed actions will not be repeated automatically.",
        };
        setResults(result.fields || []);
        if (Array.isArray(result.field_trace)) setFieldTrace(result.field_trace);
        if (result.status === "filled_verify_application_state") {
          setBlocker({ code: "", message: "" });
        }
        setNotice(result.message || messages[result.status] || "Review the actual website before continuing.");

        const verifiedIds = new Set<string>(
          (result.fields || []).filter((f: any) => f.verified).map((f: any) => String(f.field_id))
        );
        setFilledSummary((prev) => {
          const next = { ...prev };
          for (const fid of verifiedIds) {
            const fMeta = inspection?.fields.find((item) => item.field_id === fid);
            const m = mappings[fid];
            if (fMeta) {
              next[fid] = {
                label: fMeta.label,
                source: m?.vault_field_key
                  ? "Personal Vault"
                  : m?.document_id
                  ? "Vault Document"
                  : "Reviewed Entry",
                mode: m?.confirmed_manual ? "manual" : "auto",
              };
            }
          }
          return next;
        });

        if (
          result.status === "filled_verify_application_state" ||
          result.status === "needs_correction" ||
          result.status === "conditional_fields_detected"
        ) {
          const invalid = new Set(
            (result.fields || [])
              .filter((field: any) => !field.valid || field.ariaInvalid || !field.verified)
              .map((field: any) => field.field_id)
          );
          setMappings((previous) =>
            Object.fromEntries(
              Object.entries(previous).filter(
                ([id]) =>
                  invalid.has(id) ||
                  (result.status === "conditional_fields_detected" && !verifiedIds.has(id))
              )
            )
          );
          if (sessionRef.current) {
            const fresh = await request("/vault/live/inspect", sessionRef.current);
            if (mounted.current && generation === epoch.current) {
              setInspection(fresh);
              await applyVaultMapping(generation, sessionRef.current, {
                autoPrepare: result.status === "conditional_fields_detected",
                preserveTrace: result.status === "filled_verify_application_state",
              });
            }
          }
        }
        if (result.status === "page_changed" && sessionRef.current) {
          const fresh = await request("/vault/live/inspect", sessionRef.current);
          if (mounted.current && generation === epoch.current) {
            setInspection(fresh);
            setMappings({});
            setFilledSummary({});
            setSelectedAction("");
            await applyVaultMapping(generation, sessionRef.current, { autoPrepare: true });
          }
        }
      }
    });

  const candidates = (field: Field) =>
    docs.flatMap((doc) =>
      (doc.candidates || [])
        .filter((candidate) => semantic(candidate.label) === semantic(field.label))
        .map((candidate) => ({ ...candidate, document_id: doc.document_id, name: doc.name }))
    );

  useEffect(() => {
    if (!command || !inspection || !unlocked) return;
    const additions: Record<string, Mapping> = {};
    const conflicts = new Set<string>();
    for (const field of inspection.fields) {
      if (field.blocked_reason || field.declaration || ["file", "checkbox", "radio"].includes(field.type))
        continue;
      const choices = candidates(field);
      const values = new Set(choices.map((choice) => choice.value));
      if (values.size > 1) {
        conflicts.add(field.field_id);
        continue;
      }
      if (values.size !== 1 || (field.has_value && field.type !== "select")) continue;
      const choice = choices[0];
      const key = `${sessionRef.current?.session_id}/${inspection.schema_hash}/${field.field_id}/${choice.document_id}`;
      if (proposed.current.has(key)) continue;
      let value = choice.value;
      if (field.type === "select") {
        const options = field.options.filter(
          (option) =>
            !option.disabled &&
            (option.value === value || option.label.toLowerCase() === value.toLowerCase())
        );
        if (options.length !== 1) continue;
        value = options[0].value;
      }
      if (field.type === "date" && !/^\d{4}-\d{2}-\d{2}$/.test(value)) continue;
      proposed.current.add(key);
      additions[field.field_id] = {
        field_id: field.field_id,
        value,
        document_id: choice.document_id,
        source_quote: choice.value,
      };
    }
    setMappings((previous) => {
      const next = { ...previous };
      for (const field of conflicts) if (next[field]?.document_id) delete next[field];
      for (const [id, mapping] of Object.entries(additions)) if (!next[id]) next[id] = mapping;
      return next;
    });
  }, [docs, inspection, command, unlocked]);

  const missing = inspection?.fields.filter(
    (field) =>
      field.required &&
      !field.blocked_reason &&
      !field.has_value &&
      !(
        mappings[field.field_id]?.document_id ||
        mappings[field.field_id]?.value ||
        mappings[field.field_id]?.vault_field_key
      )
  );
  const disabled = busy || !!pending || !unlocked || halted || Boolean(dashboard?.paused);

  const activeFieldsCount = inspection
    ? inspection.fields.filter((f) => !f.blocked_reason).length
    : 0;
  const computedAutoCount = dashboard?.auto_completed ?? Object.keys(mappings).length;
  const computedAwaitConf =
    dashboard?.awaiting_confirmation ??
    Object.values(vaultProposals).filter((p) => p.status === "needs_confirmation").length;
  const computedMissingCount = dashboard?.missing_count ?? (missing?.length || 0);
  const fileFields = inspection?.fields.filter((f) => f.type === "file" && !f.blocked_reason) || [];
  const uploadedFilesCount = fileFields.filter(
    (f) => f.has_value || Boolean(mappings[f.field_id]?.document_id)
  ).length;
  const progressPct =
    dashboard?.progress_percent ??
    (activeFieldsCount
      ? Math.min(
          100,
          Math.round(
            ((Object.keys(mappings).length + Object.keys(filledSummary).length) / activeFieldsCount) *
              100
          )
        )
      : 0);

  return (
    <Card as="section" aria-label="Live form assistant" className="space-y-4">
      <div className="space-y-1">
        <h3 className="text-base font-semibold text-text">
          {command ? "Your website and required information" : "Fill a real website form"}
        </h3>
        <p className="text-xs text-text-2">{notice}</p>
      </div>

      {error && (
        <Banner tone="danger" role="alert">
          {error}
        </Banner>
      )}

      <div className="space-y-3">
        <Input
          label="Real form URL"
          aria-label="Real form URL"
          type="url"
          value={url}
          disabled={busy || !!pending || !unlocked || halted || !!session}
          onChange={(event) => setUrl(event.target.value)}
          placeholder="https://…"
        />

        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant="primary"
            disabled={busy || !!pending || !unlocked || halted || !!session || !url}
            onClick={() =>
              void run((generation) => preview("/vault/live/open", { url, lease_id: leaseId }, generation))
            }
          >
            Open real website
          </Button>
          <Button
            type="button"
            variant="secondary"
            disabled={disabled || !session}
            onClick={inspect}
          >
            Inspect live form again
          </Button>
          <Button
            type="button"
            variant="secondary"
            disabled={!session}
            onClick={() =>
              void close().catch(() =>
                setError("Browser closure unconfirmed; private shield retained.")
              )
            }
          >
            Close real browser
          </Button>
        </div>
      </div>

      {!unlocked && !session && (
        <Banner tone="warning" role="alert">
          Vault locked: unlock your Personal Vault above before JARVIS can open or fill this website.
        </Banner>
      )}

      {!unlocked && session && (
        <Banner tone="warning" role="alert">
          The vault is locked; the real browser remains shielded for your review. Unlock again to
          continue, or close the browser. Closing this workspace closes its owned browser.
        </Banner>
      )}

      {blocker.message && blocker.code !== "none" && (!pending || blocker.code === "approval_pending") && (
        <Banner tone="warning" role="alert">
          {blocker.message}
        </Banner>
      )}

      {pending && (
        <div
          role="dialog"
          aria-label="Approve real form action"
          className="rounded-[18px] border border-warning/50 bg-warning-soft p-4 space-y-2.5 text-xs"
        >
          <p className="text-sm font-semibold text-text">{pending.description}</p>
          <p className="text-text-2">
            Website: {url} · Action:{" "}
            {pending.action_label ||
              (pending.path.endsWith("/open")
                ? "Open website"
                : pending.path.endsWith("/commit")
                ? "Save selected data securely"
                : "Fill approved fields")}
          </p>
          {pending.private_preview?.map((field, index) => (
            <p key={index} className="break-all text-text font-mono">
              {field.label}:{" "}
              {typeof field.value === "object" ? JSON.stringify(field.value) : String(field.value)}
              {field.document_id ? ` · selected encrypted document ${field.document_id}` : ""}
              {field.file_hash ? ` · file SHA-256 ${field.file_hash}` : ""}
              {field.declaration ? " · Declaration / consent" : ""}
            </p>
          ))}
          <div className="flex flex-wrap gap-2 pt-1">
            <Button
              type="button"
              variant="primary"
              disabled={busy || halted}
              onClick={() => void decide(true)}
            >
              Approve this real form action
            </Button>
            <Button
              type="button"
              variant="secondary"
              disabled={busy}
              onClick={() => void decide(false)}
            >
              Deny real form action
            </Button>
          </div>
        </div>
      )}

      {inspection && (
        <div className="space-y-4">
          {/* Progress Summary */}
          <div
            aria-label="Form filling progress summary"
            className="rounded-[16px] bg-surface-1 border border-line p-4 space-y-3 text-xs"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="font-semibold text-sm text-text">
                  Application:{" "}
                  {dashboard?.application_name ||
                    inspection.heading ||
                    inspection.page_title ||
                    "Live form"}
                </p>
                <p className="text-text-3">
                  Step: {dashboard?.workflow_step || "ready"}{" "}
                  {inspection.step_indicator ? `· ${inspection.step_indicator}` : ""} · Overall
                  progress: {progressPct}%
                </p>
              </div>
              <div className="flex flex-wrap gap-1.5">
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  disabled={busy || !!pending || !unlocked || halted || !session}
                  onClick={togglePause}
                >
                  {dashboard?.paused ? "Resume" : "Pause"}
                </Button>
                <Button
                  type="button"
                  variant="danger"
                  size="sm"
                  disabled={!session}
                  onClick={() =>
                    void close().catch(() =>
                      setError("Browser closure unconfirmed; private shield retained.")
                    )
                  }
                >
                  Stop
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => setShowReview((prev) => !prev)}
                >
                  {showReview ? "Hide review" : "Review"}
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => setEditingEnabled((prev) => !prev)}
                >
                  {editingEnabled ? "Lock edits" : "Edit"}
                </Button>
              </div>
            </div>

            <div className="w-full bg-surface-3 border border-line h-2.5 rounded-full overflow-hidden">
              <div
                className="bg-accent h-full transition-all"
                style={{ width: `${progressPct}%` }}
              />
            </div>

            <div className="grid grid-cols-2 md:grid-cols-3 gap-2 text-text-2">
              <span>Fields detected: {activeFieldsCount}</span>
              <span>Automatically completed: {computedAutoCount}</span>
              <span>Awaiting confirmation: {computedAwaitConf}</span>
              <span>Missing information: {computedMissingCount}</span>
              <span>
                Documents uploaded: {uploadedFilesCount}/{fileFields.length}
              </span>
              <span>
                Validation errors:{" "}
                {validation?.errors?.length ||
                  results.filter((r) => !r.valid || r.ariaInvalid).length}
              </span>
            </div>
          </div>

          <Banner tone="neutral" role="status">
            {missing?.length
              ? `I still need: ${missing
                  .map((field) => field.label)
                  .join(", ")}. Enter those details below, or supply a document that contains them.`
              : "Required information is available, or this page has no required native fields. Review the values and any optional fields before approving a batch. Missing facts are never invented."}
          </Banner>

          {fileFields.length > 0 && (
            <p className="text-xs text-text-2">
              Website document fields:{" "}
              {fileFields
                .map((field) => `${field.label}${field.required ? " (required)" : " (optional)"}`)
                .join(", ")}
              . Select only documents relevant to this application.
            </p>
          )}

          <p className="text-xs text-text-3 font-mono break-all">
            Actual page: {inspection.url} · Unapproved network requests blocked:{" "}
            {inspection.blocked_requests}
          </p>

          {inspection.already_submitted_notice && (
            <Banner tone="warning" role="alert">
              Confirmation / submitted notice detected on this page. Duplicate submission is
              blocked.
            </Banner>
          )}
          {inspection.handoff_required && (
            <Banner tone="warning" role="alert">
              {inspection.handoff_reason === "login_required"
                ? "Login required: sign in inside the visible JARVIS browser window. Waiting automatically to inspect and fill once the form loads."
                : "Complete CAPTCHA or OTP yourself in the real browser; JARVIS is waiting to continue."}
            </Banner>
          )}

          {fieldTrace.length > 0 && (
            <section
              aria-label="Per-field execution trace"
              className="rounded-[16px] border border-line bg-surface-1 p-3.5 space-y-2 text-xs"
            >
              <div className="flex items-center justify-between">
                <p className="font-semibold text-text">Per-field trace (masked · no raw PII)</p>
                <span className="text-text-3">{fieldTrace.length} entries</span>
              </div>
              <div className="overflow-x-auto">
                <table aria-label="Per-field trace table" className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-line text-text-3">
                      <th className="py-1.5 pr-3">Label</th>
                      <th className="py-1.5 pr-3">Input type</th>
                      <th className="py-1.5 pr-3">Vault field</th>
                      <th className="py-1.5 pr-3">Action tried</th>
                      <th className="py-1.5 pr-3">Result</th>
                      <th className="py-1.5">Reason</th>
                    </tr>
                  </thead>
                  <tbody>
                    {fieldTrace.map((row) => (
                      <tr key={row.field_id} className="border-b border-line/50 align-top">
                        <td className="py-1.5 pr-3 font-medium text-text">{row.label}</td>
                        <td className="py-1.5 pr-3 font-mono text-text-3">{row.input_type}</td>
                        <td className="py-1.5 pr-3 font-mono text-text-2">{row.mapped_vault_field}</td>
                        <td className="py-1.5 pr-3 font-mono text-text-2">{row.action_tried}</td>
                        <td className="py-1.5 pr-3 font-semibold text-text">{row.result}</td>
                        <td className="py-1.5 text-text-2">{row.reason}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {inspection.fields.some((field) => !field.blocked_reason) && (
            <label className="block space-y-1.5">
              <span className="block text-[13px] font-medium text-text-2">
                Provide a document relevant to these fields, if needed
              </span>
              <input
                aria-label="Provide form document"
                type="file"
                accept=".txt,.pdf,.docx,.png,.jpg,.jpeg"
                disabled={disabled}
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  event.target.value = "";
                  if (file) void upload(file);
                }}
                className="block w-full text-xs text-text-2 file:mr-2.5 file:py-1.5 file:px-3 file:rounded-full file:border file:border-line-strong file:bg-surface-3 file:text-text file:cursor-pointer"
              />
            </label>
          )}

          {docs.map((doc) => (
            <details
              key={doc.document_id}
              className="rounded-[12px] border border-line bg-surface-1 p-3 space-y-2 text-xs"
            >
              <summary className="cursor-pointer font-medium text-text">
                {doc.name}
                {docMetaMap[doc.document_id]?.doc_type
                  ? ` [${docMetaMap[doc.document_id].doc_type}]`
                  : ""}{" "}
                · {doc.available ? "extracted — review required" : "reference / extraction unavailable"}
              </summary>
              <div className="pt-2 space-y-2">
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  disabled={disabled}
                  onClick={() => void extract(doc)}
                >
                  Read selected document again
                </Button>
                {doc.segments?.map((segment, index) => (
                  <p key={index} className="whitespace-pre-wrap text-text-2 font-mono">
                    {segment.location}: {segment.text}
                  </p>
                ))}
              </div>
            </details>
          ))}

          {validation &&
            ((validation.errors?.length ?? 0) > 0 ||
              (validation.warnings?.length ?? 0) > 0) && (
              <Banner tone="warning">
                <div className="space-y-1 text-xs">
                  {(validation.errors || []).map((err, i) => (
                    <p key={i} className="text-danger font-medium">
                      Validation error: {err.message}
                    </p>
                  ))}
                  {(validation.warnings || []).map((w, i) => (
                    <p key={i} className="text-warning">
                      Warning: {w.message}
                    </p>
                  ))}
                </div>
              </Banner>
            )}

          <div className="space-y-3">
            {inspection.fields
              .filter(
                (field) =>
                  !command ||
                  !field.blocked_reason ||
                  field.blocked_reason.startsWith("Protected")
              )
              .map((field) => {
                const choices = candidates(field);
                const conflict = new Set(choices.map((choice) => choice.value)).size > 1;
                const mapping = mappings[field.field_id];
                const proposal = vaultProposals[field.field_id];
                const result = results.find((item) => item.field_id === field.field_id);
                const fieldDisabled = disabled || !editingEnabled;

                return (
                  <div
                    key={field.field_id}
                    className="rounded-[14px] border border-line bg-surface-1 p-3.5 space-y-2.5 text-sm"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="font-semibold text-text">
                        {field.group_label ? `${field.group_label} — ` : ""}
                        {field.label} ·{" "}
                        <span className="text-text-3 font-normal text-xs">{field.type}</span>
                        <span className="text-xs font-normal text-text-2">
                          {field.required ? " · Required — provide a value" : " · Optional"}
                        </span>
                      </p>
                      {proposal && <Chip>{proposal.status}</Chip>}
                    </div>

                    {field.blocked_reason ? (
                      <p className="text-xs text-warning">{field.blocked_reason}</p>
                    ) : (
                      <>
                        {conflict && (
                          <Banner tone="danger" role="alert">
                            Documents disagree for this field. Select the correct source or enter
                            your confirmed correction.
                          </Banner>
                        )}
                        {proposal?.discrepancy && (
                          <Banner tone="warning" role="alert">
                            Source conflict: "{proposal.discrepancy.alternate_value}" (
                            {proposal.discrepancy.alternate_source}) — {proposal.discrepancy.note}
                          </Banner>
                        )}
                        {proposal?.status === "needs_confirmation" && (
                          <div className="rounded-[12px] border border-warning/35 bg-warning-soft p-3 text-xs space-y-2">
                            <p className="text-text">{proposal.reason}</p>
                            {proposal.masked_value && (
                              <p className="text-text-2">
                                {`Vault recorded: ${proposal.masked_value} (${proposal.source})`}
                              </p>
                            )}
                            {!mapping?.confirmed_manual && (
                              <Button
                                type="button"
                                variant="secondary"
                                size="sm"
                                disabled={fieldDisabled}
                                onClick={() => {
                                  if (field.type === "file" && proposal.document_id) {
                                    setMappings((prev) => ({
                                      ...prev,
                                      [field.field_id]: {
                                        field_id: field.field_id,
                                        value: "",
                                        document_id: proposal.document_id,
                                        confirmed_manual: true,
                                      },
                                    }));
                                  } else {
                                    setMappings((prev) => ({
                                      ...prev,
                                      [field.field_id]: {
                                        field_id: field.field_id,
                                        value: proposal.sensitive
                                          ? ""
                                          : proposal.proposed_value ?? "",
                                        vault_field_key: proposal.vault_field_key,
                                        confirmed_manual: true,
                                      },
                                    }));
                                  }
                                }}
                              >
                                Confirm &amp; include {field.label}
                              </Button>
                            )}
                          </div>
                        )}

                        {proposal?.status === "ambiguous" &&
                          proposal.choices &&
                          proposal.choices.length > 0 && (
                            <div className="rounded-[12px] border border-warning/35 bg-warning-soft p-3 text-xs space-y-2">
                              <p className="text-text">{proposal.reason}</p>
                              <div className="flex flex-wrap gap-1.5">
                                {proposal.choices.map((ch, idx) => (
                                  <Button
                                    key={idx}
                                    type="button"
                                    variant="secondary"
                                    size="sm"
                                    disabled={fieldDisabled}
                                    onClick={() => {
                                      if (ch.document_id) {
                                        setMappings((prev) => ({
                                          ...prev,
                                          [field.field_id]: {
                                            field_id: field.field_id,
                                            value: "",
                                            document_id: ch.document_id,
                                            confirmed_manual: true,
                                          },
                                        }));
                                      } else {
                                        setMappings((prev) => ({
                                          ...prev,
                                          [field.field_id]: {
                                            field_id: field.field_id,
                                            value: ch.value ?? "",
                                            vault_field_key: ch.field_key,
                                            confirmed_manual: true,
                                          },
                                        }));
                                      }
                                    }}
                                  >
                                    {ch.label}
                                  </Button>
                                ))}
                              </div>
                            </div>
                          )}

                        {field.declaration && (
                          <p className="text-xs text-text-2">
                            Declaration/consent: choose the exact state yourself; the sending
                            approval includes this declaration.
                          </p>
                        )}

                        {field.type === "file" ? (
                          <Select
                            label={`Upload document for ${field.label}`}
                            ariaLabel={`Upload document for ${field.label}`}
                            disabled={fieldDisabled}
                            value={mapping?.document_id || ""}
                            onChange={(val) =>
                              setMappings((previous) => ({
                                ...previous,
                                [field.field_id]: {
                                  field_id: field.field_id,
                                  value: "",
                                  document_id: val,
                                },
                              }))
                            }
                            options={[
                              { value: "", label: "Leave unchanged" },
                              ...docs.map((doc) => ({ value: doc.document_id, label: doc.name })),
                            ]}
                          />
                        ) : (
                          <>
                            {!!choices.length && (
                              <Select
                                label={`Document source for ${field.label}`}
                                ariaLabel={`Document source for ${field.label}`}
                                disabled={fieldDisabled}
                                value=""
                                onChange={(val) => {
                                  const choice = choices[Number(val)];
                                  if (choice)
                                    setMappings((previous) => ({
                                      ...previous,
                                      [field.field_id]: {
                                        field_id: field.field_id,
                                        value: choice.value,
                                        document_id: choice.document_id,
                                        source_quote: choice.value,
                                      },
                                    }));
                                }}
                                options={[
                                  { value: "", label: "Choose a reviewed extracted value" },
                                  ...choices.map((choice, index) => ({
                                    value: String(index),
                                    label: `${choice.name} · ${choice.value}`,
                                  })),
                                ]}
                              />
                            )}

                            {field.type === "select" ? (
                              <Select
                                label={`Value for ${field.label}`}
                                ariaLabel={`Value for ${field.label}`}
                                disabled={fieldDisabled}
                                value={
                                  Array.isArray(mapping?.value)
                                    ? mapping?.value[0] || ""
                                    : String(mapping?.value || "")
                                }
                                onChange={(val) =>
                                  setMappings((previous) => ({
                                    ...previous,
                                    [field.field_id]: {
                                      field_id: field.field_id,
                                      value: val,
                                      confirmed_manual: true,
                                    },
                                  }))
                                }
                                options={[
                                  { value: "", label: "Leave unchanged" },
                                  ...field.options
                                    .filter((option) => !option.disabled)
                                    .map((option) => ({
                                      value: option.value,
                                      label: option.label,
                                    })),
                                ]}
                              />
                            ) : field.type === "checkbox" || field.type === "radio" ? (
                              <Checkbox
                                ariaLabel={`Value for ${field.label}`}
                                checked={mapping?.value === true}
                                disabled={fieldDisabled}
                                onChange={(checked) =>
                                  setMappings((previous) => ({
                                    ...previous,
                                    [field.field_id]: {
                                      field_id: field.field_id,
                                      value: checked,
                                      confirmed_manual: true,
                                    },
                                  }))
                                }
                                label="Select this exact checked state"
                              />
                            ) : (
                              <Input
                                aria-label={`Value for ${field.label}`}
                                type={
                                  field.type === "date" || field.type === "number"
                                    ? field.type
                                    : "text"
                                }
                                value={
                                  mapping?.vault_field_key &&
                                  proposal?.sensitive &&
                                  mapping.value === ""
                                    ? proposal.masked_value || ""
                                    : String(mapping?.value || "")
                                }
                                disabled={fieldDisabled}
                                maxLength={2048}
                                autoComplete="off"
                                spellCheck={false}
                                onChange={(event) =>
                                  setMappings((previous) => ({
                                    ...previous,
                                    [field.field_id]: {
                                      field_id: field.field_id,
                                      value: event.target.value,
                                      confirmed_manual: true,
                                    },
                                  }))
                                }
                              />
                            )}
                          </>
                        )}

                        <div className="flex flex-wrap gap-2">
                          {mapping && (
                            <Button
                              type="button"
                              variant="ghost"
                              size="sm"
                              disabled={fieldDisabled}
                              onClick={() =>
                                setMappings((previous) => {
                                  const next = { ...previous };
                                  delete next[field.field_id];
                                  return next;
                                })
                              }
                            >
                              Leave {field.label} unchanged
                            </Button>
                          )}
                          {proposal?.status === "missing" &&
                            proposal.vault_field_key &&
                            !proposal.ask_fresh &&
                            typeof mapping?.value === "string" &&
                            mapping.value.trim() && (
                              <Button
                                type="button"
                                variant="secondary"
                                size="sm"
                                disabled={fieldDisabled}
                                onClick={() =>
                                  saveMissingToVault(
                                    proposal.vault_field_key!,
                                    String(mapping.value),
                                    field.label
                                  )
                                }
                              >
                                Save to Personal Vault
                              </Button>
                            )}
                        </div>

                        {result && (
                          <p
                            className={`text-xs ${
                              result.valid && result.verified && !result.ariaInvalid
                                ? "text-success"
                                : "text-danger"
                            }`}
                          >
                            {result.verified ? "DOM read-back verified" : "Not verified"} ·{" "}
                            {result.valid && !result.ariaInvalid
                              ? "Browser validity passed"
                              : `Correct this field: ${result.message || "website validation error"}`}
                          </p>
                        )}
                      </>
                    )}
                  </div>
                );
              })}
          </div>

          {showReview && (
            <section
              aria-label="Final application review summary"
              className="rounded-[14px] border border-line-strong bg-surface-1 p-4 space-y-2 text-xs"
            >
              <h4 className="font-semibold text-sm text-text">Final Application Review Summary</h4>
              <p className="text-text-2">
                Automatically completed / queued:{" "}
                {Object.keys(mappings).length + Object.keys(filledSummary).length}
              </p>
              <p className="text-text-2">
                Verified in DOM this page:{" "}
                {Object.values(filledSummary)
                  .map((s) => s.label)
                  .join(", ") || "None yet"}
              </p>
              <p className="text-text-2">
                Missing / unresolved required:{" "}
                {missing?.map((f) => f.label).join(", ") || "None"}
              </p>
              <p className="text-text-2">
                Uploaded documents:{" "}
                {fileFields
                  .filter((f) => f.has_value)
                  .map((f) => f.label)
                  .join(", ") || "None uploaded yet"}
              </p>
              {validation?.errors && validation.errors.length > 0 && (
                <p className="text-danger">
                  Corrections needed: {validation.errors.map((e) => e.message).join("; ")}
                </p>
              )}
            </section>
          )}

          {dashboard?.consequential && (
            <ConsentCard
              tone="warning"
              ariaLabel="Parent or guardian reviewed and approved final submission"
              checked={guardianConfirmed}
              disabled={disabled}
              onChange={setGuardianConfirmed}
              label="Consequential application: parent/guardian review and approval confirmed for final submission."
            />
          )}

          {/* Sticky Final Review & Batch Controls */}
          <div className="sticky bottom-0 z-10 rounded-[16px] bg-surface-1 border border-line-strong p-3.5 space-y-3">
            <div className="flex flex-wrap items-end gap-3">
              <Button
                type="button"
                variant="primary"
                disabled={disabled || !Object.keys(mappings).length}
                onClick={() => void prepare("fill")}
              >
                Fill actual website · approve exact data batch
              </Button>
              <div className="flex-1 min-w-[220px]">
                <Select
                  label="Actual page action"
                  ariaLabel="Actual page action"
                  value={selectedAction}
                  disabled={disabled}
                  onChange={setSelectedAction}
                  options={[
                    { value: "", label: "Choose an actual visible action" },
                    ...inspection.actions.map((action) => ({
                      value: action.action_id,
                      label: action.label || "Unlabelled action — inspect manually",
                    })),
                  ]}
                />
              </div>
            </div>

            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={disabled || !selectedAction}
                onClick={() => void prepare("next")}
              >
                Fill and continue to selected page
              </Button>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={disabled || !session}
                onClick={() => void prepare("back")}
              >
                Return to previous page
              </Button>
              <Button
                type="button"
                variant="primary"
                size="sm"
                disabled={
                  disabled ||
                  !selectedAction ||
                  Boolean(dashboard?.consequential && !guardianConfirmed)
                }
                onClick={() => void prepare("submit")}
              >
                Final submission · separate exact approval
              </Button>
            </div>
            <p className="text-xs text-text-3 leading-relaxed">
              Next may transmit this batch to the authorized origin. Final submission requires a
              separate action after reviewing the actual website. No field match, validation or
              server acceptance is invented.
            </p>
          </div>
        </div>
      )}
    </Card>
  );
}
