import React, { useEffect, useState } from "react";
import { ShieldAlert, Check, X, Clock } from "lucide-react";
import { PendingApproval } from "../types/hud";

interface HomeApprovalCardProps {
  approvals: PendingApproval[];
  onDecide: (approvalId: string, decision: "approve" | "deny", reason?: string) => Promise<void>;
}

export const HomeApprovalCard: React.FC<HomeApprovalCardProps> = ({ approvals, onDecide }) => {
  const [denialReason, setDenialReason] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);

  if (approvals.length === 0) return null;
  const current = approvals[0];

  // Hotkey support: A for approve, D for deny
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;
      if (!current) return;

      if (e.key === "a" || e.key === "A") {
        e.preventDefault();
        onDecide(current.id, "approve");
      } else if (e.key === "d" || e.key === "D") {
        e.preventDefault();
        onDecide(current.id, "deny", denialReason || "Denied via keyboard shortcut");
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [current, onDecide, denialReason]);

  const getTierColor = (tier: string) => {
    switch (tier) {
      case "T4":
        return "bg-crimsonCore/20 text-crimsonCore border-crimsonCore/60";
      case "T3":
        return "bg-amber-500/20 text-amber-400 border-amber-500/60";
      case "T2":
        return "bg-cyanGlow/20 text-cyanGlow border-cyanGlow/60";
      default:
        return "bg-slate-700/20 text-slate-300 border-slate-600/60";
    }
  };

  const handleApprove = async () => {
    setIsSubmitting(true);
    try {
      await onDecide(current.id, "approve");
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleDeny = async () => {
    setIsSubmitting(true);
    try {
      await onDecide(current.id, "deny", denialReason || "Rejected by operator on Home");
      setDenialReason("");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div
      className="p-4 rounded-lg bg-panelDark/95 border-2 border-amber-400/60 shadow-[0_0_20px_rgba(245,158,11,0.2)] font-mono space-y-3"
      role="region"
      aria-label="Pending Security Approval"
    >
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <ShieldAlert className="w-5 h-5 text-amber-400 animate-pulse" />
          <span className="text-sm font-bold text-white uppercase tracking-wider">
            Confirmation Required ({approvals.length} Pending)
          </span>
          <span className={`px-2 py-0.5 rounded text-xs font-bold border ${getTierColor(current.tier)}`}>
            {current.tier}
          </span>
        </div>
        <div className="flex items-center gap-1.5 text-xs text-steelMuted">
          <Clock size={13} />
          <span>Ticket: {current.id}</span>
        </div>
      </div>

      <div className="p-3 rounded bg-black/70 border border-white/10 space-y-2">
        <div className="text-white text-sm font-medium whitespace-pre-wrap leading-relaxed">
          {current.human_readable_preview || `${current.tool_name}(...)`}
        </div>

        {/* WhatsApp Specific Structured Callout */}
        {(current.tool_name.includes("whatsapp") || current.tier === "T3") && current.arguments && (
          <div className="mt-2 p-2.5 rounded bg-black/90 border border-amber-500/30 text-xs space-y-1">
            <div className="text-amber-400 font-bold uppercase tracking-wider text-[11px]">
              T3 Outbound WhatsApp Dispatch:
            </div>
            {(current.arguments.contact || current.arguments.resolved_name || current.arguments.phone || current.arguments.resolved_phone) && (
              <div className="text-white">
                <span className="text-steelMuted">Recipient:</span>{" "}
                <span className="font-semibold text-emerald-400">
                  {current.arguments.resolved_name || current.arguments.contact || "Unknown"}
                </span>{" "}
                <span className="text-steelMuted">
                  ({current.arguments.resolved_phone || current.arguments.phone || "No phone"})
                </span>
              </div>
            )}
            {current.arguments.message && (
              <div className="p-1.5 rounded bg-white/5 border border-white/10 text-white italic">
                "{current.arguments.message}"
              </div>
            )}
          </div>
        )}

        {/* T4 File Delete Structured Callout */}
        {(current.tier === "T4" || current.tool_name.includes("delete")) && (
          <div className="mt-2 p-2.5 rounded bg-black/90 border border-crimsonCore/40 text-xs space-y-1">
            <div className="text-crimsonCore font-bold uppercase tracking-wider text-[11px]">
              T4 Destructive Operation: Windows Recycle Bin Removal
            </div>
            {(current.arguments?.file_path || current.arguments?.path || current.arguments?.file_name) && (
              <div className="text-white">
                <span className="text-steelMuted">Target Path:</span>{" "}
                <span className="font-mono text-crimsonCore">
                  {current.arguments.file_path || current.arguments.path || current.arguments.file_name}
                </span>
              </div>
            )}
            <div className="text-[11px] text-steelMuted">
              A pre-deletion snapshot is automatically captured in local data storage for rollback safety.
            </div>
          </div>
        )}

        {current.preview && typeof current.preview !== "string" && !current.tool_name.includes("whatsapp") && (
          <div className="text-xs text-steelMuted">
            {current.preview.description && (
              <div className="whitespace-pre-wrap text-steelMuted">{current.preview.description}</div>
            )}
          </div>
        )}
      </div>

      <div className="flex items-center justify-between gap-3 pt-1">
        <div className="text-xs text-steelMuted">
          Shortcuts: Press <strong className="text-hudSuccess">A</strong> to Approve, <strong className="text-crimsonCore">D</strong> to Deny
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={isSubmitting}
            onClick={handleDeny}
            className="px-3.5 py-1.5 rounded bg-crimsonCore/20 border border-crimsonCore/50 text-crimsonCore hover:bg-crimsonCore/30 text-xs font-bold transition flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
          >
            <X size={14} />
            <span>Deny (D)</span>
          </button>
          <button
            type="button"
            disabled={isSubmitting}
            onClick={handleApprove}
            className="px-4 py-1.5 rounded bg-hudSuccess/20 border border-hudSuccess/60 text-hudSuccess hover:bg-hudSuccess/30 text-xs font-bold transition flex items-center gap-1.5 shadow-[0_0_12px_rgba(0,230,160,0.3)] cursor-pointer disabled:opacity-50"
          >
            <Check size={14} />
            <span>Approve (A)</span>
          </button>
        </div>
      </div>
    </div>
  );
};
