import React, { useMemo, useState } from "react";
import { AlertCircle, Brain, Plus, Search, Trash2, Zap } from "lucide-react";
import { MemoryItem } from "../types/hud";

interface MemoryManagerPanelProps {
  memories: MemoryItem[];
  recentRecalledMemories?: string[];
  onCreateMemory: (content: string, category: string) => Promise<void>;
  onDeleteMemory: (id: string) => Promise<void>;
  onWipeData: (scope: "memories_only" | "everything", deleteBackups: boolean) => Promise<void>;
}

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
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const categories = useMemo(() => {
    const set = new Set(memories.map((m) => m.category));
    return ["ALL", ...Array.from(set)];
  }, [memories]);

  const filtered = useMemo(() => {
    return memories.filter((m) => {
      if (selectedCategory !== "ALL" && m.category !== selectedCategory) return false;
      if (searchQuery.trim() && !m.content.toLowerCase().includes(searchQuery.toLowerCase())) return false;
      return true;
    });
  }, [memories, selectedCategory, searchQuery]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    try {
      await onCreateMemory(newContent.trim(), newCategory);
      setNewContent("");
    } catch (err: any) {
      setErrorMsg(err.message || "Failed to create memory. Sensitive data might have triggered refusal.");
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

  return (
    <div className="flex flex-col h-full bg-panelDark/80 border border-cyanGlow/30 rounded p-4 font-mono space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-cyanGlow/20 pb-3">
        <div className="flex items-center gap-2">
          <Brain className="w-5 h-5 text-cyanGlow" />
          <h2 className="text-sm font-bold tracking-widest text-white uppercase">
            Long-Term Neural Memory & FTS5 Retrieval Store
          </h2>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setShowWipeModal(true)}
            className="flex items-center gap-1.5 px-3 py-1 rounded bg-red-700 border border-red-500 text-white hover:bg-red-600 text-xs font-bold transition cursor-pointer shadow-[0_0_10px_rgba(185,28,28,0.4)]"
          >
            <Trash2 className="w-3.5 h-3.5" />
            TRUE WIPE (T4)
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="p-3 rounded bg-crimsonCore/20 border border-crimsonCore/60 text-crimsonCore text-xs flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Recalled Context Banner */}
      {recentRecalledMemories.length > 0 && (
        <div className="p-2.5 bg-heroBlue/15 border border-heroBlue/40 rounded flex items-center justify-between text-xs">
          <div className="flex items-center gap-2 text-cyanGlow">
            <Zap className="w-3.5 h-3.5" />
            <span className="font-bold">Active Turn Context:</span>
            <span>{recentRecalledMemories.length} memory item(s) injected into prompt</span>
          </div>
        </div>
      )}

      {/* Search & Add Memory Bar */}
      <div className="grid grid-cols-12 gap-3">
        {/* Search */}
        <div className="col-span-5 flex items-center bg-black/60 border border-cyanGlow/30 rounded px-2.5 py-1.5 text-xs">
          <Search className="w-3.5 h-3.5 text-steelMuted mr-2" />
          <input
            type="text"
            placeholder="Search knowledge & memories..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="bg-transparent text-white focus:outline-none w-full text-xs"
          />
        </div>

        {/* Category Filter */}
        <div className="col-span-3">
          <select
            aria-label="Filter memories by category"
            value={selectedCategory}
            onChange={(e) => setSelectedCategory(e.target.value)}
            className="w-full bg-black/60 border border-cyanGlow/30 rounded px-2 py-1.5 text-cyanGlow text-xs focus:outline-none"
          >
            {categories.map((cat) => (
              <option key={cat} value={cat}>
                {cat.toUpperCase()}
              </option>
            ))}
          </select>
        </div>

        {/* New Category Input */}
        <div className="col-span-4 flex items-center gap-2">
          <input
            type="text"
            placeholder="Category (e.g. preferences)"
            value={newCategory}
            onChange={(e) => setNewCategory(e.target.value)}
            className="w-full bg-black/60 border border-cyanGlow/30 rounded px-2.5 py-1.5 text-xs text-white"
          />
        </div>
      </div>

      {/* Create Memory Input */}
      <form onSubmit={handleCreate} className="flex gap-2">
        <input
          type="text"
          placeholder="Add user-approved memory (Passphrase/Key refusal enforced)..."
          value={newContent}
          onChange={(e) => setNewContent(e.target.value)}
          className="flex-1 bg-black/60 border border-cyanGlow/30 rounded px-3 py-1.5 text-xs text-white"
          required
        />
        <button
          type="submit"
          className="flex items-center gap-1 px-4 py-1.5 bg-cyanGlow/20 hover:bg-cyanGlow/30 border border-cyanGlow text-cyanGlow rounded text-xs font-bold transition cursor-pointer"
        >
          <Plus className="w-3.5 h-3.5" /> REMEMBER
        </button>
      </form>

      {/* Memories List */}
      <div className="flex-1 overflow-y-auto space-y-2 border border-cyanGlow/20 rounded p-2 bg-black/30">
        {filtered.length === 0 ? (
          <div className="flex flex-col items-center justify-center p-8 text-steelMuted text-xs">
            Zero stored memories found matching criteria.
          </div>
        ) : (
          filtered.map((item) => (
            <div
              key={item.id}
              className="p-3 rounded bg-black/50 border border-cyanGlow/20 hover:border-cyanGlow/50 flex items-start justify-between text-xs transition"
            >
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="px-1.5 py-0.5 rounded bg-cyanGlow/15 border border-cyanGlow/40 text-cyanGlow text-[10px] font-bold uppercase">
                    {item.category}
                  </span>
                  <span className="text-[10px] text-steelMuted">
                    {new Date(item.created_at).toLocaleString()}
                  </span>
                </div>
                <div className="text-hudText text-xs font-mono">{item.content}</div>
              </div>
              <button
                onClick={() => onDeleteMemory(item.id)}
                className="p-1 rounded text-steelMuted hover:text-crimsonCore transition cursor-pointer ml-3"
                title="Forget memory"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          ))
        )}
      </div>

      {/* True Wipe Modal */}
      {showWipeModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-sm p-4">
          <div className="bg-panelDark border border-crimsonCore/80 rounded p-6 max-w-md w-full space-y-4 font-mono shadow-[0_0_24px_rgba(255,48,72,0.5)]">
            <div className="flex items-center gap-2 text-crimsonCore">
              <AlertCircle className="w-6 h-6 animate-pulse" />
              <h3 className="font-bold text-base uppercase">Irreversible True Wipe</h3>
            </div>
            <p className="text-xs text-hudText">
              Encrypted private vault is preserved. Vault deletion is not implemented. Zero-byte purge of general database records, FTS5 inverted search indices, WAL journal truncation, and VACUUM compaction.
            </p>

            <div className="space-y-2 text-xs">
              <label className="block text-steelMuted">Wipe Scope:</label>
              <select
                value={wipeScope}
                onChange={(e) => setWipeScope(e.target.value as any)}
                className="w-full bg-black/80 border border-crimsonCore/50 rounded px-2.5 py-1.5 text-white"
              >
                <option value="memories_only">Memories & Preferences Only</option>
                <option value="everything">Everything (Memories, Conversations, Knowledge, Audits)</option>
              </select>

              <label className="flex items-center gap-2 pt-2 text-white cursor-pointer">
                <input
                  type="checkbox"
                  checked={deleteBackups}
                  onChange={(e) => setDeleteBackups(e.target.checked)}
                  className="rounded border-crimsonCore/50 bg-black/80 text-crimsonCore"
                />
                <span>Purge all .db backup snapshots from disk</span>
              </label>
            </div>

            <div className="flex justify-end gap-3 pt-3 border-t border-cyanGlow/20">
              <button
                onClick={() => setShowWipeModal(false)}
                className="px-4 py-1.5 rounded border border-steelMuted/40 text-steelMuted hover:text-white text-xs cursor-pointer"
              >
                CANCEL
              </button>
              <button
                onClick={handleExecuteWipe}
                className="px-4 py-1.5 rounded bg-crimsonCore hover:bg-crimsonCore/80 text-white font-bold text-xs cursor-pointer shadow-[0_0_12px_rgba(255,48,72,0.6)]"
              >
                REQUEST T4 WIPE APPROVAL
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
