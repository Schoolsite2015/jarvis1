import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  FileText,
  MessageSquare,
  Play,
  Plus,
  RotateCcw,
  Shield,
  Sparkles,
  Trash2,
  UserCheck,
  XCircle,
} from "lucide-react";
import { getBaseUrl, getSessionToken } from "../api/client";
import { ApplicationsPanel } from "./ApplicationsPanel";
import {
  Banner,
  Button,
  Card,
  Chip,
  EmptyState,
  Input,
  Modal,
  NumberInput,
  Select,
  Tabs,
} from "./ui";
import { formatKolkataAbsolute, formatSentenceCaseTag } from "../utils/format";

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

const SCOPE_OPTIONS = [
  { value: "folder", label: "Folder (Desktop, Documents, Downloads)" },
  { value: "app", label: "Application (executable)" },
];

export const DesktopOperatorPanel: React.FC<Props> = ({ token, onSelectApprovalTab }) => {
  const [activeTab, setActiveTab] = useState<"command" | "grants" | "contacts" | "artifacts">(
    "command"
  );
  const [commandPrompt, setCommandPrompt] = useState("");
  const [isExecuting, setIsExecuting] = useState(false);
  const [clarificationQuestion, setClarificationQuestion] = useState<string | null>(null);
  const [executionResult, setExecutionResult] = useState<any | null>(null);

  const [contacts, setContacts] = useState<OperatorContact[]>([]);
  const [grants, setGrants] = useState<TrustGrant[]>([]);
  const [artifacts, setArtifacts] = useState<OperatorArtifact[]>([]);
  const [workflows, setWorkflows] = useState<WorkflowRunState[]>([]);
  const [waLimits, setWaLimits] = useState<WhatsAppLimits | null>(null);

  const [showGrantModal, setShowGrantModal] = useState(false);
  const [newGrantType, setNewGrantType] = useState<"folder" | "app">("folder");
  const [newGrantTarget, setNewGrantTarget] = useState("");
  const [newGrantHours, setNewGrantHours] = useState("2");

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
    } catch {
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
          duration_hours: Number(newGrantHours) || 2,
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
    <div className="flex-1 flex flex-col space-y-4 overflow-hidden min-h-0">
      {/* Top Telemetry & Controls Bar */}
      <Card className="p-3.5 flex flex-wrap items-center justify-between gap-3 text-xs shrink-0">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2 text-text">
            <Shield size={16} className="text-text-2" aria-hidden="true" />
            <span className="font-semibold text-sm">Desktop Operator Engine</span>
          </div>
          <span className="text-line-strong" aria-hidden="true">
            |
          </span>
          <div className="flex items-center gap-1.5 text-text-2">
            <Clock size={14} className="text-warning" aria-hidden="true" />
            <span>Active trust grants: {grants.length}</span>
          </div>
        </div>

        <div className="flex items-center gap-2 px-3 py-1 rounded-full bg-surface-2 border border-line text-xs">
          <MessageSquare size={13} className="text-success" aria-hidden="true" />
          <span className="text-text-3">WhatsApp:</span>
          {waLimits ? (
            <span
              className={
                waLimits.can_send ? "text-success font-medium" : "text-warning font-medium"
              }
            >
              {waLimits.hourly_count}/{waLimits.hourly_limit} hr · {waLimits.daily_count}/
              {waLimits.daily_limit} day
            </span>
          ) : (
            <span className="text-text-3">—</span>
          )}
        </div>
      </Card>

      <ApplicationsPanel />

      <Tabs
        activeId={activeTab}
        onChange={(id) => setActiveTab(id as any)}
        ariaLabel="Desktop operator sections"
        items={[
          { id: "command", label: "Directive / Workflows", icon: <Play size={14} /> },
          {
            id: "grants",
            label: "Turbo+ Trust Grants",
            badge: grants.length,
            icon: <Shield size={14} />,
          },
          {
            id: "contacts",
            label: "Contacts Allowlist",
            badge: contacts.length,
            icon: <UserCheck size={14} />,
          },
          {
            id: "artifacts",
            label: "Artifact Registry",
            badge: artifacts.length,
            icon: <FileText size={14} />,
          },
        ]}
      />

      {/* Tab 1: Directive & Workflows */}
      {activeTab === "command" && (
        <div className="flex-1 flex flex-col space-y-4 overflow-y-auto pr-1 min-h-0">
          <Card className="space-y-3 shrink-0">
            <div className="flex items-center gap-2 text-xs font-semibold text-text">
              <Sparkles size={14} className="text-warning" aria-hidden="true" />
              <span>Natural-language operator command (English / Hinglish)</span>
            </div>
            <form onSubmit={handleSendCommand} className="flex flex-wrap sm:flex-nowrap gap-2">
              <div className="flex-1 min-w-0">
                <Input
                  value={commandPrompt}
                  onChange={(e) => setCommandPrompt(e.target.value)}
                  placeholder='e.g. "Open Notepad and write Kal lab test hai, save as notes.txt on Desktop"'
                  disabled={isExecuting}
                />
              </div>
              <Button
                type="submit"
                variant="primary"
                disabled={isExecuting || !commandPrompt.trim()}
              >
                {isExecuting ? "Executing..." : "Dispatch"}
              </Button>
            </form>

            {clarificationQuestion && (
              <Banner tone="warning">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="flex items-center gap-2">
                    <AlertTriangle size={14} />
                    <span>{clarificationQuestion}</span>
                  </div>
                  <span className="text-text-3">Slot missing — please refine directive</span>
                </div>
              </Banner>
            )}

            {executionResult && (
              <Banner
                tone={
                  executionResult.status === "failed"
                    ? "danger"
                    : executionResult.status === "waiting_approval"
                    ? "warning"
                    : "success"
                }
                title={`Status: ${formatSentenceCaseTag(executionResult.status)}`}
              >
                {executionResult.preview && (
                  <pre className="whitespace-pre-wrap text-xs mt-1">{executionResult.preview}</pre>
                )}
                {executionResult.error && <div className="text-xs">Error: {executionResult.error}</div>}
              </Banner>
            )}
          </Card>

          <Card className="flex-1 space-y-3 overflow-y-auto min-h-0">
            <h4 className="text-xs font-semibold text-text">
              Recent workflow executions ({workflows.length})
            </h4>

            {workflows.length === 0 ? (
              <EmptyState
                icon={<Play size={20} />}
                title="No recent operator workflows recorded"
                help="Submitted natural-language operator commands and step verifications appear here."
              />
            ) : (
              <div className="space-y-3">
                {workflows.map((wf) => (
                  <div
                    key={wf.id}
                    className="p-3.5 rounded-[14px] bg-surface-2 border border-line space-y-2 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-text">{wf.recipe_name}</span>
                        <code className="text-xs text-text-3 font-mono">{wf.id}</code>
                      </div>
                      <Chip
                        tone={
                          wf.status === "completed"
                            ? "success"
                            : wf.status === "waiting_user"
                            ? "warning"
                            : wf.status === "failed"
                            ? "danger"
                            : "neutral"
                        }
                      >
                        {formatSentenceCaseTag(wf.status)}
                      </Chip>
                    </div>

                    {wf.step_results && wf.step_results.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {wf.step_results.map((step, idx) => (
                          <Chip
                            key={idx}
                            tone={step.verification?.verified ? "success" : "danger"}
                            icon={
                              step.verification?.verified ? (
                                <CheckCircle2 size={12} />
                              ) : (
                                <XCircle size={12} />
                              )
                            }
                          >
                            {step.step_id}
                          </Chip>
                        ))}
                      </div>
                    )}

                    {wf.status === "waiting_user" && (
                      <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-line">
                        <span className="text-xs text-warning">
                          File created and reminder set. Click when review is finished:
                        </span>
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => handleFollowUpDone(wf.id)}
                        >
                          Done checking (request delete)
                        </Button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      )}

      {/* Tab 2: Turbo+ Trust Grants */}
      {activeTab === "grants" && (
        <div className="flex-1 flex flex-col space-y-3 overflow-y-auto min-h-0">
          <Card className="p-3.5 flex flex-wrap items-center justify-between gap-3 text-xs shrink-0">
            <div>
              <div className="font-semibold text-sm text-text">Active scoped trust grants</div>
              <div className="text-xs text-text-3">
                T1 & T2 actions run automatically within scoped grants. T3 & T4 always require approval.
              </div>
            </div>
            <Button variant="primary" size="sm" onClick={() => setShowGrantModal(true)} className="gap-1.5">
              <Plus size={14} aria-hidden="true" />
              Grant new scope
            </Button>
          </Card>

          <div className="space-y-2">
            {grants.length === 0 ? (
              <EmptyState
                icon={<Shield size={20} />}
                title="No active trust grants"
                help="JARVIS will request preview and confirmation for all T2+ actions."
              />
            ) : (
              grants.map((g) => (
                <Card key={g.id} className="p-3.5 flex flex-wrap items-center justify-between gap-3 text-xs">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <Chip>{formatSentenceCaseTag(g.scope_type)}</Chip>
                      <span className="font-semibold text-text">{g.scope_target}</span>
                      <span className="text-text-3">Max tier: {g.max_tier}</span>
                    </div>
                    <div className="text-text-3">
                      Expires: {formatKolkataAbsolute(g.expires_at)}
                    </div>
                  </div>
                  <Button
                    variant="danger"
                    size="sm"
                    onClick={() => handleRevokeGrant(g.id)}
                    className="gap-1.5"
                  >
                    <RotateCcw size={12} aria-hidden="true" />
                    Revoke
                  </Button>
                </Card>
              ))
            )}
          </div>
        </div>
      )}

      {/* Tab 3: Contacts Allowlist */}
      {activeTab === "contacts" && (
        <div className="flex-1 flex flex-col space-y-3 overflow-y-auto min-h-0">
          <Card className="p-3.5 flex flex-wrap items-center justify-between gap-3 text-xs shrink-0">
            <div>
              <div className="font-semibold text-sm text-text">
                WhatsApp & communications allowlist
              </div>
              <div className="text-xs text-text-3">
                JARVIS only dispatches WhatsApp messages to explicitly approved contacts.
              </div>
            </div>
            <Button variant="primary" size="sm" onClick={() => setShowContactModal(true)} className="gap-1.5">
              <Plus size={14} aria-hidden="true" />
              Add contact
            </Button>
          </Card>

          <div className="space-y-2">
            {contacts.length === 0 ? (
              <EmptyState
                icon={<UserCheck size={20} />}
                title="No contacts in allowlist"
                help="Add trusted contacts above before using WhatsApp dispatch workflows."
              />
            ) : (
              contacts.map((c) => (
                <Card key={c.id} className="p-3.5 flex items-center justify-between gap-3 text-xs">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-sm text-text">{c.name}</span>
                      <span className="text-success font-mono text-xs">{c.phone_e164}</span>
                    </div>
                    {c.aliases && c.aliases.length > 0 && (
                      <div className="text-text-3">Aliases: {c.aliases.join(", ")}</div>
                    )}
                  </div>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => handleDeleteContact(c.id)}
                    title="Delete contact"
                    aria-label={`Delete contact ${c.name}`}
                    className="text-danger"
                  >
                    <Trash2 size={14} />
                  </Button>
                </Card>
              ))
            )}
          </div>
        </div>
      )}

      {/* Tab 4: Artifact Registry */}
      {activeTab === "artifacts" && (
        <div className="flex-1 flex flex-col space-y-3 overflow-y-auto min-h-0">
          <Card className="p-3.5 text-xs shrink-0">
            <div className="font-semibold text-sm text-text">
              Artifact registry (Files made by JARVIS)
            </div>
            <div className="text-text-3">
              Every file created by JARVIS is tracked with SHA-256 hash verification.
            </div>
          </Card>

          <div className="space-y-2">
            {artifacts.length === 0 ? (
              <EmptyState
                icon={<FileText size={20} />}
                title="No artifacts recorded yet"
                help="Files created through operator workflows appear here with SHA-256 checksums."
              />
            ) : (
              artifacts.map((art) => (
                <Card key={art.id} className="p-3.5 space-y-1.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-text truncate max-w-lg" title={art.canonical_path}>
                      {art.canonical_path}
                    </span>
                    <Chip
                      tone={
                        art.status === "active"
                          ? "success"
                          : art.status === "deleted"
                          ? "danger"
                          : "warning"
                      }
                    >
                      {formatSentenceCaseTag(art.status)}
                    </Chip>
                  </div>
                  <div className="flex flex-wrap items-center gap-4 text-xs text-text-3 font-mono">
                    <span>Size: {art.size_bytes} B</span>
                    <span>Workflow: {art.recipe_name || "manual"}</span>
                    <span>Hash: {art.sha256_hash.substring(0, 12)}…</span>
                    <span>Created: {formatKolkataAbsolute(art.created_at)}</span>
                  </div>
                </Card>
              ))
            )}
          </div>
        </div>
      )}

      {/* Modal: New Trust Grant */}
      <Modal
        open={showGrantModal}
        onClose={() => setShowGrantModal(false)}
        title="Create Turbo+ trust grant"
        size="sm"
      >
        <form onSubmit={handleCreateGrant} className="space-y-3.5">
          <Select
            label="Scope type"
            ariaLabel="Trust grant scope type"
            value={newGrantType}
            onChange={(val) => setNewGrantType(val as "folder" | "app")}
            options={SCOPE_OPTIONS}
          />
          <Input
            label="Target path or application name"
            value={newGrantTarget}
            onChange={(e) => setNewGrantTarget(e.target.value)}
            placeholder="e.g. Desktop or C:\Users\pc\Desktop"
            required
          />
          <NumberInput
            label="Duration (hours, max 8)"
            ariaLabel="Grant duration hours"
            value={newGrantHours}
            onChange={setNewGrantHours}
            min={0.5}
            max={8}
            step={0.5}
          />
          <div className="pt-2 flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setShowGrantModal(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary">
              Create grant
            </Button>
          </div>
        </form>
      </Modal>

      {/* Modal: Add Contact */}
      <Modal
        open={showContactModal}
        onClose={() => setShowContactModal(false)}
        title="Add WhatsApp contact"
        size="sm"
      >
        <form onSubmit={handleAddContact} className="space-y-3.5">
          <Input
            label="Full name"
            value={newContactName}
            onChange={(e) => setNewContactName(e.target.value)}
            placeholder="e.g. Rahul Sharma"
            required
          />
          <Input
            label="Phone (E.164 with country code)"
            value={newContactPhone}
            onChange={(e) => setNewContactPhone(e.target.value)}
            placeholder="e.g. +919876543210"
            required
          />
          <Input
            label="Aliases (comma-separated nicknames)"
            value={newContactAliases}
            onChange={(e) => setNewContactAliases(e.target.value)}
            placeholder="e.g. rahul, bhai"
          />
          <div className="pt-2 flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setShowContactModal(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary">
              Save contact
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
