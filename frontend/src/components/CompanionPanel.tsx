import { useEffect, useState } from "react";
import { api } from "../api/client";
import { PhoneControlPanel } from "./PhoneControlPanel";
import { Banner, Button, Card, Chip, Input, Textarea } from "./ui";

export function CompanionPanel() {
  const [devices, setDevices] = useState<any[]>([]);
  const [name, setName] = useState("CMF Phone 1 (A015)");
  const [pending, setPending] = useState<any>(null);
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [remaining, setRemaining] = useState(0);
  const [network, setNetwork] = useState<any>(null);
  const [networkError, setNetworkError] = useState("");
  const [copied, setCopied] = useState(false);

  const refreshNetwork = () =>
    api
      .companionNetwork()
      .then((value) => {
        setNetwork(value);
        setNetworkError("");
        setCopied(false);
      })
      .catch((e) => {
        setNetwork(null);
        setNetworkError(e.message);
      });

  const refresh = () =>
    api
      .companionDevices()
      .then(setDevices)
      .catch((e) => setError(e.message));

  useEffect(() => {
    void refresh();
  }, []);

  useEffect(() => {
    void refreshNetwork();
  }, []);

  useEffect(() => {
    if (!code) return;
    const deadline = Date.now() + remaining * 1000;
    const timer = window.setInterval(() => {
      const seconds = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
      setRemaining(seconds);
      if (!seconds) {
        setCode("");
        window.clearInterval(timer);
      }
    }, 1000);
    return () => window.clearInterval(timer);
  }, [code]);

  async function act(
    kind: "pair" | "revoke" | "startup",
    deviceId?: string,
    approvalId?: string,
    enabled?: boolean
  ) {
    setBusy(true);
    setError("");
    try {
      const result =
        kind === "pair"
          ? await api.companionPair(name, approvalId)
          : kind === "startup"
          ? await api.companionGatewayStartup(enabled!, approvalId)
          : await api.companionRevoke(deviceId!, approvalId);
      if (result.requires_confirmation) {
        setPending({ ...result, kind, deviceId, name, enabled });
      } else {
        setPending(null);
        if (result.code) {
          setCode(result.code);
          setRemaining(result.expires_in);
        }
        await refresh();
        if (kind === "startup") await refreshNetwork();
      }
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function decide(approved: boolean) {
    setBusy(true);
    setError("");
    try {
      await api.companionDecision(pending.approval_id, approved);
      if (approved) await act(pending.kind, pending.deviceId, pending.approval_id, pending.enabled);
      else setPending(null);
    } catch (e: any) {
      setError(e.message);
    } finally {
      if (!approved) setPending(null);
      setBusy(false);
    }
  }

  return (
    <section className="space-y-5 text-sm text-text">
      <div className="border-b border-line pb-3">
        <h3 className="font-display text-base font-semibold text-text">Android companion</h3>
        <p className="text-xs text-text-2 mt-1 leading-relaxed">
          Paired text chat through encrypted Wi-Fi or the development USB tunnel. Optional phone app
          control has a separate grant below. Calls and notification reading remain unavailable.
        </p>
      </div>

      {pending && (
        <div
          role="dialog"
          aria-label="Confirm companion change"
          className="rounded-[18px] border border-warning/45 bg-warning-soft p-4 space-y-3"
        >
          <p className="text-sm text-text break-words">{pending.preview}</p>
          <div className="flex flex-wrap gap-2">
            <Button
              type="button"
              variant="primary"
              disabled={busy}
              onClick={() => void decide(true)}
            >
              Confirm this change
            </Button>
            <Button
              type="button"
              variant="secondary"
              disabled={busy}
              onClick={() => void decide(false)}
            >
              Cancel
            </Button>
          </div>
        </div>
      )}

      <Card padding="sm" className="space-y-3">
        <div className="flex flex-wrap justify-between items-center gap-2">
          <h4 className="text-sm font-semibold text-text">Connect on your Wi-Fi</h4>
          <Button type="button" variant="secondary" size="sm" onClick={() => void refreshNetwork()}>
            Check gateway
          </Button>
        </div>

        {networkError && (
          <Banner tone="warning" role="status">
            Gateway status unavailable · {networkError}
          </Banner>
        )}
        {!network && !networkError && <p className="text-xs text-text-2">Checking Wi-Fi gateway…</p>}
        {network && !network.configured && (
          <p className="text-xs text-text-2">
            The Wi-Fi gateway is not configured. The backend remains private on this PC.
          </p>
        )}

        {network?.configured && (
          <div className="space-y-3">
            <Banner tone={network.listening ? "success" : "warning"} role="status">
              {network.listening
                ? "Encrypted gateway is listening"
                : "Gateway is configured but not listening"}{" "}
              · {network.url}
            </Banner>
            <p className="text-xs text-text-2 leading-relaxed">
              Use Android companion 0.2.1 or later. A desktop-specific APK includes this connection.
              Otherwise paste the full address below into the phone's Connection setting and verify
              its fingerprint. Existing pairing stays valid.
            </p>
            <Textarea
              label="Secure Wi-Fi connection address"
              aria-label="Secure Wi-Fi connection address"
              readOnly
              value={`${network.url}#${network.fingerprint}`}
              rows={3}
              className="font-mono text-xs break-all"
            />
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => {
                void navigator.clipboard
                  .writeText(`${network.url}#${network.fingerprint}`)
                  .then(() => setCopied(true))
                  .catch(() => setNetworkError("Copy unavailable; select the address manually"));
              }}
            >
              {copied ? "Connection address copied" : "Copy connection address"}
            </Button>
            <p className="text-xs text-text-3 leading-relaxed">
              No ADB is needed for Wi-Fi. Keep JARVIS and its gateway running. Network client
              isolation or Windows Firewall may block the phone; no firewall settings are changed
              automatically.
            </p>
            <div className="border-t border-line pt-3 space-y-2">
              <p className="text-xs text-text-2">
                Start Wi-Fi with JARVIS:{" "}
                <strong className="text-text">
                  {network.start_with_jarvis ? "Enabled" : "Disabled"}
                </strong>
              </p>
              <p className="text-xs text-text-3 leading-relaxed">
                Applies on the next JARVIS launch. Uses this same certificate and chat-only access.
                Windows sign-in startup is separate. Changing this preference does not stop the
                current gateway.
              </p>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={busy || !!pending}
                onClick={() =>
                  void act("startup", undefined, undefined, !network.start_with_jarvis)
                }
              >
                Review {network.start_with_jarvis ? "disable" : "enable"} Wi-Fi startup
              </Button>
            </div>
          </div>
        )}
      </Card>

      <Card padding="sm" className="space-y-3">
        <Input
          label="Device label"
          aria-label="Device label"
          value={name}
          onChange={(e) => setName(e.target.value)}
          disabled={busy || !!pending}
          maxLength={80}
        />
        <div>
          <Button
            type="button"
            variant="secondary"
            disabled={busy || !!pending}
            onClick={() => void act("pair")}
          >
            Review pairing
          </Button>
        </div>
        {code && (
          <Banner tone="warning" role="status">
            <p>Enter this one-use code in JARVIS Mobile within {remaining} seconds:</p>
            <strong className="block text-2xl font-mono tracking-[0.35em] text-text mt-2">
              {code}
            </strong>
          </Banner>
        )}
      </Card>

      {error && (
        <Banner tone="danger" role="alert">
          {error}
        </Banner>
      )}

      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h4 className="text-sm font-semibold text-text">Paired devices</h4>
          <Button type="button" variant="secondary" size="sm" onClick={() => void refresh()}>
            Refresh devices
          </Button>
        </div>
        {!devices.length && <p className="text-xs text-text-3">No paired devices.</p>}
        {devices.map((device) => (
          <Card
            key={device.id}
            padding="sm"
            className="flex flex-wrap items-center justify-between gap-3"
          >
            <div>
              <p className="text-sm font-medium text-text">{device.name}</p>
              <p className="text-xs text-text-3 font-mono mt-0.5">
                {device.revoked_at ? "Revoked" : "Paired · chat enabled"} · {device.id}
              </p>
            </div>
            {!device.revoked_at ? (
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={busy || !!pending}
                onClick={() => void act("revoke", device.id)}
              >
                Review revocation
              </Button>
            ) : (
              <Chip>Revoked</Chip>
            )}
          </Card>
        ))}
      </div>

      <PhoneControlPanel />
    </section>
  );
}
