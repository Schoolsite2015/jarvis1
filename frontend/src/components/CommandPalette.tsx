import React, { useEffect, useMemo, useState } from "react";
import { Search, Sun, Moon, ArrowRight } from "lucide-react";
import { Input, Keycap, Modal } from "./ui";
import { HudSection } from "./NavigationSidebar";
import { COPY } from "../copy";
import { ResolvedTheme, ThemePreference } from "../theme/theme";

interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
  onSelectSection: (section: HudSection) => void;
  resolvedTheme: ResolvedTheme;
  onSetTheme: (pref: ThemePreference) => void;
}

export const CommandPalette: React.FC<CommandPaletteProps> = ({
  open,
  onClose,
  onSelectSection,
  resolvedTheme,
  onSetTheme,
}) => {
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (open) setQuery("");
  }, [open]);

  const actions = useMemo(
    () => [
      { id: "nav-home", label: COPY.nav.home, hint: "Dashboard and conversation", run: () => onSelectSection("home") },
      { id: "nav-calls", label: COPY.nav.calls, hint: "Controlled voice assistant", run: () => onSelectSection("calls") },
      { id: "nav-forms", label: COPY.nav.forms, hint: "Vault intake and live form assistant", run: () => onSelectSection("forms") },
      { id: "nav-tasks", label: COPY.nav.tasks, hint: "Reminders, study timer, briefings", run: () => onSelectSection("tasks") },
      { id: "nav-activity", label: COPY.nav.activity, hint: "Approvals, audit timeline, execution", run: () => onSelectSection("activity") },
      { id: "nav-memory", label: COPY.nav.memory, hint: "Memories, vault, files, snapshots", run: () => onSelectSection("memory") },
      { id: "nav-research", label: COPY.nav.research, hint: "Web research and monitors", run: () => onSelectSection("research") },
      { id: "nav-robotics", label: COPY.nav.robotics, hint: "Unitree G1 studio", run: () => onSelectSection("robotics") },
      { id: "nav-settings", label: COPY.nav.settings, hint: "Models, voice, appearance, safety", run: () => onSelectSection("settings") },
      {
        id: "toggle-theme",
        label: resolvedTheme === "night" ? "Switch to Day theme" : "Switch to Night theme",
        hint: "Appearance",
        run: () => onSetTheme(resolvedTheme === "night" ? "day" : "night"),
      },
    ],
    [onSelectSection, resolvedTheme, onSetTheme]
  );

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return actions;
    return actions.filter(
      (a) => a.label.toLowerCase().includes(q) || a.hint.toLowerCase().includes(q)
    );
  }, [actions, query]);

  return (
    <Modal open={open} onClose={onClose} title="Quick jump" subtitle="Navigate pages or switch appearance" size="sm">
      <div className="space-y-3">
        <Input
          autoFocus
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search views or actions…"
          aria-label="Search commands"
          leadingIcon={<Search size={15} />}
          onKeyDown={(e) => {
            if (e.key === "Enter" && filtered[0]) {
              e.preventDefault();
              filtered[0].run();
              onClose();
            }
          }}
        />
        <div className="max-h-72 overflow-y-auto space-y-1">
          {filtered.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                item.run();
                onClose();
              }}
              className="w-full flex items-center justify-between gap-3 rounded-[12px] px-3 py-2.5 text-left hover:bg-surface-3 transition-colors cursor-pointer"
            >
              <div className="min-w-0">
                <p className="text-sm font-medium text-text flex items-center gap-2">
                  {item.id === "toggle-theme" &&
                    (resolvedTheme === "night" ? <Sun size={14} /> : <Moon size={14} />)}
                  <span>{item.label}</span>
                </p>
                <p className="text-xs text-text-3">{item.hint}</p>
              </div>
              <ArrowRight size={14} className="text-text-3 shrink-0" />
            </button>
          ))}
        </div>
        <div className="flex items-center justify-between pt-2 border-t border-line text-xs text-text-3">
          <span>Open anytime with</span>
          <span className="inline-flex items-center gap-1">
            <Keycap>Ctrl</Keycap> + <Keycap>K</Keycap>
          </span>
        </div>
      </div>
    </Modal>
  );
};
