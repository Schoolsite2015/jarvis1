import React, { useState, useEffect, useCallback } from "react";
import { UserCheck, Plus, Trash2, MessageSquare, Key } from "lucide-react";
import { getSessionToken, getBaseUrl } from "../api/client";
import { Banner, Button, Card, Chip, Input, Modal, NumberInput, Select } from "./ui";
import { formatKolkataAbsolute } from "../utils/format";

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

const SCOPE_OPTIONS = [
  { value: "folder", label: "Target folder" },
  { value: "app", label: "Target application" },
];

export const OperatorSettingsPanel: React.FC = () => {
  const [contacts, setContacts] = useState<OperatorContact[]>([]);
  const [grants, setGrants] = useState<TrustGrant[]>([]);
  const [waLimits, setWaLimits] = useState<WhatsAppLimits | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [showGrantModal, setShowGrantModal] = useState(false);
  const [newGrantType, setNewGrantType] = useState<"folder" | "app">("folder");
  const [newGrantTarget, setNewGrantTarget] = useState("");
  const [newGrantHours, setNewGrantHours] = useState("2");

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
        fetch(`${getBaseUrl()}/operator/contacts`, { headers: authHeaders() }),
        fetch(`${getBaseUrl()}/operator/grants`, { headers: authHeaders() }),
        fetch(`${getBaseUrl()}/operator/whatsapp/limits`, { headers: authHeaders() }),
      ]);
      if (cRes.ok) setContacts(await cRes.json());
      if (gRes.ok) setGrants(await gRes.json());
      if (lRes.ok) setWaLimits(await lRes.json());
    } catch {
      // Offline / unit tests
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
    setErrorMsg(null);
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
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to create trust grant");
    }
  };

  const handleRevokeGrant = async (id: string) => {
    setErrorMsg(null);
    try {
      await fetch(`${getBaseUrl()}/operator/grants/${id}`, {
        method: "DELETE",
        headers: authHeaders(),
      });
      fetchData();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to revoke trust grant");
    }
  };

  const handleAddContact = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newContactName.trim() || !newContactPhone.trim()) return;
    setErrorMsg(null);
    try {
      await fetch(`${getBaseUrl()}/operator/contacts`, {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({
          name: newContactName.trim(),
          phone_e164: newContactPhone.trim(),
          aliases: newContactAliases
            .split(",")
            .map((a) => a.trim())
            .filter(Boolean),
          notes: "",
        }),
      });
      setShowContactModal(false);
      setNewContactName("");
      setNewContactPhone("");
      setNewContactAliases("");
      fetchData();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to save contact");
    }
  };

  const handleDeleteContact = async (id: string) => {
    setErrorMsg(null);
    try {
      await fetch(`${getBaseUrl()}/operator/contacts/${id}`, {
        method: "DELETE",
        headers: authHeaders(),
      });
      fetchData();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to delete contact");
    }
  };

  const activeGrants = grants.filter((g) => !g.is_revoked);

  return (
    <div className="space-y-5 max-w-4xl text-xs">
      {errorMsg && (
        <Banner tone="danger" role="alert">
          {errorMsg}
        </Banner>
      )}

      {/* WhatsApp Limits */}
      <Card padding="sm" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-sm font-semibold text-text">
            <MessageSquare size={16} className="text-text-2" aria-hidden="true" />
            <span>WhatsApp rate limits &amp; safety status</span>
          </div>
          <Chip tone={waLimits?.can_send ? "success" : "warning"}>
            {waLimits?.can_send ? "Sending allowed" : "Rate limited / cooldown"}
          </Chip>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div className="p-3 rounded-[12px] bg-surface-1 border border-line space-y-1">
            <span className="text-text-3 text-xs">Hourly send counter</span>
            <div className="text-base font-mono font-semibold tabular-nums text-text">
              {waLimits ? `${waLimits.hourly_count} / ${waLimits.hourly_limit}` : "—"}
            </div>
            <p className="text-xs text-text-3">Max 10 messages per rolling hour</p>
          </div>
          <div className="p-3 rounded-[12px] bg-surface-1 border border-line space-y-1">
            <span className="text-text-3 text-xs">Daily send counter</span>
            <div className="text-base font-mono font-semibold tabular-nums text-text">
              {waLimits ? `${waLimits.daily_count} / ${waLimits.daily_limit}` : "—"}
            </div>
            <p className="text-xs text-text-3">Max 40 messages per 24 hours</p>
          </div>
          <div className="p-3 rounded-[12px] bg-surface-1 border border-line space-y-1">
            <span className="text-text-3 text-xs">Cooldown remaining</span>
            <div className="text-base font-mono font-semibold tabular-nums text-text">
              {waLimits ? `${waLimits.cooldown_seconds_remaining}s` : "0s"}
            </div>
            <p className="text-xs text-text-3">Min 5s cooldown between dispatches</p>
          </div>
        </div>
      </Card>

      {/* Allowed Contacts Directory */}
      <Card padding="sm" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-sm font-semibold text-text">
            <UserCheck size={16} className="text-text-2" aria-hidden="true" />
            <span>Allowlisted contacts directory</span>
          </div>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={() => setShowContactModal(true)}
            className="gap-1.5"
          >
            <Plus size={13} />
            <span>Add contact</span>
          </Button>
        </div>

        {contacts.length === 0 ? (
          <div className="p-4 text-center text-text-3 bg-surface-1 rounded-[12px] border border-line">
            No contacts configured. Add a contact with their E.164 phone number to enable WhatsApp
            messaging.
          </div>
        ) : (
          <div className="space-y-2">
            {contacts.map((c) => (
              <div
                key={c.id}
                className="p-3 rounded-[12px] bg-surface-1 border border-line flex items-center justify-between gap-3"
              >
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-text font-semibold text-sm">{c.name}</span>
                    <span className="text-text-2 text-xs font-mono">{c.phone_e164}</span>
                  </div>
                  {c.aliases && c.aliases.length > 0 && (
                    <div className="text-text-3 text-xs mt-0.5">
                      Aliases: {c.aliases.join(", ")}
                    </div>
                  )}
                </div>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => handleDeleteContact(c.id)}
                  title="Remove contact"
                  aria-label={`Remove contact ${c.name}`}
                  className="text-text-3 hover:text-danger"
                >
                  <Trash2 size={14} />
                </Button>
              </div>
            ))}
          </div>
        )}
      </Card>

      {/* Turbo+ Scoped Trust Grants */}
      <Card padding="sm" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-sm font-semibold text-text">
            <Key size={16} className="text-text-2" aria-hidden="true" />
            <span>Turbo+ scoped trust grants</span>
          </div>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={() => setShowGrantModal(true)}
            className="gap-1.5"
          >
            <Plus size={13} />
            <span>New trust grant</span>
          </Button>
        </div>

        <Banner tone="warning">
          Time-limited permissions allowing T2 automated modifications within strictly allowlisted
          folders or apps.{" "}
          <strong>
            T3 external messaging and T4 file deletions can never be bypassed.
          </strong>
        </Banner>

        {activeGrants.length === 0 ? (
          <div className="p-4 text-center text-text-3 bg-surface-1 rounded-[12px] border border-line">
            No active trust grants. All T2+ operations require interactive confirmation tickets.
          </div>
        ) : (
          <div className="space-y-2">
            {activeGrants.map((g) => (
              <div
                key={g.id}
                className="p-3 rounded-[12px] bg-surface-1 border border-line flex items-center justify-between gap-3"
              >
                <div className="space-y-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <Chip tone="warning">{g.max_tier}</Chip>
                    <span className="text-text font-semibold font-mono truncate">
                      {g.scope_target}
                    </span>
                    <span className="text-text-3 text-xs">({g.scope_type})</span>
                  </div>
                  <div className="text-text-3 text-xs">
                    Expires: {formatKolkataAbsolute(g.expires_at)}
                  </div>
                </div>
                <Button
                  type="button"
                  variant="danger"
                  size="sm"
                  onClick={() => handleRevokeGrant(g.id)}
                >
                  Revoke
                </Button>
              </div>
            ))}
          </div>
        )}
      </Card>

      <Modal
        open={showGrantModal}
        onClose={() => setShowGrantModal(false)}
        title="Create Turbo+ scoped trust grant"
        size="sm"
      >
        <form onSubmit={handleCreateGrant} className="space-y-3">
          <Select
            label="Scope type"
            ariaLabel="Trust grant scope type"
            value={newGrantType}
            onChange={(val) => setNewGrantType(val as "folder" | "app")}
            options={SCOPE_OPTIONS}
          />
          <Input
            label="Scope target (canonical path)"
            value={newGrantTarget}
            onChange={(e) => setNewGrantTarget(e.target.value)}
            placeholder={newGrantType === "folder" ? "C:\\Users\\pc\\Desktop" : "notepad"}
            required
          />
          <NumberInput
            label="Duration (hours, max 8)"
            value={newGrantHours}
            min={0.5}
            max={8}
            step={0.5}
            presets={[
              { label: "1h", value: "1" },
              { label: "2h", value: "2" },
              { label: "4h", value: "4" },
              { label: "8h", value: "8" },
            ]}
            onChange={setNewGrantHours}
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setShowGrantModal(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary">
              Grant trust
            </Button>
          </div>
        </form>
      </Modal>

      <Modal
        open={showContactModal}
        onClose={() => setShowContactModal(false)}
        title="Add allowlisted contact"
        size="sm"
      >
        <form onSubmit={handleAddContact} className="space-y-3">
          <Input
            label="Full name / label"
            value={newContactName}
            onChange={(e) => setNewContactName(e.target.value)}
            placeholder="e.g. Priya"
            required
          />
          <Input
            label="Phone number (E.164 with country code)"
            value={newContactPhone}
            onChange={(e) => setNewContactPhone(e.target.value)}
            placeholder="+919876543210"
            required
          />
          <Input
            label="Aliases (comma-separated)"
            value={newContactAliases}
            onChange={(e) => setNewContactAliases(e.target.value)}
            placeholder="e.g. mummy, ma, mom"
          />
          <div className="flex justify-end gap-2 pt-2">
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
