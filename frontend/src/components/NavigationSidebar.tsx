import React from "react";
import {
  Activity,
  Bot,
  Brain,
  ChevronLeft,
  ChevronRight,
  FileCheck2,
  Home,
  ListChecks,
  PhoneCall,
  Settings2,
  Telescope,
} from "lucide-react";
import { COPY } from "../copy";
import { Tooltip } from "./ui";

export type HudSection =
  | "home"
  | "forms"
  | "tasks"
  | "activity"
  | "memory"
  | "research"
  | "settings"
  | "robotics"
  | "calls";

interface NavigationSidebarProps {
  activeSection: HudSection;
  onSelectSection: (section: HudSection) => void;
  pendingApprovalsCount: number;
  isCollapsed: boolean;
  onToggleCollapse: () => void;
}

interface NavItem {
  id: HudSection;
  label: string;
  icon: React.ReactNode;
  badge?: number;
}

export const NavigationSidebar: React.FC<NavigationSidebarProps> = ({
  activeSection,
  onSelectSection,
  pendingApprovalsCount,
  isCollapsed,
  onToggleCollapse,
}) => {
  const primaryItems: NavItem[] = [
    { id: "home", label: COPY.nav.home, icon: <Home size={20} strokeWidth={1.75} /> },
    { id: "calls", label: COPY.nav.calls, icon: <PhoneCall size={20} strokeWidth={1.75} /> },
    { id: "forms", label: COPY.nav.forms, icon: <FileCheck2 size={20} strokeWidth={1.75} /> },
    { id: "tasks", label: COPY.nav.tasks, icon: <ListChecks size={20} strokeWidth={1.75} /> },
    {
      id: "activity",
      label: COPY.nav.activity,
      icon: <Activity size={20} strokeWidth={1.75} />,
      badge: pendingApprovalsCount > 0 ? pendingApprovalsCount : undefined,
    },
    { id: "memory", label: COPY.nav.memory, icon: <Brain size={20} strokeWidth={1.75} /> },
    { id: "research", label: COPY.nav.research, icon: <Telescope size={20} strokeWidth={1.75} /> },
    { id: "robotics", label: COPY.nav.robotics, icon: <Bot size={20} strokeWidth={1.75} /> },
  ];

  const settingsItem: NavItem = {
    id: "settings",
    label: COPY.nav.settings,
    icon: <Settings2 size={20} strokeWidth={1.75} />,
  };

  const renderNavButton = (item: NavItem) => {
    const isActive = activeSection === item.id;
    const button = (
      <button
        key={item.id}
        type="button"
        onClick={() => onSelectSection(item.id)}
        aria-label={item.label}
        aria-current={isActive ? "page" : undefined}
        className={`w-full flex items-center gap-3 h-10 rounded-full text-[13px] transition-colors cursor-pointer relative ${
          isCollapsed ? "justify-center px-0" : "px-3.5"
        } ${
          isActive
            ? "bg-[var(--nav-active-bg)] text-[var(--nav-active-ink)] font-semibold"
            : "text-text-2 hover:text-text hover:bg-surface-2 font-medium"
        }`}
      >
        <span className="shrink-0" aria-hidden="true">
          {item.icon}
        </span>

        {!isCollapsed && <span className="truncate text-left flex-1">{item.label}</span>}

        {item.badge !== undefined && (
          <span
            className={`px-1.5 py-0.5 rounded-full text-[12px] leading-none font-semibold bg-danger text-white ${
              isCollapsed ? "absolute -top-0.5 -right-0.5" : ""
            }`}
            title={`${item.badge} pending approval(s)`}
          >
            {item.badge}
          </span>
        )}
      </button>
    );

    if (isCollapsed) {
      return (
        <Tooltip key={item.id} content={item.label}>
          {button}
        </Tooltip>
      );
    }
    return button;
  };

  return (
    <nav
      className={`bg-surface-1 border-r border-line flex flex-col justify-between transition-[width] duration-200 [transition-timing-function:var(--ease)] select-none z-30 shrink-0 ${
        isCollapsed ? "w-[72px]" : "w-[232px]"
      }`}
      aria-label="Primary Navigation"
    >
      {/* Primary Navigation */}
      <div className="p-3 space-y-1 overflow-y-auto">{primaryItems.map(renderNavButton)}</div>

      {/* Bottom: Pinned Settings & Collapse */}
      <div className="p-3 border-t border-line space-y-1">
        {renderNavButton(settingsItem)}

        <button
          type="button"
          onClick={onToggleCollapse}
          className={`w-full flex items-center gap-2.5 h-9 rounded-full text-text-3 hover:text-text hover:bg-surface-2 transition-colors text-[13px] cursor-pointer ${
            isCollapsed ? "justify-center px-0" : "px-3.5"
          }`}
          title={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          aria-label={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
        >
          {isCollapsed ? (
            <ChevronRight size={16} strokeWidth={1.75} />
          ) : (
            <>
              <ChevronLeft size={16} strokeWidth={1.75} />
              <span>Collapse</span>
            </>
          )}
        </button>
      </div>
    </nav>
  );
};
