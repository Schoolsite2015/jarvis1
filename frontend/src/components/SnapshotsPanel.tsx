import React, { useState } from "react";
import { Archive, Check, Clock, FileDiff, RotateCcw, ShieldCheck } from "lucide-react";
import { SafetySnapshot } from "../types/hud";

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

  const handleRestore = async (id: string) => {
    setRestoringId(id);
    setSuccessMsg(null);
    try {
      await onRestoreSnapshot(id);
      setSuccessMsg(`Snapshot ${id} restored successfully.`);
    } catch (err: any) {
      alert(`Restore failed: ${err.message}`);
    } finally {
      setRestoringId(null);
    }
  };

  return (
    <div className="flex flex-col h-full bg-panelDark/80 border border-cyanGlow/30 rounded p-4 font-mono space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-cyanGlow/20 pb-3">
        <div className="flex items-center gap-2">
          <Archive className="w-5 h-5 text-cyanGlow" />
          <h2 className="text-sm font-bold tracking-widest text-white uppercase">
            Safety Snapshots Manager // Pre-Operation Rollback Vault
          </h2>
        </div>
        <div className="text-[11px] text-steelMuted">
          Automatic snapshots captured before destructive T2/T4 modifications
        </div>
      </div>

      {successMsg && (
        <div className="p-2.5 rounded bg-emerald-500/20 border border-emerald-500/50 text-emerald-400 text-xs flex items-center gap-2">
          <Check className="w-4 h-4" />
          <span>{successMsg}</span>
        </div>
      )}

      {snapshots.length === 0 ? (
        <div className="flex-1 flex flex-col items-center justify-center p-8 text-center text-steelMuted text-xs space-y-2">
          <ShieldCheck className="w-10 h-10 text-cyanGlow/40 mb-2" />
          <p className="text-sm font-bold text-white">No Snapshots on Record</p>
          <p className="max-w-md">
            Before any file modification or overwrite, JARVIS automatically creates a timestamped SHA-256 verified snapshot in the safe local data directory.
          </p>
        </div>
      ) : (
        <div className="flex-1 grid grid-cols-12 gap-4 overflow-hidden">
          {/* Snapshots List */}
          <div className="col-span-5 flex flex-col space-y-2 overflow-y-auto pr-1">
            {snapshots.map((snap) => (
              <div
                key={snap.id}
                onClick={() => setSelectedSnapshot(snap)}
                className={`p-3 rounded border cursor-pointer transition ${
                  selectedSnapshot?.id === snap.id
                    ? "bg-cyanGlow/10 border-cyanGlow shadow-[0_0_8px_rgba(0,229,255,0.3)]"
                    : "bg-black/40 border-cyanGlow/20 hover:border-cyanGlow/50"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-white truncate max-w-[200px]">
                    {snap.source_path.split(/[\\/]/).pop()}
                  </span>
                  <span className="text-[10px] text-steelMuted flex items-center gap-1">
                    <Clock className="w-3 h-3" />
                    {new Date(snap.created_at).toLocaleTimeString()}
                  </span>
                </div>
                <div className="text-[11px] text-steelMuted truncate mt-1 font-mono">
                  {snap.source_path}
                </div>
                <div className="text-[10px] text-cyanGlow/80 mt-1 font-mono">
                  {(snap.size_bytes / 1024).toFixed(1)} KB • SHA: {snap.sha256.slice(0, 10)}...
                </div>
              </div>
            ))}
          </div>

          {/* Snapshot Details & Rollback Trigger */}
          {selectedSnapshot && (
            <div className="col-span-7 flex flex-col justify-between bg-black/60 border border-cyanGlow/30 rounded p-4 space-y-4">
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <div>
                    <span className="text-[10px] text-steelMuted uppercase">Snapshot ID</span>
                    <div className="text-xs font-bold text-cyanGlow">{selectedSnapshot.id}</div>
                  </div>
                  <span className="text-[10px] text-steelMuted">
                    Captured: {new Date(selectedSnapshot.created_at).toLocaleString()}
                  </span>
                </div>

                <div>
                  <span className="text-[10px] text-steelMuted uppercase">Source File Path</span>
                  <div className="p-2 rounded bg-panelDark border border-cyanGlow/20 text-xs text-white font-mono break-all mt-1">
                    {selectedSnapshot.source_path}
                  </div>
                </div>

                <div>
                  <span className="text-[10px] text-steelMuted uppercase">Snapshot Archive Target</span>
                  <div className="p-2 rounded bg-panelDark border border-cyanGlow/20 text-xs text-steelMuted font-mono break-all mt-1">
                    {selectedSnapshot.snapshot_path}
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-2 text-xs pt-1">
                  <div>
                    <span className="text-[10px] text-steelMuted uppercase">Byte Size:</span>
                    <div className="text-hudText font-mono">{selectedSnapshot.size_bytes} bytes</div>
                  </div>
                  <div>
                    <span className="text-[10px] text-steelMuted uppercase">SHA-256 Digest:</span>
                    <div className="text-hudText font-mono truncate">{selectedSnapshot.sha256}</div>
                  </div>
                </div>
              </div>

              {/* Restore Button */}
              <div className="border-t border-cyanGlow/20 pt-3 flex items-center justify-between">
                <span className="text-[11px] text-amber-400 flex items-center gap-1.5">
                  <FileDiff className="w-4 h-4" />
                  Restoring will revert source file to this snapshot
                </span>
                <button
                  onClick={() => handleRestore(selectedSnapshot.id)}
                  disabled={restoringId === selectedSnapshot.id}
                  className="flex items-center gap-1.5 px-4 py-2 rounded bg-cyanGlow/20 hover:bg-cyanGlow/30 border border-cyanGlow text-cyanGlow font-bold text-xs shadow-[0_0_10px_rgba(0,229,255,0.3)] transition cursor-pointer disabled:opacity-50"
                >
                  <RotateCcw className="w-4 h-4" />
                  RESTORE SNAPSHOT
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
