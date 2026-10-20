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
