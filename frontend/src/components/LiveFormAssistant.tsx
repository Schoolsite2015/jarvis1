import { useCallback, useEffect, useRef, useState } from "react";

type Field = { field_id: string; label: string; type: string; required: boolean; blocked_reason: string; declaration: boolean; options: { value: string; label: string; disabled: boolean }[] };
type Inspection = { url: string; fields: Field[]; actions: { action_id: string; label: string; href: string }[]; handoff_required: boolean; blocked_requests: number };
type Doc = { document_id: string; name: string; candidates?: { label: string; value: string; location: string }[]; segments?: { text: string; location: string }[]; available?: boolean; reason?: string };
type Mapping = { field_id: string; value: string | boolean; document_id?: string; source_quote?: string };
type Session = { session_id: string; session_access: string };
type Pending = { path: string; body: Record<string, string>; approval_id: string; description: string; private_preview?: { label: string; value: unknown; declaration: boolean; document_id: string; file_hash?: string }[]; action_label?: string };
const semantic = (text: string) => {
  const key = text.toLowerCase().replace(/[^a-z0-9]/g, "");
  const aliases: Record<string, string> = { fullname: "name", applicantname: "name", studentname: "name", dateofbirth: "dob", birthdate: "dob", mobileno: "phone", mobilenumber: "phone", phonenumber: "phone", emailaddress: "email", rollno: "rollnumber", fathername: "fathersname", mothername: "mothersname" };
  return aliases[key] || key;
};

