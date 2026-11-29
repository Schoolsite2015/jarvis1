import React, { useState } from "react";
import {
  BookOpen,
  CheckCircle,
  Database,
  FileText,
  FolderPlus,
  Pause,
  Play,
  RefreshCw,
} from "lucide-react";
import { Banner, Button, Card, Chip, EmptyState, Input } from "./ui";
import { formatSentenceCaseTag } from "../utils/format";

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
  const [isError, setIsError] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!folderInput.trim()) return;
    setIsSubmitting(true);
    setMsg(null);
    setIsError(false);
    try {
      await onIndexFolder(folderInput.trim());
      setMsg("Folder indexing completed successfully.");
      setFolderInput("");
    } catch (err: any) {
      setIsError(true);
      setMsg(`Indexing failed: ${err.message}`);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="flex flex-col h-full overflow-hidden space-y-4 p-1">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3 shrink-0">
        <div className="flex items-center gap-2.5">
          <BookOpen className="w-5 h-5 text-text-2" aria-hidden="true" />
          <div>
            <h2 className="font-display text-lg font-bold text-text">
              Local knowledge base
            </h2>
            <p className="text-xs text-text-3">Opt-in semantic document indexer (FTS5)</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          {status.status === "indexing" ? (
            <Button variant="secondary" size="sm" onClick={onPause} className="gap-1.5">
              <Pause size={13} aria-hidden="true" /> Pause
            </Button>
          ) : (
            <Button variant="primary" size="sm" onClick={onResume} className="gap-1.5">
              <Play size={13} aria-hidden="true" /> Resume
            </Button>
          )}
        </div>
      </div>

      {msg && (
        <Banner tone={isError ? "danger" : "success"} role="status">
          {msg}
        </Banner>
      )}

      {/* Metrics Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 shrink-0">
        <Card className="p-4 flex items-center justify-between">
          <div>
            <div className="text-xs text-text-3">Indexed documents</div>
            <div className="font-mono text-2xl font-bold text-text mt-0.5 tabular-nums">
              {status.total_documents}
            </div>
          </div>
          <FileText className="w-6 h-6 text-text-3" aria-hidden="true" />
        </Card>

        <Card className="p-4 flex items-center justify-between">
          <div>
            <div className="text-xs text-text-3">FTS5 search chunks</div>
            <div className="font-mono text-2xl font-bold text-text mt-0.5 tabular-nums">
              {status.total_chunks}
            </div>
          </div>
          <Database className="w-6 h-6 text-text-3" aria-hidden="true" />
        </Card>

        <Card className="p-4 flex items-center justify-between">
          <div>
            <div className="text-xs text-text-3">Indexer state</div>
            <div className="mt-1">
              <Chip tone={status.status === "indexing" ? "success" : "neutral"}>
                {formatSentenceCaseTag(status.status)}
              </Chip>
            </div>
          </div>
          <CheckCircle className="w-6 h-6 text-success" aria-hidden="true" />
        </Card>
      </div>

      {/* Add Folder Form */}
      <Card className="p-4 space-y-2.5 shrink-0">
        <span className="text-xs font-semibold text-text">Index user directory (opt-in only)</span>
        <form onSubmit={handleSubmit} className="flex flex-wrap sm:flex-nowrap gap-2.5">
          <div className="flex-1 min-w-0">
            <Input
              placeholder="Absolute folder path (e.g. C:\Users\pc\Documents\Research)"
              value={folderInput}
              onChange={(e) => setFolderInput(e.target.value)}
              required
            />
          </div>
          <Button type="submit" variant="primary" disabled={isSubmitting} className="gap-1.5 shrink-0">
            {isSubmitting ? (
              <RefreshCw size={14} className="animate-spin" aria-hidden="true" />
            ) : (
              <FolderPlus size={14} aria-hidden="true" />
            )}
            Index folder
          </Button>
        </form>
      </Card>

      {/* Indexed Folders List & Exclusions */}
      <div className="flex-1 grid grid-cols-1 lg:grid-cols-12 gap-4 overflow-hidden min-h-0">
        <div className="lg:col-span-8 flex flex-col space-y-2 overflow-y-auto pr-1 min-h-0">
          <span className="text-xs font-medium text-text-3">Currently indexed scopes</span>
          {(status?.indexed_folders || []).length === 0 ? (
            <EmptyState
              icon={<FolderPlus size={20} />}
              title="No folders currently indexed"
              help="Add a local folder above to enable natural-language knowledge search."
            />
          ) : (
            (status?.indexed_folders || []).map((f) => (
              <Card key={f} className="p-3 text-xs font-mono text-text truncate">
                {f}
              </Card>
            ))
          )}
        </div>

        <Card className="lg:col-span-4 space-y-2.5 text-xs">
          <span className="font-semibold text-sm text-text block">Hardcoded exclusions</span>
          <p className="text-text-2 leading-relaxed">
            To prevent indexing secrets or bloated dependencies, these patterns are automatically
            ignored:
          </p>
          <ul className="text-text-2 space-y-1 list-disc pl-4 font-mono">
            <li>.git/ and .github/</li>
            <li>node_modules/ and .venv/</li>
            <li>.env and *.pem / *.key</li>
            <li>*.db, *.sqlite, *.wal</li>
            <li>Binary blobs &gt; 25MB</li>
          </ul>
        </Card>
      </div>
    </div>
  );
};
