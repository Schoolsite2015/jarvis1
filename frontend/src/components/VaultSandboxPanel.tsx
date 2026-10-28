import { useEffect, useLayoutEffect, useRef, useState } from "react";

export type PrivateField = { slot: string; value: string };
type Source = { id: string; record_hash: string; label: string; kind: string; lifecycle?: { state_hash: string; archived: boolean } };
export type PrivateMapping = { slot: string; entry_id: string; record_hash: string; lifecycle_hash: string };
const slots = ["identity", "contact", "note"];
// Fixed owned markup only. No source HTML, URL, script, form action or interpolation.
const markup = `<!doctype html><html><head><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'; connect-src 'none'"><meta name="referrer" content="no-referrer"><style>body{background:#111;color:#fff;font:14px system-ui;padding:12px}label{display:block;margin:12px}input{display:block;width:90%;background:#222;color:#fff;padding:8px;border:1px solid #aaa}</style></head><body><p>Private local rehearsal · clears after 10 seconds</p><label>Identity<input id="identity" type="text" readonly autocomplete="off"></label><label>Contact<input id="contact" type="text" readonly autocomplete="off"></label><label>Note<input id="note" type="text" readonly autocomplete="off"></label></body></html>`;

export function PrivateSandbox({ fields, onClear }: { fields: PrivateField[]; onClear: () => void }) {
  const frame = useRef<HTMLIFrameElement>(null);
  const privateDocument = useRef<Document | null>(null);
  const written = useRef(false);
  const [result, setResult] = useState("Waiting for private local document");
  const clearDom = () => {
    (privateDocument.current || frame.current?.contentDocument)?.querySelectorAll("input").forEach(input => { input.value = ""; });
  };
  useLayoutEffect(() => () => { clearDom(); }, []);
  useEffect(() => {
    const timer = window.setTimeout(() => { clearDom(); onClear(); }, 10_000);
    return () => window.clearTimeout(timer);
  }, [onClear]);
  const verify = () => {
    const doc = frame.current?.contentDocument;
    if (!doc || !written.current) return false;
    return slots.every(slot => {
      const input = doc.getElementById(slot) as HTMLInputElement | null;
      const getter = input && Object.getOwnPropertyDescriptor(Object.getPrototypeOf(input), "value")?.get;
      return input?.type === "text" && input.readOnly && getter?.call(input) === (fields.find(field => field.slot === slot)?.value || "");
    });
  };
  const loaded = () => {
    if (written.current) { clearDom(); setResult("Private sandbox reloaded; values cleared. Prepare a new handoff."); return; }
    try {
      const doc = frame.current?.contentDocument;
      privateDocument.current = doc || null;
      if (!doc || fields.length < 1 || fields.length > 3 || new Set(fields.map(field => field.slot)).size !== fields.length) throw Error();
      if (!slots.every(slot => (doc.getElementById(slot) as HTMLInputElement | null)?.value === "")) throw Error();
      written.current = true;
      for (const field of fields) {
        if (!slots.includes(field.slot) || !field.value || field.value.length > 250 || /[\x00-\x1f]/.test(field.value)) throw Error();
        const input = doc.getElementById(field.slot) as HTMLInputElement | null;
        const descriptor = input && Object.getOwnPropertyDescriptor(Object.getPrototypeOf(input), "value");
        if (!input || input.type !== "text" || !input.readOnly || !descriptor?.set || !descriptor.get) throw Error();
        descriptor.set.call(input, field.value);
        if (descriptor.get.call(input) !== field.value) throw Error();
      }
      if (!verify()) throw Error();
      setResult("Verified in this private sandbox by separate DOM read-back. Server receipt records delivery only.");
    } catch {
      clearDom(); setResult("Private sandbox verification failed; all fields cleared. Prepare a new handoff.");
    }
  };
  return <div className="border border-amber-300 p-3 space-y-2">
    <p role="status">{result}</p>
    <iframe ref={frame} title="Private local sandbox" sandbox="allow-same-origin" srcDoc={markup} onLoad={loaded} className="w-full h-80" />
    <button onClick={() => { if (verify()) setResult("Current private sandbox values verified by fresh DOM read-back."); else { clearDom(); setResult("Private sandbox changed or unavailable; fields cleared."); } }}>Recheck private sandbox</button>{" "}
    <button onClick={() => { clearDom(); onClear(); }}>Clear private sandbox now</button>
  </div>;
}

export function VaultSandboxSelection({ entries, disabled, onPrepare }: { entries: Source[]; disabled: boolean; onPrepare: (mappings: PrivateMapping[]) => void }) {
  const [selected, setSelected] = useState<Record<string, string>>({});
  const choices = slots.map(slot => ({ slot, entry: entries.find(entry => entry.id === selected[slot] && entry.kind === slot && entry.lifecycle && !entry.lifecycle.archived) }));
  return <section aria-label="Private sandbox handoff" className="border border-amber-200/40 p-3 space-y-3">
    <h3>Selected-field private sandbox</h3>
    <p>Choose up to three matching current entries. Values go to fixed blank text fields in this shielded HUD for 10 seconds. Credential entries are excluded. Single-line values up to 250 characters. No external target or submission.</p>
    {slots.map(slot => <label key={slot} className="block">{slot} source<select aria-label={`${slot} sandbox source`} disabled={disabled} value={selected[slot] || ""} onChange={event => setSelected({ ...selected, [slot]: event.target.value })} className="block bg-black border p-2">
      <option value="">Leave blank</option>
      {entries.filter(entry => entry.kind === slot && entry.lifecycle && !entry.lifecycle.archived).map(entry => <option key={entry.id} value={entry.id}>{entry.label}</option>)}
    </select></label>)}
    <button disabled={disabled || !choices.some(choice => choice.entry)} onClick={() => onPrepare(choices.flatMap(({ slot, entry }) => entry && entry.lifecycle ? [{ slot, entry_id: entry.id, record_hash: entry.record_hash, lifecycle_hash: entry.lifecycle.state_hash }] : []))}>Preview selected private handoff · T2</button>
  </section>;
}
