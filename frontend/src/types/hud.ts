export type OrbState = "idle" | "listening" | "thinking" | "speaking" | "error";

export type AutonomyLevel = "Ask-Everything" | "Balanced" | "Turbo";

export interface DiskMetric {
  mount: string;
  used_gb: number;
  total_gb: number;
  percent: number;
}

export interface SystemMetrics {
  cpu_percent: number;
  cpu_per_core?: number[];
  ram_used_gb: number;
  ram_total_gb: number;
  disks?: DiskMetric[];
  timestamp?: string;
}

export interface ChatMessage {
  id: string;
  sender: "user" | "assistant" | "system";
  text: string;
  timestamp: string;
  isStreaming?: boolean;
}

export interface AuditEntry {
  id: string;
  tier: "T0" | "T1" | "T2" | "T3" | "T4" | "FORBIDDEN";
  action: string;
  status: "completed" | "denied" | "pending" | "halted";
  details?: string;
  timestamp: string;
}

export interface HudNotification {
  id: string;
  level: "info" | "warning" | "error" | "success";
  title: string;
  message: string;
  timestamp: string;
}

export interface SubsystemStatus {
  server: { status: string; host: string; port: number };
  brain: { provider: string; reachable: boolean; default_model: string };
  security: { autonomy_level: AutonomyLevel; kill_switch_active: boolean };
  system: SystemMetrics;
}

export interface BenchmarkData {
  measurement_source?: "ollama_eval_metrics";
  execution_mode?: "cpu";
  memory_measurement?: "sampled_process_rss";
  model_name: string;
  load_time_sec: number;
  ttft_sec: number;
  tokens_per_sec: number;
  total_tokens: number;
  ram_peak_gb: number;
  quality_score: string;
  recommendation: string;
  timestamp?: string;
}

export interface TaskItem {
  id: string;
  title: string;
  description: string;
  status: "pending" | "completed" | "cancelled";
  priority: "low" | "medium" | "high";
  tier: string;
  due_at?: string | null;
  reminder_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface MemoryItem {
  id: string;
  category: string;
  content: string;
  sensitivity: string;
  user_approved: boolean;
  created_at: string;
  updated_at: string;
}

export interface AudioDevice {
  id: string;
  name: string;
  type: "input" | "output";
  channels: number;
  sample_rate: number;
  is_default: boolean;
}

export interface VoiceInfo {
  id: string;
  name: string;
  gender: string;
  culture: string;
  engine: string;
}

export interface VoiceStackStatus {
  active_voice: string;
  speech_rate: number;
  is_muted: boolean;
  wake_word_enabled: boolean;
  wake_word_sensitivity: number;
}

export interface WakeWordBenchmark {
  test_duration_sec: number;
  processed_chunks: number;
  avg_cpu_percent: number;
  ram_delta_mb: number;
  status: string;
}

export interface PendingApproval {
  id: string;
  tool_name: string;
  tier: "T0" | "T1" | "T2" | "T3" | "T4";
  preview: Record<string, any> | string;
  parameters?: Record<string, any>;
  arguments?: Record<string, any>;
  human_readable_preview?: string;
  args_hash?: string;
  created_at?: string;
  expires_at?: string;
  status?: "pending" | "approved" | "denied" | "expired" | "consumed";
}

export interface AgentStep {
  id: string;
  step_number: number;
  description: string;
  tool_name: string;
  arguments: Record<string, any>;
  tier: string;
  status: "pending" | "running" | "awaiting_approval" | "verified" | "failed" | "denied";
  verification_result?: string;
}

export interface AgentExecution {
  id: string;
  goal: string;
  status: "planning" | "executing" | "awaiting_approval" | "completed" | "failed" | "paused" | "cancelled";
  planner_source: "model" | "heuristic";
  steps: AgentStep[];
  current_step_index: number;
  created_at: string;
}

export interface ComputerUseAction {
  id: string;
  action_type: string;
  target: string;
  intent: string;
  tier: string;
  status: string;
  before_screenshot_path?: string;
  after_screenshot_path?: string;
  timestamp: string;
}

export interface ComputerUseStatus {
  active_strategy: "api" | "uia" | "vision";
  recent_actions: ComputerUseAction[];
  open_windows: { title: string; handle: number; process_name: string }[];
}

export interface Citation {
  index: number;
  url: string;
  title: string;
  snippet: string;
}

export interface ResearchQuery {
  id: string;
  query: string;
  type: "search" | "deep" | "summarize" | "youtube";
  citations: Citation[];
  summary: string;
  left_machine: boolean;
  timestamp: string;
}

export interface PageMonitor {
  id: string;
  url: string;
  selector?: string;
  check_interval_seconds: number;
  last_checked_at?: string;
  status: "active" | "alert" | "paused";
}

export interface SafetySnapshot {
  id: string;
  source_path: string;
  snapshot_path: string;
  size_bytes: number;
  sha256: string;
  created_at: string;
}

export interface AllowlistState {
  apps: Record<string, string[]>;
  folders: string[];
  domains: string[];
  schemes: string[];
}

export interface ScheduledJobItem {
  id: string;
  name: string;
  job_type: "reminder" | "timer" | "alarm" | "routine" | "briefing";
  schedule_type: "once" | "interval" | "cron";
  schedule_expr: string;
  timezone: string;
  payload: {
    message?: string;
    tool_name?: string;
    arguments?: Record<string, any>;
    channels?: string[];
    requires_follow_up?: boolean;
  };
  state: "active" | "paused" | "completed" | "cancelled" | "missed" | "snoozed";
  follow_up_state: "none" | "waiting_user_done" | "acknowledged" | "snoozed" | "dismissed";
  missed_policy: "fire_on_boot" | "mark_missed" | "skip";
  linked_workflow_id?: string | null;
  linked_artifact_id?: string | null;
  last_fired_at?: string | null;
  next_run_at?: string | null;
  fire_count: number;
  created_at: string;
  updated_at: string;
}

export interface BriefingSection {
  title: string;
  content: string;
  source: string;
  count?: number;
}

export interface BriefingReport {
  id: string;
  type: "morning" | "evening";
  date: string;
  markdown: string;
  sections: Record<string, BriefingSection>;
  created_at: string;
}

export interface StudentAssignmentItem {
  id: string;
  course: string;
  title: string;
  description: string;
  item_type: "assignment" | "exam" | "project" | "quiz";
  due_at: string;
  weight_pct: number;
  priority: "low" | "medium" | "high";
  status: "pending" | "submitted" | "graded";
  grade?: string | null;
  created_at: string;
  updated_at: string;
}

export interface StudySessionItem {
  id: string;
  course: string;
  topic: string;
  target_duration_minutes: number;
  actual_duration_seconds: number;
  mode: string;
  status: string;
  started_at: string;
  ended_at?: string;
}

export interface ProactiveSuggestionItem {
  id: string;
  category: "task" | "academic" | "reminder" | "system";
  level: "info" | "warning";
  title: string;
  message: string;
  suggested_action: string;
  created_at: string;
}
export interface DeviceTaskStatus {
  task_id: string;
  device: "pc" | "android" | "all" | null;
  status: string;
  message?: string;
  run_id?: string;
  duplicate?: boolean;
}

