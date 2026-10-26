import React from "react";
import { BenchmarkData } from "../types/hud";

export const BenchmarkResults: React.FC<{ results: BenchmarkData[] }> = ({ results }) => (
  <div className="space-y-3 text-xs" aria-label="Local model benchmark results">
    {results.map((result, index) => <article key={index} className="rounded border border-white/10 bg-panelDark p-3 space-y-2">
      <div className="font-semibold text-white">{result.model_name}</div>
      {result.measurement_source !== "ollama_eval_metrics" ? <p className="text-amber-300">Legacy measurement — run the benchmark again for verified token metrics.</p> : <>
        <p className="text-steelMuted">CPU · server token metrics · {result.total_tokens} output tokens</p>
        <dl className="grid grid-cols-2 gap-2 text-steelMuted">
          <div><dt>Generation speed</dt><dd className="font-semibold text-cyanGlow">{result.tokens_per_sec.toFixed(1)} tok/s</dd></div>
          <div><dt>Time to first text</dt><dd className="font-semibold text-white">{(result.ttft_sec * 1000).toFixed(0)} ms</dd></div>
          <div><dt>Warm-up request</dt><dd>{result.load_time_sec.toFixed(2)} s</dd></div>
          <div><dt>Sampled Ollama RSS</dt><dd>{result.ram_peak_gb.toFixed(3)} GB</dd></div>
        </dl>
        <p className="text-steelMuted">Smoke probes: {result.quality_score}. These do not certify task quality.</p>
        <p className="text-steelMuted">{result.recommendation}</p>
      </>}
    </article>)}
  </div>
);
