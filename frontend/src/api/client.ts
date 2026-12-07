import type { BenchmarkData, SubsystemStatus } from "../types/hud";

let desktopApiUrl: string | null = null;

export function configureDesktopConnection(url: string, token: string): void {
  if (!/^http:\/\/127\.0\.0\.1:\d+$/.test(url)) throw new Error("Invalid desktop backend address");
  desktopApiUrl = url;
  setSessionToken(token);
}

export function getDesktopApiUrl(): string | null { return desktopApiUrl; }

export function isPortOverrideAllowed(): boolean {
  // Allowed in non-production environments OR via explicit test build flag
  const isNonProd = import.meta.env.MODE !== "production" && !import.meta.env.PROD;
  const hasTestBuildFlag =
    import.meta.env.VITE_TEST_BUILD === "true" ||
    import.meta.env.VITE_ALLOW_PORT_OVERRIDE === "true";
  return isNonProd || Boolean(hasTestBuildFlag);
}

export function getBaseUrl(): string {
  if (desktopApiUrl) return desktopApiUrl;
  if (isPortOverrideAllowed() && typeof window !== "undefined" && window.sessionStorage) {
    const port = window.sessionStorage.getItem("jarvis_api_port");
    if (port && /^\d+$/.test(port)) {
      return `http://127.0.0.1:${port}`;
    }
  }
  return (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000").trim();
}

let inMemorySessionToken = "";

export function setSessionToken(token: string): void {
  const clean = (token || "").trim();
  inMemorySessionToken = clean;
  if (typeof window !== "undefined" && window.sessionStorage) {
    if (clean) {
      window.sessionStorage.setItem("jarvis_session_token", clean);
    } else {
      window.sessionStorage.removeItem("jarvis_session_token");
    }
  }
}

export function clearSessionToken(): void {
  inMemorySessionToken = "";
  if (typeof window !== "undefined" && window.sessionStorage) {
    window.sessionStorage.removeItem("jarvis_session_token");
  }
}

export function getSessionToken(): string {
  if (inMemorySessionToken) {
    return inMemorySessionToken;
  }
  if (typeof window !== "undefined" && window.sessionStorage) {
    const stored = window.sessionStorage.getItem("jarvis_session_token");
    if (stored) {
      inMemorySessionToken = stored.trim();
      return inMemorySessionToken;
    }
  }
  return (import.meta.env.VITE_JARVIS_SESSION_TOKEN || "").trim();
}

if (typeof window !== "undefined") {
  (window as any).__JARVIS_GET_TOKEN = getSessionToken;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers || {});
  const token = getSessionToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!headers.has("Content-Type") && options.method && options.method !== "GET" && options.method !== "DELETE") {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${getBaseUrl()}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    if (res.status === 401) {
      clearSessionToken();
    }
    let errorDetail = `HTTP ${res.status}: ${res.statusText}`;
    try {
      const errJson = await res.json();
      if (errJson.detail) errorDetail = errJson.detail;
    } catch {
      // non-json response
    }
    throw new Error(errorDetail);
  }

  const contentType = res.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    return (await res.json()) as T;
  }
  return (await res.text()) as unknown as T;
}

