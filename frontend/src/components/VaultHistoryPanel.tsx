export type VaultVersion = { id: string; record_hash: string; root_id?: string; sequence?: number; created?: string; action?: string; current?: boolean };
export type VaultHistory = { root_id: string; current_id: string; versions: VaultVersion[] };

export function VaultHistoryPanel({ history, disabled, onReveal, onRestore, onClose }: {
  history: VaultHistory; disabled: boolean; onReveal: (version: VaultVersion) => void;
  onRestore: (head: VaultVersion, source: VaultVersion) => void; onClose: () => void;
}) {
  const head = history.versions.find(version => version.id === history.current_id);
  return <section aria-label="Vault version history" className="border border-amber-300/40 p-3 space-y-2">
    <h3>Version history</h3>
    <p>Encrypted versions are retained. A restore appends a new current version. Each value reveal needs exact approval.</p>
    <button disabled={disabled} onClick={onClose}>Close history</button>
    <ol>{history.versions.map(version => <li key={version.id} className="py-2 border-b border-white/20">
      <span>Version {version.sequence} · {version.action} · {version.created}{version.current ? " · current" : ""}</span>
      {!version.current && <div className="flex gap-2 mt-2">
        <button disabled={disabled} onClick={() => onReveal(version)}>Preview reveal version {version.sequence}</button>
        <button disabled={disabled || !head} onClick={() => head && onRestore(head, version)}>Preview restore version {version.sequence}</button>
      </div>}
    </li>)}</ol>
  </section>;
}