export function LiveFormAssistant({ request, unlocked, leaseId, halted }: { request: (path: string, body?: Record<string, string>) => Promise<any>; unlocked: boolean; leaseId: string; halted: boolean }) {
  const [url, setUrl] = useState("");
  const [session, setSession] = useState<Session | null>(null);
  const sessionRef = useRef<Session | null>(null);
  const [inspection, setInspection] = useState<Inspection | null>(null);
  const [docs, setDocs] = useState<Doc[]>([]);
  const [mappings, setMappings] = useState<Record<string, Mapping>>({});
  const [selectedAction, setSelectedAction] = useState("");
  const [pending, setPending] = useState<Pending | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("Provide the real form URL. I’ll inspect its fields before asking for relevant documents or missing information.");
  const [results, setResults] = useState<any[]>([]);
  const mounted = useRef(true);
  const epoch = useRef(0);
  const busyRef = useRef(false);

  const clearData = () => { epoch.current++; setDocs([]); setMappings({}); setPending(null); setInspection(null); setResults([]); };
  const close = useCallback(async () => {
    const known = sessionRef.current;
    if (!known) return;
    const result = await request("/vault/live/close", known);
    if (!result.closed) throw new Error("Browser closure unconfirmed. Close its window manually; the private capture shield remains active.");
    sessionRef.current = null;
    if (mounted.current) { setSession(null); clearData(); setNotice("Owned real browser closed. Private document files remain encrypted in the vault."); }
  }, [request]);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; epoch.current++; void close().catch(() => {}); }; }, [close]);
  useEffect(() => { if (!unlocked) clearData(); }, [unlocked]);
  useEffect(() => {
    if (!unlocked) return;
    const generation = epoch.current;
    void request("/vault/live/documents/list", {}).then(data => { if (mounted.current && generation === epoch.current) setDocs(data.documents); }).catch(() => {});
  }, [unlocked, request]);
  useEffect(() => { if (halted) { clearData(); void close().catch(() => {}); } }, [halted, close]);
  useEffect(() => {
    const requested = (event: Event) => { const detail = (event as CustomEvent).detail; if (typeof detail?.url === "string") setUrl(detail.url); };
    window.addEventListener("jarvis-live-form-request", requested);
    const initial = (window as any).__jarvisLiveFormUrl;
    if (typeof initial === "string") { setUrl(initial); delete (window as any).__jarvisLiveFormUrl; }
    return () => window.removeEventListener("jarvis-live-form-request", requested);
  }, []);

  const run = async (action: (generation: number) => Promise<void>) => {
    if (busyRef.current) return;
    busyRef.current = true; setBusy(true); setError("");
    const generation = epoch.current;
    try { await action(generation); } catch { if (mounted.current && epoch.current === generation) setError("This step is unavailable, changed or expired. Inspect the real browser, unlock again if needed, and review before another attempt."); }
    finally { busyRef.current = false; if (mounted.current) setBusy(false); }
  };
  const preview = async (path: string, body: Record<string, string>, generation: number) => {
    const data = await request(path, body);
    if (!mounted.current || generation !== epoch.current) return;
    if (!data.requires_confirmation) throw Error();
    setPending({ path, body, approval_id: data.approval_id, description: data.preview.description, private_preview: data.private_preview, action_label: data.action_label });
  };
  const inspect = () => run(async generation => {
    if (!sessionRef.current) return;
    const data = await request("/vault/live/inspect", sessionRef.current);
    if (generation === epoch.current && mounted.current) { setInspection(data); setMappings({}); setResults([]); setSelectedAction(""); setNotice("I inspected the actual website. Required or missing fields are listed below. Supply only documents relevant to them, then review extracted values."); }
  });
  const upload = (file: File) => run(async generation => {
    if (file.size > 10 * 1024 * 1024) { setError("Choose a document up to 10 MiB."); return; }
    const bytes = new Uint8Array(await file.arrayBuffer());
    let binary = "";
    for (let offset = 0; offset < bytes.length; offset += 8192) binary += String.fromCharCode(...bytes.subarray(offset, offset + 8192));
    const draft = await request("/vault/live/documents/stage", { name: file.name, bytes: btoa(binary) });
    bytes.fill(0); binary = "";
    await preview("/vault/live/documents/commit", draft, generation);
  });
  const extract = (doc: Doc) => run(async generation => {
    const data = await request("/vault/live/documents/extract", { document_id: doc.document_id });
    if (mounted.current && generation === epoch.current) {
      setDocs(previous => previous.map(old => old.document_id === doc.document_id ? data : old));
      setNotice(data.available ? "Document read locally. Review exact spelling, dates and identifiers. Conflicting candidates are flagged below; none is chosen automatically." : data.reason);
    }
  });
  const prepare = (mode: string) => run(async generation => {
    if (!sessionRef.current) return;
    const plan = await request("/vault/live/prepare", { ...sessionRef.current, mode, action_id: selectedAction, mappings: JSON.stringify(mode === "fill" || mode === "next" ? Object.values(mappings) : []) });
    await preview("/vault/live/execute", { ...sessionRef.current, ...plan }, generation);
  });
  const decide = (approve: boolean) => run(async generation => {
    if (!pending) return;
    const chosen = pending;
    await request(`/approvals/${chosen.approval_id}/decision`, { decision: approve ? "approve" : "deny" });
    setPending(null);
    if (!approve || generation !== epoch.current) return;
    const result = await request(chosen.path, { ...chosen.body, approval_id: chosen.approval_id });
    if (chosen.path === "/vault/live/open") {
      const opened = { session_id: result.session_id, session_access: result.session_access };
      if (!mounted.current || generation !== epoch.current) { await request("/vault/live/close", opened); return; }
      sessionRef.current = opened; setSession(opened); setInspection(result); setNotice("The actual website is open in the visible JARVIS browser. I need values or documents only for the fields shown below.");
    } else if (mounted.current && generation === epoch.current && chosen.path === "/vault/live/documents/commit") {
      const data = await request("/vault/live/documents/extract", { document_id: result.document_id });
      if (mounted.current && generation === epoch.current) { setDocs(previous => [...previous, data]); setNotice(data.available ? "Document saved encrypted and read. Review the extracted candidates, resolve disagreements, and select the values for the actual fields." : data.reason); }
    } else if (mounted.current && generation === epoch.current) {
      setResults(result.fields || []); setNotice(`${result.status}: ${result.message}`);
      if (result.status === "filled_verify_application_state" || result.status === "needs_correction") {
        const invalid = new Set((result.fields || []).filter((field: any) => !field.valid || field.ariaInvalid || !field.verified).map((field: any) => field.field_id));
        setMappings(previous => Object.fromEntries(Object.entries(previous).filter(([id]) => invalid.has(id))));
      }
      if (result.status === "page_changed" && sessionRef.current) {
        const fresh = await request("/vault/live/inspect", sessionRef.current);
        if (mounted.current && generation === epoch.current) { setInspection(fresh); setMappings({}); setSelectedAction(""); }
      }
    }
  });
  const candidates = (field: Field) => docs.flatMap(doc => (doc.candidates || []).filter(candidate => semantic(candidate.label) === semantic(field.label)).map(candidate => ({ ...candidate, document_id: doc.document_id, name: doc.name })));
  const disabled = busy || !!pending || !unlocked || halted;
  const input = "block w-full rounded border border-white/25 bg-black p-2";

  return <section aria-label="Live form assistant" className="space-y-4 rounded border border-amber-300/30 p-4 [&_button]:border [&_button]:border-amber-300/40 [&_button]:rounded [&_button]:p-2 [&_button:disabled]:opacity-40">
    <h3 className="text-lg text-amber-200">Fill a real website form</h3>
    <p>{notice}</p>{error && <p role="alert" className="text-red-300">{error}</p>}
    <label>Real form URL<input aria-label="Real form URL" type="url" value={url} disabled={disabled || !!session} onChange={event => setUrl(event.target.value)} placeholder="https://…" className={input} /></label>
    <button disabled={disabled || !!session || !url} onClick={() => void run(generation => preview("/vault/live/open", { url, lease_id: leaseId }, generation))}>Open real website</button>{" "}
    <button disabled={disabled || !session} onClick={inspect}>Inspect live form again</button>{" "}
    <button disabled={!session} onClick={() => void close().catch(() => setError("Browser closure unconfirmed; private shield retained."))}>Close real browser</button>
    {!unlocked && session && <p>The vault is locked; the real browser remains shielded for your review. Unlock again to continue, or close the browser. Closing this workspace closes its owned browser.</p>}
    {inspection && <>
      <p>Actual page: {inspection.url} · Unapproved network requests blocked: {inspection.blocked_requests}</p>
      {inspection.handoff_required && <p role="alert">Complete CAPTCHA or OTP yourself in the real browser, then inspect again.</p>}
      {inspection.fields.some(field => !field.blocked_reason) && <label>Provide a document relevant to these fields, if needed<input aria-label="Provide form document" type="file" accept=".txt,.pdf,.docx,.png,.jpg,.jpeg" disabled={disabled} onChange={event => { const file = event.target.files?.[0]; event.target.value = ""; if (file) void upload(file); }} className={input} /></label>}
      {docs.map(doc => <details key={doc.document_id} className="border border-white/20 p-2"><summary>{doc.name} · {doc.available ? "extracted — review required" : "reference / extraction unavailable"}</summary>
        <button disabled={disabled} onClick={() => void extract(doc)}>Read selected document again</button>
        {doc.segments?.map((segment, index) => <p key={index} className="whitespace-pre-wrap">{segment.location}: {segment.text}</p>)}
      </details>)}
      {inspection.fields.map(field => {
        const choices = candidates(field);
        const conflict = new Set(choices.map(choice => choice.value)).size > 1;
        const mapping = mappings[field.field_id];
        const result = results.find(item => item.field_id === field.field_id);
        return <div key={field.field_id} className="border border-white/20 p-3 space-y-2">
          <p>{field.label} · {field.type}{field.required ? " · Required — provide a value" : " · Optional"}</p>
          {field.blocked_reason ? <p>{field.blocked_reason}</p> : <>
            {conflict && <p role="alert">Documents disagree for this field. Select the correct source or enter your confirmed correction.</p>}
            {field.declaration && <p>Declaration/consent: choose the exact state yourself; the sending approval includes this declaration.</p>}
            {field.type === "file" ? <label>Upload document for {field.label}<select aria-label={`Upload document for ${field.label}`} className={input} disabled={disabled} value={mapping?.document_id || ""} onChange={event => setMappings(previous => ({ ...previous, [field.field_id]: { field_id: field.field_id, value: "", document_id: event.target.value } }))}><option value="">Leave unchanged</option>{docs.map(doc => <option key={doc.document_id} value={doc.document_id}>{doc.name}</option>)}</select></label> : <>
              {!!choices.length && <label>Document source for {field.label}<select aria-label={`Document source for ${field.label}`} className={input} disabled={disabled} value="" onChange={event => {
                const choice = choices[Number(event.target.value)]; if (choice) setMappings(previous => ({ ...previous, [field.field_id]: { field_id: field.field_id, value: choice.value, document_id: choice.document_id, source_quote: choice.value } }));
              }}><option value="">Choose a reviewed extracted value</option>{choices.map((choice, index) => <option key={index} value={index}>{choice.name} · {choice.value}</option>)}</select></label>}
              {field.type === "select" ? <select aria-label={`Value for ${field.label}`} disabled={disabled} className={input} value={String(mapping?.value || "")} onChange={event => setMappings(previous => ({ ...previous, [field.field_id]: { field_id: field.field_id, value: event.target.value } }))}><option value="">Leave unchanged</option>{field.options.filter(option => !option.disabled).map((option, index) => <option key={index} value={option.value}>{option.label}</option>)}</select>
                : field.type === "checkbox" || field.type === "radio" ? <label><input aria-label={`Value for ${field.label}`} type="checkbox" checked={mapping?.value === true} disabled={disabled} onChange={event => setMappings(previous => ({ ...previous, [field.field_id]: { field_id: field.field_id, value: event.target.checked } }))} /> Select this exact checked state</label>
                : <input aria-label={`Value for ${field.label}`} type={field.type === "date" || field.type === "number" ? field.type : "text"} value={String(mapping?.value || "")} disabled={disabled} maxLength={2048} autoComplete="off" spellCheck={false} className={input} onChange={event => setMappings(previous => ({ ...previous, [field.field_id]: { field_id: field.field_id, value: event.target.value } }))} />}
            </>}
            {mapping && <button disabled={disabled} onClick={() => setMappings(previous => { const next = { ...previous }; delete next[field.field_id]; return next; })}>Leave {field.label} unchanged</button>}
            {result && <p className={result.valid && result.verified && !result.ariaInvalid ? "text-green-300" : "text-red-300"}>{result.verified ? "DOM read-back verified" : "Not verified"} · {result.valid && !result.ariaInvalid ? "Browser validity passed" : `Correct this field: ${result.message || "website validation error"}`}</p>}
          </>}
        </div>;
      })}
      <button disabled={disabled || !Object.keys(mappings).length} onClick={() => void prepare("fill")}>Fill actual website · approve exact data batch</button>
      <label>Actual page action<select aria-label="Actual page action" className={input} value={selectedAction} disabled={disabled} onChange={event => setSelectedAction(event.target.value)}><option value="">Choose an actual visible action</option>{inspection.actions.map(action => <option key={action.action_id} value={action.action_id}>{action.label || "Unlabelled action — inspect manually"}</option>)}</select></label>
      <button disabled={disabled || !selectedAction} onClick={() => void prepare("next")}>Fill and continue to selected page</button>{" "}
      <button disabled={disabled || !session} onClick={() => void prepare("back")}>Return to previous page</button>{" "}
      <button disabled={disabled || !selectedAction} onClick={() => void prepare("submit")}>Final submission · separate exact approval</button>
      <p>Next may transmit this batch to the authorized origin. Final submission requires a separate action after reviewing the actual website. No field match, validation or server acceptance is invented.</p>
    </>}
    {pending && <div role="dialog" aria-label="Approve real form action" className="border border-amber-300 p-3 space-y-2">
      <p>{pending.description}</p><p>Website: {url} · Action: {pending.action_label || pending.path}</p>
      {pending.private_preview?.map((field, index) => <p key={index} className="break-all">{field.label}: {typeof field.value === "object" ? JSON.stringify(field.value) : String(field.value)}{field.document_id ? ` · selected encrypted document ${field.document_id}` : ""}{field.file_hash ? ` · file SHA-256 ${field.file_hash}` : ""}{field.declaration ? " · DECLARATION / CONSENT" : ""}</p>)}
      <button disabled={busy || halted} onClick={() => void decide(true)}>Approve this real form action</button>{" "}<button disabled={busy} onClick={() => void decide(false)}>Deny real form action</button>
    </div>}
  </section>;
}
