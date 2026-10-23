import React, { useState, useEffect, useCallback } from "react";
import {
  UserCheck,
  Plus,
  Trash2,
  MessageSquare,
  Key,
} from "lucide-react";
import { getSessionToken } from "../api/client";

const BASE_URL = "http://127.0.0.1:8000";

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

interface WhatsAppLimits {
  hourly_count: number;
  hourly_limit: number;
  daily_count: number;
  daily_limit: number;
  can_send: boolean;
  cooldown_seconds_remaining: number;
}

export const OperatorSettingsPanel: React.FC = () => {
  const [contacts, setContacts] = useState<OperatorContact[]>([]);
  const [grants, setGrants] = useState<TrustGrant[]>([]);
  const [waLimits, setWaLimits] = useState<WhatsAppLimits | null>(null);

  // Modals
  const [showGrantModal, setShowGrantModal] = useState(false);
  const [newGrantType, setNewGrantType] = useState<"folder" | "app">("folder");
  const [newGrantTarget, setNewGrantTarget] = useState("");
  const [newGrantHours, setNewGrantHours] = useState(2.0);

  const [showContactModal, setShowContactModal] = useState(false);
  const [newContactName, setNewContactName] = useState("");
  const [newContactPhone, setNewContactPhone] = useState("");
  const [newContactAliases, setNewContactAliases] = useState("");

  const authHeaders = useCallback(() => {
    const activeToken = getSessionToken();
    return {
      "Content-Type": "application/json",
      ...(activeToken ? { Authorization: `Bearer ${activeToken}` } : {}),
    };
  }, []);

  const fetchData = useCallback(async () => {
    try {
      const [cRes, gRes, lRes] = await Promise.all([
        fetch(`${BASE_URL}/operator/contacts`, { headers: authHeaders() }),
        fetch(`${BASE_URL}/operator/grants`, { headers: authHeaders() }),
        fetch(`${BASE_URL}/operator/whatsapp/limits`, { headers: authHeaders() }),
      ]);
      if (cRes.ok) setContacts(await cRes.json());
      if (gRes.ok) setGrants(await gRes.json());
      if (lRes.ok) setWaLimits(await lRes.json());
    } catch {
      // Offline / tests
    }
  }, [authHeaders]);

  useEffect(() => {
    fetchData();
    const interval = setInterval(fetchData, 4000);
    return () => clearInterval(interval);
  }, [fetchData]);

  const handleCreateGrant = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newGrantTarget.trim()) return;
    try {
      await fetch(`${BASE_URL}/operator/grants`, {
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
      await fetch(`${BASE_URL}/operator/grants/${id}/revoke`, {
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
      await fetch(`${BASE_URL}/operator/contacts`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({
          name: newContactName.trim(),
          phone_e164: newContactPhone.trim(),
          aliases,
          notes: "Added via Settings",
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
      await fetch(`${BASE_URL}/operator/contacts/${id}`, {
        method: "DELETE",
        headers: authHeaders(),
      });
      fetchData();
    } catch (err) {
      console.error("Failed deleting contact:", err);
    }
  };

  return (
    <div className="space-y-6 max-w-4xl font-mono text-xs">
      {/* 1. WHATSAPP LIMITS & COUNTERS */}
      <div className="p-4 rounded-lg bg-panelDark/95 border border-cyanGlow/20 space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-cyanGlow font-bold">
            <MessageSquare size={16} />
            <span className="uppercase tracking-wider">WhatsApp Rate Limits & Safety Status</span>
          </div>
          <span
            className={`px-2 py-0.5 rounded text-[11px] font-bold ${
              waLimits?.can_send
                ? "bg-hudSuccess/20 text-hudSuccess border border-hudSuccess/40"
                : "bg-crimsonCore/20 text-crimsonCore border border-crimsonCore/40"
            }`}
          >
            {waLimits?.can_send ? "SENDING ALLOWED" : "RATE LIMITED / COOLDOWN"}
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div className="p-3 rounded bg-black/40 border border-white/5 space-y-1">
            <span className="text-steelMuted text-[11px]">Hourly Send Counter</span>
            <div className="text-lg font-bold text-white">
              {waLimits ? `${waLimits.hourly_count} / ${waLimits.hourly_limit}` : "—"}
            </div>
            <p className="text-[10px] text-steelMuted">Max 10 messages per rolling hour</p>
          </div>
          <div className="p-3 rounded bg-black/40 border border-white/5 space-y-1">
            <span className="text-steelMuted text-[11px]">Daily Send Counter</span>
            <div className="text-lg font-bold text-white">
              {waLimits ? `${waLimits.daily_count} / ${waLimits.daily_limit}` : "—"}
            </div>
            <p className="text-[10px] text-steelMuted">Max 40 messages per 24 hours</p>
          </div>
          <div className="p-3 rounded bg-black/40 border border-white/5 space-y-1">
            <span className="text-steelMuted text-[11px]">Cooldown Remaining</span>
            <div className="text-lg font-bold text-white">
              {waLimits ? `${waLimits.cooldown_seconds_remaining}s` : "0s"}
            </div>
            <p className="text-[10px] text-steelMuted">Min 5s cooldown between dispatches</p>
          </div>
        </div>
      </div>

      {/* 2. ALLOWED CONTACTS DIRECTORY */}
      <div className="p-4 rounded-lg bg-panelDark/95 border border-cyanGlow/20 space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-cyanGlow font-bold">
            <UserCheck size={16} />
            <span className="uppercase tracking-wider">Allowlisted Contacts Directory</span>
          </div>
          <button
            type="button"
            onClick={() => setShowContactModal(true)}
            className="px-2.5 py-1 rounded bg-cyanGlow/20 border border-cyanGlow/40 text-cyanGlow hover:bg-cyanGlow/30 font-semibold flex items-center gap-1 cursor-pointer"
          >
            <Plus size={12} />
            <span>Add Contact</span>
          </button>
        </div>

        {contacts.length === 0 ? (
          <div className="p-4 text-center text-steelMuted bg-black/30 rounded border border-white/5">
            No contacts configured. Add a contact with their E.164 phone number to enable WhatsApp messaging.
          </div>
        ) : (
          <div className="space-y-2">
            {contacts.map((c) => (
              <div
                key={c.id}
                className="p-3 rounded bg-black/40 border border-white/5 flex items-center justify-between gap-3"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-white font-bold">{c.name}</span>
                    <span className="text-cyanGlow text-[11px] font-mono">{c.phone_e164}</span>
                  </div>
                  {c.aliases && c.aliases.length > 0 && (
                    <div className="text-steelMuted text-[11px] mt-0.5">
                      Aliases: {c.aliases.join(", ")}
                    </div>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => handleDeleteContact(c.id)}
                  className="p-1 rounded text-steelMuted hover:text-crimsonCore transition cursor-pointer"
                  title="Remove Contact"
                >
                  <Trash2 size={14} />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 3. TURBO+ SCOPED TRUST GRANTS */}
      <div className="p-4 rounded-lg bg-panelDark/95 border border-cyanGlow/20 space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-cyanGlow font-bold">
            <Key size={16} />
            <span className="uppercase tracking-wider">Turbo+ Scoped Trust Grants</span>
          </div>
          <button
            type="button"
            onClick={() => setShowGrantModal(true)}
            className="px-2.5 py-1 rounded bg-cyanGlow/20 border border-cyanGlow/40 text-cyanGlow hover:bg-cyanGlow/30 font-semibold flex items-center gap-1 cursor-pointer"
          >
            <Plus size={12} />
            <span>New Trust Grant</span>
          </button>
        </div>

        <p className="text-[11px] text-steelMuted">
          Time-limited permissions allowing T2 automated modifications within strictly allowlisted folders or apps.
          <strong className="text-amber-400"> T3 external messaging and T4 file deletions can NEVER be bypassed.</strong>
        </p>

        {grants.filter((g) => !g.is_revoked).length === 0 ? (
          <div className="p-4 text-center text-steelMuted bg-black/30 rounded border border-white/5">
            No active trust grants. All T2+ operations require interactive confirmation tickets.
          </div>
        ) : (
          <div className="space-y-2">
            {grants
              .filter((g) => !g.is_revoked)
              .map((g) => (
                <div
                  key={g.id}
                  className="p-3 rounded bg-black/40 border border-white/5 flex items-center justify-between gap-3"
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className="px-1.5 py-0.2 rounded bg-cyanGlow/20 text-cyanGlow text-[10px] font-bold">
                        {g.max_tier}
                      </span>
                      <span className="text-white font-bold">{g.scope_target}</span>
                      <span className="text-steelMuted text-[10px]">({g.scope_type})</span>
                    </div>
                    <div className="text-steelMuted text-[10px]">
                      Expires at: {new Date(g.expires_at).toLocaleTimeString()}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleRevokeGrant(g.id)}
                    className="px-2 py-1 rounded bg-crimsonCore/20 border border-crimsonCore/40 text-crimsonCore hover:bg-crimsonCore/30 text-xs font-semibold cursor-pointer"
                  >
                    Revoke
                  </button>
                </div>
              ))}
          </div>
        )}
      </div>

      {/* CREATE GRANT MODAL */}
      {showGrantModal && (
        <div className="fixed inset-0 bg-black/80 flex items-center justify-center p-4 z-50">
          <form
            onSubmit={handleCreateGrant}
            className="w-full max-w-md p-4 rounded-lg bg-panelDark border border-cyanGlow/40 space-y-3"
          >
            <div className="flex items-center gap-2 text-cyanGlow font-bold">
              <Key size={16} />
              <span>Create Turbo+ Scoped Trust Grant</span>
            </div>
            <div className="space-y-2">
              <div>
                <label className="text-steelMuted text-[11px] block">Scope Type</label>
                <select
                  value={newGrantType}
                  onChange={(e) => setNewGrantType(e.target.value as any)}
                  className="w-full p-2 rounded bg-black/50 border border-white/10 text-white"
                >
                  <option value="folder">Target Folder</option>
                  <option value="app">Target Application</option>
                </select>
              </div>
              <div>
                <label className="text-steelMuted text-[11px] block">Scope Target (Canonical Path)</label>
                <input
                  type="text"
                  value={newGrantTarget}
                  onChange={(e) => setNewGrantTarget(e.target.value)}
                  placeholder={newGrantType === "folder" ? "C:\\Users\\pc\\Desktop" : "notepad"}
                  className="w-full p-2 rounded bg-black/50 border border-white/10 text-white"
                  required
                />
              </div>
              <div>
                <label className="text-steelMuted text-[11px] block">Duration (Hours, max 8)</label>
                <input
                  type="number"
                  min="0.5"
                  max="8"
                  step="0.5"
                  value={newGrantHours}
                  onChange={(e) => setNewGrantHours(parseFloat(e.target.value))}
                  className="w-full p-2 rounded bg-black/50 border border-white/10 text-white"
                />
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowGrantModal(false)}
                className="px-3 py-1 rounded bg-black/40 text-steelMuted hover:text-white"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="px-3 py-1 rounded bg-cyanGlow text-black font-bold hover:bg-cyanGlow/80"
              >
                Grant Trust
              </button>
            </div>
          </form>
        </div>
      )}

      {/* ADD CONTACT MODAL */}
      {showContactModal && (
        <div className="fixed inset-0 bg-black/80 flex items-center justify-center p-4 z-50">
          <form
            onSubmit={handleAddContact}
            className="w-full max-w-md p-4 rounded-lg bg-panelDark border border-cyanGlow/40 space-y-3"
          >
            <div className="flex items-center gap-2 text-cyanGlow font-bold">
              <UserCheck size={16} />
              <span>Add Allowlisted Contact</span>
            </div>
            <div className="space-y-2">
              <div>
                <label className="text-steelMuted text-[11px] block">Full Name / Label</label>
                <input
                  type="text"
                  value={newContactName}
                  onChange={(e) => setNewContactName(e.target.value)}
                  placeholder="e.g. Priya"
                  className="w-full p-2 rounded bg-black/50 border border-white/10 text-white"
                  required
                />
              </div>
              <div>
                <label className="text-steelMuted text-[11px] block">Phone Number (E.164 with country code)</label>
                <input
                  type="text"
                  value={newContactPhone}
                  onChange={(e) => setNewContactPhone(e.target.value)}
                  placeholder="+919876543210"
                  className="w-full p-2 rounded bg-black/50 border border-white/10 text-white"
                  required
                />
              </div>
              <div>
                <label className="text-steelMuted text-[11px] block">Aliases (comma-separated)</label>
                <input
                  type="text"
                  value={newContactAliases}
                  onChange={(e) => setNewContactAliases(e.target.value)}
                  placeholder="e.g. mummy, ma, mom"
                  className="w-full p-2 rounded bg-black/50 border border-white/10 text-white"
                />
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setShowContactModal(false)}
                className="px-3 py-1 rounded bg-black/40 text-steelMuted hover:text-white"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="px-3 py-1 rounded bg-cyanGlow text-black font-bold hover:bg-cyanGlow/80"
              >
                Save Contact
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
