import React from "react";
import {
  MessageSquare,
  CheckSquare,
  Activity,
  Database,
  Globe,
  Settings,
  Bot,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";

export type HudSection = "home" | "tasks" | "activity" | "memory" | "research" | "settings" | "robotics" | "calls";

interface NavigationSidebarProps {
  activeSection: HudSection;
  onSelectSection: (section: HudSection) => void;
  pendingApprovalsCount: number;
  isCollapsed: boolean;
  onToggleCollapse: () => void;
}

export const NavigationSidebar: React.FC<NavigationSidebarProps> = ({
  activeSection,
  onSelectSection,
  pendingApprovalsCount,
  isCollapsed,
  onToggleCollapse,
}) => {
  const navItems: { id: HudSection; label: string; icon: React.ReactNode; badge?: number }[] = [
    { id: "calls", label: "CALL CENTER", icon: <MessageSquare size={18} /> },
    {
      id: "home",
      label: "HOME",
      icon: <MessageSquare size={18} />,
    },
    {
      id: "tasks",
      label: "TASKS",
      icon: <CheckSquare size={18} />,
    },
    {
      id: "activity",
      label: "ACTIVITY",
      icon: <Activity size={18} />,
      badge: pendingApprovalsCount > 0 ? pendingApprovalsCount : undefined,
    },
    {
      id: "memory",
      label: "MEMORY & FILES",
      icon: <Database size={18} />,
    },
    {
      id: "research",
      label: "RESEARCH",
      icon: <Globe size={18} />,
    },
    {
      id: "robotics",
      label: "ROBOTICS",
      icon: <Bot size={18} />,
    },
    {
      id: "settings",
      label: "SETTINGS",
      icon: <Settings size={18} />,
    },
  ];

  return (
    <nav
      className={`bg-panelDark/95 border-r border-cyanGlow/20 flex flex-col justify-between transition-all duration-200 select-none z-30 shrink-0 ${
        isCollapsed ? "w-14" : "w-52"
      }`}
      aria-label="Primary Navigation"
    >
      {/* Top Nav Buttons */}
      <div className="py-3 px-2 space-y-1">
        {navItems.map((item) => {
          const isActive = activeSection === item.id;
          return (
            <button
              key={item.id}
              onClick={() => onSelectSection(item.id)}
              className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-md font-mono text-xs font-semibold transition-all cursor-pointer relative ${
                isActive
                  ? "bg-cyanGlow/15 text-cyanGlow border border-cyanGlow/40 shadow-[0_0_12px_rgba(0,229,255,0.15)]"
                  : "text-steelMuted hover:text-white hover:bg-white/5 border border-transparent"
              } ${isCollapsed ? "justify-center px-0" : ""}`}
              title={item.label}
              aria-label={item.label}
              aria-current={isActive ? "page" : undefined}
            >
              <span className={`shrink-0 ${isActive ? "text-cyanGlow" : "text-steelMuted"}`}>
                {item.icon}
              </span>

              {!isCollapsed && (
                <span className="truncate tracking-wider uppercase text-left flex-1">
                  {item.label}
                </span>
              )}

              {item.badge !== undefined && (
                <span
                  className={`px-1.5 py-0.5 rounded-full text-[10px] font-bold shrink-0 ${
                    isCollapsed
                      ? "absolute -top-1 -right-1 bg-crimsonCore text-white"
                      : "bg-crimsonCore text-white"
                  }`}
                  title={`${item.badge} pending approval(s)`}
                >
                  {item.badge}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {/* Bottom Collapse Toggle */}
      <div className="p-2 border-t border-cyanGlow/15">
        <button
          onClick={onToggleCollapse}
          className="w-full flex items-center justify-center p-2 rounded text-steelMuted hover:text-cyanGlow hover:bg-cyanGlow/10 transition cursor-pointer"
          title={isCollapsed ? "Expand navigation sidebar" : "Collapse navigation sidebar"}
          aria-label={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
        >
          {isCollapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
          {!isCollapsed && <span className="ml-2 font-mono text-xs">Collapse</span>}
        </button>
      </div>
    </nav>
  );
};
export default NavigationSidebar;
