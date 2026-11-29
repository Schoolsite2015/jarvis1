import { Button, Card, Chip } from "./ui";
import { formatKolkataAbsolute } from "../utils/format";

export type VaultVersion = {
  id: string;
  record_hash: string;
  root_id?: string;
  sequence?: number;
  created?: string;
  action?: string;
  current?: boolean;
};

export type VaultHistory = {
  root_id: string;
  current_id: string;
  versions: VaultVersion[];
};

export function VaultHistoryPanel({
  history,
  disabled,
  onReveal,
  onRestore,
  onClose,
}: {
  history: VaultHistory;
  disabled: boolean;
  onReveal: (version: VaultVersion) => void;
  onRestore: (head: VaultVersion, source: VaultVersion) => void;
  onClose: () => void;
}) {
  const head = history.versions.find((version) => version.id === history.current_id);
  return (
    <Card as="section" aria-label="Vault version history" className="space-y-3 border-warning/35">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-base font-semibold text-text">Version history</h3>
          <p className="text-xs text-text-2">
            Encrypted versions are retained. A restore appends a new current version. Each value
            reveal needs exact approval.
          </p>
        </div>
        <Button type="button" variant="secondary" size="sm" disabled={disabled} onClick={onClose}>
          Close history
        </Button>
      </div>

      <ol className="divide-y divide-line">
        {history.versions.map((version) => (
          <li key={version.id} className="py-3 space-y-2 text-xs">
            <div className="flex flex-wrap items-center gap-2 text-text">
              <span className="font-semibold">Version {version.sequence}</span>
              <span className="text-text-2">{version.action}</span>
              <span className="text-text-3 font-mono">
                {version.created ? formatKolkataAbsolute(version.created) : ""}
              </span>
              {version.current && <Chip tone="success">Current</Chip>}
            </div>
            {!version.current && (
              <div className="flex flex-wrap gap-2">
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  disabled={disabled}
                  onClick={() => onReveal(version)}
                >
                  Preview reveal version {version.sequence}
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  disabled={disabled || !head}
                  onClick={() => head && onRestore(head, version)}
                >
                  Preview restore version {version.sequence}
                </Button>
              </div>
            )}
          </li>
        ))}
      </ol>
    </Card>
  );
}
