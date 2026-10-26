import React, { useState, useEffect, useCallback } from "react";
import {
  Shield,
  Clock,
  UserCheck,
  FileText,
  Play,
  RotateCcw,
  Trash2,
  Plus,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  MessageSquare,
  Sparkles,
} from "lucide-react";
import { getSessionToken, getBaseUrl } from "../api/client";
import { ApplicationsPanel } from "./ApplicationsPanel";

interface OperatorContact {
  id: string;
  name: string;
  aliases: string[];
  phone_e164: string;
  notes: string;
  created_at: string;
}

interface TrustGrant {
  id: string;
  scope_type: "folder" | "app";
  scope_target: string;
  max_tier: string;
  granted_at: string;
  expires_at: string;
  is_revoked: boolean;
}

interface OperatorArtifact {
  id: string;
  path: string;
  canonical_path: string;
  sha256_hash: string;
  size_bytes: number;
  workflow_id: string | null;
  recipe_name: string | null;
  status: "active" | "pending_delete" | "deleted" | "restored";
  snapshot_path: string | null;
  created_at: string;
}

interface WorkflowRunState {
  id: string;
  recipe_name: string;
  status: "running" | "waiting_approval" | "waiting_user" | "completed" | "failed" | "cancelled";
  slots: Record<string, any>;
  current_step_idx: number;
  step_results: Array<{
    step_id: string;
    tool: string;
    output?: any;
    verification?: { verified: boolean; error?: string };
    error?: string;
  }>;
  linked_job_id?: string;
  linked_artifact_id?: string;
  created_at: string;
}

interface WhatsAppLimits {
  hourly_count: number;
  hourly_limit: number;
  daily_count: number;
  daily_limit: number;
  can_send: boolean;
  cooldown_seconds_remaining: number;
}

interface Props {
  token?: string | null;
  onSelectApprovalTab?: () => void;
}

