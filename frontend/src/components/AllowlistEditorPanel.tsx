import React, { useState } from "react";
import { FolderPlus, Globe, Plus, Shield, Trash2 } from "lucide-react";
import { AllowlistState } from "../types/hud";

interface AllowlistEditorPanelProps {
  allowlist: AllowlistState;
  onAddApp: (name: string, executables: string[]) => Promise<void>;
  onRemoveApp: (name: string) => Promise<void>;
  onAddFolder: (path: string) => Promise<void>;
  onRemoveFolder: (path: string) => Promise<void>;
  onAddDomain: (domain: string) => Promise<void>;
  onRemoveDomain: (domain: string) => Promise<void>;
}

export const AllowlistEditorPanel: React.FC<AllowlistEditorPanelProps> = ({
  allowlist,
  onAddApp,
  onRemoveApp,
  onAddFolder,
  onRemoveFolder,
  onAddDomain,
  onRemoveDomain,
}) => {
  const [activeTab, setActiveTab] = useState<"apps" | "folders" | "domains">("apps");
  const [appName, setAppName] = useState("");
  const [appExecutables, setAppExecutables] = useState("");
  const [folderPath, setFolderPath] = useState("");
  const [domainName, setDomainName] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const handleAddApp = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    try {
      const exes = appExecutables
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      await onAddApp(appName, exes);
      setAppName("");
      setAppExecutables("");
    } catch (err: any) {
      setErrorMsg(err.message || "Failed to add app to allowlist");
    }
  };

  const handleAddFolder = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    try {
      await onAddFolder(folderPath.trim());
      setFolderPath("");
    } catch (err: any) {
      setErrorMsg(err.message || "Failed to add folder");
    }
  };

  const handleAddDomain = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    try {
      await onAddDomain(domainName.trim());
      setDomainName("");
    } catch (err: any) {
      setErrorMsg(err.message || "Failed to add domain");
    }
  };

  return (
    <div className="flex flex-col h-full bg-panelDark/80 border border-cyanGlow/30 rounded p-4 font-mono space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-cyanGlow/20 pb-3">
        <div className="flex items-center gap-2">
          <Shield className="w-5 h-5 text-cyanGlow" />
          <h2 className="text-sm font-bold tracking-widest text-white uppercase">
            Security Allowlist Manager // Zero-Trust Boundary
          </h2>
        </div>
        <div className="text-[11px] text-steelMuted">
          Canonical path enforcement active • Modifying scopes triggers audit logging
        </div>
      </div>

      {errorMsg && (
        <div className="p-2.5 rounded bg-crimsonCore/20 border border-crimsonCore/60 text-crimsonCore text-xs">
          {errorMsg}
        </div>
      )}

      {/* Tabs */}
      <div className="flex border-b border-cyanGlow/20 text-xs">
        <button
          onClick={() => setActiveTab("apps")}
          className={`px-4 py-2 font-bold cursor-pointer transition border-b-2 ${
            activeTab === "apps"
              ? "border-cyanGlow text-cyanGlow bg-cyanGlow/10"
              : "border-transparent text-steelMuted hover:text-white"
          }`}
        >
          Approved Applications ({Object.keys(allowlist.apps).length})
        </button>
        <button
          onClick={() => setActiveTab("folders")}
          className={`px-4 py-2 font-bold cursor-pointer transition border-b-2 ${
            activeTab === "folders"
              ? "border-cyanGlow text-cyanGlow bg-cyanGlow/10"
              : "border-transparent text-steelMuted hover:text-white"
          }`}
        >
          Authorized Directories ({allowlist.folders.length})
        </button>
        <button
          onClick={() => setActiveTab("domains")}
          className={`px-4 py-2 font-bold cursor-pointer transition border-b-2 ${
            activeTab === "domains"
              ? "border-cyanGlow text-cyanGlow bg-cyanGlow/10"
              : "border-transparent text-steelMuted hover:text-white"
          }`}
        >
          Approved Web Domains ({allowlist.domains.length})
        </button>
      </div>

      {/* Content */}
      <div className="flex-1 overflow-y-auto">
        {activeTab === "apps" && (
          <div className="space-y-4">
            <form onSubmit={handleAddApp} className="p-3 bg-black/40 border border-cyanGlow/25 rounded space-y-2">
              <span className="text-xs font-bold text-cyanGlow uppercase">Authorize Application</span>
              <div className="grid grid-cols-12 gap-2 text-xs">
                <input
                  type="text"
                  placeholder="App alias (e.g. vscode)"
                  value={appName}
                  onChange={(e) => setAppName(e.target.value)}
                  className="col-span-4 bg-black/60 border border-cyanGlow/30 rounded px-2.5 py-1.5 text-white"
                  required
                />
                <input
                  type="text"
                  placeholder="Comma-separated executables (e.g. code.cmd, code.exe)"
                  value={appExecutables}
                  onChange={(e) => setAppExecutables(e.target.value)}
                  className="col-span-6 bg-black/60 border border-cyanGlow/30 rounded px-2.5 py-1.5 text-white"
                  required
                />
                <button
                  type="submit"
                  className="col-span-2 flex items-center justify-center gap-1 bg-cyanGlow/20 hover:bg-cyanGlow/30 border border-cyanGlow text-cyanGlow rounded font-bold transition cursor-pointer"
                >
                  <Plus className="w-3.5 h-3.5" /> ADD
                </button>
              </div>
            </form>

            <div className="grid grid-cols-2 gap-3">
              {Object.entries(allowlist.apps).map(([name, exes]) => (
                <div
                  key={name}
                  className="p-3 rounded bg-black/50 border border-cyanGlow/20 flex items-start justify-between"
                >
                  <div>
                    <span className="text-xs font-bold text-white uppercase">{name}</span>
                    <div className="text-[11px] text-steelMuted font-mono mt-1 break-all">
                      {exes.join(", ")}
                    </div>
                  </div>
                  <button
                    onClick={() => onRemoveApp(name)}
                    className="p-1 rounded text-steelMuted hover:text-crimsonCore transition cursor-pointer"
                    title="Remove from allowlist"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        {activeTab === "folders" && (
          <div className="space-y-4">
            <form onSubmit={handleAddFolder} className="p-3 bg-black/40 border border-cyanGlow/25 rounded space-y-2">
              <span className="text-xs font-bold text-cyanGlow uppercase">Authorize Directory Root</span>
              <div className="flex gap-2 text-xs">
                <input
                  type="text"
                  placeholder="Absolute canonical folder path (e.g. C:\Users\pc\Projects)"
                  value={folderPath}
                  onChange={(e) => setFolderPath(e.target.value)}
                  className="flex-1 bg-black/60 border border-cyanGlow/30 rounded px-2.5 py-1.5 text-white"
                  required
                />
                <button
                  type="submit"
                  className="px-4 py-1.5 flex items-center gap-1 bg-cyanGlow/20 hover:bg-cyanGlow/30 border border-cyanGlow text-cyanGlow rounded font-bold transition cursor-pointer"
                >
                  <FolderPlus className="w-3.5 h-3.5" /> AUTHORIZE
                </button>
              </div>
            </form>

            <div className="space-y-2">
              {allowlist.folders.map((folder) => (
                <div
                  key={folder}
                  className="p-2.5 rounded bg-black/50 border border-cyanGlow/20 flex items-center justify-between text-xs font-mono"
                >
                  <span className="text-hudText truncate">{folder}</span>
                  <button
                    onClick={() => onRemoveFolder(folder)}
                    className="p-1 rounded text-steelMuted hover:text-crimsonCore transition cursor-pointer ml-2"
                    title="Revoke folder authorization"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}

        {activeTab === "domains" && (
          <div className="space-y-4">
            <form onSubmit={handleAddDomain} className="p-3 bg-black/40 border border-cyanGlow/25 rounded space-y-2">
              <span className="text-xs font-bold text-cyanGlow uppercase">Authorize Web Domain</span>
              <div className="flex gap-2 text-xs">
                <input
                  type="text"
                  placeholder="Hostname only (e.g. huggingface.co, docs.python.org)"
                  value={domainName}
                  onChange={(e) => setDomainName(e.target.value)}
                  className="flex-1 bg-black/60 border border-cyanGlow/30 rounded px-2.5 py-1.5 text-white"
                  required
                />
                <button
                  type="submit"
                  className="px-4 py-1.5 flex items-center gap-1 bg-cyanGlow/20 hover:bg-cyanGlow/30 border border-cyanGlow text-cyanGlow rounded font-bold transition cursor-pointer"
                >
                  <Globe className="w-3.5 h-3.5" /> ADD DOMAIN
                </button>
              </div>
            </form>

            <div className="grid grid-cols-3 gap-2">
              {allowlist.domains.map((domain) => (
                <div
                  key={domain}
                  className="p-2 rounded bg-black/50 border border-cyanGlow/20 flex items-center justify-between text-xs"
                >
                  <span className="text-cyanGlow font-mono truncate">{domain}</span>
                  <button
                    onClick={() => onRemoveDomain(domain)}
                    className="p-1 rounded text-steelMuted hover:text-crimsonCore transition cursor-pointer ml-1"
                    title="Remove domain"
                  >
                    <Trash2 className="w-3 h-3" />
                  </button>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
