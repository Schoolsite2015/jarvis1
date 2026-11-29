/**
 * Centralized UI microcopy for JARVIS.
 * Warm, calm, concise in greetings, empty states, and benign feedback;
 * plain and exact in warnings, security disclosures, permissions, and destructive prompts.
 */

export function getTimeGreeting(date: Date = new Date()): string {
  const hourStr = new Intl.DateTimeFormat("en-IN", {
    timeZone: "Asia/Kolkata",
    hour: "numeric",
    hour12: false,
  }).format(date);
  const hour = Number(hourStr);
  if (hour >= 5 && hour < 12) return "Good morning.";
  if (hour >= 12 && hour < 17) return "Good afternoon.";
  if (hour >= 17 && hour < 22) return "Good evening.";
  return "Late night mode.";
}

export const COPY = {
  brand: "JARVIS",
  nav: {
    home: "Home",
    calls: "Call Center",
    forms: "Form Filling",
    tasks: "Tasks",
    activity: "Activity",
    memory: "Memory & Files",
    research: "Research",
    robotics: "Robotics",
    settings: "Settings",
  },
  pages: {
    home: {
      title: "Home",
      subtitle: "Your personal assistant dashboard and live workspace.",
      chatTitle: "Conversation",
      chatEmptyTitle: "Bolo, what are we tackling?",
      chatEmptyHelp: "Ask a question, launch an allowlisted app, or point JARVIS at a website form.",
      noRemindersTitle: "Sab shaant hai",
      noRemindersHelp: "Koi task pending nahi right now.",
      noAssignmentsTitle: "All caught up",
      noAssignmentsHelp: "No assignments due this week.",
      noActivityTitle: "Quiet log so far",
      noActivityHelp: "Recent tool calls and approvals will appear here.",
    },
    calls: {
      title: "Call Center",
      subtitle: "Controlled in-app voice test",
      unavailableChip: "Public phone routing unavailable",
      experimentalSticker: "Experimental",
    },
    forms: {
      title: "Form Filling",
      subtitle: "Encrypted Personal Vault onboarding and supervised live form completion.",
    },
    tasks: {
      title: "Tasks",
      subtitle: "Reminders, schedules, study sessions, and daily briefings.",
      emptyRemindersTitle: "Sab shaant hai",
      emptyRemindersHelp: "No scheduled routines or reminders active. Create one whenever you need a nudge.",
      emptyAssignmentsTitle: "No assignments queued",
      emptyAssignmentsHelp: "Add an assignment or import an ICS calendar to track deadlines.",
      emptyBriefingsTitle: "No briefing generated yet",
      emptyBriefingsHelp: "Generate a fresh morning or evening synthesis from real local data.",
    },
    activity: {
      title: "Activity",
      subtitle: "Pending confirmation queue, audit timeline, and execution monitors.",
      emptyApprovalsTitle: "Queue clear",
      emptyApprovalsHelp: "High-impact T2, T3, and T4 operations will pause here for explicit approval.",
      emptyAuditTitle: "No audit events recorded yet",
      emptyAuditHelp: "Every tool action, caller, and risk tier logs here automatically.",
    },
    memory: {
      title: "Memory & Files",
      subtitle: "Memories, Personal Vault, form review, local documents, and recovery snapshots.",
      memoriesTitle: "Memories",
      memoriesHelper: "JARVIS won't store passwords or keys here",
      memoriesEmptyTitle: "Abhi kuch yaad nahi",
      memoriesEmptyHelp: "Kuch bolo, main yaad rakhunga.",
      memoriesSearchEmptyHelp: "No saved memories match this search or category filter.",
    },
    research: {
      title: "Research",
      subtitle: "Privacy-shielded web search, page summaries, and change monitors.",
      emptyTitle: "Pick a topic or paste a link",
      emptyHelp: "Select a saved report on the left or run a new web query.",
      emptyHistoryHelp: "No research queries executed yet.",
    },
    robotics: {
      title: "Robotics",
      subtitle: "Unitree G1 simulation viewport, controller tools, and telemetry.",
    },
    settings: {
      title: "Settings",
      subtitle: "Models, voice synthesis, permissions, theme appearance, and system health.",
    },
  },
  toasts: {
    saved: "Saved cleanly.",
    appearanceUpdated: "Appearance preference updated.",
  },
  security: {
    killSwitchLabel: "Kill switch",
    wipeWarningTitle: "Danger zone",
    wipeButtonLabel: "Wipe stored data (T4)",
    wipeConfirmVerb: "Wipe data permanently",
  },
} as const;
