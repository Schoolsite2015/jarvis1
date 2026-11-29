import React, { useState } from "react";
import { Archive, Check, Clock, FileDiff, RotateCcw, ShieldCheck } from "lucide-react";
import { SafetySnapshot } from "../types/hud";
import { Banner, Button, Card, EmptyState } from "./ui";
import { formatKolkataAbsolute, formatKolkataRelative } from "../utils/format";

interface SnapshotsPanelProps {
  snapshots: SafetySnapshot[];
  onRestoreSnapshot: (snapshotId: string) => Promise<void>;
}

export const SnapshotsPanel: React.FC<SnapshotsPanelProps> = ({
  snapshots,
  onRestoreSnapshot,
}) => {
  const [selectedSnapshot, setSelectedSnapshot] = useState<SafetySnapshot | null>(
    snapshots[0] || null
  );
  const [restoringId, setRestoringId] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const handleRestore = async (id: string) => {
    setRestoringId(id);
    setSuccessMsg(null);
    setErrorMsg(null);
    try {
      await onRestoreSnapshot(id);
      setSuccessMsg(`Snapshot ${id} restored successfully.`);
    } catch (err: any) {
      setErrorMsg(`Restore failed: ${err.message}`);
    } finally {
      setRestoringId(null);
    }
  };

  return (
    <div className="flex flex-col h-full overflow-hidden space-y-4 p-1">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3 shrink-0">
        <div className="flex items-center gap-2.5">
          <Archive className="w-5 h-5 text-text-2" aria-hidden="true" />
          <div>
            <h2 className="font-display text-lg font-bold text-text">
              Safety snapshots manager
            </h2>
            <p className="text-xs text-text-3">
              Automatic rollback snapshots captured before destructive T2/T4 changes
            </p>
          </div>
        </div>
      </div>

      {successMsg && (
        <Banner tone="success" role="status">
          <span className="inline-flex items-center gap-1.5">
            <Check size={14} aria-hidden="true" />
            {successMsg}
          </span>
        </Banner>
      )}
      {errorMsg && (
        <Banner tone="danger" role="alert">
          {errorMsg}
        </Banner>
      )}

      {snapshots.length === 0 ? (
        <EmptyState
          icon={<ShieldCheck size={22} />}
          title="No snapshots on record"
          help="Before any file modification or overwrite, JARVIS automatically creates a timestamped SHA-256 verified snapshot in the local data directory."
          className="flex-1 flex flex-col justify-center"
        />
      ) : (
        <div className="flex-1 grid grid-cols-1 lg:grid-cols-12 gap-4 overflow-hidden min-h-0">
          {/* Snapshots List */}
          <div className="lg:col-span-5 flex flex-col space-y-2 overflow-y-auto pr-1 min-h-0">
            {snapshots.map((snap) => {
              const selected = selectedSnapshot?.id === snap.id;
              return (
                <button
                  key={snap.id}
                  type="button"
                  onClick={() => setSelectedSnapshot(snap)}
                  className={`w-full text-left p-3.5 rounded-[14px] border transition-colors cursor-pointer space-y-1 ${
                    selected
                      ? "bg-surface-2 border-line-strong"
                      : "bg-surface-1 border-line hover:bg-surface-2"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-text truncate max-w-[200px]">
                      {snap.source_path.split(/[\\/]/).pop()}
                    </span>
                    <span
                      className="text-xs text-text-3 inline-flex items-center gap-1 font-mono"
                      title={formatKolkataAbsolute(snap.created_at)}
                    >
                      <Clock size={12} aria-hidden="true" />
                      {formatKolkataRelative(snap.created_at)}
                    </span>
                  </div>
                  <div className="text-xs text-text-2 truncate font-mono">{snap.source_path}</div>
                  <div className="text-xs text-text-3 font-mono">
                    {(snap.size_bytes / 1024).toFixed(1)} KB · SHA: {snap.sha256.slice(0, 10)}…
                  </div>
                </button>
              );
            })}
          </div>

          {/* Snapshot Details & Rollback Trigger */}
          {selectedSnapshot && (
            <Card className="lg:col-span-7 flex flex-col justify-between space-y-4 overflow-y-auto">
              <div className="space-y-3.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="text-xs text-text-3">Snapshot ID</span>
                    <div className="text-xs font-mono font-semibold text-text">
                      {selectedSnapshot.id}
                    </div>
                  </div>
                  <span className="text-xs text-text-3">
                    Captured: {formatKolkataAbsolute(selectedSnapshot.created_at)}
                  </span>
                </div>

                <div>
                  <span className="text-xs text-text-3">Source file path</span>
                  <div className="p-2.5 rounded-[10px] bg-surface-1 border border-line text-xs text-text font-mono break-all mt-1">
                    {selectedSnapshot.source_path}
                  </div>
                </div>

                <div>
                  <span className="text-xs text-text-3">Snapshot archive target</span>
                  <div className="p-2.5 rounded-[10px] bg-surface-1 border border-line text-xs text-text-2 font-mono break-all mt-1">
                    {selectedSnapshot.snapshot_path}
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs pt-1">
                  <div>
                    <span className="text-text-3">Byte size</span>
                    <div className="text-text font-mono mt-0.5">
                      {selectedSnapshot.size_bytes} bytes
                    </div>
                  </div>
                  <div>
                    <span className="text-text-3">SHA-256 digest</span>
                    <div className="text-text font-mono truncate mt-0.5" title={selectedSnapshot.sha256}>
                      {selectedSnapshot.sha256}
                    </div>
                  </div>
                </div>
              </div>

              <div className="border-t border-line pt-3.5 flex flex-wrap items-center justify-between gap-3">
                <span className="text-xs text-warning inline-flex items-center gap-1.5">
                  <FileDiff size={14} aria-hidden="true" />
                  Restoring reverts the source file to this snapshot
                </span>
                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => handleRestore(selectedSnapshot.id)}
                  disabled={restoringId === selectedSnapshot.id}
                  className="gap-1.5"
                >
                  <RotateCcw size={14} aria-hidden="true" />
                  Restore snapshot
                </Button>
              </div>
            </Card>
          )}
        </div>
      )}
    </div>
  );
};
