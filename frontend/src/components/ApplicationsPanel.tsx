import { useCallback, useEffect, useState } from "react";
import { getBaseUrl, getSessionToken } from "../api/client";

interface Application {
  id: string;
  display_name: string;
  application_type: string;
  launch_method: string;
  enabled: boolean;
}

export function ApplicationsPanel() {
  const [apps, setApps] = useState<Application[]>([]);
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(async (refresh = false) => {
    setBusy(true);
    try {
      const response = await fetch(`${getBaseUrl()}/operator/apps?refresh=${refresh}`, {
        headers: { Authorization: `Bearer ${getSessionToken()}` },
      });
      if (!response.ok) throw new Error(`Application discovery unavailable (${response.status})`);
      const data = await response.json();
      setApps(data.applications);
      setError((data.errors || []).join("; "));
    } catch (err) { setError(String(err)); }
    finally { setBusy(false); }
  }, []);
  useEffect(() => { void load(); }, [load]);
  return <section aria-label="Application index" className="rounded-lg border border-white/10 p-3 space-y-2">
    <div className="flex items-center justify-between gap-3">
      <span className="text-sm">Windows applications · {apps.length} discovered</span>
      <button type="button" disabled={busy} onClick={() => void load(true)} className="text-xs text-amber-300 disabled:opacity-50">
        {busy ? "Discovering…" : "Refresh applications"}
      </button>
    </div>
    <input aria-label="Search applications" value={query} onChange={e => setQuery(e.target.value)}
      placeholder="Search installed applications" className="w-full rounded bg-black/30 p-2 text-xs" />
    {error && <p role="alert" className="text-xs text-amber-300">{error}</p>}
    <ul className="max-h-36 overflow-y-auto text-xs space-y-1">
      {apps.filter(app => app.display_name.toLowerCase().includes(query.toLowerCase())).map(app =>
        <li key={app.id} className="flex justify-between gap-3">
          <span>{app.display_name} <span className="text-steelMuted">· {app.application_type}</span></span>
          <span>{app.enabled ? "Enabled" : "Not enabled"}</span>
        </li>)}
    </ul>
    <p className="text-xs text-steelMuted">Discovery does not enable apps. Launches verify a window and reuse an existing instance. Emergency stop cancels desktop work.</p>
  </section>;
}
