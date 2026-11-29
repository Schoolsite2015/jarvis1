import React, { useState } from "react";
import { FolderPlus, Globe, Plus, Shield, Trash2 } from "lucide-react";
import { AllowlistState } from "../types/hud";
import { Banner, Button, Card, EmptyState, Input, Tabs } from "./ui";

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

  const apps = allowlist?.apps || {};
  const folders = allowlist?.folders || [];
  const domains = allowlist?.domains || [];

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
    <div className="space-y-5 text-xs">
      <div className="border-b border-line pb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="font-display text-base font-semibold text-text flex items-center gap-2">
            <Shield size={16} className="text-text-2" aria-hidden="true" />
            Security allowlist manager
          </h3>
          <p className="text-xs text-text-2 mt-1">
            Canonical path enforcement active · modifying scopes triggers audit logging.
          </p>
        </div>
      </div>

      {errorMsg && (
        <Banner tone="danger" role="alert">
          {errorMsg}
        </Banner>
      )}

      <Tabs
        activeId={activeTab}
        onChange={(id) => setActiveTab(id as "apps" | "folders" | "domains")}
        ariaLabel="Allowlist categories"
        items={[
          { id: "apps", label: "Approved Applications", badge: Object.keys(apps).length },
          { id: "folders", label: "Authorized Directories", badge: folders.length },
          { id: "domains", label: "Approved Web Domains", badge: domains.length },
        ]}
      />

      {activeTab === "apps" && (
        <div className="space-y-4">
          <Card padding="sm">
            <form onSubmit={handleAddApp} className="space-y-3">
              <span className="text-xs font-medium text-text block">Authorize application</span>
              <div className="grid grid-cols-1 md:grid-cols-12 gap-2 items-end">
                <div className="md:col-span-4">
                  <Input
                    type="text"
                    label="Alias"
                    placeholder="e.g. vscode"
                    value={appName}
                    onChange={(e) => setAppName(e.target.value)}
                    required
                  />
                </div>
                <div className="md:col-span-6">
                  <Input
                    type="text"
                    label="Executables"
                    placeholder="Comma-separated (e.g. code.cmd, code.exe)"
                    value={appExecutables}
                    onChange={(e) => setAppExecutables(e.target.value)}
                    required
                  />
                </div>
                <div className="md:col-span-2">
                  <Button type="submit" variant="primary" className="w-full h-10 gap-1">
                    <Plus size={14} aria-hidden="true" />
                    Add
                  </Button>
                </div>
              </div>
            </form>
          </Card>

          {Object.keys(apps).length === 0 ? (
            <EmptyState
              icon={<Shield size={20} />}
              title="No applications allowlisted"
              help="Authorize specific application aliases and binaries above."
            />
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {Object.entries(apps).map(([name, exes]) => (
                <Card key={name} padding="sm" className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <span className="text-sm font-semibold text-text">{name}</span>
                    <div className="text-xs text-text-2 font-mono mt-1 break-all">
                      {exes.join(", ")}
                    </div>
                  </div>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => onRemoveApp(name)}
                    title="Remove from allowlist"
                    aria-label={`Remove ${name} from allowlist`}
                    className="text-text-3 hover:text-danger shrink-0"
                  >
                    <Trash2 size={14} />
                  </Button>
                </Card>
              ))}
            </div>
          )}
        </div>
      )}

      {activeTab === "folders" && (
        <div className="space-y-4">
          <Card padding="sm">
            <form onSubmit={handleAddFolder} className="space-y-3">
              <span className="text-xs font-medium text-text block">Authorize directory root</span>
              <div className="flex flex-col sm:flex-row gap-2 items-end">
                <div className="flex-1 w-full">
                  <Input
                    type="text"
                    label="Canonical folder path"
                    placeholder="e.g. C:\Users\pc\Projects"
                    value={folderPath}
                    onChange={(e) => setFolderPath(e.target.value)}
                    required
                  />
                </div>
                <Button type="submit" variant="primary" className="h-10 gap-1.5 shrink-0">
                  <FolderPlus size={14} aria-hidden="true" />
                  Authorize
                </Button>
              </div>
            </form>
          </Card>

          {folders.length === 0 ? (
            <EmptyState
              icon={<FolderPlus size={20} />}
              title="No directories authorized"
              help="Authorize explicit local folder roots above."
            />
          ) : (
            <div className="space-y-2">
              {folders.map((folder) => (
                <Card key={folder} padding="sm" className="flex items-center justify-between gap-3">
                  <span className="text-xs font-mono text-text truncate">{folder}</span>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => onRemoveFolder(folder)}
                    title="Revoke folder authorization"
                    aria-label={`Revoke folder ${folder}`}
                    className="text-text-3 hover:text-danger shrink-0"
                  >
                    <Trash2 size={14} />
                  </Button>
                </Card>
              ))}
            </div>
          )}
        </div>
      )}

      {activeTab === "domains" && (
        <div className="space-y-4">
          <Card padding="sm">
            <form onSubmit={handleAddDomain} className="space-y-3">
              <span className="text-xs font-medium text-text block">Authorize web domain</span>
              <div className="flex flex-col sm:flex-row gap-2 items-end">
                <div className="flex-1 w-full">
                  <Input
                    type="text"
                    label="Hostname"
                    placeholder="e.g. huggingface.co, docs.python.org"
                    value={domainName}
                    onChange={(e) => setDomainName(e.target.value)}
                    required
                  />
                </div>
                <Button type="submit" variant="primary" className="h-10 gap-1.5 shrink-0">
                  <Globe size={14} aria-hidden="true" />
                  Add domain
                </Button>
              </div>
            </form>
          </Card>

          {domains.length === 0 ? (
            <EmptyState
              icon={<Globe size={20} />}
              title="No web domains approved"
              help="Approve specific hostnames for outbound browsing above."
            />
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
              {domains.map((domain) => (
                <Card key={domain} padding="sm" className="flex items-center justify-between gap-2">
                  <span className="text-xs font-mono text-text truncate">{domain}</span>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => onRemoveDomain(domain)}
                    title="Remove domain"
                    aria-label={`Remove domain ${domain}`}
                    className="text-text-3 hover:text-danger shrink-0"
                  >
                    <Trash2 size={14} />
                  </Button>
                </Card>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