export const DesktopOperatorPanel: React.FC<Props> = ({ token, onSelectApprovalTab }) => {
  const [activeTab, setActiveTab] = useState<"command" | "grants" | "contacts" | "artifacts">("command");
  const [commandPrompt, setCommandPrompt] = useState("");
  const [isExecuting, setIsExecuting] = useState(false);
  const [clarificationQuestion, setClarificationQuestion] = useState<string | null>(null);
  const [executionResult, setExecutionResult] = useState<any | null>(null);

  // Data states
  const [contacts, setContacts] = useState<OperatorContact[]>([]);
  const [grants, setGrants] = useState<TrustGrant[]>([]);
  const [artifacts, setArtifacts] = useState<OperatorArtifact[]>([]);
  const [workflows, setWorkflows] = useState<WorkflowRunState[]>([]);
  const [waLimits, setWaLimits] = useState<WhatsAppLimits | null>(null);

  // New grant form state
  const [showGrantModal, setShowGrantModal] = useState(false);
  const [newGrantType, setNewGrantType] = useState<"folder" | "app">("folder");
  const [newGrantTarget, setNewGrantTarget] = useState("");
  const [newGrantHours, setNewGrantHours] = useState(2.0);

  // New contact form state
  const [showContactModal, setShowContactModal] = useState(false);
  const [newContactName, setNewContactName] = useState("");
  const [newContactPhone, setNewContactPhone] = useState("");
  const [newContactAliases, setNewContactAliases] = useState("");

  const authHeaders = useCallback(() => {
    const activeToken = token || getSessionToken();
    return {
      "Content-Type": "application/json",
      ...(activeToken ? { Authorization: `Bearer ${activeToken}` } : {}),
    };
  }, [token]);

  const isMountedRef = React.useRef(true);
  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
    };
  }, []);

  const fetchData = useCallback(async () => {
    try {
      const [cRes, gRes, aRes, wRes, lRes] = await Promise.all([
        fetch(`${getBaseUrl()}/operator/contacts`, { headers: authHeaders() }),
        fetch(`${getBaseUrl()}/operator/grants`, { headers: authHeaders() }),
        fetch(`${getBaseUrl()}/operator/artifacts`, { headers: authHeaders() }),
        fetch(`${getBaseUrl()}/operator/workflows`, { headers: authHeaders() }),
        fetch(`${getBaseUrl()}/operator/whatsapp/limits`, { headers: authHeaders() }),
      ]);

      if (!isMountedRef.current) return;
      if (cRes.ok) setContacts(await cRes.json());
      if (gRes.ok) setGrants(await gRes.json());
      if (aRes.ok) setArtifacts(await aRes.json());
      if (wRes.ok) setWorkflows(await wRes.json());
      if (lRes.ok) setWaLimits(await lRes.json());
    } catch (e) {
      // Ignored in test / offline
    }
  }, [authHeaders]);

  useEffect(() => {
    fetchData();
    const interval = setInterval(() => {
      if (isMountedRef.current) fetchData();
    }, 4000);
    return () => clearInterval(interval);
  }, [fetchData]);

  const handleSendCommand = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!commandPrompt.trim() || isExecuting) return;

    setIsExecuting(true);
    setClarificationQuestion(null);
    setExecutionResult(null);

    try {
      const res = await fetch(`${getBaseUrl()}/operator/command`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({ prompt: commandPrompt, task_id: crypto.randomUUID() }),
      });

      const data = await res.json();
      if (data.status === "clarification_needed") {
        setClarificationQuestion(data.question);
      } else {
        setExecutionResult(data);
        fetchData();
      }
    } catch (err) {
      setExecutionResult({ status: "failed", error: String(err) });
    } finally {
      setIsExecuting(false);
    }
  };

  const handleFollowUpDone = async (runId: string) => {
    try {
      const res = await fetch(`${getBaseUrl()}/operator/follow-up/done`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({ run_id: runId }),
      });
      const data = await res.json();
      if (data.approval_id && onSelectApprovalTab) {
        onSelectApprovalTab();
      }
      fetchData();
    } catch (err) {
      console.error("Failed to signal review done:", err);
    }
  };

  const handleCreateGrant = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newGrantTarget.trim()) return;

    try {
      await fetch(`${getBaseUrl()}/operator/grants`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({
          scope_type: newGrantType,
          scope_target: newGrantTarget.trim(),
          duration_hours: Number(newGrantHours),
          max_tier: "T2",
        }),
      });
      setShowGrantModal(false);
      setNewGrantTarget("");
      fetchData();
    } catch (err) {
      console.error("Failed creating trust grant:", err);
    }
  };

  const handleRevokeGrant = async (id: string) => {
    try {
      await fetch(`${getBaseUrl()}/operator/grants/${id}/revoke`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({}),
      });
      fetchData();
    } catch (err) {
      console.error("Failed revoking trust grant:", err);
    }
  };

  const handleAddContact = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newContactName.trim() || !newContactPhone.trim()) return;

    const aliases = newContactAliases
      .split(",")
      .map((a) => a.trim())
      .filter(Boolean);

    try {
      await fetch(`${getBaseUrl()}/operator/contacts`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({
          name: newContactName.trim(),
          phone_e164: newContactPhone.trim(),
          aliases,
          notes: "Added via HUD Operator Panel",
        }),
      });
      setShowContactModal(false);
      setNewContactName("");
      setNewContactPhone("");
      setNewContactAliases("");
      fetchData();
    } catch (err) {
      console.error("Failed adding contact:", err);
    }
  };

  const handleDeleteContact = async (id: string) => {
    try {
      await fetch(`${getBaseUrl()}/operator/contacts/${id}`, {
        method: "DELETE",
        headers: authHeaders(),
      });
      fetchData();
    } catch (err) {
      console.error("Failed deleting contact:", err);
    }
  };

  return (
    <div className="flex-1 flex flex-col space-y-4 overflow-hidden font-mono">
      {/* Top Telemetry & Controls Bar */}
      <div className="flex items-center justify-between p-3 rounded bg-panelDark/80 border border-cyanGlow/25 text-xs">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-1.5 text-cyanGlow">
            <Shield size={16} />
            <span className="font-bold tracking-wider uppercase">Desktop Operator Engine</span>
          </div>
          <span className="text-white/20">|</span>
          <div className="flex items-center gap-1.5 text-steelMuted">
            <Clock size={14} className="text-amber-400" />
            <span>Active Trust Grants: {grants.length}</span>
          </div>
        </div>

        {/* WhatsApp Limits Widget */}
        <div className="flex items-center gap-2 px-2.5 py-1 rounded bg-black/40 border border-white/5 text-[11px]">
          <MessageSquare size={13} className="text-emerald-400" />
          <span className="text-steelMuted">WhatsApp:</span>
          {waLimits ? (
            <span className={waLimits.can_send ? "text-emerald-400 font-semibold" : "text-amber-400 font-semibold"}>
              {waLimits.hourly_count}/{waLimits.hourly_limit} hr | {waLimits.daily_count}/{waLimits.daily_limit} day
            </span>
          ) : (
            <span className="text-steelMuted">—</span>
          )}
        </div>
      </div>

      {/* Sub-tabs Navigation */}
      <ApplicationsPanel />
      <div className="flex items-center gap-2 border-b border-cyanGlow/20 pb-2 text-xs">
        <button
          onClick={() => setActiveTab("command")}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
            activeTab === "command"
              ? "bg-cyanGlow/20 border border-cyanGlow/50 text-cyanGlow font-bold"
              : "text-steelMuted hover:text-white hover:bg-white/5 border border-transparent"
          }`}
        >
          <Play size={14} />
          <span>DIRECTIVE / WORKFLOWS</span>
        </button>
        <button
          onClick={() => setActiveTab("grants")}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
            activeTab === "grants"
              ? "bg-cyanGlow/20 border border-cyanGlow/50 text-cyanGlow font-bold"
              : "text-steelMuted hover:text-white hover:bg-white/5 border border-transparent"
          }`}
        >
          <Shield size={14} />
          <span>TURBO+ TRUST GRANTS ({grants.length})</span>
        </button>
        <button
          onClick={() => setActiveTab("contacts")}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
            activeTab === "contacts"
              ? "bg-cyanGlow/20 border border-cyanGlow/50 text-cyanGlow font-bold"
              : "text-steelMuted hover:text-white hover:bg-white/5 border border-transparent"
          }`}
        >
          <UserCheck size={14} />
          <span>CONTACTS ALLOWLIST ({contacts.length})</span>
        </button>
        <button
          onClick={() => setActiveTab("artifacts")}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded transition cursor-pointer ${
            activeTab === "artifacts"
              ? "bg-cyanGlow/20 border border-cyanGlow/50 text-cyanGlow font-bold"
              : "text-steelMuted hover:text-white hover:bg-white/5 border border-transparent"
          }`}
        >
          <FileText size={14} />
          <span>ARTIFACT REGISTRY ({artifacts.length})</span>
        </button>
      </div>

      {/* Tab 1: Directive & Execution History */}
      {activeTab === "command" && (
        <div className="flex-1 flex flex-col space-y-4 overflow-y-auto pr-1">
          {/* Prompt Entry Card */}
          <div className="p-4 rounded bg-panelDark/80 border border-cyanGlow/25 space-y-3">
            <div className="flex items-center gap-2 text-xs font-bold text-cyanGlow uppercase">
              <Sparkles size={14} />
              <span>Natural-Language Operator Command (English / Hinglish)</span>
            </div>
            <form onSubmit={handleSendCommand} className="flex gap-2">
              <input
                type="text"
                value={commandPrompt}
                onChange={(e) => setCommandPrompt(e.target.value)}
                placeholder='e.g., "Open Notepad and write Kal lab test hai, save as notes.txt on Desktop and remind me to check it"'
                className="flex-1 px-3 py-2 rounded bg-black/60 border border-cyanGlow/30 text-white text-xs placeholder:text-steelMuted/60 focus:outline-none focus:border-cyanGlow"
                disabled={isExecuting}
              />
              <button
                type="submit"
                disabled={isExecuting || !commandPrompt.trim()}
                className="px-4 py-2 rounded bg-cyanGlow/20 border border-cyanGlow/50 text-cyanGlow hover:bg-cyanGlow/30 font-bold text-xs transition cursor-pointer disabled:opacity-50"
              >
                {isExecuting ? "EXECUTING..." : "DISPATCH"}
              </button>
            </form>

            {/* Clarification prompt */}
            {clarificationQuestion && (
              <div className="p-3 rounded bg-amber-500/10 border border-amber-500/30 text-amber-300 text-xs flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <AlertTriangle size={15} />
                  <span>{clarificationQuestion}</span>
                </div>
                <span className="text-[10px] text-amber-400/80">Slot missing — please refine directive</span>
              </div>
            )}

            {/* Immediate Result Card */}
            {executionResult && (
              <div
                className={`p-3 rounded text-xs border ${
                  executionResult.status === "failed"
                    ? "bg-crimsonCore/10 border-crimsonCore/40 text-crimsonCore"
                    : executionResult.status === "waiting_approval"
                    ? "bg-amber-500/10 border-amber-500/30 text-amber-300"
                    : "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
                }`}
              >
                <div className="font-bold uppercase tracking-wider mb-1">
                  Status: {executionResult.status}
                </div>
                {executionResult.preview && (
                  <pre className="whitespace-pre-wrap font-sans text-xs opacity-90 mt-1">
                    {executionResult.preview}
                  </pre>
                )}
                {executionResult.error && <div>Error: {executionResult.error}</div>}
              </div>
            )}
          </div>

          {/* Workflow Runs History */}
          <div className="flex-1 p-4 rounded bg-panelDark/80 border border-cyanGlow/25 space-y-3 overflow-y-auto">
            <h4 className="text-xs font-bold text-white uppercase tracking-wider">
              Recent Workflow Executions ({workflows.length})
            </h4>

            {workflows.length === 0 ? (
              <div className="text-center py-8 text-steelMuted text-xs">
                No recent operator workflows recorded.
              </div>
            ) : (
              <div className="space-y-3">
                {workflows.map((wf) => (
                  <div
                    key={wf.id}
                    className="p-3 rounded bg-black/50 border border-white/10 space-y-2 text-xs"
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-cyanGlow">{wf.recipe_name}</span>
                        <span className="text-[10px] text-steelMuted">[{wf.id}]</span>
                      </div>
                      <span
                        className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                          wf.status === "completed"
                            ? "bg-emerald-500/20 text-emerald-400 border border-emerald-500/30"
                            : wf.status === "waiting_user"
                            ? "bg-amber-500/20 text-amber-400 border border-amber-500/30 animate-pulse"
                            : wf.status === "failed"
                            ? "bg-crimsonCore/20 text-crimsonCore border border-crimsonCore/30"
                            : "bg-cyanGlow/20 text-cyanGlow border border-cyanGlow/30"
                        }`}
                      >
                        {wf.status}
                      </span>
                    </div>

                    {/* Step-by-step progress badges */}
                    {wf.step_results && wf.step_results.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {wf.step_results.map((step, idx) => (
                          <div
                            key={idx}
                            className={`flex items-center gap-1 px-2 py-0.5 rounded text-[10px] border ${
                              step.verification?.verified
                                ? "bg-emerald-950/40 border-emerald-500/30 text-emerald-300"
                                : "bg-crimsonCore/10 border-crimsonCore/30 text-crimsonCore"
                            }`}
                          >
                            {step.verification?.verified ? (
                              <CheckCircle2 size={11} className="text-emerald-400" />
                            ) : (
                              <XCircle size={11} className="text-crimsonCore" />
                            )}
                            <span>{step.step_id}</span>
                          </div>
                        ))}
                      </div>
                    )}

                    {/* Action button if waiting for user review */}
                    {wf.status === "waiting_user" && (
                      <div className="flex items-center justify-between pt-2 border-t border-white/5">
                        <span className="text-[11px] text-amber-300">
                          File created and reminder set. Click when review is finished:
                        </span>
                        <button
                          onClick={() => handleFollowUpDone(wf.id)}
                          className="px-3 py-1 rounded bg-amber-500/20 border border-amber-500/40 text-amber-300 hover:bg-amber-500/30 text-xs font-bold transition cursor-pointer"
                        >
                          I'M DONE CHECKING (REQUEST DELETE)
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Tab 2: Turbo+ Trust Grants */}
      {activeTab === "grants" && (
        <div className="flex-1 flex flex-col space-y-4 overflow-y-auto">
          <div className="flex items-center justify-between p-3 rounded bg-panelDark/80 border border-cyanGlow/25 text-xs">
            <div>
              <div className="font-bold text-white uppercase">Active Scoped Trust Grants</div>
              <div className="text-[11px] text-steelMuted">
                T1 & T2 actions run automatically without prompt inside scoped grants. T3 & T4 ALWAYS require approval.
              </div>
            </div>
            <button
              onClick={() => setShowGrantModal(true)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded bg-cyanGlow/20 border border-cyanGlow/50 text-cyanGlow hover:bg-cyanGlow/30 font-bold transition cursor-pointer text-xs"
            >
              <Plus size={14} />
              <span>GRANT NEW SCOPE</span>
            </button>
          </div>

          {/* Grants List */}
          <div className="space-y-2">
            {grants.length === 0 ? (
              <div className="text-center py-10 rounded bg-panelDark/80 border border-white/5 text-steelMuted text-xs">
                No active trust grants. JARVIS will request preview & confirmation for all T2+ actions.
              </div>
            ) : (
              grants.map((g) => (
                <div
                  key={g.id}
                  className="flex items-center justify-between p-3 rounded bg-panelDark/80 border border-cyanGlow/25 text-xs"
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="px-2 py-0.5 rounded bg-cyanGlow/10 text-cyanGlow font-bold text-[10px] uppercase">
                        {g.scope_type}
                      </span>
                      <span className="font-semibold text-white">{g.scope_target}</span>
                      <span className="text-[10px] text-steelMuted">Max: {g.max_tier}</span>
                    </div>
                    <div className="text-[10px] text-steelMuted">
                      Expires at: {new Date(g.expires_at).toLocaleTimeString()} ({g.expires_at})
                    </div>
                  </div>
                  <button
                    onClick={() => handleRevokeGrant(g.id)}
                    className="flex items-center gap-1 px-2.5 py-1 rounded bg-crimsonCore/20 border border-crimsonCore/40 text-crimsonCore hover:bg-crimsonCore/30 text-xs font-bold transition cursor-pointer"
                  >
                    <RotateCcw size={12} />
                    <span>REVOKE</span>
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* Tab 3: Contacts Allowlist */}
      {activeTab === "contacts" && (
        <div className="flex-1 flex flex-col space-y-4 overflow-y-auto">
          <div className="flex items-center justify-between p-3 rounded bg-panelDark/80 border border-cyanGlow/25 text-xs">
            <div>
              <div className="font-bold text-white uppercase">WhatsApp & Communications Allowlist</div>
              <div className="text-[11px] text-steelMuted">
                JARVIS only dispatches WhatsApp messages to explicitly approved contacts. Never scrapes your address book.
              </div>
            </div>
            <button
              onClick={() => setShowContactModal(true)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded bg-cyanGlow/20 border border-cyanGlow/50 text-cyanGlow hover:bg-cyanGlow/30 font-bold transition cursor-pointer text-xs"
            >
              <Plus size={14} />
              <span>ADD CONTACT</span>
            </button>
          </div>

          <div className="space-y-2">
            {contacts.length === 0 ? (
              <div className="text-center py-10 rounded bg-panelDark/80 border border-white/5 text-steelMuted text-xs">
                No contacts in allowlist. Add your trusted contacts above.
              </div>
            ) : (
              contacts.map((c) => (
                <div
                  key={c.id}
                  className="flex items-center justify-between p-3 rounded bg-panelDark/80 border border-cyanGlow/25 text-xs"
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-white">{c.name}</span>
                      <span className="text-emerald-400 font-mono text-[11px]">{c.phone_e164}</span>
                    </div>
                    {c.aliases && c.aliases.length > 0 && (
                      <div className="text-[10px] text-steelMuted">
                        Aliases: {c.aliases.join(", ")}
                      </div>
                    )}
                  </div>
                  <button
                    onClick={() => handleDeleteContact(c.id)}
                    className="p-1.5 rounded text-steelMuted hover:text-crimsonCore hover:bg-crimsonCore/10 transition cursor-pointer"
                    title="Delete Contact"
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* Tab 4: Artifact Registry */}
      {activeTab === "artifacts" && (
        <div className="flex-1 flex flex-col space-y-4 overflow-y-auto">
          <div className="p-3 rounded bg-panelDark/80 border border-cyanGlow/25 text-xs">
            <div className="font-bold text-white uppercase">Artifact Registry ("Files Made by JARVIS")</div>
            <div className="text-[11px] text-steelMuted">
              Every file created by JARVIS is tracked with SHA-256 hash. Enables reliable "delete that file" resolution.
            </div>
          </div>

          <div className="space-y-2">
            {artifacts.length === 0 ? (
              <div className="text-center py-10 rounded bg-panelDark/80 border border-white/5 text-steelMuted text-xs">
                No artifacts recorded yet.
              </div>
            ) : (
              artifacts.map((art) => (
                <div
                  key={art.id}
                  className="p-3 rounded bg-panelDark/80 border border-cyanGlow/25 space-y-1 text-xs"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-white truncate max-w-lg" title={art.canonical_path}>
                      {art.canonical_path}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                        art.status === "active"
                          ? "bg-emerald-500/20 text-emerald-400"
                          : art.status === "deleted"
                          ? "bg-crimsonCore/20 text-crimsonCore"
                          : "bg-amber-500/20 text-amber-400"
                      }`}
                    >
                      {art.status}
                    </span>
                  </div>
                  <div className="flex items-center gap-4 text-[10px] text-steelMuted">
                    <span>Size: {art.size_bytes} B</span>
                    <span>Workflow: {art.recipe_name || "manual"}</span>
                    <span>Hash: {art.sha256_hash.substring(0, 12)}...</span>
                    <span>Created: {new Date(art.created_at).toLocaleTimeString()}</span>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* Modal: New Trust Grant */}
      {showGrantModal && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="w-full max-w-md p-5 rounded-lg bg-panelDark border border-cyanGlow/40 space-y-4 font-mono text-xs shadow-2xl">
            <div className="flex items-center justify-between border-b border-cyanGlow/20 pb-2">
              <span className="font-bold text-cyanGlow uppercase">Create Turbo+ Trust Grant</span>
              <button
                onClick={() => setShowGrantModal(false)}
                className="text-steelMuted hover:text-white"
              >
                ✕
              </button>
            </div>
            <form onSubmit={handleCreateGrant} className="space-y-3">
              <div>
                <label className="block text-steelMuted mb-1">Scope Type</label>
                <select
                  value={newGrantType}
                  onChange={(e: any) => setNewGrantType(e.target.value)}
                  className="w-full px-3 py-2 rounded bg-black/60 border border-cyanGlow/30 text-white focus:outline-none"
                >
                  <option value="folder">Folder (Desktop, Documents, Downloads)</option>
                  <option value="app">Application (Executable)</option>
                </select>
              </div>
              <div>
                <label className="block text-steelMuted mb-1">Target Path / Name</label>
                <input
                  type="text"
                  value={newGrantTarget}
                  onChange={(e) => setNewGrantTarget(e.target.value)}
                  placeholder="e.g. Desktop or C:\Users\pc\Desktop"
                  className="w-full px-3 py-2 rounded bg-black/60 border border-cyanGlow/30 text-white focus:outline-none"
                  required
                />
              </div>
              <div>
                <label className="block text-steelMuted mb-1">Duration (Hours, Max 8.0)</label>
                <input
                  type="number"
                  min="0.5"
                  max="8.0"
                  step="0.5"
                  value={newGrantHours}
                  onChange={(e) => setNewGrantHours(Number(e.target.value))}
                  className="w-full px-3 py-2 rounded bg-black/60 border border-cyanGlow/30 text-white focus:outline-none"
                  required
                />
              </div>
              <div className="pt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowGrantModal(false)}
                  className="px-3 py-1.5 rounded border border-white/20 text-steelMuted hover:text-white"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-1.5 rounded bg-cyanGlow/20 border border-cyanGlow/50 text-cyanGlow hover:bg-cyanGlow/30 font-bold"
                >
                  Create Grant
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Add Contact */}
      {showContactModal && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="w-full max-w-md p-5 rounded-lg bg-panelDark border border-cyanGlow/40 space-y-4 font-mono text-xs shadow-2xl">
            <div className="flex items-center justify-between border-b border-cyanGlow/20 pb-2">
              <span className="font-bold text-cyanGlow uppercase">Add WhatsApp Contact</span>
              <button
                onClick={() => setShowContactModal(false)}
                className="text-steelMuted hover:text-white"
              >
                ✕
              </button>
            </div>
            <form onSubmit={handleAddContact} className="space-y-3">
              <div>
                <label className="block text-steelMuted mb-1">Full Name</label>
                <input
                  type="text"
                  value={newContactName}
                  onChange={(e) => setNewContactName(e.target.value)}
                  placeholder="e.g. Rahul Sharma"
                  className="w-full px-3 py-2 rounded bg-black/60 border border-cyanGlow/30 text-white focus:outline-none"
                  required
                />
              </div>
              <div>
                <label className="block text-steelMuted mb-1">Phone (E.164 with country code)</label>
                <input
                  type="text"
                  value={newContactPhone}
                  onChange={(e) => setNewContactPhone(e.target.value)}
                  placeholder="e.g. +919876543210"
                  className="w-full px-3 py-2 rounded bg-black/60 border border-cyanGlow/30 text-white focus:outline-none"
                  required
                />
              </div>
              <div>
                <label className="block text-steelMuted mb-1">Aliases (Comma-separated nicknames)</label>
                <input
                  type="text"
                  value={newContactAliases}
                  onChange={(e) => setNewContactAliases(e.target.value)}
                  placeholder="e.g. rahul, bhai, champ"
                  className="w-full px-3 py-2 rounded bg-black/60 border border-cyanGlow/30 text-white focus:outline-none"
                />
              </div>
              <div className="pt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowContactModal(false)}
                  className="px-3 py-1.5 rounded border border-white/20 text-steelMuted hover:text-white"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-1.5 rounded bg-cyanGlow/20 border border-cyanGlow/50 text-cyanGlow hover:bg-cyanGlow/30 font-bold"
                >
                  Save Contact
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
