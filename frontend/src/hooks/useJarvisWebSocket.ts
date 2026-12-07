import { useCallback, useEffect, useRef, useState } from "react";
import {
  AuditEntry,
  AutonomyLevel,
  BenchmarkData,
  ChatMessage,
  HudNotification,
  OrbState,
  SystemMetrics,
  TaskItem,
  VoiceStackStatus,
  DeviceTaskStatus,
} from "../types/hud";
import { getSessionToken, clearSessionToken, isPortOverrideAllowed, getDesktopApiUrl } from "../api/client";

export function getWsUrl(): string {
  const desktopUrl = getDesktopApiUrl();
  if (desktopUrl) return desktopUrl.replace("http:", "ws:") + "/ws";
  if (isPortOverrideAllowed() && typeof window !== "undefined" && window.sessionStorage) {
    const port = window.sessionStorage.getItem("jarvis_api_port");
    if (port && /^\d+$/.test(port)) {
      return `ws://127.0.0.1:${port}/ws`;
    }
  }
  return (import.meta.env.VITE_WS_URL || "ws://127.0.0.1:8000/ws").trim();
}

export function useJarvisWebSocket() {
  const [connectionStatus, setConnectionStatus] = useState<"connected" | "connecting" | "disconnected">("connecting");
  const [orbState, setOrbState] = useState<OrbState>("idle");
  const [autonomyLevel, setAutonomyLevel] = useState<AutonomyLevel>("Balanced");
  const [killSwitchActive, setKillSwitchActive] = useState<boolean>(false);
  const [installedModels, setInstalledModels] = useState<string[]>([]);
  const [activeModel, setActiveModel] = useState<string>("qwen3:0.6b");
  const [isOllamaOnline, setIsOllamaOnline] = useState<boolean | null>(null);
  const [isStreaming, setIsStreaming] = useState<boolean>(false);
  const [isBenchmarking, setIsBenchmarking] = useState<boolean>(false);
  const [benchmarkResults, setBenchmarkResults] = useState<BenchmarkData[]>([]);
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [isRecording, setIsRecording] = useState<boolean>(false);
  const [micLevel, setMicLevel] = useState<number>(0);
  const [voiceStackStatus, setVoiceStackStatus] = useState<VoiceStackStatus>({
    active_voice: "Microsoft David Desktop",
    speech_rate: 1.0,
    is_muted: false,
    wake_word_enabled: false,
    wake_word_sensitivity: 0.5,
  });

  const [metrics, setMetrics] = useState<SystemMetrics>({
    cpu_percent: 0,
    ram_used_gb: 0,
    ram_total_gb: 0,
  });
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditEntry[]>([]);
  const [notifications, setNotifications] = useState<HudNotification[]>([]);
  const [pendingApprovals, setPendingApprovals] = useState<any[]>([]);
  const [activeOperatorRun, setActiveOperatorRun] = useState<any | null>(null);
  const [deviceTask, setDeviceTask] = useState<DeviceTaskStatus | null>(null);
  const [roboticsTelemetry, setRoboticsTelemetry] = useState<any>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimeoutRef = useRef<NodeJS.Timeout | null>(null);
  const pingIntervalRef = useRef<NodeJS.Timeout | null>(null);
  const backoffRef = useRef<number>(1000);
  const roboticsStreamActiveRef = useRef<{ rateHz: number; autoStep: boolean } | null>(null);

  // Audio Playback & Recording Refs
  const audioQueueRef = useRef<{ id: string; audio: HTMLAudioElement }[]>([]);
  const isPlayingAudioRef = useRef<boolean>(false);
  const currentAudioRef = useRef<HTMLAudioElement | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const recordingStreamRef = useRef<MediaStream | null>(null);
  const recordingPendingRef = useRef(false);
  const captureGenerationRef = useRef(0);
  const recordingLimitRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const audioContextRef = useRef<AudioContext | null>(null);
  const animFrameRef = useRef<number | null>(null);

  const addNotification = useCallback((level: HudNotification["level"], title: string, message: string) => {
    const newNotif: HudNotification = {
      id: `notif-${Date.now()}-${Math.random().toString(36).substring(2, 6)}`,
      level,
      title,
      message,
      timestamp: new Date().toISOString(),
    };
    setNotifications((prev) => [newNotif, ...prev.slice(0, 9)]);
  }, []);

  const dismissNotification = useCallback((id: string) => {
    setNotifications((prev) => prev.filter((n) => n.id !== id));
  }, []);

  const playNextAudio = useCallback(() => {
    if (audioQueueRef.current.length === 0) {
      isPlayingAudioRef.current = false;
      currentAudioRef.current = null;
      setOrbState((prev) => (prev === "speaking" ? "idle" : prev));
      return;
    }

    isPlayingAudioRef.current = true;
    const nextItem = audioQueueRef.current.shift();
    if (!nextItem) return;

    currentAudioRef.current = nextItem.audio;
    setOrbState("speaking");

    nextItem.audio.onended = () => {
      playNextAudio();
    };
    nextItem.audio.onerror = () => {
      playNextAudio();
    };

    nextItem.audio.play().catch((e) => {
      console.warn("Audio playback prevented or error:", e);
      playNextAudio();
    });
  }, []);

  const stopAudio = useCallback(() => {
    audioQueueRef.current = [];
    if (currentAudioRef.current) {
      currentAudioRef.current.pause();
      currentAudioRef.current = null;
    }
    isPlayingAudioRef.current = false;
    setOrbState((prev) => (prev === "speaking" ? "idle" : prev));
  }, []);

  const discardRecording = useCallback(() => {
    captureGenerationRef.current += 1;
    recordingPendingRef.current = false;
    if (recordingLimitRef.current) clearTimeout(recordingLimitRef.current);
    const recorder = mediaRecorderRef.current;
    if (recorder) {
      recorder.onstop = null;
      if (recorder.state !== "inactive") recorder.stop();
    }
    recordingStreamRef.current?.getTracks().forEach((track) => track.stop());
    recordingStreamRef.current = null;
    if (animFrameRef.current) cancelAnimationFrame(animFrameRef.current);
    audioContextRef.current?.close().catch(() => {});
    audioContextRef.current = null;
    setIsRecording(false);
    setMicLevel(0);
  }, []);

  useEffect(() => {
    if (killSwitchActive) { discardRecording(); stopAudio(); }
  }, [killSwitchActive, discardRecording, stopAudio]);

  useEffect(() => () => { discardRecording(); stopAudio(); }, [discardRecording, stopAudio]);

  const bargeIn = useCallback(() => {
    stopAudio();
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "barge_in" }));
    }
    setOrbState("listening");
  }, [stopAudio]);

  const decideApproval = useCallback((approvalId: string, decision: "approve" | "deny", reason: string = "") => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(
        JSON.stringify({
          type: "approval_decision",
          approval_id: approvalId,
          decision,
          reason,
        })
      );
    }
  }, []);

  const connect = useCallback(() => {
    if (wsRef.current && (wsRef.current.readyState === WebSocket.OPEN || wsRef.current.readyState === WebSocket.CONNECTING)) {
      return;
    }

    const token = getSessionToken();
    if (!token) {
      setConnectionStatus("disconnected");
      addNotification("error", "Auth Required", "VITE_JARVIS_SESSION_TOKEN is missing. Launch via scripts/dev.ps1.");
      return;
    }

    setConnectionStatus("connecting");
    const ws = new WebSocket(getWsUrl(), ["jarvis-token", token]);
    wsRef.current = ws;

    ws.onopen = () => {
      setConnectionStatus("connected");
      backoffRef.current = 1000;
      addNotification("success", "Core Connected", "WebSocket stream established with 127.0.0.1:8000");

      // Send first message authentication and query pending approvals
      ws.send(JSON.stringify({ type: "authenticate", token }));
      ws.send(JSON.stringify({ type: "get_pending_approvals" }));

      if (pingIntervalRef.current) clearInterval(pingIntervalRef.current);
      pingIntervalRef.current = setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: "ping" }));
          ws.send(JSON.stringify({ type: "get_metrics" }));
        }
      }, 10000);
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);

        switch (data.type) {
          case "approval_requested":
            if (data.approval) {
              setPendingApprovals((prev) => [data.approval, ...prev.filter((a) => a.id !== data.approval.id)]);
              addNotification("warning", "Action Confirmation Required", `${data.approval.tool_name} requires confirmation`);
            }
            break;

          case "approval_resolved":
            setPendingApprovals((prev) => prev.filter((a) => a.id !== data.approval_id));
            break;

          case "pending_approvals_list":
            if (Array.isArray(data.approvals)) {
              setPendingApprovals(data.approvals);
            }
            break;

          case "connection_ack":
            if (Array.isArray(data.conversation_messages)) setMessages(data.conversation_messages);
            if (data.autonomy_level) setAutonomyLevel(data.autonomy_level);
            if (typeof data.kill_switch_active === "boolean") setKillSwitchActive(data.kill_switch_active);
            if (data.system_metrics) setMetrics(data.system_metrics);
            if (Array.isArray(data.installed_models)) setInstalledModels(data.installed_models);
            if (data.active_model) setActiveModel(data.active_model);
            if (typeof data.ollama_online === "boolean") setIsOllamaOnline(data.ollama_online);
            if (Array.isArray(data.tasks)) setTasks(data.tasks);
            if (Array.isArray(data.audit_logs)) setAuditLogs(data.audit_logs);
            if (data.voice_stack) setVoiceStackStatus((prev) => ({ ...prev, ...data.voice_stack }));
            if (roboticsStreamActiveRef.current && ws.readyState === WebSocket.OPEN) {
              ws.send(JSON.stringify({
                type: "robotics_stream_start",
                rate_hz: roboticsStreamActiveRef.current.rateHz,
                auto_step: roboticsStreamActiveRef.current.autoStep,
              }));
            }
            break;

          case "ollama_status":
            if (typeof data.online === "boolean") setIsOllamaOnline(data.online);
            break;

          case "state_change":
            if (data.state) {
              setOrbState(data.state);
              if (data.state === "speaking" || data.state === "thinking") {
                setIsStreaming(true);
              } else if (data.state === "idle" || data.state === "error") {
                setIsStreaming(false);
              }
            }
            break;

          case "system_metrics":
            if (data.metrics) setMetrics(data.metrics);
            break;

          case "kill_switch_state":
            setKillSwitchActive(data.active);
            if (data.active) {
              setIsStreaming(false);
              addNotification("error", "Kill Switch ACTIVE", "Emergency stop triggered. Automation paused.");
            } else {
              addNotification("info", "Kill Switch Disarmed", "System resumed normal operation.");
            }
            break;

          case "autonomy_state":
            if (data.level) {
              setAutonomyLevel(data.level);
              addNotification("info", "Autonomy Updated", `Operating mode changed to ${data.level}`);
            }
            break;

          case "model_selected":
            if (data.model) {
              setActiveModel(data.model);
              addNotification("info", "Model Changed", data.persisted ? `Saved fast chat model: ${data.model}` : `Active fast chat model: ${data.model}`);
            }
            break;

          case "error":
            addNotification("error", "Request unavailable", typeof data.message === "string" ? data.message : "The request could not be completed.");
            break;

          case "benchmark_started":
            setIsBenchmarking(true);
            addNotification("info", "Benchmark Running", `Testing ${data.model} on CPU...`);
            break;

          case "benchmark_completed":
            setIsBenchmarking(false);
            if (data.results) {
              setBenchmarkResults((prev) => [data.results, ...prev]);
              addNotification("success", "Benchmark Complete", `Measured ${data.results.tokens_per_sec} tok/s`);
            }
            break;

          case "benchmark_error":
            setIsBenchmarking(false);
            addNotification("error", "Benchmark Failed", data.error || "Unknown benchmark failure");
            break;

          case "tool_result":
            if (data.result?.tool_name === "live_form_workflow" && data.result?.success) {
              const detail = data.result.output;
              window.dispatchEvent(new CustomEvent("jarvis-live-form-request", { detail }));
            }
            break;

          case "chat_message":
            setMessages((prev) => [...prev, {
              id: data.id,
              sender: data.sender,
              text: data.text,
              timestamp: data.timestamp || new Date().toISOString(),
            }]);
            break;

          case "chat_stream":
            if (data.done) {
              setIsStreaming(false);
            }
            setMessages((prev) => {
              const existingIdx = prev.findIndex((m) => m.id === data.id);
              if (existingIdx !== -1) {
                const updated = [...prev];
                updated[existingIdx] = {
                  ...updated[existingIdx],
                  text: updated[existingIdx].text + data.chunk,
                  isStreaming: !data.done,
                };
                return updated;
              } else {
                return [...prev, {
                  id: data.id,
                  sender: "assistant",
                  text: data.chunk,
                  timestamp: new Date().toISOString(),
                  isStreaming: !data.done,
                }];
              }
            });
            break;

          case "audit_entry":
            setAuditLogs((prev) => [data, ...prev.slice(0, 49)]);
            break;

          case "tasks_list":
            if (Array.isArray(data.tasks)) setTasks(data.tasks);
            break;

          case "task_created":
            if (data.task) {
              setTasks((prev) => [data.task, ...prev.filter((t) => t.id !== data.task.id)]);
              addNotification("info", "Task Created", `"${data.task.title}"`);
            }
            break;

          case "task_updated":
            if (data.task) {
              setTasks((prev) => prev.map((t) => (t.id === data.task.id ? data.task : t)));
            }
            break;

          case "task_deleted":
            if (data.task_id) {
              setTasks((prev) => prev.filter((t) => t.id !== data.task_id));
              addNotification("info", "Task Removed", "Task deleted from persistent storage.");
            }
            break;

          case "operator_command_result":
          case "operator_follow_up_result":
            if (data.result?.task_id) {
              setDeviceTask(data.result);
            } else if (data.result?.run_id) {
              setDeviceTask((prev) => prev && prev.run_id === data.result.run_id
                ? { ...prev, status: data.result.status } : prev);
            }
            if (data.result && data.result.run_id) {
              setActiveOperatorRun({
                id: data.result.run_id,
                recipe_name: data.result.recipe || "operator_action",
                status: data.result.status || "running",
                current_step_idx: data.result.current_step_idx ?? 0,
                total_steps: data.result.total_steps,
                slots: data.result.slots || {},
              });
            }
            break;

          case "memory_used":
            if (Array.isArray(data.memories) && data.memories.length > 0) {
              addNotification("info", "Context Recalled", `Retrieved ${data.memories.length} relevant memory item(s)`);
            }
            break;

          case "tts_audio_chunk":
            if (data.audio_base64) {
              const audioSrc = `data:audio/wav;base64,${data.audio_base64}`;
              const audio = new Audio(audioSrc);
              audioQueueRef.current.push({ id: data.session_id, audio });
              if (!isPlayingAudioRef.current) {
                playNextAudio();
              }
            }
            break;

          case "tts_audio_cancelled":
            stopAudio();
            break;

          case "barge_in_active":
            stopAudio();
            break;

          case "voice_transcript":
            if (data.transcript) {
              addNotification("info", "Voice Captured", `"${data.transcript}"`);
            }
            break;

          case "voice_selected":
            if (data.voice) {
              setVoiceStackStatus((prev) => ({ ...prev, active_voice: data.voice }));
            }
            break;

          case "speech_rate_changed":
            if (typeof data.rate === "number") {
              setVoiceStackStatus((prev) => ({ ...prev, speech_rate: data.rate }));
            }
            break;

          case "tts_mute_state":
            if (typeof data.is_muted === "boolean") {
              setVoiceStackStatus((prev) => ({ ...prev, is_muted: data.is_muted }));
            }
            break;

          case "wake_word_state":
            if (typeof data.enabled === "boolean") {
              setVoiceStackStatus((prev) => ({
                ...prev,
                wake_word_enabled: data.enabled,
                wake_word_sensitivity: typeof data.sensitivity === "number" ? data.sensitivity : prev.wake_word_sensitivity,
              }));
            }
            break;

          case "notification":
            { const notification = data.notification || data;
              addNotification(notification.level || "info", notification.title || "Alert", notification.message || ""); }
            break;

          case "server_shutdown":
            addNotification("warning", "Core Shutdown", "Backend server initiated graceful shutdown.");
            break;

          case "robotics_telemetry":
            if (data.data) {
              setRoboticsTelemetry(data.data);
            }
            break;

          default:
            break;
        }
      } catch (err) {
        console.error("Error parsing WebSocket message:", err);
      }
    };

    ws.onclose = () => {
      discardRecording();
      stopAudio();
      setConnectionStatus("disconnected");
      setIsStreaming(false);
      if (pingIntervalRef.current) clearInterval(pingIntervalRef.current);

      const delay = Math.min(backoffRef.current, 10000);
      backoffRef.current = delay * 1.5;
      reconnectTimeoutRef.current = setTimeout(() => {
        connect();
      }, delay);
    };

    ws.onerror = () => {
      // Avoid throwing unhandled console warnings on client-side WebSocket errors
    };
  }, [addNotification, discardRecording, stopAudio]);

  useEffect(() => {
    connect();
    return () => {
      if (reconnectTimeoutRef.current) clearTimeout(reconnectTimeoutRef.current);
      if (pingIntervalRef.current) clearInterval(pingIntervalRef.current);
      if (wsRef.current) {
        const ws = wsRef.current;
        // Detach handlers before cleanup to prevent spurious onError/onClose invocations during StrictMode teardown
        ws.onopen = null;
        ws.onmessage = null;
        ws.onerror = null;
        ws.onclose = null;
        if (ws.readyState === WebSocket.OPEN) {
          ws.close();
        } else if (ws.readyState === WebSocket.CONNECTING) {
          ws.onopen = () => {
            try {
              ws.close();
            } catch {
              // Ignore
            }
          };
        }
        wsRef.current = null;
      }
    };
  }, [connect]);

  const sendUserMessage = useCallback((text: string) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "user_message", text, task_id: crypto.randomUUID() }));
    } else {
      addNotification("error", "Offline", "Cannot send message: WebSocket is disconnected.");
    }
  }, [addNotification]);

  const stopGeneration = useCallback(() => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "stop_generation" }));
      setIsStreaming(false);
    }
  }, []);

  const selectModel = useCallback((model: string) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "select_model", model }));
    }
  }, []);

  const runBenchmark = useCallback((model?: string) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      setIsBenchmarking(true);
      wsRef.current.send(JSON.stringify({ type: "run_benchmark", model }));
    }
  }, []);

  const toggleKillSwitch = useCallback((forceActive?: boolean) => {
    const nextState = forceActive !== undefined ? forceActive : !killSwitchActive;
    if (nextState) { discardRecording(); stopAudio(); setKillSwitchActive(true); }
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "kill_switch", active: nextState }));
    } else {
      setKillSwitchActive(nextState);
    }
  }, [killSwitchActive, discardRecording, stopAudio]);

  const updateAutonomy = useCallback((level: AutonomyLevel) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "set_autonomy", level }));
    }
  }, []);

  const triggerTestState = useCallback((state: OrbState) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "set_state", state }));
    } else {
      setOrbState(state);
    }
  }, []);

  const createTask = useCallback((title: string, description: string = "", priority: "low" | "medium" | "high" = "medium") => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({
        type: "create_task",
        title,
        description,
        priority,
      }));
    }
  }, []);

  const toggleTask = useCallback((taskId: string) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({
        type: "toggle_task",
        task_id: taskId,
      }));
    }
  }, []);

  const deleteTask = useCallback((taskId: string) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({
        type: "delete_task",
        task_id: taskId,
      }));
    }
  }, []);

  const refreshTasks = useCallback(() => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "get_tasks" }));
    }
  }, []);

  const startRecording = useCallback(async () => {
    if (killSwitchActive || isRecording || recordingPendingRef.current || mediaRecorderRef.current?.state === "recording" || wsRef.current?.readyState !== WebSocket.OPEN) return;
    const captureGeneration = captureGenerationRef.current;
    recordingPendingRef.current = true;
    try {
      if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
        addNotification("warning", "Mic Unavailable", "Audio recording not supported in this environment.");
        return;
      }

      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true },
      });
      if (captureGeneration !== captureGenerationRef.current) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      recordingStreamRef.current = stream;
      if (typeof MediaRecorder === "undefined") {
        discardRecording();
        addNotification("error", "Recording unavailable", "This runtime does not support microphone recording.");
        return;
      }

      // Stop audio playback if speaking
      bargeIn();

      // AudioContext meter
      try {
        const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
        if (AudioCtx) {
          const audioCtx = new AudioCtx();
          audioContextRef.current = audioCtx;
          const source = audioCtx.createMediaStreamSource(stream);
          const analyser = audioCtx.createAnalyser();
          analyser.fftSize = 256;
          source.connect(analyser);

          const bufferLength = analyser.frequencyBinCount;
          const dataArray = new Uint8Array(bufferLength);

          const updateMeter = () => {
            analyser.getByteFrequencyData(dataArray);
            let sum = 0;
            for (let i = 0; i < bufferLength; i++) {
              sum += dataArray[i];
            }
            const avg = sum / bufferLength;
            const normalized = Math.min(100, Math.round((avg / 128) * 100));
            setMicLevel(normalized);
            animFrameRef.current = requestAnimationFrame(updateMeter);
          };
          updateMeter();
        }
      } catch (e) {
        console.warn("AudioContext level meter init note:", e);
      }

      // MediaRecorder
      if (typeof MediaRecorder !== "undefined") {
        const mediaRecorder = new MediaRecorder(stream);
        mediaRecorderRef.current = mediaRecorder;
        audioChunksRef.current = [];

        mediaRecorder.ondataavailable = (event) => {
          if (event.data.size > 0) {
            audioChunksRef.current.push(event.data);
          }
        };

        mediaRecorder.start(100);
      }

      setIsRecording(true);
      setOrbState("listening");
      recordingLimitRef.current = setTimeout(() => {
        discardRecording();
        setOrbState("idle");
        addNotification("info", "Microphone stopped", "The 60-second recording limit was reached. Tap the microphone to try again.");
      }, 60000);
    } catch (err) {
      discardRecording();
      setOrbState("error");
      console.warn("Microphone access error:", err);
      addNotification("error", "Mic Access Required", "Explicit mic permission is required to record audio.");
    } finally {
      if (captureGeneration === captureGenerationRef.current) recordingPendingRef.current = false;
    }
  }, [addNotification, bargeIn, killSwitchActive, isRecording, discardRecording]);

  const stopRecording = useCallback(async (language: string = "auto") => {
    if (recordingLimitRef.current) clearTimeout(recordingLimitRef.current);
    if (animFrameRef.current) {
      cancelAnimationFrame(animFrameRef.current);
      animFrameRef.current = null;
    }
    if (audioContextRef.current) {
      audioContextRef.current.close().catch(() => {});
      audioContextRef.current = null;
    }

    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.onstop = () => {
        const audioBlob = new Blob(audioChunksRef.current, { type: mediaRecorderRef.current?.mimeType || "audio/webm" });
        const reader = new FileReader();
        reader.onloadend = () => {
          const resultStr = reader.result as string;
          const base64String = resultStr.includes(",") ? resultStr.split(",")[1] : resultStr;
          if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
            wsRef.current.send(
              JSON.stringify({
                type: "voice_audio_complete",
                task_id: crypto.randomUUID(),
                audio_base64: base64String,
                language,
              })
            );
          }
        };
        reader.readAsDataURL(audioBlob);

        mediaRecorderRef.current?.stream.getTracks().forEach((track) => track.stop());
      };

      mediaRecorderRef.current.stop();
    }

    setIsRecording(false);
    setMicLevel(0);
    setOrbState("thinking");
  }, []);

  const selectVoice = useCallback((voice: string) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "select_voice", voice }));
      setVoiceStackStatus((prev) => ({ ...prev, active_voice: voice }));
    }
  }, []);

  const setSpeechRate = useCallback((rate: number) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "set_speech_rate", rate }));
      setVoiceStackStatus((prev) => ({ ...prev, speech_rate: rate }));
    }
  }, []);

  const setMuted = useCallback((muted: boolean) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "set_tts_muted", muted }));
      setVoiceStackStatus((prev) => ({ ...prev, is_muted: muted }));
    }
  }, []);

  const toggleWakeWord = useCallback((enabled: boolean) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "toggle_wake_word", enabled }));
      setVoiceStackStatus((prev) => ({ ...prev, wake_word_enabled: enabled }));
    }
  }, []);

  const startRoboticsStream = useCallback((rateHz: number = 20, autoStep: boolean = true) => {
    roboticsStreamActiveRef.current = { rateHz, autoStep };
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "robotics_stream_start", rate_hz: rateHz, auto_step: autoStep }));
    }
  }, []);

  const stopRoboticsStream = useCallback(() => {
    roboticsStreamActiveRef.current = null;
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "robotics_stream_stop" }));
    }
  }, []);

  return {
    connectionStatus,
    orbState,
    autonomyLevel,
    killSwitchActive,
    installedModels,
    activeModel,
    isOllamaOnline,
    isStreaming,
    isBenchmarking,
    benchmarkResults,
    metrics,
    messages,
    auditLogs,
    notifications,
    tasks,
    isRecording,
    micLevel,
    voiceStackStatus,
    sendUserMessage,
    stopGeneration,
    selectModel,
    runBenchmark,
    toggleKillSwitch,
    updateAutonomy,
    triggerTestState,
    dismissNotification,
    addNotification,
    createTask,
    toggleTask,
    deleteTask,
    refreshTasks,
    startRecording,
    stopRecording,
    bargeIn,
    stopAudio,
    selectVoice,
    setSpeechRate,
    setMuted,
    toggleWakeWord,
    pendingApprovals,
    decideApproval,
    activeOperatorRun,
    deviceTask,
    setActiveOperatorRun,
    roboticsTelemetry,
    startRoboticsStream,
    stopRoboticsStream,
    disconnect: () => {
      clearSessionToken();
      if (wsRef.current) wsRef.current.close();
      setConnectionStatus("disconnected");
    },
  };
}
