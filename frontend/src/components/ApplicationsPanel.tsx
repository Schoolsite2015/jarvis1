import { useCallback, useEffect, useState } from "react";
import { RefreshCw, Search } from "lucide-react";
import { getBaseUrl, getSessionToken } from "../api/client";
import { Banner, Button, Card, Chip, Input } from "./ui";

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
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <Card className="p-3.5 space-y-2.5" aria-label="Application index">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <span className="text-sm font-medium text-text">
          Windows applications · {apps.length} discovered
        </span>
        <Button
          variant="secondary"
          size="sm"
          disabled={busy}
          onClick={() => void load(true)}
          className="gap-1.5"
        >
          <RefreshCw size={13} className={busy ? "animate-spin" : ""} aria-hidden="true" />
          {busy ? "Discovering…" : "Refresh applications"}
        </Button>
      </div>

      <Input
        aria-label="Search applications"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="Search installed applications"
        leadingIcon={<Search size={14} />}
      />

      {error && (
        <Banner tone="warning" role="alert">
          {error}
        </Banner>
      )}

      <ul className="max-h-36 overflow-y-auto text-xs divide-y divide-line">
        {apps
          .filter((app) => app.display_name.toLowerCase().includes(query.toLowerCase()))
          .map((app) => (
            <li key={app.id} className="flex items-center justify-between gap-3 py-1.5">
              <span className="text-text">
                {app.display_name}{" "}
                <span className="text-text-3">· {app.application_type}</span>
              </span>
              <Chip tone={app.enabled ? "success" : "neutral"}>
                {app.enabled ? "Enabled" : "Not enabled"}
              </Chip>
            </li>
          ))}
      </ul>

      <p className="text-xs text-text-3">
        Discovery does not enable apps. Launches verify a window and reuse an existing instance.
        Emergency stop cancels desktop work.
      </p>
    </Card>
  );
}
