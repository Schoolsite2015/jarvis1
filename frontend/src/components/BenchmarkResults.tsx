import React from "react";
import { BenchmarkData } from "../types/hud";
import { Banner, Card } from "./ui";

export const BenchmarkResults: React.FC<{ results: BenchmarkData[] }> = ({ results }) => (
  <div className="space-y-3 text-xs" aria-label="Local model benchmark results">
    {results.map((result, index) => (
      <Card key={index} as="article" padding="sm" className="space-y-2.5 bg-surface-1">
        <div className="font-semibold text-sm text-text">{result.model_name}</div>
        {result.measurement_source !== "ollama_eval_metrics" ? (
          <Banner tone="warning">
            Legacy measurement — run the benchmark again for verified token metrics.
          </Banner>
        ) : (
          <>
            <p className="text-text-3">
              CPU · server token metrics · {result.total_tokens} output tokens
            </p>
            <dl className="grid grid-cols-2 gap-3 text-text-2">
              <div className="rounded-[10px] bg-surface-2 border border-line p-2.5">
                <dt className="text-text-3">Generation speed</dt>
                <dd className="font-mono font-semibold tabular-nums text-text text-sm mt-0.5">
                  {result.tokens_per_sec.toFixed(1)} tok/s
                </dd>
              </div>
              <div className="rounded-[10px] bg-surface-2 border border-line p-2.5">
                <dt className="text-text-3">Time to first text</dt>
                <dd className="font-mono font-semibold tabular-nums text-text text-sm mt-0.5">
                  {(result.ttft_sec * 1000).toFixed(0)} ms
                </dd>
              </div>
              <div className="rounded-[10px] bg-surface-2 border border-line p-2.5">
                <dt className="text-text-3">Warm-up request</dt>
                <dd className="font-mono tabular-nums text-text mt-0.5">
                  {result.load_time_sec.toFixed(2)} s
                </dd>
              </div>
              <div className="rounded-[10px] bg-surface-2 border border-line p-2.5">
                <dt className="text-text-3">Sampled Ollama RSS</dt>
                <dd className="font-mono tabular-nums text-text mt-0.5">
                  {result.ram_peak_gb.toFixed(3)} GB
                </dd>
              </div>
            </dl>
            <p className="text-text-3">
              Smoke probes: {result.quality_score}. These do not certify task quality.
            </p>
            <p className="text-text-2">{result.recommendation}</p>
          </>
        )}
      </Card>
    ))}
  </div>
);
