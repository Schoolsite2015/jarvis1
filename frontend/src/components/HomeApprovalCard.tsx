import React, { useEffect, useState } from "react";
import { ShieldAlert, Check, X, Clock } from "lucide-react";
import { PendingApproval } from "../types/hud";
import { Button, Keycap } from "./ui";

interface HomeApprovalCardProps {
  approvals: PendingApproval[];
  onDecide: (approvalId: string, decision: "approve" | "deny", reason?: string) => Promise<void>;
}

export const HomeApprovalCard: React.FC<HomeApprovalCardProps> = ({ approvals, onDecide }) => {
  const [denialReason, setDenialReason] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const current = approvals[0];

  // Hotkey support: A for approve, D for deny
  useEffect(() => {
    if (!current) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;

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

  if (approvals.length === 0 || !current) return null;

  const getTierStyle = (tier: string) => {
    switch (tier) {
      case "T4":
        return "bg-danger-soft text-danger border-danger/40";
      case "T3":
        return "bg-warning-soft text-warning border-warning/40";
      case "T2":
        return "bg-accent text-accent-ink border-transparent";
      default:
        return "bg-surface-2 text-text-2 border-line";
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
      className="p-4 rounded-xl bg-surface-1 border-2 border-warning/50 space-y-3"
      role="region"
      aria-label="Pending Security Approval"
    >
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <ShieldAlert className="w-5 h-5 text-warning animate-pulse" />
          <span className="text-sm font-semibold text-text">
            Confirmation Required ({approvals.length} Pending)
          </span>
          <span className={`px-2 py-0.5 rounded text-xs font-bold border ${getTierStyle(current.tier)}`}>
            {current.tier}
          </span>
        </div>
        <div className="flex items-center gap-1.5 text-xs text-text-3">
          <Clock size={13} />
          <span>Ticket: {current.id}</span>
        </div>
      </div>

      <div className="p-3 rounded-lg bg-surface-2 border border-line space-y-2">
        <div className="text-text text-sm font-medium whitespace-pre-wrap leading-relaxed">
          {current.human_readable_preview || `${current.tool_name}(...)`}
        </div>

        {/* WhatsApp Specific Structured Callout */}
        {(current.tool_name.includes("whatsapp") || current.tier === "T3") && current.arguments && (
          <div className="mt-2 p-2.5 rounded-md bg-warning-soft border border-warning/30 text-xs space-y-1">
            <div className="text-warning font-bold text-xs">
              T3 Outbound WhatsApp Dispatch:
            </div>
            {(current.arguments.contact || current.arguments.resolved_name || current.arguments.phone || current.arguments.resolved_phone) && (
              <div className="text-text">
                <span className="text-text-3">Recipient:</span>{" "}
                <span className="font-semibold text-success">
                  {current.arguments.resolved_name || current.arguments.contact || "Unknown"}
                </span>{" "}
                <span className="text-text-3">
                  ({current.arguments.resolved_phone || current.arguments.phone || "No phone"})
                </span>
              </div>
            )}
            {current.arguments.message && (
              <div className="p-1.5 rounded bg-surface-2 border border-line text-text italic">
                "{current.arguments.message}"
              </div>
            )}
          </div>
        )}

        {/* T4 File Delete Structured Callout */}
        {(current.tier === "T4" || current.tool_name.includes("delete")) && (
          <div className="mt-2 p-2.5 rounded-md bg-danger-soft border border-danger/30 text-xs space-y-1">
            <div className="text-danger font-bold text-xs">
              T4 Destructive Operation: Windows Recycle Bin Removal
            </div>
            {(current.arguments?.file_path || current.arguments?.path || current.arguments?.file_name) && (
              <div className="text-text">
                <span className="text-text-3">Target Path:</span>{" "}
                <span className="font-mono text-danger">
                  {current.arguments.file_path || current.arguments.path || current.arguments.file_name}
                </span>
              </div>
            )}
            <div className="text-xs text-text-3">
              A pre-deletion snapshot is automatically captured in local data storage for rollback safety.
            </div>
          </div>
        )}

        {current.preview && typeof current.preview !== "string" && !current.tool_name.includes("whatsapp") && (
          <div className="text-xs text-text-3">
            {current.preview.description && (
              <div className="whitespace-pre-wrap text-text-3">{current.preview.description}</div>
            )}
          </div>
        )}
      </div>

      <div className="flex items-center justify-between gap-3 pt-1">
        <div className="flex items-center gap-1 text-xs text-text-3">
          Shortcuts: <Keycap>A</Keycap> Approve, <Keycap>D</Keycap> Deny
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant="danger"
            size="sm"
            disabled={isSubmitting}
            onClick={handleDeny}
            className="gap-1.5"
          >
            <X size={14} />
            Deny (D)
          </Button>
          <Button
            variant="primary"
            size="sm"
            disabled={isSubmitting}
            onClick={handleApprove}
            className="gap-1.5"
          >
            <Check size={14} />
            Approve (A)
          </Button>
        </div>
      </div>
    </div>
  );
};
