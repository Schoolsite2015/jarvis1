import React, { useState } from "react";
import { BookOpen, CheckCircle, Database, FileText, FolderPlus, Pause, Play, RefreshCw } from "lucide-react";

interface KnowledgeStatus {
  status: "idle" | "indexing" | "paused";
  indexed_folders: string[];
  total_documents: number;
  total_chunks: number;
  last_indexed_at?: string;
}

interface KnowledgeBasePanelProps {
  status: KnowledgeStatus;
  onIndexFolder: (path: string) => Promise<void>;
  onPause: () => Promise<void>;
  onResume: () => Promise<void>;
}

export const KnowledgeBasePanel: React.FC<KnowledgeBasePanelProps> = ({
  status,
  onIndexFolder,
  onPause,
  onResume,
}) => {
  const [folderInput, setFolderInput] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!folderInput.trim()) return;
    setIsSubmitting(true);
    setMsg(null);
    try {
      await onIndexFolder(folderInput.trim());
      setMsg("Folder indexing completed successfully.");
      setFolderInput("");
    } catch (err: any) {
      setMsg(`Indexing failed: ${err.message}`);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="flex flex-col h-full bg-panelDark/80 border border-cyanGlow/30 rounded p-4 font-mono space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-cyanGlow/20 pb-3">
        <div className="flex items-center gap-2">
          <BookOpen className="w-5 h-5 text-cyanGlow" />
          <h2 className="text-sm font-bold tracking-widest text-white uppercase">
            Local Knowledge Base // Semantic Document Indexer
          </h2>
        </div>
        <div className="flex items-center gap-2">
          {status.status === "indexing" ? (
            <button
              onClick={onPause}
              className="flex items-center gap-1 px-3 py-1 bg-amber-500/20 border border-amber-500/40 text-amber-400 rounded text-xs transition cursor-pointer"
            >
              <Pause className="w-3.5 h-3.5" /> PAUSE
            </button>
          ) : (
            <button
              onClick={onResume}
              className="flex items-center gap-1 px-3 py-1 bg-cyanGlow/20 border border-cyanGlow/40 text-cyanGlow rounded text-xs transition cursor-pointer"
            >
              <Play className="w-3.5 h-3.5" /> RESUME
            </button>
          )}
        </div>
      </div>

      {msg && (
        <div className="p-2.5 rounded bg-black/60 border border-cyanGlow/30 text-xs text-hudText">
          {msg}
        </div>
      )}

      {/* Metrics Strip */}
      <div className="grid grid-cols-3 gap-3">
        <div className="p-3 rounded bg-black/50 border border-cyanGlow/20 flex items-center justify-between">
          <div>
            <div className="text-[10px] text-steelMuted uppercase">Indexed Documents</div>
            <div className="text-lg font-bold text-white mt-0.5">{status.total_documents}</div>
          </div>
          <FileText className="w-6 h-6 text-cyanGlow/40" />
        </div>

        <div className="p-3 rounded bg-black/50 border border-cyanGlow/20 flex items-center justify-between">
          <div>
            <div className="text-[10px] text-steelMuted uppercase">FTS5 Search Chunks</div>
            <div className="text-lg font-bold text-cyanGlow mt-0.5">{status.total_chunks}</div>
          </div>
          <Database className="w-6 h-6 text-cyanGlow/40" />
        </div>

        <div className="p-3 rounded bg-black/50 border border-cyanGlow/20 flex items-center justify-between">
          <div>
            <div className="text-[10px] text-steelMuted uppercase">Indexer State</div>
            <div className="text-sm font-bold text-emerald-400 mt-0.5 uppercase">{status.status}</div>
          </div>
          <CheckCircle className="w-6 h-6 text-emerald-400/40" />
        </div>
      </div>

      {/* Add Folder Form */}
      <form onSubmit={handleSubmit} className="p-3 bg-black/40 border border-cyanGlow/25 rounded space-y-2">
        <span className="text-xs font-bold text-cyanGlow uppercase">Index User Directory (Opt-In Only)</span>
        <div className="flex gap-2 text-xs">
          <input
            type="text"
            placeholder="Absolute folder path (e.g. C:\Users\pc\Documents\Research)"
            value={folderInput}
            onChange={(e) => setFolderInput(e.target.value)}
            className="flex-1 bg-black/60 border border-cyanGlow/30 rounded px-2.5 py-1.5 text-white"
            required
          />
          <button
            type="submit"
            disabled={isSubmitting}
            className="flex items-center gap-1.5 px-4 py-1.5 bg-cyanGlow/20 hover:bg-cyanGlow/30 border border-cyanGlow text-cyanGlow rounded font-bold transition cursor-pointer disabled:opacity-50"
          >
            {isSubmitting ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <FolderPlus className="w-3.5 h-3.5" />}
            INDEX FOLDER
          </button>
        </div>
      </form>

      {/* Indexed Folders List & Exclusions */}
      <div className="flex-1 grid grid-cols-12 gap-3 overflow-hidden">
        <div className="col-span-8 flex flex-col space-y-2 overflow-y-auto">
          <span className="text-[11px] text-steelMuted tracking-widest uppercase">Currently Indexed Scopes:</span>
          {(status?.indexed_folders || []).length === 0 ? (
            <div className="p-6 text-center text-steelMuted text-xs bg-black/30 rounded border border-cyanGlow/10">
              No folders currently indexed. Add a local folder above to enable natural language knowledge search.
            </div>
          ) : (
            (status?.indexed_folders || []).map((f) => (
              <div
                key={f}
                className="p-2.5 rounded bg-black/50 border border-cyanGlow/20 text-xs font-mono text-hudText truncate"
              >
                {f}
              </div>
            ))
          )}
        </div>

        <div className="col-span-4 bg-black/40 border border-cyanGlow/20 rounded p-3 text-xs space-y-2">
          <span className="font-bold text-white uppercase text-[11px]">Hardcoded Exclusions</span>
          <p className="text-[10px] text-steelMuted">
            To prevent indexing secrets or bloated dependencies, the following patterns are automatically ignored:
          </p>
          <ul className="text-[10px] text-cyanGlow/80 space-y-1 list-disc pl-4 font-mono">
            <li>.git/ and .github/</li>
            <li>node_modules/ and .venv/</li>
            <li>.env and *.pem / *.key</li>
            <li>*.db, *.sqlite, *.wal</li>
            <li>Binary blobs &gt; 25MB</li>
          </ul>
        </div>
      </div>
    </div>
  );
};
