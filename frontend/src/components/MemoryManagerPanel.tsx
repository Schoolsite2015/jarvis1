import React, { useMemo, useState } from "react";
import { AlertCircle, Brain, Plus, Search, Trash2, Zap } from "lucide-react";
import { MemoryItem } from "../types/hud";
import {
  Banner,
  Button,
  Card,
  Checkbox,
  Chip,
  ConfirmDialog,
  EmptyState,
  Input,
  Modal,
  Select,
} from "./ui";
import {
  formatKolkataAbsolute,
  formatKolkataRelative,
  formatSentenceCaseTag,
} from "../utils/format";

interface MemoryManagerPanelProps {
  memories: MemoryItem[];
  recentRecalledMemories?: string[];
  onCreateMemory: (content: string, category: string) => Promise<void>;
  onDeleteMemory: (id: string) => Promise<void>;
  onWipeData: (scope: "memories_only" | "everything", deleteBackups: boolean) => Promise<void>;
}

const WIPE_SCOPE_OPTIONS = [
  { value: "memories_only", label: "Memories & preferences only" },
  { value: "everything", label: "Everything (memories, conversations, knowledge, audits)" },
];

export const MemoryManagerPanel: React.FC<MemoryManagerPanelProps> = ({
  memories,
  recentRecalledMemories = [],
  onCreateMemory,
  onDeleteMemory,
  onWipeData,
}) => {
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedCategory, setSelectedCategory] = useState("ALL");
  const [newContent, setNewContent] = useState("");
  const [newCategory, setNewCategory] = useState("general");
  const [showWipeModal, setShowWipeModal] = useState(false);
  const [wipeScope, setWipeScope] = useState<"memories_only" | "everything">("memories_only");
  const [deleteBackups, setDeleteBackups] = useState(true);
  const [deleteTarget, setDeleteTarget] = useState<MemoryItem | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const categoryOptions = useMemo(() => {
    const unique = Array.from(new Set(memories.map((m) => m.category)));
    return [
      { value: "ALL", label: "All categories" },
      ...unique.map((cat) => ({ value: cat, label: formatSentenceCaseTag(cat) })),
    ];
  }, [memories]);

  const filtered = useMemo(() => {
    return memories.filter((m) => {
      if (selectedCategory !== "ALL" && m.category !== selectedCategory) return false;
      if (searchQuery.trim() && !m.content.toLowerCase().includes(searchQuery.toLowerCase()))
        return false;
      return true;
    });
  }, [memories, selectedCategory, searchQuery]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    try {
      await onCreateMemory(newContent.trim(), newCategory.trim() || "general");
      setNewContent("");
    } catch (err: any) {
      setErrorMsg(
        err.message || "Failed to create memory. Sensitive data might have triggered refusal."
      );
    }
  };

  const handleExecuteWipe = async () => {
    try {
      await onWipeData(wipeScope, deleteBackups);
      setShowWipeModal(false);
    } catch (err: any) {
      setErrorMsg(err.message || "Wipe failed or requires broker approval.");
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    try {
      await onDeleteMemory(deleteTarget.id);
      setDeleteTarget(null);
    } catch (err: any) {
      setErrorMsg(err.message || "Failed to remove memory.");
    }
  };

  return (
    <div className="flex flex-col h-full overflow-y-auto space-y-5 p-1">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3 shrink-0">
        <div className="flex items-center gap-2.5">
          <Brain className="w-5 h-5 text-text-2" aria-hidden="true" />
          <div>
            <h2 className="font-display text-lg font-bold text-text">Memories</h2>
            <p className="text-xs text-text-3">
              Long-term curated facts with FTS5 semantic search ({memories.length} stored)
            </p>
          </div>
        </div>
      </div>

      {errorMsg && (
        <Banner tone="danger" role="alert">
          {errorMsg}
        </Banner>
      )}

      {recentRecalledMemories.length > 0 && (
        <Banner tone="neutral">
          <div className="flex items-center gap-2 text-xs">
            <Zap size={14} className="text-warning shrink-0" aria-hidden="true" />
            <span className="font-semibold text-text">Active turn context:</span>
            <span>{recentRecalledMemories.length} memory item(s) injected into prompt</span>
          </div>
        </Banner>
      )}

      {/* Composer */}
      <Card className="p-4 space-y-3 shrink-0">
        <h3 className="text-sm font-semibold text-text">Add memory</h3>
        <form onSubmit={handleCreate} className="grid grid-cols-1 md:grid-cols-12 gap-3 items-start">
          <div className="md:col-span-7">
            <Input
              label="Fact or preference"
              placeholder="e.g. Prefer concise engineering answers"
              helperText="JARVIS won't store passwords or keys here"
              value={newContent}
              onChange={(e) => setNewContent(e.target.value)}
              required
            />
          </div>
          <div className="md:col-span-3">
            <Input
              label="Category"
              placeholder="e.g. preference"
              value={newCategory}
              onChange={(e) => setNewCategory(e.target.value)}
            />
          </div>
          <div className="md:col-span-2 md:pt-6">
            <Button type="submit" variant="primary" className="w-full gap-1.5">
              <Plus size={14} aria-hidden="true" />
              Remember
            </Button>
          </div>
        </form>
      </Card>

      {/* Filter Row */}
      <div className="grid grid-cols-1 sm:grid-cols-12 gap-3 shrink-0">
        <div className="sm:col-span-8">
          <Input
            placeholder="Search knowledge & memories..."
            aria-label="Search knowledge and memories"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            leadingIcon={<Search size={15} />}
          />
        </div>
        <div className="sm:col-span-4">
          <Select
            ariaLabel="Filter memories by category"
            value={selectedCategory}
            onChange={setSelectedCategory}
            options={categoryOptions}
          />
        </div>
      </div>

      {/* Memories List */}
      <div className="space-y-2.5">
        {filtered.length === 0 ? (
          <EmptyState
            icon={<Brain size={22} />}
            title="Zero stored memories found matching criteria"
            help="Add a curated preference above or broaden your category filter."
          />
        ) : (
          filtered.map((item) => (
            <Card
              key={item.id}
              className="p-3.5 flex items-start justify-between gap-3 text-xs"
            >
              <div className="space-y-1.5 min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <Chip>{formatSentenceCaseTag(item.category)}</Chip>
                  <time
                    className="text-text-3 font-mono"
                    title={formatKolkataAbsolute(item.created_at)}
                  >
                    {formatKolkataRelative(item.created_at)}
                  </time>
                </div>
                <div className="text-text text-sm leading-relaxed">{item.content}</div>
              </div>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setDeleteTarget(item)}
                title="Forget memory"
                aria-label={`Forget memory: ${item.content}`}
                className="text-text-3 hover:text-danger shrink-0"
              >
                <Trash2 size={14} />
              </Button>
            </Card>
          ))
        )}
      </div>

      {/* Danger Zone at Bottom */}
      <Card className="p-4 border-danger/35 bg-danger-soft/20 flex flex-wrap items-center justify-between gap-4 shrink-0">
        <div className="space-y-0.5 max-w-xl">
          <h3 className="text-sm font-semibold text-danger">Danger zone</h3>
          <p className="text-xs text-text-2">
            Zero-byte purge general memories, logs, or backups via T4 broker confirmation. Your
            encrypted Private Vault remains preserved.
          </p>
        </div>
        <Button
          variant="dangerSolid"
          size="sm"
          onClick={() => setShowWipeModal(true)}
          className="gap-1.5 shrink-0"
        >
          <Trash2 size={14} aria-hidden="true" />
          True wipe (T4)
        </Button>
      </Card>

      <ConfirmDialog
        open={!!deleteTarget}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={handleConfirmDelete}
        title="Forget saved memory"
        description="Removes this fact from local long-term recall."
        targetName={deleteTarget?.content}
        confirmLabel="Forget memory"
      />

      {/* True Wipe Modal */}
      <Modal
        open={showWipeModal}
        onClose={() => setShowWipeModal(false)}
        title="Irreversible true wipe"
        size="sm"
      >
        <div className="space-y-4 text-xs">
          <div className="flex items-start gap-2.5 text-danger">
            <AlertCircle className="w-5 h-5 shrink-0 mt-0.5" aria-hidden="true" />
            <p className="text-text-2 leading-relaxed">
              Encrypted Private Vault is preserved. Vault deletion is not implemented. Zero-byte
              purge of general database records, FTS5 inverted search indices, WAL journal
              truncation, and VACUUM compaction.
            </p>
          </div>

          <Select
            label="Wipe scope"
            ariaLabel="Wipe scope"
            value={wipeScope}
            onChange={(val) => setWipeScope(val as "memories_only" | "everything")}
            options={WIPE_SCOPE_OPTIONS}
          />

          <Checkbox
            checked={deleteBackups}
            onChange={setDeleteBackups}
            label="Purge all .db backup snapshots from disk"
          />

          <div className="flex justify-end gap-2 pt-3 border-t border-line">
            <Button variant="secondary" size="sm" onClick={() => setShowWipeModal(false)}>
              Cancel
            </Button>
            <Button variant="dangerSolid" size="sm" onClick={handleExecuteWipe}>
              Request T4 wipe approval
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
};
