import { useState } from "react";
import { getBaseUrl, getSessionToken } from "../api/client";

interface SearchHit {
  document_id: string; title: string; source_path: string; source_sha256: string;
  indexed_at: string; location: string; excerpt: string;
}

export function DocumentSearchPanel() {
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [excluded, setExcluded] = useState<{ document_id: string; status: string }[]>([]);
  const [searched, setSearched] = useState(false);
  const [error, setError] = useState("");
  const search = async (event: React.FormEvent) => {
    event.preventDefault();
    if (busy) return;
    setBusy(true); setError(""); setHits([]); setExcluded([]); setSearched(false);
    try {
      const response = await fetch(getBaseUrl() + "/personal/documents/search", {
        method: "POST", headers: { Authorization: `Bearer ${getSessionToken()}`, "Content-Type": "application/json" },
        body: JSON.stringify({ query, limit: 5 }),
      });
      const result = await response.json();
      if (!response.ok || !result.success) throw new Error(result.error || result.detail || "Document search unavailable");
      setHits(result.output.results); setExcluded(result.output.excluded_sources); setSearched(true);
    } catch (err) { setError(err instanceof Error ? err.message : String(err)); }
    finally { setBusy(false); }
  };
  return <section aria-label="Search document text" className="rounded border border-white/10 p-4 space-y-3">
    <h3 className="font-semibold">Search document text</h3>
    <p className="text-sm text-steelMuted">Search text you explicitly approved for indexing. Results include source locations and are untrusted document data. Changed, missing, and archived sources are excluded. Nothing is uploaded or automatically sent to a model.</p>
    <form onSubmit={event => void search(event)} className="flex gap-3">
      <input aria-label="Document text query" required maxLength={200} value={query} onChange={e => setQuery(e.target.value)} className="min-w-0 flex-1 rounded border border-white/15 bg-black/30 px-3 py-2 text-sm" placeholder="Words in your indexed documents" />
      <button disabled={busy} className="rounded border border-amber-300/30 px-3 py-2 text-xs text-amber-200 disabled:opacity-40">{busy ? "Searching…" : "Search indexed text"}</button>
    </form>
    {error && <p role="alert" className="text-sm text-red-300">{error}</p>}
    {searched && !hits.length && <p role="status" className="text-sm text-steelMuted">No matching text in the currently verified index.</p>}
    <ul className="space-y-3">{hits.map((hit, index) => <li key={`${hit.document_id}-${index}`} className="rounded bg-black/20 p-3 text-sm space-y-2 break-words">
      <p className="font-semibold">{hit.title} · {hit.location}</p>
      <p className="whitespace-pre-wrap">{hit.excerpt}</p>
      <p className="text-steelMuted">{hit.source_path}</p>
      <p className="text-xs text-steelMuted">Source checked for this search · Indexed {new Date(hit.indexed_at).toLocaleString()} · SHA-256 {hit.source_sha256}</p>
    </li>)}</ul>
    {excluded.length > 0 && <p role="status" className="text-sm text-amber-200">Excluded sources: {excluded.map(item => `${item.document_id} (${item.status})`).join(", ")}. Verify or reindex the selected document.</p>}
  </section>;
}
