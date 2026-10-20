import React, { useEffect, useState } from "react";
import { Check, Clock, Key, ShieldAlert, X } from "lucide-react";
import { PendingApproval } from "../types/hud";

interface ApprovalQueuePanelProps {
  approvals: PendingApproval[];
  onDecide: (approvalId: string, decision: "approve" | "deny", reason?: string) => Promise<void>;
}

export const ApprovalQueuePanel: React.FC<ApprovalQueuePanelProps> = ({ approvals, onDecide }) => {
  const [denialReason, setDenialReason] = useState<string>("");
  const [selectedId, setSelectedId] = useState<string | null>(approvals[0]?.id || null);

  useEffect(() => {
    if (approvals.length > 0 && (!selectedId || !approvals.some((a) => a.id === selectedId))) {
      setSelectedId(approvals[0].id);
    }
  }, [approvals, selectedId]);

  // Global hotkeys for rapid response (A = Approve, D = Deny)
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;
      if (!selectedId || approvals.length === 0) return;

      if (e.key === "a" || e.key === "A") {
        e.preventDefault();
        onDecide(selectedId, "approve");
      } else if (e.key === "d" || e.key === "D") {
        e.preventDefault();
        onDecide(selectedId, "deny", denialReason || "Rejected via keyboard shortcut");
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [selectedId, approvals, onDecide, denialReason]);

  const activeApproval = approvals.find((a) => a.id === selectedId) || approvals[0];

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

  return (
    <div className="flex flex-col h-full bg-panelDark/80 border border-cyanGlow/30 rounded p-4 font-mono space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-cyanGlow/20 pb-3">
        <div className="flex items-center gap-2">
          <ShieldAlert className="w-5 h-5 text-crimsonCore animate-pulse" />
          <h2 className="text-sm font-bold tracking-widest text-white uppercase">
            Human Confirmation Broker // Pending Queue
          </h2>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs px-2 py-0.5 rounded bg-black/60 border border-cyanGlow/40 text-cyanGlow font-bold">
            {approvals.length} PENDING
          </span>
          <span className="text-xs text-steelMuted">Hotkeys: [A] Approve / [D] Deny</span>
        </div>
      </div>

      {approvals.length === 0 ? (
        <div className="flex-1 flex flex-col items-center justify-center text-center p-8 space-y-2 text-steelMuted">
          <Check className="w-10 h-10 text-cyanGlow/40 mb-2" />
          <p className="text-sm font-semibold text-white">Queue Empty</p>
          <p className="text-xs max-w-sm">
            Zero pending authorizations. High-impact operations (T2, T3, T4) will pause execution and queue here for explicit human approval.
          </p>
        </div>
      ) : (
        <div className="flex-1 grid grid-cols-12 gap-4 overflow-hidden">
          {/* Approval List */}
          <div className="col-span-4 flex flex-col space-y-2 overflow-y-auto pr-1">
            {approvals.map((appr) => (
              <div
                key={appr.id}
                onClick={() => setSelectedId(appr.id)}
                className={`p-3 rounded border cursor-pointer transition-all ${
                  appr.id === activeApproval?.id
                    ? "bg-cyanGlow/10 border-cyanGlow shadow-[0_0_8px_rgba(0,229,255,0.3)]"
                    : "bg-black/40 border-cyanGlow/20 hover:border-cyanGlow/50"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className={`text-[10px] px-1.5 py-0.5 rounded border font-bold ${getTierColor(appr.tier)}`}>
                    {appr.tier}
                  </span>
                  <span className="text-[10px] text-steelMuted flex items-center gap-1">
                    <Clock className="w-3 h-3" />
                    120s TTL
                  </span>
                </div>
                <div className="font-bold text-white text-xs mt-1.5 truncate">{appr.tool_name}</div>
                <div className="text-[11px] text-steelMuted truncate mt-0.5">
                  {typeof appr.preview === "string" ? appr.preview : JSON.stringify(appr.preview)}
                </div>
              </div>
            ))}
          </div>

          {/* Active Detail Inspection */}
          {activeApproval && (
            <div className="col-span-8 flex flex-col justify-between bg-black/60 border border-cyanGlow/30 rounded p-4 overflow-y-auto space-y-4">
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <div>
                    <span className="text-[10px] text-steelMuted tracking-widest uppercase">Request ID</span>
                    <div className="text-xs text-cyanGlow font-bold">{activeApproval.id}</div>
                  </div>
                  <span className={`text-xs px-2.5 py-1 rounded border font-bold uppercase ${getTierColor(activeApproval.tier)}`}>
                    {activeApproval.tier} RISK CLASSIFICATION
                  </span>
                </div>

                <div>
                  <span className="text-[10px] text-steelMuted tracking-widest uppercase">Target Operation</span>
                  <div className="text-sm font-bold text-white mt-0.5">{activeApproval.tool_name}</div>
                </div>

                <div>
                  <span className="text-[10px] text-steelMuted tracking-widest uppercase">Consequences & Preview</span>
                  <div className="bg-panelDark/90 border border-cyanGlow/25 rounded p-3 text-xs text-hudText whitespace-pre-wrap font-mono mt-1">
                    {activeApproval.human_readable_preview ||
                      (typeof activeApproval.preview === "string"
                        ? activeApproval.preview
                        : JSON.stringify(activeApproval.preview, null, 2))}
                  </div>
                </div>

                {activeApproval.args_hash && (
                  <div className="flex items-center gap-2 text-[10px] text-steelMuted">
                    <Key className="w-3.5 h-3.5 text-cyanGlow" />
                    <span>Args SHA-256 Hash:</span>
                    <code className="text-cyanGlow/80">{activeApproval.args_hash.slice(0, 16)}...</code>
                  </div>
                )}
              </div>

              {/* Action Controls */}
              <div className="border-t border-cyanGlow/20 pt-3 flex flex-col space-y-2">
                <input
                  type="text"
                  placeholder="Optional rejection reason / directive feedback..."
                  value={denialReason}
                  onChange={(e) => setDenialReason(e.target.value)}
                  className="w-full bg-black/50 border border-cyanGlow/30 rounded px-3 py-1.5 text-xs text-white placeholder-steelMuted/60 focus:outline-none focus:border-cyanGlow"
                />

                <div className="flex items-center justify-end gap-3 pt-1">
                  <button
                    onClick={() => onDecide(activeApproval.id, "deny", denialReason || "User rejected from HUD")}
                    className="flex items-center gap-1.5 px-4 py-2 rounded border border-crimsonCore/50 bg-crimsonCore/20 hover:bg-crimsonCore/30 text-crimsonCore font-bold text-xs transition cursor-pointer"
                  >
                    <X className="w-4 h-4" />
                    DENY ACTION [D]
                  </button>

                  <button
                    onClick={() => onDecide(activeApproval.id, "approve")}
                    className="flex items-center gap-1.5 px-5 py-2 rounded border border-cyanGlow bg-cyanGlow/20 hover:bg-cyanGlow/30 text-cyanGlow font-bold text-xs shadow-[0_0_12px_rgba(0,229,255,0.4)] transition cursor-pointer"
                  >
                    <Check className="w-4 h-4" />
                    APPROVE EXECUTION [A]
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
