import React, { useState } from "react";
import { ShieldAlert, Terminal, RefreshCw, Key, Eye, EyeOff, Copy, Check } from "lucide-react";
import { getSessionToken } from "../api/client";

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
      localStorage.setItem("jarvis_session_token", clean);
      (window as any).__JARVIS_SESSION_TOKEN = clean;
      setSavedNotice(true);
      setTimeout(() => setSavedNotice(false), 2000);
      onRetry();
    }
  };

  const handleCopyCommand = () => {
    navigator.clipboard?.writeText("scripts\\dev.ps1");
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-6 bg-void/95 backdrop-blur-md font-mono"
      role="alertdialog"
      aria-labelledby="setup-card-title"
      aria-describedby="setup-card-desc"
    >
      <div className="w-full max-w-xl p-6 rounded-lg bg-panelDark border border-cyanGlow/40 shadow-[0_0_35px_rgba(0,229,255,0.15)] space-y-6">
        {/* Header */}
        <div className="flex items-start gap-4 border-b border-cyanGlow/20 pb-4">
          <div className="p-3 rounded-lg bg-cyanGlow/10 border border-cyanGlow/30 text-cyanGlow shrink-0">
            <ShieldAlert size={28} />
          </div>
          <div>
            <h1 id="setup-card-title" className="text-lg font-bold text-white tracking-wide">
              JARVIS Backend Connection Required
            </h1>
            <p id="setup-card-desc" className="text-sm text-steelMuted mt-1">
              The HUD could not establish an authenticated session with the core engine on 127.0.0.1:8000.
            </p>
          </div>
        </div>

        {/* Recommended Solution: Run scripts\dev.ps1 */}
        <div className="space-y-2">
          <span className="text-xs font-semibold text-cyanGlow tracking-wider uppercase">
            Recommended Action
          </span>
          <div className="p-3.5 rounded bg-black/80 border border-cyanGlow/30 space-y-2">
            <div className="flex items-center justify-between text-xs text-steelMuted">
              <span className="flex items-center gap-1.5 text-white font-medium">
                <Terminal size={14} className="text-cyanGlow" />
                Start JARVIS Backend &amp; Ollama
              </span>
              <span>PowerShell</span>
            </div>
            <div className="flex items-center justify-between p-2 rounded bg-panelDark/80 border border-white/5">
              <code className="text-cyanGlow text-sm font-semibold selection:bg-cyanGlow selection:text-black">
                scripts\dev.ps1
              </code>
              <button
                type="button"
                onClick={handleCopyCommand}
                className="px-2.5 py-1 rounded bg-black/60 border border-cyanGlow/30 text-steelMuted hover:text-cyanGlow hover:border-cyanGlow text-xs flex items-center gap-1.5 transition cursor-pointer"
                title="Copy command to clipboard"
                aria-label="Copy scripts\dev.ps1 command"
              >
                {copied ? <Check size={12} className="text-hudSuccess" /> : <Copy size={12} />}
                <span>{copied ? "Copied" : "Copy"}</span>
              </button>
            </div>
            <p className="text-xs text-steelMuted leading-relaxed">
              This starts the Ollama AI server, initializes the Python backend with an ephemeral session token, and starts the HUD.
            </p>
          </div>
        </div>

        {/* Manual Token Configuration */}
        <form onSubmit={handleSaveToken} className="space-y-3 pt-2 border-t border-cyanGlow/15">
          <div className="flex items-center justify-between">
            <label htmlFor="session-token-input" className="text-xs font-semibold text-steelMuted flex items-center gap-1.5">
              <Key size={13} className="text-cyanGlow" />
              Session Token Override
            </label>
            {savedNotice && (
              <span className="text-xs text-hudSuccess font-semibold">Token Saved!</span>
            )}
          </div>
          <div className="flex gap-2">
            <div className="relative flex-1">
              <input
                id="session-token-input"
                type={showToken ? "text" : "password"}
                value={tokenInput}
                onChange={(e) => setTokenInput(e.target.value)}
                placeholder="Enter or paste session token..."
                className="w-full py-2 pl-3 pr-9 rounded bg-black/70 border border-cyanGlow/30 text-white text-sm focus:outline-none focus:border-cyanGlow focus:ring-1 focus:ring-cyanGlow"
              />
              <button
                type="button"
                onClick={() => setShowToken(!showToken)}
                className="absolute right-2.5 top-2.5 text-steelMuted hover:text-white"
                title={showToken ? "Hide token" : "Show token"}
              >
                {showToken ? <EyeOff size={15} /> : <Eye size={15} />}
              </button>
            </div>
            <button
              type="submit"
              className="px-4 py-2 rounded bg-cyanGlow/20 border border-cyanGlow/40 text-cyanGlow hover:bg-cyanGlow/30 text-xs font-semibold cursor-pointer"
            >
              Update Token
            </button>
          </div>
        </form>

        {/* Primary Action Button */}
        <div className="pt-2 flex justify-end gap-3">
          <button
            type="button"
            onClick={onRetry}
            disabled={isConnecting}
            className="px-5 py-2.5 rounded bg-cyanGlow text-black font-bold text-sm hover:opacity-90 transition flex items-center gap-2 shadow-[0_0_15px_rgba(0,229,255,0.4)] disabled:opacity-50 cursor-pointer"
          >
            <RefreshCw size={16} className={isConnecting ? "animate-spin" : ""} />
            <span>{isConnecting ? "Connecting..." : "Retry Connection"}</span>
          </button>
        </div>
      </div>
    </div>
  );
};
