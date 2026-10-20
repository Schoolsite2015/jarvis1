import React, { useState, useEffect } from "react";
import {
  Sun,
  Moon,
  CloudSun,
  ListTodo,
  Calendar,
  GraduationCap,
  Cpu,
  RefreshCw,
  Sparkles,
  Info,
} from "lucide-react";
import { api } from "../api/client";
import { BriefingReport } from "../types/hud";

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

  return (
    <div className="flex flex-col h-full bg-slate-900 text-slate-100 p-6 overflow-y-auto">
      {/* Header */}
      <div className="flex items-center justify-between pb-4 border-b border-slate-800 mb-6">
        <div className="flex items-center space-x-3">
          <div className="p-2 bg-amber-500/10 rounded-lg border border-amber-500/20 text-amber-400">
            {activeType === "morning" ? <Sun className="w-6 h-6" /> : <Moon className="w-6 h-6" />}
          </div>
          <div>
            <h2 className="text-xl font-bold tracking-wider text-slate-100 uppercase">
              Operational Briefing & Summary
            </h2>
            <p className="text-xs text-slate-400">
              Aggregated situational telemetry with transparent source citations
            </p>
          </div>
        </div>

        {/* Action Controls */}
        <div className="flex items-center space-x-2">
          {/* Tab switch */}
          <div className="flex bg-slate-800 rounded-lg p-1 border border-slate-700">
            <button
              onClick={() => setActiveType("morning")}
              className={`flex items-center space-x-1.5 px-3 py-1 rounded text-xs font-medium transition ${
                activeType === "morning"
                  ? "bg-amber-500 text-slate-950 font-bold shadow"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              <Sun className="w-3.5 h-3.5" />
              <span>Morning</span>
            </button>
            <button
              onClick={() => setActiveType("evening")}
              className={`flex items-center space-x-1.5 px-3 py-1 rounded text-xs font-medium transition ${
                activeType === "evening"
                  ? "bg-indigo-600 text-white font-bold shadow"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              <Moon className="w-3.5 h-3.5" />
              <span>Evening</span>
            </button>
          </div>

          <button
            onClick={() => handleGenerateOnDemand(activeType)}
            disabled={generating}
            className="flex items-center space-x-1.5 px-3 py-1.5 rounded bg-slate-800 border border-slate-700 hover:border-slate-600 text-slate-200 text-xs font-medium transition"
          >
            <Sparkles className={`w-3.5 h-3.5 text-amber-400 ${generating ? "animate-spin" : ""}`} />
            <span>Generate Now</span>
          </button>

          <button
            onClick={loadBriefings}
            disabled={loading}
            className="p-1.5 rounded bg-slate-800 border border-slate-700 text-slate-300 hover:text-white transition"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} />
          </button>
        </div>
      </div>

      {error && (
        <div className="mb-4 p-3 bg-red-950/50 border border-red-500/30 rounded text-red-200 text-xs flex items-center justify-between">
          <span>{error}</span>
          <button onClick={() => setError(null)} className="text-red-400 hover:text-white">✕</button>
        </div>
      )}

      {/* Main Content */}
      {currentReport ? (
        <div className="space-y-6">
          {/* Metadata Card */}
          <div className="p-4 bg-slate-800/40 border border-slate-700/60 rounded-xl flex items-center justify-between text-xs">
            <div>
              <span className="text-slate-400 uppercase font-mono tracking-wider">Date & Time: </span>
              <span className="font-semibold text-slate-200 ml-1">{currentReport.date}</span>
            </div>
            <div>
              <span className="text-slate-400 uppercase font-mono tracking-wider">Report ID: </span>
              <span className="font-mono text-indigo-300 ml-1">{currentReport.id}</span>
            </div>
          </div>

          {/* Section Breakdown Cards */}
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {Object.entries(currentReport.sections || {}).map(([key, sec]) => (
              <div
                key={key}
                className="p-4 bg-slate-800/50 border border-slate-700/70 rounded-xl flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-center space-x-2 mb-2 text-indigo-400 font-semibold text-sm">
                    {key === "weather" && <CloudSun className="w-4 h-4 text-amber-400" />}
                    {key === "tasks" && <ListTodo className="w-4 h-4 text-emerald-400" />}
                    {key === "schedule" && <Calendar className="w-4 h-4 text-blue-400" />}
                    {key === "academics" && <GraduationCap className="w-4 h-4 text-purple-400" />}
                    {key === "telemetry" && <Cpu className="w-4 h-4 text-rose-400" />}
                    {key === "study" && <GraduationCap className="w-4 h-4 text-cyan-400" />}
                    {key === "system" && <Cpu className="w-4 h-4 text-slate-400" />}
                    <span>{sec.title}</span>
                  </div>
                  <p className="text-xs text-slate-300 mb-3 leading-relaxed">{sec.content}</p>
                </div>
                <div className="pt-2 border-t border-slate-700/50 flex items-center justify-between text-[10px]">
                  <span className="font-mono text-amber-400/90 font-medium">{sec.source}</span>
                  {sec.count !== undefined && (
                    <span className="px-1.5 py-0.5 rounded bg-slate-700 text-slate-300 font-mono">
                      {sec.count} items
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>

          {/* Raw Markdown Output */}
          <div className="p-5 bg-slate-950 border border-slate-800 rounded-xl">
            <div className="flex items-center justify-between pb-2 border-b border-slate-800 mb-3">
              <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider">
                Synthesized Tactical Markdown Briefing
              </span>
              <span className="text-[10px] text-slate-500 font-mono">Real-time LLM Synthesis Ready</span>
            </div>
            <pre className="text-xs font-mono text-slate-300 whitespace-pre-wrap leading-relaxed">
              {currentReport.markdown}
            </pre>
          </div>
        </div>
      ) : (
        <div className="text-center py-16 text-slate-500 border border-dashed border-slate-800 rounded-xl">
          <Info className="w-10 h-10 mx-auto mb-2 opacity-30" />
          <p className="text-sm">No {activeType} briefing recorded yet for today.</p>
          <p className="text-xs text-slate-600 mt-1">Click "Generate Now" above to aggregate real data.</p>
        </div>
      )}
    </div>
  );
};