import React, { useEffect, useState } from "react";
import { Check, Clock, Key, ShieldAlert, X } from "lucide-react";
import { PendingApproval } from "../types/hud";
import { Button, Card, Chip, EmptyState, Input, Keycap } from "./ui";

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

  const getTierTone = (tier: string): "danger" | "warning" | "accent" | "neutral" => {
    switch (tier) {
      case "T4":
        return "danger";
      case "T3":
        return "warning";
      case "T2":
        return "accent";
      default:
        return "neutral";
    }
  };

  return (
    <div className="flex flex-col h-full overflow-hidden space-y-4">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3 shrink-0">
        <div className="flex items-center gap-2.5">
          <ShieldAlert className="w-5 h-5 text-warning" aria-hidden="true" />
          <div>
            <h2 className="text-sm font-semibold text-text">Pending confirmations</h2>
            <p className="text-xs text-text-3">Human confirmation broker queue</p>
          </div>
        </div>
        <div className="flex items-center gap-3 text-xs text-text-3">
          <Chip tone={approvals.length > 0 ? "warning" : "neutral"}>{approvals.length} pending</Chip>
          <span className="inline-flex items-center gap-1">
            Shortcuts: <Keycap>A</Keycap> Approve · <Keycap>D</Keycap> Deny
          </span>
        </div>
      </div>

      {approvals.length === 0 ? (
        <EmptyState
          icon={<Check size={22} />}
          title="No pending confirmations"
          help="High-impact operations (T2, T3, T4) pause execution and appear here for explicit human review."
          className="flex-1 flex flex-col justify-center"
        />
      ) : (
        <div className="flex-1 grid grid-cols-1 lg:grid-cols-12 gap-4 overflow-hidden min-h-0">
          {/* Approval List */}
          <div className="lg:col-span-4 flex flex-col space-y-2 overflow-y-auto pr-1 min-h-0">
            {approvals.map((appr) => {
              const isSelected = appr.id === activeApproval?.id;
              return (
                <button
                  key={appr.id}
                  type="button"
                  onClick={() => setSelectedId(appr.id)}
                  className={`text-left p-3.5 rounded-[14px] border transition-colors cursor-pointer space-y-1.5 ${
                    isSelected
                      ? "bg-surface-2 border-line-strong"
                      : "bg-surface-1 border-line hover:bg-surface-2"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <Chip tone={getTierTone(appr.tier)}>{appr.tier}</Chip>
                    <span className="text-xs text-text-3 inline-flex items-center gap-1">
                      <Clock size={12} aria-hidden="true" />
                      120s TTL
                    </span>
                  </div>
                  <div className="font-semibold text-text text-xs truncate">{appr.tool_name}</div>
                  <div className="text-xs text-text-3 truncate">
                    {typeof appr.preview === "string" ? appr.preview : JSON.stringify(appr.preview)}
                  </div>
                </button>
              );
            })}
          </div>

          {/* Active Detail Inspection */}
          {activeApproval && (
            <Card className="lg:col-span-8 flex flex-col justify-between overflow-y-auto space-y-4">
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="text-xs text-text-3">Request ID</span>
                    <div className="text-xs font-mono text-text-2">{activeApproval.id}</div>
                  </div>
                  <Chip tone={getTierTone(activeApproval.tier)}>
                    {activeApproval.tier} risk classification
                  </Chip>
                </div>

                <div>
                  <span className="text-xs text-text-3">Target operation</span>
                  <div className="text-base font-semibold text-text mt-0.5">
                    {activeApproval.tool_name}
                  </div>
                </div>

                <div>
                  <span className="text-xs text-text-3">Consequences & preview</span>
                  <div className="bg-surface-2 border border-line rounded-[12px] p-3.5 text-xs text-text whitespace-pre-wrap font-mono mt-1.5">
                    {activeApproval.human_readable_preview ||
                      (typeof activeApproval.preview === "string"
                        ? activeApproval.preview
                        : JSON.stringify(activeApproval.preview, null, 2))}
                  </div>
                </div>

                {activeApproval.args_hash && (
                  <div className="flex items-center gap-2 text-xs text-text-3">
                    <Key size={13} aria-hidden="true" />
                    <span>Arguments SHA-256:</span>
                    <code className="font-mono text-text-2">
                      {activeApproval.args_hash.slice(0, 16)}…
                    </code>
                  </div>
                )}
              </div>

              <div className="border-t border-line pt-3.5 space-y-3">
                <Input
                  placeholder="Optional rejection reason or directive feedback..."
                  value={denialReason}
                  onChange={(e) => setDenialReason(e.target.value)}
                  aria-label="Rejection reason"
                />

                <div className="flex flex-wrap items-center justify-end gap-2.5">
                  <Button
                    variant="danger"
                    onClick={() =>
                      onDecide(activeApproval.id, "deny", denialReason || "User rejected from HUD")
                    }
                    className="gap-1.5"
                  >
                    <X size={15} aria-hidden="true" />
                    Deny action <Keycap>D</Keycap>
                  </Button>

                  <Button
                    variant="primary"
                    onClick={() => onDecide(activeApproval.id, "approve")}
                    className="gap-1.5"
                  >
                    <Check size={15} aria-hidden="true" />
                    Approve execution <Keycap>A</Keycap>
                  </Button>
                </div>
              </div>
            </Card>
          )}
        </div>
      )}
    </div>
  );
};
