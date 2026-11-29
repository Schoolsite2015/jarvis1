import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowUp,
  ChevronDown,
  ChevronRight,
  Download,
  FileText,
  Search,
  ShieldCheck,
} from "lucide-react";
import { AuditEntry } from "../types/hud";
import { Button, Chip, EmptyState, Input, Select } from "./ui";
import {
  formatKolkataAbsolute,
  formatKolkataDayHeading,
  formatKolkataRelative,
  formatSentenceCaseTag,
} from "../utils/format";

interface AuditViewerPanelProps {
  entries: AuditEntry[];
}

const TIER_OPTIONS = [
  { value: "ALL", label: "All risk tiers" },
  { value: "T0", label: "T0 (Read-only)" },
  { value: "T1", label: "T1 (Low-risk)" },
  { value: "T2", label: "T2 (State modifying)" },
  { value: "T3", label: "T3 (External side-effect)" },
  { value: "T4", label: "T4 (High impact)" },
];

const STATUS_OPTIONS = [
  { value: "ALL", label: "All statuses" },
  { value: "completed", label: "Completed" },
  { value: "pending", label: "Pending" },
  { value: "denied", label: "Denied" },
  { value: "halted", label: "Halted" },
];

export const AuditViewerPanel: React.FC<AuditViewerPanelProps> = ({ entries }) => {
  const [selectedTier, setSelectedTier] = useState<string>("ALL");
  const [selectedStatus, setSelectedStatus] = useState<string>("ALL");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [expandedIds, setExpandedIds] = useState<Record<string, boolean>>({});
  const [hasNewActivity, setHasNewActivity] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);
  const prevCountRef = useRef(entries.length);

  useEffect(() => {
    if (entries.length > prevCountRef.current) {
      const el = scrollRef.current;
      if (el && el.scrollTop > 24) {
        setHasNewActivity(true);
      }
    }
    prevCountRef.current = entries.length;
  }, [entries.length]);

  const filteredEntries = useMemo(() => {
    return entries.filter((item) => {
      if (selectedTier !== "ALL" && item.tier !== selectedTier) return false;
      if (selectedStatus !== "ALL" && item.status !== selectedStatus) return false;
      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase();
        const matchAction = item.action.toLowerCase().includes(q);
        const matchDetails = (item.details || "").toLowerCase().includes(q);
        if (!matchAction && !matchDetails) return false;
      }
      return true;
    });
  }, [entries, selectedTier, selectedStatus, searchQuery]);

  const groupedByDay = useMemo(() => {
    const groups: { day: string; items: AuditEntry[] }[] = [];
    for (const item of filteredEntries) {
      const heading = formatKolkataDayHeading(item.timestamp);
      const last = groups[groups.length - 1];
      if (!last || last.day !== heading) {
        groups.push({ day: heading, items: [item] });
      } else {
        last.items.push(item);
      }
    }
    return groups;
  }, [filteredEntries]);

  const exportJSON = () => {
    const dataStr =
      "data:text/json;charset=utf-8," +
      encodeURIComponent(JSON.stringify(filteredEntries, null, 2));
    const dlAnchor = document.createElement("a");
    dlAnchor.setAttribute("href", dataStr);
    dlAnchor.setAttribute("download", `jarvis-audit-export-${Date.now()}.json`);
    dlAnchor.click();
  };

  const exportCSV = () => {
    const headers = ["id", "timestamp", "tier", "action", "status", "details"];
    const rows = filteredEntries.map((e) => [
      e.id,
      e.timestamp,
      e.tier,
      `"${e.action.replace(/"/g, '""')}"`,
      e.status,
      `"${(e.details || "").replace(/"/g, '""')}"`,
    ]);
    const csvContent =
      "data:text/csv;charset=utf-8," +
      [headers.join(","), ...rows.map((r) => r.join(","))].join("\n");
    const dlAnchor = document.createElement("a");
    dlAnchor.setAttribute("href", encodeURI(csvContent));
    dlAnchor.setAttribute("download", `jarvis-audit-export-${Date.now()}.csv`);
    dlAnchor.click();
  };

  const getTierTone = (tier: string): "danger" | "warning" | "accent" | "neutral" => {
    switch (tier) {
      case "T4":
        return "danger";
      case "T3":
        return "warning";
      case "T2":
        return "accent";
      default:
        return "neutral";
    }
  };

  const toggleExpand = (id: string) => {
    setExpandedIds((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const jumpToNewest = () => {
    if (scrollRef.current) {
      scrollRef.current.scrollTo({ top: 0, behavior: "smooth" });
    }
    setHasNewActivity(false);
  };

  return (
    <div className="flex flex-col h-full overflow-hidden space-y-4">
      {/* Header & Exports */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3 shrink-0">
        <div className="flex items-center gap-2.5">
          <ShieldCheck className="w-5 h-5 text-text-2" aria-hidden="true" />
          <div>
            <h2 className="text-sm font-semibold text-text">Audit log & security ledger</h2>
            <p className="text-xs text-text-3">Append-only local action history (Asia/Kolkata)</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="secondary" size="sm" onClick={exportJSON} className="gap-1.5">
            <Download size={13} aria-hidden="true" />
            JSON
          </Button>
          <Button variant="secondary" size="sm" onClick={exportCSV} className="gap-1.5">
            <FileText size={13} aria-hidden="true" />
            CSV
          </Button>
        </div>
      </div>

      {/* Filter Toolbar */}
      <div className="grid grid-cols-1 md:grid-cols-12 gap-3 shrink-0">
        <div className="md:col-span-6">
          <Input
            placeholder="Search action, parameters, or details..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            leadingIcon={<Search size={15} />}
            aria-label="Search audit events"
          />
        </div>
        <div className="md:col-span-3">
          <Select
            ariaLabel="Filter by risk tier"
            value={selectedTier}
            onChange={setSelectedTier}
            options={TIER_OPTIONS}
          />
        </div>
        <div className="md:col-span-3">
          <Select
            ariaLabel="Filter by status"
            value={selectedStatus}
            onChange={setSelectedStatus}
            options={STATUS_OPTIONS}
          />
        </div>
      </div>

      {hasNewActivity && (
        <div className="flex justify-center shrink-0">
          <Button variant="primary" size="sm" onClick={jumpToNewest} className="gap-1.5">
            <ArrowUp size={13} aria-hidden="true" />
            New activity
          </Button>
        </div>
      )}

      {/* Day-grouped Audit Log */}
      {filteredEntries.length === 0 ? (
        <EmptyState
          icon={<ShieldCheck size={22} />}
          title="Zero audit events matching filter criteria"
          help="Tool executions, approvals, and denials are recorded here automatically."
          className="flex-1 flex flex-col justify-center"
        />
      ) : (
        <div
          ref={scrollRef}
          className="flex-1 overflow-y-auto min-h-0 rounded-[20px] bg-surface-2 border border-line [box-shadow:var(--shadow-card)]"
        >
          <div className="divide-y divide-line">
            {groupedByDay.map((group) => (
              <div key={group.day}>
                <div className="sticky top-0 z-10 px-4 py-2 bg-surface-2 border-b border-line text-xs font-semibold text-text-2">
                  {group.day}
                </div>
                <div className="divide-y divide-line">
                  {group.items.map((entry) => {
                    const isTainted = (entry.details || "").toLowerCase().includes("tainted");
                    const isExpanded = !!expandedIds[entry.id];
                    return (
                      <div key={entry.id} className="px-4 py-3 hover:bg-surface-2/60 transition-colors">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-2 min-w-0">
                            <button
                              type="button"
                              onClick={() => toggleExpand(entry.id)}
                              aria-expanded={isExpanded}
                              aria-label={`Toggle details for ${entry.action}`}
                              className="p-0.5 text-text-3 hover:text-text cursor-pointer"
                            >
                              {isExpanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                            </button>
                            <Chip tone={getTierTone(entry.tier)}>{entry.tier}</Chip>
                            <span className="font-semibold text-sm text-text">{entry.action}</span>
                            {isTainted && (
                              <Chip
                                tone="warning"
                                icon={<AlertTriangle size={12} />}
                                title="Executed during a tainted untrusted turn"
                              >
                                Tainted
                              </Chip>
                            )}
                          </div>

                          <div className="flex items-center gap-3 text-xs shrink-0">
                            <Chip
                              tone={
                                entry.status === "completed"
                                  ? "success"
                                  : entry.status === "denied"
                                  ? "danger"
                                  : "warning"
                              }
                            >
                              {formatSentenceCaseTag(entry.status)}
                            </Chip>
                            <time
                              className="text-text-3 font-mono"
                              title={formatKolkataAbsolute(entry.timestamp)}
                            >
                              {formatKolkataRelative(entry.timestamp)}
                            </time>
                          </div>
                        </div>

                        {!isExpanded && entry.details && (
                          <p className="mt-1 pl-6 text-xs text-text-3 font-mono truncate">
                            {entry.details}
                          </p>
                        )}
                        {isExpanded && (
                          <pre className="mt-2 ml-6 p-3 rounded-[10px] bg-surface-2 border border-line text-xs font-mono text-text-2 whitespace-pre-wrap break-all">
                            {entry.details || "No extra details logged."}
                          </pre>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
