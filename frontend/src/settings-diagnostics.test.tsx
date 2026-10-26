import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent, waitFor, act } from "@testing-library/react";
import { BenchmarkResults } from "./components/BenchmarkResults";
import { SettingsView } from "./components/SettingsView";
import { SettingsDrawer } from "./components/SettingsDrawer";
import { api } from "./api/client";
import { BenchmarkData } from "./types/hud";

const measured: BenchmarkData = {
  model_name: "protocol-fixture", load_time_sec: 1.2, ttft_sec: 0.6,
  tokens_per_sec: 8.5, total_tokens: 17, ram_peak_gb: 0.75,
  quality_score: "2/3", recommendation: "Measured on CPU",
  measurement_source: "ollama_eval_metrics", execution_mode: "cpu",
};

async function settings(installedModels = ["protocol-fixture"], roles: Record<string, string> | null = null) {
  vi.spyOn(api, "getWeatherSettings").mockRejectedValue(new Error("not used"));
  vi.spyOn(api, "getLatestBenchmark").mockResolvedValue([]);
  const roleRequest = vi.spyOn(api, "getModelRoleConfig");
  if (roles) roleRequest.mockResolvedValue(roles);
  else roleRequest.mockRejectedValue(new Error("unavailable"));
  const run = vi.fn();
  await act(async () => { render(<SettingsView autonomyLevel="Balanced" onAutonomyChange={vi.fn()} installedModels={installedModels}
    activeModel="protocol-fixture" onSelectModel={vi.fn()} isBenchmarking={false} benchmarkResults={[measured]} onRunBenchmark={run}
    metrics={{cpu_percent: 0, ram_used_gb: 0, ram_total_gb: 0}} connectionStatus="connected" allowlist={{}}
    onAddApp={vi.fn()} onRemoveApp={vi.fn()} onAddFolder={vi.fn()} onRemoveFolder={vi.fn()}
    onAddDomain={vi.fn()} onRemoveDomain={vi.fn()} onWipeData={vi.fn()} />); });
  return run;
}

describe("Honest diagnostic results", () => {
  it("does not manufacture models in the legacy settings drawer", () => {
    render(<SettingsDrawer isOpen onClose={vi.fn()} autonomyLevel="Balanced" onAutonomyChange={vi.fn()} />);
    expect(screen.getByRole("option", {name: "Installed model list unavailable"})).toBeInTheDocument();
    expect(screen.queryByRole("option", {name: "dolphin3:8b"})).not.toBeInTheDocument();
  });
  it("does not manufacture installed models when discovery is unavailable", async () => {
    await settings([]);
    expect(screen.getByText(/Installed model list unavailable/)).toBeInTheDocument();
    expect(screen.getByText(/Selected model unavailable/)).toBeInTheDocument();
    expect(screen.queryByText("llama3.2:3b")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Fast interactive model")).not.toBeInTheDocument();
  });
  it("reads actual role mappings without disconnected local controls", async () => {
    await settings([], {fast_chat: "actual-configured-model"});
    expect(await screen.findByText("actual-configured-model")).toBeInTheDocument();
    expect(screen.getByText(/not in installed model list/)).toBeInTheDocument();
    expect(screen.queryByRole("combobox", {name: "Deep reasoning model"})).not.toBeInTheDocument();
  });
  it("shows measured values and labels sampled memory accurately", async () => {
    const run = await settings();
    expect(screen.getByText("8.5 tok/s")).toBeInTheDocument();
    expect(screen.getByText("600 ms")).toBeInTheDocument();
    expect(screen.getByText("Sampled Ollama RSS")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", {name: /Run TTFT/}));
    expect(run).toHaveBeenCalledWith("protocol-fixture");
  });
  it("does not display old chunk counts as verified metrics", () => {
    render(<BenchmarkResults results={[{...measured, measurement_source: undefined}]} />);
    expect(screen.getByText(/Legacy measurement/)).toBeInTheDocument();
    expect(screen.queryByText("8.5 tok/s")).not.toBeInTheDocument();
  });
  it("uses a live request for diagnostics and reports failures", async () => {
    vi.spyOn(api, "getStatus").mockRejectedValue(new Error("backend offline"));
    await settings();
    fireEvent.click(screen.getByRole("button", {name: /System Health/}));
    fireEvent.click(screen.getByRole("button", {name: "Run Diagnostics"}));
    expect(await screen.findByText("Diagnostics unavailable: backend offline")).toBeInTheDocument();
    expect(screen.queryByText(/SQLite WAL Mode.*Ready/)).not.toBeInTheDocument();
  });
  it("shows the actual backend status without fabricated integrity checks", async () => {
    vi.spyOn(api, "getStatus").mockResolvedValue({status: "ready", subsystems: {
      server: {status: "online", host: "127.0.0.1", port: 8000},
      brain: {provider: "ollama", reachable: false, default_model: "fixture"},
      security: {autonomy_level: "Balanced", kill_switch_active: false},
      system: {cpu_percent: 17, ram_used_gb: 7, ram_total_gb: 16},
    }});
    await settings();
    fireEvent.click(screen.getByRole("button", {name: /System Health/}));
    fireEvent.click(screen.getByRole("button", {name: "Run Diagnostics"}));
    expect(await screen.findByText(/AI provider: ollama \(unavailable\)/)).toBeInTheDocument();
    expect(screen.getByText(/Memory: 7 \/ 16 GB; CPU: 17%/)).toBeInTheDocument();
  });
  it("reports snapshot failure instead of false success", async () => {
    vi.spyOn(api, "createBackup").mockRejectedValue(new Error("disk full"));
    const scheduler = vi.spyOn(api, "createSchedulerJob");
    await settings();
    fireEvent.click(screen.getByRole("button", {name: /Data.*Privacy/}));
    fireEvent.click(screen.getByRole("button", {name: "Snapshot Now"}));
    expect(await screen.findByText("Snapshot failed: disk full")).toBeInTheDocument();
    expect(screen.queryByText(/Database snapshot created/)).not.toBeInTheDocument();
    expect(scheduler).not.toHaveBeenCalled();
  });
  it("reports the returned snapshot path after completion", async () => {
    vi.spyOn(api, "createBackup").mockResolvedValue({backup_path: "C:\\LocalRuntime\\backups\\snapshot.db"});
    await settings();
    fireEvent.click(screen.getByRole("button", {name: /Data.*Privacy/}));
    fireEvent.click(screen.getByRole("button", {name: "Snapshot Now"}));
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Database snapshot created: C:\\LocalRuntime\\backups\\snapshot.db"));
  });
});
