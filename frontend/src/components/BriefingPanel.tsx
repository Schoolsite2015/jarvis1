import React, { useEffect, useState } from "react";
import {
  Calendar,
  CloudSun,
  Cpu,
  GraduationCap,
  Info,
  ListTodo,
  Moon,
  RefreshCw,
  Sparkles,
  Sun,
} from "lucide-react";
import { api } from "../api/client";
import { BriefingReport } from "../types/hud";
import { Banner, Button, Card, Chip, EmptyState, Tabs } from "./ui";
import { formatKolkataAbsolute } from "../utils/format";

export const BriefingPanel: React.FC = () => {
  const [activeType, setActiveType] = useState<"morning" | "evening">("morning");
  const [morningReport, setMorningReport] = useState<BriefingReport | null>(null);
  const [eveningReport, setEveningReport] = useState<BriefingReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadBriefings = async () => {
    setLoading(true);
    setError(null);
    try {
      const [m, e] = await Promise.all([
        api.getMorningBriefing().catch(() => null),
        api.getEveningBriefing().catch(() => null),
      ]);
      setMorningReport(m);
      setEveningReport(e);
    } catch (err: any) {
      setError(err.message || "Failed to load briefings.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadBriefings();
  }, []);

  const handleGenerateOnDemand = async (type: "morning" | "evening") => {
    setGenerating(true);
    setError(null);
    try {
      const res = await api.generateBriefing(type);
      if (type === "morning") setMorningReport(res);
      else setEveningReport(res);
    } catch (err: any) {
      setError(err.message || `Failed to generate ${type} briefing.`);
    } finally {
      setGenerating(false);
    }
  };

  const currentReport = activeType === "morning" ? morningReport : eveningReport;

  const getSectionIcon = (key: string) => {
    switch (key) {
      case "weather":
        return <CloudSun className="w-4 h-4 text-warning" aria-hidden="true" />;
      case "tasks":
        return <ListTodo className="w-4 h-4 text-success" aria-hidden="true" />;
      case "schedule":
        return <Calendar className="w-4 h-4 text-text-2" aria-hidden="true" />;
      case "academics":
      case "study":
        return <GraduationCap className="w-4 h-4 text-text" aria-hidden="true" />;
      case "telemetry":
        return <Cpu className="w-4 h-4 text-danger" aria-hidden="true" />;
      default:
        return <Cpu className="w-4 h-4 text-text-3" aria-hidden="true" />;
    }
  };

  return (
    <div className="flex flex-col h-full overflow-y-auto space-y-5 p-1">
      {/* Header & Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="p-2.5 rounded-[12px] bg-surface-2 border border-line text-warning">
            {activeType === "morning" ? <Sun className="w-5 h-5" /> : <Moon className="w-5 h-5" />}
          </div>
          <div>
            <h2 className="font-display text-lg font-bold text-text">
              Daily briefings & situational summary
            </h2>
            <p className="text-xs text-text-3">
              Aggregated local status with explicit source citations
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <Tabs
            activeId={activeType}
            onChange={(id) => setActiveType(id as "morning" | "evening")}
            ariaLabel="Briefing time of day"
            items={[
              { id: "morning", label: "Morning", icon: <Sun size={14} /> },
              { id: "evening", label: "Evening", icon: <Moon size={14} /> },
            ]}
          />

          <Button
            variant="primary"
            size="sm"
            onClick={() => handleGenerateOnDemand(activeType)}
            disabled={generating}
            className="gap-1.5"
          >
            <Sparkles size={14} className={generating ? "animate-spin" : ""} aria-hidden="true" />
            Generate now
          </Button>

          <Button
            variant="secondary"
            size="sm"
            onClick={loadBriefings}
            disabled={loading}
            aria-label="Refresh briefings"
          >
            <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
          </Button>
        </div>
      </div>

      {error && (
        <Banner
          tone="danger"
          action={
            <Button variant="ghost" size="sm" onClick={() => setError(null)}>
              Dismiss
            </Button>
          }
        >
          {error}
        </Banner>
      )}

      {currentReport ? (
        <div className="space-y-5">
          <Card className="p-4 flex flex-wrap items-center justify-between gap-3 text-xs">
            <div>
              <span className="text-text-3">Date & time: </span>
              <span className="font-medium text-text">
                {formatKolkataAbsolute(currentReport.date)}
              </span>
            </div>
            <div>
              <span className="text-text-3">Report ID: </span>
              <code className="font-mono text-text-2">{currentReport.id}</code>
            </div>
          </Card>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {Object.entries(currentReport.sections || {}).map(([key, sec]) => (
              <Card key={key} className="flex flex-col justify-between space-y-3">
                <div className="space-y-2">
                  <div className="flex items-center gap-2 text-sm font-semibold text-text">
                    {getSectionIcon(key)}
                    <span>{sec.title}</span>
                  </div>
                  <p className="text-xs text-text-2 leading-relaxed">{sec.content}</p>
                </div>
                <div className="pt-2.5 border-t border-line flex items-center justify-between gap-2 text-xs">
                  <span className="font-mono text-text-3 truncate">{sec.source}</span>
                  {sec.count !== undefined && <Chip>{sec.count} items</Chip>}
                </div>
              </Card>
            ))}
          </div>

          <Card className="space-y-3">
            <div className="flex items-center justify-between border-b border-line pb-2.5">
              <span className="text-xs font-semibold text-text">Synthesized markdown briefing</span>
              <span className="text-xs text-text-3 font-mono">Generated from local state</span>
            </div>
            <pre className="text-xs font-mono text-text-2 whitespace-pre-wrap leading-relaxed">
              {currentReport.markdown}
            </pre>
          </Card>
        </div>
      ) : (
        <EmptyState
          icon={<Info size={22} />}
          title={`No ${activeType} briefing recorded yet for today`}
          help='Click "Generate now" above to aggregate real local data.'
        />
      )}
    </div>
  );
};