export const api = {
  receptionistStatus: () => request<any>("/receptionist/status"),
  receptionistSettings: () => request<any>("/receptionist/settings"),
  updateReceptionistSettings: (body: {
    provider: string;
    model: string;
    voice_name?: string;
    api_version?: string;
    api_key?: string;
    clear_api_key?: boolean;
  }) => request<any>("/receptionist/settings", { method: "POST", body: JSON.stringify(body) }),
  receptionistBrief: () => request<any>("/receptionist/brief"),
  updateReceptionistBrief: (body: any) =>
    request<any>("/receptionist/brief", { method: "POST", body: JSON.stringify(body) }),
  parseReceptionistBrief: (text: string, source: "text" | "voice" = "text", save = true) =>
    request<any>("/receptionist/brief/parse", {
      method: "POST",
      body: JSON.stringify({ text, source, save }),
    }),
  transcribeAudioBlob: async (blob: Blob, language = "auto") => {
    const formData = new FormData();
    formData.append("file", blob, "brief.webm");
    const token = getSessionToken();
    const headers: Record<string, string> = {};
    if (token) headers.Authorization = `Bearer ${token}`;
    const qs = language ? `?language=${encodeURIComponent(language)}` : "";
    const res = await fetch(`${getBaseUrl()}/voice/stt/transcribe${qs}`, {
      method: "POST",
      headers,
      body: formData,
    });
    if (!res.ok) {
      let detail = `HTTP ${res.status}: ${res.statusText}`;
      try {
        const j = await res.json();
        if (j.detail) detail = j.detail;
      } catch {
        // ignore
      }
      throw new Error(detail);
    }
    return await res.json();
  },
  receptionistAvailability: (body: any) => request<any>("/receptionist/availability", {method: "POST", body: JSON.stringify(body)}),
  receptionistGrant: (body: any) => request<any>("/receptionist/devices/grant", {method: "POST", body: JSON.stringify(body)}),
  receptionistLab: (language: string, consent: boolean, provider?: string, model?: string) =>
    request<any>("/receptionist/lab", {
      method: "POST",
      body: JSON.stringify({ language, consent, ...(provider ? { provider } : {}), ...(model ? { model } : {}) }),
    }),
  receptionistStop: () => request<any>("/receptionist/stop", {method: "POST", body: "{}"}),
  companionDevices: () => request<any[]>("/companion/devices"),
  phoneControlStatus: (signal?: AbortSignal) => request<any[]>("/companion/control", {signal}),
  phoneUiTask: (device_id: string, instruction: string, task_id = crypto.randomUUID()) =>
    request<any>("/companion/control/task", {method: "POST", body: JSON.stringify({device_id, instruction, task_id})}),
  phoneControlGrant: (device_id: string, enabled: boolean, approval_id?: string, actions?: string[]) => request<any>("/companion/control/grant", {method: "POST", body: JSON.stringify({device_id, enabled, approval_id, actions})}),
  phoneControlCommand: (device_id: string, task_id: string, action: string, query = "", approval_id?: string) => request<any>("/companion/control/command", {method: "POST", body: JSON.stringify({device_id, task_id, action, query, approval_id})}),
  phoneControlStop: (device_id: string) => request<any>("/companion/control/stop", {method: "POST", body: JSON.stringify({device_id})}),
  companionNetwork: () => request<any>("/companion/network"),
  companionGatewayStartup: (enabled: boolean, approval_id?: string) => request<any>("/companion/network/startup", {method: "POST", body: JSON.stringify({enabled, approval_id})}),
  companionPair: (name: string, approval_id?: string) => request<any>("/companion/pairings", {method: "POST", body: JSON.stringify({name, approval_id})}),
  companionRevoke: (device_id: string, approval_id?: string) => request<any>("/companion/revoke", {method: "POST", body: JSON.stringify({device_id, approval_id})}),
  companionDecision: (id: string, approved: boolean) => request<any>(`/approvals/${encodeURIComponent(id)}/decision`, {method: "POST", body: JSON.stringify({decision: approved ? "approve" : "deny"})}),
  getStatus: () => request<{status: string; subsystems: SubsystemStatus}>("/status"),
  createBackup: () => request<{backup_path: string}>("/system/backup", {method: "POST"}),
  getLatestBenchmark: () => request<BenchmarkData[]>("/brain/benchmark/latest"),
  getModelRoleConfig: () => request<Record<string, string>>("/brain/router/config"),
  executeTool: (tool_name: string, arguments_: Record<string, unknown> = {}) => request<any>("/tools/execute", {method: "POST", body: JSON.stringify({tool_name, arguments: arguments_})}),
  // Allowlist
  getAllowlist: () => request<any>("/allowlist"),
  addAllowlistApp: (name: string, executables: string[]) =>
    request<any>("/allowlist/app", { method: "POST", body: JSON.stringify({ name, executables }) }),
  removeAllowlistApp: (name: string) => request<any>(`/allowlist/app/${encodeURIComponent(name)}`, { method: "DELETE" }),
  addAllowlistFolder: (folder_path: string) =>
    request<any>("/allowlist/folder", { method: "POST", body: JSON.stringify({ folder_path }) }),
  removeAllowlistFolder: (folder_path: string) =>
    request<any>("/allowlist/folder", { method: "DELETE", body: JSON.stringify({ folder_path }) }),
  addAllowlistDomain: (domain: string) =>
    request<any>("/allowlist/domain", { method: "POST", body: JSON.stringify({ domain }) }),
  removeAllowlistDomain: (domain: string) =>
    request<any>("/allowlist/domain", { method: "DELETE", body: JSON.stringify({ domain }) }),

  // Memories
  getMemories: (category?: string) =>
    request<any[]>(category && category !== "ALL" ? `/memories?category=${encodeURIComponent(category)}` : "/memories"),
  createMemory: (content: string, category: string = "general") =>
    request<any>("/memories", { method: "POST", body: JSON.stringify({ content, category }) }),
  deleteMemory: (memoryId: string) => request<any>(`/memories/${memoryId}`, { method: "DELETE" }),
  wipeData: (scope: string = "memories_only", delete_backups: boolean = true, approval_id?: string) =>
    request<any>("/memories/forget-all", {
      method: "POST",
      body: JSON.stringify({ scope, delete_backups, approval_id }),
    }),

  // Knowledge Base
  getKnowledgeStatus: () => request<any>("/knowledge/status"),
  indexKnowledgeFolder: (folder_path: string) =>
    request<any>("/knowledge/index", { method: "POST", body: JSON.stringify({ folder_path }) }),
  pauseKnowledge: () => request<any>("/knowledge/pause", { method: "POST" }),
  resumeKnowledge: () => request<any>("/knowledge/resume", { method: "POST" }),

  // Snapshots
  getSnapshots: () => request<any[]>("/snapshots/list"),
  restoreSnapshot: (snapshot_id: string) =>
    request<any>("/snapshots/restore", { method: "POST", body: JSON.stringify({ snapshot_id }) }),

  // Research & Monitors
  searchResearch: (query: string) => request<any>("/research/search", { method: "POST", body: JSON.stringify({ query }) }),
  deepResearch: (topic: string) => request<any>("/research/deep", { method: "POST", body: JSON.stringify({ topic }) }),
  summarizePage: (url: string) => request<any>("/research/summarize", { method: "POST", body: JSON.stringify({ url }) }),
  youtubeTranscript: (video_url: string) =>
    request<any>("/research/youtube", { method: "POST", body: JSON.stringify({ video_url }) }),
  getMonitors: () => request<any[]>("/monitors/list"),
  createMonitor: (url: string, selector?: string, interval_seconds: number = 300) =>
    request<any>("/monitors/create", { method: "POST", body: JSON.stringify({ url, selector, interval_seconds }) }),

  // Agent Executions
  getAgentExecutions: () => request<any[]>("/agent/executions"),
  executeAgentGoal: (goal: string) => request<any>("/agent/execute", { method: "POST", body: JSON.stringify({ goal }) }),
  pauseAgent: (id: string) => request<any>(`/agent/executions/${id}/pause`, { method: "POST" }),
  resumeAgent: (id: string) => request<any>(`/agent/executions/${id}/resume`, { method: "POST" }),
  cancelAgent: (id: string) => request<any>(`/agent/executions/${id}/cancel`, { method: "POST" }),
  retryAgent: (id: string) => request<any>(`/agent/executions/${id}/retry`, { method: "POST" }),

  // Computer Use
  getComputerUseStatus: () => request<any>("/computer-use/status"),
  getComputerUseWindows: () => request<any[]>("/computer-use/windows"),
  emergencyStopComputerUse: () => request<any>("/computer-use/emergency-stop", { method: "POST" }),
  captureScreenshot: () => request<any>("/computer-use/screenshot", { method: "POST" }),

  // Approvals
  getPendingApprovals: () => request<any[]>("/approvals/pending"),
  decideApproval: (approvalId: string, decision: "approve" | "deny", reason: string = "") =>
    request<any>(`/approvals/${approvalId}/decision`, {
      method: "POST",
      body: JSON.stringify({ decision, reason }),
    }),

  // Phase 10: Autonomous Scheduler
  getSchedulerJobs: () => request<any[]>("/scheduler/jobs"),
  createSchedulerJob: (job: any) =>
    request<any>("/scheduler/jobs", { method: "POST", body: JSON.stringify(job) }),
  deleteSchedulerJob: (jobId: string) =>
    request<any>(`/scheduler/jobs/${jobId}`, { method: "DELETE" }),
  snoozeSchedulerJob: (jobId: string, durationMinutes: number = 10) =>
    request<any>(`/scheduler/jobs/${jobId}/snooze`, {
      method: "POST",
      body: JSON.stringify({ duration_minutes: durationMinutes }),
    }),
  acknowledgeSchedulerJob: (jobId: string) =>
    request<any>(`/scheduler/jobs/${jobId}/acknowledge`, { method: "POST" }),
  pauseSchedulerJob: (jobId: string) =>
    request<any>(`/scheduler/jobs/${jobId}/pause`, { method: "POST" }),
  resumeSchedulerJob: (jobId: string) =>
    request<any>(`/scheduler/jobs/${jobId}/resume`, { method: "POST" }),

  // Phase 10: Morning Briefing & Evening Summary
  getMorningBriefing: () => request<any>("/briefing/morning"),
  getEveningBriefing: () => request<any>("/briefing/evening"),
  generateBriefing: (briefingType: "morning" | "evening") =>
    request<any>("/briefing/generate", {
      method: "POST",
      body: JSON.stringify({ briefing_type: briefingType }),
    }),

  // Phase 10: Student Life & Pomodoro
  getStudentAssignments: (status?: string, course?: string) => {
    const params = new URLSearchParams();
    if (status) params.set("status", status);
    if (course) params.set("course", course);
    const qs = params.toString();
    return request<any[]>(qs ? `/student/assignments?${qs}` : "/student/assignments");
  },
  createStudentAssignment: (asgn: any) =>
    request<any>("/student/assignments", { method: "POST", body: JSON.stringify(asgn) }),
  updateStudentAssignment: (id: string, update: any) =>
    request<any>(`/student/assignments/${id}`, { method: "PATCH", body: JSON.stringify(update) }),
  deleteStudentAssignment: (id: string) =>
    request<any>(`/student/assignments/${id}`, { method: "DELETE" }),
  getDueThisWeek: () => request<any[]>("/student/due-this-week"),
  startStudySession: (course: string, topic: string, targetMinutes: number = 25, mode: string = "pomodoro") =>
    request<any>("/student/study/start", {
      method: "POST",
      body: JSON.stringify({ course, topic, target_minutes: targetMinutes, mode }),
    }),
  stopStudySession: (sessionId: string, completed: boolean = true, actualSeconds?: number) =>
    request<any>("/student/study/stop", {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId, completed, actual_seconds: actualSeconds }),
    }),
  getTodayStudyStats: () => request<any>("/student/study/today"),
  importCalendarIcs: (icsContent: string) =>
    request<any>("/student/calendar/import.ics", {
      method: "POST",
      body: JSON.stringify({ ics_content: icsContent }),
    }),

  // Phase 10: Proactive Suggestions
  getProactiveSuggestions: () => request<any[]>("/scheduler/proactive/suggestions"),
  triggerProactiveSweep: () => request<any>("/scheduler/proactive/sweep", { method: "POST" }),

  // Phase 10.1: Weather Location Settings
  getWeatherSettings: () => request<any>("/settings/weather"),
  updateWeatherSettings: (location_name: string, latitude: number, longitude: number) =>
    request<any>("/settings/weather", {
      method: "POST",
      body: JSON.stringify({ location_name, latitude, longitude }),
    }),

  // Phase R2: Humanoid Robotics Training Studio
  getRoboticsStatus: () => request<any>("/robotics/status"),
  listRoboticsModels: () => request<any>("/robotics/models"),
  inspectRoboticsModel: (modelName: string) => request<any>(`/robotics/models/${modelName}/inspect`),
  resetRoboticsSimulation: (modelName: string = "unitree_g1", seed?: number) =>
    request<any>("/robotics/simulation/reset", {
      method: "POST",
      body: JSON.stringify({ model_name: modelName, seed }),
    }),
  stepRoboticsSimulation: (action?: number[], steps: number = 1) =>
    request<any>("/robotics/simulation/step", {
      method: "POST",
      body: JSON.stringify({ action, steps }),
    }),
  perturbRoboticsSimulation: (force_vector: number[], duration_steps: number = 10, body_id?: number) =>
    request<any>("/robotics/simulation/perturb", {
      method: "POST",
      body: JSON.stringify({ force_vector, duration_steps, body_id }),
    }),
  getRoboticsSimulationState: () => request<any>("/robotics/simulation/state"),
  getRoboticsSimulationFrame: (camera?: string) =>
    request<{ frame_base64: string }>(camera ? `/robotics/simulation/frame?camera=${camera}` : "/robotics/simulation/frame"),
  launchRoboticsViewer: () => request<{ launched: boolean }>("/robotics/viewer/launch", { method: "POST" }),
  closeRoboticsViewer: () => request<{ closed: boolean }>("/robotics/viewer/close", { method: "POST" }),
};
