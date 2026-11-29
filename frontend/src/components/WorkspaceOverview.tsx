import { Cpu, ShieldCheck, ArrowUpRight, Clock } from "lucide-react";
import { SystemMetrics } from "../types/hud";
import { Button, Chip } from "./ui";
import { getTimeGreeting } from "../copy";

export interface WorkspaceOverviewProps {
  connected: boolean;
  online: boolean | null;
  metrics: SystemMetrics;
  onCommand: (text: string) => void;
  nextUp?: string;
}

export function WorkspaceOverview({
  connected,
  online,
  metrics,
  onCommand,
  nextUp,
}: WorkspaceOverviewProps) {
  const greeting = getTimeGreeting();
  const aiLabel =
    online === true
      ? "Local AI ready"
      : online === false
      ? "AI UNAVAILABLE"
      : "Checking local AI";

  const statusSentence = connected
    ? "Connected locally · Permissions enforced"
    : "Offline · Reconnect to run commands";

  return (
    <section
      className="rounded-[18px] bg-surface-1 border border-line p-4 grid grid-cols-1 xl:grid-cols-12 gap-4 items-center shrink-0"
      aria-label="Assistant overview"
    >
      {/* Left hero & quick actions */}
      <div className="xl:col-span-6 space-y-2.5 min-w-0">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-display text-[22px] font-bold text-text leading-7 tracking-tight">
              {greeting}
            </h2>
            <span className="inline-flex items-center gap-1.5 text-xs text-text-2">
              <span
                className={`w-2 h-2 rounded-full shrink-0 ${
                  connected ? "bg-success" : "bg-text-3"
                }`}
              />
              {statusSentence}
            </span>
          </div>
          <p className="text-[13px] text-text-2 leading-5">
            A clear workspace for voice, reminders, vault data, and form filling.
          </p>
        </div>

        <div className="flex flex-wrap gap-2" aria-label="Quick commands">
          {(
            [
              ["System overview", "What's happening on my computer?"],
              ["Open Calculator", "Open calculator"],
              ["Check the time", "What time is it?"],
            ] as const
          ).map(([label, command]) => (
            <Button
              key={label}
              variant="secondary"
              size="sm"
              onClick={() => onCommand(command)}
              disabled={!connected}
              title={command}
              className="gap-1.5"
            >
              {label}
              <ArrowUpRight size={13} className="text-text-3" />
            </Button>
          ))}
        </div>
      </div>

      {/* Right bento tiles */}
      <div className="xl:col-span-6 grid grid-cols-1 sm:grid-cols-2 gap-2.5 min-w-0">
        <div className="rounded-[14px] bg-surface-2 border border-line px-3 py-2.5 space-y-1.5 min-w-0">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-text-2 whitespace-nowrap">Right now</span>
            <ShieldCheck size={13} className="text-success shrink-0" aria-hidden="true" />
          </div>
          <div>
            <Chip
              tone={online === true ? "success" : online === false ? "warning" : "neutral"}
              className="whitespace-nowrap"
            >
              {aiLabel}
            </Chip>
          </div>
          <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-text-3 font-mono">
            <span className="inline-flex items-center gap-1 whitespace-nowrap">
              <Cpu size={12} aria-hidden="true" />
              <span>{connected ? `${metrics.cpu_percent.toFixed(0)}% CPU` : "Connecting"}</span>
            </span>
            <span className="whitespace-nowrap">
              {connected && metrics.ram_total_gb > 0
                ? `${metrics.ram_used_gb.toFixed(1)} / ${metrics.ram_total_gb.toFixed(1)} GB`
                : "Memory unavailable"}
            </span>
          </div>
        </div>

        <div className="rounded-[14px] bg-surface-2 border border-line px-3.5 py-2.5 space-y-1.5 min-w-0">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-text-2">Next up</span>
            <Clock size={13} className="text-text-3 shrink-0" aria-hidden="true" />
          </div>
          <p className="text-[13px] font-medium text-text leading-5 line-clamp-2">
            {nextUp || "Nothing urgent queued"}
          </p>
          <p className="text-xs text-text-3">Permissions enforced</p>
        </div>
      </div>
    </section>
  );
}
