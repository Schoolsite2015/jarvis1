import React, { useState } from "react";
import { Check, Copy, Eye, EyeOff, Key, RefreshCw, ShieldAlert, Terminal } from "lucide-react";
import { getSessionToken, setSessionToken } from "../api/client";
import { Button, Input } from "./ui";

interface SetupConnectionCardProps {
  onRetry: () => void;
  isConnecting?: boolean;
}

export const SetupConnectionCard: React.FC<SetupConnectionCardProps> = ({
  onRetry,
  isConnecting = false,
}) => {
  const currentToken = getSessionToken();
  const [tokenInput, setTokenInput] = useState(currentToken);
  const [showToken, setShowToken] = useState(false);
  const [savedNotice, setSavedNotice] = useState(false);
  const [copied, setCopied] = useState(false);

  const handleSaveToken = (e: React.FormEvent) => {
    e.preventDefault();
    const clean = tokenInput.trim();
    if (clean) {
      setSessionToken(clean);
      setSavedNotice(true);
      window.setTimeout(() => setSavedNotice(false), 2000);
      onRetry();
    }
  };

  const handleCopyCommand = () => {
    navigator.clipboard?.writeText("scripts\\dev.ps1");
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-6 bg-[var(--scrim)]"
      role="alertdialog"
      aria-labelledby="setup-card-title"
      aria-describedby="setup-card-desc"
    >
      <div className="w-full max-w-xl p-6 rounded-[24px] bg-surface-2 border border-line-strong [box-shadow:var(--shadow-pop)] space-y-5">
        {/* Header */}
        <div className="flex items-start gap-4 border-b border-line pb-4">
          <div className="h-11 w-11 rounded-[14px] bg-surface-3 border border-line flex items-center justify-center text-text shrink-0">
            <ShieldAlert size={22} />
          </div>
          <div>
            <h1 id="setup-card-title" className="font-display text-xl font-bold text-text">
              JARVIS backend connection required
            </h1>
            <p id="setup-card-desc" className="text-sm text-text-2 mt-1">
              The HUD could not establish an authenticated session with JARVIS Core on{" "}
              <span className="font-mono text-text">127.0.0.1:8000</span>.
            </p>
          </div>
        </div>

        {/* Launch instruction */}
        <div className="space-y-2">
          <p className="text-[13px] font-medium text-text-2">Recommended action</p>
          <div className="p-4 rounded-[14px] bg-surface-1 border border-line space-y-2.5">
            <div className="flex items-center justify-between text-xs text-text-3">
              <span className="flex items-center gap-1.5 text-text font-medium">
                <Terminal size={14} />
                Start JARVIS backend &amp; Ollama
              </span>
              <span>PowerShell</span>
            </div>
            <div className="flex items-center justify-between px-3 py-2 rounded-[10px] bg-surface-3 border border-line">
              <code className="font-mono text-sm text-text">scripts\dev.ps1</code>
              <Button
                variant="secondary"
                size="sm"
                onClick={handleCopyCommand}
                aria-label="Copy scripts\dev.ps1 command"
              >
                {copied ? <Check size={13} className="text-success" /> : <Copy size={13} />}
                <span>{copied ? "Copied" : "Copy"}</span>
              </Button>
            </div>
            <p className="text-xs text-text-3">
              Starts Ollama, initializes the local Python backend with a session token, and opens the dashboard.
            </p>
          </div>
        </div>

        {/* Manual Token Configuration */}
        <form onSubmit={handleSaveToken} className="space-y-3 pt-2 border-t border-line">
          <div className="flex items-center justify-between">
            <label htmlFor="session-token-input" className="text-[13px] font-medium text-text-2 flex items-center gap-1.5">
              <Key size={14} />
              Session token override
            </label>
            {savedNotice && <span className="text-xs text-success font-medium">Token saved</span>}
          </div>
          <div className="flex items-center gap-2">
            <div className="relative flex-1">
              <Input
                id="session-token-input"
                type={showToken ? "text" : "password"}
                value={tokenInput}
                onChange={(e) => setTokenInput(e.target.value)}
                placeholder="Enter or paste session token…"
                className="pr-9"
              />
              <button
                type="button"
                onClick={() => setShowToken(!showToken)}
                className="absolute right-2.5 top-2.5 text-text-3 hover:text-text cursor-pointer"
                title={showToken ? "Hide token" : "Show token"}
                aria-label={showToken ? "Hide token" : "Show token"}
              >
                {showToken ? <EyeOff size={15} /> : <Eye size={15} />}
              </button>
            </div>
            <Button type="submit" variant="secondary" size="md">
              Update token
            </Button>
          </div>
        </form>

        <div className="pt-1 flex justify-end">
          <Button variant="primary" size="lg" onClick={onRetry} disabled={isConnecting}>
            <RefreshCw size={16} className={isConnecting ? "animate-spin" : ""} />
            <span>{isConnecting ? "Connecting…" : "Retry connection"}</span>
          </Button>
        </div>
      </div>
    </div>
  );
};
