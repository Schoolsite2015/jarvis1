import React, { useMemo, useState } from "react";
import { AlertTriangle, Download, FileText, Filter, Search, ShieldCheck } from "lucide-react";
import { AuditEntry } from "../types/hud";

interface AuditViewerPanelProps {
  entries: AuditEntry[];
}

export const AuditViewerPanel: React.FC<AuditViewerPanelProps> = ({ entries }) => {
  const [selectedTier, setSelectedTier] = useState<string>("ALL");
  const [selectedStatus, setSelectedStatus] = useState<string>("ALL");
  const [searchQuery, setSearchQuery] = useState<string>("");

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

  const exportJSON = () => {
    const dataStr = "data:text/json;charset=utf-8," + encodeURIComponent(JSON.stringify(filteredEntries, null, 2));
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
    const csvContent = "data:text/csv;charset=utf-8," + [headers.join(","), ...rows.map((r) => r.join(","))].join("\n");
    const dlAnchor = document.createElement("a");
    dlAnchor.setAttribute("href", encodeURI(csvContent));
    dlAnchor.setAttribute("download", `jarvis-audit-export-${Date.now()}.csv`);
    dlAnchor.click();
  };

  const getTierBadge = (tier: string) => {
    switch (tier) {
      case "T4":
        return "bg-crimsonCore/20 text-crimsonCore border-crimsonCore/50";
      case "T3":
        return "bg-amber-500/20 text-amber-400 border-amber-500/50";
      case "T2":
        return "bg-cyanGlow/20 text-cyanGlow border-cyanGlow/50";
      default:
        return "bg-slate-700/20 text-slate-300 border-slate-600/50";
    }
  };

  return (
    <div className="flex flex-col h-full bg-panelDark/80 border border-cyanGlow/30 rounded p-4 font-mono space-y-4">
      {/* Top Header & Export Controls */}
      <div className="flex items-center justify-between border-b border-cyanGlow/20 pb-3">
        <div className="flex items-center gap-2">
          <ShieldCheck className="w-5 h-5 text-cyanGlow" />
          <h2 className="text-sm font-bold tracking-widest text-white uppercase">
            Append-Only Audit Ledger // Security Telemetry
          </h2>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={exportJSON}
            className="flex items-center gap-1 px-3 py-1 bg-black/60 border border-cyanGlow/40 rounded text-cyanGlow hover:bg-cyanGlow/20 text-xs transition cursor-pointer"
          >
            <Download className="w-3.5 h-3.5" />
            JSON
          </button>
          <button
            onClick={exportCSV}
            className="flex items-center gap-1 px-3 py-1 bg-black/60 border border-cyanGlow/40 rounded text-cyanGlow hover:bg-cyanGlow/20 text-xs transition cursor-pointer"
          >
            <FileText className="w-3.5 h-3.5" />
            CSV
          </button>
        </div>
      </div>

      {/* Filter Toolbar */}
      <div className="grid grid-cols-12 gap-3 bg-black/50 border border-cyanGlow/20 rounded p-3 text-xs">
        <div className="col-span-6 flex items-center bg-black/70 border border-cyanGlow/30 rounded px-2.5 py-1.5">
          <Search className="w-3.5 h-3.5 text-steelMuted mr-2" />
          <input
            type="text"
            placeholder="Search action, parameters, or details..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="bg-transparent text-white focus:outline-none w-full placeholder-steelMuted/60 text-xs"
          />
        </div>

        <div className="col-span-3 flex items-center gap-1.5">
          <Filter className="w-3.5 h-3.5 text-steelMuted" />
          <select
            value={selectedTier}
            onChange={(e) => setSelectedTier(e.target.value)}
            className="bg-black/70 border border-cyanGlow/30 rounded px-2 py-1.5 text-cyanGlow text-xs w-full focus:outline-none"
          >
            <option value="ALL">All Risk Tiers</option>
            <option value="T0">T0 (Read-Only)</option>
            <option value="T1">T1 (Low-Risk)</option>
            <option value="T2">T2 (State Modifying)</option>
            <option value="T3">T3 (External Side-Effect)</option>
            <option value="T4">T4 (High Impact)</option>
          </select>
        </div>

        <div className="col-span-3 flex items-center">
          <select
            value={selectedStatus}
            onChange={(e) => setSelectedStatus(e.target.value)}
            className="bg-black/70 border border-cyanGlow/30 rounded px-2 py-1.5 text-cyanGlow text-xs w-full focus:outline-none"
          >
            <option value="ALL">All Statuses</option>
            <option value="completed">Completed</option>
            <option value="pending">Pending</option>
            <option value="denied">Denied</option>
            <option value="halted">Halted</option>
          </select>
        </div>
      </div>

      {/* Audit Log Table */}
      <div className="flex-1 overflow-y-auto border border-cyanGlow/20 rounded bg-black/40">
        {filteredEntries.length === 0 ? (
          <div className="flex flex-col items-center justify-center p-8 text-steelMuted text-xs">
            Zero audit events matching filter criteria.
          </div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead className="bg-panelDark/90 border-b border-cyanGlow/20 text-steelMuted sticky top-0 uppercase tracking-wider text-[10px]">
              <tr>
                <th className="py-2 px-3">Timestamp</th>
                <th className="py-2 px-2">Tier</th>
                <th className="py-2 px-3">Action</th>
                <th className="py-2 px-2">Status</th>
                <th className="py-2 px-3">Audit Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-cyanGlow/10">
              {filteredEntries.map((entry) => {
                const isTainted = (entry.details || "").toLowerCase().includes("tainted");
                return (
                  <tr key={entry.id} className="hover:bg-cyanGlow/5 transition">
                    <td className="py-2 px-3 text-[11px] text-steelMuted whitespace-nowrap">
                      {new Date(entry.timestamp).toLocaleTimeString()}
                    </td>
                    <td className="py-2 px-2 whitespace-nowrap">
                      <span className={`px-1.5 py-0.5 rounded border text-[10px] font-bold ${getTierBadge(entry.tier)}`}>
                        {entry.tier}
                      </span>
                    </td>
                    <td className="py-2 px-3 text-white font-semibold flex items-center gap-1.5">
                      {entry.action}
                      {isTainted && (
                        <span
                          title="Executed during a tainted untrusted turn"
                          className="px-1 py-0.2 rounded bg-amber-500/20 text-amber-300 border border-amber-500/40 text-[9px] flex items-center gap-0.5"
                        >
                          <AlertTriangle className="w-2.5 h-2.5" />
                          TAINTED
                        </span>
                      )}
                    </td>
                    <td className="py-2 px-2 whitespace-nowrap">
                      <span
                        className={`text-[10px] font-bold uppercase ${
                          entry.status === "completed"
                            ? "text-emerald-400"
                            : entry.status === "denied"
                            ? "text-crimsonCore"
                            : "text-amber-400"
                        }`}
                      >
                        {entry.status}
                      </span>
                    </td>
                    <td className="py-2 px-3 text-hudText text-[11px] font-mono break-all">
                      {entry.details || "—"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
};
