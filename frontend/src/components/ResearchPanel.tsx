import React, { useState } from "react";
import { AlertCircle, ExternalLink, Globe, Monitor, Search, Sparkles } from "lucide-react";
import { PageMonitor, ResearchQuery } from "../types/hud";

interface ResearchPanelProps {
  queries: ResearchQuery[];
  monitors: PageMonitor[];
  onExecuteSearch: (query: string, type: "search" | "deep" | "summarize" | "youtube") => Promise<void>;
  onCreateMonitor: (url: string, selector?: string, intervalSeconds?: number) => Promise<void>;
}

export const ResearchPanel: React.FC<ResearchPanelProps> = ({
  queries,
  monitors,
  onExecuteSearch,
  onCreateMonitor,
}) => {
  const [activeTab, setActiveTab] = useState<"research" | "monitors">("research");
  const [inputQuery, setInputQuery] = useState("");
  const [researchType, setResearchType] = useState<"search" | "deep" | "summarize" | "youtube">("search");
  const [monitorUrl, setMonitorUrl] = useState("");
  const [monitorSelector, setMonitorSelector] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [selectedQuery, setSelectedQuery] = useState<ResearchQuery | null>(queries[0] || null);

  const handleSearchSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inputQuery.trim()) return;
    setIsLoading(true);
    try {
      await onExecuteSearch(inputQuery.trim(), researchType);
      setInputQuery("");
    } catch (err: any) {
      alert(`Research query failed: ${err.message}`);
    } finally {
      setIsLoading(false);
    }
  };

  const handleCreateMonitor = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!monitorUrl.trim()) return;
    try {
      await onCreateMonitor(monitorUrl.trim(), monitorSelector.trim() || undefined, 300);
      setMonitorUrl("");
      setMonitorSelector("");
    } catch (err: any) {
      alert(`Failed to add monitor: ${err.message}`);
    }
  };

  return (
    <div className="flex flex-col h-full bg-panelDark/80 border border-cyanGlow/30 rounded p-4 font-mono space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-cyanGlow/20 pb-3">
        <div className="flex items-center gap-2">
          <Globe className="w-5 h-5 text-cyanGlow" />
          <h2 className="text-sm font-bold tracking-widest text-white uppercase">
            Web Research Engine // Privacy-Shielded Knowledge Harvester
          </h2>
        </div>
        <div className="flex border border-cyanGlow/30 rounded p-0.5 bg-black/60 text-xs">
          <button
            onClick={() => setActiveTab("research")}
            className={`px-3 py-1 rounded font-bold cursor-pointer transition ${
              activeTab === "research" ? "bg-cyanGlow text-black" : "text-steelMuted hover:text-white"
            }`}
          >
            Research Queries
          </button>
          <button
            onClick={() => setActiveTab("monitors")}
            className={`px-3 py-1 rounded font-bold cursor-pointer transition ${
              activeTab === "monitors" ? "bg-cyanGlow text-black" : "text-steelMuted hover:text-white"
            }`}
          >
            Page Monitors ({monitors.length})
          </button>
        </div>
      </div>

      {activeTab === "research" && (
        <div className="flex-1 flex flex-col space-y-3 overflow-hidden">
          {/* Query left machine privacy indicator */}
          <div className="p-2.5 rounded bg-amber-500/15 border border-amber-500/40 text-amber-300 text-xs flex items-center justify-between">
            <div className="flex items-center gap-2">
              <AlertCircle className="w-4 h-4 text-amber-400 shrink-0" />
              <span>
                <strong>Privacy Shield:</strong> External web queries egress to public search engines. SSRF-hardened with pinned DNS resolution.
              </span>
            </div>
            <span className="text-[10px] px-2 py-0.5 rounded bg-black/60 border border-amber-500/50 uppercase font-bold">
              SSRF Protected
            </span>
          </div>

          {/* Search Bar Form */}
          <form onSubmit={handleSearchSubmit} className="flex gap-2">
            <div className="flex-1 flex items-center bg-black/60 border border-cyanGlow/30 rounded px-3 py-1.5 text-xs">
              <Search className="w-4 h-4 text-steelMuted mr-2" />
              <input
                type="text"
                placeholder="Ask research question, summarize URL, or analyze YouTube video..."
                value={inputQuery}
                onChange={(e) => setInputQuery(e.target.value)}
                className="bg-transparent text-white focus:outline-none w-full text-xs"
                required
              />
            </div>

            <select
              aria-label="Research mode selection"
              value={researchType}
              onChange={(e) => setResearchType(e.target.value as any)}
              className="bg-black/60 border border-cyanGlow/30 rounded px-2.5 py-1.5 text-cyanGlow text-xs focus:outline-none"
            >
              <option value="search">Quick Search</option>
              <option value="deep">Deep Synthesized Report</option>
              <option value="summarize">Web Page Summarize</option>
              <option value="youtube">YouTube Transcript</option>
            </select>

            <button
              type="submit"
              disabled={isLoading}
              className="px-4 py-1.5 bg-cyanGlow/20 hover:bg-cyanGlow/30 border border-cyanGlow text-cyanGlow rounded text-xs font-bold transition cursor-pointer disabled:opacity-50 flex items-center gap-1.5"
            >
              <Sparkles className="w-3.5 h-3.5" />
              {isLoading ? "HARVESTING..." : "RESEARCH"}
            </button>
          </form>

          {/* Research Results Grid */}
          <div className="flex-1 grid grid-cols-12 gap-3 overflow-hidden">
            {/* Past Queries Sidebar */}
            <div className="col-span-4 flex flex-col space-y-2 overflow-y-auto pr-1">
              <span className="text-[10px] text-steelMuted uppercase tracking-widest">History & Reports:</span>
              {queries.length === 0 ? (
                <div className="p-4 text-center text-steelMuted text-xs bg-black/30 rounded border border-cyanGlow/10">
                  No research queries executed yet.
                </div>
              ) : (
                queries.map((q) => (
                  <div
                    key={q.id}
                    onClick={() => setSelectedQuery(q)}
                    className={`p-2.5 rounded border cursor-pointer transition ${
                      selectedQuery?.id === q.id
                        ? "bg-cyanGlow/10 border-cyanGlow"
                        : "bg-black/40 border-cyanGlow/20 hover:border-cyanGlow/40"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] uppercase font-bold text-cyanGlow">{q.type}</span>
                      <span className="text-[10px] text-steelMuted">
                        {new Date(q.timestamp).toLocaleTimeString()}
                      </span>
                    </div>
                    <div className="text-xs text-white truncate mt-1">{q.query}</div>
                    <div className="text-[10px] text-steelMuted mt-0.5">
                      {q.citations.length} citation(s)
                    </div>
                  </div>
                ))
              )}
            </div>

            {/* Selected Query Content & Citations */}
            <div className="col-span-8 flex flex-col bg-black/50 border border-cyanGlow/25 rounded p-3 overflow-y-auto space-y-3">
              {selectedQuery ? (
                <>
                  <div className="border-b border-cyanGlow/20 pb-2">
                    <span className="text-[10px] text-steelMuted uppercase">Research Objective</span>
                    <h3 className="text-xs font-bold text-white mt-0.5">{selectedQuery.query}</h3>
                  </div>

                  {/* Summary Body */}
                  <div className="text-xs text-hudText whitespace-pre-wrap font-mono leading-relaxed">
                    {selectedQuery.summary || "Summary processing..."}
                  </div>

                  {/* Numbered Citations */}
                  {selectedQuery.citations.length > 0 && (
                    <div className="border-t border-cyanGlow/20 pt-2 space-y-1.5">
                      <span className="text-[10px] text-steelMuted uppercase tracking-wider">
                        Numbered Source Citations ({selectedQuery.citations.length})
                      </span>
                      <div className="space-y-1.5">
                        {selectedQuery.citations.map((c) => (
                          <div
                            key={c.index}
                            className="p-2 rounded bg-black/70 border border-cyanGlow/20 text-xs flex items-start justify-between gap-2"
                          >
                            <div>
                              <div className="flex items-center gap-1.5">
                                <span className="px-1.5 py-0.2 rounded bg-cyanGlow/20 text-cyanGlow text-[10px] font-bold">
                                  [{c.index}]
                                </span>
                                <span className="font-semibold text-white">{c.title || c.url}</span>
                              </div>
                              <p className="text-[11px] text-steelMuted mt-1 line-clamp-2">{c.snippet}</p>
                            </div>
                            <a
                              href={c.url}
                              target="_blank"
                              rel="noreferrer"
                              className="p-1 rounded text-cyanGlow hover:text-white shrink-0"
                              title="Open verified source link"
                            >
                              <ExternalLink className="w-3.5 h-3.5" />
                            </a>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </>
              ) : (
                <div className="flex-1 flex items-center justify-center text-steelMuted text-xs">
                  Select a research report from history or enter a new query.
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {activeTab === "monitors" && (
        <div className="flex-1 flex flex-col space-y-3 overflow-hidden">
          {/* Create Monitor Form */}
          <form onSubmit={handleCreateMonitor} className="p-3 bg-black/40 border border-cyanGlow/25 rounded space-y-2">
            <span className="text-xs font-bold text-cyanGlow uppercase">Deploy Web Page Change Monitor</span>
            <div className="grid grid-cols-12 gap-2 text-xs">
              <input
                type="url"
                placeholder="URL to monitor (e.g. https://example.com/status)"
                value={monitorUrl}
                onChange={(e) => setMonitorUrl(e.target.value)}
                className="col-span-7 bg-black/60 border border-cyanGlow/30 rounded px-2.5 py-1.5 text-white"
                required
              />
              <input
                type="text"
                placeholder="Optional CSS selector"
                value={monitorSelector}
                onChange={(e) => setMonitorSelector(e.target.value)}
                className="col-span-3 bg-black/60 border border-cyanGlow/30 rounded px-2.5 py-1.5 text-white"
              />
              <button
                type="submit"
                className="col-span-2 flex items-center justify-center gap-1 bg-cyanGlow/20 hover:bg-cyanGlow/30 border border-cyanGlow text-cyanGlow rounded font-bold transition cursor-pointer"
              >
                <Monitor className="w-3.5 h-3.5" /> DEPLOY
              </button>
            </div>
          </form>

          {/* Monitors Table */}
          <div className="flex-1 overflow-y-auto border border-cyanGlow/20 rounded bg-black/30">
            {monitors.length === 0 ? (
              <div className="p-8 text-center text-steelMuted text-xs">
                Zero active page monitors. Add a URL above to track content updates automatically.
              </div>
            ) : (
              <table className="w-full text-left text-xs">
                <thead className="bg-panelDark/90 border-b border-cyanGlow/20 text-steelMuted text-[10px] uppercase">
                  <tr>
                    <th className="py-2 px-3">Target URL</th>
                    <th className="py-2 px-3">Selector</th>
                    <th className="py-2 px-3">Interval</th>
                    <th className="py-2 px-3">Last Checked</th>
                    <th className="py-2 px-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-cyanGlow/10 font-mono">
                  {monitors.map((m) => (
                    <tr key={m.id} className="hover:bg-cyanGlow/5 transition">
                      <td className="py-2.5 px-3 text-hudText truncate max-w-xs">{m.url}</td>
                      <td className="py-2.5 px-3 text-steelMuted">{m.selector || "— (full page)"}</td>
                      <td className="py-2.5 px-3 text-steelMuted">{m.check_interval_seconds}s</td>
                      <td className="py-2.5 px-3 text-steelMuted">
                        {m.last_checked_at ? new Date(m.last_checked_at).toLocaleTimeString() : "Pending"}
                      </td>
                      <td className="py-2.5 px-3">
                        <span
                          className={`text-[10px] font-bold uppercase px-1.5 py-0.5 rounded border ${
                            m.status === "active"
                              ? "bg-emerald-500/20 text-emerald-400 border-emerald-500/50"
                              : "bg-amber-500/20 text-amber-400 border-amber-500/50"
                          }`}
                        >
                          {m.status}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
