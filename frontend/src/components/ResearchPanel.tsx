import React, { useMemo, useState } from "react";
import {
  CheckCircle2,
  Clock,
  ExternalLink,
  Globe,
  Monitor,
  Search,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { PageMonitor, ResearchQuery } from "../types/hud";
import { Banner, Button, Card, Chip, EmptyState, Input, Select, Tabs } from "./ui";
import { PageHeader } from "./PageHeader";
import { COPY } from "../copy";
import { formatKolkataAbsolute, formatKolkataRelative, formatSentenceCaseTag } from "../utils/format";

interface ResearchPanelProps {
  queries: ResearchQuery[];
  monitors: PageMonitor[];
  onExecuteSearch: (query: string, type: "search" | "deep" | "summarize" | "youtube") => Promise<void>;
  onCreateMonitor: (url: string, selector?: string, intervalSeconds?: number) => Promise<void>;
}

const MODE_OPTIONS = [
  { value: "search", label: "Quick Search" },
  { value: "deep", label: "Deep Synthesized Report" },
  { value: "summarize", label: "Web Page Summarize" },
  { value: "youtube", label: "YouTube Transcript" },
];

function extractDomain(url: string): string {
  try {
    return new URL(url).hostname;
  } catch {
    return url;
  }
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
  const [historyFilter, setHistoryFilter] = useState("");
  const [monitorUrl, setMonitorUrl] = useState("");
  const [monitorSelector, setMonitorSelector] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(queries[0]?.id ?? null);

  const selectedQuery = useMemo(() => {
    if (!queries.length) return null;
    if (selectedId) {
      const match = queries.find((q) => q.id === selectedId);
      if (match) return match;
    }
    return queries[0];
  }, [queries, selectedId]);

  const filteredQueries = useMemo(() => {
    const q = historyFilter.trim().toLowerCase();
    if (!q) return queries;
    return queries.filter(
      (item) =>
        item.query.toLowerCase().includes(q) ||
        item.summary.toLowerCase().includes(q) ||
        item.type.toLowerCase().includes(q)
    );
  }, [queries, historyFilter]);

  const handleSearchSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!inputQuery.trim()) return;
    setIsLoading(true);
    setErrorMsg(null);
    try {
      await onExecuteSearch(inputQuery.trim(), researchType);
      setInputQuery("");
    } catch (err: any) {
      setErrorMsg(`Research query failed: ${err?.message || "Unknown error"}`);
    } finally {
      setIsLoading(false);
    }
  };

  const handleCreateMonitor = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!monitorUrl.trim()) return;
    setErrorMsg(null);
    try {
      await onCreateMonitor(monitorUrl.trim(), monitorSelector.trim() || undefined, 300);
      setMonitorUrl("");
      setMonitorSelector("");
    } catch (err: any) {
      setErrorMsg(`Failed to add monitor: ${err?.message || "Unknown error"}`);
    }
  };

  return (
    <div className="flex flex-col h-full overflow-hidden">
      <PageHeader
        title={COPY.pages.research.title}
        subtitle={`Web Research Engine · ${COPY.pages.research.subtitle}`}
        tabs={
          <Tabs
            activeId={activeTab}
            onChange={(id) => setActiveTab(id as "research" | "monitors")}
            ariaLabel="Research sections"
            items={[
              { id: "research", label: "Research Queries", icon: <Globe size={15} />, badge: queries.length },
              { id: "monitors", label: "Page Monitors", icon: <Monitor size={15} />, badge: monitors.length },
            ]}
          />
        }
      />

      <div className="flex-1 overflow-y-auto px-6 py-5">
        <div className="max-w-[1440px] mx-auto space-y-5">
          <Banner
            tone="warning"
            action={
              <Chip tone="warning" icon={<ShieldCheck size={12} />}>
                SSRF protected
              </Chip>
            }
          >
            <span>
              <strong>Privacy Shield:</strong> External web queries egress to public search engines.
              SSRF-hardened with pinned DNS resolution.
            </span>
          </Banner>

          {errorMsg && (
            <Banner
              tone="danger"
              role="alert"
              action={
                <Button size="sm" variant="ghost" onClick={() => setErrorMsg(null)}>
                  Dismiss
                </Button>
              }
            >
              {errorMsg}
            </Banner>
          )}

          {activeTab === "research" && (
            <div className="space-y-5">
              {/* Query Composer */}
              <Card>
                <form
                  onSubmit={handleSearchSubmit}
                  className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end"
                >
                  <div className="md:col-span-7">
                    <Input
                      label="Query or URL"
                      placeholder="Ask a research question, summarize URL, or analyze YouTube video..."
                      value={inputQuery}
                      onChange={(e) => setInputQuery(e.target.value)}
                      leadingIcon={<Search size={15} />}
                      required
                    />
                  </div>
                  <div className="md:col-span-3">
                    <Select
                      label="Research mode"
                      ariaLabel="Research mode selection"
                      value={researchType}
                      onChange={(val) =>
                        setResearchType(val as "search" | "deep" | "summarize" | "youtube")
                      }
                      options={MODE_OPTIONS}
                    />
                  </div>
                  <div className="md:col-span-2">
                    <Button
                      type="submit"
                      variant="primary"
                      disabled={isLoading}
                      className="w-full gap-1.5 h-10"
                    >
                      <Sparkles size={15} aria-hidden="true" />
                      <span>{isLoading ? "Harvesting..." : "Research"}</span>
                    </Button>
                  </div>
                </form>
              </Card>

              {/* Results Grid */}
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
                {/* History Rail */}
                <div className="lg:col-span-4 space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <h2 className="text-xs font-medium text-text-3">History &amp; reports</h2>
                    <span className="text-xs font-mono tabular-nums text-text-3">
                      {filteredQueries.length} saved
                    </span>
                  </div>

                  {queries.length > 0 && (
                    <Input
                      aria-label="Search research history"
                      placeholder="Filter saved reports..."
                      value={historyFilter}
                      onChange={(e) => setHistoryFilter(e.target.value)}
                      leadingIcon={<Search size={14} />}
                    />
                  )}

                  {filteredQueries.length === 0 ? (
                    <EmptyState
                      icon={<Search size={20} />}
                      title="No reports here"
                      help={
                        queries.length === 0
                          ? COPY.pages.research.emptyHistoryHelp
                          : "No saved reports match your filter."
                      }
                    />
                  ) : (
                    <div className="space-y-2 max-h-[520px] overflow-y-auto pr-1">
                      {filteredQueries.map((q) => {
                        const active = selectedQuery?.id === q.id;
                        return (
                          <button
                            key={q.id}
                            type="button"
                            onClick={() => setSelectedId(q.id)}
                            className={`w-full text-left rounded-[16px] border p-3.5 transition-colors cursor-pointer space-y-1.5 ${
                              active
                                ? "bg-surface-3 border-line-strong"
                                : "bg-surface-2 border-line hover:bg-surface-3/60"
                            }`}
                          >
                            <div className="flex items-center justify-between gap-2">
                              <Chip>{formatSentenceCaseTag(q.type)}</Chip>
                              <time
                                className="text-xs text-text-3 font-mono tabular-nums"
                                title={formatKolkataAbsolute(q.timestamp)}
                              >
                                {formatKolkataRelative(q.timestamp)}
                              </time>
                            </div>
                            <p className="text-sm font-medium text-text truncate">{q.query}</p>
                            <p className="text-xs text-text-3 tabular-nums">
                              {q.citations.length} {q.citations.length === 1 ? "source" : "sources"}
                            </p>
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>

                {/* Selected Findings & Citations */}
                <div className="lg:col-span-8">
                  {selectedQuery ? (
                    <Card className="space-y-4">
                      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-line pb-3">
                        <div className="space-y-1 min-w-0">
                          <span className="text-xs text-text-3">Research objective</span>
                          <h3 className="font-display text-base font-semibold text-text break-words">
                            {selectedQuery.query}
                          </h3>
                        </div>
                        <div className="flex flex-wrap items-center gap-2">
                          <Chip tone={selectedQuery.summary ? "success" : "warning"}>
                            {selectedQuery.summary ? (
                              <>
                                <CheckCircle2 size={12} />
                                Completed
                              </>
                            ) : (
                              <>
                                <Clock size={12} />
                                Processing
                              </>
                            )}
                          </Chip>
                          {selectedQuery.left_machine && (
                            <Chip tone="warning">External search used</Chip>
                          )}
                        </div>
                      </div>

                      {/* Real Progress / Provenance Metadata Row */}
                      <div className="flex flex-wrap items-center gap-4 text-xs text-text-3 border-b border-line pb-3">
                        <span>Mode: {formatSentenceCaseTag(selectedQuery.type)}</span>
                        <span title={formatKolkataAbsolute(selectedQuery.timestamp)}>
                          Recorded: {formatKolkataAbsolute(selectedQuery.timestamp)}
                        </span>
                        <span className="font-mono tabular-nums">
                          {selectedQuery.citations.length} verified citations
                        </span>
                      </div>

                      {/* Findings Summary */}
                      <div className="rounded-[14px] bg-surface-1 border border-line p-4 text-sm text-text whitespace-pre-wrap leading-relaxed">
                        {selectedQuery.summary || "Summary processing..."}
                      </div>

                      {/* Numbered Source Citations */}
                      {selectedQuery.citations.length > 0 && (
                        <div className="space-y-2.5 pt-1">
                          <h4 className="text-xs font-medium text-text-3">
                            Numbered source citations ({selectedQuery.citations.length})
                          </h4>
                          <div className="space-y-2">
                            {selectedQuery.citations.map((c) => {
                              const domain = extractDomain(c.url);
                              return (
                                <div
                                  key={c.index}
                                  className="rounded-[14px] bg-surface-1 border border-line p-3.5 flex items-start justify-between gap-3"
                                >
                                  <div className="space-y-1 min-w-0">
                                    <div className="flex flex-wrap items-center gap-2">
                                      <span className="inline-flex items-center px-2 py-0.5 rounded-full bg-surface-3 border border-line-strong text-xs font-mono tabular-nums text-text">
                                        [{c.index}]
                                      </span>
                                      <span className="text-sm font-medium text-text break-words">
                                        {c.title || c.url}
                                      </span>
                                    </div>
                                    <p className="text-xs font-mono text-text-3 truncate">{domain}</p>
                                    {c.snippet && (
                                      <p className="text-xs text-text-2 line-clamp-2 leading-relaxed">
                                        {c.snippet}
                                      </p>
                                    )}
                                  </div>
                                  <a
                                    href={c.url}
                                    target="_blank"
                                    rel="noreferrer"
                                    title="Open verified source link"
                                    aria-label={`Open verified source link ${c.index}`}
                                    className="inline-flex items-center justify-center w-8 h-8 rounded-full border border-line bg-surface-2 text-text-2 hover:text-text hover:border-line-strong shrink-0 transition-colors"
                                  >
                                    <ExternalLink size={14} />
                                  </a>
                                </div>
                              );
                            })}
                          </div>
                        </div>
                      )}
                    </Card>
                  ) : (
                    <EmptyState
                      icon={<Globe size={22} />}
                      title={COPY.pages.research.emptyTitle}
                      help={COPY.pages.research.emptyHelp}
                    />
                  )}
                </div>
              </div>
            </div>
          )}

          {activeTab === "monitors" && (
            <div className="space-y-5">
              <Card title="Deploy web page change monitor">
                <form
                  onSubmit={handleCreateMonitor}
                  className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end"
                >
                  <div className="md:col-span-7">
                    <Input
                      type="url"
                      label="Page URL"
                      placeholder="https://example.com/status"
                      value={monitorUrl}
                      onChange={(e) => setMonitorUrl(e.target.value)}
                      required
                    />
                  </div>
                  <div className="md:col-span-3">
                    <Input
                      type="text"
                      label="Optional CSS selector"
                      placeholder="e.g. .status-badge"
                      value={monitorSelector}
                      onChange={(e) => setMonitorSelector(e.target.value)}
                    />
                  </div>
                  <div className="md:col-span-2">
                    <Button type="submit" variant="primary" className="w-full gap-1.5 h-10">
                      <Monitor size={15} aria-hidden="true" />
                      <span>Deploy</span>
                    </Button>
                  </div>
                </form>
              </Card>

              {monitors.length === 0 ? (
                <EmptyState
                  icon={<Monitor size={22} />}
                  title="No active page monitors"
                  help="Add a URL above to track content updates automatically."
                />
              ) : (
                <div className="rounded-[18px] bg-surface-2 border border-line overflow-hidden">
                  <div className="overflow-x-auto max-h-[460px] overflow-y-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-surface-1 border-b border-line text-text-3">
                        <tr>
                          <th className="py-2.5 px-4 font-medium">Target URL</th>
                          <th className="py-2.5 px-4 font-medium">Selector</th>
                          <th className="py-2.5 px-4 font-medium">Interval</th>
                          <th className="py-2.5 px-4 font-medium">Last checked</th>
                          <th className="py-2.5 px-4 font-medium">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-line">
                        {monitors.map((m) => (
                          <tr key={m.id} className="hover:bg-surface-1/60 transition-colors">
                            <td className="py-2.5 px-4 text-text font-mono truncate max-w-xs">
                              {m.url}
                            </td>
                            <td className="py-2.5 px-4 text-text-2 font-mono">
                              {m.selector || "Full page"}
                            </td>
                            <td className="py-2.5 px-4 text-text-2 font-mono tabular-nums">
                              {m.check_interval_seconds}s
                            </td>
                            <td className="py-2.5 px-4 text-text-2">
                              {m.last_checked_at ? (
                                <span title={formatKolkataAbsolute(m.last_checked_at)}>
                                  {formatKolkataRelative(m.last_checked_at)}
                                </span>
                              ) : (
                                "Pending"
                              )}
                            </td>
                            <td className="py-2.5 px-4">
                              <Chip tone={m.status === "active" ? "success" : "warning"}>
                                {formatSentenceCaseTag(m.status)}
                              </Chip>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
