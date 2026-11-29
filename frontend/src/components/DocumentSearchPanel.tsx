import { useState } from "react";
import { Search } from "lucide-react";
import { getBaseUrl, getSessionToken } from "../api/client";
import { Banner, Button, Card, Input } from "./ui";
import { formatKolkataAbsolute } from "../utils/format";

interface SearchHit {
  document_id: string;
  title: string;
  source_path: string;
  source_sha256: string;
  indexed_at: string;
  location: string;
  excerpt: string;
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
    setBusy(true);
    setError("");
    setHits([]);
    setExcluded([]);
    setSearched(false);
    try {
      const response = await fetch(getBaseUrl() + "/personal/documents/search", {
        method: "POST",
        headers: {
          Authorization: `Bearer ${getSessionToken()}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ query, limit: 5 }),
      });
      const result = await response.json();
      if (!response.ok || !result.success)
        throw new Error(result.error || result.detail || "Document search unavailable");
      setHits(result.output.results);
      setExcluded(result.output.excluded_sources);
      setSearched(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card as="section" aria-label="Search document text" className="space-y-3">
      <div className="space-y-1">
        <h3 className="text-base font-semibold text-text">Search document text</h3>
        <p className="text-xs text-text-2 leading-relaxed">
          Search text you explicitly approved for indexing. Results include source locations and are
          untrusted document data. Changed, missing, and archived sources are excluded. Nothing is
          uploaded or automatically sent to a model.
        </p>
      </div>

      <form onSubmit={(event) => void search(event)} className="flex flex-wrap sm:flex-nowrap gap-2.5">
        <div className="flex-1 min-w-0">
          <Input
            aria-label="Document text query"
            required
            maxLength={200}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Words in your indexed documents"
            leadingIcon={<Search size={15} />}
          />
        </div>
        <Button type="submit" variant="primary" disabled={busy}>
          {busy ? "Searching…" : "Search indexed text"}
        </Button>
      </form>

      {error && (
        <Banner tone="danger" role="alert">
          {error}
        </Banner>
      )}
      {searched && !hits.length && (
        <p role="status" className="text-sm text-text-3">
          No matching text in the currently verified index.
        </p>
      )}

      <ul className="space-y-3">
        {hits.map((hit, index) => (
          <li
            key={`${hit.document_id}-${index}`}
            className="rounded-[14px] bg-surface-1 border border-line p-3.5 text-sm space-y-1.5 break-words"
          >
            <p className="font-semibold text-text">
              {hit.title} · {hit.location}
            </p>
            <p className="whitespace-pre-wrap text-text-2">{hit.excerpt}</p>
            <p className="text-xs font-mono text-text-3">{hit.source_path}</p>
            <p className="text-xs text-text-3">
              Source checked for this search · Indexed {formatKolkataAbsolute(hit.indexed_at)} ·
              SHA-256 {hit.source_sha256}
            </p>
          </li>
        ))}
      </ul>

      {excluded.length > 0 && (
        <Banner tone="warning" role="status">
          Excluded sources: {excluded.map((item) => `${item.document_id} (${item.status})`).join(", ")}.
          Verify or reindex the selected document.
        </Banner>
      )}
    </Card>
  );
}
