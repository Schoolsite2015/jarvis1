import { Cpu, ShieldCheck, ArrowUpRight } from "lucide-react";
import { OrbState, SystemMetrics } from "../types/hud";

export function WorkspaceOverview({ connected, online, state, metrics, onCommand }: {
  connected: boolean; online: boolean | null; state: OrbState; metrics: SystemMetrics;
  onCommand: (text: string) => void;
}) {
  return <section className="workspace-overview" aria-label="Assistant overview">
    <div className="overview-copy">
      <div className="eyebrow"><span className={connected ? "live-dot" : "offline-dot"} /> PERSONAL OPERATING ASSISTANT</div>
      <h2>Your world.<br /><span>Under control.</span></h2>
      <p>A clear mind for your digital life. Speak naturally,<br className="hidden lg:block" /> take action, and keep the important things close.</p>
      <div className="overview-health"><span><ShieldCheck size={14} /> Permissions enforced</span><span><Cpu size={14} /> {connected ? `${metrics.cpu_percent.toFixed(0)}% CPU` : "Connecting"}</span><span>{connected && metrics.ram_total_gb > 0 ? `${metrics.ram_used_gb.toFixed(1)} / ${metrics.ram_total_gb.toFixed(1)} GB` : "Memory unavailable"}</span></div>
    </div>
    <div className={`intelligence-core core-${state}`} aria-label={`Assistant ${state}`}>
      <div className="core-track outer" /><div className="core-track inner" />
      <div className="core-nucleus"><span>J</span><small>{connected ? state.toUpperCase() : "OFFLINE"}</small></div>
      <span className="core-caption">{online === true ? "LOCAL INTELLIGENCE" : online === false ? "AI UNAVAILABLE" : "CHECKING LOCAL AI"}</span>
    </div>
    <div className="quick-actions" aria-label="Quick commands">
      {[['System overview', "What's happening on my computer?"], ['Open Calculator', 'Open calculator'], ['Check the time', 'What time is it?']].map(([label, command]) =>
        <button key={label} onClick={() => onCommand(command)} disabled={!connected} title={command}>{label}<ArrowUpRight size={14} /></button>)}
    </div>
  </section>;
}
